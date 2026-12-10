r"""
teste (fica em experiments, nao entra na app): tabela de resultados da tese a partir da base de dados.

le os alinhamentos feitos com a escolha automatica (com selection_reason) e, de cada caso, o mais recente
(--todos para todos). so le a bd: nao grava nada nela.

mostra no terminal a escolhida de cada caso, zona e corpo todo lado a lado, e grava numa pasta nova
assets\resultados\<ultimo caso>_<data>_<hora>\ (uma fotografia dos resultados naquele momento):
  escolhidas.csv  -> 1 linha por alinhamento: escolhida, consenso, zona e corpo todo, intervalo, avisos
  tentativas.csv  -> as tentativas todas desses alinhamentos (para boxplots e testes estatisticos), com o
                     motivo de paragem do icp (lido do json de cada tentativa) e a distancia a escolhida
  deslocamentos.csv -> quanto o scan muda de sitio entre cada par de tentativas (rms, mm, so na zona):
                     a mesma conta do consenso (pipeline/selection.py). obriga a ler o scan de cada caso
                     (~40 s por caso); --rapido salta esta parte
os csv usam ; e virgula decimal (abrem bem no excel em portugues).

uso (na pasta do projeto):
  python -m experiments.results_table [--todos] [--rapido] [--sem-exclusoes]

CASO1 e CASO2 (desenvolvimento) e CASO7 (excluido pelo protocolo) ficam de fora (--sem-exclusoes para os ver).
A zona de cada caso aparece como automatica ou manual (CASO15 e CASO26): nos CSV, coluna zona_tipo, para os
resultados da zona manual irem para uma linha a parte, fora dos agregados.
"""
import argparse
import csv
import json
import re
from datetime import datetime
from itertools import combinations
from pathlib import Path

import numpy as np

from config import get_connection
from crc.add_asset import get_assets_dir, get_project_root


# Fora da tabela dos resultados: desenvolvimento (CASO1, CASO2) e excluido pelo protocolo (CASO7)
EXCLUIDOS = {"CASO1", "CASO2", "CASO7"}


def _zona_tipo(run):
    """"manual" se a zona foi definida a mao (metodo "manual" nos dois planos), senao "automatica"."""
    return "manual" if "manual" in (run["right_method"], run["left_method"]) else "automatica"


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


def _matriz(valor):
    """A matriz 4x4 da tentativa, guardada na BD como JSON (vazia nas que falharam)."""
    if valor is None:
        return None
    if isinstance(valor, (bytes, bytearray)):
        valor = valor.decode("utf-8")
    return np.array(json.loads(valor) if isinstance(valor, str) else valor, dtype=np.float64)


def _motivo_paragem(json_link):
    """Porque é que o ICP parou, lido do JSON da tentativa (não está na BD).
    Nos alinhamentos novos está em resultado.motivo_paragem; nos de antes, em resultado.detalhe.info_fino."""
    if not json_link:
        return None
    caminho = Path(get_project_root()) / json_link
    try:
        resultado = json.loads(caminho.read_text(encoding="utf-8")).get("resultado", {})
    except Exception:
        return None
    return resultado.get("motivo_paragem") or resultado.get("detalhe", {}).get("info_fino", {}).get("motivo_paragem")


def _deslocamentos(run, tentativas_run):
    """Quanto o scan muda de sítio entre cada par de tentativas com sucesso (RMS, mm, nos pontos do scan que
    caem na zona com a matriz da primeira do par) — a conta do consenso. Devolve [(receita a, receita b, mm)]."""
    from pipeline.scan_io import ler_scan
    from pipeline.zone import na_zona
    from pipeline.transforms import aplicar, deslocamento_rms
    import trimesh

    if not run["zona_completa"]:
        return []
    zona = {"completa": True, "z_crista_mm": float(run["crest_z_mm"]),
            "x_direita_mm": float(run["right_x_mm"]), "x_esquerda_mm": float(run["left_x_mm"])}
    com_matriz = [t for t in tentativas_run if t["estado"] == "sucesso" and t["matriz"] is not None]
    if len(com_matriz) < 2:
        return []
    scan = ler_scan(Path(get_project_root()) / run["scan_link"])
    pontos = trimesh.Trimesh(scan["vertices"], scan["faces"], process=True).vertices
    # process=True junta os vértices repetidos (costuras da textura), como na escolha

    pares = []
    for a, b in combinations(com_matriz, 2):
        dentro = na_zona(aplicar(a["matriz"], pontos), zona)
        pares.append((a["receita"], b["receita"], deslocamento_rms(a["matriz"], b["matriz"], pontos[dentro])))
    return pares


