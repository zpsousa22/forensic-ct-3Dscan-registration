r"""
teste (fica em experiments, nao entra na app): fitness a 20 mm do alinhamento grosseiro, PCA e FPFH, por caso.
le o tentativas.csv, o escolhidas.csv e o deslocamentos.csv que o results_table.py ja gravou (sem --rapido);
nao le a bd nem os scans.

figura (grosseiro_fitness.png): dois grupos (PCA / FPFH), um ponto por caso, com o numero do caso, pela mesma ordem
  de casos nos dois grupos.
  PCA (azul): uma fitness por caso; ponto cheio = o PCA ficou virado, ponto oco = nao ficou.
       virado = as quatro receitas PCA terminaram a mais de 100 mm (deslocamento RMS) da tentativa escolhida.
  FPFH (laranja): cada caso tem uma fitness por receita (o grosseiro corre de novo em cada receita);
       mostra-se a mediana das cinco execucoes.
  linha tracejada a 20 % = limite da validacao do alinhamento grosseiro (nunca ativada).

--tese: grava tambem pdf (nome com _tese) e copia png e pdf para a pasta Transferencias (Downloads).

uso (na pasta do projeto):
  python -m experiments.plot_grosseiro_casos [--pasta assets\resultados\<pasta>] [--excluir CASO1,CASO2,CASO7] [--tese]
"""
import argparse
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from experiments.plot_resultados_casos import (AZUL, _chave_caso, _gravar, _ler_csv, _mais_recente_por_caso,
                                               _num, _ultima_pasta)

LARANJA = "#ff7f0e"
LIMITE_VIRADO_MM = 100.0   # deslocamento RMS entre as receitas PCA e a escolhida a partir do qual o PCA ficou virado
LIMITE_GROSSEIRO_PCT = 20.0
RECEITAS_PCA = ("pca+p2p", "pca+p2pl", "pca+trim", "pca+gicp")


def _desloc_pca_escolhida(desloc, caso, alin, escolhida):
    """Deslocamento RMS entre cada receita PCA e a escolhida do caso."""
    valores = []
    for d in desloc:
        if d["caso"] != caso or d["alinhamento"] != alin:
            continue
        par = {d["receita_a"], d["receita_b"]}
        for r in RECEITAS_PCA:
            if par == {r, escolhida}:
                valores.append(_num(d["deslocamento_rms_mm"]))
    return valores


