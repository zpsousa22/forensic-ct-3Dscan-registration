r"""
diagnostico: em quantas pecas 3d fica a tc depois da borracha do isolar_corpo,
e onde comeca/acaba cada uma. serve para perceber porque o corpo foi cortado.

uso:  python -m experiments.inspect_pieces --ct "C:\IML\TC TESTE DEMO"
"""
import argparse

import numpy as np
from scipy import ndimage

from pipeline.ct_io import listar_series, ler_volume
from pipeline.surface import _disco


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--ct", required=True)
    parser.add_argument("--serie", default="Corpo Inteiro PM")
    parser.add_argument("--limiar", type=float, default=-500)
    args = parser.parse_args()

    series = listar_series(args.ct)
    serie = [s for s in series.values() if s["descricao"] == args.serie][0]
    volume = ler_volume(serie["ficheiros"])
    hu = volume["hu"]
    dz = volume["espacamento_mm"][0]

    mascara = hu > args.limiar
    disco = _disco(3)
    grossa = np.empty_like(mascara)
    for k in range(mascara.shape[0]):
        grossa[k] = ndimage.binary_opening(mascara[k], structure=disco)
    # Igual aos passos 1 e 2 do isolar_corpo.

    rotulos, n = ndimage.label(grossa)
    tamanhos = np.bincount(rotulos.ravel())
    tamanhos[0] = 0
    print(f"{n} peças depois da borracha")
    for r in np.argsort(tamanhos)[::-1][:6]:
        if tamanhos[r] == 0:
            break
        cortes = np.where((rotulos == r).any(axis=(1, 2)))[0]
        print(f"  peça {r}: {tamanhos[r]:,} cubinhos | cortes {cortes.min()}-{cortes.max()} "
              f"({(cortes.max() - cortes.min()) * dz:.0f} mm)")
    # As 6 maiores peças: tamanho e onde começam/acabam ao longo do corpo.

    por_corte = mascara.sum(axis=(1, 2))
    vazios = np.where(por_corte == 0)[0]
    print(f"Cortes sem nada acima de {args.limiar:.0f} HU: {len(vazios)} {vazios[:20]}")
    # Um corte vazio a meio do corpo partia-o em dois.


if __name__ == "__main__":
    main()