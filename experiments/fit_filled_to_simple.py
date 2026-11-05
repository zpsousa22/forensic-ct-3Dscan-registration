r"""
teste: encaixar o scan preenchido no scan simples (as duas exportacoes do artec do mesmo caso).

porque: no caso 2 (5/11) viu-se no slicer que as duas exportacoes nao estao no mesmo sitio, por isso a matriz
do alinhamento (calculada com o simples) nao serve para o preenchido. aqui mede-se se o preenchido encaixa no
simples com o mesmo metodo do alinhamento a tc (receita fpfh+trim): o trim ignora os remendos dos buracos,
que nao tem par no simples.

3 fases: grosseiro (fpfh) -> fino (icp com trim) -> conferir (distancia de cada ponto do simples a superficie
do preenchido ja encaixado; como e o mesmo corpo, devia dar quase zero).

e so teste: nao entra na app nem na bd; so le os obj. grava um json pequeno (matriz e numeros) em --pasta_saida
(dentro de assets/<caso>/). serve para fixar o limite do "encaixou" antes de passar para a app.

uso:
  python -m experiments.fit_filled_to_simple --simples <obj simples> --preenchido <obj preenchido>
      --pasta_saida <assets\caso\experiments\modelo_3d> [--receita fpfh+trim]
"""
import argparse
import json
import time
from pathlib import Path

import numpy as np
import trimesh

from pipeline.scan_io import ler_scan
from pipeline.pipelines import correr
from pipeline.transforms import aplicar
from pipeline.distances import distancia_a_superficie, resumo_distancias


def angulo_graus(matriz):
    """Quanto a matriz roda (em graus), a partir da parte da rotação."""
    cosseno = (np.trace(matriz[:3, :3]) - 1) / 2
    return float(np.degrees(np.arccos(np.clip(cosseno, -1, 1))))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--simples", required=True, help="OBJ da exportação simples (sem preenchimento)")
    parser.add_argument("--preenchido", required=True, help="OBJ da exportação preenchida")
    parser.add_argument("--pasta_saida", required=True)
    parser.add_argument("--receita", default="fpfh+trim")
    args = parser.parse_args()

    inicio = time.time()
    simples = ler_scan(args.simples)
    preenchido = ler_scan(args.preenchido)
    malha_simples = trimesh.Trimesh(simples["vertices"], simples["faces"], process=True)
    malha_preenchido = trimesh.Trimesh(preenchido["vertices"], preenchido["faces"], process=True)
    # process=True junta os vértices repetidos (costuras da textura): cada ponto conta uma vez.
    print(f"Scans lidos em {time.time() - inicio:.0f} s: simples {len(malha_simples.vertices)} pontos, "
          f"preenchido {len(malha_preenchido.vertices)} pontos")

    # Antes de encaixar: quão longe estão um do outro, tal como vêm do Artec
    d_antes = distancia_a_superficie(malha_simples.vertices, malha_preenchido.vertices, malha_preenchido.faces)
    antes = resumo_distancias(d_antes)
    print(f"\nAntes de encaixar (pontos do simples -> superfície do preenchido): "
          f"mediana {antes['mediana_mm']:.2f} mm, P95 {antes['p95_mm']:.1f} mm")

    # Fases 1 e 2: o preenchido (o que se mexe) para cima do simples (o alvo), como o scan para cima da TC
    inicio = time.time()
    r = correr(
        args.receita, malha_preenchido.vertices, malha_simples.vertices,
        normais_vertices_tc=malha_simples.vertex_normals,
        normais_vertices_scan=malha_preenchido.vertex_normals,
    )
    matriz = r["matriz"]
    duracao = time.time() - inicio
    print(f"\nEncaixe ({args.receita}) em {duracao:.0f} s: grosseiro {100 * r['qualidade_grosseira']['fitness']:.1f} %, "
          f"final {100 * r['qualidade_final']['fitness']:.1f} %, ICP parou por {r['info_fino'].get('motivo_paragem')}")
    print(f"O preenchido estava deslocado {np.linalg.norm(matriz[:3, 3]):.1f} mm "
          f"(x {matriz[0, 3]:.1f}, y {matriz[1, 3]:.1f}, z {matriz[2, 3]:.1f}) e rodado {angulo_graus(matriz):.2f} graus")

    # Fase 3: conferir. Cada ponto do simples devia estar em cima da superfície do preenchido encaixado
    encaixado = aplicar(matriz, malha_preenchido.vertices)
    d = distancia_a_superficie(malha_simples.vertices, encaixado, malha_preenchido.faces)
    depois = resumo_distancias(d)
    print(f"\nDepois de encaixar (pontos do simples -> superfície do preenchido):")
    print(f"  mediana {depois['mediana_mm']:.3f} mm | P95 {depois['p95_mm']:.2f} mm | máximo {depois['hausdorff_mm']:.1f} mm")
    print(f"  <= 0,5 mm {100 * (d <= 0.5).mean():.1f} % | <= 1 mm {100 * (d <= 1).mean():.1f} % | "
          f"<= 2 mm {100 * depois['fracao_ate_2mm']:.1f} %")

    saida = Path(args.pasta_saida)
    saida.mkdir(parents=True, exist_ok=True)
    caminho = saida / f"encaixe_preenchido_simples_{args.receita.replace('+', '_')}.json"
    caminho.write_text(json.dumps({
        "receita": args.receita,
        "simples": args.simples,
        "preenchido": args.preenchido,
        "matriz_preenchido_para_simples": matriz.tolist(),
        "deslocamento_mm": float(np.linalg.norm(matriz[:3, 3])),
        "rotacao_graus": angulo_graus(matriz),
        "antes": antes,
        "depois": {**depois, "ate_0_5mm_pct": float(100 * (d <= 0.5).mean()), "ate_1mm_pct": float(100 * (d <= 1).mean())},
        "duracao_s": duracao,
    }, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nGravado: {caminho}")


if __name__ == "__main__":
    main()
