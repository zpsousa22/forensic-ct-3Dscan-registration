r"""
correcao de dados (zona v2, ver claude/Zona_v2_Plano.md): recalcula a zona de um caso com o pipeline/zone.py
atual (v2) e atualiza a linha desse caso na ct_zone. feito para o caso8: a zona v1 tomou o corpo do esterno
(serrado na autopsia) pela clavicula direita.

nao muda a estrutura da bd (decisao do ze, 9/11): so atualiza os valores da linha que ja existe, o
computed_at (passa a ser a hora de agora: zonas calculadas antes de 9/11 = v1, depois = v2) e os avisos,
onde fica uma nota com os valores v1 antigos e os alinhamentos que os usaram.
os alinhamentos antigos ficam como estao (continuam ligados a esta linha; a nota explica que usaram a zona anterior).
serve para qualquer caso (--caso): usado no caso8 (v1 -> v2, 9/11) e no caso10 (correcao da margem, 12/11).

mostra a zona guardada e a nova lado a lado e so grava se se escrever SIM. se forem iguais, nao grava nada.
depois disto, voltar a correr o alinhamento do caso na app (usa a zona ja corrigida).

uso (na pasta do projeto; ~2-3 min a ler a tc):
  python -m experiments.recalcular_zona_caso8 --caso CASO8
"""
import argparse
from datetime import datetime
from pathlib import Path

from config import get_connection
from crc.add_asset import get_project_root
from crc.utils import ASSET_TABLE, CT_TABLE, CASE_TABLE, CT_SERIES_TABLE, CT_ZONE_TABLE, REGISTRATION_RUN_TABLE
from pipeline.ct_io import listar_series, ler_volume
from pipeline.zone import calcular_zona, VERSAO_ZONA

METODOS_PLANO = {"clavícula": "clavicula", "acrómio pela omoplata (A2)": "omoplata"}
# O mesmo mapa do crc/registration.py (nome por extenso no zone.py -> nome curto na BD).


def _num(valor):
    return None if valor is None else round(float(valor), 1)
    # Como no save_ct_zone: uma casa decimal.


