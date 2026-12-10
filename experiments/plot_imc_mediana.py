r"""
teste (fica em experiments, nao entra na app): figura IMC vs mediana na zona da escolhida de cada caso.
vai buscar tudo a bd (so le, nao grava nada nela): a escolhida de cada caso e a mediana na zona (mesmo caminho do
results_table.py, o alinhamento mais recente de cada caso) e, de cada caso, peso, altura, autopsia e protese da anca.

cada caso e um ponto: x = IMC (peso / altura^2), y = mediana da distancia a pele da TC na zona (mm).
cor = autopsiado ou nao. protese da anca (--pta): "asterisco" (CASO14*), "forma" (losango) ou "nenhum".
a linha a 1 mm e a resolucao da TC. sem retas de regressao nem valores-p (poucos casos).

onde le cada coisa:
  peso, altura        -> case.weight_kg, case.height_cm
  autopsia            -> case.health_conditions ("Autopsiado" / "Não Autopsiado")
  protese da anca     -> procura "PTA" ou "prótese ... anca" no texto livre do caso (health_conditions,
                         probable_cause) e nas observacoes do protocolo da TC e do scan (obs_*).
                         o terminal mostra em que campo achou, para confirmares (CASO13, 14, 15 e 16 tem PTA).
casos sem peso ou altura ficam de fora, com aviso. CASO1, CASO2 e CASO7 nao entram (--excluir).

grava em assets\resultados\figuras_imc\ (nao sobrescreve: o nome leva a data e a hora):
  imc_vs_mediana_<pta>_<data>_<hora>.pdf / .png   a figura
  imc_vs_mediana_dados_<data>_<hora>.csv          os dados usados (; e virgula decimal), para a tabela do anexo

uso (na pasta do projeto):
  python -m experiments.plot_imc_mediana [--pta asterisco|forma|nenhum]
"""
import argparse
import csv
import re
import shutil
import unicodedata
from datetime import datetime
from pathlib import Path

import matplotlib
matplotlib.use("Agg")  # grava imagens sem abrir janelas
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import FuncFormatter

from config import get_connection
from crc.add_asset import get_assets_dir, get_project_root
from experiments.results_table import _chave_caso, _ler

AZUL, VERMELHO = "#1f77b4", "#d62728"
# "PTA" ou prótese/artroplastia da anca (o texto é normalizado: sem acentos e em minúsculas)
PADRAO_PTA = re.compile(r"\bpta\b|protese[^.;,\n]{0,30}anca|artroplastia[^.;,\n]{0,30}anca|anca[^.;,\n]{0,20}protese")


def _normalizar(texto):
    sem_acentos = unicodedata.normalize("NFKD", texto or "")
    return "".join(c for c in sem_acentos if not unicodedata.combining(c)).lower()


def _autopsiado(texto):
    """True/False pelo texto de "Condições de Saúde"; None se não disser."""
    t = _normalizar(texto)
    if "nao autops" in t or "sem autops" in t:
        return False
    if "autops" in t:
        return True
    return None


def _com_pta(textos):
    """(tem PTA, campos onde achou) a partir de {campo: texto}."""
    campos = [campo for campo, texto in textos.items() if PADRAO_PTA.search(_normalizar(texto))]
    return bool(campos), campos


def _caracteristicas():
    """{caso: dict} com peso, altura, autópsia e PTA, lidos da BD."""
    conn = get_connection()
    if conn is None:
        raise SystemExit("Não foi possível ligar à base de dados.")
    cursor = conn.cursor(dictionary=True)
    try:
        cursor.execute("SELECT process_number, weight_kg, height_cm, health_conditions, probable_cause FROM `case`")
        info = {}
        for row in cursor.fetchall():
            caso = row["process_number"]
            info[caso] = {"peso": row["weight_kg"], "altura": row["height_cm"],
                          "autopsiado": _autopsiado(row["health_conditions"]),
                          "textos": {"case.health_conditions": row["health_conditions"],
                                     "case.probable_cause": row["probable_cause"]}}
        # observações do protocolo da TC e do scan (colunas obs_*), de todos os exames do caso
        for tabela, alias in (("ct", "c"), ("scan", "s")):
            cursor.execute(f"SELECT k.process_number AS caso, {alias}.* FROM `case` k "
                           f"JOIN asset a ON a.case_id = k.case_id JOIN {tabela} {alias} ON {alias}.asset_id = a.asset_id")
            for row in cursor.fetchall():
                destino = info.get(row["caso"])
                if destino is None:
                    continue
                for chave, valor in row.items():
                    if chave.startswith("obs_") and valor:
                        campo = f"{tabela}.{chave}"
                        destino["textos"][campo] = (destino["textos"].get(campo) or "") + " " + str(valor)
        return info
    finally:
        cursor.close()
        conn.close()


