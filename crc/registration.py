"""Alinhamento de uma TC com um scan e tudo o que fica gravado na base de dados e em assets.

Um clique em "Alinhar" cria um alinhamento (registration_run) que corre várias receitas do pipeline; cada receita
é uma tentativa (registration) com a sua matriz e as suas métricas. No fim escolhe-se automaticamente uma tentativa
e geram-se os Modelos 3D (o scan com textura, na posição da TC). Também trata da zona (tronco + cabeça) da TC,
que pode ser definida à mão, e das consultas usadas nos ecrãs do alinhamento.
"""
import os
import mysql.connector
import re
from auth import get_current_user, get_current_role
from crc.audit import log_audit_event
from crc.permissions import can
from crc.add_asset import get_assets_dir, get_project_root
from pipeline.align import pele_da_tc, alinhar, encaixar_preenchido
from pipeline.align import _metricas
from pipeline.distances import distancia_a_superficie
from pipeline.transforms import aplicar
from pipeline.zone import na_zona
from pipeline.pipelines import RECEITAS, PIPELINE_VERSION
from pipeline.ct_io import listar_series, ler_volume
from pipeline.scan_io import ler_scan, exportar_scan_alinhado
from pipeline.zone import calcular_zona, MARGEM_PONTA_MEIO, JANELA_CRISTA
from pipeline.selection import escolher
from uuid import uuid4
from config import get_connection
from crc.utils import ASSET_TABLE, CT_TABLE, SCAN_TABLE, REGISTRATION_TABLE, MODEL_3D_TABLE, OPERATOR_TABLE, CASE_TABLE, CT_SERIES_TABLE, REGISTRATION_METRIC_TABLE, REGISTRATION_RUN_TABLE, CT_ZONE_TABLE
import json
import numpy as np
import trimesh
from datetime import date, datetime
from pathlib import Path


# Devolve todos os CT deste caso, para escolher na registration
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

# Devolve todos os Scan deste caso, para escolher na registration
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

# Regista um Modelo 3D novo, ligado a uma registration já existente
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

