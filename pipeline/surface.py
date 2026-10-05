"""
superficie da tc - transforma o volume (numeros hu) numa malha de triangulos (a pele)

usa marching cubes no limiar escolhido (tipicamente -500 hu, entre ar e pele).
os vertices saem em mm, no referencial do doente (lps), o mesmo do dicom -
por isso a pele fica sobreposta a tc em qualquer visualizador.

ainda nao remove a mesa nem trata os buracos das pontas (proximos passos)
"""
import numpy as np
from scipy import ndimage # bliblioteca de filtros, morfologia, etc
from skimage.measure import marching_cubes
# skimage = scikit-image, uma das bibliotecas que instalaste na Fase 0.


def extrair_pele(volume, limiar_hu=-500, passo=2):
    """Extrai a superfície onde o volume atravessa o limiar. Devolve (vértices, faces)."""
    hu = volume["hu"]
    dz, dy, dx = volume["espacamento_mm"]

    vertices, faces, _, _ = marching_cubes(hu, level=limiar_hu, spacing=(dz, dy, dx), step_size=passo)
    # level   = o limiar (a fronteira que procuramos)
    # spacing = o tamanho real de cada cubinho, para os vértices saírem em mm
    # step_size = de quantos em quantos cubinhos anda (2 = mais leve, menos detalhe)
    # Devolve 4 coisas; só usamos as 2 primeiras (os _ deitam fora as outras).
    # Os vértices vêm na ordem do bloco: (ao longo dos cortes, das linhas, das colunas), em mm.

    orientacao = np.array(volume["orientacao"])
    dir_linhas = orientacao[:3]
    dir_colunas = orientacao[3:]
    normal = np.cross(dir_linhas, dir_colunas)
    origem = np.array(volume["origem_mm"])
    # As direções da imagem e o canto do primeiro corte - tudo vem do DICOM.

    lps = (origem
           + vertices[:, 2:3] * dir_linhas
           + vertices[:, 1:2] * dir_colunas
           + vertices[:, 0:1] * normal)
    # Converte cada vértice para coordenadas do doente:
    # parte do canto do primeiro corte e anda X mm na direção das linhas,
    # Y mm na direção das colunas e Z mm ao longo da pilha.
    # (Testei: com esta conversão, os triângulos ficam virados para fora.)

    return lps, faces

def mapa_presenca(volume, limiar_hu=-500):
    """Para cada pixel (linha, coluna): em que fração dos cortes está acima do limiar.

    A mesa é rígida e comprida, por isso está presente em ~100% dos cortes.
    O corpo muda de forma da cabeça aos pés, por isso cada pixel do corpo
    só está presente numa parte dos cortes.
    """
    acima = volume["hu"] > limiar_hu
    # Bloco de Verdadeiro/Falso, do tamanho da TC: "este cubinho está acima do limiar?"
    return acima.mean(axis=0)
    # Média ao longo dos cortes (axis=0). Verdadeiro conta como 1 e Falso como 0,
    # por isso a média é a fração de cortes em que o pixel está "aceso".
    # Resultado: uma imagem de 512 x 512 com valores entre 0 e 1.

def _disco(raio_px):
    """Um disco de Verdadeiro/Falso com este raio (a 'borracha')."""
    y, x = np.ogrid[-raio_px:raio_px + 1, -raio_px:raio_px + 1]
    return x**2 + y**2 <= raio_px**2
    # O _ no início do nome é convenção: "função auxiliar, só para uso aqui dentro".


def isolar_corpo(volume, limiar_hu=-500, raio_mm=3.0):
    """Remove o que é fino (mesa, saco) e fica só com o corpo.

    1. máscara: tudo acima do limiar
    2. abertura morfológica por corte: apaga o que for mais fino que ~2 x raio
    3. maior peça em 3D = o corpo
    4. devolve ao corpo a borda que a abertura comeu, só onde havia tecido
    5. enche os buracos interiores (pulmões, gás) para não haver superfícies por dentro
    Tudo o resto passa a -1000 HU (ar).
    """
    hu = volume["hu"]
    _, dy, dx = volume["espacamento_mm"]
    raio_px = max(1, int(round(raio_mm / min(dy, dx))))
    disco = _disco(raio_px)
    # Converte o raio de mm para pixels (com pixels de 0,977 mm, 3 mm = 3 px).

    mascara = hu > limiar_hu
    # 1) Tudo o que está acima do limiar: corpo, mesa, saco, tubo...

    grossa = np.empty_like(mascara)
    for k in range(mascara.shape[0]):
        grossa[k] = ndimage.binary_opening(mascara[k], structure=disco)
    # 2) A "borracha", corte a corte. binary_opening = encolher e depois voltar a
    # crescer com o disco: o que é mais fino que o disco desaparece no encolher
    # e já não volta.

    rotulos, n_pecas = ndimage.label(grossa)
    if n_pecas == 0:
        raise ValueError("Não sobrou nada depois de remover as estruturas finas.")
    tamanhos = np.bincount(rotulos.ravel())
    tamanhos[0] = 0
    corpo = rotulos == tamanhos.argmax()
    del rotulos, grossa
    # 3) label dá um número a cada peça separada em 3D (0 = fundo).
    # bincount conta quantos cubinhos tem cada peça; ficamos com a maior.
    # O del liberta memória (o rotulos ocupa ~2 GB).

    for k in range(corpo.shape[0]):
        corpo[k] = ndimage.binary_dilation(corpo[k], structure=disco) & mascara[k]
    # 4) Devolve a borda comida: cresce o disco outra vez, mas o "& mascara"
    # só deixa crescer para onde antes havia tecido. A pele volta ao sítio.

    cheio = np.empty_like(corpo)
    for k in range(corpo.shape[0]):
        cheio[k] = ndimage.binary_fill_holes(corpo[k])
    buracos = cheio & ~corpo
    del cheio
    # 5) Enche os buracos de cada corte (pulmões, traqueia, gás nos intestinos).
    # "cheio & ~corpo" = o que ficou pintado e antes não era corpo = só os buracos.

    corpo = ndimage.binary_dilation(corpo)
    hu_limpo = np.where(corpo, hu, np.float32(-1000))
    hu_limpo[buracos] = 0
    # Nos buracos põe 0 HU (tecido): sem fronteira lá dentro, sem superfície interna.

    removidos = int(mascara.sum() - (corpo & mascara).sum())
    novo = dict(volume)
    novo["hu"] = hu_limpo
    # Um volume novo; o original fica intacto.
    return novo, {"raio_px": raio_px, "cubinhos_removidos": removidos}