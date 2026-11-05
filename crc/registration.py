import os
import mysql.connector
import re
from auth import get_current_user, get_current_role
from crc.audit import log_audit_event
from crc.permissions import can
from crc.add_asset import get_assets_dir, get_project_root
from pipeline.align import pele_da_tc, alinhar
from pipeline.pipelines import RECEITAS, PIPELINE_VERSION
from pipeline.ct_io import listar_series, ler_volume
from pipeline.scan_io import ler_scan
from pipeline.zone import calcular_zona
from pipeline.selection import escolher
from uuid import uuid4
from config import get_connection
from crc.utils import ASSET_TABLE, CT_TABLE, SCAN_TABLE, REGISTRATION_TABLE, MODEL_3D_TABLE, OPERATOR_TABLE, CASE_TABLE, CT_SERIES_TABLE, REGISTRATION_METRIC_TABLE, REGISTRATION_RUN_TABLE, CT_ZONE_TABLE
import json
import numpy as np
import trimesh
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

        # As avaliações: scan todo e, se houver zona completa, só a zona (tronco + cabeça)
        if sucesso:
            avaliacoes = [("scan_todo", resultado["scan_todo"])]
            if resultado.get("zona"):
                avaliacoes.append(("zona", resultado["zona"]))
            for zona_nome, m in avaliacoes:
                cursor.execute(
                    f"""
                        INSERT INTO `{REGISTRATION_METRIC_TABLE}` (
                            registration_id, zone, points_pct,
                            median_mm, rms_mm, p95_mm, max_mm, pct_le_2mm, pct_le_5mm
                        ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        registration_id, zona_nome, m["pontos_pct"], m["mediana_mm"], m["rms_mm"],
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


#Função que devolve a zona (tronco + cabeça) já calculada para esta série da TC: (ct_zone_id, zona) ou (None, None).
# A zona vem no mesmo formato do pipeline/zone.py (calcular_zona), para se usar diretamente no alinhamento.
def get_ct_zone(ct_series_id):
    conn = get_connection()
    if conn is None:
        return None, None

    cursor = conn.cursor()
    try:
        cursor.execute(
            f"""
                SELECT ct_zone_id, complete, crest_z_mm, right_x_mm, left_x_mm, right_method, left_method,
                       midline_x_mm, feet_z_mm, head_z_mm, warnings
                FROM `{CT_ZONE_TABLE}`
                WHERE ct_series_id = %s
            """,
            (ct_series_id,),
        )
        row = cursor.fetchone()
        if row is None:
            return None, None

        def num(valor):
            return None if valor is None else float(valor)  # o MySQL devolve decimais (Decimal)

        ct_zone_id, completa, crista, direita, esquerda, met_dir, met_esq, meio, pes, cabeca, avisos = row
        return ct_zone_id, {
            "completa": bool(completa),
            "z_crista_mm": num(crista),
            "x_direita_mm": num(direita),
            "x_esquerda_mm": num(esquerda),
            "metodo_direita": met_dir,
            "metodo_esquerda": met_esq,
            "meio_x_mm": num(meio),
            "z_pes_mm": num(pes),
            "z_cabeca_mm": num(cabeca),
            "avisos": avisos.split("\n") if avisos else [],
        }
    except Exception as e:
        print("Erro ao ler a zona da TC:", e)
        return None, None
    finally:
        cursor.close()
        conn.close()


# O zone.py descreve o método de cada plano por extenso; na BD fica só o nome curto
METODOS_PLANO = {"clavícula": "clavicula", "acrómio pela omoplata (A2)": "omoplata"}


#Função que grava a zona calculada de uma série da TC na ct_zone (uma vez por série).
# Devolve (ct_zone_id, None) ou (None, mensagem).
def save_ct_zone(ct_series_id, zona):
    conn = get_connection()
    if conn is None:
        return None, "Não foi possível ligar à base de dados."

    cursor = conn.cursor()
    try:
        def num(valor):
            return None if valor is None else round(float(valor), 1)

        cursor.execute(
            f"""
                INSERT INTO `{CT_ZONE_TABLE}` (
                    ct_series_id, complete, crest_z_mm, right_x_mm, left_x_mm, right_method, left_method,
                    midline_x_mm, feet_z_mm, head_z_mm, warnings, computed_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                ct_series_id, int(zona["completa"]),
                num(zona["z_crista_mm"]), num(zona["x_direita_mm"]), num(zona["x_esquerda_mm"]),
                METODOS_PLANO.get(zona["metodo_direita"]), METODOS_PLANO.get(zona["metodo_esquerda"]),
                num(zona["meio_x_mm"]), num(zona["z_pes_mm"]), num(zona["z_cabeca_mm"]),
                "\n".join(zona["avisos"]) or None, datetime.now().replace(microsecond=0),
            ),
        )
        conn.commit()
        return cursor.lastrowid, None
    except Exception as e:
        conn.rollback()
        print("Erro ao gravar a zona da TC:", e)
        return None, "Erro ao gravar a zona da TC na base de dados."
    finally:
        cursor.close()
        conn.close()


