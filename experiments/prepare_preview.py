"""
le as duas peles e subamostra-as com o mesmo voxel, para comparar densidades

uso:  python -m experiments.prepare_preview
      python -m experiments.prepare_preview --voxel 5
"""
import argparse

import numpy as np
import trimesh
from scipy.spatial import cKDTree

from pipeline.scan_io import ler_scan
from pipeline.prepare import (subamostrar, calcular_normais, 
                            tamanhos_das_pecas, fracao_para_fora, calcular_curvatura)


def distancia_tipica(pontos):
    """Distância mediana de cada ponto ao seu vizinho mais próximo (em mm)."""
    distancias, _ = cKDTree(pontos).query(pontos, k=2)
    return float(np.median(distancias[:, 1]))
    # k=2 porque o vizinho mais próximo de cada ponto é... ele próprio (distância 0).
    # O [:, 1] fica com o segundo, que é o vizinho verdadeiro.


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--stl_tc", default=r"C:\IML\resultados\pele_tc_-500HU_passo1_sem_mesa.stl")
    parser.add_argument("--obj", default=r"C:\IML\teste1\scan_teste1.obj")
    parser.add_argument("--voxel", type=float, default=3.0, help="lado do cubo em mm")
    args = parser.parse_args()

    malha_tc = trimesh.load(args.stl_tc, process=False)
    malha_tc.merge_vertices()
    # O STL repete os cantos de cada triângulo; isto junta os repetidos
    # (a forma não muda) para os triângulos voltarem a "tocar-se".
    scan = ler_scan(args.obj)
    malha_scan = trimesh.Trimesh(scan["vertices"], scan["faces"], process=False)
    # Pomos as duas no mesmo formato (trimesh), que calcula as normais
    # a partir dos triângulos com .vertex_normals.

    for nome, malha in (("TC", malha_tc), ("Scan", malha_scan)):
        pecas = tamanhos_das_pecas(malha)
        print(f"{nome:5} {len(pecas)} peças | maior: {pecas[0]:,} triângulos | "
              f"seguintes: {list(pecas[1:6])} | fora da maior: {pecas[1:].sum() / pecas.sum():.2%}")
    print()

    for nome, malha in (("TC", malha_tc), ("Scan", malha_scan)):
        pontos = malha.vertices
        reduzidos = subamostrar(pontos, args.voxel)
        normais = calcular_normais(reduzidos, args.voxel, malha.vertices, malha.vertex_normals)
        curvatura, raio = calcular_curvatura(reduzidos)
        print(f"{nome:5} {len(pontos):>10,} pontos (vizinho a {distancia_tipica(pontos):.2f} mm)"
              f"  ->  {len(reduzidos):>8,} pontos (vizinho a {distancia_tipica(reduzidos):.2f} mm)"
              f"  |  normais para fora: {fracao_para_fora(reduzidos, normais):.0%})"
              f"  |  curvatura mediana {np.median(curvatura):.4f}, p95 {np.percentile(curvatura, 95):.4f} (raio {raio:.1f} mm)")



if __name__ == "__main__":
    main()