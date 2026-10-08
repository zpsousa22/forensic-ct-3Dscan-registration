"""
icp ponto-a-plano: o calculo do passo (o ciclo esta no fine_base.py)

em vez de puxar cada ponto para cima do ponto da tc, so conta a distancia
na direcao da normal da tc: o ponto pode escorregar ao longo da pele sem custo.
isto tira o "chao" do ponto-a-ponto (o erro que nao desce abaixo do voxel).

com a rotacao o problema nao e linear; resolve-se fingindo que a rotacao
de cada passo e pequena, e o ciclo do icp repete ate parar.
"""
import numpy as np
from scipy.spatial.transform import Rotation


def resolver_ponto_a_plano(origem, destino, normais_destino, normais_origem=None):
    """Devolve a matriz 4x4 que melhor encosta os pontos 'origem' aos planos (destino, normal).
    (normais_origem não é usada: existe só para todos os resolvers se chamarem da mesma maneira.)"""
    centro = origem.mean(axis=0)
    p = origem - centro
    q = destino - centro
    # 1) Contas à volta do centro dos pontos: com coordenadas de 1800 mm,
    #    os números da rotação e da translação ficavam muito desequilibrados.

    n = normais_destino
    A = np.hstack([np.cross(p, n), n])
    b = -((p - q) * n).sum(axis=1)
    # 2) Uma linha por par. Com rotação pequena, "quanto o ponto se aproxima do plano"
    #    é uma conta linear em 6 números: 3 da rotação + 3 da translação.
    #    b = a distância atual de cada ponto ao seu plano (com o sinal trocado).

    x, *_ = np.linalg.lstsq(A, b, rcond=None)
    # 3) Mínimos quadrados: os 6 números que melhor anulam as distâncias aos planos.

    rotacao = Rotation.from_rotvec(x[:3]).as_matrix()
    # 4) Os 3 primeiros números viram uma rotação verdadeira (não aproximada).

    passo = np.eye(4)
    passo[:3, :3] = rotacao
    passo[:3, 3] = x[3:] + centro - rotacao @ centro
    return passo
    # 5) Desfaz o "à volta do centro" do passo 1, para a matriz servir nas coordenadas reais.