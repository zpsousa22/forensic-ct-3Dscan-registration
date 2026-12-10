"""
Superfície da TC: transforma o volume (números HU) numa malha de triângulos (a pele).

Usa marching cubes no limiar escolhido (tipicamente -500 HU, entre o ar e a pele). Os vértices saem em mm,
no referencial do doente (LPS), o mesmo do DICOM, por isso a pele fica sobreposta à TC em qualquer visualizador.
"""
import numpy as np
from scipy import ndimage
from skimage.measure import marching_cubes


# Extrai a superfície onde o volume atravessa o limiar. Devolve (vértices, faces, n_removidas).
# excluir: volume de Verdadeiro/Falso (ex.: zona sem medição). Os triângulos com algum canto lá dentro
# são removidos, porque são paredes falsas e não pele.
def extrair_pele(volume, limiar_hu=-500, passo=1, excluir=None):
    hu = volume["hu"]
    dz, dy, dx = volume["espacamento_mm"]

    vertices, faces, _, _ = marching_cubes(hu, level=limiar_hu, spacing=(dz, dy, dx), step_size=passo)

    n_removidas = 0
    if excluir is not None:
        # Posição de cada vértice (mm) -> índice do voxel; uma face é má se algum dos 3 cantos for proibido.
        # Os vértices que ficam sem face saem e as faces são renumeradas.
        indices = np.rint(vertices / (dz, dy, dx)).astype(int)
        indices = np.clip(indices, 0, np.array(hu.shape) - 1)
        canto_mau = excluir[indices[:, 0], indices[:, 1], indices[:, 2]]
        face_ma = canto_mau[faces].any(axis=1)
        n_removidas = int(face_ma.sum())
        faces = faces[~face_ma]
        usados = np.unique(faces)
        nova_posicao = np.full(len(vertices), -1)
        nova_posicao[usados] = np.arange(len(usados))
        vertices = vertices[usados]
        faces = nova_posicao[faces]

    orientacao = np.array(volume["orientacao"])
    dir_linhas = orientacao[:3]
    dir_colunas = orientacao[3:]
    normal = np.cross(dir_linhas, dir_colunas)
    origem = np.array(volume["origem_mm"])

    lps = (origem
           + vertices[:, 2:3] * dir_linhas
           + vertices[:, 1:2] * dir_colunas
           + vertices[:, 0:1] * normal)

    return lps, faces, n_removidas


# Disco de Verdadeiro/Falso com este raio, usado como "borracha" na abertura morfológica.
def _disco(raio_px):
    y, x = np.ogrid[-raio_px:raio_px + 1, -raio_px:raio_px + 1]
    return x**2 + y**2 <= raio_px**2


# Remove o que é fino (mesa, saco) e fica só com o corpo. Tudo o resto passa a -1000 HU (ar).
# 1. máscara: tudo acima do limiar
# 2. abertura morfológica por corte: apaga o que for mais fino que ~2 x raio
# 3. maior peça em 3D = o corpo
# 4. devolve ao corpo a borda que a abertura comeu, só onde havia tecido
# 5. enche os buracos interiores (pulmões, gás) para não haver superfícies por dentro
def isolar_corpo(volume, limiar_hu=-500, raio_mm=3.0):
    hu = volume["hu"]
    _, dy, dx = volume["espacamento_mm"]
    raio_px = max(1, int(round(raio_mm / min(dy, dx))))
    disco = _disco(raio_px)

    mascara = hu > limiar_hu

    grossa = np.empty_like(mascara)
    for k in range(mascara.shape[0]):
        grossa[k] = ndimage.binary_opening(mascara[k], structure=disco)

    rotulos, n_pecas = ndimage.label(grossa)
    if n_pecas == 0:
        raise ValueError("Não sobrou nada depois de remover as estruturas finas.")
    tamanhos = np.bincount(rotulos.ravel())
    tamanhos[0] = 0
    corpo = rotulos == tamanhos.argmax()
    del rotulos, grossa  # liberta memória (os rótulos ocupam ~2 GB)

    for k in range(corpo.shape[0]):
        corpo[k] = ndimage.binary_dilation(corpo[k], structure=disco) & mascara[k]

    cheio = np.empty_like(corpo)
    for k in range(corpo.shape[0]):
        cheio[k] = ndimage.binary_fill_holes(corpo[k])
    buracos = cheio & ~corpo
    del cheio

    corpo = ndimage.binary_dilation(corpo)
    hu_limpo = np.where(corpo, hu, np.float32(-1000))
    # nos buracos põe 0 HU (tecido): sem fronteira lá dentro, não há superfície interna
    hu_limpo[buracos] = 0

    removidos = int(mascara.sum() - (corpo & mascara).sum())
    # devolve um volume novo; o original fica intacto
    novo = dict(volume)
    novo["hu"] = hu_limpo
    return novo, {"raio_px": raio_px, "cubinhos_removidos": removidos}


# Verifica se a TC cortou o corpo: de lado (campo de visão) ou nas pontas.
# De lado: há corpo encostado a zonas sem medição. Abaixo de -1100 HU não existe nada físico (o ar é ~-1000),
# por isso é enchimento do fabricante. As bordas da imagem também contam como "sem medição".
# Limitação: fabricantes que enchem com -1024 (= ar) só são apanhados pela borda.
# Nas pontas: o primeiro ou o último corte ainda têm corpo.
def detetar_truncatura(volume, limiar_hu=-500, valor_fora=-1100, margem_px=2):
    hu = volume["hu"]
    corpo = hu > limiar_hu
    fora = hu < valor_fora
    # as bordas de cada imagem também contam como "sem medição"
    fora[:, 0, :] = True
    fora[:, -1, :] = True
    fora[:, :, 0] = True
    fora[:, :, -1] = True

    estrutura = np.zeros((1, 3, 3), bool)
    estrutura[0] = True
    # alarga a zona "sem medição" (só dentro de cada corte, não entre cortes)
    perto_fora = ndimage.binary_dilation(fora, structure=estrutura, iterations=margem_px)

    tocam = corpo & perto_fora
    # cortes em que há corpo encostado ao "sem medição"
    cortes_laterais = tocam.any(axis=(1, 2))

    return {
        "cortes_cortados_lado": int(cortes_laterais.sum()),
        "fracao_cortes_lado": float(cortes_laterais.mean()),
        "cortado_no_inicio": bool(corpo[0].any()),
        "cortado_no_fim": bool(corpo[-1].any()),
        "zona_sem_medicao": perto_fora,
    }