# Junta tudo o que é preciso para alinhar um par TC + scan: caminhos, série de superfície,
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
                SELECT s.link, a.date, s.scan_start_time, s.link_filled
                FROM `{SCAN_TABLE}` s
                INNER JOIN `{ASSET_TABLE}` a ON a.asset_id = s.asset_id
                WHERE s.scan_id = %s
            """,
            (scan_id,),
        )
        row = cursor.fetchone()
        if row is None:
            return None, "O scan escolhido já não existe."
        scan_link, scan_date, scan_start, scan_link_filled = row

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
            # Exportação preenchida (só para o Modelo 3D); os scans antigos só têm uma, a do link
            "scan_obj_filled": str(root / scan_link_filled) if scan_link_filled else None,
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


# Converte o que o JSON não sabe escrever sozinho (arrays e números do numpy)
def _para_json(obj):
    if hasattr(obj, "tolist"):
        return obj.tolist()
    return str(obj)


# Grava UMA tentativa (uma receita) de um alinhamento: ficheiro JSON na pasta do alinhamento +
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
                    registration_run_id, link,
                    recipe, status, transform_matrix,
                    fitness_coarse_pct, fitness_final_pct, rmse_mm, overlap_xi_pct,
                    duration_s, warnings
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            # A TC, o scan, o operador e a data são do alinhamento (registration_run), não se repetem aqui (migração 008)
            (
                inputs["registration_run_id"], link,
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


# Cria a linha do alinhamento (um clique em "Alinhar") na registration_run, com estado "a_correr".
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


# Fecha o alinhamento no fim: estado (concluido/interrompido), duração e contagem das tentativas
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


# Devolve a zona (tronco + cabeça) já calculada para esta série da TC: (ct_zone_id, zona) ou (None, None).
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
METODOS_PLANO = {"clavícula": "clavicula", "acrómio pela omoplata (A2)": "omoplata", "simetria": "simetria"}
# "simetria" (19/11): plano espelhado do outro lado; precisa da migração 011.


# Grava a zona calculada de uma série da TC na ct_zone (uma vez por série).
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


# Zona manual (30/11/2026): quando a zona automática falha (por exemplo, braços ligados ao eixo do corpo), o perito
# marca a crista e os dois planos à mão, na TC, e a zona fica gravada com o método "manual" e uma nota nos avisos.
# A seguir volta-se a alinhar: o alinhamento usa a zona que já está gravada, e a escolha automática corre com ela.
# Precisa da migração 012 (a BD só aceita o método "manual" depois dela).

# Devolve a zona ligada a um alinhamento, com os limites dos valores aceites, para o pop-up da zona manual.
# Devolve um dicionário ou None (alinhamento sem zona gravada).
def get_run_zone_context(registration_run_id):
    conn = get_connection()
    if conn is None:
        return None

    cursor = conn.cursor()
    try:
        cursor.execute(
            f"""
                SELECT z.ct_zone_id, z.complete, z.crest_z_mm, z.right_x_mm, z.left_x_mm,
                       z.midline_x_mm, z.feet_z_mm, z.head_z_mm, z.warnings, a.case_id
                FROM `{REGISTRATION_RUN_TABLE}` rr
                JOIN `{CT_ZONE_TABLE}` z ON z.ct_zone_id = rr.ct_zone_id
                JOIN `{CT_TABLE}` c ON c.ct_id = rr.ct_id
                JOIN `{ASSET_TABLE}` a ON a.asset_id = c.asset_id
                WHERE rr.registration_run_id = %s
            """,
            (registration_run_id,),
        )
        row = cursor.fetchone()
        if row is None:
            return None
        ct_zone_id, completa, crista, direita, esquerda, meio, pes, cabeca, avisos, case_id = row

        def num(valor):
            return None if valor is None else float(valor)

        contexto = {"ct_zone_id": ct_zone_id, "completa": bool(completa), "case_id": case_id,
                    "crista_z_mm": num(crista), "direita_x_mm": num(direita), "esquerda_x_mm": num(esquerda),
                    "meio_x_mm": num(meio), "pes_z_mm": num(pes), "cabeca_z_mm": num(cabeca),
                    "avisos": avisos.split("\n") if avisos else [],
                    "margem_mm": None, "crista_z_min": None, "crista_z_max": None}
        if None not in (contexto["meio_x_mm"], contexto["pes_z_mm"], contexto["cabeca_z_mm"]):
            comprimento = contexto["cabeca_z_mm"] - contexto["pes_z_mm"]
            contexto["margem_mm"] = MARGEM_PONTA_MEIO * comprimento
            contexto["crista_z_min"] = contexto["pes_z_mm"] + JANELA_CRISTA[0] * comprimento
            contexto["crista_z_max"] = contexto["pes_z_mm"] + JANELA_CRISTA[1] * comprimento
        return contexto
    except Exception as e:
        print("Erro ao ler a zona do alinhamento:", e)
        return None
    finally:
        cursor.close()
        conn.close()


# Grava a zona definida à mão (z da crista e x dos dois planos, em LPS e mm) na ct_zone do alinhamento.
# Só se a zona automática estiver incompleta. As mesmas verificações da zona automática: plano direito à direita
# do meio e esquerdo à esquerda, ambos a mais de MARGEM_PONTA_MEIO do comprimento do corpo do meio, e crista
# entre JANELA_CRISTA do comprimento do corpo. Devolve (True, mensagem) ou (False, mensagem).
def save_manual_zone(registration_run_id, z_crista, x_direita, x_esquerda):
    if not can(get_current_role(), "assets_editar"):
        return False, "Não tens permissão para definir a zona."

    contexto = get_run_zone_context(registration_run_id)
    if contexto is None:
        return False, "Não foi possível ler a zona deste alinhamento."
    if contexto["completa"]:
        return False, "A zona deste alinhamento já está completa."
    if contexto["margem_mm"] is None:
        return False, "A zona automática não tem o meio do corpo nem o comprimento: não dá para validar os valores."

    meio, margem = contexto["meio_x_mm"], contexto["margem_mm"]
    problemas = []
    if x_direita > meio - margem:
        problemas.append(f"o plano direito (x = {x_direita:.1f}) tem de ficar à direita do meio (x = {meio:.1f}) "
                         f"por mais de {margem:.0f} mm, isto é, x < {meio - margem:.1f}")
    if x_esquerda < meio + margem:
        problemas.append(f"o plano esquerdo (x = {x_esquerda:.1f}) tem de ficar à esquerda do meio (x = {meio:.1f}) "
                         f"por mais de {margem:.0f} mm, isto é, x > {meio + margem:.1f}")
    if not contexto["crista_z_min"] <= z_crista <= contexto["crista_z_max"]:
        problemas.append(f"a crista (z = {z_crista:.1f}) tem de ficar entre {JANELA_CRISTA[0]:.0%} e "
                         f"{JANELA_CRISTA[1]:.0%} do corpo, isto é, z entre {contexto['crista_z_min']:.1f} "
                         f"e {contexto['crista_z_max']:.1f}")
    if problemas:
        return False, "Valores recusados:\n- " + "\n- ".join(problemas)

    def mostrar(valor):
        return "—" if valor is None else f"{valor:.1f}"

    agora = datetime.now().replace(microsecond=0)
    nota = (f"Zona definida manualmente a {agora:%d/%m/%Y %H:%M} (valores marcados na TC pelo perito, em LPS, mm): "
            f"crista z = {z_crista:.1f}, plano direito x = {x_direita:.1f}, plano esquerdo x = {x_esquerda:.1f}. "
            f"A zona automática estava incompleta (crista z = {mostrar(contexto['crista_z_mm'])}, "
            f"plano direito x = {mostrar(contexto['direita_x_mm'])}, "
            f"plano esquerdo x = {mostrar(contexto['esquerda_x_mm'])}); os avisos abaixo são os desse cálculo.")
    avisos = [nota] + contexto["avisos"]

    conn = get_connection()
    if conn is None:
        return False, "Não foi possível ligar à base de dados."
    cursor = conn.cursor()
    try:
        cursor.execute(
            f"""
                UPDATE `{CT_ZONE_TABLE}`
                SET complete = 1, crest_z_mm = %s, right_x_mm = %s, left_x_mm = %s,
                    right_method = 'manual', left_method = 'manual', warnings = %s, computed_at = %s
                WHERE ct_zone_id = %s AND complete = 0
            """,
            (round(z_crista, 1), round(x_direita, 1), round(x_esquerda, 1), "\n".join(avisos), agora,
             contexto["ct_zone_id"]),
        )
        if cursor.rowcount != 1:
            conn.rollback()
            return False, "Esperava mudar 1 zona e não mudou nenhuma. Não gravei nada."
        conn.commit()
    except Exception as e:
        conn.rollback()
        print("Erro ao gravar a zona manual:", e)
        return False, f"Erro ao gravar a zona manual (a migração 012 já foi corrida?): {e}"
    finally:
        cursor.close()
        conn.close()

    log_audit_event(
        get_current_user(), contexto["case_id"],
        f"Zona definida manualmente (ct_zone_id={contexto['ct_zone_id']}): crista z = {z_crista:.1f}, "
        f"plano direito x = {x_direita:.1f}, plano esquerdo x = {x_esquerda:.1f}",
    )
    return True, "Zona manual gravada."


# Diz, em texto, o que faltou numa zona incompleta (para a razão de não haver escolha)
def _o_que_falta(zona):
    faltas = []
    if zona["z_crista_mm"] is None:
        faltas.append("crista ilíaca não encontrada")
    if zona["x_direita_mm"] is None:
        faltas.append("plano do braço direito não encontrado")
    if zona["x_esquerda_mm"] is None:
        faltas.append("plano do braço esquerdo não encontrado")
    return ", ".join(faltas)


# Escolhe a tentativa do alinhamento (regras do pipeline/selection.py) e grava a escolha:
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


# Diz de que scan é um Modelo 3D, pelo caminho: ".../preenchido/..." = preenchido; o resto = simples
# (incluindo os primeiros modelos, de antes de haver os dois, que eram todos do simples)
def _model_kind(link):
    return "preenchido" if "preenchido" in Path(link.replace("\\", "/")).parts else "simples"


# Devolve a pasta dos Modelos 3D de um alinhamento: <caso>/Modelo3D/<nome da pasta do alinhamento>,
# ao lado da Registration (o alinhamento está em <caso>/Registration/<data>_<run8>). Lá dentro: simples/ e preenchido/
def _model_dir(run_dir):
    run_dir = Path(run_dir)
    return run_dir.parent.parent / "Modelo3D" / run_dir.name


# Devolve os Modelos 3D de uma tentativa: {"simples": (model_3d_id, link), "preenchido": (...)}
# (o mais recente de cada tipo)
def _get_models_of_attempt(registration_id):
    conn = get_connection()
    if conn is None:
        return {}
    cursor = conn.cursor()
    try:
        cursor.execute(
            f"SELECT model_3d_id, link FROM `{MODEL_3D_TABLE}` WHERE registration_id = %s ORDER BY model_3d_id",
            (registration_id,),
        )
        return {_model_kind(link): (model_3d_id, link) for model_3d_id, link in cursor.fetchall()}
    except Exception as e:
        print("Erro ao ler os Modelos 3D da tentativa:", e)
        return {}
    finally:
        cursor.close()
        conn.close()


# Muda o caminho de um Modelo 3D na model_3d (quando os ficheiros se refazem noutro sítio).
# Devolve None ou a mensagem de erro.
def _update_model_link(model_3d_id, link):
    conn = get_connection()
    if conn is None:
        return "Não foi possível ligar à base de dados."
    cursor = conn.cursor()
    try:
        cursor.execute(f"UPDATE `{MODEL_3D_TABLE}` SET link = %s WHERE model_3d_id = %s", (link, model_3d_id))
        conn.commit()
        return None
    except Exception as e:
        conn.rollback()
        print("Erro ao mudar o caminho do Modelo 3D:", e)
        return "Erro ao mudar o caminho do Modelo 3D."
    finally:
        cursor.close()
        conn.close()


# Grava os Modelos 3D de uma tentativa: o scan com textura posto na posição da TC pela matriz.
#  - simples: sempre (é o scan com que se alinhou, fica sempre certo)
#  - preenchido: se o scan tiver essa exportação. O Artec pode exportá-la noutra posição (caso 2: 501 mm ao lado),
#    por isso primeiro encaixa-se o preenchido no simples (encaixar_preenchido) e só se grava se encaixar bem.
#    As contas ficam em modelo_3d_info.json, ao lado do OBJ.
# Cada um vai para a sua pasta (Modelo3D/<alinhamento>/simples e .../preenchido) e tem a sua linha na model_3d.
# existentes: os que já estão na BD. Se o ficheiro existir, não se mexe; se faltar, refaz-se na pasta de agora e
# a linha passa a apontar para lá (sem linha nova, com registo no audit). Devolve (tipos gravados, avisos).
def _make_models(run_dir, scan_simples, scan_preenchido, matriz, registration_id, operator_id, case_id,
                 process_number, run8, existentes):
    root = Path(get_project_root())
    feitos, avisos = [], []

    def ja_existe(tipo):
        return tipo in existentes and (root / existentes[tipo][1]).exists()

    def gravar(tipo, scan_obj, matriz_tipo):
        caminho = exportar_scan_alinhado(
            scan_obj, matriz_tipo, _model_dir(run_dir) / tipo, f"modelo_3d_{process_number}_{run8}_{tipo}.obj"
        )
        link = os.path.relpath(caminho, root).replace("\\", "/")
        if tipo in existentes:
            # Refazer (os ficheiros tinham desaparecido): grava-se no sítio de agora e a linha que já existe
            # passa a apontar para lá (sem linha nova; o audit diz que foi refeito e onde estava)
            model_3d_id, link_antigo = existentes[tipo]
            erro = _update_model_link(model_3d_id, link)
            if erro:
                avisos.append(f"Modelo 3D ({tipo}) gravado mas o caminho na base de dados não mudou: {erro}")
                return caminho
            log_audit_event(get_current_user(), case_id,
                            f"Modelo 3D ({tipo}) refeito (ficheiros em falta em {link_antigo}): {link}",
                            model_3d_id=model_3d_id)
        else:
            ok, erro = insert_model_3d(registration_id, operator_id, date.today(), link, case_id)
            if not ok:
                avisos.append(f"Modelo 3D ({tipo}) não ficou na base de dados: {erro}")
                return caminho
        feitos.append(tipo)
        return caminho

    # 1) O simples
    if not ja_existe("simples"):
        try:
            gravar("simples", scan_simples, matriz)
        except Exception as e:
            print("Erro ao gravar o Modelo 3D (simples):", e)
            avisos.append(f"Modelo 3D (simples) não gravado: {e}")

    # 2) O preenchido: encaixar no simples, conferir e só depois gravar
    if scan_preenchido and not ja_existe("preenchido"):
        try:
            encaixe = encaixar_preenchido(scan_simples, scan_preenchido)
            pasta_info = _model_dir(run_dir) / "preenchido"
            if encaixe["aceite"]:
                # Primeiro preenchido -> simples, depois simples -> TC
                gravar("preenchido", scan_preenchido, np.asarray(matriz) @ encaixe["matriz"])
            else:
                avisos.append(
                    f"Modelo 3D (preenchido) não gravado: o preenchido não encaixou no simples "
                    f"(mediana {encaixe['mediana_mm']:.2f} mm, P95 {encaixe['p95_mm']:.2f} mm; "
                    f"limites {encaixe['limites_mm']['mediana']} e {encaixe['limites_mm']['p95']} mm)."
                )
            pasta_info.mkdir(parents=True, exist_ok=True)
            with open(pasta_info / "modelo_3d_info.json", "w", encoding="utf-8") as f:
                json.dump({
                    "scan_simples": os.path.relpath(scan_simples, root).replace("\\", "/"),
                    "scan_preenchido": os.path.relpath(scan_preenchido, root).replace("\\", "/"),
                    "matriz_simples_para_tc": np.asarray(matriz).tolist(),
                    "encaixe_preenchido_para_simples": encaixe,
                    "gravado": bool(encaixe["aceite"]),
                }, f, ensure_ascii=False, indent=2, default=_para_json)
        except Exception as e:
            print("Erro ao gravar o Modelo 3D (preenchido):", e)
            avisos.append(f"Modelo 3D (preenchido) não gravado: {e}")

    return feitos, avisos


# Grava os Modelos 3D que faltam à tentativa escolhida de um alinhamento já feito (botão do resumo):
# os de alinhamentos de antes do Modelo 3D automático, o preenchido que ainda não havia, ou os que têm os
# ficheiros em falta. Devolve (tipos gravados, avisos, None) ou (None, None, mensagem de erro).
def create_model_for_run(registration_run_id, operator_id):
    if not can(get_current_role(), "assets_editar"):
        return None, None, "Não tens permissão para adicionar Modelos 3D."

    conn = get_connection()
    if conn is None:
        return None, None, "Não foi possível ligar à base de dados."

    cursor = conn.cursor()
    try:
        cursor.execute(
            f"""
                SELECT rr.link, rr.run_uuid, r.registration_id, r.transform_matrix,
                       s.link, s.link_filled, a.case_id, k.process_number
                FROM `{REGISTRATION_RUN_TABLE}` rr
                INNER JOIN `{REGISTRATION_TABLE}` r
                        ON r.registration_run_id = rr.registration_run_id AND r.is_selected = 1
                INNER JOIN `{SCAN_TABLE}` s ON s.scan_id = rr.scan_id
                INNER JOIN `{ASSET_TABLE}` a ON a.asset_id = s.asset_id
                INNER JOIN `{CASE_TABLE}` k ON k.case_id = a.case_id
                WHERE rr.registration_run_id = %s
                LIMIT 1
            """,
            (registration_run_id,),
        )
        row = cursor.fetchone()
    except Exception as e:
        print("Erro ao preparar o Modelo 3D:", e)
        return None, None, "Erro ao preparar o Modelo 3D."
    finally:
        cursor.close()
        conn.close()

    if row is None:
        return None, None, "Este alinhamento não tem tentativa escolhida."
    run_link, run_uuid, registration_id, matriz, scan_link, scan_link_filled, case_id, process_number = row
    if isinstance(matriz, (bytes, bytearray)):
        matriz = matriz.decode("utf-8")
    matriz = np.array(json.loads(matriz) if isinstance(matriz, str) else matriz)

    root = Path(get_project_root())
    try:
        feitos, avisos = _make_models(
            root / run_link, root / scan_link, root / scan_link_filled if scan_link_filled else None, matriz,
            registration_id, operator_id, case_id, process_number, run_uuid[:8],
            _get_models_of_attempt(registration_id),
        )
    except Exception as e:
        print("Erro ao gravar os Modelos 3D:", e)
        return None, None, f"Erro ao gravar os Modelos 3D: {e}"
    return feitos, avisos, None


# Faz o trabalho pesado de um alinhamento: pele e zona da TC, scan, as receitas uma a seguir
# à outra e, no fim, a escolha da tentativa. Cada tentativa grava-se logo que acaba.
# Devolve (True, None) ou (False, mensagem).
def _run_recipes(inputs, receitas, operator_id, report, resumo):
    total = len(receitas) + 5  # pele + zona + scan + uma por receita + escolha + Modelos 3D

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
    report(total - 1, total, "A escolher a tentativa…")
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

    # 6) Os Modelos 3D (simples e, se houver, preenchido): o scan com textura posto na posição da TC pela
    # escolhida (só se houver escolhida). Se falharem, o alinhamento fica na mesma (já está gravado):
    # avisa-se e podem gerar-se depois no resumo
    if escolha["escolhida"]:
        report(total, total, "A gravar os Modelos 3D…")
        escolhida = next(t for t in tentativas if t["receita"] == escolha["escolhida"])
        try:
            feitos, avisos = _make_models(
                inputs["run_dir"], inputs["scan_obj"], inputs["scan_obj_filled"], escolhida["matriz"],
                escolhida["registration_id"], operator_id, inputs["case_id"], inputs["process_number"],
                inputs["run_uuid"][:8], {},
            )
        except Exception as e:
            print("Erro ao gravar os Modelos 3D:", e)
            feitos, avisos = [], [f"Erro ao gravar os Modelos 3D: {e}"]
        resumo["modelos_3d"] = feitos
        resumo["avisos_modelos_3d"] = avisos

    return True, None


# Reavalia um alinhamento com a zona que está agora gravada (depois de a zona manual): NÃO alinha outra vez.
# As matrizes das tentativas já estão na BD e não dependem da zona; refaz só as métricas na zona de cada tentativa,
# a escolha automática e o Modelo 3D da escolhida. Devolve (True, resumo, None) ou (False, None, mensagem).
def reevaluate_run_with_zone(registration_run_id, operator_id, report):
    if not can(get_current_role(), "assets_editar"):
        return False, None, "Não tens permissão para reavaliar alinhamentos."

    # 1) O alinhamento e as suas tentativas
    conn = get_connection()
    if conn is None:
        return False, None, "Não foi possível ligar à base de dados."
    cursor = conn.cursor()
    try:
        cursor.execute(
            f"SELECT ct_id, scan_id, run_uuid, link FROM `{REGISTRATION_RUN_TABLE}` WHERE registration_run_id = %s",
            (registration_run_id,),
        )
        run = cursor.fetchone()
        if run is None:
            return False, None, "Este alinhamento já não existe."
        ct_id, scan_id, run_uuid, run_link = run
        cursor.execute(
            f"""
                SELECT registration_id, recipe, status, transform_matrix, link
                FROM `{REGISTRATION_TABLE}` WHERE registration_run_id = %s ORDER BY registration_id
            """,
            (registration_run_id,),
        )
        linhas = cursor.fetchall()
    except Exception as e:
        print("Erro ao ler o alinhamento para reavaliar:", e)
        return False, None, "Erro ao ler o alinhamento."
    finally:
        cursor.close()
        conn.close()

    inputs, erro = get_alignment_inputs(ct_id, scan_id)
    if erro:
        return False, None, erro
    inputs["registration_run_id"] = registration_run_id
    root = Path(get_project_root())
    inputs["run_dir"] = str(root / run_link)

    # 2) A zona gravada tem de estar completa; a pele da TC tem de existir (não se lê a TC aqui)
    report(1, 4, "A ler a zona e a pele da TC…")
    ct_zone_id, zona = get_ct_zone(inputs["ct_series_id"])
    if zona is None or not zona["completa"]:
        return False, None, "A zona deste caso continua incompleta: define a zona manual primeiro."
    inputs["ct_zone_id"] = ct_zone_id
    if not Path(inputs["skin_stl"]).exists():
        return False, None, "Falta o STL da pele da TC: não dá para reavaliar sem alinhar outra vez."
    malha_tc = pele_da_tc(None, inputs["skin_stl"])
    try:
        scan = ler_scan(inputs["scan_obj"])
    except Exception as e:
        return False, None, f"Erro ao ler o scan: {e}"

    # 3) As métricas na zona de cada tentativa com sucesso (as mesmas contas do alinhar)
    tentativas = []
    novas_metricas = {}
    for i, (registration_id, receita, estado_bd, matriz, link_json) in enumerate(linhas, start=1):
        report(1 + 1, 4, f"A medir na zona · {receita} ({i} de {len(linhas)})")
        motivo = None
        try:
            with open(root / link_json, encoding="utf-8") as f:
                motivo = json.load(f)["resultado"].get("motivo_paragem")
        except Exception as e:
            print(f"Não consegui ler o JSON de {receita}:", e)
        if estado_bd != "sucesso" or matriz is None:
            tentativas.append({"receita": receita, "registration_id": registration_id, "status": estado_bd,
                               "motivo_paragem": motivo, "matriz": None, "mediana_mm": None,
                               "ate2_pct": None, "ate5_pct": None})
            continue
        if isinstance(matriz, (bytes, bytearray)):
            matriz = matriz.decode("utf-8")
        matriz = np.array(json.loads(matriz) if isinstance(matriz, str) else matriz)
        alinhado = trimesh.Trimesh(aplicar(matriz, scan["vertices"]), scan["faces"], process=True)
        d = distancia_a_superficie(alinhado.vertices, malha_tc.vertices, malha_tc.faces)
        dentro = na_zona(alinhado.vertices, zona)
        m = _metricas(d[dentro], 100 * float(dentro.mean())) if dentro.any() else None
        novas_metricas[registration_id] = m
        tentativas.append({"receita": receita, "registration_id": registration_id,
                           "status": "sucesso" if m else "sem pontos na zona", "motivo_paragem": motivo,
                           "matriz": matriz, "mediana_mm": m["mediana_mm"] if m else None,
                           "ate2_pct": m["ate_2mm_pct"] if m else None,
                           "ate5_pct": m["ate_5mm_pct"] if m else None})

    # 4) Gravar as métricas da zona (as do scan todo ficam como estão)
    conn = get_connection()
    if conn is None:
        return False, None, "Não foi possível ligar à base de dados."
    cursor = conn.cursor()
    try:
        for registration_id, m in novas_metricas.items():
            cursor.execute(
                f"DELETE FROM `{REGISTRATION_METRIC_TABLE}` WHERE registration_id = %s AND zone = 'zona'",
                (registration_id,),
            )
            if m:
                cursor.execute(
                    f"""
                        INSERT INTO `{REGISTRATION_METRIC_TABLE}` (
                            registration_id, zone, points_pct,
                            median_mm, rms_mm, p95_mm, max_mm, pct_le_2mm, pct_le_5mm
                        ) VALUES (%s, 'zona', %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (registration_id, m["pontos_pct"], m["mediana_mm"], m["rms_mm"], m["p95_mm"], m["max_mm"],
                     m["ate_2mm_pct"], m["ate_5mm_pct"]),
                )
        conn.commit()
    except Exception as e:
        conn.rollback()
        print("Erro ao gravar as métricas da zona:", e)
        return False, None, "Erro ao gravar as métricas da zona."
    finally:
        cursor.close()
        conn.close()

    # 5) A escolha (o consenso mede-se sobre o scan na posição original, como no alinhamento)
    report(3, 4, "A escolher a tentativa…")
    pontos_scan = trimesh.Trimesh(scan["vertices"], scan["faces"], process=True).vertices
    try:
        escolha, erro = _select_attempt(inputs, zona, tentativas, pontos_scan)
    except Exception as e:
        print("Erro inesperado na escolha:", e)
        return False, None, f"Erro inesperado na escolha da tentativa: {e}"
    if erro:
        return False, None, erro
    resumo = {"escolhida": escolha["escolhida"], "razao": escolha["razao"], "ha_consenso": escolha["ha_consenso"],
              "modelos_3d": [], "avisos_modelos_3d": []}

    # 6) O Modelo 3D da escolhida (se falhar, a escolha fica na mesma: gera-se depois no resumo)
    if escolha["escolhida"]:
        report(4, 4, "A gravar os Modelos 3D…")
        escolhida = next(t for t in tentativas if t["receita"] == escolha["escolhida"])
        try:
            feitos, avisos = _make_models(
                inputs["run_dir"], inputs["scan_obj"], inputs["scan_obj_filled"], escolhida["matriz"],
                escolhida["registration_id"], operator_id, inputs["case_id"], inputs["process_number"],
                run_uuid[:8], {},
            )
        except Exception as e:
            print("Erro ao gravar os Modelos 3D:", e)
            feitos, avisos = [], [f"Erro ao gravar os Modelos 3D: {e}"]
        resumo["modelos_3d"], resumo["avisos_modelos_3d"] = feitos, avisos

    log_audit_event(
        get_current_user(), inputs["case_id"],
        f"Alinhamento {run_uuid[:8]} reavaliado com a zona manual; escolhida: {escolha['escolhida'] or 'nenhuma'}",
    )
    return True, resumo, None


