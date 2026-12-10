r"""
realinhar todos os casos de teste com a zona final (regras de 19/11, "v2"), para todos os numeros da tese
sairem da mesma versao do metodo. decidido pelo ze a 20/11.

para cada caso (por defeito CASO3 a CASO15), um a seguir ao outro:
  1) zona: recalcula a zona da tc com o pipeline/zone.py atual; se mudou, atualiza a linha da ct_zone
     (como o recalcular_zona_caso8: valores, computed_at e uma nota com a zona anterior nos avisos).
  2) toma nota do alinhamento mais recente do caso (o que vai ser substituido).
  3) realinha com a mesma funcao do botao "Alinhar" da app (crc/registration.py, run_alignment_batch):
     9 receitas, metricas na zona, escolha automatica, modelos 3d. usa a tc e o scan mais recentes do caso.
  4) so se o realinhamento acabar bem: apaga o alinhamento antigo (metricas, tentativas, modelos 3d e a
     linha do alinhamento; nos eventos da auditoria que apontavam para eles a ligacao fica vazia, o texto
     fica) e as pastas dele (Registration/<alinhamento> e Modelo3D/<alinhamento>). fica um evento na auditoria.
     se der erro, nao apaga nada: o caso fica com o alinhamento antigo (e o novo, interrompido, fica na bd).
os alinhamentos mais antigos do que o mais recente ficam todos (ex.: o do caso13 com o scan trocado).
os ids novos sao sempre maiores (a bd nunca reutiliza ids); as pastas novas tem o codigo do alinhamento novo.

antes de mexer em qualquer caso: confirma a migracao 011, mostra a lista do que vai fazer e pede SIM.
pede o login da app (utilizador e password), como a app, para a auditoria e as permissoes.
terminal: uma linha por caso; detalhe em assets\resultados\realinhamento_<data>_<hora>.txt.
~12 min por caso (zona ~3 + alinhamento ~9); ~2,5 h para os 13.

uso (na pasta do projeto):
  python -m experiments.alinhar_casos --utilizador <login> --operador Zé [--casos CASO6 CASO14] [--so-ver]
  --so-ver: so mostra a lista, nao mexe em nada.
"""
import argparse
import getpass
import re
import shutil
import time
from datetime import datetime
from pathlib import Path

from auth import auth, get_current_user, get_current_role, INACTIVE
from config import get_connection
from crc.add_asset import get_assets_dir, get_project_root
from crc.audit import log_audit_event
from crc.permissions import can
from crc.registration import (run_alignment_batch, get_available_ct_for_registration,
                              get_available_scan_for_registration, _model_dir, METODOS_PLANO)
from crc.utils import (ASSET_TABLE, CASE_TABLE, CT_TABLE, CT_SERIES_TABLE, CT_ZONE_TABLE, OPERATOR_TABLE,
                       REGISTRATION_TABLE, REGISTRATION_RUN_TABLE, REGISTRATION_METRIC_TABLE, MODEL_3D_TABLE,
                       AUDIT_TABLE)
from pipeline.ct_io import listar_series, ler_volume
from pipeline.zone import calcular_zona, VERSAO_ZONA

CASOS_POR_DEFEITO = [f"CASO{n}" for n in range(3, 16)]

LIGACOES_ESPERADAS = {
    ("registration", "registration_run_id"), ("registration_metric", "registration_id"),
    ("model_3d", "registration_id"), ("auditevent", "registration_id"), ("auditevent", "model_3d_id"),
}
# As únicas colunas da BD que apontam para registration_run, registration ou model_3d (migrações 004-008 e a
# auditoria). Se aparecer outra, o script não apaga nada (podia deixar a BD inconsistente).


def _num(valor):
    return None if valor is None else round(float(valor), 1)


def _numero_caso(caso):
    return int((re.findall(r"\d+", caso) or ["0"])[-1])


# ---------------------------------------------------------------------------------------------
# Verificações antes de começar

