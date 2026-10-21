"""
ferramentas para trabalhar com transformacoes rigidas (matrizes 4x4)

uma matriz 4x4 guarda uma rotacao (3x3, em cima a esquerda) e uma translacao
(coluna da direita, em mm). aplicar = rodar e depois deslocar.

a medida principal para comparar duas matrizes e o deslocamento rms sobre os
pontos reais do corpo - em mm, com significado anatomico.
"""
import numpy as np
from scipy.spatial.transform import Rotation
# Rotation (do scipy) sabe converter entre matrizes e ângulos - poupa-nos a trigonometria.


def aplicar(matriz, pontos):
    """Roda e desloca os pontos (tabela N x 3) segundo a matriz 4x4."""
    return pontos @ matriz[:3, :3].T + matriz[:3, 3]
    # matriz[:3, :3] = a parte da rotação (3 linhas, 3 colunas do canto).
    # @ = multiplicação de matrizes: roda todos os pontos de uma vez.
    # .T = transposta (porque os nossos pontos estão em linhas, não em colunas).
    # matriz[:3, 3] = a translação; soma-se a todos os pontos.


def construir(rotacao_graus=(0, 0, 0), translacao_mm=(0, 0, 0)):
    """Cria uma matriz a partir de rotações (em graus, à volta de x, y, z) e de uma translação (mm)."""
    matriz = np.eye(4)
    # np.eye(4) = matriz "identidade": não roda nem desloca nada.
    matriz[:3, :3] = Rotation.from_euler("xyz", rotacao_graus, degrees=True).as_matrix()
    # Converte "roda tantos graus em x, depois em y, depois em z" na parte 3x3.
    matriz[:3, 3] = translacao_mm
    return matriz


def decompor(matriz):
    """Lê a matriz em dois números legíveis: (translação em mm, rotação em graus)."""
    translacao_mm = float(np.linalg.norm(matriz[:3, 3]))
    # O comprimento da deslocação (Pitágoras em 3D).
    rotacao_graus = float(np.degrees(Rotation.from_matrix(matriz[:3, :3]).magnitude()))
    # Qualquer rotação 3D é "um ângulo à volta de um eixo"; isto dá esse ângulo.
    return translacao_mm, rotacao_graus
    # Atenção: a translação depende de onde está a origem das coordenadas.
    # Serve para relatórios; para COMPARAR usa-se o deslocamento_rms.


def deslocamento_rms(matriz_a, matriz_b, pontos):
    """Distância média (RMS, em mm) entre os pontos movidos por A e os mesmos pontos movidos por B."""
    diferencas = aplicar(matriz_a, pontos) - aplicar(matriz_b, pontos)
    return float(np.sqrt((diferencas ** 2).sum(axis=1).mean()))
    # Para cada ponto: onde fica com A, onde fica com B, e a distância entre os dois.
    # RMS = raiz da média dos quadrados. Dá mais peso aos pontos que ficaram mais longe
    # (é a medida habitual em alinhamento).


def movimento_aleatorio(rotacao_graus, translacao_mm, gerador):
    """Um movimento com o tamanho pedido mas direções ao calhas:
    roda rotacao_graus à volta de um eixo aleatório e desloca translacao_mm numa direção aleatória.
    gerador = np.random.default_rng(semente), para ser repetível."""
    eixo = gerador.normal(size=3)
    eixo /= np.linalg.norm(eixo)
    direcao = gerador.normal(size=3)
    direcao /= np.linalg.norm(direcao)
    # 3 números ao calhas, divididos pelo próprio comprimento = uma direção qualquer, com tamanho 1.

    matriz = np.eye(4)
    matriz[:3, :3] = Rotation.from_rotvec(np.radians(rotacao_graus) * eixo).as_matrix()
    # "rotvec" = rodar à volta deste eixo, este ângulo (em radianos).
    matriz[:3, 3] = translacao_mm * direcao
    return matriz