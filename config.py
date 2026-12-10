"""Configuração da ligação à base de dados MySQL (os dados vêm do ficheiro .env)."""
import mysql.connector
import os
from dotenv import load_dotenv

load_dotenv()


# Lê a porta da BD do .env. Se faltar, usa a porta normal do MySQL (3306);
# se não for um número, avisa no terminal e usa a 3306 na mesma, em vez de rebentar no arranque.
def _read_port():
    valor = (os.getenv("DB_PORT") or "").strip()
    if not valor:
        return 3306
    try:
        return int(valor)
    except ValueError:
        print(f"Aviso: DB_PORT='{valor}' no .env não é um número. A usar a porta 3306.")
        return 3306


config_db = {
    "host": os.getenv("DB_HOST"),
    "port": _read_port(),
    "user": os.getenv("DB_USER"),
    "password": os.getenv("DB_PASSWORD"),
    "database": os.getenv("DB_NAME")
}


# Abre a ligação à BD. Se não conseguir (MySQL desligado, password errada no .env...),
# devolve None em vez de rebentar: as funções que a chamam já verificam "if conn is None"
# e mostram "Não foi possível ligar à base de dados."
def get_connection():
    try:
        return mysql.connector.connect(**config_db)
    except mysql.connector.Error as e:
        print("Erro ao ligar à base de dados:", e)
        return None