#Função que diz, em texto, o que faltou numa zona incompleta (para a razão de não haver escolha)
def _o_que_falta(zona):
    faltas = []
    if zona["z_crista_mm"] is None:
        faltas.append("crista ilíaca não encontrada")
    if zona["x_direita_mm"] is None:
        faltas.append("plano do braço direito não encontrado")
    if zona["x_esquerda_mm"] is None:
        faltas.append("plano do braço esquerdo não encontrado")
    return ", ".join(faltas)


#Função que escolhe a tentativa do alinhamento (regras do pipeline/selection.py) e grava a escolha:
# is_selected na tentativa escolhida; razão, consenso e zona usada na registration_run.
# tentativas: as do alinhamento, com a matriz e as métricas da zona. Devolve (escolha, None) ou (None, mensagem).
def _select_attempt(inputs, zona, tentativas, pontos_scan):
    if zona is None:
        escolha = {"escolhida": None, "ha_consenso": None,
                   "razao": "Zona não calculada (erro ao procurar o osso na TC): sem escolha automática."}
    elif not zona["completa"]:
        escolha = {"escolhida": None, "ha_consenso": None,
                   "razao": f"Zona incompleta ({_o_que_falta(zona)}): sem escolha automática."}
    else:
        escolha = escolher(tentativas, pontos_scan, zona)
        if not escolha["validas"]:
            escolha["ha_consenso"] = None  # nenhuma válida: nem há nem deixa de haver consenso

    por_receita = {t["receita"]: t["registration_id"] for t in tentativas}
    registration_id = por_receita.get(escolha["escolhida"])
    tem_consenso = None if escolha["ha_consenso"] is None else int(escolha["ha_consenso"])

    conn = get_connection()
    if conn is None:
        return None, "Não foi possível ligar à base de dados para gravar a escolha."

    cursor = conn.cursor()
    try:
        cursor.execute(
            f"UPDATE `{REGISTRATION_TABLE}` SET is_selected = 0 WHERE registration_run_id = %s",
            (inputs["registration_run_id"],),
        )
        if registration_id is not None:
            cursor.execute(
                f"UPDATE `{REGISTRATION_TABLE}` SET is_selected = 1 WHERE registration_id = %s",
                (registration_id,),
            )
        cursor.execute(
            f"""
                UPDATE `{REGISTRATION_RUN_TABLE}`
                SET selection_reason = %s, has_consensus = %s, ct_zone_id = %s
                WHERE registration_run_id = %s
            """,
            (escolha["razao"][:255], tem_consenso, inputs.get("ct_zone_id"), inputs["registration_run_id"]),
        )
        conn.commit()
        return escolha, None
    except Exception as e:
        conn.rollback()
        print("Erro ao gravar a escolha:", e)
        return None, "Erro ao gravar a tentativa escolhida."
    finally:
        cursor.close()
        conn.close()


