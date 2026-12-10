"""Arranque da aplicação: confirma que o mysql-connector e o tkinter estão instalados e chama o main()."""
try:
    import mysql.connector
except Exception:
    print("Falta pacote 'mysql-connector-python'. Instale: pip install mysql-connector-python")
    raise SystemExit(1)

try:
    import tkinter as tk
except Exception:
    print("Falta 'tkinter' no intérprete ativo. Use um Python com tkinter instalado.")
    raise SystemExit(1)

from main import main

if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        import traceback, sys
        print("Erro ao executar main:", e)
        traceback.print_exc()
        sys.exit(1)
