import mysql.connector
import re, os
from auth import get_current_user, get_current_role
from crc.audit import log_audit_event
from crc.permissions import can
from datetime import datetime
from crc.protocol_checks import validate_answers, to_columns, label_for, OBS_PREFIX, PROTOCOL_VERSION, get_checks, column_for, protocol_summary
from config import get_connection
from crc.utils import to_db_status, CASE_TABLE, ASSET_TABLE, CT_TABLE, SCAN_TABLE, REGISTRATION_TABLE, MODEL_3D_TABLE, OPERATOR_TABLE, CT_SERIES_TABLE, REGISTRATION_RUN_TABLE 
from crc.add_asset import get_project_root
from pipeline.ct_io import resumo_series, escolher_serie_superficie

def get_case_by_id(case_id):
    conn = get_connection()
    if conn is None:
        return None

    cursor = conn.cursor()
    try:
        query = f"""
            SELECT case_id, user_id, process_number, age, sex,
                   health_conditions, probable_cause, admission_date, status, weight_kg, height_cm
            FROM `{CASE_TABLE}`
            WHERE case_id = %s
        """
        cursor.execute(query, (case_id,))
        return cursor.fetchone()
    except Exception as e:
        print("Erro ao obter detalhe do caso:", e)
        return None
    finally:
        cursor.close()
        conn.close()


def update_case_details(
    case_id,
    user_id,
    process_number,
    age,
    sex,
    health_conditions,
    probable_cause,
    admission_date,
    status_text,
    weight_kg=None,
    height_cm=None,
):
    if not can(get_current_role(), "casos_criar_editar"):
        return False, "Não tens permissão para criar ou editar casos."

    conn = get_connection()
    if conn is None:
        return False, "Não foi possível ligar à base de dados."

    cursor = conn.cursor()
    try:
        status_db = to_db_status(status_text)

        old_case = get_case_by_id(case_id)
        if old_case is None:
            return False, "Caso não encontrado."

        (
            _old_case_id,
            old_user_id,
            old_process_number,
            old_age,
            old_sex,
            old_health_conditions,
            old_probable_cause,
            old_admission_date,
            old_status,
            old_weight_kg,
            old_height_cm,
        ) = old_case

        # Compara valores antigos com os novos, para o audit log dizer exatamente o que mudou
        changes = []
        if str(old_user_id) != str(user_id):
            changes.append(f"utilizador de '{old_user_id}' para '{user_id}'")
        if old_process_number != process_number:
            changes.append(f"nº processo de '{old_process_number}' para '{process_number}'")
        if str(old_age) != str(age):
            changes.append(f"idade de '{old_age}' para '{age}'")
        if old_sex != sex:
            changes.append(f"sexo de '{old_sex}' para '{sex}'")
        if old_health_conditions != health_conditions:
            changes.append("condições de saúde")
        if old_probable_cause != probable_cause:
            changes.append("causa provável")
        if str(old_admission_date) != str(admission_date):
            changes.append(f"data de admissão de '{old_admission_date}' para '{admission_date}'")
        def numero(valor):
            return None if valor is None else round(float(valor), 1)  # a BD devolve Decimal

        if numero(old_weight_kg) != numero(weight_kg):
            changes.append(f"peso de '{old_weight_kg}' para '{weight_kg}' kg")
        if numero(old_height_cm) != numero(height_cm):
            changes.append(f"altura de '{old_height_cm}' para '{height_cm}' cm")
        if int(old_status) != status_db:
            changes.append(f"estado para {'Ativo' if status_db == 1 else 'Inativo'}")

        query = f"""
            UPDATE `{CASE_TABLE}`
            SET user_id = %s,
                process_number = %s,
                age = %s,
                sex = %s,
                health_conditions = %s,
                probable_cause = %s,
                admission_date = %s,
                status = %s,
                weight_kg = %s,
                height_cm = %s
            WHERE case_id = %s
        """
        cursor.execute(
            query,
            (
                user_id,
                process_number,
                age,
                sex,
                health_conditions,
                probable_cause,
                admission_date,
                status_db,
                weight_kg,
                height_cm,
                case_id,
            ),
        )
        conn.commit()

        # Só regista evento de auditoria se algo tiver mudado de facto
        if changes:
            log_audit_event(get_current_user(), case_id, f"Caso '{process_number}' atualizado: {', '.join(changes)}")

        # O caso existe (confirmámos com o get_case_by_id acima) e a query correu sem erro,
        # por isso é sempre sucesso — mesmo que nenhum campo tenha mudado de valor
        return True, None
    except mysql.connector.errors.IntegrityError as e:
        if e.errno == 1062:
            return False, f"Já existe um caso com o número de processo '{process_number}'."
        print("Erro de integridade ao atualizar caso:", e)
        return False, "Erro de integridade ao atualizar o caso."
    except Exception as e:
        print("Erro ao atualizar detalhe do caso:", e)
        return False, "Erro ao atualizar o caso."
    finally:
        cursor.close()
        conn.close()


