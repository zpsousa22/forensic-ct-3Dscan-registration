r"""
teste do plano coronal (tema b, passo 2c): ate onde, nos flancos, o scanner tem pontos de verdade?

pega no scan (obj), poe-o em cima da tc com a matriz de uma tentativa (json da app) e diz,
para cada ponto, a que fracao da espessura do corpo esta (0 = frente, 1 = costas),
com a frente e as costas medidas na pele da tc como no plano_coronal (percentis 1 e 99 do y).

grava dois ply para ver no slicer:
- o scan pintado por faixas de 5 % da espessura (para ver onde caem os 60, 65, 70, 75 %)
- os pontos da borda dos buracos (so existem no scan simples, sem preenchimento)
e imprime os percentis da borda dos buracos.

e so teste: nao entra na app nem na bd. tudo o que grava fica em --pasta_saida (dentro de assets/<caso>/).

uso:
  python -m experiments.coronal_depth --stl_tc <pele_tc.stl> --obj <scan.obj> --json <alinhamento_x.json> --pasta_saida <assets\caso\experiments\coronal>
"""
import argparse
import json
from pathlib import Path

import numpy as np
import trimesh

from pipeline.scan_io import ler_scan
from pipeline.transforms import aplicar

FAIXAS = [0.50, 0.55, 0.60, 0.65, 0.70, 0.75, 0.80, 0.85, 0.90]
# Limites das faixas de cor (fração da espessura, a contar da frente).
CORES = [
    (40, 120, 40), (90, 170, 60), (160, 210, 80), (230, 230, 70), (250, 190, 50),
    (245, 140, 40), (230, 80, 40), (200, 40, 60), (150, 40, 120), (100, 60, 160),
]
# Uma cor por faixa: antes dos 50 % verde escuro, depois verde, amarelo, laranja, vermelho, roxo.


def depth_fraction(pontos, vertices_tc):
    """Fração da espessura do corpo (0 = frente, 1 = costas), com frente/costas = percentis 1/99 do y da pele da TC."""
    frente, costas = np.percentile(np.asarray(vertices_tc)[:, 1], [1, 99])
    return (np.asarray(pontos)[:, 1] - frente) / (costas - frente), frente, costas
    # Mesma regra do plano_coronal (pipeline/distances.py), para os números baterem certo.


def band_colors(fracao):
    """Uma cor RGBA por ponto, consoante a faixa de 5 % em que cai."""
    faixa = np.searchsorted(FAIXAS, fracao)
    cores = np.array(CORES, dtype=np.uint8)[faixa]
    return np.column_stack([cores, np.full(len(cores), 255, np.uint8)])


def boundary_vertices(malha):
    """Índices dos vértices que estão na borda de um buraco (arestas que só pertencem a um triângulo)."""
    arestas_soltas = trimesh.grouping.group_rows(malha.edges_sorted, require_count=1)
    return np.unique(malha.edges_sorted[arestas_soltas])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--stl_tc", required=True)
    parser.add_argument("--obj", required=True)
    parser.add_argument("--json", required=True, help="alinhamento_<receita>.json de uma tentativa com sucesso")
    parser.add_argument("--pasta_saida", required=True)
    args = parser.parse_args()

    saida = Path(args.pasta_saida)
    nome = Path(args.json).stem.replace("alinhamento_", "")
    saida_faixas = saida / f"scan_faixas_{nome}.ply"
    saida_bordas = saida / f"bordas_buracos_{nome}.ply"
    for caminho in (saida_faixas, saida_bordas):
        if caminho.exists():
            raise SystemExit(f"Já existe {caminho} - não sobrescrevo.")

    with open(args.json, encoding="utf-8") as f:
        resultado = json.load(f)["resultado"]
    if resultado.get("status") != "sucesso":
        raise SystemExit("Esta tentativa não teve sucesso: escolhe o JSON de uma tentativa com sucesso.")
    matriz = np.array(resultado["matriz"], dtype=np.float64)

    malha_tc = trimesh.load(args.stl_tc, process=False)
    scan = ler_scan(args.obj)
    malha = trimesh.Trimesh(aplicar(matriz, scan["vertices"]), scan["faces"], process=True)
    # process=True junta os vértices repetidos (o OBJ do Artec repete vértices nas costuras da textura);
    # sem isto, as costuras pareciam bordas de buracos.

    fracao, frente, costas = depth_fraction(malha.vertices, malha_tc.vertices)
    print(f"Espessura do corpo na pele da TC: frente y = {frente:.0f} mm, costas y = {costas:.0f} mm "
          f"({costas - frente:.0f} mm)")
    print(f"Scan: {len(malha.vertices)} pontos (depois de juntar os repetidos)")
    print("Pontos do scan à frente de cada plano:")
    for f in (0.60, 0.65, 0.70, 0.75):
        print(f"  {f:.0%}: {(fracao < f).mean():.1%}")

    saida.mkdir(parents=True, exist_ok=True)
    trimesh.Trimesh(malha.vertices, malha.faces, vertex_colors=band_colors(fracao), process=False).export(saida_faixas)
    print(f"Gravado: {saida_faixas}")

    bordas = boundary_vertices(malha)
    if len(bordas) == 0:
        print("O scan não tem bordas de buracos (deve ser a exportação preenchida): nada a medir.")
        return
    fb = fracao[bordas]
    print(f"Bordas dos buracos: {len(bordas)} pontos ({len(bordas) / len(malha.vertices):.2%} do scan)")
    print("  Fração da espessura onde estão (todas as bordas, incluindo braços, mãos, pernas, cabeça):")
    for p in (5, 10, 25, 50):
        print(f"    P{p}: {np.percentile(fb, p):.0%}")
    trimesh.PointCloud(malha.vertices[bordas], colors=band_colors(fb)).export(saida_bordas)
    print(f"Gravado: {saida_bordas}")
    print("No Slicer: ver as bordas nos flancos do tronco e em que faixa de cor caem.")
    print(f"Cores: <50 % verde escuro | 50-55 verde | 55-60 verde claro | 60-65 amarelo | 65-70 laranja claro | "
          f"70-75 laranja | 75-80 vermelho | 80-85 vermelho escuro | 85-90 roxo | >90 % violeta")


if __name__ == "__main__":
    main()
