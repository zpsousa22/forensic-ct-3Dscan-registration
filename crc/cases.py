"""Casos: listagem e criação. Cada caso corresponde a um cadáver e aos seus exames."""
import mysql.connector
from auth import get_current_user, get_current_role
from crc.audit import log_audit_event
from crc.permissions import can
from config import get_connection
from crc.add_asset import create_case_folders
from crc.utils import to_db_status, CASE_TABLE

def get_all_cases():
    conn = get_connection()
    if conn is None:
        return []

    cursor = conn.cursor()
    try:
        query = f"""
            SELECT case_id, user_id, process_number, age, sex,
                   health_conditions, probable_cause, admission_date, status, weight_kg, height_cm
            FROM `{CASE_TABLE}`
            ORDER BY case_id
        """
        cursor.execute(query)
        return cursor.fetchall()
    except Exception as e:
        print("Erro ao listar casos:", e)
        return []
    finally:
        cursor.close()
        conn.close()


# Cria um caso e a sua pasta em assets (só técnico e admin). Devolve (ok, mensagem de erro)
def insert_case(user_id, process_number, age, sex, health_conditions, probable_cause, admission_date, status_text,
                weight_kg=None, height_cm=None):
    if not can(get_current_role(), "casos_criar_editar"):
        return False, "Não tens permissão para criar ou editar casos."

    conn = get_connection()
    if conn is None:
        return False, "Não foi possível ligar à base de dados."

    cursor = conn.cursor()
    try:
        status_db = to_db_status(status_text)

        query = f"""
            INSERT INTO `{CASE_TABLE}`
            (user_id, process_number, age, sex, health_conditions, probable_cause, admission_date, status,
             weight_kg, height_cm)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """
        cursor.execute(
            query,
            (user_id, process_number, age, sex, health_conditions, probable_cause, admission_date, status_db,
             weight_kg, height_cm)
        )
        conn.commit()
        case_id = cursor.lastrowid
        try:
            create_case_folders(case_id, process_number)  # pasta do caso e subpastas por tipo de exame
        except OSError as e:
            print("Erro ao criar pastas do caso:", e)
        log_audit_event(get_current_user(), case_id, f"Caso criado: processo '{process_number}' (ID {case_id})")
        return True, None
    except mysql.connector.errors.IntegrityError as e:
        if e.errno == 1062:
            return False, f"Já existe um caso com o número de processo '{process_number}'."
        if e.errno == 1452:
            return False, f"O utilizador com ID '{user_id}' não existe."
        print("Erro de integridade ao inserir caso:", e)
        return False, "Não foi possível guardar o caso. Verifica os dados introduzidos."
    except Exception as e:
        print("Erro ao inserir caso:", e)
        return False, "Erro ao inserir o caso."
    finally:
        cursor.close()
        conn.close()