def _virgula(valor, _pos=None):
    return f"{valor:g}".replace(".", ",")


# posições do nome à volta do ponto, por ordem de preferência: (deslocamento em pontos, alinhamento horizontal)
POSICOES = (((6, 4), "left"), ((6, -11), "left"), ((-6, 4), "right"), ((-6, -11), "right"),
            ((0, 9), "center"), ((0, -16), "center"))


def _escrever_nomes(fig, ax, pontos, modo):
    """Escreve o nome de cada caso na primeira posição que não bate noutro nome nem noutro ponto."""
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    centros = [ax.transData.transform((p["imc"], p["mediana"])) for p in pontos]
    ocupados = []
    for p, centro in zip(pontos, centros):
        rotulo = p["caso"] + ("*" if (p["pta"] and modo == "asterisco") else "")
        escolhido = None
        for (dx, dy), ha in POSICOES:
            texto = ax.annotate(rotulo, (p["imc"], p["mediana"]), xytext=(dx, dy), textcoords="offset points",
                                fontsize=7.5, ha=ha)
            caixa = texto.get_window_extent(renderer)
            livre = not any(caixa.overlaps(o) for o in ocupados)
            livre = livre and not any(caixa.x0 - 6 < c[0] < caixa.x1 + 6 and caixa.y0 - 6 < c[1] < caixa.y1 + 6
                                      for outro, c in zip(pontos, centros) if outro is not p)
            if livre:
                escolhido = caixa
                break
            texto.remove()
        if escolhido is None:  # sem espaço livre: fica na primeira posição
            (dx, dy), ha = POSICOES[0]
            texto = ax.annotate(rotulo, (p["imc"], p["mediana"]), xytext=(dx, dy), textcoords="offset points",
                                fontsize=7.5, ha=ha)
            escolhido = texto.get_window_extent(renderer)
        ocupados.append(escolhido)


