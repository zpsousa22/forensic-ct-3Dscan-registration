r"""
teste (fica em experiments, nao entra na app): figura da mediana na zona por caso, separada pelo estado de autopsia.
le o escolhidas.csv que o results_table.py ja gravou (mediana na zona da escolhida de cada caso);
nao le a bd nem os scans e nao mede nada de novo.

o estado de autopsia de cada caso esta no conjunto abaixo, copiado da lista de casos;
se mudar (casos novos ate 30/11), atualizar aqui.

--medida todo: o mesmo, com a mediana do scan todo (corpo inteiro) em vez da zona (caracteristicas_mediana_todo.png).

figura (caracteristicas_mediana.png): dois grupos (nao autopsiados / autopsiados), um ponto por caso com o numero do caso;
traco = mediana das medianas de cada grupo.

--tese: sem titulo, grava tambem pdf (nome com _tese) e copia png e pdf para a pasta Transferencias (Downloads).

uso (na pasta do projeto):
  python -m experiments.plot_caracteristicas_casos [--pasta assets\resultados\<pasta>] [--excluir CASO1,CASO2,CASO7] [--tese]
                                                  [--medida zona|todo]
"""
import argparse
import shutil
from pathlib import Path

import matplotlib
matplotlib.use("Agg")  # grava imagens sem abrir janelas
import matplotlib.pyplot as plt
import numpy as np

from experiments.plot_resultados_casos import (AZUL, CINZA, _chave_caso, _gravar, _ler_csv, _mais_recente_por_caso,
                                               _num, _ultima_pasta)

AUTOPSIADOS = {"CASO1", "CASO2", "CASO5", "CASO6", "CASO7", "CASO8", "CASO10", "CASO12", "CASO13",
               "CASO18", "CASO20", "CASO21", "CASO22", "CASO23", "CASO24", "CASO25"}
# Atualizado a 1/12 pela BD (CASO25 autopsiado, CASO26 nao; confere com imc_vs_mediana_dados).


MEDIDAS = {"zona": ("zona_mediana", "Mediana da distância na zona (mm)", "na zona"),
           "todo": ("todo_mediana", "Mediana da distância no scan todo (mm)", "no scan todo")}


def figura_caracteristicas(escolhidas, caminho, tese=False, medida="zona"):
    coluna, rotulo, onde = MEDIDAS[medida]
    grupos = (("Não autopsiados", False), ("Autopsiados", True))
    fig, ax = plt.subplots(figsize=(7, 5.6))
    maximo = 0.0
    for i, (nome, autopsiado) in enumerate(grupos, start=1):
        pares = sorted(((_num(l.get(coluna)), caso) for caso, l in escolhidas
                        if (caso in AUTOPSIADOS) == autopsiado and not np.isnan(_num(l.get(coluna)))))
        if not pares:
            continue
        valores = [v for v, _ in pares]
        # os pontos abrem-se em x por ordem de valor, para os numeros nao se sobreporem
        xs = np.linspace(i - 0.28, i + 0.28, len(pares)) if len(pares) > 1 else [i]
        for j, (x, (v, caso)) in enumerate(zip(xs, pares)):
            ax.plot(x, v, "o", markersize=7, markerfacecolor=AZUL, markeredgecolor=AZUL, alpha=0.9, zorder=3)
            acima = j % 2 == 0
            ax.annotate(str(_chave_caso(caso)), (x, v), textcoords="offset points", xytext=(0, 7 if acima else -8),
                        ha="center", va="bottom" if acima else "top", fontsize=8)
            # Números alternados por cima e por baixo: pontos vizinhos (valores parecidos) não ficam com os
            # números colados (ex.: "1617", "12"/"8").
        maximo = max(maximo, max(valores))
        mediana = float(np.median(valores))
        ax.hlines(mediana, i - 0.32, i + 0.32, color=CINZA, linewidth=2, zorder=2)
        print(f"{nome}: n = {len(valores)}, mediana dos casos = {mediana:.2f}, min = {min(valores):.2f}, "
              f"max = {max(valores):.2f}")
    ax.plot([], [], "-", color=CINZA, linewidth=2, label="mediana do grupo")
    ax.legend(loc="upper left", fontsize=8, frameon=False)
    ax.set_xticks([1, 2], [g for g, _ in grupos])
    ax.set_xlim(0.4, 2.6)
    ax.set_ylim(0, maximo * 1.15)
    # Começa em 0 (não exagera diferenças) e deixa ~15 % por cima para os números do ponto mais alto.
    ax.set_ylabel(rotulo)
    ax.grid(axis="y", alpha=0.3)
    ax.set_title(f"Mediana {onde} da escolhida, por estado de autópsia", fontsize=11)
    fig.tight_layout()
    _gravar(fig, caminho, tese)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--pasta", help="pasta de assets\\resultados (por defeito a mais recente)")
    parser.add_argument("--excluir", default="CASO1,CASO2,CASO7",
                        help="casos que não entram (desenvolvimento e excluídos pelo protocolo)")
    parser.add_argument("--tese", action="store_true", help="sem título; grava também PDF e copia para Transferências")
    parser.add_argument("--medida", choices=["zona", "todo"], default="zona",
                        help="zona (por defeito) ou todo (mediana do scan todo)")
    args = parser.parse_args()

    pasta = Path(args.pasta) if args.pasta else _ultima_pasta()
    excluir = {c.strip() for c in args.excluir.split(",") if c.strip()}
    saida = pasta / f"caracteristicas_mediana{'_todo' if args.medida == 'todo' else ''}{'_tese' if args.tese else ''}.png"
    base, n = saida.stem, 1
    while saida.exists() or saida.with_suffix(".pdf").exists():
        saida = saida.with_name(f"{base}_ajustado{'' if n == 1 else n}.png")
        n += 1
    # Se já existir, não sobrescreve: grava ao lado com _ajustado (_ajustado2, _ajustado3, ...).

    por_caso = _mais_recente_por_caso(_ler_csv(pasta / "escolhidas.csv"))
    escolhidas = [(caso, linha) for caso, linha in sorted(por_caso.items(), key=lambda kv: _chave_caso(kv[0]))
                  if caso not in excluir and linha.get("escolhida")]
    if not escolhidas:
        raise SystemExit("Nenhum caso com escolha depois das exclusões.")
    print(f"Pasta: {pasta}")
    print(f"{len(escolhidas)} casos: {', '.join(c for c, _ in escolhidas)}")
    figura_caracteristicas(escolhidas, saida, args.tese, args.medida)
    if not args.tese:
        # Também sem --tese: uma cópia do png nas Transferências (pedido do Zé, 26/11). Com --tese o _gravar já copia.
        transferencias = Path.home() / "Downloads"
        if transferencias.is_dir():
            shutil.copy2(saida, transferencias / saida.name)
            print(f"Copiado para: {transferencias / saida.name}")
        else:
            print(f"Pasta {transferencias} não encontrada; não copiei.")


if __name__ == "__main__":
    main()
