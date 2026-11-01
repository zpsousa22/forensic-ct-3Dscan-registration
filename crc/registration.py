import os
import mysql.connector
import re
from auth import get_current_user, get_current_role
from crc.audit import log_audit_event
from crc.permissions import can
from crc.add_asset import get_assets_dir, get_project_root
from pipeline.align import pele_da_tc, alinhar
from pipeline.pipelines import RECEITAS, PIPELINE_VERSION
from pipeline.ct_io import listar_series
from pipeline.scan_io import ler_scan
from uuid import uuid4
from config import get_connection
from crc.utils import ASSET_TABLE, CT_TABLE, SCAN_TABLE, REGISTRATION_TABLE, MODEL_3D_TABLE, OPERATOR_TABLE, CASE_TABLE, CT_SERIES_TABLE, REGISTRATION_METRIC_TABLE, REGISTRATION_RUN_TABLE
import json
from datetime import date, datetime
from pathlib import Path


# Função que devolve todos os CT deste caso, para escolher na registration
def get_available_ct_for_registration(case_id):
    conn = get_connection()
    if conn is None:
        return []

    cursor = conn.cursor()
    try:
        query = f"""
            SELECT c.ct_id, a.date, o.name, c.link
            FROM `{CT_TABLE}` c
            INNER JOIN `{ASSET_TABLE}` a ON a.asset_id = c.asset_id
            INNER JOIN `{OPERATOR_TABLE}` o ON o.operator_id = a.operator_id
            WHERE a.case_id = %s
            ORDER BY a.date DESC, c.ct_id DESC
        """
        cursor.execute(query, (case_id,))
        return cursor.fetchall()
    except Exception as e:
        print("Erro ao listar CT do caso para registration:", e)
        return []
    finally:
        cursor.close()
        conn.close()

# Função que devolve todos os Scan deste caso, para escolher na registration
def get_available_scan_for_registration(case_id):
    conn = get_connection()
    if conn is None:
        return []

    cursor = conn.cursor()
    try:
        query = f"""
            SELECT s.scan_id, a.date, o.name, s.link
            FROM `{SCAN_TABLE}` s
            INNER JOIN `{ASSET_TABLE}` a ON a.asset_id = s.asset_id
            INNER JOIN `{OPERATOR_TABLE}` o ON o.operator_id = a.operator_id
            WHERE a.case_id = %s
            ORDER BY a.date DESC, s.scan_id DESC
        """
        cursor.execute(query, (case_id,))
        return cursor.fetchall()
    except Exception as e:
        print("Erro ao listar scans do caso para registration:", e)
        return []
    finally:
        cursor.close()
        conn.close()

# Função que devolve todas registrations de um caso, para escolher qual dá origem ao Modelo 3D
def get_case_registrations_for_model(case_id):
    conn = get_connection()
    if conn is None:
        return []

    cursor = conn.cursor()
    try:
        query = f"""
            SELECT r.registration_id, r.date, o.name, r.link
            FROM `{REGISTRATION_TABLE}` r
            INNER JOIN `{CT_TABLE}` c ON c.ct_id = r.ct_id
            INNER JOIN `{ASSET_TABLE}` a ON a.asset_id = c.asset_id
            INNER JOIN `{OPERATOR_TABLE}` o ON o.operator_id = r.operator_id
            WHERE a.case_id = %s
            ORDER BY r.date DESC, r.registration_id DESC
        """
        cursor.execute(query, (case_id,))
        return cursor.fetchall()
    except Exception as e:
        print("Erro ao listar registrations do caso para modelo 3D:", e)
        return []
    finally:
        cursor.close()
        conn.close()

# Função que regista um Modelo 3D novo, ligado a uma registration já existente
def insert_model_3d(registration_id, operator_id, date, link, case_id):
    if not can(get_current_role(), "assets_editar"):
        return False, "Não tens permissão para adicionar exames/assets."

    conn = get_connection()
    if conn is None:
        return False, "Não foi possível ligar à base de dados."

    cursor = conn.cursor()
    try:
        cursor.execute(
            f"""
                INSERT INTO `{MODEL_3D_TABLE}` (registration_id, operator_id, date, link)
                VALUES (%s, %s, %s, %s)
            """,
            (registration_id, operator_id, date, link),
        )
        model_3d_id = cursor.lastrowid
        conn.commit()
        log_audit_event(get_current_user(), case_id, f"Modelo 3D criado (registration_id={registration_id})", model_3d_id=model_3d_id)
        return True, None
    except mysql.connector.errors.IntegrityError as e:
        conn.rollback()
        if e.errno == 1452:
            return False, "O alinhamento ou o operador indicado já não existem."
        print("Erro de integridade ao inserir modelo 3D:", e)
        return False, "Não foi possível guardar o Modelo 3D. Verifica os dados introduzidos."
    except mysql.connector.errors.DataError as e:
        conn.rollback()
        match = re.search(r"column '([^']+)'", str(e))
        campo = match.group(1) if match else "um dos campos"
        print("Erro de dados ao inserir modelo 3D:", e)
        return False, f"O campo '{campo}' é demasiado longo ou inválido."
    except Exception as e:
        conn.rollback()
        print("Erro ao inserir modelo 3D:", e)
        return False, "Erro ao inserir o Modelo 3D."
    finally:
        cursor.close()
        conn.close()

