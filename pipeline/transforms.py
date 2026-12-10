"""
Ferramentas para trabalhar com transformações rígidas (matrizes 4x4).

Uma matriz 4x4 guarda uma rotação (3x3, em cima à esquerda) e uma translação (coluna da direita, em mm).
Aplicar = rodar e depois deslocar. A medida principal para comparar duas matrizes é o deslocamento RMS
sobre os pontos reais do corpo, em mm e com significado anatómico.
"""
import numpy as np
from scipy.spatial.transform import Rotation


# Roda e desloca os pontos (tabela N x 3) segundo a matriz 4x4.
def aplicar(matriz, pontos):
    return pontos @ matriz[:3, :3].T + matriz[:3, 3]


# Cria uma matriz a partir de rotações (em graus, à volta de x, y, z) e de uma translação (mm).
def construir(rotacao_graus=(0, 0, 0), translacao_mm=(0, 0, 0)):
    matriz = np.eye(4)
    matriz[:3, :3] = Rotation.from_euler("xyz", rotacao_graus, degrees=True).as_matrix()
    matriz[:3, 3] = translacao_mm
    return matriz


# Lê a matriz em dois números legíveis: (translação em mm, rotação em graus).
# A translação depende de onde está a origem das coordenadas: serve para relatórios;
# para comparar matrizes usa-se o deslocamento_rms.
def decompor(matriz):
    translacao_mm = float(np.linalg.norm(matriz[:3, 3]))
    rotacao_graus = float(np.degrees(Rotation.from_matrix(matriz[:3, :3]).magnitude()))
    return translacao_mm, rotacao_graus


# Distância média (RMS, em mm) entre os pontos movidos por A e os mesmos pontos movidos por B.
def deslocamento_rms(matriz_a, matriz_b, pontos):
    diferencas = aplicar(matriz_a, pontos) - aplicar(matriz_b, pontos)
    return float(np.sqrt((diferencas ** 2).sum(axis=1).mean()))


# Um movimento com o tamanho pedido mas direções ao acaso: roda rotacao_graus à volta de um eixo aleatório
# e desloca translacao_mm numa direção aleatória. gerador = np.random.default_rng(semente), para ser repetível.
def movimento_aleatorio(rotacao_graus, translacao_mm, gerador):
    eixo = gerador.normal(size=3)
    eixo /= np.linalg.norm(eixo)
    direcao = gerador.normal(size=3)
    direcao /= np.linalg.norm(direcao)  # (3 números ao acaso a dividir pelo comprimento = direção qualquer de tamanho 1)

    matriz = np.eye(4)
    matriz[:3, :3] = Rotation.from_rotvec(np.radians(rotacao_graus) * eixo).as_matrix()
    matriz[:3, 3] = translacao_mm * direcao
    return matriz
