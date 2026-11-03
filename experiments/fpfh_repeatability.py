"""
repetibilidade do fpfh: o ransac sorteia pares e, mesmo com semente fixa, o open3d usa
varias threads, por isso duas corridas iguais podem dar matrizes diferentes. este teste mede quanto.

so terminal: nao usa a app nem a bd. grava tudo em --pasta_saida (dentro de assets/<caso>/).

uso:
  fase A (so o grosseiro fpfh):
    python -m experiments.fpfh_repeatability --stl_tc ... --obj ... --pasta_saida ... --repeticoes 10 --so_grosseiro
  fase B (as 5 receitas fpfh completas):
    python -m experiments.fpfh_repeatability --stl_tc ... --obj ... --pasta_saida ... --repeticoes 5
  fase C (o fino de cada receita fpfh a partir de cada solucao diferente do grosseiro da fase A):
    python -m experiments.fpfh_repeatability --stl_tc ... --obj ... --pasta_saida ... --grosseiros <matrices_grosseiro_fpfh.npy>
"""
import argparse
import csv
import itertools
import time
from pathlib import Path

import numpy as np
import trimesh

from pipeline.scan_io import ler_scan
from pipeline.pipelines import correr, RECEITAS, PARAMETROS, PIPELINE_VERSION
from pipeline.alignment.coarse_fpfh import alinhar_fpfh
from pipeline.alignment.fine_base import icp
from pipeline.alignment.sampling import amostrar_por_curvatura
from pipeline.prepare import subamostrar, calcular_normais
from pipeline.quality import avaliar
from pipeline.transforms import aplicar, deslocamento_rms, decompor
from pipeline.errors import ErroAlinhamento

LIMITE_MM = 1.0
# Decidido antes de ver números: resolução da TC (píxel 0,977 mm, cortes de 1 mm).
# Só se aplica ao resultado final; o grosseiro é suposto variar (o fino corrige).

COLUNAS = ["grupo", "repeticao", "estado", "fitness_grosseiro", "fitness_final", "rmse_mm", "duracao_s"]
COLUNAS_FASE_C = ["solucao", "vezes", "fitness_grosseiro", "desvio_rms_mm", "desvio_graus", "receita", "estado",
                  "iteracoes", "motivo_paragem", "fitness_final", "rmse_mm", "duracao_s"]


def max_displacement(matriz_a, matriz_b, pontos):
    """Maior distância (mm) entre um ponto movido por A e o mesmo ponto movido por B."""
    return float(np.linalg.norm(aplicar(matriz_a, pontos) - aplicar(matriz_b, pontos), axis=1).max())


def compare_matrices(matrizes, pontos):
    """Compara as repetições duas a duas e devolve a pior diferença encontrada."""
    if len(matrizes) < 2:
        return None
    rms, maximo, angulo = [], [], []
    for a, b in itertools.combinations(matrizes, 2):
        rms.append(deslocamento_rms(a, b, pontos))
        maximo.append(max_displacement(a, b, pontos))
        angulo.append(decompor(np.linalg.inv(a) @ b)[1])
        # inv(a) @ b = o movimento que leva o resultado A ao resultado B; daqui só interessa o ângulo.
    return {"rms_max_mm": max(rms), "rms_mediana_mm": float(np.median(rms)),
            "desloc_max_mm": max(maximo), "angulo_max_graus": max(angulo)}


def run_coarse_only(scan, malha_tc, malha_scan, repeticoes):
    """Fase A: só o grosseiro FPFH, N vezes, com as peles preparadas uma vez."""
    p = PARAMETROS
    pontos_scan = subamostrar(scan["vertices"], p["voxel_mm"])
    pontos_tc = subamostrar(malha_tc.vertices, p["voxel_mm"])
    normais_scan = calcular_normais(pontos_scan, p["voxel_mm"], scan["vertices"], malha_scan.vertex_normals)
    normais_tc = calcular_normais(pontos_tc, p["voxel_mm"], malha_tc.vertices, malha_tc.vertex_normals)
    # A mesma preparação que o correr() faz antes do grosseiro (mesmos parâmetros).

    linhas, matrizes = [], []
    for i in range(1, repeticoes + 1):
        inicio = time.time()
        matriz, _ = alinhar_fpfh(pontos_scan, pontos_tc, p["limiar_grosseiro_mm"], normais_scan, normais_tc)
        fitness = avaliar(matriz, pontos_scan, pontos_tc, p["limiar_grosseiro_mm"])["fitness"]
        matrizes.append(matriz)
        linhas.append({"grupo": "grosseiro_fpfh", "repeticao": i, "estado": "sucesso",
                       "fitness_grosseiro": fitness, "duracao_s": time.time() - inicio})
        print(f"  {i}/{repeticoes}: fitness grosseiro {fitness:.2%}")
    return linhas, {"grosseiro_fpfh": matrizes}


