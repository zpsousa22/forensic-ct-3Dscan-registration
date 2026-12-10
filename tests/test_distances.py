"""Testa as distâncias à superfície com uma esfera, onde já sabemos as respostas.

Uso:  python -m tests.test_distances
"""
import numpy as np
import trimesh
from pipeline.distances import distancia_a_superficie, resumo_distancias

esfera = trimesh.creation.icosphere(subdivisions=5, radius=100)

# 1) pontos no eixo z (em cima de um vértice)
pontos = np.array([[0, 0, 103.0],   # 3 mm fora
                   [0, 0, 100.0],   # em cima da pele
                   [0, 0, 90.0]])   # 10 mm dentro
d = distancia_a_superficie(pontos, esfera.vertices, esfera.faces)
print("distancias:", d.round(2))
assert np.allclose(d, [3, 0, 10], atol=0.1)

# 2) ponto no meio de um triângulo, 3 mm para fora:
#    ao triângulo dá 3; ao vértice mais próximo daria mais
centro = esfera.triangles_center[0]
normal = esfera.face_normals[0]
p = centro + 3.0 * normal
d_tri = distancia_a_superficie([p], esfera.vertices, esfera.faces)[0]
d_vert = np.linalg.norm(esfera.vertices - p, axis=1).min()
print(f"meio do triângulo: ao triângulo {d_tri:.3f} mm, ao vértice {d_vert:.3f} mm")
assert abs(d_tri - 3.0) < 0.01
assert d_vert > d_tri + 0.3

# 3) resumo com números feitos à mão
r = resumo_distancias([0.0, 3.0, 10.0])
print("resumo:", r)
assert r["mediana_mm"] == 3.0
assert r["hausdorff_mm"] == 10.0
assert abs(r["fracao_ate_2mm"] - 1 / 3) < 1e-9
assert abs(r["fracao_ate_5mm"] - 2 / 3) < 1e-9

print("OK")