#Função que junta tudo o que é preciso para alinhar um par TC + scan: caminhos, série de superfície,
# caso, intervalo TC -> scan e onde guardar a pele. Devolve (dicionário, None) ou (None, mensagem).
def get_alignment_inputs(ct_id, scan_id):
    conn = get_connection()
    if conn is None:
        return None, "Não foi possível ligar à base de dados."

    cursor = conn.cursor()
    try:
        # A TC e o caso a que pertence
        cursor.execute(
            f"""
                SELECT c.link, a.case_id, k.process_number
                FROM `{CT_TABLE}` c
                INNER JOIN `{ASSET_TABLE}` a ON a.asset_id = c.asset_id
                INNER JOIN `{CASE_TABLE}` k ON k.case_id = a.case_id
                WHERE c.ct_id = %s
            """,
            (ct_id,),
        )
        row = cursor.fetchone()
        if row is None:
            return None, "A TC escolhida já não existe."
        ct_link, case_id, process_number = row

        # A série de superfície dessa TC (escolhida automaticamente ao registar)
        cursor.execute(
            f"""
                SELECT ct_series_id, series_uid, acquisition_datetime
                FROM `{CT_SERIES_TABLE}`
                WHERE ct_id = %s AND is_surface_series = 1
            """,
            (ct_id,),
        )
        row = cursor.fetchone()
        if row is None:
            return None, "Esta TC não tem série de superfície. É preciso ler as séries da TC primeiro."
        ct_series_id, series_uid, ct_datetime = row

        # O scan: o OBJ, o dia e a hora de início
        cursor.execute(
            f"""
                SELECT s.link, a.date, s.scan_start_time
                FROM `{SCAN_TABLE}` s
                INNER JOIN `{ASSET_TABLE}` a ON a.asset_id = s.asset_id
                WHERE s.scan_id = %s
            """,
            (scan_id,),
        )
        row = cursor.fetchone()
        if row is None:
            return None, "O scan escolhido já não existe."
        scan_link, scan_date, scan_start = row

        # Intervalo TC -> scan, em minutos (vazio se faltar alguma das horas).
        # O MySQL devolve a hora do scan como "tempo desde a meia-noite" (timedelta).
        interval_min = None
        if ct_datetime is not None and scan_date is not None and scan_start is not None:
            scan_datetime = datetime.combine(scan_date, datetime.min.time()) + scan_start
            interval_min = round((scan_datetime - ct_datetime).total_seconds() / 60)

        root = Path(get_project_root())
        registration_dir = Path(get_assets_dir()) / f"{process_number}_{case_id}" / "Registration"
        nome_pele = f"pele_tc_{process_number}_tc{ct_id}.stl"  # sempre com o n.º da TC: um caso pode vir a ter várias

        return {
            "ct_id": ct_id,
            "scan_id": scan_id,
            "case_id": case_id,
            "process_number": process_number,
            "ct_folder": str(root / ct_link),
            "ct_series_id": ct_series_id,
            "series_uid": series_uid,
            "scan_obj": str(root / scan_link),
            "interval_min": interval_min,
            "registration_dir": str(registration_dir),
            "skin_stl": str(registration_dir / nome_pele),
        }, None
    except Exception as e:
        print("Erro ao preparar o alinhamento:", e)
        return None, "Erro ao preparar o alinhamento."
    finally:
        cursor.close()
        conn.close()


#Função que converte o que o JSON não sabe escrever sozinho (arrays e números do numpy)
def _para_json(obj):
    if hasattr(obj, "tolist"):
        return obj.tolist()
    return str(obj)


