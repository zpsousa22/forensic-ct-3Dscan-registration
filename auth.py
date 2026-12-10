"""Autenticação: valida o login (password com hash bcrypt) e guarda o utilizador da sessão."""
from config import get_connection
import bcrypt

# Sessão do utilizador atualmente autenticado. Inicializadas a None para que
# chamar get_current_user()/get_current_role() antes de um login não rebente
# com NameError, só devolve None.
current_user_id = None
current_user_role = None
current_user_status = None
# Resposta do auth() quando a password está certa mas a conta foi inativada pelo Admin
INACTIVE = "inativo"


# Define o utilizador atualmente autenticado
def set_current_user(user_id, role=None, status=None):
    global current_user_id, current_user_role, current_user_status
    current_user_id = user_id
    current_user_role = role
    current_user_status = status


# Devolve o id do utilizador atualmente autenticado
def get_current_user():
    return current_user_id


# Devolve o role do utilizador atualmente autenticado
def get_current_role():
    return current_user_role


# Valida o login. Devolve (user_id, role, status) se a password estiver certa, False se o utilizador não existir
# ou a password estiver errada, INACTIVE se a conta estiver inativada e None se a base de dados falhar
def auth(user_id, password):
    try:
        conn = get_connection()
        cursor = conn.cursor()

        query = """
          SELECT user_id, role, status, password FROM `user`
            WHERE user_id = %s
        """
        cursor.execute(query, (user_id,))
        result = cursor.fetchone()

        cursor.close()
        conn.close()

        if result is None:
            return False

        stored_hash = result[3]
        if not bcrypt.checkpw(password.encode('utf-8'), stored_hash.encode('utf-8')):
            return False

        # Password certa, mas conta inativada: não entra.
        # Só se verifica DEPOIS da password, para não revelar a quem não a sabe que a conta existe.
        if int(result[2]) != 1:
            return INACTIVE

        user_data = result[:3]  # (user_id, role, status), sem a password
        set_current_user(*user_data)
        return user_data
    except Exception as e:
        print(f"Erro na Base de Dados: {e}")
        return None
