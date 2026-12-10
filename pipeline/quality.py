"""
Função de qualidade partilhada: depois de alinhar, quão bem encaixam as duas peles?

É aplicada de fora, igual para todos os métodos e com o mesmo limiar. Um fitness alto não prova que o
alinhamento está certo (o scan pode escorregar ao longo de uma superfície e continuar encostado).
"""
import numpy as np
from scipy.spatial import cKDTree

from pipeline.transforms import aplicar


# Move o scan com a matriz e mede quanto ficou encostado à TC.
#
# fitness  = fração dos pontos do scan a menos de limiar_mm da TC
# rmse_mm  = distância típica (RMS) desses pontos encostados
# arvore_tc: opcional; se já existir, reutiliza-se (poupa tempo quando se avalia muitas vezes)
def avaliar(matriz, pontos_scan, pontos_tc, limiar_mm, arvore_tc=None):
    if arvore_tc is None:
        arvore_tc = cKDTree(pontos_tc)

    # distance_upper_bound: sem vizinho a menos do limiar devolve infinito (e não procura mais longe)
    movidos = aplicar(matriz, pontos_scan)
    distancias, _ = arvore_tc.query(movidos, distance_upper_bound=limiar_mm)

    encostados = np.isfinite(distancias)

    fitness = float(encostados.mean())
    if encostados.any():
        rmse = float(np.sqrt((distancias[encostados] ** 2).mean()))
    else:
        rmse = float("inf")

    return {"fitness": fitness, "rmse_mm": rmse, "n_encostados": int(encostados.sum())}