#Função que alterna o estado do caso entre ativo (1) e inativo (0)
def toggle_case_status(case_id):
    if not can(get_current_role(), "casos_fechar_apagar"):
        return None

    conn = get_connection()
    if conn is None:
        return None

    cursor = conn.cursor()
    try:
        cursor.execute(
            f"SELECT status FROM `{CASE_TABLE}` WHERE case_id = %s",
            (case_id,),
        )
        row = cursor.fetchone()
        if row is None:
            return None

        current_status = int(row[0])
        next_status = 0 if current_status == 1 else 1

        cursor.execute(
            f"UPDATE `{CASE_TABLE}` SET status = %s WHERE case_id = %s",
            (next_status, case_id),
        )
        conn.commit()
        if cursor.rowcount <= 0:
            return None
        status_label = "Ativo" if next_status == 1 else "Inativo" #Apenas para registo de auditoria, não é usado na BD
        log_audit_event(get_current_user(), case_id, f"Estado do caso alterado para {status_label}")
        return next_status
    except Exception as e:
        print("Erro ao alternar estado do caso:", e)
        return None
    finally:
        cursor.close()
        conn.close()


#Função comum para as tabelas de CT e de Scan do detalhe do caso.
# Devolve, por exame: (asset_id, data, operador, caminho, resumo do protocolo).
def _get_case_exam_rows(case_id, media_type):
    child_table = CT_TABLE if media_type == "ct" else SCAN_TABLE
    child_id = "ct_id" if media_type == "ct" else "scan_id"
    codigos = [codigo for codigo, _texto in get_checks(media_type)]
    # As colunas obs_* vêm do catálogo em protocol_checks.py, não do utilizador
    obs_sql = ", ".join(f"c.`{column_for(codigo)}`" for codigo in codigos)

    conn = get_connection()
    if conn is None:
        return []

    cursor = conn.cursor()
    try:
        query = f"""
            SELECT a.asset_id, a.date, o.name, c.link, a.protocol_version, {obs_sql}
            FROM `{ASSET_TABLE}` a
            INNER JOIN `{OPERATOR_TABLE}` o ON o.operator_id = a.operator_id
            INNER JOIN `{child_table}` c ON c.asset_id = a.asset_id
            WHERE a.case_id = %s
            ORDER BY a.date DESC, c.{child_id} DESC
        """
        cursor.execute(query, (case_id,))
        linhas = []
        for row in cursor.fetchall():
            asset_id, data, operador, link, versao = row[:5]
            notas = dict(zip(codigos, row[5:]))
            linhas.append((asset_id, data, operador, link, protocol_summary(versao, notas)))
        return linhas
    except Exception as e:
        print(f"Erro ao listar exames ({media_type}) do caso:", e)
        return []
    finally:
        cursor.close()
        conn.close()


def get_case_ct_rows(case_id):
    return _get_case_exam_rows(case_id, "ct")

def get_case_scan_rows(case_id):
    return _get_case_exam_rows(case_id, "scan")

