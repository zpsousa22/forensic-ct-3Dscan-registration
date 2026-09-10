import os
import mysql.connector
import re
from auth import get_current_user, get_current_role
from crc.audit import log_audit_event
from crc.permissions import can
from crc.add_asset import get_assets_dir, get_project_root
from pipeline.align import run_alignment
from config import get_connection
from crc.utils import ASSET_TABLE, CT_TABLE, SCAN_TABLE, REGISTRATION_TABLE, MODEL_3D_TABLE, OPERATOR_TABLE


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

# Função que regista uma registration, liga um CT e um Scan já existentes,
# corre o alinhamento (que gera o ficheiro de resultado) e grava o caminho na BD
def insert_registration(ct_id, scan_id, operator_id, date, case_id, process_number):
    if not can(get_current_role(), "assets_editar"):
        return False, "Não tens permissão para adicionar exames/assets."

    conn = get_connection()
    if conn is None:
        return False, "Não foi possível ligar à base de dados."

    cursor = conn.cursor()
    try:
        # 1) insere a linha, ainda sem link
        cursor.execute(
            f"""
                INSERT INTO `{REGISTRATION_TABLE}` (ct_id, scan_id, operator_id, date, link)
                VALUES (%s, %s, %s, %s, %s)
            """,
            (ct_id, scan_id, operator_id, date, ""),
        )

        # 2) id real que o MySQL acabou de atribuir a esta linha
        registration_id = cursor.lastrowid

        # 3) monta o nome do ficheiro e a pasta de destino
        filename = f"caso{case_id}_regist{registration_id}_{date}.txt"
        folder_name = f"{process_number}_{case_id}"
        destination_dir = os.path.join(get_assets_dir(), folder_name, "Registration")
        os.makedirs(destination_dir, exist_ok=True)
        destination_path = os.path.join(destination_dir, filename)

        # 4) vai buscar os caminhos absolutos do CT e do Scan de entrada
        ct_relative_link = get_link_by_id(CT_TABLE, "ct_id", ct_id)
        scan_relative_link = get_link_by_id(SCAN_TABLE, "scan_id", scan_id)
        if ct_relative_link is None or scan_relative_link is None:
            conn.rollback()
            return False, "Não foi possível localizar o ficheiro do CT ou do Scan selecionado."

        ct_path = os.path.join(get_project_root(), ct_relative_link)
        scan_path = os.path.join(get_project_root(), scan_relative_link)

        # 5) corre o alinhamento (por agora, só cria o ficheiro stub)
        ok, error_message = run_alignment(ct_path, scan_path, destination_path)
        if not ok:
            conn.rollback()
            print("Erro ao gerar registration:", error_message)
            return False, error_message

        # 6) caminho relativo, para gravar na BD (mesma lógica do copy_image_to_assets)
        relative_destination = os.path.relpath(destination_path, get_project_root())
        relative_destination = relative_destination.replace("\\", "/")

        # 7) atualiza a linha já inserida, agora com o link certo
        cursor.execute(
            f"UPDATE `{REGISTRATION_TABLE}` SET link = %s WHERE registration_id = %s",
            (relative_destination, registration_id),
        )

        conn.commit()
        log_audit_event(get_current_user(), case_id, f"Registration criada (ct_id={ct_id}, scan_id={scan_id})", registration_id=registration_id)
        return True, None
    except mysql.connector.errors.IntegrityError as e:
        conn.rollback()
        if e.errno == 1452:
            return False, "O CT, o Scan ou o operador indicado já não existem."
        print("Erro de integridade ao inserir registration:", e)
        return False, "Não foi possível guardar a registration. Verifica os dados introduzidos."
    except Exception as e:
        conn.rollback()
        print("Erro ao inserir registration:", e)
        return False, "Erro ao inserir a registration."
    finally:
        cursor.close()
        conn.close()

# Função que devolve as registrations de um caso, para mostrar na tabela (sem o ID, só data/operador/link)
def get_case_registration_rows(case_id):
    return [(date, name, link) for _, date, name, link in get_case_registrations_for_model(case_id)]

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
            return False, "A registration ou o operador indicado já não existem."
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

# Função genérica que devolve o link (caminho do ficheiro) de uma linha, dado o nome da tabela, a coluna de ID e o valor do ID
def get_link_by_id(table_name, id_column, id_value):
    conn = get_connection()
    if conn is None:
        return None

    cursor = conn.cursor()
    try:
        cursor.execute(f"SELECT link FROM `{table_name}` WHERE {id_column} = %s", (id_value,))
        row = cursor.fetchone()
        return row[0] if row else None
    except Exception as e:
        print("Erro ao obter link:", e)
        return None
    finally:
        cursor.close()
        conn.close()