#Função que grava UMA tentativa (uma receita) de um alinhamento: ficheiro JSON na pasta do alinhamento +
# linha na registration (ligada ao alinhamento, registration_run) + avaliação no scan todo na
# registration_metric, tudo na mesma transação. O audit é um só por alinhamento (no run_alignment_batch).
# Devolve (True, None, registration_id) ou (False, mensagem, None).
def save_alignment_result(inputs, resultado, operator_id):
    if not can(get_current_role(), "assets_editar"):
        return False, "Não tens permissão para adicionar alinhamentos.", None

    # 1) O ficheiro JSON com tudo, dentro da pasta do alinhamento
    receita = resultado["receita"].replace("+", "_")
    caminho_json = Path(inputs["run_dir"]) / f"alinhamento_{receita}.json"
    try:
        caminho_json.parent.mkdir(parents=True, exist_ok=True)
        with open(caminho_json, "w", encoding="utf-8") as f:
            json.dump({"run_id": inputs["run_uuid"], "entradas": inputs, "resultado": resultado},
                      f, ensure_ascii=False, indent=2, default=_para_json)
    except OSError as e:
        return False, f"Erro ao gravar o ficheiro do alinhamento: {e}", None
    link = os.path.relpath(caminho_json, get_project_root()).replace("\\", "/")

    # 2) As linhas na BD
    conn = get_connection()
    if conn is None:
        caminho_json.unlink(missing_ok=True)
        return False, "Não foi possível ligar à base de dados.", None

    cursor = conn.cursor()
    try:
        sucesso = resultado["status"] == "sucesso"

        def pct(valor):
            return None if valor is None else round(100 * valor, 2)

        cursor.execute(
            f"""
                INSERT INTO `{REGISTRATION_TABLE}` (
                    registration_run_id, ct_id, scan_id, operator_id, date, link,
                    recipe, status, transform_matrix,
                    fitness_coarse_pct, fitness_final_pct, rmse_mm, overlap_xi_pct,
                    duration_s, warnings
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                inputs["registration_run_id"], inputs["ct_id"], inputs["scan_id"], operator_id, date.today(), link,
                resultado["receita"], resultado["status"],
                json.dumps(resultado["matriz"]) if sucesso else None,
                pct(resultado.get("fitness_grosseiro")),
                pct(resultado.get("fitness_final")),
                resultado.get("rmse_mm"),
                pct(resultado.get("xi")),
                round(resultado["duracao_s"], 1),
                "; ".join(resultado["avisos"]) or None,
            ),
        )
        registration_id = cursor.lastrowid

        # A avaliação no scan todo (a da zona entra quando os planos estiverem decididos)
        if sucesso:
            m = resultado["scan_todo"]
            cursor.execute(
                f"""
                    INSERT INTO `{REGISTRATION_METRIC_TABLE}` (
                        registration_id, zone, zone_version, points_pct,
                        median_mm, rms_mm, p95_mm, max_mm, pct_le_2mm, pct_le_5mm
                    ) VALUES (%s, 'scan_todo', NULL, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    registration_id, m["pontos_pct"], m["mediana_mm"], m["rms_mm"],
                    m["p95_mm"], m["max_mm"], m["ate_2mm_pct"], m["ate_5mm_pct"],
                ),
            )

        conn.commit()
        return True, None, registration_id
    except Exception as e:
        conn.rollback()
        caminho_json.unlink(missing_ok=True)  # a BD não gravou: o JSON também sai
        print("Erro ao gravar a tentativa:", e)
        return False, "Erro ao gravar o alinhamento.", None
    finally:
        cursor.close()
        conn.close()


#Função que cria a linha do alinhamento (um clique em "Alinhar") na registration_run, com estado "a_correr".
# Devolve (registration_run_id, None) ou (None, mensagem).
def _create_registration_run(inputs, operator_id, inicio):
    conn = get_connection()
    if conn is None:
        return None, "Não foi possível ligar à base de dados."

    cursor = conn.cursor()
    try:
        link = os.path.relpath(inputs["run_dir"], get_project_root()).replace("\\", "/")
        cursor.execute(
            f"""
                INSERT INTO `{REGISTRATION_RUN_TABLE}` (
                    run_uuid, ct_id, scan_id, ct_series_id, operator_id, started_at, link,
                    pipeline_version, interval_ct_scan_min, status
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, 'a_correr')
            """,
            (
                inputs["run_uuid"], inputs["ct_id"], inputs["scan_id"], inputs["ct_series_id"], operator_id,
                inicio.replace(microsecond=0), link, PIPELINE_VERSION, inputs["interval_min"],
            ),
        )
        conn.commit()
        return cursor.lastrowid, None
    except Exception as e:
        conn.rollback()
        print("Erro ao criar o alinhamento:", e)
        return None, "Erro ao criar o alinhamento na base de dados."
    finally:
        cursor.close()
        conn.close()