#Função que vai buscar as respostas do protocolo de UM exame, para o pop-up do protocolo.
# Devolve {"versao", "preenchido_em", "notas": {codigo: nota ou None}}, ou None se não encontrar.
def get_exam_protocol(asset_id, media_type):
    child_table = CT_TABLE if media_type == "ct" else SCAN_TABLE
    codigos = [codigo for codigo, _texto in get_checks(media_type)]
    # As colunas obs_* vêm do catálogo em protocol_checks.py, não do utilizador
    obs_sql = ", ".join(f"c.`{column_for(codigo)}`" for codigo in codigos)
    # No scan vêm também as horas e as passagens (3 colunas a mais, logo a seguir à hora de preenchimento)
    extra_cols = ["c.scan_start_time", "c.scan_end_time", "c.n_passes"] if media_type == "scan" else []
    extra_sql = "".join(f", {col}" for col in extra_cols)

    conn = get_connection()
    if conn is None:
        return None

    cursor = conn.cursor()
    try:
        cursor.execute(
            f"""
                SELECT a.protocol_version, a.checks_filled_at{extra_sql}, {obs_sql}
                FROM `{ASSET_TABLE}` a
                INNER JOIN `{child_table}` c ON c.asset_id = a.asset_id
                WHERE a.asset_id = %s
            """,
            (asset_id,),
        )
        row = cursor.fetchone()
        if row is None:
            return None
        
        n_extra = len(extra_cols)
        dados = {
            "versao": row[0],
            "preenchido_em": row[1],
            "notas": dict(zip(codigos, row[2 + n_extra:])),
        }
        if media_type == "scan":
            # Horas como timedelta (tempo desde a meia-noite), como o MySQL as devolve
            dados["scan"] = {"inicio": row[2], "fim": row[3], "passagens": row[4]}
        return dados
    
    except Exception as e:
        print("Erro ao obter o protocolo do exame:", e)
        return None
    finally:
        cursor.close()
        conn.close()


def get_case_model_rows(case_id):
    conn = get_connection()
    if conn is None:
        return []

    cursor = conn.cursor()
    try:
        query = f"""
            SELECT m.date, o.name, m.link
            FROM `{ASSET_TABLE}` a
            INNER JOIN `{CT_TABLE}` c ON c.asset_id = a.asset_id
            INNER JOIN `{REGISTRATION_RUN_TABLE}` rr ON rr.ct_id = c.ct_id
            INNER JOIN `{REGISTRATION_TABLE}` r ON r.registration_run_id = rr.registration_run_id
            INNER JOIN `{MODEL_3D_TABLE}` m ON m.registration_id = r.registration_id
            INNER JOIN `{OPERATOR_TABLE}` o ON o.operator_id = m.operator_id
            WHERE a.case_id = %s
            ORDER BY m.date DESC, m.model_3d_id DESC
        """
        cursor.execute(query, (case_id,))
        return cursor.fetchall()
    except Exception as e:
        print("Erro ao listar modelos 3D do caso:", e)
        return []
    finally:
        cursor.close()
        conn.close()


# Colunas da tabela ct_series que vêm do resumo_series (pela mesma ordem)
_SERIES_COLUMNS = (
    "series_uid", "description", "modality", "image_type", "kernel", "n_slices",
    "slice_thickness_mm", "slice_spacing_mm", "pixel_spacing_mm", "fov_mm",
    "kvp", "exposure_mas", "acquisition_datetime", "scanner_model",
)


#Função que lê as séries de uma pasta de TC (caminho relativo, como fica na BD) e escolhe a da superfície.
# Devolve (resumo, uid_superficie, aviso). Se a leitura falhar, devolve ([], None, mensagem):
# o exame grava-se na mesma, só sem as séries.
def _read_ct_series(relative_folder):
    pasta = os.path.join(get_project_root(), relative_folder)
    try:
        resumo = resumo_series(pasta)
    except Exception as e:
        print("Erro ao ler as séries da TC:", e)
        return [], None, "Não foi possível ler as séries da TC."
    uid, aviso = escolher_serie_superficie(resumo)
    return resumo, uid, aviso


#Função que grava as séries na tabela ct_series. Usa o cursor de quem a chama e NÃO faz commit:
# fica dentro da mesma transação que grava o exame.
def _insert_ct_series(cursor, ct_id, resumo, surface_uid):
    colunas = ("ct_id",) + _SERIES_COLUMNS + ("is_surface_series",)
    nomes = ", ".join(f"`{c}`" for c in colunas)
    marcadores = ", ".join(["%s"] * len(colunas))
    for s in resumo:
        valores = (ct_id,) + tuple(s[c] for c in _SERIES_COLUMNS) + (1 if s["series_uid"] == surface_uid else 0,)
        cursor.execute(f"INSERT INTO `{CT_SERIES_TABLE}` ({nomes}) VALUES ({marcadores})", valores)

