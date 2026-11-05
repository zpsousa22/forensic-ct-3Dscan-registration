r"""
teste do passo 4: as tentativas de um alinhamento ja feito, avaliadas no scan todo e so na zona v1.

nao volta a alinhar nada: le a matriz de cada alinhamento_<receita>.json da pasta do run (so le, nao altera),
poe o scan simples no sitio, mede a distancia de cada ponto a pele da tc e resume duas vezes:
no scan todo e so nos pontos dentro da zona (acima da crista e entre os dois planos sagitais).

com --boxplot desenha tambem os diagramas de bigodes (corpo todo e zona, uma caixa por receita):
bigodes p5-p95 (eixo cortado) e bigodes p0-p100 (minimo ao maximo, eixo inteiro).
com --escolha mostra tambem como as regras dos passos 5-7 (pipeline/selection.py) escolheriam:
quem passa ou chumba nas condicoes minimas e porque, a tabela dos deslocamentos, o consenso e a escolhida.

a zona calcula-se uma vez (le a tc, ~3 min) e grava-se em zona_v1.json na pasta de saida;
nas vezes seguintes le esse ficheiro.

e so teste: nao entra na app nem na bd. tudo o que grava fica em --pasta_saida (dentro de assets/<caso>/).

uso:
  python -m experiments.zone_metrics --ct <pasta da tc> --run <pasta do run em Registration>
      --obj <scan simples .obj> --pele <pele_tc_....stl> --pasta_saida <assets\caso\experiments\zona> [--boxplot] [--escolha]
se o csv ou o png ja existirem, nao os grava outra vez (mas corre e imprime tudo).
"""
import argparse
import csv
import json
import time
from pathlib import Path

import numpy as np
import trimesh
import matplotlib
matplotlib.use("Agg")  # grava imagens sem abrir janelas
import matplotlib.pyplot as plt

from pipeline.ct_io import listar_series, resumo_series, escolher_serie_superficie, ler_volume
from pipeline.scan_io import ler_scan
from pipeline.transforms import aplicar
from pipeline.distances import distancia_a_superficie, resumo_distancias
from pipeline.zone import calcular_zona, na_zona
from pipeline.selection import escolher