# Faz UM alinhamento (o que o botão "Alinhar" faz): cria o alinhamento na registration_run,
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


# Devolve os alinhamentos (um por clique) de um caso, para a tabela do separador Alinhamentos.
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


# Devolve as tentativas (uma por receita) de um alinhamento, com as métricas da zona (tronco + cabeça).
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


# Devolve o resumo de um alinhamento para o perito: a escolha, a razão, se houve consenso,
# os números da escolhida na zona, os avisos (da zona da TC e da tentativa escolhida) e os Modelos 3D
# (simples e preenchido), com faltam_modelos = há algum por gravar (para o botão do resumo).
# Devolve um dicionário, ou None se não conseguir ler.
def get_run_summary(registration_run_id):
    conn = get_connection()
    if conn is None:
        return None

    cursor = conn.cursor()
    try:
        cursor.execute(
            f"""
                SELECT rr.selection_reason, rr.has_consensus, z.warnings, rr.link, s.link_filled, z.complete
                FROM `{REGISTRATION_RUN_TABLE}` rr
                LEFT JOIN `{CT_ZONE_TABLE}` z ON z.ct_zone_id = rr.ct_zone_id
                LEFT JOIN `{SCAN_TABLE}` s ON s.scan_id = rr.scan_id
                WHERE rr.registration_run_id = %s
            """,
            (registration_run_id,),
        )
        row = cursor.fetchone()
        if row is None:
            return None
        razao, consenso, avisos_zona, run_link, scan_link_filled, zona_completa = row

        cursor.execute(
            f"""
                SELECT r.recipe, r.warnings, m.median_mm, m.pct_le_2mm, m.pct_le_5mm, r.registration_id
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
                  "ate2_pct": None, "ate5_pct": None, "avisos": avisos, "modelos_3d": [], "faltam_modelos": False,
                  "zona_incompleta": zona_completa is not None and not zona_completa,
                  "zona_completa": bool(zona_completa)}
        # zona_incompleta: o botão "Definir zona manual" só aparece quando a zona automática falhou
        if escolhida is not None:
            receita, avisos_tentativa, mediana, ate2, ate5, registration_id = escolhida
            resumo.update({"escolhida": receita, "mediana_mm": mediana, "ate2_pct": ate2, "ate5_pct": ate5})
            if avisos_tentativa:
                resumo["avisos"] += avisos_tentativa.split("; ")

            # Os Modelos 3D da escolhida: (tipo, link, o ficheiro existe?)
            root = Path(get_project_root())
            cursor.execute(
                f"SELECT link FROM `{MODEL_3D_TABLE}` WHERE registration_id = %s ORDER BY model_3d_id",
                (registration_id,),
            )
            por_tipo = {_model_kind(link): link for (link,) in cursor.fetchall()}
            resumo["modelos_3d"] = [(tipo, link, (root / link).exists()) for tipo, link in sorted(por_tipo.items(),
                                    key=lambda item: item[0] != "simples")]
            existe = {tipo: ok for tipo, _, ok in resumo["modelos_3d"]}

            # Falta algum? O simples sempre; o preenchido se o scan o tiver e ainda não se tiver tentado
            # (se o encaixe já falhou, o modelo_3d_info.json diz gravado = false e não se volta a oferecer)
            falta_preenchido = False
            if scan_link_filled and not existe.get("preenchido"):
                info = _model_dir(root / run_link) / "preenchido" / "modelo_3d_info.json" if run_link else None
                ja_falhou = False
                if info is not None and info.exists() and "preenchido" not in por_tipo:
                    try:
                        ja_falhou = not json.loads(info.read_text(encoding="utf-8")).get("gravado", True)
                    except Exception:
                        ja_falhou = False
                falta_preenchido = not ja_falhou
            resumo["faltam_modelos"] = not existe.get("simples") or falta_preenchido
        return resumo
    except Exception as e:
        print("Erro ao ler o resumo do alinhamento:", e)
        return None
    finally:
        cursor.close()
        conn.close()


# Devolve a data e hora do último alinhamento CONCLUÍDO deste par TC + scan (ou None se não houver).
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
