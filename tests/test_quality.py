"""
testes da funcao de qualidade, com casos em que sabemos a resposta

uso:  python -m tests.test_quality
"""
import numpy as np
import trimesh

from pipeline.quality import avaliar
from pipeline.transforms import aplicar, construir


def verificar(nome, obtido, esperado, tolerancia=1e-6):
    ok = np.allclose(obtido, esperado, atol=tolerancia)
    print(f"{'OK   ' if ok else 'FALHA'} {nome}: obtido {obtido:.4f}, esperado {float(esperado):.4f}")
    return ok


esfera = trimesh.creation.icosphere(subdivisions=5, radius=100).vertices
# Uma esfera de 10 cm de raio, com ~10 mil pontos, faz de "TC" e de "scan".
identidade = construir()
resultados = []

r = avaliar(identidade, esfera, esfera, limiar_mm=5)
resultados.append(verificar("esfera contra si própria: tudo encostado", r["fitness"], 1.0))
resultados.append(verificar("esfera contra si própria: distância 0", r["rmse_mm"], 0.0))

r = avaliar(construir(translacao_mm=(300, 0, 0)), esfera, esfera, limiar_mm=5)
resultados.append(verificar("afastada 300 mm: nada encostado", r["fitness"], 0.0))

movimento = construir((20, -10, 5), (30, 40, -15))
esfera_mexida = aplicar(movimento, esfera)
r = avaliar(np.linalg.inv(movimento), esfera_mexida, esfera, limiar_mm=5)
resultados.append(verificar("mexida e posta de volta: tudo encostado", r["fitness"], 1.0))
# np.linalg.inv = a matriz inversa = o movimento "ao contrário". Mexer e desmexer = ficar igual.

longe = esfera + [0, 0, 1000]
r = avaliar(identidade, np.vstack([esfera, longe]), esfera, limiar_mm=5)
resultados.append(verificar("metade dos pontos sem par: fitness 0,5", r["fitness"], 0.5))
resultados.append(verificar("metade sem par: a distância só conta os encostados", r["rmse_mm"], 0.0))
# Um "scan" com o dobro da área: metade é a esfera, a outra metade está a 1 m.
# Simula a parte do scan que a TC não tem.

print(f"\n{sum(resultados)} de {len(resultados)} testes passaram")