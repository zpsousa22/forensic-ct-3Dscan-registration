r"""
mostra a versao do software do tomografo gravada nos cabecalhos dicom de uma pasta de tc.
so teste: nao entra na app nem na bd. le so os cabecalhos (sem imagem) e nao mostra nenhum dado do doente.

campos mostrados: Manufacturer (0008,0070), ManufacturerModelName (0008,1090), SoftwareVersions (0018,1020).

uso:
  python -m experiments.dicom_software_version --ct <pasta da tc>
"""
import argparse
from collections import Counter
from pathlib import Path

import pydicom

CAMPOS = ("Manufacturer", "ManufacturerModelName", "SoftwareVersions")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--ct", required=True, help="pasta da TC (com as subpastas)")
    parser.add_argument("--max_ficheiros", type=int, default=300, help="quantos ficheiros DICOM ler no máximo")
    args = parser.parse_args()

    contagem = Counter()
    lidos = 0
    for caminho in sorted(Path(args.ct).rglob("*")):
        if not caminho.is_file():
            continue
        try:
            ds = pydicom.dcmread(caminho, stop_before_pixels=True, specific_tags=list(CAMPOS))
        except Exception:
            continue  # não é DICOM (DICOMDIR, visualizador, etc.)
        valores = []
        for campo in CAMPOS:
            v = ds.get(campo, "")
            if isinstance(v, pydicom.multival.MultiValue):
                v = " / ".join(str(x) for x in v)
            valores.append(str(v).strip() or "(vazio)")
        contagem[tuple(valores)] += 1
        lidos += 1
        if lidos >= args.max_ficheiros:
            break

    print(f"Ficheiros DICOM lidos: {lidos}")
    for (fabricante, modelo, software), n in contagem.most_common():
        print(f"  {n:4d} ficheiros | Fabricante: {fabricante} | Modelo: {modelo} | Software: {software}")


if __name__ == "__main__":
    main()
