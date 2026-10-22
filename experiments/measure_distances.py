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

from pipeline.distances import distancia_a_superficie, resumo_distancias, plano_coronal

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
    parser.add_argument("--coronal", type=float, default=None,
                        help="ex.: 0.8 = mede só à frente de um plano coronal a 80 %% da espessura do corpo")
    args = parser.parse_args()

    stl_scan = Path(args.stl_scan)
    sufixo = "" if args.coronal is None else f"_coronal{args.coronal * 100:.0f}"
    # Sem --coronal: nomes de sempre. Com --coronal 0.8: tudo acaba em _coronal80, ao lado dos antigos.
    saida_ply = stl_scan.with_name(stl_scan.stem + "_distancias" + sufixo + ".ply")
    saida_png = stl_scan.with_name(stl_scan.stem + "_histograma" + sufixo + ".png")
    saida_npy = stl_scan.with_name(stl_scan.stem + "_distancias" + sufixo + ".npy")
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
    zona = np.ones(len(d), bool)
    if args.coronal is not None:
        y_corte = plano_coronal(malha_tc.vertices, args.coronal)
        zona = scan.vertices[:, 1] < y_corte
        print(f"Zona: à frente do coronal y = {y_corte:.0f} mm ({args.coronal:.0%} da espessura) "
              f"-> {zona.mean():.1%} dos pontos do scan")
    # Sem --coronal a zona é o scan todo.

    res = resumo_distancias(d[zona])
    print(f"Distâncias scan -> pele da TC ({time.time() - inicio:.0f} s):")
    print(f"  mediana {res['mediana_mm']:.1f} mm | RMS {res['rms_mm']:.1f} mm | "
          f"P95 {res['p95_mm']:.1f} mm | máximo {res['hausdorff_mm']:.1f} mm")
    print(f"  até 2 mm: {res['fracao_ate_2mm']:.1%} | até 5 mm: {res['fracao_ate_5mm']:.1%}")

    np.save(saida_npy, d[zona].astype(np.float32))
    # Só as distâncias da zona: o boxplot lê isto tal e qual.
    cores = cores_por_distancia(d)
    cores[~zona] = (160, 160, 160, 255)
    # Fora da zona a cinzento, para se ver no Slicer onde o plano cortou.
    pintado = trimesh.Trimesh(scan.vertices, scan.faces, vertex_colors=cores, process=False)
    pintado.export(saida_ply)
    gravar_histograma(d[zona], saida_png)
    print(f"Gravado: {saida_ply}")
    print(f"Gravado: {saida_png}")
    print(f"Gravado: {saida_npy}")


if __name__ == "__main__":
    main()