#Função que fecha o alinhamento no fim: estado (concluido/interrompido), duração e contagem das tentativas
def _finish_registration_run(registration_run_id, estado, duracao_s, tentativas):
    conn = get_connection()
    if conn is None:
        return False

    cursor = conn.cursor()
    try:
        n_sucesso = sum(1 for t in tentativas if t["status"] == "sucesso")
        cursor.execute(
            f"""
                UPDATE `{REGISTRATION_RUN_TABLE}`
                SET status = %s, duration_s = %s, n_recipes = %s, n_success = %s
                WHERE registration_run_id = %s
            """,
            (estado, round(duracao_s, 1), len(tentativas), n_sucesso, registration_run_id),
        )
        conn.commit()
        return True
    except Exception as e:
        conn.rollback()
        print("Erro ao fechar o alinhamento:", e)
        return False
    finally:
        cursor.close()
        conn.close()


#Função com o trabalho pesado de um alinhamento: pele da TC, scan e as receitas, uma a seguir à outra.
# Cada tentativa grava-se logo que acaba. Devolve (True, None) ou (False, mensagem).
def _run_recipes(inputs, receitas, operator_id, report, resumo):
    total = len(receitas) + 2  # pele + scan + uma por receita

    # 1) A pele da TC. As séries só se leem se o STL ainda não existir (é a parte lenta)
    report(1, total, "A preparar a pele da TC…")
    try:
        ficheiros = None
        if not Path(inputs["skin_stl"]).exists():
            series = listar_series(inputs["ct_folder"])
            if inputs["series_uid"] not in series:
                return False, "A série de superfície não está na pasta da TC."
            ficheiros = series[inputs["series_uid"]]["ficheiros"]
        malha_tc = pele_da_tc(ficheiros, inputs["skin_stl"])
    except Exception as e:
        print("Erro ao preparar a pele da TC:", e)
        return False, f"Erro ao preparar a pele da TC: {e}"

    # 2) O scan (OBJ + MTL + PNG verificados)
    report(2, total, "A ler o scan…")
    try:
        scan = ler_scan(inputs["scan_obj"])
    except Exception as e:
        print("Erro ao ler o scan:", e)
        return False, f"Erro ao ler o scan: {e}"

    # 3) As receitas. Uma "falha" conhecida (ex.: o grosseiro não encaixou) grava-se como falha
    # e segue; só um erro inesperado ou a BD a falhar param tudo
    for i, receita in enumerate(receitas, start=1):
        report(2 + i, total, f"Receita {i} de {len(receitas)} · {receita}")
        try:
            resultado = alinhar(receita, malha_tc, scan)
        except Exception as e:
            print(f"Erro inesperado na receita {receita}:", e)
            return False, f"Erro inesperado na receita {receita}: {e}"

        ok, erro, registration_id = save_alignment_result(inputs, resultado, operator_id)
        if not ok:
            return False, f"Receita {receita}: {erro}"

        resumo["receitas"].append({
            "receita": receita,
            "status": resultado["status"],
            "registration_id": registration_id,
            "mediana_mm": resultado.get("scan_todo", {}).get("mediana_mm"),
        })

    return True, None


#Função que faz UM alinhamento (o que o botão "Alinhar" faz): cria o alinhamento na registration_run,
# corre todas as receitas (cada uma é uma tentativa na registration) e no fim fecha o alinhamento
# e regista um só evento no audit.
# report(passo, total, texto) dá notícias a quem chamou (a barra de progresso).
# Devolve (True, resumo, None) ou (False, resumo_ate_ali, mensagem).
def run_alignment_batch(ct_id, scan_id, operator_id, report):
    if not can(get_current_role(), "assets_editar"):
        return False, None, "Não tens permissão para adicionar alinhamentos."

    receitas = list(RECEITAS)
    run_uuid = str(uuid4())
    resumo = {"run_id": run_uuid, "receitas": []}

    # 1) As entradas (caminhos, série de superfície, onde fica a pele)
    inputs, erro = get_alignment_inputs(ct_id, scan_id)
    if erro:
        return False, resumo, erro

    # 2) O alinhamento: pasta com a data e a hora + início do código único, e a linha na registration_run
    inicio = datetime.now()
    inputs["run_uuid"] = run_uuid
    inputs["run_dir"] = str(Path(inputs["registration_dir"]) / f"{inicio:%Y-%m-%d_%Hh%M}_{run_uuid[:8]}")
    registration_run_id, erro = _create_registration_run(inputs, operator_id, inicio)
    if erro:
        return False, resumo, erro
    inputs["registration_run_id"] = registration_run_id

    # 3) O trabalho pesado. Aconteça o que acontecer, o alinhamento fecha-se a seguir
    try:
        ok, erro = _run_recipes(inputs, receitas, operator_id, report, resumo)
    except Exception as e:
        print("Erro inesperado no alinhamento:", e)
        ok, erro = False, f"Erro inesperado: {e}"

    # 4) Fechar o alinhamento e deixar um só registo no audit
    estado = "concluido" if ok else "interrompido"
    _finish_registration_run(registration_run_id, estado, (datetime.now() - inicio).total_seconds(), resumo["receitas"])
    n_sucesso = sum(1 for t in resumo["receitas"] if t["status"] == "sucesso")
    log_audit_event(
        get_current_user(), inputs["case_id"],
        f"Alinhamento {run_uuid[:8]} ({estado}): {n_sucesso} de {len(resumo['receitas'])} tentativas com sucesso",
    )
    return ok, resumo, erro


