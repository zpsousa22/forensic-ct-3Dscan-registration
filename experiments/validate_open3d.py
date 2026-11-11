r"""
validacao da implementacao propria do refinamento contra o open3d.
teste para a tese, nao e usado pela app.

para os tres metodos que o open3d tambem tem (p2p, p2pl, gicp), corre a nossa versao
(pipeline/alignment) e a do open3d nas MESMAS entradas:
  - as mesmas peles subamostradas a 3 mm e as mesmas normais (preparacao do pipeline);
  - o mesmo ponto de partida (o grosseiro fpfh do pipeline, semente fixa);
  - a mesma distancia maxima dos pares (50 mm);
  - o mesmo numero de iteracoes (criterios de paragem desligados nos dois lados);
  - no gicp, as mesmas covariancias por ponto (disco achatado na normal, epsilon 0,001).
compara as duas matrizes finais: deslocamento rms dos pontos do scan entre as duas (mm)
e diferenca de rotacao (graus).

uso:
  python -m experiments.validate_open3d --pele "C:\...\assets\CASO2_10\Registration\pele_tc_CASO2_tc10.stl"
                                        --scan "C:\...\assets\CASO2_10\Scan\...\unfilled\simples.obj"
acrescenta as linhas a assets\resultados\validacao_open3d.csv (coluna caso)
"""
import argparse
import csv
import time
from pathlib import Path

import numpy as np
import open3d as o3d
import trimesh

from pipeline.scan_io import ler_scan
from pipeline.prepare import subamostrar, calcular_normais
from pipeline.pipelines import PARAMETROS, PIPELINE_VERSION
from pipeline.alignment.coarse_fpfh import alinhar_fpfh
from pipeline.alignment.fine_base import icp
from pipeline.alignment.fine_p2p import resolver_ponto_a_ponto
from pipeline.alignment.fine_p2pl import resolver_ponto_a_plano
from pipeline.alignment.fine_gicp import resolver_gicp, covariancias, EPS
from pipeline.quality import avaliar
from pipeline.transforms import deslocamento_rms, decompor

reg = o3d.pipelines.registration


