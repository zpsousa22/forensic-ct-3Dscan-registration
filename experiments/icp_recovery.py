"""
teste de recuperacao do icp: mexe uma copia da pele da tc e ve se o icp a poe de volta

uso:  python -m experiments.icp_recovery
      python -m experiments.icp_recovery --rot 20 --trans 100
"""
import argparse
from html import parser
import time

import numpy as np
import trimesh

from pipeline.prepare import subamostrar
from pipeline.transforms import construir, aplicar, deslocamento_rms, decompor
from pipeline.alignment.fine_base import icp
from pipeline.alignment.fine_p2p import resolver_ponto_a_ponto
from pipeline.alignment.fine_p2pl import resolver_ponto_a_plano
from pipeline.alignment.fine_trim import resolver_trim, estimar_xi
from pipeline.alignment.fine_gicp import resolver_gicp
from pipeline.prepare import calcular_normais


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--stl_tc", default=r"C:\IML\resultados\pele_tc_-500HU_passo1_sem_mesa.stl")
    parser.add_argument("--voxel", type=float, default=3.0)
    parser.add_argument("--rot", type=float, default=10.0, help="graus")
    parser.add_argument("--trans", type=float, default=50.0, help="mm")
    parser.add_argument("--dist_max", type=float, default=100.0, help="mm")
    parser.add_argument("--metodo", default="p2p", choices=["p2p", "p2pl", "trim", "gicp"])
    args = parser.parse_args()

    malha = trimesh.load(args.stl_tc, process=False)
    tc = subamostrar(malha.vertices, args.voxel)
    normais = calcular_normais(tc, args.voxel, malha.vertices, malha.vertex_normals) if args.metodo in ("p2pl", "gicp") else None
    # O p2pl precisa da normal da TC em cada ponto (para que lado está virada a pele).
    movimento = construir((args.rot, args.rot / 2, -args.rot / 3),
                          (args.trans, -args.trans / 2, args.trans / 3))
    copia = aplicar(movimento, tc)
    normais_copia = normais @ movimento[:3, :3].T if args.metodo == "gicp" else None
    # A cópia foi rodada, por isso as normais dela também.
    # A cópia mexida. Rodamos à volta dos 3 eixos e deslocamos nas 3 direções,
    # para o teste não ser "fácil" numa só direção.

    t, r = decompor(movimento)
    print(f"Movimento aplicado: {t:.0f} mm, {r:.1f}° | "
          f"deslocamento médio do corpo: {deslocamento_rms(movimento, np.eye(4), tc):.0f} mm")

    inicio = time.time()
    resolver = {"p2p": resolver_ponto_a_ponto, "p2pl": resolver_ponto_a_plano, "gicp": resolver_gicp}[args.metodo]
    matriz, info = icp(copia, tc, np.eye(4), resolver, args.dist_max, normais_tc=normais, normais_scan=normais_copia)
    print(f"ICP: {info['iteracoes']} iterações em {time.time() - inicio:.0f} s, "
          f"parou por: {info['motivo_paragem']}")
    for h in info["historico"]:
        if h["iteracao"] == 1 or h["iteracao"] % 10 == 0 or h is info["historico"][-1]:
            print(f"  iteração {h['iteracao']:3}: RMSE {h['rmse_mm']:7.2f} mm, {h['pares']:,} pares")
    # Mostra a 1ª, cada 10ª e a última iteração, para veres o erro a descer.

    erro = deslocamento_rms(matriz, np.linalg.inv(movimento), copia)
    print(f"ERRO DE RECUPERAÇÃO: {erro:.3f} mm")
    # A resposta certa é o movimento ao contrário (inv). Quanto o ICP ficou longe dela?


if __name__ == "__main__":
    main()