"""
icp ponto-a-ponto: o calculo do passo (o ciclo esta no fine_base.py)

dados pares (origem -> destino), encontra a rotacao e translacao que minimizam
a soma das distancias ao quadrado. solucao exata por svd (metodo de kabsch).
"""
import numpy as np


def resolver_ponto_a_ponto(origem, destino, normais_destino=None, normais_origem=None):
    """Devolve a matriz 4x4 que melhor leva os pontos 'origem' para cima dos 'destino'.
    (As normais não são usadas: existem só para todos os resolvers se chamarem da mesma maneira.)"""
    centro_origem = origem.mean(axis=0)
    centro_destino = destino.mean(axis=0)
    # 1) A translação trata-se à parte: primeiro põe os dois centros um em cima do outro.

    cruzada = (origem - centro_origem).T @ (destino - centro_destino)
    # 2) Uma tabela 3x3 que resume "como é que as direções da origem
    #    se relacionam com as do destino" (covariância cruzada).

    u, _, vt = np.linalg.svd(cruzada)
    # 3) A SVD decompõe essa tabela; a melhor rotação sai diretamente dela.

    correcao = np.eye(3)
    correcao[2, 2] = np.sign(np.linalg.det(vt.T @ u.T))
    rotacao = vt.T @ correcao @ u.T
    # 4) A "correcao" impede que a resposta seja um espelho em vez de uma rotação
    #    (o mesmo cuidado que no PCA: corpos reais nunca ficam espelhados).

    passo = np.eye(4)
    passo[:3, :3] = rotacao
    passo[:3, 3] = centro_destino - rotacao @ centro_origem
    return passo