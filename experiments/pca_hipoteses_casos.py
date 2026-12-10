r"""
teste (fica em experiments, nao entra na app): valores proprios das duas peles e fitness das 4 orientacoes do PCA, por caso.
nao grava nada na bd; so le. escreve um csv novo na pasta de resultados.

para cada caso de teste (o alinhamento mais recente com escolha automatica; fora CASO1, CASO2 e CASO7):
  1) le o scan e a pele da tc ja guardada (pele_tc_*.stl; se nao existir, o caso e saltado: nao a recalculo)
  2) subamostra as duas peles como o pipeline (voxel de 3 mm) e corre o PCA
  3) valores proprios: desvio-padrao ao longo de cada eixo (mm) e diferenca relativa entre eixos seguidos,
     (l1-l2)/l1 e (l2-l3)/l2, em %, a mesma conta da regra de recusa dos 10 %, para a tc e para o scan
  4) fitness a 20 mm das 4 orientacoes (h0 = nao virar; h1 = meia volta em torno do eixo longitudinal;
     h2 e h3 = meia volta em torno dos outros dois) e qual o PCA escolheu
  5) orientacao correta = a hipotese cuja rotacao fica mais perto (em graus) da rotacao da tentativa escolhida
     pela app; virado = o PCA escolheu outra que nao a correta

csv (; e virgula decimal): pca_hipoteses.csv na pasta de resultados. tempo: ~1 min por caso (leitura do scan).

uso (na pasta do projeto):
  python -m experiments.pca_hipoteses_casos [--pasta assets\resultados\<pasta>]
"""
import argparse
import csv
from pathlib import Path

import numpy as np
import trimesh

from config import get_connection
from crc.registration import get_alignment_inputs
from experiments.plot_resultados_casos import _ultima_pasta
from experiments.results_table import EXCLUIDOS, _chave_caso, _matriz
from pipeline.alignment.coarse_pca import alinhar_pca, eixos_principais
from pipeline.pipelines import PARAMETROS
from pipeline.prepare import subamostrar
from pipeline.scan_io import ler_scan

COLUNAS = ["caso", "virado", "pca_escolheu", "correta", "angulo_correta_graus",
           "fitness_escolhida_pct", "fitness_correta_pct", "margem_pct",
           "fitness_h0_pct", "fitness_h1_pct", "fitness_h2_pct", "fitness_h3_pct",
           "tc_sd1_mm", "tc_sd2_mm", "tc_sd3_mm", "tc_dif12_pct", "tc_dif23_pct",
           "scan_sd1_mm", "scan_sd2_mm", "scan_sd3_mm", "scan_dif12_pct", "scan_dif23_pct", "erro"]


def _num(valor, casas=1):
    return "" if valor is None else f"{float(valor):.{casas}f}".replace(".", ",")


def _eixos(pontos):
    """Desvio-padrao ao longo dos 3 eixos (mm) e as diferencas relativas entre eixos seguidos (%)."""
    _, _, sd = eixos_principais(pontos, separacao_minima=0.0)  # 0: nao recusa, so mede
    lam = sd ** 2
    return sd, [100 * (lam[i] - lam[i + 1]) / lam[i] for i in range(2)]


def _angulo(ra, rb):
    c = (np.trace(ra.T @ rb) - 1) / 2
    return float(np.degrees(np.arccos(np.clip(c, -1, 1))))


def _ultimos_alinhamentos():
    conn = get_connection()
    if conn is None:
        raise SystemExit("Não foi possível ligar à base de dados.")
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute(
            """
                SELECT rr.registration_run_id, rr.ct_id, rr.scan_id, k.process_number AS caso
                FROM registration_run rr
                JOIN ct c      ON c.ct_id = rr.ct_id
                JOIN asset a   ON a.asset_id = c.asset_id
                JOIN `case` k  ON k.case_id = a.case_id
                WHERE rr.selection_reason IS NOT NULL AND rr.status = 'concluido'
                ORDER BY rr.started_at, rr.registration_run_id
            """
        )
        por_caso = {}
        for run in cursor.fetchall():
            if run["caso"] not in EXCLUIDOS:
                por_caso[run["caso"]] = run  # o mais recente fica por cima
        for run in por_caso.values():
            cursor.execute("SELECT transform_matrix FROM registration "
                           "WHERE registration_run_id = %s AND is_selected = 1", (run["registration_run_id"],))
            linha = cursor.fetchone()
            run["matriz_escolhida"] = _matriz(linha["transform_matrix"]) if linha else None
        return sorted(por_caso.values(), key=lambda r: _chave_caso(r["caso"]))
    finally:
        cursor.close()
        conn.close()


