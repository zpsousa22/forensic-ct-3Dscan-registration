r"""
correcao de dados: operador e/ou data de um exame (asset) mal introduzidos na app.
1.o uso (16/11/2026): caso11, scan #15 -- operador teresa -> ze, data 16/11 -> 13/11.

o exame indica-se pelo n.o que a app mostra: --scan <n.o> ou --tc <n.o> (o "#15 - data - operador" das listas
do alinhamento e o scan_id / ct_id), ou --exame <asset_id>. o operador procura-se por parte do nome
(sem distinguir maiusculas); tem de dar exatamente um. so mexe na linha do asset (operator_id, date);
nao mexe nos ficheiros (a pasta do exame mantem o nome com a data antiga; e so um nome, os caminhos na bd
continuam certos) nem nos alinhamentos.

mostra atual -> novo e so grava se se escrever SIM.

uso (na pasta do projeto):
  python -m experiments.corrigir_exame --caso CASO11 --scan 15 --operador Zé --data 13/11/2026
  (--operador e --data sao opcionais; pelo menos um)
"""
import argparse
from datetime import datetime

from config import get_connection
from crc.utils import ASSET_TABLE, CASE_TABLE, CT_TABLE, SCAN_TABLE, OPERATOR_TABLE, CT_SERIES_TABLE


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--caso", required=True, help="n.º de processo, ex.: CASO11")
    qual = parser.add_mutually_exclusive_group(required=True)
    qual.add_argument("--scan", type=int, help="n.º do scan (scan_id, o #n das listas da app)")
    qual.add_argument("--tc", type=int, help="n.º da TC (ct_id, o #n das listas da app)")
    qual.add_argument("--exame", type=int, help="n.º do asset (asset_id)")
    parser.add_argument("--operador", help="parte do nome do operador novo, ex.: Zé")
    parser.add_argument("--data", help="data nova, DD/MM/AAAA")
    args = parser.parse_args()
    if not args.operador and not args.data:
        raise SystemExit("Indica --operador e/ou --data.")
    data_nova = datetime.strptime(args.data, "%d/%m/%Y").date() if args.data else None

    conn = get_connection()
    if conn is None:
        raise SystemExit("Não foi possível ligar à base de dados.")
    if args.scan is not None:
        coluna, numero, nome = "s.scan_id", args.scan, "O scan"
    elif args.tc is not None:
        coluna, numero, nome = "c.ct_id", args.tc, "A TC"
    else:
        coluna, numero, nome = "a.asset_id", args.exame, "O exame (asset)"
    # coluna vem desta lista fixa, não do utilizador.

    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            f"""
                SELECT a.asset_id, a.case_id, a.date, a.operator_id, o.name AS operador,
                       c.ct_id, s.scan_id, s.scan_start_time
                FROM `{ASSET_TABLE}` a
                JOIN `{CASE_TABLE}` k          ON k.case_id = a.case_id
                JOIN `{OPERATOR_TABLE}` o      ON o.operator_id = a.operator_id
                LEFT JOIN `{CT_TABLE}` c       ON c.asset_id = a.asset_id
                LEFT JOIN `{SCAN_TABLE}` s     ON s.asset_id = a.asset_id
                WHERE k.process_number = %s AND {coluna} = %s
            """,
            (args.caso, numero),
        )
        linhas = cursor.fetchall()
        if len(linhas) != 1:
            raise SystemExit(f"{nome} #{numero} não existe no {args.caso}. Não faço nada.")
        atual = linhas[0]
        tipo = "TC" if atual["ct_id"] else ("scan" if atual["scan_id"] else "outro")

        operador_novo = None
        if args.operador:
            cursor.execute(f"SELECT operator_id, name FROM `{OPERATOR_TABLE}` WHERE name LIKE %s",
                           (f"%{args.operador}%",))
            achados = cursor.fetchall()
            if len(achados) != 1:
                cursor.execute(f"SELECT operator_id, name FROM `{OPERATOR_TABLE}` ORDER BY name")
                todos = ", ".join(f"{o['name']} (#{o['operator_id']})" for o in cursor.fetchall())
                raise SystemExit(f"'{args.operador}' dá {len(achados)} operadores; tem de dar 1. "
                                 f"Operadores: {todos}. Não faço nada.")
            operador_novo = achados[0]

        novo_op_id = operador_novo["operator_id"] if operador_novo else atual["operator_id"]
        novo_op_nome = operador_novo["name"] if operador_novo else atual["operador"]
        nova_data = data_nova or atual["date"]

        print(f"{args.caso}, {tipo} #{atual['scan_id'] or atual['ct_id']} (asset {atual['asset_id']})")
        print(f"  operador {atual['operador']:>20} -> {novo_op_nome}"
              f"{'   ← muda' if novo_op_id != atual['operator_id'] else ''}")
        print(f"  data     {str(atual['date']):>20} -> {nova_data}"
              f"{'   ← muda' if str(nova_data) != str(atual['date']) else ''}")

        if tipo == "scan" and atual["scan_start_time"] is not None:
            cursor.execute(
                f"""
                    SELECT cs.acquisition_datetime
                    FROM `{ASSET_TABLE}` ca
                    JOIN `{CT_TABLE}` c         ON c.asset_id = ca.asset_id
                    JOIN `{CT_SERIES_TABLE}` cs ON cs.ct_id = c.ct_id AND cs.is_surface_series = 1
                    WHERE ca.case_id = %s
                """,
                (atual["case_id"],),
            )
            tcs = cursor.fetchall()
            if len(tcs) == 1 and tcs[0]["acquisition_datetime"] is not None:
                tc = tcs[0]["acquisition_datetime"]
                from datetime import datetime as dt
                hora = (dt.min + atual["scan_start_time"]).time()
                f = lambda dia: round((dt.combine(dia, hora) - tc).total_seconds() / 60)
                print(f"  intervalo TC -> scan: {f(atual['date'])} min -> {f(nova_data)} min "
                      f"(TC a {tc:%d/%m/%Y %H:%M})")
                # A mesma conta da app e do results_table.

        if novo_op_id == atual["operator_id"] and str(nova_data) == str(atual["date"]):
            print("Já está assim: não há nada a mudar.")
            return
        if input("\nGravar? Escreve SIM: ").strip() != "SIM":
            print("Não gravei nada.")
            return
        cursor.execute(f"UPDATE `{ASSET_TABLE}` SET operator_id = %s, date = %s WHERE asset_id = %s",
                       (novo_op_id, nova_data, atual["asset_id"]))
        if cursor.rowcount != 1:
            conn.rollback()
            raise SystemExit(f"Esperava mudar 1 linha e mudou {cursor.rowcount}. Desfeito, nada gravado.")
        conn.commit()
        print("Gravado.")
    finally:
        cursor.close()
        conn.close()


if __name__ == "__main__":
    main()
