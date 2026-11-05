# Estatísticas da app: contagens e números para o ecrã Estatísticas (UI/UI_stats.py).
# Só lê a base de dados (não grava nada). Os alinhamentos de antes da escolha automática
# (sem selection_reason) contam nos totais mas não na escolha nem nos gráficos.
from config import get_connection
from crc.utils import CASE_TABLE, ASSET_TABLE, CT_TABLE, SCAN_TABLE, REGISTRATION_TABLE, REGISTRATION_RUN_TABLE, REGISTRATION_METRIC_TABLE


#Função que diz o método fino de uma receita: 'fpfh+trim+curv' -> 'trim+curv'; 'pca+gicp' -> 'gicp'
# (pca+X e fpfh+X contam juntos, como no consenso)
def _metodo_fino(receita):
    return receita.split("+", 1)[1] if receita and "+" in receita else receita


#Função que devolve tudo o que o ecrã das Estatísticas mostra, num dicionário (ou None se não ligar à BD):
#  totais: casos, casos_ativos, tc, scans, alinhamentos, duracao_media_s
#  escolha: com_consenso, sem_consenso, sem_escolha (só alinhamentos com escolha automática)
#  metodos: {método fino: n.º de vezes escolhido}
#  medianas: [(caso, mediana na zona da escolhida)] — o alinhamento mais recente com escolhida de cada caso
def get_stats():
    conn = get_connection()
    if conn is None:
        return None

    cursor = conn.cursor()
    try:
        # 1) Totais
        cursor.execute(f"SELECT COUNT(*), COALESCE(SUM(status = 1), 0) FROM `{CASE_TABLE}`")
        casos, casos_ativos = cursor.fetchone()
        cursor.execute(f"SELECT COUNT(*) FROM `{CT_TABLE}`")
        (tc,) = cursor.fetchone()
        cursor.execute(f"SELECT COUNT(*) FROM `{SCAN_TABLE}`")
        (scans,) = cursor.fetchone()
        cursor.execute(
            f"SELECT COUNT(*), AVG(duration_s) FROM `{REGISTRATION_RUN_TABLE}` WHERE status = 'concluido'"
        )
        alinhamentos, duracao_media = cursor.fetchone()

        # 2) Resultado da escolha automática (um por alinhamento que passou pela escolha)
        cursor.execute(
            f"""
                SELECT rr.has_consensus,
                       (SELECT COUNT(*) FROM `{REGISTRATION_TABLE}` r
                        WHERE r.registration_run_id = rr.registration_run_id AND r.is_selected = 1)
                FROM `{REGISTRATION_RUN_TABLE}` rr
                WHERE rr.selection_reason IS NOT NULL
            """
        )
        escolha = {"com_consenso": 0, "sem_consenso": 0, "sem_escolha": 0}
        for consenso, n_escolhidas in cursor.fetchall():
            if not n_escolhidas:
                escolha["sem_escolha"] += 1
            elif consenso:
                escolha["com_consenso"] += 1
            else:
                escolha["sem_consenso"] += 1

        # 3) Método escolhido
        cursor.execute(
            f"""
                SELECT r.recipe
                FROM `{REGISTRATION_TABLE}` r
                INNER JOIN `{REGISTRATION_RUN_TABLE}` rr ON rr.registration_run_id = r.registration_run_id
                WHERE r.is_selected = 1 AND rr.selection_reason IS NOT NULL
            """
        )
        metodos = {}
        for (receita,) in cursor.fetchall():
            metodo = _metodo_fino(receita)
            metodos[metodo] = metodos.get(metodo, 0) + 1

        # 4) Mediana na zona da escolhida, por caso (fica o alinhamento mais recente de cada caso)
        cursor.execute(
            f"""
                SELECT k.process_number, m.median_mm
                FROM `{REGISTRATION_RUN_TABLE}` rr
                INNER JOIN `{REGISTRATION_TABLE}` r
                        ON r.registration_run_id = rr.registration_run_id AND r.is_selected = 1
                INNER JOIN `{REGISTRATION_METRIC_TABLE}` m
                        ON m.registration_id = r.registration_id AND m.zone = 'zona'
                INNER JOIN `{CT_TABLE}` c ON c.ct_id = rr.ct_id
                INNER JOIN `{ASSET_TABLE}` a ON a.asset_id = c.asset_id
                INNER JOIN `{CASE_TABLE}` k ON k.case_id = a.case_id
                ORDER BY rr.started_at, rr.registration_run_id
            """
        )
        por_caso = {}
        for caso, mediana in cursor.fetchall():
            por_caso[caso] = float(mediana)  # os mais recentes vêm no fim e ficam por cima
        medianas = sorted(por_caso.items())

        return {
            "totais": {
                "casos": casos, "casos_ativos": int(casos_ativos), "tc": tc, "scans": scans,
                "alinhamentos": alinhamentos,
                "duracao_media_s": float(duracao_media) if duracao_media is not None else None,
            },
            "escolha": escolha,
            "metodos": metodos,
            "medianas": medianas,
        }
    except Exception as e:
        print("Erro ao calcular as estatísticas:", e)
        return None
    finally:
        cursor.close()
        conn.close()