#Função com o trabalho pesado de um alinhamento: pele e zona da TC, scan, as receitas uma a seguir
# à outra e, no fim, a escolha da tentativa. Cada tentativa grava-se logo que acaba.
# Devolve (True, None) ou (False, mensagem).
def _run_recipes(inputs, receitas, operator_id, report, resumo):
    total = len(receitas) + 4  # pele + zona + scan + uma por receita + escolha

    # 1) A pele da TC. A TC só se lê se faltar o STL da pele ou a zona (é a parte lenta)
    report(1, total, "A preparar a pele da TC…")
    ct_zone_id, zona = get_ct_zone(inputs["ct_series_id"])
    volume = None
    try:
        if not Path(inputs["skin_stl"]).exists() or zona is None:
            series = listar_series(inputs["ct_folder"])
            if inputs["series_uid"] not in series:
                return False, "A série de superfície não está na pasta da TC."
            volume = ler_volume(series[inputs["series_uid"]]["ficheiros"])
        malha_tc = pele_da_tc(None, inputs["skin_stl"], volume=volume)
    except Exception as e:
        print("Erro ao preparar a pele da TC:", e)
        return False, f"Erro ao preparar a pele da TC: {e}"

    # 2) A zona (tronco + cabeça), calculada uma vez por série a partir do osso da TC e guardada na ct_zone.
    # Se o cálculo der erro, o alinhamento segue (scan todo) mas sem escolha automática
    report(2, total, "A preparar a zona de avaliação…")
    if zona is None:
        try:
            zona = calcular_zona(volume)
        except Exception as e:
            print("Erro ao calcular a zona:", e)
            zona = None
        if zona is not None:
            ct_zone_id, erro = save_ct_zone(inputs["ct_series_id"], zona)
            if erro:
                return False, erro
    del volume  # o volume ocupa muita memória e já não é preciso
    inputs["ct_zone_id"] = ct_zone_id
    zona_ok = zona if zona is not None and zona["completa"] else None
    resumo["avisos_zona"] = zona["avisos"] if zona is not None else ["Zona não calculada."]

    # 3) O scan (OBJ + MTL + PNG verificados)
    report(3, total, "A ler o scan…")
    try:
        scan = ler_scan(inputs["scan_obj"])
    except Exception as e:
        print("Erro ao ler o scan:", e)
        return False, f"Erro ao ler o scan: {e}"

    # 4) As receitas. Uma "falha" conhecida (ex.: o grosseiro não encaixou) grava-se como falha
    # e segue; só um erro inesperado ou a BD a falhar param tudo
    tentativas = []  # para a escolha: matriz e métricas da zona de cada tentativa
    for i, receita in enumerate(receitas, start=1):
        report(3 + i, total, f"Receita {i} de {len(receitas)} · {receita}")
        try:
            resultado = alinhar(receita, malha_tc, scan, zona_ok)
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

        m = resultado.get("zona")
        estado = resultado["status"]
        if estado == "sucesso" and m is None:
            estado = "sem pontos na zona"  # passou no alinhamento mas não há o que avaliar na zona
        tentativas.append({
            "receita": receita,
            "registration_id": registration_id,
            "status": estado,
            "motivo_paragem": resultado.get("motivo_paragem"),
            "matriz": np.array(resultado["matriz"]) if resultado.get("matriz") is not None else None,
            "mediana_mm": m["mediana_mm"] if m else None,
            "ate2_pct": m["ate_2mm_pct"] if m else None,
            "ate5_pct": m["ate_5mm_pct"] if m else None,
        })

    # 5) A escolha. O consenso mede-se sobre o scan na posição original, com os vértices repetidos
    # juntos (como nas distâncias), para cada ponto contar uma vez
    report(total, total, "A escolher a tentativa…")
    pontos_scan = None
    if zona_ok is not None:
        pontos_scan = trimesh.Trimesh(scan["vertices"], scan["faces"], process=True).vertices
    try:
        escolha, erro = _select_attempt(inputs, zona, tentativas, pontos_scan)
    except Exception as e:
        print("Erro inesperado na escolha:", e)
        return False, f"Erro inesperado na escolha da tentativa: {e}"
    if erro:
        return False, erro
    resumo["escolhida"] = escolha["escolhida"]
    resumo["razao"] = escolha["razao"]
    resumo["ha_consenso"] = escolha["ha_consenso"]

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
        f"Alinhamento {run_uuid[:8]} ({estado}): {n_sucesso} de {len(resumo['receitas'])} tentativas com sucesso"
        + (f"; escolhida: {resumo.get('escolhida') or 'nenhuma'}" if "razao" in resumo else ""),
    )
    return ok, resumo, erro


