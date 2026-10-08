"""
amostragem por curvatura (M7): escolhe QUE pontos do scan entram no icp; nao muda as contas.

o corpo e comprido e quase todo liso: o icp pode escorregar ao longo dele sem dar por isso.
os pontos curvos (nariz, orelhas, ombros, joelhos, dedos) seguram o alinhamento.
por isso tira-se uma fracao dos pontos ao calhas, com mais probabilidade de sair os curvos.

faz-se uma vez so, antes do ciclo, com semente fixa (reamostrar em cada volta
fazia a convergencia andar aos solavancos).
"""
import numpy as np

from pipeline.prepare import calcular_curvatura

FRACAO = 0.25  # fica com 1/4 dos pontos do scan
SEMENTE = 0


def amostrar_por_curvatura(pontos, fracao=FRACAO, semente=SEMENTE):
    """Índices de uma fração dos pontos, tirados ao calhas com mais probabilidade onde a pele é curva."""
    curvatura, _ = calcular_curvatura(pontos)
    probabilidades = curvatura / curvatura.sum()
    # Cada ponto tem uma probabilidade proporcional à sua curvatura (somam 1).

    quantos = int(round(fracao * len(pontos)))
    gerador = np.random.default_rng(semente)
    escolhidos = gerador.choice(len(pontos), size=quantos, replace=False, p=probabilidades)
    # replace=False: cada ponto só pode sair uma vez.
    return np.sort(escolhidos)
    # Ordenados só por arrumação (não muda nada nas contas).