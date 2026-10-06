"""
funcao de qualidade partilhada: depois de alinhar, quao bem encaixam as duas peles?

e aplicada de fora, igual para todos os metodos, com o mesmo limiar.
fitness alto nao prova que o alinhamento esta certo (o scan pode escorregar
ao longo de uma superficie e continuar encostado).
"""
import numpy as np
from scipy.spatial import cKDTree

from pipeline.transforms import aplicar


def avaliar(matriz, pontos_scan, pontos_tc, limiar_mm, arvore_tc=None):
    """Move o scan com a matriz e mede quanto ficou encostado à TC.

    fitness  = fração dos pontos do scan a menos de limiar_mm da TC
    rmse_mm  = distância típica (RMS) desses pontos encostados
    arvore_tc: opcional; se já existir, reutiliza-se (poupa tempo quando se avalia muitas vezes)
    """
    if arvore_tc is None:
        arvore_tc = cKDTree(pontos_tc)
    # A "árvore" organiza os pontos da TC para encontrar o mais próximo muito depressa.
    # Construí-la demora; por isso deixamos passar uma já feita.

    movidos = aplicar(matriz, pontos_scan)
    distancias, _ = arvore_tc.query(movidos, distance_upper_bound=limiar_mm)
    # Para cada ponto do scan (já movido): distância ao ponto da TC mais próximo.
    # distance_upper_bound: se não houver nenhum a menos do limiar, devolve "infinito"
    # (e é mais rápido, porque não procura mais longe).

    encostados = np.isfinite(distancias)
    # Verdadeiro onde a distância não é infinita = ponto encostado.

    fitness = float(encostados.mean())
    if encostados.any():
        rmse = float(np.sqrt((distancias[encostados] ** 2).mean()))
    else:
        rmse = float("inf")
    # O RMSE só conta os encostados. Se nenhum encostou, não há distância a medir.

    return {"fitness": fitness, "rmse_mm": rmse, "n_encostados": int(encostados.sum())}