#Função que devolve os alinhamentos (um por clique) de um caso, para a tabela do separador Alinhamentos.
# Cada linha: (registration_run_id, started_at, operador, status, n_recipes, n_success, receita escolhida, link,
#              has_consensus, selection_reason)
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
                       rr.link, rr.has_consensus, rr.selection_reason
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


#Função que devolve as tentativas (uma por receita) de um alinhamento, com as métricas da zona (tronco + cabeça).
# Cada linha: (receita, estado, mediana, % até 2 mm, % até 5 mm, avisos, is_selected).
# Nos alinhamentos de antes da zona as métricas vêm vazias. As do scan todo ficam na BD para a tese.
def get_run_attempts(registration_run_id):
    conn = get_connection()
    if conn is None:
        return []

    cursor = conn.cursor()
    try:
        cursor.execute(
            f"""
                SELECT r.recipe, r.status, m.median_mm, m.pct_le_2mm, m.pct_le_5mm, r.warnings, r.is_selected
                FROM `{REGISTRATION_TABLE}` r
                LEFT JOIN `{REGISTRATION_METRIC_TABLE}` m
                       ON m.registration_id = r.registration_id AND m.zone = 'zona'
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


#Função que devolve o resumo de um alinhamento para o perito: a escolha, a razão, se houve consenso,
# os números da escolhida na zona e os avisos (da zona da TC e da tentativa escolhida).
# Devolve um dicionário, ou None se não conseguir ler.
def get_run_summary(registration_run_id):
    conn = get_connection()
    if conn is None:
        return None

    cursor = conn.cursor()
    try:
        cursor.execute(
            f"""
                SELECT rr.selection_reason, rr.has_consensus, z.warnings
                FROM `{REGISTRATION_RUN_TABLE}` rr
                LEFT JOIN `{CT_ZONE_TABLE}` z ON z.ct_zone_id = rr.ct_zone_id
                WHERE rr.registration_run_id = %s
            """,
            (registration_run_id,),
        )
        row = cursor.fetchone()
        if row is None:
            return None
        razao, consenso, avisos_zona = row

        cursor.execute(
            f"""
                SELECT r.recipe, r.warnings, m.median_mm, m.pct_le_2mm, m.pct_le_5mm
                FROM `{REGISTRATION_TABLE}` r
                LEFT JOIN `{REGISTRATION_METRIC_TABLE}` m
                       ON m.registration_id = r.registration_id AND m.zone = 'zona'
                WHERE r.registration_run_id = %s AND r.is_selected = 1
                LIMIT 1
            """,
            (registration_run_id,),
        )
        escolhida = cursor.fetchone()

        avisos = avisos_zona.split("\n") if avisos_zona else []
        resumo = {"razao": razao, "consenso": consenso, "escolhida": None, "mediana_mm": None,
                  "ate2_pct": None, "ate5_pct": None, "avisos": avisos}
        if escolhida is not None:
            receita, avisos_tentativa, mediana, ate2, ate5 = escolhida
            resumo.update({"escolhida": receita, "mediana_mm": mediana, "ate2_pct": ate2, "ate5_pct": ate5})
            if avisos_tentativa:
                resumo["avisos"] += avisos_tentativa.split("; ")
        return resumo
    except Exception as e:
        print("Erro ao ler o resumo do alinhamento:", e)
        return None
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
