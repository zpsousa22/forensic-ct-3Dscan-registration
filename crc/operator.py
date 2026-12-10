"""Operadores dos exames e dos alinhamentos, e a ligação de cada um ao seu utilizador da app."""
import mysql.connector
from auth import get_current_user
from crc.audit import log_audit_event
from config import get_connection
from crc.utils import USER_TABLE, OPERATOR_TABLE

def get_all_operators():
    conn = get_connection()
    if conn is None:
        return []

    cursor = conn.cursor()
    try:
        query = f"""
            SELECT operator_id, name, user_id
            FROM `{OPERATOR_TABLE}`
            ORDER BY name
        """
        cursor.execute(query)
        return cursor.fetchall()
    except Exception as e:
        print("Erro ao listar operadores:", e)
        return []
    finally:
        cursor.close()
        conn.close()

# Cria um operador, ligado ou não a um utilizador. Devolve (ok, mensagem de erro)
def insert_operator(name, user_id=None):
    conn = get_connection()
    if conn is None:
        return False, "Não foi possível ligar à base de dados."

    cursor = conn.cursor()
    try:
        query = f"""
            INSERT INTO `{OPERATOR_TABLE}` (name, user_id)
            VALUES (%s, %s)
        """
        cursor.execute(query, (name, user_id))
        conn.commit()
        log_audit_event(get_current_user(), None, f"Operador criado: {name}")
        return True, None
    except mysql.connector.errors.IntegrityError as e:
        if e.errno == 1062:
            return False, "Este utilizador já está ligado a outro operador."
        print("Erro de integridade ao inserir operador:", e)
        return False, "Erro de integridade ao inserir o operador."
    except Exception as e:
        print("Erro ao inserir operador:", e)
        return False, "Erro ao inserir o operador."
    finally:
        cursor.close()
        conn.close()

# Lista só o id e o nome dos utilizadores
def get_all_users_basic():
    conn = get_connection()
    if conn is None:
        return []

    cursor = conn.cursor()
    try:
        query = f"""
            SELECT user_id, name
            FROM `{USER_TABLE}`
            ORDER BY name
        """
        cursor.execute(query)
        return cursor.fetchall()
    except Exception as e:
        print("Erro ao listar utilizadores:", e)
        return []
    finally:
        cursor.close()
        conn.close()

# Devolve o id do operador ligado ao utilizador; se ainda não existir, cria-o com o nome do utilizador
def get_or_create_operator_for_user(user_id):
    conn = get_connection()
    if conn is None:
        return None

    cursor = conn.cursor()
    try:
        cursor.execute(
            "SELECT operator_id FROM operator WHERE user_id = %s",
            (user_id,)
        )
        row = cursor.fetchone()
        if row is not None:
            return row[0]

        cursor.execute(
            "SELECT name FROM `user` WHERE user_id = %s",
            (user_id,)
        )
        user_row = cursor.fetchone()
        if user_row is None:
            return None

        user_name = user_row[0]

        cursor.execute(
            "INSERT INTO operator (name, user_id) VALUES (%s, %s)",
            (user_name, user_id)
        )
        conn.commit()
        return cursor.lastrowid
    except Exception as e:
        print("Erro ao obter/criar operador da sessão:", e)
        return None
    finally:
        cursor.close()
        conn.close()