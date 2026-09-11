import re
import bcrypt
import mysql.connector
from auth import get_current_user, get_current_role
from crc.audit import log_audit_event
from crc.permissions import can
from config import get_connection
from crc.utils import to_db_status, USER_TABLE

def get_all_users():
    conn = get_connection()
    if conn is None:
        return []

    cursor = conn.cursor()
    try:
        query = f"""
            SELECT user_id, name, password, role, status
            FROM `{USER_TABLE}`
            ORDER BY user_id
        """
        cursor.execute(query)
        return cursor.fetchall()
    except Exception as e:
        print("Erro ao listar utilizadores:", e)
        return []
    finally:
        cursor.close()
        conn.close()


# Função que insere um utilizador novo, com nome
def insert_user(name, password, role, status_text):
    if not can(get_current_role(), "utilizadores_gerir"):
        return False, "Não tens permissão para gerir utilizadores."

    conn = get_connection()
    if conn is None:
        return False, "Não foi possível ligar à base de dados."

    cursor = conn.cursor()
    try:
        password_hash = bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')
        status_db = to_db_status(status_text)

        query = f"""
            INSERT INTO `{USER_TABLE}` (name, password, role, status)
            VALUES (%s, %s, %s, %s)
        """
        cursor.execute(query, (name, password_hash, role, status_db))
        conn.commit()
        log_audit_event(get_current_user(), None, f"Utilizador criado: {name}")
        return True, None
    except mysql.connector.errors.DataError as e:
        match = re.search(r"column '([^']+)'", str(e))
        campo = match.group(1) if match else "um dos campos"
        print("Erro de dados ao inserir utilizador:", e)
        return False, f"O campo '{campo}' é demasiado longo ou inválido."
    except Exception as e:
        print("Erro ao inserir utilizador:", e)
        return False, "Não foi possível guardar o utilizador. Verifica os dados introduzidos."
    finally:
        cursor.close()
        conn.close()

# Função que atualiza um utilizador existente, incluindo o nome
# Se "password" vier vazio, mantém a password (hash) que já lá estava — só muda se vier um valor novo
def update_user(user_id, name, password, role, status_text):
    if not can(get_current_role(), "utilizadores_gerir"):
        return False, "Não tens permissão para gerir utilizadores."

    conn = get_connection()
    if conn is None:
        return False, "Não foi possível ligar à base de dados."

    cursor = conn.cursor()
    try:
        status_db = to_db_status(status_text)

        if password:
            password_hash = bcrypt.hashpw(password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')
            query = f"""
                UPDATE `{USER_TABLE}`
                SET name = %s,
                    password = %s,
                    role = %s,
                    status = %s
                WHERE user_id = %s
            """
            cursor.execute(query, (name, password_hash, role, status_db, user_id))
        else:
            query = f"""
                UPDATE `{USER_TABLE}`
                SET name = %s,
                    role = %s,
                    status = %s
                WHERE user_id = %s
            """
            cursor.execute(query, (name, role, status_db, user_id))

        conn.commit()
        log_audit_event(get_current_user(), None, f"Utilizador atualizado: {name}")
        return cursor.rowcount > 0, None
    
    except mysql.connector.errors.DataError as e:
        match = re.search(r"column '([^']+)'", str(e))
        campo = match.group(1) if match else "um dos campos"
        print("Erro de dados ao atualizar utilizador:", e)
        return False, f"O campo '{campo}' é demasiado longo ou inválido."
    except Exception as e:
        print("Erro ao atualizar utilizador:", e)
        return False, "Não foi possível atualizar o utilizador. Verifica os dados introduzidos."
    finally:
        cursor.close()
        conn.close()



# Função que permite a um utilizador alterar a própria password.
# Valida a password atual contra o hash antes de aceitar a nova.
def change_own_password(user_id, current_password, new_password):
    if str(get_current_user()) != str(user_id):
        return False, "Só podes alterar a tua própria password."

    conn = get_connection()
    if conn is None:
        return False, "Não foi possível ligar à base de dados."

    cursor = conn.cursor()
    try:
        cursor.execute(f"SELECT password FROM `{USER_TABLE}` WHERE user_id = %s", (user_id,))
        row = cursor.fetchone()
        if row is None:
            return False, "Utilizador não encontrado."

        stored_hash = row[0]
        if not bcrypt.checkpw(current_password.encode('utf-8'), stored_hash.encode('utf-8')):
            return False, "A password atual está incorreta."

        new_hash = bcrypt.hashpw(new_password.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')
        cursor.execute(
            f"UPDATE `{USER_TABLE}` SET password = %s WHERE user_id = %s",
            (new_hash, user_id),
        )
        conn.commit()
        # Nunca se regista a password (nem a antiga nem a nova) no audit log, só o facto de ter mudado
        log_audit_event(get_current_user(), None, "Password alterada pelo próprio utilizador")
        return True, None
    except Exception as e:
        print("Erro ao alterar password:", e)
        return False, "Não foi possível alterar a password."
    finally:
        cursor.close()
        conn.close()