def _migracao_011_feita(cursor):
    cursor.execute(
        "SELECT CHECK_CLAUSE FROM information_schema.CHECK_CONSTRAINTS "
        "WHERE CONSTRAINT_SCHEMA = DATABASE() AND CONSTRAINT_NAME = 'ck_ct_zone_methods'"
    )
    linha = cursor.fetchone()
    return linha is not None and "simetria" in (linha["CHECK_CLAUSE"] or "")


def _ligacoes_inesperadas(cursor):
    cursor.execute(
        """
            SELECT LOWER(TABLE_NAME) AS tabela, COLUMN_NAME AS coluna, REFERENCED_TABLE_NAME AS aponta_para
            FROM information_schema.KEY_COLUMN_USAGE
            WHERE TABLE_SCHEMA = DATABASE() AND REFERENCED_TABLE_SCHEMA = DATABASE()
              AND LOWER(REFERENCED_TABLE_NAME) IN ('registration_run', 'registration', 'model_3d')
        """
    )
    return [l for l in cursor.fetchall() if (l["tabela"], l["coluna"]) not in LIGACOES_ESPERADAS]


def _operador(cursor, nome):
    cursor.execute(f"SELECT operator_id, name FROM `{OPERATOR_TABLE}` WHERE name LIKE %s", (f"%{nome}%",))
    achados = cursor.fetchall()
    if len(achados) != 1:
        cursor.execute(f"SELECT operator_id, name FROM `{OPERATOR_TABLE}` ORDER BY name")
        todos = ", ".join(f"{o['name']} (#{o['operator_id']})" for o in cursor.fetchall())
        raise SystemExit(f"'{nome}' dá {len(achados)} operadores; tem de dar 1. Operadores: {todos}.")
    return achados[0]


# ---------------------------------------------------------------------------------------------
# O plano de cada caso (só lê)

def _plano_caso(cursor, caso):
    cursor.execute(f"SELECT case_id FROM `{CASE_TABLE}` WHERE process_number = %s", (caso,))
    linha = cursor.fetchone()
    if linha is None:
        return {"caso": caso, "erro": "caso não existe na BD"}
    case_id = linha["case_id"]
    tcs = get_available_ct_for_registration(case_id)
    scans = get_available_scan_for_registration(case_id)
    if not tcs or not scans:
        return {"caso": caso, "case_id": case_id, "erro": "falta TC ou scan"}
    ct_id, ct_data, _, ct_link = tcs[0]
    scan_id, scan_data, _, _ = scans[0]
    # O mais recente de cada (data, depois n.º): no CASO13 é o 2.º scan (o 1.º era o do CASO12).

    cursor.execute(
        f"""
            SELECT z.ct_zone_id, z.complete, z.crest_z_mm, z.right_x_mm, z.left_x_mm, z.right_method,
                   z.left_method, z.midline_x_mm, z.feet_z_mm, z.head_z_mm, cs.series_uid, cs.ct_series_id
            FROM `{CT_SERIES_TABLE}` cs
            LEFT JOIN `{CT_ZONE_TABLE}` z ON z.ct_series_id = cs.ct_series_id
            WHERE cs.ct_id = %s AND cs.is_surface_series = 1
        """,
        (ct_id,),
    )
    serie = cursor.fetchone()

    cursor.execute(
        f"""
            SELECT rr.registration_run_id, rr.run_uuid, rr.started_at, rr.status, rr.link, rr.ct_id, rr.scan_id,
                   (SELECT r.recipe FROM `{REGISTRATION_TABLE}` r
                    WHERE r.registration_run_id = rr.registration_run_id AND r.is_selected = 1 LIMIT 1) AS escolhida
            FROM `{REGISTRATION_RUN_TABLE}` rr
            JOIN `{CT_TABLE}` c    ON c.ct_id = rr.ct_id
            JOIN `{ASSET_TABLE}` a ON a.asset_id = c.asset_id
            WHERE a.case_id = %s
            ORDER BY rr.started_at DESC, rr.registration_run_id DESC
            LIMIT 1
        """,
        (case_id,),
    )
    antigo = cursor.fetchone()
    if antigo is not None:
        cursor.execute(
            f"""
                SELECT m.model_3d_id, m.link FROM `{MODEL_3D_TABLE}` m
                JOIN `{REGISTRATION_TABLE}` r ON r.registration_id = m.registration_id
                WHERE r.registration_run_id = %s
            """,
            (antigo["registration_run_id"],),
        )
        antigo["modelos"] = cursor.fetchall()
    return {"caso": caso, "case_id": case_id, "ct_id": ct_id, "ct_data": ct_data, "ct_link": ct_link,
            "scan_id": scan_id, "scan_data": scan_data, "serie": serie, "antigo": antigo, "erro": None}


