r"""
mede a distancia do scan ja alinhado a pele da tc e mostra-a:
- imprime o resumo
- grava o scan pintado (ply com cor por vertice): abrir no meshlab ou no slicer
- grava o histograma das distancias (png)
nao alinha nada: so avalia um resultado que ja existe

uso:  python -m experiments.measure_distances
      python -m experiments.measure_distances --stl_scan C:\IML\resultados\outro.stl
"""
import argparse
import time
from pathlib import Path

import matplotlib
matplotlib.use("Agg")  # grava imagens sem abrir janelas
import matplotlib.pyplot as plt
from matplotlib import colormaps
import numpy as np
import trimesh

from pipeline.distances import distancia_a_superficie, resumo_distancias

ESCALA_MAX_MM = 10.0  # escala de cor fixa, igual para todos os metodos
HIST_MAX_MM = 50.0    # no histograma, tudo acima disto vai para a ultima barra


def cores_por_distancia(distancias, max_mm=ESCALA_MAX_MM):
    """Uma cor RGBA (0-255) por ponto: 0 mm verde, 5 mm amarelo, 10 mm ou mais vermelho."""
    fracao = np.clip(np.asarray(distancias) / max_mm, 0, 1)
    return (colormaps["RdYlGn_r"](fracao) * 255).astype(np.uint8)


def gravar_histograma(distancias, caminho):
    """Quantos pontos do scan há em cada fatia de 1 mm de distância."""
    fig, ax = plt.subplots(figsize=(8, 4))
    ax.hist(np.clip(distancias, 0, HIST_MAX_MM), bins=int(HIST_MAX_MM),
            range=(0, HIST_MAX_MM), color="grey")
    for limiar in (2, 5):
        ax.axvline(limiar, color="black", linestyle="--", linewidth=1)
    ax.set_xlabel(f"distância à pele da TC (mm) — última barra = {HIST_MAX_MM:.0f} mm ou mais")
    ax.set_ylabel("nº de pontos do scan")
    fig.tight_layout()
    fig.savefig(caminho, dpi=150)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--stl_tc", default=r"C:\IML\resultados\pele_tc_-500HU_passo1_sem_mesa.stl")
    parser.add_argument("--stl_scan", default=r"C:\IML\resultados\scan_alinhado_pca_p2p.stl")
    args = parser.parse_args()

    stl_scan = Path(args.stl_scan)
    saida_ply = stl_scan.with_name(stl_scan.stem + "_distancias.ply")
    saida_png = stl_scan.with_name(stl_scan.stem + "_histograma.png")
    saida_npy = stl_scan.with_name(stl_scan.stem + "_distancias.npy")
    for saida in (saida_ply, saida_png, saida_npy):
        if saida.exists():
            raise SystemExit(f"Já existe {saida} - não sobrescrevo.")
    # Verifica antes de fazer o trabalho pesado, para não medir tudo e só depois recusar.

    malha_tc = trimesh.load(args.stl_tc, process=False)
    scan = trimesh.load(stl_scan, process=True)
    # process=True junta os vértices repetidos do STL -> cada ponto conta uma vez.
    print(f"TC: {len(malha_tc.faces)} triângulos | scan: {len(scan.vertices)} vértices")

    inicio = time.time()
    d = distancia_a_superficie(scan.vertices, malha_tc.vertices, malha_tc.faces)
    np.save(saida_npy, d.astype(np.float32))
    # Distâncias armazenadas, uma por vértice do scan para os boxplots lerem sem medir outra ve
    res = resumo_distancias(d)
    print(f"Distâncias scan -> pele da TC ({time.time() - inicio:.0f} s):")
    print(f"  mediana {res['mediana_mm']:.1f} mm | RMS {res['rms_mm']:.1f} mm | "
          f"P95 {res['p95_mm']:.1f} mm | máximo {res['hausdorff_mm']:.1f} mm")
    print(f"  até 2 mm: {res['fracao_ate_2mm']:.1%} | até 5 mm: {res['fracao_ate_5mm']:.1%}")

    pintado = trimesh.Trimesh(scan.vertices, scan.faces,
                              vertex_colors=cores_por_distancia(d), process=False)
    pintado.export(saida_ply)
    gravar_histograma(d, saida_png)
    print(f"Gravado: {saida_ply}")
    print(f"Gravado: {saida_png}")
    print(f"Gravado: {saida_npy}")


if __name__ == "__main__":
    main()