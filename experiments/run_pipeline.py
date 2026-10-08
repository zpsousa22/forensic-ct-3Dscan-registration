"""
corre uma receita sobre o scan e a tc e grava o scan alinhado, para ver no slicer

uso:  python -m experiments.run_pipeline
      python -m experiments.run_pipeline --receita pca+p2p
"""
import argparse
import time
from pathlib import Path

import trimesh

from pipeline.scan_io import ler_scan
from pipeline.pipelines import correr, RECEITAS
from pipeline.transforms import decompor


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--receita", default="pca+p2p", choices=list(RECEITAS))
    # choices = só aceita nomes de receitas que existam.
    parser.add_argument("--stl_tc", default=r"C:\IML\resultados\pele_tc_-500HU_passo1_sem_mesa.stl")
    parser.add_argument("--obj", default=r"C:\IML\teste1\scan_teste1.obj")
    parser.add_argument("--pasta_saida", default=r"C:\IML\resultados")
    args = parser.parse_args()

    saida = Path(args.pasta_saida) / f"scan_alinhado_{args.receita.replace('+', '_')}.stl"
    if saida.exists():
        raise SystemExit(f"Já existe {saida} - não sobrescrevo.")

    malha_tc = trimesh.load(args.stl_tc, process=False)
    scan = ler_scan(args.obj)
    malha_scan = trimesh.Trimesh(scan["vertices"], scan["faces"], process=False)
    # As normais do scan calculam-se a partir dos triângulos (o OBJ do Artec não as traz)

    inicio = time.time()
    r = correr(args.receita, scan["vertices"], malha_tc.vertices, normais_vertices_tc=malha_tc.vertex_normals, normais_vertices_scan=malha_scan.vertex_normals)
    print(f"Receita {r['receita']} (versão {r['versao']}) em {time.time() - inicio:.0f} s")

    q = r["qualidade_grosseira"]
    print(f"  Grosseiro: fitness {q['fitness']:.1%} a {r['parametros']['limiar_grosseiro_mm']:.0f} mm")
    f = r["info_fino"]
    print(f"  Fino: {f['iteracoes']} iterações, parou por: {f['motivo_paragem']}")
    q = r["qualidade_final"]
    print(f"  Final: fitness {q['fitness']:.1%} a {r['parametros']['limiar_qualidade_mm']:.0f} mm, "
          f"RMSE {q['rmse_mm']:.2f} mm")
    t, rot = decompor(r["matriz"])
    print(f"  Movimento total: {t:.0f} mm, {rot:.1f}°")

    malha = trimesh.Trimesh(scan["vertices"], scan["faces"], process=False)
    malha.apply_transform(r["matriz"])
    malha.export(saida)
    # A matriz calculada com as peles simplificadas aplica-se ao scan COMPLETO.
    print(f"Gravado: {saida}")
    print(f"  Sobreposição estimada (xi): {r['xi_final']:.0%} dos pares")


if __name__ == "__main__":
    main()