def _mostrar_plano(p):
    if p["erro"]:
        return f"{p['caso']:<7} NÃO FAÇO NADA: {p['erro']}"
    a = p["antigo"]
    zona = "sem zona guardada (a app calcula)" if not p["serie"] or p["serie"]["ct_zone_id"] is None \
        else f"zona #{p['serie']['ct_zone_id']}"
    if a is None:
        substitui = "sem alinhamento anterior (não apaga nada)"
    else:
        outro_par = "" if (a["ct_id"], a["scan_id"]) == (p["ct_id"], p["scan_id"]) else \
            f" [era TC #{a['ct_id']} + scan #{a['scan_id']}]"
        substitui = (f"apaga {a['run_uuid'][:8]} de {a['started_at']:%d/%m %H:%M} ({a['status']}, "
                     f"escolhida {a['escolhida'] or 'nenhuma'}, {len(a['modelos'])} modelo(s) 3D){outro_par}")
    return (f"{p['caso']:<7} TC #{p['ct_id']} ({p['ct_data']:%d/%m}) + scan #{p['scan_id']} "
            f"({p['scan_data']:%d/%m}) | {zona} | {substitui}")


# ---------------------------------------------------------------------------------------------
# 1) A zona

def _atualizar_zona(p, raiz, txt):
    """Recalcula a zona da série; se mudou, atualiza a linha da ct_zone. Devolve um texto curto."""
    s = p["serie"]
    if not s or s["ct_zone_id"] is None:
        return "sem zona guardada (calculada no alinhamento)"
    series = listar_series(str(raiz / p["ct_link"]))
    if s["series_uid"] not in series:
        raise RuntimeError("a série da zona não está na pasta da TC")
    volume = ler_volume(series[s["series_uid"]]["ficheiros"])
    nova = calcular_zona(volume)
    del volume

    campos = (
        ("completa", int(bool(s["complete"])), int(nova["completa"])),
        ("crista", _num(s["crest_z_mm"]), _num(nova["z_crista_mm"])),
        ("dir.", _num(s["right_x_mm"]), _num(nova["x_direita_mm"])),
        ("esq.", _num(s["left_x_mm"]), _num(nova["x_esquerda_mm"])),
        ("método dir.", s["right_method"], METODOS_PLANO.get(nova["metodo_direita"])),
        ("método esq.", s["left_method"], METODOS_PLANO.get(nova["metodo_esquerda"])),
        ("meio", _num(s["midline_x_mm"]), _num(nova["meio_x_mm"])),
        ("pés", _num(s["feet_z_mm"]), _num(nova["z_pes_mm"])),
        ("crânio", _num(s["head_z_mm"]), _num(nova["z_cabeca_mm"])),
    )
    print("  zona guardada vs nova: " + "; ".join(f"{n} {a} → {b}" if a != b else f"{n} {a}"
                                                   for n, a, b in campos), file=txt)
    for aviso in nova["avisos"]:
        print(f"  aviso da zona: {aviso}", file=txt)
    if all(a == b for _, a, b in campos):
        return "zona igual"

    conn = get_connection()
    if conn is None:
        raise RuntimeError("sem ligação à BD para gravar a zona")
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(f"SELECT run_uuid FROM `{REGISTRATION_RUN_TABLE}` WHERE ct_zone_id = %s ORDER BY started_at",
                       (s["ct_zone_id"],))
        runs = [r["run_uuid"][:8] for r in cursor.fetchall()]
        agora = datetime.now().replace(microsecond=0)
        nota = (f"Zona recalculada com o pipeline/zone.py atual ({VERSAO_ZONA}) a {agora:%d/%m/%Y %H:%M} "
                f"(antes: crista z = {_num(s['crest_z_mm'])}, "
                f"plano direito x = {_num(s['right_x_mm'])} ({s['right_method'] or '—'}), "
                f"plano esquerdo x = {_num(s['left_x_mm'])} ({s['left_method'] or '—'})); "
                f"alinhamentos anteriores a esta data usaram a zona anterior"
                + (f" ({', '.join(runs)})." if runs else "."))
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
             _num(nova["z_cabeca_mm"]), "\n".join(nova["avisos"] + [nota]), agora, s["ct_zone_id"]),
        )
        if cursor.rowcount != 1:
            conn.rollback()
            raise RuntimeError(f"a gravar a zona mudaram {cursor.rowcount} linhas em vez de 1 (desfeito)")
        conn.commit()
    finally:
        cursor.close()
        conn.close()
    print(f"  zona gravada. nota: {nota}", file=txt)
    return "zona MUDOU: " + "; ".join(f"{n} {a} → {b}" for n, a, b in campos if a != b)