#Função que lê e grava as séries de uma TC que já estava registada (ex.: as que entraram antes
# da migração 003). Recebe o asset_id da TC. Não faz nada se essa TC já tiver séries gravadas.
def fill_ct_series(asset_id):
    if not can(get_current_role(), "assets_editar"):
        return False, "Não tens permissão para alterar exames."

    conn = get_connection()
    if conn is None:
        return False, "Não foi possível ligar à base de dados."

    cursor = conn.cursor()
    try:
        cursor.execute(
            f"""
                SELECT c.ct_id, c.link, a.case_id
                FROM `{CT_TABLE}` c
                INNER JOIN `{ASSET_TABLE}` a ON a.asset_id = c.asset_id
                WHERE c.asset_id = %s
            """,
            (asset_id,),
        )
        row = cursor.fetchone()
        if row is None:
            return False, "Não existe nenhuma TC com esse asset_id."
        ct_id, link, case_id = row

        cursor.execute(f"SELECT COUNT(*) FROM `{CT_SERIES_TABLE}` WHERE ct_id = %s", (ct_id,))
        if cursor.fetchone()[0] > 0:
            return False, "Esta TC já tem séries gravadas."

        series, surface_uid, aviso = _read_ct_series(link)
        if not series:
            return False, aviso or "Não foram encontradas séries na pasta."

        _insert_ct_series(cursor, ct_id, series, surface_uid)
        conn.commit()

        superficie = next((s["description"] for s in series if s["series_uid"] == surface_uid), None)
        log_audit_event(
            get_current_user(), case_id,
            f"Séries da TC lidas ({len(series)}) — série de superfície: {superficie or 'nenhuma'}",
            asset_id=asset_id,
        )
        if aviso:
            log_audit_event(get_current_user(), case_id, f"Aviso nas séries da TC: {aviso}", asset_id=asset_id)
        return True, f"{len(series)} séries gravadas; superfície: {superficie or 'nenhuma'}"
    except Exception as e:
        conn.rollback()
        print("Erro ao gravar as séries da TC:", e)
        return False, "Erro ao gravar as séries da TC."
    finally:
        cursor.close()
        conn.close()

#Função que valida as horas e o n.º de passagens do scan (texto vindo do formulário).
# Devolve (True, None, valores) ou (False, mensagem, None).
# "valores" já vem pronto para a BD: {"scan_start_time", "scan_end_time", "n_passes"}.
def validate_scan_times(start_text, end_text, passes_text):
    try:
        inicio = datetime.strptime((start_text or "").strip(), "%H:%M").time()
        fim = datetime.strptime((end_text or "").strip(), "%H:%M").time()
    except ValueError:
        return False, "As horas do scan têm de estar no formato HH:MM (ex.: 11:05).", None

    if fim < inicio:
        return False, "A hora de fim do scan não pode ser antes da hora de início.", None

    try:
        passagens = int((passes_text or "").strip())
    except ValueError:
        return False, "O n.º de passagens tem de ser um número inteiro.", None
    if passagens <= 0:
        return False, "O n.º de passagens tem de ser maior do que zero.", None

    return True, None, {"scan_start_time": inicio, "scan_end_time": fim, "n_passes": passagens}


