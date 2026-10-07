"""
corre o alinhamento grosseiro (pca) e grava o scan movido, para ver no slicer

uso:  python -m experiments.run_pca
"""
import argparse
from pathlib import Path

import numpy as np
import trimesh

from pipeline.scan_io import ler_scan
from pipeline.prepare import subamostrar
from pipeline.alignment.coarse_pca import alinhar_pca
from pipeline.transforms import decompor


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--stl_tc", default=r"C:\IML\resultados\pele_tc_-500HU_passo1_sem_mesa.stl")
    parser.add_argument("--obj", default=r"C:\IML\teste1\scan_teste1.obj")
    parser.add_argument("--voxel", type=float, default=3.0)
    parser.add_argument("--limiar", type=float, default=20.0, help="mm; largo, porque o grosseiro ainda está longe")
    parser.add_argument("--pasta_saida", default=r"C:\IML\resultados")
    args = parser.parse_args()

    saida = Path(args.pasta_saida) / "scan_depois_pca.stl"
    if saida.exists():
        raise SystemExit(f"Já existe {saida} - não sobrescrevo.")

    malha_tc = trimesh.load(args.stl_tc, process=False)
    scan = ler_scan(args.obj)
    tc = subamostrar(malha_tc.vertices, args.voxel)
    sc = subamostrar(scan["vertices"], args.voxel)
    # As duas peles simplificadas, com o mesmo voxel.

    matriz, info = alinhar_pca(sc, tc, args.limiar)

    print(f"Tamanhos dos 3 eixos (mm): scan {np.round(info['tamanhos_scan'])} | TC {np.round(info['tamanhos_tc'])}")
    for n, h in enumerate(info["hipoteses"], 1):
        print(f"  hipótese {n}: fitness {h['fitness']:.1%}  RMSE {h['rmse_mm']:.1f} mm")
    print(f"Margem entre a melhor e a segunda: {info['margem_fitness']:.1%}")
    translacao, rotacao = decompor(matriz)
    print(f"Movimento escolhido: {translacao:.0f} mm de translação, {rotacao:.1f}° de rotação")

    malha_scan = trimesh.Trimesh(scan["vertices"], scan["faces"], process=False)
    malha_scan.apply_transform(matriz)
    malha_scan.export(saida)
    # Aplica a matriz ao scan COMPLETO (não ao simplificado) e grava.
    print(f"Gravado: {saida}")


if __name__ == "__main__":
    main()