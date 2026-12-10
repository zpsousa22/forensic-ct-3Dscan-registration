# Cria a conta de administrador inicial numa base de dados nova (depois de correr db/schema.sql).
#
# Uso, na pasta do projeto:  python -m db.create_admin
# Pede o nome e a password no terminal (a password não fica escrita em nenhum ficheiro).
# Só cria a conta se ainda não existir nenhum utilizador com o role "admin".
import getpass

import bcrypt

from config import get_connection
from crc.permissions import ROLE_ADMIN
from crc.utils import USER_TABLE

TAMANHO_MINIMO_PASSWORD = 8


#Função que pede a password duas vezes e só a devolve se forem iguais e com o tamanho mínimo
def _pedir_password():
    while True:
        password = getpass.getpass("Password do admin: ")
        if len(password) < TAMANHO_MINIMO_PASSWORD:
            print(f"A password tem de ter pelo menos {TAMANHO_MINIMO_PASSWORD} caracteres.")
            continue
        if password != getpass.getpass("Repete a password: "):
            print("As passwords não são iguais.")
            continue
        return password


#Função que cria o admin inicial e imprime o ID, que é o que se escreve no ecrã de login
def main():
    conn = get_connection()
    if conn is None:
        print("Não foi possível ligar à base de dados. Verifica o ficheiro .env.")
        return

    cursor = conn.cursor()
    try:
        cursor.execute(f"SELECT COUNT(*) FROM `{USER_TABLE}` WHERE role = %s", (ROLE_ADMIN,))
        if cursor.fetchone()[0] > 0:
            print("Já existe um utilizador admin. Nada foi alterado.")
            return

        nome = input("Nome do admin [Administrador]: ").strip() or "Administrador"
        password_hash = bcrypt.hashpw(_pedir_password().encode("utf-8"), bcrypt.gensalt()).decode("utf-8")

        cursor.execute(
            f"INSERT INTO `{USER_TABLE}` (name, password, role, status) VALUES (%s, %s, %s, 1)",
            (nome, password_hash, ROLE_ADMIN),
        )
        conn.commit()
        print(f"Admin criado. ID de utilizador para o login: {cursor.lastrowid}")
    except Exception as e:
        conn.rollback()
        print("Erro ao criar o admin:", e)
    finally:
        cursor.close()
        conn.close()


if __name__ == "__main__":
    main()