def _caso(run):
    linha = {c: "" for c in COLUNAS}
    linha["caso"] = run["caso"]
    inputs, erro = get_alignment_inputs(run["ct_id"], run["scan_id"])
    if inputs is None:
        linha["erro"] = erro
        return linha
    stl = Path(inputs["skin_stl"])
    if not stl.exists():
        linha["erro"] = f"falta a pele da TC ({stl.name})"
        return linha
    voxel = PARAMETROS["voxel_mm"]
    scan = subamostrar(ler_scan(inputs["scan_obj"])["vertices"], voxel)
    tc = subamostrar(trimesh.load(stl, process=False).vertices, voxel)

    sd_tc, dif_tc = _eixos(tc)
    sd_scan, dif_scan = _eixos(scan)
    for i in range(3):
        linha[f"tc_sd{i + 1}_mm"] = _num(sd_tc[i])
        linha[f"scan_sd{i + 1}_mm"] = _num(sd_scan[i])
    linha["tc_dif12_pct"], linha["tc_dif23_pct"] = _num(dif_tc[0]), _num(dif_tc[1])
    linha["scan_dif12_pct"], linha["scan_dif23_pct"] = _num(dif_scan[0]), _num(dif_scan[1])

    _, info = alinhar_pca(scan, tc, PARAMETROS["limiar_grosseiro_mm"])
    hip = info["hipoteses"]
    fit = [100 * h["fitness"] for h in hip]
    escolheu = max(range(4), key=lambda i: (hip[i]["fitness"], -hip[i]["rmse_mm"]))
    for i in range(4):
        linha[f"fitness_h{i}_pct"] = _num(fit[i])
    linha["pca_escolheu"] = f"h{escolheu}"
    linha["fitness_escolhida_pct"] = _num(fit[escolheu])

    final = run["matriz_escolhida"]
    if final is None:
        linha["erro"] = "sem tentativa escolhida"
        return linha
    angulos = [_angulo(h["matriz"][:3, :3], final[:3, :3]) for h in hip]
    correta = int(np.argmin(angulos))
    linha["correta"] = f"h{correta}"
    linha["angulo_correta_graus"] = _num(angulos[correta])
    linha["fitness_correta_pct"] = _num(fit[correta])
    linha["margem_pct"] = _num(fit[escolheu] - fit[correta])
    linha["virado"] = "sim" if escolheu != correta else "não"
    return linha


def _v(linha, chave):
    return float(linha[chave].replace(",", "."))


def _intervalo(linhas, chave):
    if not linhas:
        return "—"
    valores = [_v(l, chave) for l in linhas]
    return f"{min(valores):.1f} a {max(valores):.1f}"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--pasta", help="pasta de assets\\resultados (por defeito a mais recente)")
    args = parser.parse_args()
    pasta = Path(args.pasta) if args.pasta else _ultima_pasta()
    saida = pasta / "pca_hipoteses.csv"
    if saida.exists():
        raise SystemExit(f"Já existe {saida} - não sobrescrevo.")

    runs = _ultimos_alinhamentos()
    print(f"Pasta: {pasta}\n{len(runs)} casos: {', '.join(r['caso'] for r in runs)}\n")
    linhas = []
    for i, run in enumerate(runs, 1):
        try:
            linha = _caso(run)
        except Exception as e:  # um caso com problema nao pára os outros
            linha = {c: "" for c in COLUNAS}
            linha.update({"caso": run["caso"], "erro": f"{type(e).__name__}: {e}"})
        linhas.append(linha)
        if linha["erro"]:
            print(f"[{i}/{len(runs)}] {linha['caso']:<7} ERRO: {linha['erro']}")
        else:
            print(f"[{i}/{len(runs)}] {linha['caso']:<7} virado {linha['virado']:<3} | PCA {linha['pca_escolheu']} "
                  f"({linha['fitness_escolhida_pct']} %), correta {linha['correta']} ({linha['fitness_correta_pct']} %) | "
                  f"dif12 TC {linha['tc_dif12_pct']} scan {linha['scan_dif12_pct']} | "
                  f"dif23 TC {linha['tc_dif23_pct']} scan {linha['scan_dif23_pct']}")

    with open(saida, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=COLUNAS, delimiter=";")
        w.writeheader()
        w.writerows(linhas)

    bons = [l for l in linhas if not l["erro"]]
    for nome, grupo in (("virados", [l for l in bons if l["virado"] == "sim"]),
                        ("não virados", [l for l in bons if l["virado"] == "não"])):
        print(f"\n{nome} ({len(grupo)}): {', '.join(l['caso'] for l in grupo)}")
        for rotulo, chave in (("dif. eixos 1-2, TC (%)", "tc_dif12_pct"), ("dif. eixos 2-3, TC (%)", "tc_dif23_pct"),
                              ("dif. eixos 1-2, scan (%)", "scan_dif12_pct"), ("dif. eixos 2-3, scan (%)", "scan_dif23_pct"),
                              ("fitness da escolhida (%)", "fitness_escolhida_pct"),
                              ("fitness da correta (%)", "fitness_correta_pct"), ("margem escolhida-correta (pp)", "margem_pct")):
            print(f"  {rotulo:<32} {_intervalo(grupo, chave)}")
    print(f"\nGravado: {saida}")


if __name__ == "__main__":
    main()