# ---------------------------------------------------------------------------------------------
# 4) Apagar o alinhamento antigo

def _apagar_antigo(p, novo_uuid, raiz, txt):
    """Apaga da BD e do disco o alinhamento antigo do caso. Devolve um texto curto."""
    a = p["antigo"]
    if a is None:
        return "nada a apagar"
    if a["run_uuid"] == novo_uuid:
        raise RuntimeError("o alinhamento a apagar é o novo (não apago)")

    conn = get_connection()
    if conn is None:
        raise RuntimeError("sem ligação à BD para apagar o alinhamento antigo")
    cursor = conn.cursor(dictionary=True)
    try:
        run_id = a["registration_run_id"]
        cursor.execute(f"SELECT registration_id FROM `{REGISTRATION_TABLE}` WHERE registration_run_id = %s", (run_id,))
        regs = [l["registration_id"] for l in cursor.fetchall()]
        modelos = [m["model_3d_id"] for m in a["modelos"]]
        contagem = {}
        if modelos:
            marcas = ", ".join(["%s"] * len(modelos))
            cursor.execute(f"UPDATE `{AUDIT_TABLE}` SET model_3d_id = NULL WHERE model_3d_id IN ({marcas})", modelos)
            contagem["auditoria (modelos)"] = cursor.rowcount
            cursor.execute(f"DELETE FROM `{MODEL_3D_TABLE}` WHERE model_3d_id IN ({marcas})", modelos)
            contagem["model_3d"] = cursor.rowcount
        if regs:
            marcas = ", ".join(["%s"] * len(regs))
            cursor.execute(f"UPDATE `{AUDIT_TABLE}` SET registration_id = NULL WHERE registration_id IN ({marcas})", regs)
            contagem["auditoria (tentativas)"] = cursor.rowcount
            cursor.execute(f"DELETE FROM `{REGISTRATION_METRIC_TABLE}` WHERE registration_id IN ({marcas})", regs)
            contagem["registration_metric"] = cursor.rowcount
            cursor.execute(f"DELETE FROM `{REGISTRATION_TABLE}` WHERE registration_run_id = %s", (run_id,))
            contagem["registration"] = cursor.rowcount
        cursor.execute(f"DELETE FROM `{REGISTRATION_RUN_TABLE}` WHERE registration_run_id = %s", (run_id,))
        if cursor.rowcount != 1:
            conn.rollback()
            raise RuntimeError(f"a apagar o alinhamento mudaram {cursor.rowcount} linhas em vez de 1 (desfeito)")
        contagem["registration_run"] = 1
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        cursor.close()
        conn.close()
    print("  apagado na BD: " + ", ".join(f"{k} {v}" for k, v in contagem.items()), file=txt)

    # As pastas: só as do próprio alinhamento, e só dentro de assets
    assets = Path(get_assets_dir()).resolve()
    pastas = []
    if a["link"]:
        pasta_run = (raiz / a["link"]).resolve()
        pastas = [pasta_run, Path(_model_dir(pasta_run)).resolve()]
    apagadas, problemas = [], []
    for pasta in pastas:
        if assets not in pasta.parents or a["run_uuid"][:8] not in pasta.name:
            problemas.append(f"não apaguei {pasta} (fora de assets ou não é a pasta do alinhamento)")
            continue
        if pasta.exists():
            try:
                shutil.rmtree(pasta)
                apagadas.append(str(pasta.relative_to(assets)))
            except OSError as e:
                problemas.append(f"não consegui apagar {pasta}: {e}")
    dentro = [str(pasta) for pasta in pastas]
    for m in a["modelos"]:
        ficheiro = (raiz / m["link"]).resolve()
        if not any(str(ficheiro).startswith(d) for d in dentro) and ficheiro.exists():
            problemas.append(f"modelo 3D fora da pasta do alinhamento, ficou no disco: {m['link']}")
    for linha in apagadas:
        print(f"  pasta apagada: {linha}", file=txt)
    for linha in problemas:
        print(f"  ATENÇÃO: {linha}", file=txt)

    log_audit_event(get_current_user(), p["case_id"],
                    f"Alinhamento {a['run_uuid'][:8]} apagado: substituído pelo {novo_uuid[:8]} "
                    f"(realinhamento de todos os casos com a zona final, {VERSAO_ZONA})")
    return f"apagado {a['run_uuid'][:8]}" + (f" ({len(problemas)} aviso(s) no txt)" if problemas else "")


