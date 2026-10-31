"""
testes das ferramentas de transformacoes, com casos em que sabemos a resposta

uso:  python -m tests.test_transforms
"""
import numpy as np

from pipeline.transforms import aplicar, construir, decompor, deslocamento_rms


def verificar(nome, obtido, esperado, tolerancia=1e-6):
    """Compara o obtido com o esperado e escreve OK ou FALHA."""
    ok = np.allclose(obtido, esperado, atol=tolerancia)
    # allclose = "são iguais, a menos de uma tolerância minúscula" (arredondamentos).
    if np.ndim(obtido) == 0:
        print(f"{'OK   ' if ok else 'FALHA'} {nome}: obtido {obtido:.4f}, esperado {float(esperado):.4f}")
    else:
        print(f"{'OK   ' if ok else 'FALHA'} {nome}")
    return ok


cubo = np.array([[x, y, z] for x in (0, 100) for y in (0, 100) for z in (0, 100)], dtype=float)
# Os 8 cantos de um cubo de 10 cm.

resultados = []

resultados.append(verificar("identidade não mexe nos pontos",
                            aplicar(construir(), cubo), cubo))

resultados.append(verificar("rotação de 90° em z leva (100,0,0) a (0,100,0)",
                            aplicar(construir((0, 0, 90)), np.array([[100.0, 0, 0]])), [[0, 100, 0]]))

resultados.append(verificar("decompor lê de volta 30°",
                            decompor(construir((30, 0, 0)))[1], 30))

resultados.append(verificar("decompor lê de volta 25 mm",
                            decompor(construir(translacao_mm=(15, 20, 0)))[0], 25))
# 15 e 20 dão 25 pelo Pitágoras (o clássico 3-4-5).

resultados.append(verificar("matriz comparada consigo própria = 0 mm",
                            deslocamento_rms(construir((10, 5, 3), (4, 5, 6)),
                                             construir((10, 5, 3), (4, 5, 6)), cubo), 0))

resultados.append(verificar("translação de 10 mm = 10 mm de deslocamento",
                            deslocamento_rms(construir(translacao_mm=(10, 0, 0)), construir(), cubo), 10))

anel = np.array([[1000 * np.cos(a), 1000 * np.sin(a), 0] for a in np.linspace(0, 2 * np.pi, 100)])
# 100 pontos num círculo de 1 m de raio.
resultados.append(verificar("1° a 1 m do eixo = 17,45 mm",
                            deslocamento_rms(construir((0, 0, 1)), construir(), anel),
                            2 * 1000 * np.sin(np.radians(0.5)), 1e-3))
# O exemplo de há pouco: 1 grau, a 1 metro, desloca cerca de 17 mm.

print(f"\n{sum(resultados)} de {len(resultados)} testes passaram")