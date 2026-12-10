r"""
teste (fica em experiments, nao entra na app): figuras agregadas dos resultados, uma caixa com um ponto por caso.
le os csv que o results_table.py ja gravou; nao le a bd nem os scans e nao mede nada de novo.

figura 1 (zona_vs_corpo.png): para a escolhida de cada caso, zona e corpo todo lado a lado
  (mediana, % <= 2 mm, % <= 5 mm). cada caso e um ponto, ligado ao seu par por uma linha cinzenta.
figura 2 (receitas_mediana_zona.png): mediana na zona de cada uma das 9 receitas, uma caixa por receita,
  um ponto por caso (so tentativas com sucesso). eixo logaritmico, linha a 2 mm = condicao minima.

caixa: P25-P75, linha: mediana entre casos, bigodes: 1,5 x IQR (com poucos casos a regra classica serve).
pontos ocos = casos escolhidos em --marcar (por omissao nenhum: a zona final ja corrigiu o CASO6 e o CASO14).

--tese: sem titulos (a legenda do latex explica), grava tambem pdf (nome com _tese) e copia png e pdf para a pasta
Transferencias (Downloads).

uso (na pasta do projeto):
  python -m experiments.plot_resultados_casos [--pasta assets\resultados\<pasta>] [--excluir CASO1,CASO2,CASO7] [--tese]
"""
import argparse
import csv
import re
import shutil
from pathlib import Path

import matplotlib
matplotlib.use("Agg")  # grava imagens sem abrir janelas
import matplotlib.pyplot as plt
import numpy as np

from crc.add_asset import get_project_root

RECEITAS = ("pca+p2p", "fpfh+p2p", "pca+p2pl", "fpfh+p2pl", "pca+trim", "fpfh+trim", "fpfh+trim+curv",
            "pca+gicp", "fpfh+gicp")
RAIZ = Path(__file__).resolve().parent.parent
AZUL, CINZA = "#1f77b4", "#888888"
CLARO = 0.45   # transparencia das caixas (os pontos ficam por cima)


def _num(texto):
    """Numero do csv (virgula decimal); NaN se estiver vazio."""
    texto = (texto or "").strip().replace(",", ".")
    try:
        return float(texto)
    except ValueError:
        return float("nan")


def _chave_caso(caso):
    numeros = re.findall(r"\d+", caso or "")
    return int(numeros[-1]) if numeros else 0


def _ler_csv(caminho):
    with open(caminho, newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f, delimiter=";"))


def _ultima_pasta():
    pastas = [p for p in (RAIZ / "assets" / "resultados").iterdir()
              if p.is_dir() and (p / "escolhidas.csv").exists() and (p / "tentativas.csv").exists()]
    if not pastas:
        raise SystemExit("Não há nenhuma pasta com escolhidas.csv e tentativas.csv em assets\\resultados.")
    return max(pastas, key=lambda p: p.stat().st_mtime)


def _mais_recente_por_caso(linhas):
    """Se o csv vier de --todos, fica a linha mais recente de cada caso (a ultima, pela data)."""
    por_caso = {}
    for linha in sorted(linhas, key=lambda l: l.get("data", "")):
        por_caso[linha["caso"]] = linha
    return por_caso


def _caixa(ax, posicao, valores, cor, largura=0.5):
    ax.boxplot([valores], positions=[posicao], widths=largura, whis=1.5, showfliers=False,
               boxprops=dict(color=cor, alpha=CLARO), whiskerprops=dict(color=cor, alpha=CLARO),
               capprops=dict(color=cor, alpha=CLARO), medianprops=dict(color=cor, linewidth=2.2))


def _pontos(ax, posicoes, valores, casos, marcar, cor, horizontal=False):
    """Um ponto por caso."""
    for x, v, caso in zip(posicoes, valores, casos):
        cheio = caso not in marcar
        xs, ys = (v, x) if horizontal else (x, v)
        ax.plot(xs, ys, "o", markersize=6, markerfacecolor=cor if cheio else "white",
                markeredgecolor="white" if cheio else cor, markeredgewidth=0.4, alpha=0.85, zorder=3)


