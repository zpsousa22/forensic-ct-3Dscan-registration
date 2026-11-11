r"""
figura da seccao 3.4.3 (isolamento do corpo), feita com as funcoes do pipeline da app.
teste para a tese, nao e usado pela app.

mostra o mesmo corte axial da serie de superficie, lado a lado:
  (a) corte original, com o contorno a -500 hu: pele, mas tambem mesa, saco e pulmoes;
  (b) mascara acima do limiar depois da abertura morfologica: a branco o que fica,
      a vermelho o que a abertura apagou (mesa, saco, tubos);
  (c) o mesmo corte depois do isolar_corpo (pulmoes cheios, exterior a -1000 hu),
      com o contorno a -500 hu, que passa a ser so a pele.

uso: python -m experiments.figura_isolamento --ct "C:\...\assets\CASO2_10\CT\caso10_CT_02-11-2026" [--corte N1 N2 ...]
grava em assets\<caso>\experiments\figura_isolamento_corteN.pdf e .png
"""
import argparse
from pathlib import Path

import numpy as np
import matplotlib.pyplot as plt
from matplotlib.colors import ListedColormap
from scipy import ndimage

from pipeline.ct_io import listar_series, resumo_series, escolher_serie_superficie, ler_volume
from pipeline.surface import isolar_corpo, _disco
from pipeline.align import LIMIAR_HU

RAIO_MM = 3.0          # o mesmo valor por omissão do isolar_corpo
FRACAO_PEITO = 0.75    # por omissão, um corte a 75 % do comprimento (pés -> cabeça), ao nível do peito
MARGEM_PX = 12         # margem à volta do corpo e da mesa no recorte da figura


def desenhar(original, limpo, dy, dx, k, pasta_saida):
    """Figura de um corte: original, máscara depois da abertura, corte limpo."""
    raio_px = max(1, int(round(RAIO_MM / min(dy, dx))))
    mascara = original > LIMIAR_HU
    aberta = ndimage.binary_opening(mascara, structure=_disco(raio_px))
    removido = mascara & ~aberta
    # A abertura da app é feita corte a corte, com este disco: repetir só neste corte
    # dá o mesmo resultado que dentro do isolar_corpo.

    linhas = np.where(mascara.any(axis=1))[0]
    colunas = np.where(mascara.any(axis=0))[0]
    r0, r1 = max(linhas[0] - MARGEM_PX, 0), min(linhas[-1] + MARGEM_PX, mascara.shape[0] - 1)
    c0, c1 = max(colunas[0] - MARGEM_PX, 0), min(colunas[-1] + MARGEM_PX, mascara.shape[1] - 1)
    cortar = lambda img: img[r0:r1 + 1, c0:c1 + 1]
    # Recorte: só a zona com corpo, mesa e saco (o resto do campo é ar)

    janela = dict(cmap="gray", vmin=-1000, vmax=400, interpolation="nearest", aspect=dy / dx)
    fig, eixos = plt.subplots(1, 3, figsize=(12, 4.4))

    eixos[0].imshow(cortar(original), **janela)
    eixos[0].contour(cortar(original), levels=[LIMIAR_HU], colors="tab:orange", linewidths=0.6)
    eixos[0].set_title("(a) Corte original")

    camadas = np.zeros(mascara.shape, np.uint8)
    camadas[aberta] = 1
    camadas[removido] = 2
    # 0 = abaixo do limiar, 1 = fica depois da abertura, 2 = apagado pela abertura
    eixos[1].imshow(cortar(camadas), cmap=ListedColormap(["black", "white", "tab:red"]),
                    vmin=0, vmax=2, interpolation="nearest", aspect=dy / dx)
    eixos[1].set_title("(b) Máscara após a abertura")

    eixos[2].imshow(cortar(limpo), **janela)
    eixos[2].contour(cortar(limpo), levels=[LIMIAR_HU], colors="tab:orange", linewidths=0.6)
    eixos[2].set_title("(c) Corte limpo")

    for e in eixos:
        e.set_axis_off()
    fig.tight_layout()
    base = pasta_saida / f"figura_isolamento_corte{k}"
    for ext in (".pdf", ".png"):
        fig.savefig(base.with_suffix(ext), dpi=300, bbox_inches="tight")
    plt.close(fig)
    print(f"Corte {k}: figura gravada em {base}.pdf e .png")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ct", required=True, help="pasta DICOM da TC do caso")
    ap.add_argument("--corte", type=int, nargs="+",
                    help="n.º de um ou mais cortes (0 = o mais baixo); por omissão, um ao nível do peito")
    args = ap.parse_args()

    pasta_ct = Path(args.ct)
    pasta_caso = pasta_ct.parents[1]
    # assets\CASO2_10\CT\caso10_CT_... -> assets\CASO2_10 (o que deriva do caso fica no caso)
    pasta_saida = pasta_caso / "experiments"
    pasta_saida.mkdir(parents=True, exist_ok=True)

    uid, aviso = escolher_serie_superficie(resumo_series(pasta_ct))
    if uid is None:
        raise SystemExit(aviso)
    ficheiros = listar_series(pasta_ct)[uid]["ficheiros"]
    print(f"Série de superfície: {len(ficheiros)} cortes. A ler o volume...")
    volume = ler_volume(ficheiros)
    # A mesma série que a app escolhe, lida pela mesma função

    n_cortes = volume["hu"].shape[0]
    cortes = args.corte or [int(round(FRACAO_PEITO * (n_cortes - 1)))]
    for k in cortes:
        if not 0 <= k < n_cortes:
            raise SystemExit(f"O corte {k} não existe: tem de estar entre 0 e {n_cortes - 1}.")
    originais = {k: volume["hu"][k].copy() for k in cortes}
    _, dy, dx = volume["espacamento_mm"]

    print("A isolar o corpo (volume inteiro, uma só vez)...")
    isolado, _ = isolar_corpo(volume, limiar_hu=LIMIAR_HU, raio_mm=RAIO_MM)
    limpos = {k: isolado["hu"][k].copy() for k in cortes}
    del isolado, volume
    # O volume inteiro passa pelo isolar_corpo da app (maior peça em 3D, pulmões cheios)

    for k in cortes:
        desenhar(originais[k], limpos[k], dy, dx, k, pasta_saida)


if __name__ == "__main__":
    main()
