r"""
teste (fica em experiments, nao entra na app): tabela de resultados da tese a partir da base de dados.

le os alinhamentos feitos com a escolha automatica (com selection_reason) e, de cada caso, o mais recente
(--todos para todos). so le a bd: nao grava nada nela.

mostra no terminal a escolhida de cada caso, zona e corpo todo lado a lado, e grava numa pasta nova
assets\resultados\<ultimo caso>_<data>_<hora>\ (uma fotografia dos resultados naquele momento):
  escolhidas.csv  -> 1 linha por alinhamento: escolhida, consenso, zona e corpo todo, intervalo, avisos
  tentativas.csv  -> as tentativas todas desses alinhamentos (para boxplots e testes estatisticos)
os csv usam ; e virgula decimal (abrem bem no excel em portugues).

uso (na pasta do projeto):
  python -m experiments.results_table [--todos]
"""
import argparse
import csv
import re
from datetime import datetime
from pathlib import Path

from config import get_connection
from crc.add_asset import get_assets_dir


def _chave_caso(caso):
    """Ordena CASO1, CASO2, …, CASO10 pelo número (e não por texto: CASO10 viria antes de CASO2)."""
    numeros = re.findall(r"\d+", caso or "")
    return (int(numeros[-1]) if numeros else 0, caso or "")


def _metodo_fino(receita):
    return receita.split("+", 1)[1] if receita and "+" in receita else receita


def _num(valor, casas=2):
    """Número para o CSV com vírgula decimal (vazio se não houver)."""
    if valor is None:
        return ""
    return f"{float(valor):.{casas}f}".replace(".", ",")


def _ler(todos):
    conn = get_connection()
    if conn is None:
        raise SystemExit("Não foi possível ligar à base de dados.")
    cursor = conn.cursor(dictionary=True)
    try:
        # Os alinhamentos com escolha automática, com o caso e a zona
        cursor.execute(
            """
                SELECT rr.registration_run_id, rr.run_uuid, rr.started_at, rr.duration_s, rr.interval_ct_scan_min,
                       rr.n_recipes, rr.n_success, rr.has_consensus, rr.selection_reason,
                       k.process_number AS caso,
                       z.right_method, z.left_method, z.warnings AS avisos_zona
                FROM registration_run rr
                JOIN ct c      ON c.ct_id = rr.ct_id
                JOIN asset a   ON a.asset_id = c.asset_id
                JOIN `case` k  ON k.case_id = a.case_id
                LEFT JOIN ct_zone z ON z.ct_zone_id = rr.ct_zone_id
                WHERE rr.selection_reason IS NOT NULL AND rr.status = 'concluido'
                ORDER BY rr.started_at, rr.registration_run_id
            """
        )
        runs = cursor.fetchall()
        if not todos:
            por_caso = {}
            for run in runs:
                por_caso[run["caso"]] = run  # o mais recente fica por cima
            runs = list(por_caso.values())
        runs.sort(key=lambda run: (_chave_caso(run["caso"]), run["started_at"]))

        # As tentativas desses alinhamentos, com as duas avaliações numa linha
        tentativas = []
        for run in runs:
            cursor.execute(
                """
                    SELECT r.registration_id, r.recipe, r.status, r.is_selected, r.fitness_coarse_pct,
                           r.fitness_final_pct, r.rmse_mm, r.overlap_xi_pct, r.duration_s, r.warnings,
                           m.zone, m.points_pct, m.median_mm, m.p95_mm, m.max_mm, m.pct_le_2mm, m.pct_le_5mm
                    FROM registration r
                    LEFT JOIN registration_metric m ON m.registration_id = r.registration_id
                    WHERE r.registration_run_id = %s
                    ORDER BY r.registration_id
                """,
                (run["registration_run_id"],),
            )
            linhas = {}
            for row in cursor.fetchall():
                t = linhas.setdefault(row["registration_id"], {
                    "run": run, "receita": row["recipe"], "estado": row["status"],
                    "escolhida": bool(row["is_selected"]), "fitness_grosseiro": row["fitness_coarse_pct"],
                    "fitness_final": row["fitness_final_pct"], "rmse": row["rmse_mm"], "xi": row["overlap_xi_pct"],
                    "duracao": row["duration_s"], "avisos": row["warnings"], "zona": {}, "scan_todo": {},
                })
                if row["zone"] in ("zona", "scan_todo"):
                    t[row["zone"]] = row
            tentativas.extend(linhas.values())
        return runs, tentativas
    finally:
        cursor.close()
        conn.close()