def nuvem(pontos, normais=None, covs=None):
    """Nuvem do open3d com as mesmas coordenadas (e normais/covariâncias) que o nosso código usa."""
    n = o3d.geometry.PointCloud()
    n.points = o3d.utility.Vector3dVector(np.asarray(pontos, dtype=np.float64))
    if normais is not None:
        n.normals = o3d.utility.Vector3dVector(np.asarray(normais, dtype=np.float64))
    if covs is not None:
        n.covariances = o3d.utility.Matrix3dVector(np.asarray(covs, dtype=np.float64))
    return n


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pele", required=True, help="STL da pele da TC (o que a app guarda em Registration)")
    ap.add_argument("--scan", required=True, help="OBJ da exportação simples do scan")
    ap.add_argument("--iteracoes", type=int, default=30, help="n.º fixo de iterações, igual nos dois lados")
    args = ap.parse_args()

    caminho_pele = Path(args.pele)
    pasta_caso = caminho_pele.parents[1]
    # assets\CASO2_10\Registration\pele...stl -> assets\CASO2_10
    saida = caminho_pele.parents[2] / "resultados" / "validacao_open3d.csv"
    saida.parent.mkdir(parents=True, exist_ok=True)

    p = PARAMETROS
    print("A ler a pele da TC e o scan...")
    malha_tc = trimesh.load(caminho_pele, process=False)
    scan = ler_scan(args.scan)
    malha_scan = trimesh.Trimesh(scan["vertices"], scan["faces"], process=False)

    # 1) A mesma preparação do pipeline (pipelines.correr): voxel de 3 mm e normais para fora
    tc = subamostrar(malha_tc.vertices, p["voxel_mm"])
    sc = subamostrar(malha_scan.vertices, p["voxel_mm"])
    n_tc = calcular_normais(tc, p["voxel_mm"], malha_tc.vertices, malha_tc.vertex_normals)
    n_sc = calcular_normais(sc, p["voxel_mm"], malha_scan.vertices, malha_scan.vertex_normals)
    print(f"Pontos depois da subamostragem: scan {len(sc)}, TC {len(tc)}.")

    # 2) O mesmo ponto de partida para os dois lados: o grosseiro FPFH do pipeline
    m0, _ = alinhar_fpfh(sc, tc, p["limiar_grosseiro_mm"], normais_scan=n_sc, normais_tc=n_tc)

    # Critérios de paragem desligados nos dois lados: os dois fazem exatamente N iterações.
    # No nosso ciclo, as tolerâncias a 0 nunca são atingidas (a comparação é "menor que");
    # no open3d, relative_fitness e relative_rmse a 0 também não.
    criterio = reg.ICPConvergenceCriteria(relative_fitness=0.0, relative_rmse=0.0, max_iteration=args.iteracoes)
    nosso_icp = dict(max_iteracoes=args.iteracoes, tol_erro_mm=0.0, tol_passo_mm=0.0, tol_passo_graus=0.0)
    dmax = p["dist_max_icp_mm"]

    casos = [
        ("p2p", lambda: icp(sc, tc, m0, resolver_ponto_a_ponto, dmax, **nosso_icp),
                lambda: reg.registration_icp(nuvem(sc), nuvem(tc), dmax, m0,
                                             reg.TransformationEstimationPointToPoint(False), criterio)),
        ("p2pl", lambda: icp(sc, tc, m0, resolver_ponto_a_plano, dmax, normais_tc=n_tc, **nosso_icp),
                 lambda: reg.registration_icp(nuvem(sc), nuvem(tc, n_tc), dmax, m0,
                                              reg.TransformationEstimationPointToPlane(), criterio)),
        ("gicp", lambda: icp(sc, tc, m0, resolver_gicp, dmax, normais_tc=n_tc, normais_scan=n_sc, **nosso_icp),
                 lambda: reg.registration_generalized_icp(
                     nuvem(sc, n_sc, covariancias(n_sc)), nuvem(tc, n_tc, covariancias(n_tc)), dmax, m0,
                     reg.TransformationEstimationForGeneralizedICP(epsilon=EPS), criterio)),
    ]
    # No GICP passam-se ao open3d as mesmas covariâncias por ponto que o nosso usa (disco achatado na normal).

    linhas = []
    for nome, nosso, deles in casos:
        print(f"{nome}: a correr o nosso e o do Open3D ({args.iteracoes} iterações cada)...")
        t0 = time.time()
        m_nosso, info = nosso()
        t_nosso = time.time() - t0
        t0 = time.time()
        r = deles()
        t_deles = time.time() - t0
        m_deles = np.asarray(r.transformation)

        q_nosso = avaliar(m_nosso, sc, tc, p["limiar_qualidade_mm"])
        q_deles = avaliar(m_deles, sc, tc, p["limiar_qualidade_mm"])
        # A mesma função de qualidade para as duas matrizes (fitness a 5 mm e RMSE).
        _, dif_graus = decompor(m_nosso @ np.linalg.inv(m_deles))
        linha = {
            "caso": pasta_caso.name,
            "versao_pipeline": PIPELINE_VERSION,
            "metodo": nome,
            "iteracoes": args.iteracoes,
            "iteracoes_nosso": info["iteracoes"],
            "diferenca_rms_mm": round(deslocamento_rms(m_nosso, m_deles, sc), 5),
            "diferenca_rotacao_graus": round(dif_graus, 5),
            "movimento_desde_inicio_mm": round(deslocamento_rms(m_nosso, m0, sc), 3),
            "fitness5_nosso_pct": round(100 * q_nosso["fitness"], 3),
            "fitness5_open3d_pct": round(100 * q_deles["fitness"], 3),
            "rmse_nosso_mm": round(q_nosso["rmse_mm"], 4),
            "rmse_open3d_mm": round(q_deles["rmse_mm"], 4),
            "tempo_nosso_s": round(t_nosso, 1),
            "tempo_open3d_s": round(t_deles, 1),
        }
        # diferenca_rms_mm: para cada ponto do scan, a distância entre onde a nossa matriz o põe
        # e onde a do open3d o põe; RMS sobre todos. É o número da tese.
        # movimento_desde_inicio_mm: quanto o ICP mexeu desde o grosseiro (para a diferença ter escala).
        linhas.append(linha)
        print(linha)

    novo = not saida.exists()
    with open(saida, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(linhas[0]))
        if novo:
            w.writeheader()
        w.writerows(linhas)
    print(f"Acrescentado a: {saida}")


if __name__ == "__main__":
    main()