def _desenhar(pontos, modo, destinos):
    fig, ax = plt.subplots(figsize=(9, 6))
    for p in pontos:
        cor = VERMELHO if p["autopsiado"] else AZUL
        marcador = "D" if (p["pta"] and modo == "forma") else "o"
        ax.plot(p["imc"], p["mediana"], marcador, color=cor, markersize=7, alpha=0.9, zorder=3)
    ax.margins(x=0.12)  # margem lateral para os nomes dos pontos das pontas não saírem do gráfico
    ax.axhline(1, color="black", linestyle="--", linewidth=1)
    ax.text(ax.get_xlim()[1], 1.015, "1 mm (resolução da TC)", fontsize=8, ha="right", va="bottom")
    ax.set_ylim(0, 1.3)  # cabe o ponto mais alto (CASO24, 1,22 mm)
    ax.set_title("Mediana na zona por IMC e estado de autópsia", fontsize=11)
    ax.set_xlabel("IMC (kg/m²)")
    ax.set_ylabel("Mediana na zona (mm)")
    ax.xaxis.set_major_formatter(FuncFormatter(_virgula))
    ax.yaxis.set_major_formatter(FuncFormatter(_virgula))
    ax.grid(True, linewidth=0.4, alpha=0.5)
    # mediana das medianas de cada grupo (linha a tracejado fino, da cor do grupo)
    legenda = []
    for nome, autopsiado, cor in (("Não autopsiado", False, AZUL), ("Autopsiado", True, VERMELHO)):
        valores = sorted(p["mediana"] for p in pontos if p["autopsiado"] == autopsiado)
        if valores:
            mediana = (valores[len(valores) // 2] if len(valores) % 2 else
                       (valores[len(valores) // 2 - 1] + valores[len(valores) // 2]) / 2)
            ax.axhline(mediana, color=cor, linestyle=":", linewidth=1.3, alpha=0.8, zorder=1)
            legenda.append(Line2D([], [], marker="o", linestyle=":", color=cor,
                                  label=f"{nome} (n = {len(valores)}; mediana {_virgula(round(mediana, 2))} mm)"))
    if modo == "forma":
        legenda.append(Line2D([], [], marker="D", linestyle="", color="gray", label="Prótese da anca"))
    if modo == "asterisco":
        legenda.append(Line2D([], [], linestyle="", label="* Prótese da anca"))
    ax.legend(handles=legenda, frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.14), ncol=2)
    fig.tight_layout()
    _escrever_nomes(fig, ax, pontos, modo)
    finais = Path(get_project_root()) / "GRAFICOS FINAIS"  # figuras finais da tese
    finais.mkdir(parents=True, exist_ok=True)
    for destino in destinos:
        fig.savefig(destino, dpi=200)
        print(f"Gravado: {destino}")
        shutil.copy2(destino, finais / Path(destino).name)
        print(f"Copiado para: {finais}")
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--excluir", default="CASO1,CASO2,CASO7",
                        help="casos que não entram (desenvolvimento e excluídos pelo protocolo)")
    parser.add_argument("--pta", choices=("asterisco", "forma", "nenhum"), default="asterisco")
    args = parser.parse_args()
    excluir = {c.strip() for c in args.excluir.split(",") if c.strip()}

    runs, tentativas = _ler(False)  # o alinhamento mais recente de cada caso, com escolha automática
    escolhida_de = {t["run"]["caso"]: t for t in tentativas if t["escolhida"]}
    casos = sorted((c for c in escolhida_de if c not in excluir), key=_chave_caso)
    sem_escolha = sorted({r["caso"] for r in runs} - set(escolhida_de) - excluir, key=_chave_caso)
    if not casos:
        raise SystemExit("Nenhum caso com escolha depois das exclusões.")
    info = _caracteristicas()

    pontos = []
    for caso in casos:
        c = info.get(caso)
        mediana = escolhida_de[caso]["zona"].get("median_mm")
        if c is None or c["peso"] is None or c["altura"] is None or mediana is None:
            print(f"Aviso: {caso} fica de fora (falta peso, altura ou mediana na BD).")
            continue
        peso, altura = float(c["peso"]), float(c["altura"])
        pta, campos = _com_pta(c["textos"])
        if c["autopsiado"] is None:
            print(f"Aviso: {caso} sem 'Autopsiado' / 'Não Autopsiado' em Condições de Saúde (conta como não).")
        pontos.append({"caso": caso, "peso": peso, "altura": altura, "imc": peso / (altura / 100) ** 2,
                       "mediana": float(mediana), "autopsiado": bool(c["autopsiado"]), "pta": pta,
                       "campos_pta": campos})
    if not pontos:
        raise SystemExit("Nenhum caso com peso e altura na BD.")

    print(f"\n{len(pontos)} casos no gráfico (sem escolha, não entram: {', '.join(sem_escolha) or 'nenhum'})")
    print(f"{'Caso':<8} {'Peso':>6} {'Alt.':>5} {'IMC':>5} {'Med.zona':>8}  {'Autops.':<7} {'PTA':<4} achada em")
    for p in pontos:
        print(f"{p['caso']:<8} {p['peso']:6.1f} {p['altura']:5.0f} {p['imc']:5.1f} {p['mediana']:8.2f}  "
              f"{'sim' if p['autopsiado'] else 'não':<7} {'sim' if p['pta'] else 'não':<4} {', '.join(p['campos_pta'])}")

    pasta = Path(get_assets_dir()) / "resultados" / "figuras_imc"
    pasta.mkdir(parents=True, exist_ok=True)
    carimbo = datetime.now().strftime("%Y-%m-%d_%Hh%M")
    with open(pasta / f"imc_vs_mediana_dados_{carimbo}.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["caso", "peso_kg", "altura_cm", "imc", "mediana_zona_mm", "autopsiado", "pta"])
        for p in pontos:
            w.writerow([p["caso"], _virgula(p["peso"]), _virgula(p["altura"]), f"{p['imc']:.1f}".replace(".", ","),
                        f"{p['mediana']:.2f}".replace(".", ","), "sim" if p["autopsiado"] else "não",
                        "sim" if p["pta"] else "não"])
    print(f"Gravado: {pasta / f'imc_vs_mediana_dados_{carimbo}.csv'}")
    _desenhar(pontos, args.pta, [pasta / f"imc_vs_mediana_{args.pta}_{carimbo}.pdf",
                                 pasta / f"imc_vs_mediana_{args.pta}_{carimbo}.png"])


if __name__ == "__main__":
    main()