def figura_grosseiro(tentativas, desloc, escolhidas, caminho, tese=False):
    casos = [c for c, _ in escolhidas]
    pca, fpfh, virado = {}, {}, {}
    for caso, linha in escolhidas:
        alin, esc = linha["alinhamento"], linha["escolhida"]
        ts = [t for t in tentativas if t["caso"] == caso and t["alinhamento"] == alin]
        p = [t for t in ts if t["grosseiro"] == "pca"]
        f = [t for t in ts if t["grosseiro"] == "fpfh"]
        pca[caso] = _num(p[0]["fitness_grosseiro_pct"])
        fpfh[caso] = float(np.median([_num(t["fitness_grosseiro_pct"]) for t in f]))
        dist = _desloc_pca_escolhida(desloc, caso, alin, esc)
        # virado = todas as receitas PCA a mais de 100 mm da escolhida
        virado[caso] = len(dist) > 0 and min(dist) > LIMITE_VIRADO_MM
    fig, ax = plt.subplots(figsize=(7.5, 6.5))
    xs = np.linspace(-0.46, 0.46, len(casos))
    for i, (x, caso) in enumerate(zip(xs, casos)):
        # etiquetas alternadas por cima e por baixo do ponto, para os numeros vizinhos nao se sobreporem
        deslocamento = (0, 7) if i % 2 == 0 else (0, -13)
        ax.plot(1 + x, pca[caso], "o", markersize=7, markerfacecolor=AZUL if virado[caso] else "white",
                markeredgecolor=AZUL, zorder=3)
        ax.annotate(str(_chave_caso(caso)), (1 + x, pca[caso]), textcoords="offset points", xytext=deslocamento,
                    ha="center", fontsize=7.5)
        ax.plot(2 + x, fpfh[caso], "o", markersize=7, markerfacecolor=LARANJA, markeredgecolor=LARANJA, zorder=3)
        ax.annotate(str(_chave_caso(caso)), (2 + x, fpfh[caso]), textcoords="offset points", xytext=deslocamento,
                    ha="center", fontsize=7.5)
    ax.axhline(LIMITE_GROSSEIRO_PCT, color="black", linestyle="--", linewidth=1)
    ax.text(2.5, LIMITE_GROSSEIRO_PCT + 1.5, "20 % (validação)", fontsize=8, ha="right")
    ax.plot([], [], "o", markerfacecolor=AZUL, markeredgecolor=AZUL, linestyle="", label="PCA, ficou virado")
    ax.plot([], [], "o", markerfacecolor="white", markeredgecolor=AZUL, linestyle="", label="PCA, não ficou virado")
    ax.plot([], [], "o", markerfacecolor=LARANJA, markeredgecolor=LARANJA, linestyle="", label="FPFH")
    ax.legend(loc="lower center", ncol=3, fontsize=8, frameon=False)
    ax.set_xticks([1, 2], ["PCA", "FPFH"])
    ax.set_xlim(0.48, 2.52)
    ax.set_ylim(0, 100)
    ax.set_ylabel("pontos do scan a ≤ 20 mm da TC após o grosseiro (%)")
    ax.grid(axis="y", alpha=0.3)
    ax.set_title("Fitness do alinhamento grosseiro: PCA vs FPFH, por caso", fontsize=11)
    fig.tight_layout()
    _gravar(fig, caminho, tese)
    pv = [pca[c] for c in casos if virado[c]]
    pn = [pca[c] for c in casos if not virado[c]]
    print(f"PCA: {min(pca.values()):.1f} a {max(pca.values()):.1f} %; virado ({len(pv)}): {min(pv):.1f} a {max(pv):.1f} %; "
          f"não virado ({len(pn)}): {min(pn):.1f} a {max(pn):.1f} %")
    print(f"FPFH (mediana por caso): {min(fpfh.values()):.1f} a {max(fpfh.values()):.1f} %")
    print("PCA virado:", ", ".join(c for c in casos if virado[c]))
    dv = [min(_desloc_pca_escolhida(desloc, c, l['alinhamento'], l['escolhida'])) for c, l in escolhidas if virado[c]]
    dn = [max(_desloc_pca_escolhida(desloc, c, l['alinhamento'], l['escolhida'])) for c, l in escolhidas if not virado[c]]
    print(f"Deslocamento RMS PCA-escolhida: virados, mínimo {min(dv):.1f} mm; não virados, máximo {max(dn):.1f} mm")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--pasta", help="pasta de assets\\resultados (por defeito a mais recente)")
    parser.add_argument("--excluir", default="CASO1,CASO2,CASO7")
    parser.add_argument("--tese", action="store_true")
    args = parser.parse_args()
    pasta = Path(args.pasta) if args.pasta else _ultima_pasta()
    excluir = {c.strip() for c in args.excluir.split(",") if c.strip()}
    saida = pasta / f"grosseiro_fitness{'_tese' if args.tese else ''}.png"
    if saida.exists() or saida.with_suffix(".pdf").exists():
        raise SystemExit(f"Já existe {saida} - não sobrescrevo.")
    if not (pasta / "deslocamentos.csv").exists():
        raise SystemExit("Falta o deslocamentos.csv (corre o results_table sem --rapido).")
    por_caso = _mais_recente_por_caso(_ler_csv(pasta / "escolhidas.csv"))
    tentativas = _ler_csv(pasta / "tentativas.csv")
    desloc = _ler_csv(pasta / "deslocamentos.csv")
    escolhidas = [(c, l) for c, l in sorted(por_caso.items(), key=lambda kv: _chave_caso(kv[0]))
                  if c not in excluir and l.get("escolhida")]
    if not escolhidas:
        raise SystemExit("Nenhum caso com escolha depois das exclusões.")
    print(f"Pasta: {pasta}")
    print(f"{len(escolhidas)} casos: {', '.join(c for c, _ in escolhidas)}")
    figura_grosseiro(tentativas, desloc, escolhidas, saida, args.tese)


if __name__ == "__main__":
    main()
