"""
mostra o mapa de presenca (em que fracao dos cortes cada pixel esta acima do limiar)
serve para ver se a mesa se distingue do corpo antes de a tentar remover

uso:  python -m experiments.show_presence_map
"""
import argparse # biblioteca que permite ler argumentos da linha de comandos
from pathlib import Path

import matplotlib.pyplot as plt

from pipeline.ct_io import listar_series, ler_volume
from pipeline.surface import mapa_presenca


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--ct", default=r"C:\IML\CT")
    parser.add_argument("--serie", default="Corpo Inteiro PM")
    parser.add_argument("--limiar", type=float, default=-500)
    parser.add_argument("--pasta_saida", default=r"C:\IML\resultados")
    args = parser.parse_args()

    series = listar_series(args.ct)
    serie = [s for s in series.values() if s["descricao"] == args.serie][0]
    volume = ler_volume(serie["ficheiros"])
    mapa = mapa_presenca(volume, args.limiar)

    fig, ax = plt.subplots(figsize=(8, 8))
    imagem = ax.imshow(mapa, cmap="viridis", vmin=0, vmax=1)
    fig.colorbar(imagem, ax=ax, label="fração dos cortes acima do limiar")
    ax.set_title(f"Mapa de presença ({args.limiar:.0f} HU)")
    ax.set_xlabel("coluna (pixel)")
    ax.set_ylabel("linha (pixel)")
    # imshow desenha a imagem; viridis vai de roxo (0 = nunca) a amarelo (1 = sempre).

    saida = Path(args.pasta_saida) / f"mapa_presenca_{args.limiar:.0f}HU.png"
    saida.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(saida, dpi=100)
    print(f"Gravado: {saida}")


if __name__ == "__main__":
    main()