def _ler(todos, sem_exclusoes=False):
    conn = get_connection()
    if conn is None:
        raise SystemExit("Não foi possível ligar à base de dados.")
    cursor = conn.cursor(dictionary=True)
    try:
        # Os alinhamentos com escolha automática, com o caso e a zona.
        # O intervalo TC -> scan calcula-se aqui, a partir da TC (série da pele) e do scan como estão agora na BD,
        # e não se lê do alinhamento (interval_ct_scan_min fica gravado no momento em que se alinha: se a hora
        # ou a data do scan forem corrigidas depois, o valor gravado fica desatualizado). Mesma conta da app.
        cursor.execute(
            """
                SELECT rr.registration_run_id, rr.run_uuid, rr.started_at, rr.duration_s,
                       ROUND(TIMESTAMPDIFF(SECOND, cs.acquisition_datetime,
                                           TIMESTAMP(sa.date, s.scan_start_time)) / 60) AS interval_ct_scan_min,
                       rr.n_recipes, rr.n_success, rr.has_consensus, rr.selection_reason,
                       k.process_number AS caso, s.link AS scan_link,
                       z.right_method, z.left_method, z.warnings AS avisos_zona,
                       z.complete AS zona_completa, z.crest_z_mm, z.right_x_mm, z.left_x_mm
                FROM registration_run rr
                JOIN scan s    ON s.scan_id = rr.scan_id
                JOIN ct c      ON c.ct_id = rr.ct_id
                JOIN asset a   ON a.asset_id = c.asset_id
                JOIN `case` k  ON k.case_id = a.case_id
                JOIN asset sa  ON sa.asset_id = s.asset_id
                LEFT JOIN ct_series cs ON cs.ct_series_id = rr.ct_series_id
                LEFT JOIN ct_zone z ON z.ct_zone_id = rr.ct_zone_id
                WHERE rr.selection_reason IS NOT NULL AND rr.status = 'concluido'
                ORDER BY rr.started_at, rr.registration_run_id
            """
        )
        runs = cursor.fetchall()
        if not sem_exclusoes:
            runs = [run for run in runs if run["caso"] not in EXCLUIDOS]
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
                           r.link AS json_link, r.transform_matrix,
                           m.zone, m.points_pct, m.median_mm, m.rms_mm, m.p95_mm, m.max_mm, m.pct_le_2mm, m.pct_le_5mm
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
                    "matriz": _matriz(row["transform_matrix"]), "motivo_paragem": _motivo_paragem(row["json_link"]),
                    "dist_escolhida": None,
                })
                if row["zone"] in ("zona", "scan_todo"):
                    t[row["zone"]] = row
            tentativas.extend(linhas.values())
        return runs, tentativas
    finally:
        cursor.close()
        conn.close()