def run_full_recipes(scan, malha_tc, malha_scan, repeticoes):
    """Fase B: as receitas FPFH completas, N vezes cada. Guarda a matriz grosseira e a final."""
    receitas = [nome for nome in RECEITAS if nome.startswith("fpfh")]
    # Só as FPFH: as PCA não têm sorteio, dão sempre a mesma matriz.
    linhas, matrizes = [], {}
    for nome in receitas:
        matrizes[f"{nome}_grosseiro"] = []
        matrizes[f"{nome}_final"] = []
        for i in range(1, repeticoes + 1):
            inicio = time.time()
            try:
                r = correr(nome, scan["vertices"], malha_tc.vertices,
                           normais_vertices_tc=malha_tc.vertex_normals,
                           normais_vertices_scan=malha_scan.vertex_normals)
            except ErroAlinhamento as e:
                linhas.append({"grupo": nome, "repeticao": i, "estado": f"falha: {e}",
                               "duracao_s": time.time() - inicio})
                print(f"  {nome} {i}/{repeticoes}: FALHOU ({e})")
                continue
            # Uma falha conta-se e segue (também é resultado: falha sempre ou foi azar?).

            matrizes[f"{nome}_grosseiro"].append(r["matriz_grosseira"])
            matrizes[f"{nome}_final"].append(r["matriz"])
            linhas.append({"grupo": nome, "repeticao": i, "estado": "sucesso",
                           "fitness_grosseiro": r["qualidade_grosseira"]["fitness"],
                           "fitness_final": r["qualidade_final"]["fitness"],
                           "rmse_mm": r["qualidade_final"]["rmse_mm"],
                           "duracao_s": time.time() - inicio})
            print(f"  {nome} {i}/{repeticoes}: grosseiro {r['qualidade_grosseira']['fitness']:.2%}, "
                  f"final {r['qualidade_final']['fitness']:.2%}, RMSE {r['qualidade_final']['rmse_mm']:.3f} mm")
    return linhas, matrizes


def unique_matrices(matrizes, casas=6):
    """Junta as matrizes iguais (até 'casas' casas decimais).
    Devolve uma lista [(matriz, vezes)], da solução mais frequente para a menos frequente."""
    contagem = {}
    for matriz in matrizes:
        chave = tuple(np.round(matriz, casas).ravel())
        if chave in contagem:
            contagem[chave][1] += 1
        else:
            contagem[chave] = [matriz, 1]
    return sorted(((m, n) for m, n in contagem.values()), key=lambda par: -par[1])


