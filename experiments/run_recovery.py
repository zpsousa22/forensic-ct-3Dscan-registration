"""
Teste de recuperação, versão A: só o ICP, a partir do zero, sem grosseiro.

Para cada ângulo x repetição: mexe o scan falso com um movimento conhecido
(ângulo fixo, eixo ao acaso, 20 mm numa direção ao acaso) e corre os 4 finos.
Os 4 métodos levam exatamente os mesmos movimentos (justo).

Grava uma linha por ensaio num CSV, logo a seguir a cada ensaio.
Se parar a meio (ou Ctrl+C), corre-se outra vez: salta o que já está no CSV e continua.

Uso:  python -m experiments.run_recovery --stl_tc <pele_tc.stl> [--saida recuperacao_fino.csv]
      python -m experiments.run_recovery --stl_tc <pele_tc.stl> --repeticoes 1 --angulos 0 30     (ensaio rápido)
"""
import argparse
import csv
import time
from pathlib import Path

import numpy as np
import trimesh

from pipeline.alignment.fine_gicp import resolver_gicp
from pipeline.alignment.fine_p2p import resolver_ponto_a_ponto
from pipeline.alignment.fine_p2pl import resolver_ponto_a_plano
from pipeline.alignment.fine_trim import resolver_trim
from pipeline.pipelines import PARAMETROS, PIPELINE_VERSION
from pipeline.prepare import subamostrar, calcular_normais
from pipeline.recovery_test import scan_falso, ensaio_fino
from pipeline.transforms import movimento_aleatorio

METODOS = {"p2p": resolver_ponto_a_ponto, "p2pl": resolver_ponto_a_plano,
           "trim": resolver_trim, "gicp": resolver_gicp}
COLUNAS = ["versao", "metodo", "angulo_graus", "translacao_mm", "repeticao", "falhou", "erro_mm",
           "resto_translacao_mm", "resto_rotacao_graus", "iteracoes", "motivo", "tempo_s"]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--stl_tc", required=True, help="STL da pele da TC")
    parser.add_argument("--saida", default="recuperacao_fino.csv", help="CSV de saída")
    parser.add_argument("--angulos", type=float, nargs="+", default=[0, 5, 10, 15, 20, 25, 30, 45, 60, 90])
    parser.add_argument("--repeticoes", type=int, default=10)
    parser.add_argument("--translacao", type=float, default=20.0)
    parser.add_argument("--pontos_falso", type=int, default=500000)
    args = parser.parse_args()
    p = PARAMETROS

    saida = Path(args.saida)
    saida.parent.mkdir(parents=True, exist_ok=True)
    # Cria a pasta de saída se ainda não existir.
    feitos = set()
    if saida.exists():
        with open(saida, newline="", encoding="utf-8") as f:
            for linha in csv.DictReader(f):
                feitos.add((linha["metodo"], float(linha["angulo_graus"]), int(linha["repeticao"])))
        print(f"Já há {len(feitos)} ensaios em {saida} - esses são saltados.")
    # Permite retomar: o que já está no CSV não se repete.

    malha = trimesh.load(args.stl_tc, process=False)
    tc = subamostrar(malha.vertices, p["voxel_mm"])
    normais_tc = calcular_normais(tc, p["voxel_mm"], malha.vertices, malha.vertex_normals)
    pontos_falso, normais_falso = scan_falso(malha, args.pontos_falso, semente=1)
    # Tudo isto UMA vez: a mesma TC e o mesmo scan falso para todos os ensaios.

    total = len(args.angulos) * args.repeticoes * len(METODOS)
    n = 0
    inicio = time.time()
    novo = not saida.exists()
    with open(saida, "a", newline="", encoding="utf-8") as f:
        escritor = csv.DictWriter(f, fieldnames=COLUNAS)
        if novo:
            escritor.writeheader()

        for angulo in args.angulos:
            for rep in range(args.repeticoes):
                gerador = np.random.default_rng([int(angulo * 10), rep])
                movimento = movimento_aleatorio(angulo, args.translacao, gerador)
                # A semente depende só do ângulo e da repetição: o mesmo movimento
                # para os 4 métodos, e o mesmo se se correr outra vez.

                for nome, resolver in METODOS.items():
                    n += 1
                    if (nome, float(angulo), rep) in feitos:
                        continue
                    r = ensaio_fino(pontos_falso, normais_falso, tc, normais_tc, movimento, resolver,
                                    p["voxel_mm"], p["dist_max_icp_mm"])
                    escritor.writerow({"versao": PIPELINE_VERSION, "metodo": nome, "angulo_graus": angulo,
                                       "translacao_mm": args.translacao, "repeticao": rep,
                                       **{k: r.get(k, "") for k in COLUNAS[5:]}})
                    f.flush()
                    # flush = escreve já no disco (se o PC desligar, não se perde o que já foi feito).

                    estado = "FALHOU" if r["falhou"] else f"{r['erro_mm']:.2f} mm"
                    minutos = (time.time() - inicio) / 60
                    print(f"[{n}/{total}] {angulo:5.0f}°  rep {rep}  {nome:5}  {estado:>12}  "
                          f"({r['tempo_s']:.0f} s; {minutos:.0f} min no total)")

    print(f"Feito. Resultados em {saida}")


if __name__ == "__main__":
    main()
