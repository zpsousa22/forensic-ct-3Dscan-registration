r"""
Figura do teste de recuperação: taxa de sucesso em função do ângulo, uma linha por método.
Só teste: não entra na app nem na BD. Lê o CSV do experiments/run_recovery.py.
Usa só csv + matplotlib (sem pandas, que não está no ambiente).

Sucesso = o ensaio não falhou e o erro (deslocamento RMS) ficou abaixo de --limite_mm (5 mm, como no run_recovery).
Grava <nome>.pdf (para a tese) e <nome>.png na pasta do CSV e copia-os para GRAFICOS FINAIS.

Uso:
  python -m experiments.plot_recovery --csv "assets\CASO2_10\recuperacao\recuperacao_fino_v03.csv"
"""
import argparse
import csv
import shutil
from collections import defaultdict
from pathlib import Path

import matplotlib.pyplot as plt

from crc.add_asset import get_project_root

METODOS = [("p2p", "Ponto-a-ponto", "o", "-"), ("p2pl", "Ponto-a-plano", "s", "-"),
           ("trim", "TrICP", "^", "--"), ("gicp", "GICP", "D", "--")]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--csv", required=True)
    parser.add_argument("--limite_mm", type=float, default=5.0)
    parser.add_argument("--nome", default="bacia_convergencia")
    args = parser.parse_args()

    ficheiro = Path(args.csv)
    contagem = defaultdict(lambda: [0, 0])  # (metodo, angulo) -> [sucessos, ensaios]
    with open(ficheiro, newline="", encoding="utf-8") as f:
        for linha in csv.DictReader(f):
            falhou = linha["falhou"].strip().lower() in ("true", "1")
            erro = float(linha["erro_mm"]) if linha["erro_mm"] else float("inf")
            chave = (linha["metodo"], float(linha["angulo_graus"]))
            contagem[chave][1] += 1
            if not falhou and erro < args.limite_mm:
                contagem[chave][0] += 1

    angulos = sorted({a for _, a in contagem})
    fig, ax = plt.subplots(figsize=(6.4, 4.0))
    print("Taxa de sucesso (%) por ângulo:", " ".join(f"{a:5.0f}" for a in angulos))
    for chave, nome, marcador, estilo in METODOS:
        taxas = [100 * contagem[(chave, a)][0] / contagem[(chave, a)][1] for a in angulos]
        ax.plot(angulos, taxas, marker=marcador, linestyle=estilo, linewidth=1.4, markersize=5, label=nome)
        print(f"  {nome:14}", " ".join(f"{t:5.0f}" for t in taxas))
    ax.set_title("Taxa de sucesso do refinamento por ângulo")
    ax.set_xlabel("Ângulo da rotação aplicada (°)")
    ax.set_ylabel("Taxa de sucesso (%)")
    ax.set_xticks(angulos)
    ax.set_ylim(-5, 105)
    ax.grid(True, linewidth=0.4, alpha=0.5)
    ax.legend(frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.2), ncol=4)
    fig.tight_layout()

    for ext in ("pdf", "png"):
        destino = ficheiro.parent / f"{args.nome}.{ext}"
        fig.savefig(destino, dpi=200)
        print(f"Gravado: {destino}")
        finais = Path(get_project_root()) / "GRAFICOS FINAIS"  # figuras finais da tese
        finais.mkdir(parents=True, exist_ok=True)
        shutil.copy2(destino, finais / destino.name)
        print(f"Copiado para: {finais}")
    n_min = min(n for _, n in contagem.values())
    print(f"({n_min} repetições por ângulo e método; sucesso = sem falha e erro < {args.limite_mm} mm)")


if __name__ == "__main__":
    main()