def _ler(cursor, caso):
    """A linha da ct_zone do caso, com a pasta da TC e a série (a de superfície, a mesma da pele)."""
    cursor.execute(
        f"""
            SELECT z.ct_zone_id, z.complete, z.crest_z_mm, z.right_x_mm, z.left_x_mm, z.right_method,
                   z.left_method, z.midline_x_mm, z.feet_z_mm, z.head_z_mm, z.warnings, z.computed_at,
                   cs.series_uid, c.link
            FROM `{CT_ZONE_TABLE}` z
            JOIN `{CT_SERIES_TABLE}` cs ON cs.ct_series_id = z.ct_series_id
            JOIN `{CT_TABLE}` c         ON c.ct_id = cs.ct_id
            JOIN `{ASSET_TABLE}` a      ON a.asset_id = c.asset_id
            JOIN `{CASE_TABLE}` k       ON k.case_id = a.case_id
            WHERE k.process_number = %s
        """,
        (caso,),
    )
    return cursor.fetchall()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--caso", required=True, help="n.º de processo, ex.: CASO8")
    args = parser.parse_args()

    conn = get_connection()
    if conn is None:
        raise SystemExit("Não foi possível ligar à base de dados.")
    cursor = conn.cursor(dictionary=True)
    try:
        linhas = _ler(cursor, args.caso)
        if len(linhas) != 1:
            raise SystemExit(f"{args.caso}: esperava 1 zona na ct_zone e há {len(linhas)}. Não faço nada.")
        antiga = linhas[0]

        cursor.execute(
            f"SELECT run_uuid, started_at FROM `{REGISTRATION_RUN_TABLE}` WHERE ct_zone_id = %s ORDER BY started_at",
            (antiga["ct_zone_id"],),
        )
        runs = cursor.fetchall()

        print(f"{args.caso}: zona {antiga['ct_zone_id']} guardada a {antiga['computed_at']:%d/%m/%Y %H:%M}, "
              f"usada por {len(runs)} alinhamento(s): " + ", ".join(r["run_uuid"][:8] for r in runs))
        print(f"A ler a TC e a calcular a zona {VERSAO_ZONA}…")
        pasta = Path(get_project_root()) / antiga["link"]
        series = listar_series(str(pasta))
        if antiga["series_uid"] not in series:
            raise SystemExit("A série da zona não está na pasta da TC. Não faço nada.")
        volume = ler_volume(series[antiga["series_uid"]]["ficheiros"])
        nova = calcular_zona(volume)
        del volume

        campos = (
            ("completa", int(bool(antiga["complete"])), int(nova["completa"])),
            ("crista z", _num(antiga["crest_z_mm"]), _num(nova["z_crista_mm"])),
            ("plano direito x", _num(antiga["right_x_mm"]), _num(nova["x_direita_mm"])),
            ("plano esquerdo x", _num(antiga["left_x_mm"]), _num(nova["x_esquerda_mm"])),
            ("método direito", antiga["right_method"], METODOS_PLANO.get(nova["metodo_direita"])),
            ("método esquerdo", antiga["left_method"], METODOS_PLANO.get(nova["metodo_esquerda"])),
            ("meio x", _num(antiga["midline_x_mm"]), _num(nova["meio_x_mm"])),
            ("pés z", _num(antiga["feet_z_mm"]), _num(nova["z_pes_mm"])),
            ("crânio z", _num(antiga["head_z_mm"]), _num(nova["z_cabeca_mm"])),
        )
        print(f"\n  {'':<17} {'guardada':>14} {'nova':>14}")
        for nome, a, n in campos:
            print(f"  {nome:<17} {str(a):>14} {str(n):>14}{'   ← muda' if a != n else ''}")
        print(f"  avisos guardados: {antiga['warnings'] or '—'}")
        print(f"  avisos novos:     {' | '.join(nova['avisos']) or '—'}")

        if all(a == n for _, a, n in campos):
            print("\nA zona nova é igual à guardada: não há nada a corrigir.")
            return

        agora = datetime.now().replace(microsecond=0)
        nota = (f"Zona recalculada com o pipeline/zone.py atual ({VERSAO_ZONA}) a {agora:%d/%m/%Y %H:%M} "
                f"(antes: crista z = {_num(antiga['crest_z_mm'])}, "
                f"plano direito x = {_num(antiga['right_x_mm'])} ({antiga['right_method'] or '—'}), "
                f"plano esquerdo x = {_num(antiga['left_x_mm'])} ({antiga['left_method'] or '—'})); "
                f"alinhamentos anteriores a esta data usaram a zona anterior"
                + (f" ({', '.join(r['run_uuid'][:8] for r in runs)})." if runs else "."))
        avisos = nova["avisos"] + [nota]
        print(f"\nNota que fica nos avisos:\n  {nota}")

        if input("\nGravar a zona nova nesta linha da ct_zone? Escreve SIM: ").strip() != "SIM":
            print("Não gravei nada.")
            return

        cursor.execute(
            f"""
                UPDATE `{CT_ZONE_TABLE}`
                SET complete = %s, crest_z_mm = %s, right_x_mm = %s, left_x_mm = %s, right_method = %s,
                    left_method = %s, midline_x_mm = %s, feet_z_mm = %s, head_z_mm = %s, warnings = %s,
                    computed_at = %s
                WHERE ct_zone_id = %s
            """,
            (int(nova["completa"]), _num(nova["z_crista_mm"]), _num(nova["x_direita_mm"]),
             _num(nova["x_esquerda_mm"]), METODOS_PLANO.get(nova["metodo_direita"]),
             METODOS_PLANO.get(nova["metodo_esquerda"]), _num(nova["meio_x_mm"]), _num(nova["z_pes_mm"]),
             _num(nova["z_cabeca_mm"]), "\n".join(avisos), agora, antiga["ct_zone_id"]),
        )
        if cursor.rowcount != 1:
            conn.rollback()
            raise SystemExit(f"Esperava mudar 1 linha e mudou {cursor.rowcount}. Desfeito, nada gravado.")
        conn.commit()
        print(f"Gravado: zona {antiga['ct_zone_id']} do {args.caso} atualizada para a {VERSAO_ZONA}. "
              f"Agora volta a correr o alinhamento do {args.caso} na app.")
    finally:
        cursor.close()
        conn.close()


if __name__ == "__main__":
    main()
