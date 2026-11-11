r"""
sensibilidade da pele da tc ao limiar: extrai a pele com varios limiares (mesma sequencia da app:
isolar_corpo -> detetar_truncatura -> marching cubes sem paredes falsas) e mede a distancia de cada
uma a pele de -500 hu. teste para a tese, nao e usado pela app.
uso: python -m experiments.threshold_sensitivity --ct "C:\...\assets\CASO2_10\CT\caso10_CT_02-11-2026"
os casos escrevem todos no mesmo ficheiro: assets\resultados\sensibilidade_limiar.csv (coluna caso)
"""
import argparse
import csv
from pathlib import Path

import numpy as np
import trimesh

from pipeline.ct_io import listar_series, resumo_series, escolher_serie_superficie, ler_volume
from pipeline.surface import isolar_corpo, detetar_truncatura, extrair_pele
from pipeline.distances import distancia_a_superficie

REFERENCIA_HU = -500


def pele(volume, limiar):
    """A pele com este limiar, pela mesma sequência da app. Devolve (vértices LPS, faces, volume isolado)."""
    isolado, _ = isolar_corpo(volume, limiar_hu=limiar)
    trunc = detetar_truncatura(isolado, limiar_hu=limiar)
    vertices, faces, _ = extrair_pele(isolado, limiar_hu=limiar, passo=1, excluir=trunc["zona_sem_medicao"])
    return vertices, faces, isolado


def dentro(pontos_lps, isolado, limiar):
    """Verdadeiro nos pontos que caem dentro do corpo (HU acima do limiar) no volume isolado."""
    origem = np.array(isolado["origem_mm"])
    orient = np.array(isolado["orientacao"])
    linhas, colunas = orient[:3], orient[3:]
    normal = np.cross(linhas, colunas)
    dz, dy, dx = isolado["espacamento_mm"]
    v = pontos_lps - origem
    # Caminho inverso do extrair_pele: de mm no referencial do doente para "cubinho nº".
    idx = np.rint(np.stack([v @ normal / dz, v @ colunas / dy, v @ linhas / dx], axis=1)).astype(int)
    idx = np.clip(idx, 0, np.array(isolado["hu"].shape) - 1)
    return isolado["hu"][idx[:, 0], idx[:, 1], idx[:, 2]] > limiar


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ct", required=True, help="pasta DICOM da TC do caso")
    ap.add_argument("--limiares", type=int, nargs="+", default=[-700, -600, -400, -300])
    ap.add_argument("--amostra", type=int, default=300_000, help="n.º de pontos medidos por limiar")
    ap.add_argument("--guardar-stl", action="store_true",
                    help="grava cada pele em assets\\<caso>\\experiments (para ver no Slicer; ~250 MB cada, apagar depois)")
    args = ap.parse_args()

    pasta_ct = Path(args.ct)
    pasta_caso = pasta_ct.parents[1]
    # assets\CASO2_10\CT\caso10_CT_... -> assets\CASO2_10; os dois casos escrevem no mesmo ficheiro
    saida = pasta_ct.parents[2] / "resultados" / "sensibilidade_limiar.csv"
    saida.parent.mkdir(parents=True, exist_ok=True)

    uid, aviso = escolher_serie_superficie(resumo_series(pasta_ct))
    if uid is None:
        raise SystemExit(aviso)
    ficheiros = listar_series(pasta_ct)[uid]["ficheiros"]
    print(f"Série de superfície: {len(ficheiros)} cortes. A ler o volume...")
    volume = ler_volume(ficheiros)

    print(f"Pele de referência ({REFERENCIA_HU} HU)...")
    v_ref, f_ref, iso_ref = pele(volume, REFERENCIA_HU)
    pasta_stl = pasta_caso / "experiments"
    if args.guardar_stl:
        pasta_stl.mkdir(parents=True, exist_ok=True)
        trimesh.Trimesh(v_ref, f_ref, process=False).export(pasta_stl / f"sensibilidade_pele_{REFERENCIA_HU}HU.stl")
    rng = np.random.default_rng(1)

    linhas_csv = []
    for limiar in args.limiares:
        print(f"Pele a {limiar} HU...")
        v, f, _ = pele(volume, limiar)
        if args.guardar_stl:
            trimesh.Trimesh(v, f, process=False).export(pasta_stl / f"sensibilidade_pele_{limiar}HU.stl")
            # Os STL ficam dentro da pasta do caso (regra: o que deriva de um caso fica no caso).
        escolhidos = v[rng.choice(len(v), size=min(args.amostra, len(v)), replace=False)]
        d = distancia_a_superficie(escolhidos, v_ref, f_ref)
        # Sinal: negativo = esta pele fica por dentro da de -500; positivo = por fora.
        sinal = np.where(dentro(escolhidos, iso_ref, REFERENCIA_HU), -1.0, 1.0)
        ds = d * sinal
        linha = {
            "caso": pasta_caso.name,
            "limiar_hu": limiar,
            "mediana_com_sinal_mm": round(float(np.median(ds)), 3),
            "mediana_mm": round(float(np.median(d)), 3),
            "p95_mm": round(float(np.percentile(d, 95)), 3),
            "ate_0_5mm_pct": round(100 * float((d <= 0.5).mean()), 1),
            "pontos": len(escolhidos),
        }
        linhas_csv.append(linha)
        print(linha)
        del v, f

    if args.guardar_stl:
        print(f"Peles gravadas em: {pasta_stl} (o CSV não é alterado nesta corrida)")
        return
    novo = not saida.exists()
    with open(saida, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(linhas_csv[0]))
        if novo:
            w.writeheader()
        w.writerows(linhas_csv)
    print(f"Acrescentado a: {saida}")


if __name__ == "__main__":
    main()