def _gravar(fig, caminho, tese):
    """Grava o png (e, para a tese, o pdf e a copia nas Transferencias)."""
    fig.savefig(caminho, dpi=150)
    print(f"Gravado: {caminho}")
    if tese:
        pdf = caminho.with_suffix(".pdf")
        fig.savefig(pdf)
        print(f"Gravado: {pdf}")
        transferencias = Path.home() / "Downloads"
        if transferencias.is_dir():
            shutil.copy2(caminho, transferencias / caminho.name)
            shutil.copy2(pdf, transferencias / pdf.name)
            print(f"Copiado para: {transferencias}")
        else:
            print(f"Pasta {transferencias} não encontrada; não copiei.")
        finais = Path(get_project_root()) / "GRAFICOS FINAIS"  # figuras finais da tese
        finais.mkdir(parents=True, exist_ok=True)
        shutil.copy2(caminho, finais / caminho.name)
        shutil.copy2(pdf, finais / pdf.name)
        print(f"Copiado para: {finais}")
    plt.close(fig)


def figura_zona_vs_corpo(escolhidas, marcar, caminho, tese=False):
    metricas = (("mediana", "mediana (mm)", "median"), ("≤ 2 mm (%)", "pontos a ≤ 2 mm (%)", "ate2"),
                ("≤ 5 mm (%)", "pontos a ≤ 5 mm (%)", "ate5"))
    chaves = {"median": ("zona_mediana", "todo_mediana"), "ate2": ("zona_ate2", "todo_ate2"),
              "ate5": ("zona_ate5", "todo_ate5")}
    fig, eixos = plt.subplots(1, 3, figsize=(8, 5.2))
    rng = np.random.default_rng(1)
    for ax, (titulo, rotulo, chave) in zip(eixos, metricas):
        k_zona, k_todo = chaves[chave]
        casos, zona, todo = [], [], []
        for caso, linha in escolhidas:
            z, t = _num(linha.get(k_zona)), _num(linha.get(k_todo))
            if np.isnan(z) or np.isnan(t):
                continue
            casos.append(caso)
            zona.append(z)
            todo.append(t)
        _caixa(ax, 1, zona, AZUL)
        _caixa(ax, 2, todo, "#d62728")
        _pontos(ax, [1] * len(zona), zona, casos, marcar, AZUL)
        _pontos(ax, [2] * len(todo), todo, casos, marcar, "#d62728")
        ax.set_xticks([1, 2], ["zona", "corpo todo"])
        ax.set_xlim(0.4, 2.6)
        ax.set_ylabel(rotulo)
        ax.set_title(titulo, fontsize=10)
        ax.grid(axis="y", alpha=0.3)
        if chave == "median":
            ax.set_ylim(bottom=0)
        else:
            ax.set_ylim(top=100.5)
    fig.suptitle("Avaliação na zona e no corpo todo, por caso", fontsize=11)
    fig.tight_layout()
    _gravar(fig, caminho, tese)


