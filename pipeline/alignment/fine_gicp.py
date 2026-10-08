"""
icp generalizado (gicp, segal et al. 2009): o calculo do passo (o ciclo esta no fine_base.py)

cada ponto (do scan e da tc) e uma "panqueca": achatada na direcao da normal
(espessura EPS) e larga ao longo da pele (1). em cada par juntam-se as duas
panquecas; a direcao em que ambas sao finas e a que pesa - escorregar ao longo
da pele quase nao custa. onde a pele e curva, as panquecas de cada lado nao
estao alinhadas e o par puxa em mais direcoes (mais parecido com o ponto-a-ponto).

como no ponto-a-plano: finge-se que a rotacao do passo e pequena e resolve-se
uma conta de 6 numeros; o ciclo do icp repete ate parar.
"""
import numpy as np
from scipy.spatial.transform import Rotation

EPS = 1e-3  # espessura da panqueca na direção da normal (valor do artigo de Segal)


def covariancias(normais, eps=EPS):
    """Uma matriz de covariância 3x3 por ponto: achatada (eps) na direção da normal, 1 nas outras duas."""
    nn = normais[:, :, None] * normais[:, None, :]
    return np.eye(3)[None] - (1 - eps) * nn


def resolver_gicp(origem, destino, normais_destino, normais_origem):
    """Devolve a matriz 4x4 que melhor encaixa as panquecas da origem nas do destino."""
    centro = origem.mean(axis=0)
    p = origem - centro
    q = destino - centro
    # 1) Contas à volta do centro, como no ponto-a-plano.

    pesos = np.linalg.inv(covariancias(normais_destino) + covariancias(normais_origem))
    # 2) Uma matriz 3x3 de pesos por par: pesa muito onde as duas panquecas são finas.

    r = p - q
    n = len(p)
    J = np.zeros((n, 3, 6))
    J[:, 0, 1], J[:, 0, 2] = p[:, 2], -p[:, 1]
    J[:, 1, 0], J[:, 1, 2] = -p[:, 2], p[:, 0]
    J[:, 2, 0], J[:, 2, 1] = p[:, 1], -p[:, 0]
    J[:, :, 3:] = np.eye(3)
    # 3) Como cada ponto se mexe com uma rotação pequena (3 números) e uma translação (3 números).

    H = np.einsum("nki,nkl,nlj->ij", J, pesos, J)
    g = np.einsum("nki,nkl,nl->i", J, pesos, r)
    x = np.linalg.solve(H, -g)
    # 4) Mínimos quadrados com pesos: os 6 números que melhor encaixam todos os pares.

    rotacao = Rotation.from_rotvec(x[:3]).as_matrix()
    passo = np.eye(4)
    passo[:3, :3] = rotacao
    passo[:3, 3] = x[3:] + centro - rotacao @ centro
    return passo
    # 5) Igual ao ponto-a-plano: rotação verdadeira e desfazer o "à volta do centro".