METRICAS = (("mediana", "median_mm", 2), ("rms", "rms_mm", 2), ("p95", "p95_mm", 1), ("max", "max_mm", 1),
            ("ate2", "pct_le_2mm", 1), ("ate5", "pct_le_5mm", 1))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--todos", action="store_true", help="todos os alinhamentos (por defeito: o mais recente de cada caso)")
    parser.add_argument("--sem-exclusoes", action="store_true", help="inclui CASO1, CASO2 e CASO7")
    parser.add_argument("--rapido", action="store_true", help="sem os deslocamentos (não lê os scans)")
    args = parser.parse_args()

    runs, tentativas = _ler(args.todos, args.sem_exclusoes)
    if not runs:
        raise SystemExit("Ainda não há alinhamentos com escolha automática.")
    escolhidas = [t for t in tentativas if t["escolhida"]]
    escolhida_de = {t["run"]["registration_run_id"]: t for t in escolhidas}

    # Deslocamentos entre tentativas (lê o scan de cada caso: ~40 s por caso)
    deslocamentos = []
    if not args.rapido:
        for run in runs:
            print(f"A calcular os deslocamentos do {run['caso']} (a ler o scan)…")
            tentativas_run = [t for t in tentativas if t["run"] is run]
            try:
                pares = _deslocamentos(run, tentativas_run)
            except Exception as e:
                print(f"  não deu: {e}")
                continue
            escolhida = escolhida_de.get(run["registration_run_id"])
            for a, b, mm in pares:
                deslocamentos.append((run, a, b, mm))
                if escolhida is not None and escolhida["receita"] in (a, b):
                    outra = b if a == escolhida["receita"] else a
                    for t in tentativas_run:
                        if t["receita"] == outra:
                            t["dist_escolhida"] = mm
            if escolhida is not None:
                escolhida["dist_escolhida"] = 0.0

    # 1) No terminal: a escolhida de cada caso, zona e corpo todo lado a lado
    print(f"\n{len(runs)} alinhamento(s) com escolha automática\n")
    cab = (f"{'Caso':<8} {'Zona':<4} {'Escolhida':<15} {'Cons.':<5} | {'ZONA med':>8} {'RMS':>5} {'P95':>6} {'máx':>6} {'≤2':>6} {'≤5':>6}"
           f" {'pts%':>5} | {'TODO med':>8} {'RMS':>5} {'P95':>6} {'máx':>6} {'≤2':>6} {'≤5':>6}")
    print(cab)
    print("-" * len(cab))
    for run in runs:
        t = escolhida_de.get(run["registration_run_id"])
        if t is None:
            print(f"{run['caso']:<8} {'M' if _zona_tipo(run) == 'manual' else '':<4} {'nenhuma':<15} {'—':<5} | {run['selection_reason']}")
            continue
        z, s = t["zona"], t["scan_todo"]
        def f(d, chave, casas):
            return "—" if d.get(chave) is None else f"{float(d[chave]):.{casas}f}"
        print(f"{run['caso']:<8} {'M' if _zona_tipo(run) == 'manual' else '':<4} {t['receita']:<15} {'sim' if run['has_consensus'] else 'não':<5} | "
              f"{f(z, 'median_mm', 2):>8} {f(z, 'rms_mm', 2):>5} {f(z, 'p95_mm', 1):>6} {f(z, 'max_mm', 1):>6} "
              f"{f(z, 'pct_le_2mm', 1):>6} {f(z, 'pct_le_5mm', 1):>6} {f(z, 'points_pct', 0):>5} | "
              f"{f(s, 'median_mm', 2):>8} {f(s, 'rms_mm', 2):>5} {f(s, 'p95_mm', 1):>6} {f(s, 'max_mm', 1):>6} "
              f"{f(s, 'pct_le_2mm', 1):>6} {f(s, 'pct_le_5mm', 1):>6}")
    print("\nmm (mediana, RMS, P95, máx) e % de pontos (≤2, ≤5, pts% = pontos do scan dentro da zona)")
    print("Zona M = definida manualmente: reportar à parte, fora dos agregados da zona automática")
    n_auto = sum(1 for run in runs if _zona_tipo(run) == "automatica")
    print(f"{n_auto} com zona automática, {len(runs) - n_auto} com zona manual")

    # As tentativas de cada caso: quanto cada uma está desviada da escolhida (a base do consenso)
    for run in runs:
        print(f"\n{run['caso']} ({run['run_uuid'][:8]}) — tentativas")
        print(f"  {'Receita':<15} {'Estado':<8} {'Zona med':>8} {'≤5':>6} {'Dist. escolhida':>16}  ICP parou por")
        for t in (t for t in tentativas if t["run"] is run):
            z = t["zona"]
            med = "—" if z.get("median_mm") is None else f"{float(z['median_mm']):.2f}"
            ate5 = "—" if z.get("pct_le_5mm") is None else f"{float(z['pct_le_5mm']):.1f}"
            dist = "—" if t["dist_escolhida"] is None else f"{t['dist_escolhida']:.2f} mm"
            marca = " ◀ escolhida" if t["escolhida"] else ""
            print(f"  {t['receita']:<15} {t['estado']:<8} {med:>8} {ate5:>6} {dist:>16}  {t['motivo_paragem'] or '—'}{marca}")

    # 2) A pasta da fotografia: <último caso>_<data>_<hora>
    ultimo = max((run["caso"] for run in runs), key=_chave_caso)
    pasta = Path(get_assets_dir()) / "resultados" / f"{ultimo}_{datetime.now().strftime('%Y-%m-%d_%Hh%M')}"
    pasta.mkdir(parents=True, exist_ok=True)

    # 3) escolhidas.csv
    with open(pasta / "escolhidas.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["caso", "zona_tipo", "alinhamento", "data", "tentativas_sucesso", "consenso", "escolhida", "metodo_fino",
                    "razao", "zona_pontos_pct"]
                   + [f"zona_{n}" for n, _, _ in METRICAS] + [f"todo_{n}" for n, _, _ in METRICAS]
                   + ["intervalo_tc_scan_min", "duracao_alinhamento_s", "plano_direito", "plano_esquerdo",
                      "avisos_zona"])
        for run in runs:
            t = escolhida_de.get(run["registration_run_id"])
            z = t["zona"] if t else {}
            s = t["scan_todo"] if t else {}
            w.writerow(
                [run["caso"], _zona_tipo(run), run["run_uuid"][:8], run["started_at"].strftime("%Y-%m-%d %H:%M"),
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
        w.writerow(["caso", "zona_tipo", "alinhamento", "receita", "metodo_fino", "grosseiro", "estado", "escolhida",
                    "dist_escolhida_mm", "motivo_paragem_icp",
                    "fitness_grosseiro_pct", "fitness_final_pct", "rmse_mm", "xi_pct", "duracao_s", "zona_pontos_pct"]
                   + [f"zona_{n}" for n, _, _ in METRICAS] + [f"todo_{n}" for n, _, _ in METRICAS] + ["avisos"])
        for t in tentativas:
            run = t["run"]
            w.writerow(
                [run["caso"], _zona_tipo(run), run["run_uuid"][:8], t["receita"], _metodo_fino(t["receita"]),
                 t["receita"].split("+", 1)[0] if t["receita"] else "", t["estado"], "sim" if t["escolhida"] else "",
                 _num(t["dist_escolhida"]), t["motivo_paragem"] or "",
                 _num(t["fitness_grosseiro"]), _num(t["fitness_final"]), _num(t["rmse"], 3), _num(t["xi"]),
                 _num(t["duracao"], 1), _num(t["zona"].get("points_pct"), 1)]
                + [_num(t["zona"].get(chave), casas) for _, chave, casas in METRICAS]
                + [_num(t["scan_todo"].get(chave), casas) for _, chave, casas in METRICAS]
                + [t["avisos"] or ""]
            )

    # 5) deslocamentos.csv
    if deslocamentos:
        with open(pasta / "deslocamentos.csv", "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f, delimiter=";")
            w.writerow(["caso", "alinhamento", "receita_a", "receita_b", "deslocamento_rms_mm", "consenso_ate_2mm"])
            for run, a, b, mm in deslocamentos:
                w.writerow([run["caso"], run["run_uuid"][:8], a, b, _num(mm), "sim" if mm <= 2 else "não"])

    ficheiros = "escolhidas.csv, tentativas.csv" + (", deslocamentos.csv" if deslocamentos else "")
    print(f"\nGravado em {pasta}\\ ({ficheiros})")


if __name__ == "__main__":
    main()