def figura_receitas(tentativas, casos_ok, marcar, caminho, tese=False):
    dados, nomes, casos_de = [], [], []
    for receita in RECEITAS:
        por_caso = {}
        for linha in tentativas:
            if linha["receita"] != receita or linha["caso"] not in casos_ok or linha["estado"] != "sucesso":
                continue
            if linha["alinhamento"] != casos_ok[linha["caso"]]:
                continue  # so o alinhamento de cada caso que entra
            valor = _num(linha.get("zona_mediana"))
            if not np.isnan(valor):
                por_caso[linha["caso"]] = valor
        if not por_caso:
            continue
        nomes.append(receita)
        dados.append(list(por_caso.values()))
        casos_de.append(list(por_caso.keys()))
    if not dados:
        print("Aviso: sem tentativas com sucesso para a figura 2.")
        return
    fig, ax = plt.subplots(figsize=(10, 7.5))
    for i, (valores, casos) in enumerate(zip(dados, casos_de), start=1):
        ax.boxplot([valores], positions=[i], widths=0.55, orientation="horizontal", whis=1.5, showfliers=False,
                   boxprops=dict(color=AZUL, alpha=CLARO), whiskerprops=dict(color=AZUL, alpha=CLARO),
                   capprops=dict(color=AZUL, alpha=CLARO), medianprops=dict(color=AZUL, linewidth=2.2))
        _pontos(ax, [i] * len(valores), valores, casos, marcar, AZUL, horizontal=True)
    ax.set_yticks(range(1, len(nomes) + 1), nomes)
    ax.invert_yaxis()
    ax.set_xscale("log")
    ax.set_xticks([0.2, 0.5, 1, 2, 5, 10, 20], ["0,2", "0,5", "1", "2", "5", "10", "20"])
    ax.set_xlim(0.15, 45)
    ax.axvspan(0.15, 2, color="#2ca02c", alpha=0.07, zorder=0)   # zona abaixo do limite de 2 mm
    ax.axvline(2, color="black", linestyle="--", linewidth=1)
    ax.set_ylim(len(nomes) + 0.8, 0.2)
    ax.text(1.9, len(nomes) + 0.62, "dentro do limite", fontsize=8, ha="right", va="center", color="#2a7a2a")
    ax.text(2.1, len(nomes) + 0.62, "acima do limite de 2 mm", fontsize=8, ha="left", va="center")
    ax.set_xlabel("Mediana da distância à pele da TC na zona (mm, escala logarítmica)")
    ax.grid(axis="x", alpha=0.3)
    ax.set_title("Mediana na zona por receita de alinhamento", fontsize=11)
    fig.tight_layout()
    _gravar(fig, caminho, tese)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--pasta", help="pasta de assets\\resultados (por defeito a mais recente)")
    parser.add_argument("--excluir", default="CASO1,CASO2,CASO7",
                        help="casos que não entram (desenvolvimento e excluídos pelo protocolo)")
    parser.add_argument("--marcar", default="",
                        help="casos desenhados com ponto oco (por omissão nenhum)")
    parser.add_argument("--tese", action="store_true", help="grava também PDF e copia para Transferências e GRAFICOS FINAIS")
    args = parser.parse_args()

    pasta = Path(args.pasta) if args.pasta else _ultima_pasta()
    excluir = {c.strip() for c in args.excluir.split(",") if c.strip()}
    marcar = {c.strip() for c in args.marcar.split(",") if c.strip()}
    sufixo = "_tese" if args.tese else ""
    saidas = [pasta / f"zona_vs_corpo{sufixo}.png", pasta / f"receitas_mediana_zona{sufixo}.png"]
    for saida in saidas:
        if saida.exists() or saida.with_suffix(".pdf").exists():
            raise SystemExit(f"Já existe {saida} - não sobrescrevo.")

    por_caso = _mais_recente_por_caso(_ler_csv(pasta / "escolhidas.csv"))
    tentativas = _ler_csv(pasta / "tentativas.csv")
    # So entram os casos com escolha (o CASO15 e as corridas sem tentativa valida ficam de fora)
    escolhidas = [(caso, linha) for caso, linha in sorted(por_caso.items(), key=lambda kv: _chave_caso(kv[0]))
                  if caso not in excluir and linha.get("escolhida")]
    if not escolhidas:
        raise SystemExit("Nenhum caso com escolha depois das exclusões.")
    casos_ok = {caso: linha["alinhamento"] for caso, linha in escolhidas}
    print(f"Pasta: {pasta}")
    print(f"{len(escolhidas)} casos: {', '.join(c for c, _ in escolhidas)}")
    print(f"Fora: {', '.join(sorted(excluir))} (excluídos) e casos sem escolha")

    figura_zona_vs_corpo(escolhidas, marcar, saidas[0], args.tese)
    figura_receitas(tentativas, casos_ok, marcar, saidas[1], args.tese)


if __name__ == "__main__":
    main()