#Função que devolve os alinhamentos (um por clique) de um caso, para a tabela do separador Alinhamentos.
# Cada linha: (registration_run_id, started_at, operador, status, n_recipes, n_success, receita escolhida, link)
def get_case_registration_runs(case_id):
    conn = get_connection()
    if conn is None:
        return []

    cursor = conn.cursor()
    try:
        cursor.execute(
            f"""
                SELECT rr.registration_run_id, rr.started_at, o.name, rr.status, rr.n_recipes, rr.n_success,
                       (SELECT r.recipe FROM `{REGISTRATION_TABLE}` r
                        WHERE r.registration_run_id = rr.registration_run_id AND r.is_selected = 1
                        LIMIT 1),
                       rr.link
                FROM `{REGISTRATION_RUN_TABLE}` rr
                INNER JOIN `{CT_TABLE}` c ON c.ct_id = rr.ct_id
                INNER JOIN `{ASSET_TABLE}` a ON a.asset_id = c.asset_id
                INNER JOIN `{OPERATOR_TABLE}` o ON o.operator_id = rr.operator_id
                WHERE a.case_id = %s
                ORDER BY rr.started_at DESC, rr.registration_run_id DESC
            """,
            (case_id,),
        )
        return cursor.fetchall()
    except Exception as e:
        print("Erro ao listar os alinhamentos do caso:", e)
        return []
    finally:
        cursor.close()
        conn.close()


#Função que devolve as tentativas (uma por receita) de um alinhamento, com as métricas do scan todo.
# Cada linha: (receita, estado, fitness grosseiro, fitness final, RMSE, xi, mediana, P95,
#              % até 2 mm, % até 5 mm, duração, avisos, is_selected)
def get_run_attempts(registration_run_id):
    conn = get_connection()
    if conn is None:
        return []

    cursor = conn.cursor()
    try:
        cursor.execute(
            f"""
                SELECT r.recipe, r.status, r.fitness_coarse_pct, r.fitness_final_pct, r.rmse_mm, r.overlap_xi_pct,
                       m.median_mm, m.p95_mm, m.pct_le_2mm, m.pct_le_5mm, r.duration_s, r.warnings, r.is_selected
                FROM `{REGISTRATION_TABLE}` r
                LEFT JOIN `{REGISTRATION_METRIC_TABLE}` m
                       ON m.registration_id = r.registration_id AND m.zone = 'scan_todo'
                WHERE r.registration_run_id = %s
                ORDER BY r.registration_id
            """,
            (registration_run_id,),
        )
        return cursor.fetchall()
    except Exception as e:
        print("Erro ao listar as tentativas do alinhamento:", e)
        return []
    finally:
        cursor.close()
        conn.close()


#Função que devolve a data e hora do último alinhamento CONCLUÍDO deste par TC + scan (ou None se não houver).
# Serve para o pop-up avisar antes de alinhar outra vez o mesmo par.
def get_last_registration_run(ct_id, scan_id):
    conn = get_connection()
    if conn is None:
        return None

    cursor = conn.cursor()
    try:
        cursor.execute(
            f"""
                SELECT started_at FROM `{REGISTRATION_RUN_TABLE}`
                WHERE ct_id = %s AND scan_id = %s AND status = 'concluido'
                ORDER BY started_at DESC
                LIMIT 1
            """,
            (ct_id, scan_id),
        )
        row = cursor.fetchone()
        return row[0] if row else None
    except Exception as e:
        print("Erro ao procurar alinhamentos anteriores:", e)
        return None
    finally:
        cursor.close()
        conn.close()
