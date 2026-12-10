"""Distâncias do scan alinhado à pele da TC.

Medem-se de cada ponto à superfície (ao triângulo mais próximo) e não só ao vértice mais próximo, por isso dão
valores mais justos do que os do quality.py, que serve apenas para guiar o alinhamento.
"""
import numpy as np
import open3d as o3d


# Para cada ponto, a distância (mm) ao triângulo mais próximo da malha da TC.
def distancia_a_superficie(pontos, vertices_tc, faces_tc):
    pontos = np.asarray(pontos, dtype=np.float64)
    vertices_tc = np.asarray(vertices_tc, dtype=np.float64)
    faces_tc = np.asarray(faces_tc, dtype=np.int64)

    # verificar antes de entrar no open3d: lá dentro um erro pode crashar sem mensagem
    if pontos.ndim != 2 or pontos.shape[1] != 3 or len(pontos) == 0:
        raise ValueError(f"pontos tem de ser (N, 3) com N > 0; veio {pontos.shape}")
    if not np.isfinite(pontos).all():
        raise ValueError("pontos tem NaN ou infinito")
    if faces_tc.ndim != 2 or faces_tc.shape[1] != 3 or len(faces_tc) == 0:
        raise ValueError(f"faces tem de ser (F, 3) com F > 0; veio {faces_tc.shape}")
    if faces_tc.min() < 0 or faces_tc.max() >= len(vertices_tc):
        raise ValueError("faces referem vértices que não existem")

    # monta a malha da TC no formato "novo" do open3d (tensores)
    malha = o3d.t.geometry.TriangleMesh()
    malha.vertex.positions = o3d.core.Tensor(vertices_tc.astype(np.float32))
    malha.triangle.indices = o3d.core.Tensor(faces_tc.astype(np.int32))

    # a "cena" organiza os triângulos para as perguntas serem rápidas
    cena = o3d.t.geometry.RaycastingScene()
    cena.add_triangles(malha)

    # pergunta: a que distância está cada ponto da superfície?
    consulta = o3d.core.Tensor(pontos.astype(np.float32))
    return cena.compute_distance(consulta).numpy().astype(np.float64)


# Resume as distâncias em poucos números (todos em mm, menos as frações).
def resumo_distancias(distancias):
    distancias = np.asarray(distancias, dtype=np.float64)
    if distancias.ndim != 1 or len(distancias) == 0:
        raise ValueError("distancias tem de ser um vetor não vazio")
    return {
        "mediana_mm": float(np.median(distancias)),             # o ponto "típico"
        "rms_mm": float(np.sqrt((distancias ** 2).mean())),    # média que castiga os grandes
        "p95_mm": float(np.percentile(distancias, 95)),        # 95% dos pontos estão abaixo disto
        "hausdorff_mm": float(distancias.max()),               # o pior ponto; Hausdorff só num sentido (scan -> TC)
        "fracao_ate_2mm": float((distancias <= 2).mean()),     # fração (0 a 1) de pontos "verdes"
        "fracao_ate_5mm": float((distancias <= 5).mean()),
    }
