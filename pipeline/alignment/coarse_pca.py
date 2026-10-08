"""
alinhamento grosseiro por pca (analise de componentes principais)

1. centra o scan no centro da tc
2. roda-o para os eixos principais coincidirem (comprido-comprido, largo-largo, fino-fino)
3. o pca nao sabe o sentido dos eixos -> testa as 4 viragens validas (sem espelhos)
   e escolhe a melhor com a funcao de qualidade partilhada

e o metodo "fraco" da comparacao - nao e para melhorar.
"""
import numpy as np
from scipy.spatial import cKDTree

from pipeline.errors import PCADegenerado
from pipeline.quality import avaliar

VIRAGENS = [np.diag([1, 1, 1]), np.diag([1, -1, -1]), np.diag([-1, 1, -1]), np.diag([-1, -1, 1])]
# As 4 viragens: não virar; virar 2 eixos de cada vez (= meia volta à volta do 3º).
# Virar só 1 eixo, ou os 3, dava um corpo ESPELHADO - essas 4 ficam de fora.


def eixos_principais(pontos, separacao_minima=0.1):
    """Centro, as 3 direções principais (da mais comprida para a mais curta) e o tamanho de cada uma."""
    centro = pontos.mean(axis=0)
    covariancia = np.cov((pontos - centro).T)
    valores, vetores = np.linalg.eigh(covariancia)
    # As mesmas contas da curvatura, mas agora para o corpo inteiro:
    # os "valores" dizem quanto o corpo se espalha em cada direção, os "vetores" dizem qual é a direção.

    ordem = np.argsort(valores)[::-1]
    valores = valores[ordem]
    vetores = vetores[:, ordem]
    # Põe por ordem: comprido, largo, fino.

    for i in range(2):
        if (valores[i] - valores[i + 1]) / valores[i] < separacao_minima:
            raise PCADegenerado(
                f"Os eixos {i + 1} e {i + 2} têm tamanhos quase iguais "
                f"({np.sqrt(valores[i]):.1f} vs {np.sqrt(valores[i + 1]):.1f} mm) - o PCA não os distingue."
            )
    # Se dois eixos tiverem menos de 10% de diferença, o PCA não sabe qual é qual.
    # Em vez de escolher ao calhas, pára e avisa.

    if np.linalg.det(vetores) < 0:
        vetores[:, 2] *= -1
    # Garante que os 3 eixos formam um sistema "direito" (e não espelhado).

    return centro, vetores, np.sqrt(valores)
    # sqrt dos valores = desvio-padrão em mm, mais fácil de ler.


def alinhar_pca(pontos_scan, pontos_tc, limiar_mm, normais_scan=None, normais_tc=None):
    """Devolve a matriz do melhor alinhamento por PCA e a informação das 4 hipóteses.
    (Não usa as normais: recebe-as só para todos os grosseiros se chamarem da mesma maneira.)"""
    centro_scan, eixos_scan, tamanhos_scan = eixos_principais(pontos_scan)
    centro_tc, eixos_tc, tamanhos_tc = eixos_principais(pontos_tc)
    arvore_tc = cKDTree(pontos_tc)
    # A árvore da TC é feita uma vez e usada nas 4 avaliações.

    hipoteses = []
    for viragem in VIRAGENS:
        rotacao = eixos_tc @ viragem @ eixos_scan.T
        # Lê-se da direita para a esquerda: pega nos eixos do scan, vira-os
        # (ou não), e põe-nos em cima dos eixos da TC.
        matriz = np.eye(4)
        matriz[:3, :3] = rotacao
        matriz[:3, 3] = centro_tc - rotacao @ centro_scan
        # A translação que, depois de rodar, põe o centro do scan em cima do centro da TC.
        qualidade = avaliar(matriz, pontos_scan, pontos_tc, limiar_mm, arvore_tc)
        hipoteses.append({"matriz": matriz, **qualidade})
        # **qualidade junta o fitness e o RMSE ao dicionário da hipótese.

    ordenadas = sorted(hipoteses, key=lambda h: (h["fitness"], -h["rmse_mm"]), reverse=True)
    melhor, segunda = ordenadas[0], ordenadas[1]
    # Ordena pela qualidade (fitness maior primeiro; em empate, o RMSE mais pequeno).

    return melhor["matriz"], {"hipoteses": hipoteses,
                              "margem_fitness": melhor["fitness"] - segunda["fitness"],
                              "tamanhos_scan": tamanhos_scan, "tamanhos_tc": tamanhos_tc}
    # A margem diz se a escolha foi clara ou "à justa".