"""
Preparação comum das duas peles (TC e scan) antes de alinhar.

Regra: o que se faz a uma faz-se à outra, com os mesmos parâmetros.
"""
import numpy as np
import open3d as o3d
from scipy.spatial import cKDTree


# Converte uma tabela N x 3 de pontos numa nuvem de pontos do open3d.
def para_nuvem(vertices):
    nuvem = o3d.geometry.PointCloud()
    nuvem.points = o3d.utility.Vector3dVector(np.asarray(vertices, dtype=np.float64))
    return nuvem


# Fica com um ponto por cubo de voxel_mm de lado (a média dos pontos lá dentro).
def subamostrar(vertices, voxel_mm):
    nuvem = para_nuvem(vertices)
    reduzida = nuvem.voxel_down_sample(voxel_size=voxel_mm)
    return np.asarray(reduzida.points)


# Normais por PCA local (raio = 2 x voxel), viradas para fora com a ajuda da malha original.
# malha_vertices / malha_normais: os pontos e as normais da malha completa; as normais da malha vêm dos
# triângulos, que sabem de que lado é "fora". O PCA dá a direção certa, mas o sentido pode vir trocado.
def calcular_normais(pontos, voxel_mm, malha_vertices, malha_normais):
    nuvem = para_nuvem(pontos)
    nuvem.estimate_normals(o3d.geometry.KDTreeSearchParamHybrid(radius=2 * voxel_mm, max_nn=30))
    normais = np.asarray(nuvem.normals)

    _, mais_proximo = cKDTree(malha_vertices).query(pontos)
    referencia = malha_normais[mais_proximo]

    sinal = np.sign((normais * referencia).sum(axis=1))
    sinal[sinal == 0] = 1
    return normais * sinal[:, None]


# Curvatura por PCA local: espalhamento na direção da normal / espalhamento total.
# 0 = plano; até 1/3 = muito curvo. Depende do tamanho da vizinhança,
# por isso devolve também o raio típico usado (em mm), que tem de ser registado.
def calcular_curvatura(pontos, k=30):
    arvore = cKDTree(pontos)
    distancias, vizinhos = arvore.query(pontos, k=k)

    grupos = pontos[vizinhos]
    centrados = grupos - grupos.mean(axis=1, keepdims=True)

    # covariância 3x3 de cada grupo de vizinhos, calculada de uma vez para todos
    covariancias = np.einsum("nki,nkj->nij", centrados, centrados) / k

    valores = np.linalg.eigvalsh(covariancias)

    curvatura = valores[:, 0] / valores.sum(axis=1)
    raio_tipico = float(np.median(distancias[:, -1]))
    return curvatura, raio_tipico
