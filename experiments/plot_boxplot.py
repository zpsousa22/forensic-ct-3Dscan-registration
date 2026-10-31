r"""
diagramas de bigodes das distancias scan -> pele da tc, uma caixa por receita
le os _distancias.npy gravados pelo measure_distances; nao mede nada de novo
grava duas figuras:
- classico: bigodes a 1,5 x IQR e pontos soltos (outliers), eixo inteiro
- p5_p95: bigodes nos percentis 5 e 95, sem pontos soltos, eixo cortado

uso:  python -m experiments.plot_boxplot --pasta C:\IML\TESTE_DEMO_RESULTADOS
"""
import argparse
from pathlib import Path

import matplotlib
matplotlib.use("Agg")  # grava imagens sem abrir janelas
import matplotlib.pyplot as plt
import numpy as np

from pipeline.pipelines import RECEITAS

EIXO_MAX_MM = 20.0  # so na versao p5_p95: acima disto as caixas ficavam esmagadas


def desenhar(dados, nomes, caminho, classico):
    """Uma caixa por receita. classico=True: regra 1,5 x IQR; False: P5-P95."""
    fig, ax = plt.subplots(figsize=(10, 6))
    if classico:
        ax.boxplot(dados, tick_labels=nomes, orientation="horizontal", whis=1.5, showfliers=True,
                   flierprops=dict(marker=".", markersize=1, alpha=0.3))
        # whis=1.5: o bigode vai ate ao ultimo ponto a menos de 1,5 x a altura da caixa;
        # o que fica para la e desenhado como um ponto solto.
        titulo = "Caixa: P25-P75, linha: mediana, bigodes: 1,5 x IQR, pontos: fora dos bigodes"
    else:
        ax.boxplot(dados, tick_labels=nomes, orientation="horizontal", whis=(5, 95), showfliers=False)
        # whis=(5, 95): bigodes nos percentis 5 e 95, sem pontos soltos.
        ax.set_xlim(0, EIXO_MAX_MM)
        titulo = "Caixa: P25-P75, linha: mediana, bigodes: P5-P95 (eixo cortado)"
    for limiar in (2, 5):
        ax.axvline(limiar, color="black", linestyle="--", linewidth=1)
    ax.set_xlabel("distância à pele da TC (mm)")
    ax.invert_yaxis() 
    ax.set_title(titulo, fontsize=10)
    fig.tight_layout()
    fig.savefig(caminho, dpi=150)
    plt.close(fig)
    print(f"Gravado: {caminho}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--pasta", required=True)
    args = parser.parse_args()

    pasta = Path(args.pasta)
    saida_classico = pasta / "boxplot_receitas_classico.png"
    saida_p5_p95 = pasta / "boxplot_receitas_p5_p95.png"
    for saida in (saida_classico, saida_p5_p95):
        if saida.exists():
            raise SystemExit(f"Já existe {saida} - não sobrescrevo.")

    nomes, dados = [], []
    for receita in RECEITAS:
        nome = receita.replace("+", "_")
        npy = pasta / nome / f"scan_alinhado_{nome}_distancias.npy"
        if not npy.exists():
            print(f"Aviso: falta {npy} - receita {receita} fica de fora.")
            continue
        nomes.append(receita)
        dados.append(np.load(npy))
    if not dados:
        raise SystemExit("Nenhum ficheiro de distâncias encontrado.")
    print(f"{len(dados)} receitas lidas")

    desenhar(dados, nomes, saida_classico, classico=True)
    desenhar(dados, nomes, saida_p5_p95, classico=False)


if __name__ == "__main__":
    main()