METRICAS = (("mediana", "median_mm", 2), ("p95", "p95_mm", 1), ("max", "max_mm", 1),
            ("ate2", "pct_le_2mm", 1), ("ate5", "pct_le_5mm", 1))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--todos", action="store_true", help="todos os alinhamentos (por defeito: o mais recente de cada caso)")
    args = parser.parse_args()

    runs, tentativas = _ler(args.todos)
    if not runs:
        raise SystemExit("Ainda não há alinhamentos com escolha automática.")
    escolhidas = [t for t in tentativas if t["escolhida"]]
    escolhida_de = {t["run"]["registration_run_id"]: t for t in escolhidas}

    # 1) No terminal: a escolhida de cada caso, zona e corpo todo lado a lado
    print(f"\n{len(runs)} alinhamento(s) com escolha automática\n")
    cab = (f"{'Caso':<8} {'Escolhida':<15} {'Cons.':<5} | {'ZONA med':>8} {'P95':>6} {'máx':>6} {'≤2':>6} {'≤5':>6} {'pts%':>5}"
           f" | {'TODO med':>8} {'P95':>6} {'máx':>6} {'≤2':>6} {'≤5':>6}")
    print(cab)
    print("-" * len(cab))
    for run in runs:
        t = escolhida_de.get(run["registration_run_id"])
        if t is None:
            print(f"{run['caso']:<8} {'nenhuma':<15} {'—':<5} | {run['selection_reason']}")
            continue
        z, s = t["zona"], t["scan_todo"]
        def f(d, chave, casas):
            return "—" if d.get(chave) is None else f"{float(d[chave]):.{casas}f}"
        print(f"{run['caso']:<8} {t['receita']:<15} {'sim' if run['has_consensus'] else 'não':<5} | "
              f"{f(z, 'median_mm', 2):>8} {f(z, 'p95_mm', 1):>6} {f(z, 'max_mm', 1):>6} {f(z, 'pct_le_2mm', 1):>6} "
              f"{f(z, 'pct_le_5mm', 1):>6} {f(z, 'points_pct', 0):>5} | "
              f"{f(s, 'median_mm', 2):>8} {f(s, 'p95_mm', 1):>6} {f(s, 'max_mm', 1):>6} {f(s, 'pct_le_2mm', 1):>6} "
              f"{f(s, 'pct_le_5mm', 1):>6}")
    print("\nmm (mediana, P95, máx) e % de pontos (≤2, ≤5, pts% = pontos do scan dentro da zona)")

    # 2) A pasta da fotografia: <último caso>_<data>_<hora>
    ultimo = max((run["caso"] for run in runs), key=_chave_caso)
    pasta = Path(get_assets_dir()) / "resultados" / f"{ultimo}_{datetime.now().strftime('%Y-%m-%d_%Hh%M')}"
    pasta.mkdir(parents=True, exist_ok=True)

    # 3) escolhidas.csv
    with open(pasta / "escolhidas.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["caso", "alinhamento", "data", "tentativas_sucesso", "consenso", "escolhida", "metodo_fino",
                    "razao", "zona_pontos_pct"]
                   + [f"zona_{n}" for n, _, _ in METRICAS] + [f"todo_{n}" for n, _, _ in METRICAS]
                   + ["intervalo_tc_scan_min", "duracao_alinhamento_s", "plano_direito", "plano_esquerdo",
                      "avisos_zona"])
        for run in runs:
            t = escolhida_de.get(run["registration_run_id"])
            z = t["zona"] if t else {}
            s = t["scan_todo"] if t else {}
            w.writerow(
                [run["caso"], run["run_uuid"][:8], run["started_at"].strftime("%Y-%m-%d %H:%M"),
                 f"{run['n_success']}/{run['n_recipes']}",
                 "" if run["has_consensus"] is None else ("sim" if run["has_consensus"] else "não"),
                 t["receita"] if t else "", _metodo_fino(t["receita"]) if t else "", run["selection_reason"],
                 _num(z.get("points_pct"), 1)]
                + [_num(z.get(chave), casas) for _, chave, casas in METRICAS]
                + [_num(s.get(chave), casas) for _, chave, casas in METRICAS]
                + [_num(run["interval_ct_scan_min"], 0), _num(run["duration_s"], 0),
                   run["right_method"] or "", run["left_method"] or "",
                   (run["avisos_zona"] or "").replace("\n", " | ")]
            )

    # 4) tentativas.csv
    with open(pasta / "tentativas.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["caso", "alinhamento", "receita", "metodo_fino", "grosseiro", "estado", "escolhida",
                    "fitness_grosseiro_pct", "fitness_final_pct", "rmse_mm", "xi_pct", "duracao_s", "zona_pontos_pct"]
                   + [f"zona_{n}" for n, _, _ in METRICAS] + [f"todo_{n}" for n, _, _ in METRICAS] + ["avisos"])
        for t in tentativas:
            run = t["run"]
            w.writerow(
                [run["caso"], run["run_uuid"][:8], t["receita"], _metodo_fino(t["receita"]),
                 t["receita"].split("+", 1)[0] if t["receita"] else "", t["estado"], "sim" if t["escolhida"] else "",
                 _num(t["fitness_grosseiro"]), _num(t["fitness_final"]), _num(t["rmse"], 3), _num(t["xi"]),
                 _num(t["duracao"], 1), _num(t["zona"].get("points_pct"), 1)]
                + [_num(t["zona"].get(chave), casas) for _, chave, casas in METRICAS]
                + [_num(t["scan_todo"].get(chave), casas) for _, chave, casas in METRICAS]
                + [t["avisos"] or ""]
            )

    print(f"\nGravado em {pasta}\\ (escolhidas.csv, tentativas.csv)")


if __name__ == "__main__":
    main()
