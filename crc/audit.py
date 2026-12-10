"""Registo e consulta dos eventos de auditoria.

Cada ação relevante (criar um caso, adicionar um exame, alinhar...) grava um evento. Só o administrador os consulta.
"""
from auth import get_current_role
from crc.permissions import can
from config import get_connection
from crc.utils import AUDIT_TABLE

# Grava um evento de auditoria e devolve True se correu bem.
# asset_id, registration_id e model_3d_id são opcionais: só se preenche aquele a que o evento diz respeito.
def log_audit_event(user_id, case_id, action, asset_id=None, registration_id=None, model_3d_id=None):
    # A coluna "action" só aceita 255 caracteres: se o texto for maior, corta-se (com "…")
    # em vez de o evento falhar e se perder
    if action and len(action) > 255:
        action = action[:254] + "…"
    conn = get_connection()
    if conn is None:
        return False

    cursor = conn.cursor()
    try:
        cursor.execute(
            f"""
                INSERT INTO `{AUDIT_TABLE}` (user_id, case_id, asset_id, registration_id, model_3d_id, date, action)
                VALUES (%s, %s, %s, %s, %s, NOW(), %s)
            """,
            (user_id, case_id, asset_id, registration_id, model_3d_id, action),
        )
        conn.commit()
        return True
    except Exception as e:
        conn.rollback()
        print("Erro ao registar evento de auditoria:", e)
        return False
    finally:
        cursor.close()
        conn.close()


# Devolve os eventos de auditoria, do mais recente para o mais antigo (só para quem pode ver a auditoria).
# case_id, user_id, date_from e date_to são filtros opcionais: com None, não filtram por esse campo.
def get_audit_events(case_id=None, user_id=None, date_from=None, date_to=None):
    if not can(get_current_role(), "audit_ver"):
        return []

    conn = get_connection()
    if conn is None:
        return []

    cursor = conn.cursor()
    try:
        query = """
            SELECT ae.date, u.name, u.user_id, c.process_number, ae.action
            FROM auditevent ae
            LEFT JOIN `user` u ON u.user_id = ae.user_id
            LEFT JOIN `case` c ON c.case_id = ae.case_id
            WHERE 1=1
        """
        params = []

        if case_id:
            query += " AND ae.case_id = %s"
            params.append(case_id)

        if user_id:
            query += " AND ae.user_id = %s"
            params.append(user_id)

        if date_from:
            query += " AND ae.date >= %s"
            params.append(date_from)

        if date_to:
            query += " AND ae.date <= %s"
            params.append(date_to)

        query += " ORDER BY ae.date DESC"

        cursor.execute(query, tuple(params))
        return cursor.fetchall()
    except Exception as e:
        print("Erro ao listar eventos de auditoria:", e)
        return []
    finally:
        cursor.close()
        conn.close()