# ---------------------------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--utilizador", required=True, help="login da app (para a auditoria e as permissões)")
    parser.add_argument("--operador", required=True, help="parte do nome do operador do alinhamento, ex.: Zé")
    parser.add_argument("--casos", nargs="*", help="só estes casos (por defeito CASO3 a CASO15)")
    parser.add_argument("--so-ver", action="store_true", help="só mostra a lista, não mexe em nada")
    args = parser.parse_args()
    casos = sorted(args.casos or CASOS_POR_DEFEITO, key=_numero_caso)

    entrada = auth(args.utilizador, getpass.getpass(f"Password da app para {args.utilizador}: "))
    if entrada is INACTIVE or entrada == INACTIVE:
        raise SystemExit("Conta inativa.")
    if not entrada:
        raise SystemExit("Login falhou (utilizador ou password errados, ou sem ligação à BD).")
    if not can(get_current_role(), "assets_editar"):
        raise SystemExit("Esta conta não tem permissão para alinhar.")

    conn = get_connection()
    if conn is None:
        raise SystemExit("Não foi possível ligar à base de dados.")
    cursor = conn.cursor(dictionary=True)
    try:
        if not _migracao_011_feita(cursor):
            raise SystemExit("⚠ A migração 011 ainda não correu (a BD não aceita 'simetria'). "
                             "Corre db/migrations/011_ct_zone_simetria.sql no HeidiSQL primeiro.")
        extra = _ligacoes_inesperadas(cursor)
        if extra:
            raise SystemExit("Há tabelas que apontam para os alinhamentos e que o script não conhece: "
                             + ", ".join(f"{l['tabela']}.{l['coluna']} → {l['aponta_para']}" for l in extra)
                             + ". Não faço nada.")
        operador = _operador(cursor, args.operador)
        planos = [_plano_caso(cursor, caso) for caso in casos]
    finally:
        cursor.close()
        conn.close()

    print(f"\nOperador dos alinhamentos novos: {operador['name']} (#{operador['operator_id']}). "
          f"Utilizador: {get_current_user()}.\n")
    for p in planos:
        print("  " + _mostrar_plano(p))
    a_fazer = [p for p in planos if not p["erro"]]
    print(f"\n{len(a_fazer)} caso(s); ~12 min cada (~{len(a_fazer) * 12 / 60:.1f} h).")
    print("Para cada um: zona → alinhar → só se correr bem, apagar o alinhamento antigo e as pastas dele.")
    if args.so_ver:
        print("(--so-ver: não mexi em nada.)")
        return
    if input("\nComeçar? Escreve SIM: ").strip() != "SIM":
        print("Não fiz nada.")
        return

    raiz = Path(get_project_root())
    pasta_saida = Path(get_assets_dir()) / "resultados"
    pasta_saida.mkdir(parents=True, exist_ok=True)
    caminho = pasta_saida / f"realinhamento_{datetime.now():%Y-%m-%d_%Hh%M}.txt"
    with open(caminho, "w", encoding="utf-8") as txt:
        print(f"Realinhamento com a zona final ({VERSAO_ZONA}), {datetime.now():%d/%m/%Y %H:%M}, "
              f"utilizador {get_current_user()}, operador {operador['name']}.", file=txt)
        for i, p in enumerate(a_fazer, 1):
            inicio = time.time()
            print(f"\n=== {_mostrar_plano(p)} ===", file=txt)
            prefixo = f"[{i}/{len(a_fazer)}] {p['caso']:<7}"

            def report(passo, total, texto):
                print(f"\r{prefixo} {passo}/{total} {texto:<60}", end="", flush=True)

            partes = []
            try:
                print(f"\r{prefixo} a calcular a zona…{' ' * 40}", end="", flush=True)
                partes.append(_atualizar_zona(p, raiz, txt))
            except Exception as e:
                print(f"\r{prefixo} ERRO na zona: {e}. Não alinhei nem apaguei nada.{' ' * 20}", flush=True)
                print(f"  ERRO na zona: {e}", file=txt)
                txt.flush()
                continue

            try:
                ok, resumo, erro = run_alignment_batch(p["ct_id"], p["scan_id"], operador["operator_id"], report)
            except Exception as e:
                ok, resumo, erro = False, None, f"erro inesperado: {e}"
            novo = (resumo or {}).get("run_id")
            if not ok:
                partes.append(f"ALINHAMENTO FALHOU ({erro}); ficou o antigo")
                print(f"  alinhamento novo {novo[:8] if novo else '—'} falhou: {erro}. Não apaguei nada.", file=txt)
            else:
                escolhida = resumo.get("escolhida") or "nenhuma"
                consenso = {True: "consenso", False: "sem consenso"}.get(resumo.get("ha_consenso"), "")
                n_ok = sum(1 for t in resumo["receitas"] if t["status"] == "sucesso")
                partes.append(f"novo {novo[:8]}: {n_ok}/{len(resumo['receitas'])}, escolhida {escolhida}"
                              + (f" ({consenso})" if consenso else ""))
                print(f"  alinhamento novo {novo[:8]}: escolhida {escolhida}; razão: {resumo.get('razao')}", file=txt)
                for aviso in resumo.get("avisos_modelos_3d", []):
                    print(f"  aviso dos modelos 3D: {aviso}", file=txt)
                try:
                    partes.append(_apagar_antigo(p, novo, raiz, txt))
                except Exception as e:
                    partes.append(f"ERRO a apagar o antigo ({e})")
                    print(f"  ERRO a apagar o antigo: {e}", file=txt)

            minutos = (time.time() - inicio) / 60
            print(f"\r{prefixo} " + " | ".join(partes) + f"  ({minutos:.0f} min){' ' * 10}", flush=True)
            print(f"  ({minutos:.0f} min)", file=txt)
            txt.flush()
    print(f"\nDetalhe em: {caminho}")
    print("A seguir: python -m experiments.results_table")


if __name__ == "__main__":
    main()
