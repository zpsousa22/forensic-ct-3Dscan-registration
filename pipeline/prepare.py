"""
preparacao comum das duas peles (tc e scan) antes de alinhar

regra: o que se faz a uma faz-se a outra, com os mesmos parametros.
"""
import numpy as np
import trimesh
import open3d as o3d
from scipy.spatial import cKDTree # permite procurar vizinhos mais proximos de cada ponto, rapido


def para_nuvem(vertices):
    """Converte uma tabela N x 3 de pontos numa nuvem de pontos do open3d."""
    nuvem = o3d.geometry.PointCloud()
    nuvem.points = o3d.utility.Vector3dVector(np.asarray(vertices, dtype=np.float64))
    return nuvem
    # O open3d tem o seu próprio "tipo" de nuvem; esta função faz a ponte
    # entre a nossa tabela numpy e esse tipo.


def subamostrar(vertices, voxel_mm):
    """Fica com um ponto por cubo de voxel_mm de lado (a média dos pontos lá dentro)."""
    nuvem = para_nuvem(vertices)
    reduzida = nuvem.voxel_down_sample(voxel_size=voxel_mm)
    return np.asarray(reduzida.points)
    # Volta a converter para tabela numpy, para o resto do nosso código.

def calcular_normais(pontos, voxel_mm, malha_vertices, malha_normais):
    """Normais por PCA local (raio = 2 x voxel), viradas para fora com a ajuda da malha original.

    malha_vertices / malha_normais: os pontos e as normais da malha completa.
    As normais da malha vêm dos triângulos, que sabem de que lado é "fora".
    """
    nuvem = para_nuvem(pontos)
    nuvem.estimate_normals(o3d.geometry.KDTreeSearchParamHybrid(radius=2 * voxel_mm, max_nn=30))
    normais = np.asarray(nuvem.normals)
    # PCA local: em cada ponto, usa os vizinhos até 2 x voxel (no máximo 30).
    # Dá a direção certa, mas o sentido (dentro/fora) pode estar trocado.

    _, mais_proximo = cKDTree(malha_vertices).query(pontos)
    referencia = malha_normais[mais_proximo]
    # Para cada ponto simplificado: qual é o ponto da malha original mais perto,
    # e para onde aponta a normal dele.

    sinal = np.sign((normais * referencia).sum(axis=1))
    sinal[sinal == 0] = 1
    return normais * sinal[:, None]
    # Produto escalar: positivo se as duas setas apontam para o mesmo lado,
    # negativo se estão ao contrário. Onde é negativo, multiplica por -1 (vira).


def fracao_para_fora(pontos, normais):
    """Que fração das normais aponta para longe do centro do corpo (verificação)."""
    centro = pontos.mean(axis=0)
    para_fora = ((pontos - centro) * normais).sum(axis=1) > 0
    return float(para_fora.mean())

def calcular_curvatura(pontos, k=30):
    """Curvatura por PCA local: espalhamento na direção da normal / espalhamento total.

    0 = plano; até 1/3 = muito curvo. Depende do tamanho da vizinhança,
    por isso devolve também o raio típico usado (em mm) - tem de ser registado.
    """
    arvore = cKDTree(pontos)
    distancias, vizinhos = arvore.query(pontos, k=k)
    # Para cada ponto: os k vizinhos mais próximos (inclui o próprio) e as distâncias.

    grupos = pontos[vizinhos]
    centrados = grupos - grupos.mean(axis=1, keepdims=True)
    # Para cada ponto, um grupo de 30 pontos, centrado na média do grupo.

    covariancias = np.einsum("nki,nkj->nij", centrados, centrados) / k
    # A "covariância" de cada grupo: uma tabela 3x3 que diz como os pontos se
    # espalham em x, y, z. O einsum faz isto para todos os grupos de uma vez.

    valores = np.linalg.eigvalsh(covariancias)
    # Os 3 "valores próprios" de cada tabela = quanto se espalham em cada uma das
    # 3 direções principais, do menor para o maior.

    curvatura = valores[:, 0] / valores.sum(axis=1)
    raio_tipico = float(np.median(distancias[:, -1]))
    return curvatura, raio_tipico
    # O menor (direção da normal) a dividir pela soma.
    # O raio típico = distância mediana ao 30º vizinho.

def tamanhos_das_pecas(malha):
    """Nº de triângulos de cada peça separada da malha, da maior para a menor."""
    etiquetas = trimesh.graph.connected_component_labels(malha.face_adjacency, node_count=len(malha.faces))
    return np.sort(np.bincount(etiquetas))[::-1]
    # face_adjacency = que triângulos partilham uma aresta.
    # connected_component_labels dá o mesmo número a todos os triângulos
    # que estão ligados (direta ou indiretamente) = a mesma peça.
    # bincount conta quantos triângulos tem cada peça; sort [::-1] = do maior ao menor.   