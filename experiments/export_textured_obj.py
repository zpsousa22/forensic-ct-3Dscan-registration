r"""
aplica a matriz do alinhamento ao obj original do artec e grava um obj alinhado
com textura: so mudam as posicoes (v) e normais (vn); vt, faces, mtl e png ficam iguais

uso:  python -m experiments.export_textured_obj --obj "C:\...\scan.obj" --matriz C:\...\scan_alinhado_pca_trim.txt --pasta_saida C:\...\obj_alinhado
"""
import argparse
import shutil
from pathlib import Path

import numpy as np


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--obj", required=True)
    parser.add_argument("--matriz", required=True)
    parser.add_argument("--pasta_saida", required=True)
    args = parser.parse_args()

    obj = Path(args.obj)
    pasta = Path(args.pasta_saida)
    saida = pasta / f"{obj.stem}_alinhado.obj"
    if saida.exists():
        raise SystemExit(f"Já existe {saida} - não sobrescrevo.")
    pasta.mkdir(parents=True, exist_ok=True)

    m = np.loadtxt(args.matriz)
    if m.shape != (4, 4):
        raise SystemExit(f"A matriz tem forma {m.shape}, esperava 4 x 4.")
    rot, trans = m[:3, :3], m[:3, 3]

    materiais = []
    n_v = 0
    with open(obj, encoding="utf-8", errors="replace") as fin, \
         open(saida, "w", encoding="utf-8") as fout:
        for linha in fin:
            if linha.startswith("v "):
                partes = linha.split()
                p = rot @ np.array(partes[1:4], dtype=float) + trans
                resto = " ".join(partes[4:])
                fout.write(f"v {p[0]:.6f} {p[1]:.6f} {p[2]:.6f} {resto}".rstrip() + "\n")
                n_v += 1
                # Posição: roda e desloca. O "resto" guarda cor por vértice, se houver.
            elif linha.startswith("vn "):
                partes = linha.split()
                n = rot @ np.array(partes[1:4], dtype=float)
                fout.write(f"vn {n[0]:.6f} {n[1]:.6f} {n[2]:.6f}\n")
                # Normal: só roda (uma direção não se desloca).
            else:
                if linha.startswith("mtllib "):
                    materiais.append(linha[7:].strip())
                fout.write(linha)
                # vt, f, usemtl, comentários: passam tal e qual.

    for nome_mtl in materiais:
        mtl = obj.parent / nome_mtl
        shutil.copy2(mtl, pasta / mtl.name)
        with open(mtl, encoding="utf-8", errors="replace") as f:
            for linha in f:
                if linha.strip().startswith("map_Kd"):
                    imagem = obj.parent / linha.strip()[6:].strip()
                    shutil.copy2(imagem, pasta / imagem.name)
                    print(f"Copiado: {imagem.name}")
    # Emparelha pelo conteúdo do MTL (map_Kd), nunca pelo nome dos ficheiros.

    print(f"{n_v:,} vértices movidos")
    print(f"Gravado: {saida}")


if __name__ == "__main__":
    main()