r"""
mede a distancia do scan ja alinhado a pele da tc (le os dois stl ja gravados)
nao alinha nada: so avalia um resultado que ja existe

uso:  python -m experiments.measure_distances
      python -m experiments.measure_distances --stl_scan C:\IML\resultados\outro.stl
"""
import argparse
import time

import trimesh

from pipeline.distances import distancia_a_superficie, resumo_distancias


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--stl_tc", default=r"C:\IML\resultados\pele_tc_-500HU_passo1_sem_mesa.stl")
    parser.add_argument("--stl_scan", default=r"C:\IML\resultados\scan_alinhado_pca_p2p.stl")
    args = parser.parse_args()

    malha_tc = trimesh.load(args.stl_tc, process=False)
    scan = trimesh.load(args.stl_scan, process=True)
    # O STL não partilha vértices: cada triângulo traz os seus 3, repetidos.
    # process=True junta os repetidos -> cada ponto da pele conta uma vez só.
    print(f"TC: {len(malha_tc.faces)} triângulos | scan: {len(scan.vertices)} vértices")

    inicio = time.time()
    d = distancia_a_superficie(scan.vertices, malha_tc.vertices, malha_tc.faces)
    res = resumo_distancias(d)
    print(f"Distâncias scan -> pele da TC ({time.time() - inicio:.0f} s):")
    print(f"  mediana {res['mediana_mm']:.1f} mm | RMS {res['rms_mm']:.1f} mm | "
          f"P95 {res['p95_mm']:.1f} mm | máximo {res['hausdorff_mm']:.1f} mm")
    print(f"  até 2 mm: {res['fracao_ate_2mm']:.1%} | até 5 mm: {res['fracao_ate_5mm']:.1%}")


if __name__ == "__main__":
    main()