#Função que permite adicionar um asset ao sistema, com a respetiva linha de CT/Scan
# `answers` são as respostas ao protocolo: {codigo: {"resposta": "sim"/"nao"/"", "nota": texto}}.
# Só se aplica a ct/scan. Fica opcional enquanto os pop-ups não estiverem todos
# atualizados; quando estiverem, passa a obrigatória.
def insert_asset_with_media(case_id, operator_id, date, link, media_type, answers=None, scan_times=None, link_filled=None):
    if not can(get_current_role(), "assets_editar"):
        return False, "Não tens permissão para adicionar exames/assets."

    # Traduz o tipo escolhido no formulário para o nome da tabela certa
    table_by_type = {
        "ct": CT_TABLE,
        "scan": SCAN_TABLE,
    }
    child_table = table_by_type.get(media_type)
    if child_table is None:
        return False, "Tipo de exame inválido."

    # Respostas ao protocolo — valida antes de abrir sequer a ligação à BD
    obs_columns = {}
    if media_type in ("ct", "scan") and answers is not None:
        ok, erro = validate_answers(media_type, answers)
        if not ok:
            return False, erro
        obs_columns = to_columns(media_type, answers)

    # TC: lê as séries da pasta antes de abrir a ligação à BD (pode demorar alguns segundos)
    series, surface_uid, series_aviso = [], None, None
    if media_type == "ct":
        series, surface_uid, series_aviso = _read_ct_series(link)

    conn = get_connection()
    if conn is None:
        return False, "Não foi possível ligar à base de dados."

    cursor = conn.cursor()
    try:
        # Só marca a data de preenchimento se houve mesmo respostas
        checks_filled_at = datetime.now() if obs_columns else None
        protocol_version = PROTOCOL_VERSION if obs_columns else None

        cursor.execute(
            f"""
                INSERT INTO `{ASSET_TABLE}` (case_id, operator_id, date, checks_filled_at, protocol_version)
                VALUES (%s, %s, %s, %s, %s)
            """,
            (case_id, operator_id, date, checks_filled_at, protocol_version),
        )
        asset_id = cursor.lastrowid  # ID gerado pelo MySQL, necessário para ligar o CT/Scan a este asset

        # As colunas obs_* vêm do catálogo em protocol_checks.py, não do utilizador,
        # por isso podem ir no texto da query; os valores continuam em parâmetros.
        colunas = ["asset_id", "link"] + list(obs_columns.keys())
        valores = [asset_id, link] + list(obs_columns.values())
        # Scan: horas e n.º de passagens (já validados pelo validate_scan_times)
        if media_type == "scan" and scan_times:
            colunas += list(scan_times.keys())
            valores += list(scan_times.values())
        # Scan: a exportação com preenchimento (só visualização); o link é a simples, usada no alinhamento
        if media_type == "scan" and link_filled:
            colunas.append("link_filled")
            valores.append(link_filled)
        nomes = ", ".join(f"`{c}`" for c in colunas)
        marcadores = ", ".join(["%s"] * len(colunas))
        cursor.execute(
            f"INSERT INTO `{child_table}` ({nomes}) VALUES ({marcadores})",
            tuple(valores),
        )
        # As séries ficam ligadas a esta TC; o lastrowid aqui é o ct_id acabado de criar
        if media_type == "ct" and series:
            _insert_ct_series(cursor, cursor.lastrowid, series, surface_uid)
        

        conn.commit()

        # No audit fica registado que perguntas do protocolo ficaram em "Sim",
        # mas nunca o texto das notas
        desvios = [
            label_for(coluna[len(OBS_PREFIX):])
            for coluna, valor in obs_columns.items()
            if valor
        ]
        descricao = f"{media_type.upper()} adicionado"
        if desvios:
            descricao += f" — desvios ao protocolo: {'; '.join(desvios)}"
        if media_type == "ct":
            superficie = next((s["description"] for s in series if s["series_uid"] == surface_uid), None)
            descricao += f" — série de superfície: {superficie or 'nenhuma'}"
        log_audit_event(get_current_user(), case_id, descricao, asset_id=asset_id)
        if series_aviso:
            log_audit_event(get_current_user(), case_id, f"Aviso nas séries da TC: {series_aviso}", asset_id=asset_id)

        return True, None
    except mysql.connector.errors.IntegrityError as e:
        conn.rollback()
        if e.errno == 1452:
            return False, "O caso ou o operador indicado já não existem."
        print("Erro de integridade ao inserir asset+media:", e)
        return False, "Não foi possível guardar o exame. Verifica os dados introduzidos."
    except mysql.connector.errors.DataError as e:
        conn.rollback()
        match = re.search(r"column '([^']+)'", str(e))
        campo = match.group(1) if match else "um dos campos"
        print("Erro de dados ao inserir asset+media:", e)
        return False, f"O campo '{campo}' é demasiado longo ou inválido."
    except mysql.connector.errors.DatabaseError as e:
        conn.rollback()
        # 3819 = CHECK violado: alguma nota do protocolo ficou vazia ou só com espaços
        if getattr(e, "errno", None) == 3819:
            return False, "Uma das notas do protocolo ficou vazia. Escreve a justificação."
        print("Erro de base de dados ao inserir asset+media:", e)
        return False, "Erro ao guardar o exame."
    except Exception as e:
        conn.rollback()  # desfaz o asset se a segunda inserção falhar, nunca fica órfão
        print("Erro ao inserir asset+media:", e)
        return False, "Erro ao guardar o exame."
    finally:
        cursor.close()
        conn.close()