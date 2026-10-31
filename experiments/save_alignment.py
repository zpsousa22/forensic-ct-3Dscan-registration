"""
grava UM alinhamento na BD sem passar pela interface - SO PARA TESTE (passo 2b)
testa o caminho todo que o botao "Alinhar" vai fazer no passo 3:
entradas da BD -> pele da TC -> scan -> receita -> JSON + registration + registration_metric

uso:  python -m experiments.save_alignment --ct 9 --scan 5
      python -m experiments.save_alignment --ct 9 --scan 5 --receita pca+p2p
"""
import argparse
import time
from uuid import uuid4

from auth import set_current_user
from crc.operator import get_or_create_operator_for_user
from crc.registration import get_alignment_inputs, save_alignment_result
from pipeline.ct_io import listar_series
from pipeline.scan_io import ler_scan
from pipeline.align import pele_da_tc, alinhar
from pipeline.pipelines import RECEITAS

ADMIN_USER_ID = 1


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--ct", type=int, required=True)
    parser.add_argument("--scan", type=int, required=True)
    parser.add_argument("--receita", default="fpfh+gicp", choices=list(RECEITAS))
    args = parser.parse_args()

    # Este script corre fora da app, por isso nao ha login: preenche a sessao como o login faria
    # (o save verifica a permissao assets_editar). Na app, a sessao ja vem do login.
    set_current_user(ADMIN_USER_ID, "admin", 1)
    operator_id = get_or_create_operator_for_user(ADMIN_USER_ID)
    if operator_id is None:
        raise SystemExit("Não foi possível obter o operador do admin.")

    # 1) O que a BD sabe deste par TC + scan
    inputs, erro = get_alignment_inputs(args.ct, args.scan)
    if erro:
        raise SystemExit(erro)
    print(f"Caso {inputs['process_number']} | série {inputs['ct_series_id']} | "
          f"intervalo TC -> scan: {inputs['interval_min']} min | operador {operator_id}")

    # 2) A pele da TC (se o STL já existir lê-o, senão calcula-o e grava-o)
    inicio = time.time()
    series = listar_series(inputs["ct_folder"])
    if inputs["series_uid"] not in series:
        raise SystemExit("A série de superfície não está na pasta da TC.")
    malha_tc = pele_da_tc(series[inputs["series_uid"]]["ficheiros"], inputs["skin_stl"])
    print(f"Pele da TC: {len(malha_tc.faces)} triângulos ({time.time() - inicio:.0f} s)")

    # 3) O scan, lido como nos scripts (OBJ + MTL + PNG verificados)
    inicio = time.time()
    scan = ler_scan(inputs["scan_obj"])
    print(f"Scan: {len(scan['vertices'])} vértices ({time.time() - inicio:.0f} s)")

    # 4) A receita + distâncias no scan todo
    resultado = alinhar(args.receita, malha_tc, scan)
    print(f"Receita {args.receita}: {resultado['status']} em {resultado['duracao_s']:.0f} s")
    for aviso in resultado["avisos"]:
        print(f"  aviso: {aviso}")
    if resultado["status"] == "sucesso":
        m = resultado["scan_todo"]
        print(f"  fitness final {resultado['fitness_final']:.1%} | RMSE {resultado['rmse_mm']:.2f} mm | "
              f"xi {resultado['xi']:.0%}")
        print(f"  mediana {m['mediana_mm']:.2f} mm | P95 {m['p95_mm']:.1f} mm | "
              f"até 2 mm {m['ate_2mm_pct']:.1f} % | até 5 mm {m['ate_5mm_pct']:.1f} %")

    # 5) Gravar (JSON + registration + registration_metric + audit)
    run_id = str(uuid4())
    ok, erro, registration_id = save_alignment_result(run_id, inputs, resultado, operator_id)
    if not ok:
        raise SystemExit(f"Não gravou: {erro}")
    print(f"Gravado: registration_id {registration_id}, run {run_id[:8]}")


if __name__ == "__main__":
    main()