def run_fine_from_coarse(scan, malha_tc, malha_scan, ficheiro_grosseiros):
    """Fase C: o fino de cada receita FPFH a partir de cada solução diferente do grosseiro (as da fase A).
    O fino não tem sorteio, por isso uma corrida por solução chega."""
    p = PARAMETROS
    grosseiros = np.load(ficheiro_grosseiros)
    solucoes = unique_matrices(grosseiros)
    print(f"{len(grosseiros)} grosseiros, {len(solucoes)} soluções diferentes")

    pontos_scan = subamostrar(scan["vertices"], p["voxel_mm"])
    pontos_tc = subamostrar(malha_tc.vertices, p["voxel_mm"])
    normais_scan = calcular_normais(pontos_scan, p["voxel_mm"], scan["vertices"], malha_scan.vertex_normals)
    normais_tc = calcular_normais(pontos_tc, p["voxel_mm"], malha_tc.vertices, malha_tc.vertex_normals)
    amostra_curvatura = amostrar_por_curvatura(pontos_scan)
    # A mesma preparação do correr() (mesmos parâmetros), feita uma vez só.
    # A amostra por curvatura tem semente fixa: é a mesma que o correr() usa no fpfh+trim+curv.

    referencia = solucoes[0][0]
    # A solução mais frequente: o desvio das outras mede-se em relação a ela.

    receitas = [nome for nome in RECEITAS if nome.startswith("fpfh")]
    linhas, matrizes = [], {f"{nome}_final": [] for nome in receitas}
    for s, (matriz_grosseira, vezes) in enumerate(solucoes, start=1):
        fitness_g = avaliar(matriz_grosseira, pontos_scan, pontos_tc, p["limiar_grosseiro_mm"])["fitness"]
        desvio_mm = deslocamento_rms(matriz_grosseira, referencia, scan["vertices"])
        desvio_graus = decompor(np.linalg.inv(referencia) @ matriz_grosseira)[1]
        print(f"Solução {s} ({vezes} em {len(grosseiros)}): grosseiro {fitness_g:.2%}, "
              f"a {desvio_mm:.1f} mm e {desvio_graus:.2f}° da mais frequente")
        base = {"solucao": s, "vezes": vezes, "fitness_grosseiro": fitness_g,
                "desvio_rms_mm": desvio_mm, "desvio_graus": desvio_graus}

        for nome in receitas:
            receita = RECEITAS[nome]
            inicio = time.time()
            if fitness_g < p["fitness_minimo_grosseiro"]:
                linhas.append({**base, "receita": nome, "estado": "falha: portão do grosseiro"})
                print(f"  {nome}: FALHOU no portão do grosseiro")
                continue
            # O mesmo portão do correr() (aqui nunca deve disparar: as soluções estão todas a ~91%).

            scan_icp, normais_scan_icp = pontos_scan, normais_scan
            if receita.get("curvatura"):
                scan_icp, normais_scan_icp = pontos_scan[amostra_curvatura], normais_scan[amostra_curvatura]
            normais_tc_icp = normais_tc if receita["precisa_normais"] else None
            if not receita["precisa_normais_scan"]:
                normais_scan_icp = None
            # Exatamente as mesmas entradas que o correr() dá ao icp para esta receita.

            try:
                matriz_final, info = icp(scan_icp, pontos_tc, matriz_grosseira, receita["fino"], p["dist_max_icp_mm"],
                                         normais_tc=normais_tc_icp, normais_scan=normais_scan_icp)
            except ErroAlinhamento as e:
                linhas.append({**base, "receita": nome, "estado": f"falha: {e}", "duracao_s": time.time() - inicio})
                print(f"  {nome}: FALHOU ({e})")
                continue

            q = avaliar(matriz_final, pontos_scan, pontos_tc, p["limiar_qualidade_mm"])
            matrizes[f"{nome}_final"].append(matriz_final)
            linhas.append({**base, "receita": nome, "estado": "sucesso", "iteracoes": info["iteracoes"],
                           "motivo_paragem": info["motivo_paragem"], "fitness_final": q["fitness"],
                           "rmse_mm": q["rmse_mm"], "duracao_s": time.time() - inicio})
            print(f"  {nome}: final {q['fitness']:.2%}, RMSE {q['rmse_mm']:.3f} mm, "
                  f"{info['iteracoes']} it. ({info['motivo_paragem']})")
    return linhas, matrizes


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--stl_tc", required=True)
    parser.add_argument("--obj", required=True)
    parser.add_argument("--pasta_saida", required=True)
    parser.add_argument("--repeticoes", type=int, default=5)
    parser.add_argument("--so_grosseiro", action="store_true")
    parser.add_argument("--grosseiros", default=None,
                        help="fase C: .npy com as matrizes grosseiras da fase A (ignora --repeticoes e --so_grosseiro)")
    args = parser.parse_args()

    if args.grosseiros:
        nome_fase = "phase_C_fine_from_coarse"
    elif args.so_grosseiro:
        nome_fase = "phase_A_coarse"
    else:
        nome_fase = "phase_B_recipes"
    saida = Path(args.pasta_saida) / nome_fase
    if saida.exists():
        raise SystemExit(f"Já existe {saida} - não sobrescrevo.")

    malha_tc = trimesh.load(args.stl_tc, process=False)
    scan = ler_scan(args.obj)
    malha_scan = trimesh.Trimesh(scan["vertices"], scan["faces"], process=False)
    # Igual ao run_pipeline: normais do scan a partir dos triângulos (o OBJ do Artec não as traz).
    print(f"Pipeline {PIPELINE_VERSION}, {nome_fase}")

    if args.grosseiros:
        linhas, matrizes = run_fine_from_coarse(scan, malha_tc, malha_scan, args.grosseiros)
    elif args.so_grosseiro:
        linhas, matrizes = run_coarse_only(scan, malha_tc, malha_scan, args.repeticoes)
    else:
        linhas, matrizes = run_full_recipes(scan, malha_tc, malha_scan, args.repeticoes)

    saida.mkdir(parents=True)
    with open(saida / "repetitions.csv", "w", newline="", encoding="utf-8") as f:
        escritor = csv.DictWriter(f, fieldnames=COLUNAS_FASE_C if args.grosseiros else COLUNAS, delimiter=";")
        escritor.writeheader()
        escritor.writerows(linhas)
    for grupo, lista in matrizes.items():
        if lista:
            np.save(saida / f"matrices_{grupo.replace('+', '_')}.npy", np.array(lista))
    # Uma tabela com cada repetição e as matrizes 4x4 de cada grupo (para refazer contas sem recorrer).

    print("\nDiferença entre repetições (pior par), medida em todos os pontos do scan:")
    resumo = []
    for grupo, lista in matrizes.items():
        c = compare_matrices(lista, scan["vertices"])
        if c is None:
            print(f"  {grupo}: menos de 2 repetições com sucesso, nada a comparar")
            continue
        texto = (f"  {grupo}: RMS até {c['rms_max_mm']:.3f} mm (mediana {c['rms_mediana_mm']:.3f}), "
                 f"ponto mais afastado {c['desloc_max_mm']:.3f} mm, rotação até {c['angulo_max_graus']:.3f}°")
        if grupo.endswith("_final"):
            texto += " -> " + ("abaixo" if c["rms_max_mm"] < LIMITE_MM else "ACIMA") + f" do limite de {LIMITE_MM} mm"
        print(texto)
        resumo.append({"grupo": grupo, **c})

    if resumo:
        with open(saida / "summary.csv", "w", newline="", encoding="utf-8") as f:
            escritor = csv.DictWriter(f, fieldnames=list(resumo[0]), delimiter=";")
            escritor.writeheader()
            escritor.writerows(resumo)
    print(f"\nGravado em {saida}")


if __name__ == "__main__":
    main()