"""
ciclo comum dos metodos finos (icp e variantes)

em cada iteracao: pares pelo ponto mais proximo -> descarta os mais longe que
dist_max -> o 'resolver' calcula o passo -> aplica -> regista no historico.

tres criterios de paragem, e fica registado qual terminou. o maximo de
iteracoes e desistencia, nao convergencia. se divergir, falha alto.
"""
import numpy as np
from scipy.spatial import cKDTree

from pipeline.errors import IcpDivergiu
from pipeline.transforms import aplicar, decompor
from pipeline.alignment.fine_trim import estimar_xi


def icp(pontos_scan, pontos_tc, matriz_inicial, resolver, dist_max_mm,
        max_iteracoes=100, tol_erro_mm=1e-4, tol_passo_mm=1e-3, tol_passo_graus=1e-4, normais_tc=None, normais_scan=None):
    """Afina o alinhamento. 'resolver' é a função que calcula o passo (ex: resolver_ponto_a_ponto)."""
    arvore_tc = cKDTree(pontos_tc)
    # A TC não se mexe: a árvore faz-se UMA vez e serve para todas as iterações.
    #normais_tc só para métodos que precisam de normais (ponto-a-plano). Se não forem dadas, o resolver não as usa.

    matriz = matriz_inicial.copy()
    historico = []
    motivo = "maximo_de_iteracoes"

    for iteracao in range(1, max_iteracoes + 1):
        movidos = aplicar(matriz, pontos_scan)
        distancias, indices = arvore_tc.query(movidos, distance_upper_bound=dist_max_mm)
        validos = np.isfinite(distancias)
        n_pares = int(validos.sum())
        # 1) e 2) Pares pelo ponto mais próximo; os que estão a mais de dist_max ficam de fora.

        if n_pares < 3 or (historico and n_pares < 0.1 * historico[0]["pares"]):
            raise IcpDivergiu(f"Iteração {iteracao}: só {n_pares} pares a menos de {dist_max_mm} mm - o ICP perdeu-se.")
        # Se os pares caírem para menos de 10% dos do início, o scan "fugiu".

        rmse = float(np.sqrt((distancias[validos] ** 2).mean()))
        d2 = distancias[validos] ** 2
        k = max(3, int(round(estimar_xi(d2) * len(d2))))
        erro_robusto = float(np.sqrt(np.sort(d2)[:k].mean()))
        # RMSE só dos melhores pares (mesma regra do trim). Só fica registado no histórico:
        # desde a versão 0.3 já não há alarme sobre ele (ver mais abaixo).
        pares = indices[validos]
        if normais_tc is None:
            passo = resolver(movidos[validos], pontos_tc[pares])
        elif normais_scan is None:
            passo = resolver(movidos[validos], pontos_tc[pares], normais_tc[pares])
        else:
            normais_scan_movidas = normais_scan @ matriz[:3, :3].T
            # As normais do scan rodam com ele (só a rotação: uma normal é uma direção, não um sítio).
            passo = resolver(movidos[validos], pontos_tc[pares], normais_tc[pares], normais_scan_movidas[validos])
        # Cada ponto da TC tem a sua normal: o mesmo índice serve para os dois.     
        matriz = passo @ matriz
        # 3) e 4) Calcula o passo e junta-o ao que já tínhamos.
        # "passo @ matriz" = primeiro o que já estava, depois o passo novo.

        passo_mm, passo_graus = decompor(passo)
        historico.append({"iteracao": iteracao, "rmse_mm": rmse, "pares": n_pares,
                          "passo_mm": passo_mm, "passo_graus": passo_graus, "erro_robusto_mm": erro_robusto})

        # Versão 0.3: saiu o alarme "erro robusto > 1,5 x o melhor já atingido".
        # Nas 3 versões que teve deu falsos alarmes em 4 dos 5 métodos finos (trim+curv, gicp, p2p, p2pl)
        # e nunca apanhou uma divergência a sério (teste de repetibilidade, CASO1, 2/11/2026).
        # Fica a proteção dos pares (lá em cima) e o máximo de iterações.

        if len(historico) > 1:
            if abs(historico[-2]["rmse_mm"] - rmse) < tol_erro_mm:
                motivo = "erro_estabilizou"
                break

        if passo_mm < tol_passo_mm and passo_graus < tol_passo_graus:
            motivo = "movimento_estabilizou"
            break

    return matriz, {"motivo_paragem": motivo, "iteracoes": len(historico), "historico": historico}