def obter_zona(ct, pasta_saida):
    """Lê o zona_v1.json se já existir; senão calcula a partir da TC e grava-o."""
    caminho = pasta_saida / "zona_v1.json"
    if caminho.exists():
        print(f"Zona lida de {caminho}")
        return json.loads(caminho.read_text(encoding="utf-8"))
    inicio = time.time()
    uid, aviso = escolher_serie_superficie(resumo_series(ct))
    if uid is None:
        raise SystemExit(aviso)
    serie = listar_series(ct)[uid]
    zona = calcular_zona(ler_volume(serie["ficheiros"]))
    zona["serie"] = serie["descricao"]
    pasta_saida.mkdir(parents=True, exist_ok=True)
    caminho.write_text(json.dumps(zona, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Zona calculada em {time.time() - inicio:.0f} s e gravada em {caminho}")
    return zona


def resumo(d):
    """Os números da tabela (mm e %), a partir das distâncias."""
    r = resumo_distancias(d)
    return {"mediana": r["mediana_mm"], "p95": r["p95_mm"], "max": r["hausdorff_mm"],
            "ate2": 100 * r["fracao_ate_2mm"], "ate5": 100 * r["fracao_ate_5mm"]}
    # max = o ponto mais longe (Hausdorff só num sentido, scan -> TC); a BD também o guarda (max_mm).


EIXO_MAX_MM = 30.0
# Eixo cortado: no corpo todo os braços e pernas que mexeram vão até ~75 mm e esmagavam as caixas.


def desenhar_boxplot(distancias, caminho, run8, bigodes=(5, 95)):
    """Dois painéis (corpo todo e zona), uma caixa por receita: P25-P75, mediana, bigodes nos percentis dados.
    bigodes=(5, 95): eixo cortado a EIXO_MAX_MM; bigodes=(0, 100): do mínimo ao máximo, eixo inteiro."""
    nomes = [n for n, _, _ in distancias]
    fig, eixos = plt.subplots(1, 2, figsize=(14, 6), sharey=True)
    for ax, i, titulo in ((eixos[0], 1, "Corpo todo"), (eixos[1], 2, "Só a zona (tronco + cabeça)")):
        ax.boxplot([d[i] for d in distancias], tick_labels=nomes, orientation="horizontal",
                   whis=bigodes, showfliers=False)
        # Sem pontos soltos (~1 milhão de pontos por receita davam um borrão).
        for limiar in (2, 5):
            ax.axvline(limiar, color="black", linestyle="--", linewidth=1)
        if bigodes == (5, 95):
            ax.set_xlim(0, EIXO_MAX_MM)
        else:
            ax.set_xlim(left=0)
        ax.set_xlabel("distância à pele da TC (mm)")
        ax.set_title(titulo)
    eixos[0].invert_yaxis()
    eixo = f"eixo cortado a {EIXO_MAX_MM:.0f} mm" if bigodes == (5, 95) else "eixo inteiro"
    fig.suptitle(f"Alinhamento {run8}: caixa P25-P75, linha = mediana, bigodes P{bigodes[0]}-P{bigodes[1]} "
                 f"(tracejado: 2 e 5 mm; {eixo})", fontsize=10)
    fig.tight_layout(rect=[0, 0, 1, 0.95])
    fig.savefig(caminho, dpi=150)
    plt.close(fig)
    print(f"Gravado: {caminho}")


def mostrar_escolha(r, tentativas):
    """Imprime o caminho da escolha: condições mínimas, deslocamentos, consenso, escolhida e razão."""
    print("\n=== Escolha (regras dos passos 5-7) ===")
    print("\n1) Condições mínimas (na zona)")
    for t in tentativas:
        motivos = r["chumbadas"].get(t["receita"])
        paragem = f" [ICP: {t['motivo_paragem']}]" if t.get("motivo_paragem") else ""
        print(f"   {t['receita']:16s} " + (f"CHUMBA: {'; '.join(motivos)}" if motivos else "passa") + paragem)

    validas = r["validas"]
    if r["tabela"] is not None and len(validas) > 1:
        print("\n2) Quanto o scan muda de sítio entre as que passaram (mm, RMS, na zona)")
        print(" " * 19 + "".join(f"{v[:14]:>15s}" for v in validas))
        for i, v in enumerate(validas):
            print(f"   {v:16s}" + "".join(f"{'-':>15s}" if i == j else f"{r['tabela'][i, j]:15.2f}"
                                          for j in range(len(validas))))

    if validas:
        print(f"\n3) Consenso: grupo {', '.join(r['grupo'])}")
        print(f"   métodos finos diferentes: {', '.join(r['metodos'])} -> "
              + ("HÁ consenso" if r["ha_consenso"] else "NÃO há consenso"))

    print(f"\n4) Escolhida: {r['escolhida'] or 'nenhuma'}")
    print(f"   Razão: \"{r['razao']}\"")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--ct", required=True)
    parser.add_argument("--run", required=True, help="pasta do alinhamento (Registration\\AAAA-MM-DD_HHhMM_<run8>)")
    parser.add_argument("--obj", required=True, help="scan simples (sem preenchimento)")
    parser.add_argument("--pele", required=True, help="pele da TC (STL)")
    parser.add_argument("--pasta_saida", required=True)
    parser.add_argument("--boxplot", action="store_true", help="desenha também o diagrama de bigodes")
    parser.add_argument("--escolha", action="store_true", help="mostra como as regras de escolha (passos 5-7) decidiriam")
    args = parser.parse_args()

    saida = Path(args.pasta_saida)
    run = Path(args.run)
    run8 = run.name.rsplit("_", 1)[-1]
    caminho_csv = saida / f"metricas_zona_{run8}.csv"
    caminho_png = saida / f"boxplot_zona_{run8}.png"
    caminho_png_total = saida / f"boxplot_zona_{run8}_p0_p100.png"

    zona = obter_zona(args.ct, saida)
    print(f"Zona: crista z = {zona['z_crista_mm']}, plano direito x = {zona['x_direita_mm']} ({zona['metodo_direita']}), "
          f"plano esquerdo x = {zona['x_esquerda_mm']} ({zona['metodo_esquerda']})")
    for a in zona["avisos"]:
        print(f"AVISO: {a}")
    if not zona["completa"]:
        raise SystemExit("Zona incompleta: não há avaliação na zona para este caso.")

    inicio = time.time()
    scan = ler_scan(args.obj)
    pele = trimesh.load(args.pele, process=False)
    print(f"Scan e pele lidos em {time.time() - inicio:.0f} s")

    linhas, distancias, tentativas = [], [], []
    pontos_scan = trimesh.Trimesh(scan["vertices"], scan["faces"], process=True).vertices
    # O scan na posição original, com os vértices repetidos juntos: é sobre ele que se mede o consenso.
    for caminho_json in sorted(run.glob("alinhamento_*.json")):
        resultado = json.loads(caminho_json.read_text(encoding="utf-8"))["resultado"]
        receita = resultado.get("receita", caminho_json.stem.replace("alinhamento_", ""))
        if resultado.get("status") != "sucesso":
            print(f"{receita}: {resultado.get('status')} - fica de fora")
            tentativas.append({"receita": receita, "status": resultado.get("status"), "matriz": None,
                               "motivo_paragem": None, "mediana_mm": None, "ate2_pct": None, "ate5_pct": None})
            continue
        inicio = time.time()
        matriz = np.array(resultado["matriz"], dtype=np.float64)
        alinhado = trimesh.Trimesh(aplicar(matriz, scan["vertices"]), scan["faces"], process=True)
        # process=True junta os vértices repetidos (costuras da textura), como no align.py: cada ponto conta uma vez.
        d = distancia_a_superficie(alinhado.vertices, pele.vertices, pele.faces)
        dentro = na_zona(alinhado.vertices, zona)
        todo, z = resumo(d), resumo(d[dentro])
        if args.boxplot:
            distancias.append((receita, d.astype(np.float32), d[dentro].astype(np.float32)))
        motivo = resultado.get("detalhe", {}).get("info_fino", {}).get("motivo_paragem")
        # Porque é que o ICP parou (erro_estabilizou, movimento_estabilizou ou maximo_de_iteracoes).
        tentativas.append({"receita": receita, "status": "sucesso", "matriz": matriz, "motivo_paragem": motivo,
                           "mediana_mm": z["mediana"], "ate2_pct": z["ate2"], "ate5_pct": z["ate5"]})
        linhas.append({"receita": receita, "pontos_zona_pct": 100 * dentro.mean(),
                       **{f"todo_{k}": v for k, v in todo.items()}, **{f"zona_{k}": v for k, v in z.items()}})
        print(f"{receita}: {time.time() - inicio:.0f} s")

    print()
    print(f"{'receita':16s} | {'mediana mm':^13s} | {'P95 mm':^13s} | {'máximo mm':^13s} | {'<= 2 mm %':^13s} | "
          f"{'<= 5 mm %':^13s} | % scan")
    print(f"{'':16s} | {'todo   zona':^13s} | {'todo   zona':^13s} | {'todo   zona':^13s} | {'todo   zona':^13s} | "
          f"{'todo   zona':^13s} | na zona")
    for l in linhas:
        print(f"{l['receita']:16s} | {l['todo_mediana']:5.2f}  {l['zona_mediana']:5.2f} | "
              f"{l['todo_p95']:5.1f}  {l['zona_p95']:5.1f} | {l['todo_max']:5.0f}  {l['zona_max']:5.1f} | "
              f"{l['todo_ate2']:5.1f}  {l['zona_ate2']:5.1f} | "
              f"{l['todo_ate5']:5.1f}  {l['zona_ate5']:5.1f} | {l['pontos_zona_pct']:5.1f}")

    saida.mkdir(parents=True, exist_ok=True)
    print()
    if caminho_csv.exists():
        print(f"Já existe {caminho_csv} - não gravo outra vez.")
    else:
        with open(caminho_csv, "w", newline="", encoding="utf-8") as f:
            escritor = csv.DictWriter(f, fieldnames=list(linhas[0].keys()), delimiter=";")
            escritor.writeheader()
            for l in linhas:
                escritor.writerow({k: (f"{v:.3f}" if isinstance(v, float) else v) for k, v in l.items()})
        print(f"Gravado: {caminho_csv}")
    if args.escolha:
        mostrar_escolha(escolher(tentativas, pontos_scan, zona), tentativas)

    if args.boxplot:
        for caminho, bigodes in ((caminho_png, (5, 95)), (caminho_png_total, (0, 100))):
            if caminho.exists():
                print(f"Já existe {caminho} - não gravo outra vez.")
            else:
                desenhar_boxplot(distancias, caminho, run8, bigodes)


if __name__ == "__main__":
    main()
