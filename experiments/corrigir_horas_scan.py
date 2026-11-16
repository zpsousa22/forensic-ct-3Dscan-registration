r"""
correcao de dados (12/11/2026): datas e horas do scan mal introduzidas na app, em 5 casos.
  caso2: data do scan 03/11 -> 02/11 (horas 11:03-11:07 certas; dava 1448 min entre a tc e o scan)
  caso3: scan 12:11-12:17 -> 12:14-12:20 (comecava antes da tc: -1 min)
  caso5: scan 15:16-15:27 -> 15:19-15:27
  caso6: scan 11:57-12:07 -> 11:49-11:59 (menos 8 min nas duas)
  caso8: scan 16:22-16:29 -> 16:14-16:21 (menos 8 min nas duas)
valores dados pelo ze a 12/11.

so mexe na linha do scan de cada caso (scan_start_time, scan_end_time) e, no caso2, na data do asset
do scan. nao mexe na tc, nos alinhamentos nem nos ficheiros (a pasta Scan\caso10_Scan_03-11-2026 do
caso2 mantem o nome; e so um nome, os caminhos na bd continuam certos).
o intervalo gravado nos alinhamentos antigos fica com o valor antigo: o experiments/results_table.py
calcula o intervalo a partir da tc e do scan (desde 12/11), por isso mostra o valor corrigido.

mostra atual -> novo (e o intervalo tc -> scan antes e depois) e so grava se se escrever SIM.
tudo numa transacao: ou grava todos ou nenhum. pode correr-se outra vez: os casos ja corrigidos ficam iguais.

uso (na pasta do projeto):
  python -m experiments.corrigir_horas_scan
"""
from datetime import date, datetime, time, timedelta

from config import get_connection
from crc.utils import ASSET_TABLE, SCAN_TABLE, CASE_TABLE, CT_TABLE, CT_SERIES_TABLE

CORRECOES = {
    # caso: {campo: valor novo}; só os campos que mudam
    "CASO2": {"data": date(2026, 11, 2)},
    "CASO3": {"inicio": time(12, 14), "fim": time(12, 20)},
    "CASO5": {"inicio": time(15, 19), "fim": time(15, 27)},
    "CASO6": {"inicio": time(11, 49), "fim": time(11, 59)},
    "CASO8": {"inicio": time(16, 14), "fim": time(16, 21)},
}
# Valores absolutos (e não "menos 8 min"), para o script poder correr outra vez sem tirar 8 min de novo.


def _hora(valor):
    """O MySQL devolve TIME como timedelta (tempo desde a meia-noite)."""
    if valor is None or isinstance(valor, time):
        return valor
    return (datetime.min + valor).time()


def _intervalo(tc, data_scan, inicio):
    if tc is None or data_scan is None or inicio is None:
        return None
    return round((datetime.combine(data_scan, inicio) - tc).total_seconds() / 60)
    # A mesma conta da app (crc/registration.py) e do results_table.


def _ler(cursor, caso):
    """O scan do caso (tem de ser só um) e a hora da TC (série da pele)."""
    cursor.execute(
        f"""
            SELECT s.scan_id, sa.asset_id, sa.date, s.scan_start_time, s.scan_end_time
            FROM `{CASE_TABLE}` k
            JOIN `{ASSET_TABLE}` sa ON sa.case_id = k.case_id
            JOIN `{SCAN_TABLE}` s   ON s.asset_id = sa.asset_id
            WHERE k.process_number = %s
        """,
        (caso,),
    )
    scans = cursor.fetchall()
    cursor.execute(
        f"""
            SELECT cs.acquisition_datetime
            FROM `{CASE_TABLE}` k
            JOIN `{ASSET_TABLE}` ca     ON ca.case_id = k.case_id
            JOIN `{CT_TABLE}` c         ON c.asset_id = ca.asset_id
            JOIN `{CT_SERIES_TABLE}` cs ON cs.ct_id = c.ct_id AND cs.is_surface_series = 1
            WHERE k.process_number = %s
        """,
        (caso,),
    )
    tcs = cursor.fetchall()
    return scans, tcs


def main():
    conn = get_connection()
    if conn is None:
        raise SystemExit("Não foi possível ligar à base de dados.")
    cursor = conn.cursor(dictionary=True)
    try:
        planos = []
        for caso, novo in CORRECOES.items():
            scans, tcs = _ler(cursor, caso)
            if len(scans) != 1 or len(tcs) != 1:
                raise SystemExit(f"{caso}: esperava 1 scan e 1 TC e há {len(scans)} scan(s) e {len(tcs)} TC. "
                                 f"Não faço nada.")
            s, tc = scans[0], tcs[0]["acquisition_datetime"]
            atual = {"data": s["date"], "inicio": _hora(s["scan_start_time"]), "fim": _hora(s["scan_end_time"])}
            depois = {**atual, **novo}
            if depois["inicio"] is not None and depois["fim"] is not None and depois["fim"] < depois["inicio"]:
                raise SystemExit(f"{caso}: a hora de fim ficava antes da de início. Não faço nada.")
            planos.append((caso, s, atual, depois))

            print(f"\n{caso} (scan {s['scan_id']}) — TC às {tc:%d/%m/%Y %H:%M:%S}")
            for campo in ("data", "inicio", "fim"):
                marca = "   ← muda" if atual[campo] != depois[campo] else ""
                print(f"  {campo:<7} {str(atual[campo]):>12} -> {str(depois[campo]):<12}{marca}")
            print(f"  intervalo TC -> scan: {_intervalo(tc, atual['data'], atual['inicio'])} min "
                  f"-> {_intervalo(tc, depois['data'], depois['inicio'])} min")

        if input("\nGravar estas correções? Escreve SIM: ").strip() != "SIM":
            print("Não gravei nada.")
            return

        for caso, s, atual, depois in planos:
            cursor.execute(
                f"UPDATE `{SCAN_TABLE}` SET scan_start_time = %s, scan_end_time = %s WHERE scan_id = %s",
                (depois["inicio"], depois["fim"], s["scan_id"]),
            )
            if cursor.rowcount not in (0, 1):
                raise RuntimeError(f"{caso}: o UPDATE do scan mexeu em {cursor.rowcount} linhas")
            # 0 = valores já iguais (o MySQL não conta como mudança); 1 = mudou.
            if depois["data"] != atual["data"]:
                cursor.execute(f"UPDATE `{ASSET_TABLE}` SET date = %s WHERE asset_id = %s",
                               (depois["data"], s["asset_id"]))
                if cursor.rowcount != 1:
                    raise RuntimeError(f"{caso}: o UPDATE da data mexeu em {cursor.rowcount} linhas")
        conn.commit()
        print("Gravado. Confirma com a consulta no HeidiSQL ou com o results_table.")
    except Exception:
        conn.rollback()
        print("Erro: desfeito, nada gravado.")
        raise
    finally:
        cursor.close()
        conn.close()


if __name__ == "__main__":
    main()
