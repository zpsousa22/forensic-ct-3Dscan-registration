"""
Amostragem por curvatura (M7): escolhe que pontos do scan entram no ICP; não muda as contas.

O corpo é comprido e quase todo liso: o ICP pode escorregar ao longo dele sem dar por isso. Os pontos curvos
(nariz, orelhas, ombros, joelhos, dedos) seguram o alinhamento. Por isso tira-se uma fração dos pontos ao acaso,
com mais probabilidade de sair os curvos. Faz-se uma vez, antes do ciclo, com semente fixa (reamostrar em cada
volta fazia a convergência andar aos solavancos).
"""
import numpy as np

from pipeline.prepare import calcular_curvatura

FRACAO = 0.25  # fica com 1/4 dos pontos do scan
SEMENTE = 0


# Índices de uma fração dos pontos, tirados ao acaso com mais probabilidade onde a pele é curva.
def amostrar_por_curvatura(pontos, fracao=FRACAO, semente=SEMENTE):
    curvatura, _ = calcular_curvatura(pontos)
    probabilidades = curvatura / curvatura.sum()
    # Cada ponto tem uma probabilidade proporcional à sua curvatura (somam 1).

    quantos = int(round(fracao * len(pontos)))
    gerador = np.random.default_rng(semente)
    escolhidos = gerador.choice(len(pontos), size=quantos, replace=False, p=probabilidades)
    return np.sort(escolhidos)
