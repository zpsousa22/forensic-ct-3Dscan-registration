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


def extrair_pele(volume, limiar_hu=-500, passo=1, excluir=None):
    """Extrai a superfície onde o volume atravessa o limiar. Devolve (vértices, faces, n_removidas).

    excluir: volume de Verdadeiro/Falso (ex: zona sem medição). Os triângulos com
    algum canto lá dentro são removidos - são paredes falsas, não pele.
    """
    hu = volume["hu"]
    dz, dy, dx = volume["espacamento_mm"]

    vertices, faces, _, _ = marching_cubes(hu, level=limiar_hu, spacing=(dz, dy, dx), step_size=passo)

    n_removidas = 0                                                          # NOVO
    if excluir is not None:                                                  # NOVO
        indices = np.rint(vertices / (dz, dy, dx)).astype(int)               # NOVO
        indices = np.clip(indices, 0, np.array(hu.shape) - 1)                # NOVO
        canto_mau = excluir[indices[:, 0], indices[:, 1], indices[:, 2]]     # NOVO
        face_ma = canto_mau[faces].any(axis=1)                               # NOVO
        n_removidas = int(face_ma.sum())                                     # NOVO
        faces = faces[~face_ma]                                              # NOVO
        usados = np.unique(faces)                                            # NOVO
        nova_posicao = np.full(len(vertices), -1)                            # NOVO
        nova_posicao[usados] = np.arange(len(usados))                        # NOVO
        vertices = vertices[usados]                                          # NOVO
        faces = nova_posicao[faces]                                          # NOVO
    # 1) Converte a posição de cada vértice (em mm) de volta para "cubinho nº",
    #    dividindo pelo espaçamento e arredondando (rint). O clip evita sair do bloco.
    # 2) Pergunta à zona a excluir se esse cubinho é "proibido".
    # 3) Uma face é má se ALGUM dos seus 3 cantos for proibido. Sai.
    # 4) Os vértices que ficaram sem face são deitados fora, e os números das
    #    faces são renumerados para apontar para as novas posições.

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

def detetar_truncatura(volume, limiar_hu=-500, valor_fora=-1100, margem_px=2):
    """Verifica se a TC cortou o corpo: de lado (campo de visão) ou nas pontas.

    De lado: há corpo encostado a zonas sem medição. Abaixo de -1100 HU não
    existe nada físico (o ar é ~-1000), por isso é enchimento do fabricante.
    As bordas da imagem também contam como "sem medição".
    Limitação: fabricantes que enchem com -1024 (= ar) só são apanhados pela borda.
    Nas pontas: o primeiro ou o último corte ainda têm corpo.
    """
    hu = volume["hu"]
    corpo = hu > limiar_hu
    fora = hu < valor_fora
    fora[:, 0, :] = True
    fora[:, -1, :] = True
    fora[:, :, 0] = True
    fora[:, :, -1] = True
    # As 4 bordas de cada imagem também contam como "sem medição".

    estrutura = np.zeros((1, 3, 3), bool)
    estrutura[0] = True
    perto_fora = ndimage.binary_dilation(fora, structure=estrutura, iterations=margem_px)
    # Alarga a zona "sem medição" 2 pixels para dentro, em cada corte
    # (a estrutura 1x3x3 cresce só dentro do corte, não entre cortes).

    tocam = corpo & perto_fora
    cortes_laterais = tocam.any(axis=(1, 2))
    # Para cada corte: há algum pixel de corpo encostado ao "sem medição"?

    return {
        "cortes_cortados_lado": int(cortes_laterais.sum()),
        "fracao_cortes_lado": float(cortes_laterais.mean()),
        "cortado_no_inicio": bool(corpo[0].any()),
        "cortado_no_fim": bool(corpo[-1].any()),
        "zona_sem_medicao": perto_fora,    
    }

def remover_mesa_por_presenca(volume, limiar_hu=-500, presenca_min=0.95, margem_px=2):
    """Remove o que está no mesmo sítio em (quase) todos os cortes: a mesa.

    Só serve quando a mesa atravessa a TC toda (ex.: fantoma). No caso 1 não
    serve: lá o tampo só aparecia em ~65 % dos cortes.
    """
    mapa = mapa_presenca(volume, limiar_hu)
    mesa = mapa >= presenca_min
    mesa = ndimage.binary_fill_holes(mesa)
    mesa = ndimage.binary_dilation(mesa, structure=_disco(margem_px))
    # 1) "Carimbo" 2D da mesa: os píxeis acesos em >= 95 % dos cortes.
    # 2) fill_holes enche o trapézio por dentro -> o acolchoado lá dentro também sai.
    # 3) Alarga 2 px para apanhar a borda esbatida (volume parcial).

    hu = volume["hu"].copy()
    hu[:, mesa] = -1000
    # O mesmo carimbo em TODOS os cortes: passa a ar.
    novo = dict(volume)
    novo["hu"] = hu
    return novo, {"pixeis_mesa": int(mesa.sum())}


def encher_interior(volume, limiar_hu=-500):
    """Enche cada corte por dentro: uma casca oca passa a sólida.

    Sem isto, o marching cubes tira duas peles (fora e dentro) e o scanner só
    vê a de fora. Tem de vir DEPOIS de tirar a mesa: com a mesa lá, a folga
    entre as costas e o tampo ficava fechada e era enchida também.
    """
    hu = volume["hu"].copy()
    for k in range(hu.shape[0]):
        acima = hu[k] > limiar_hu
        buracos = ndimage.binary_fill_holes(acima) & ~acima
        hu[k][buracos] = 0
    # O que fica fechado dentro de um contorno passa a 0 HU (como tecido).
    novo = dict(volume)
    novo["hu"] = hu
    return novo

def manter_pecas_grandes(volume, limiar_hu=-500, fracao_min=0.05):
    """Fica só com as peças 3D grandes (o boneco) e apaga os grãos soltos (espuma, apoios).

    Tem de vir DEPOIS de encher_interior: com o boneco oco, a casca fina partia-se
    em muitas peças e esta regra apagava bocados do boneco.
    """
    mascara = volume["hu"] > limiar_hu
    rotulos, n_pecas = ndimage.label(mascara)
    tamanhos = np.bincount(rotulos.ravel())
    tamanhos[0] = 0
    grandes = np.where(tamanhos >= fracao_min * tamanhos.max())[0]
    # "Grande" = pelo menos 5 % da maior peça. Guarda mais do que uma peça,
    # caso um braço ou uma perna do boneco seja uma peça separada.

    apagar = mascara & ~np.isin(rotulos, grandes)
    del rotulos
    hu = volume["hu"].copy()
    hu[apagar] = -1000
    novo = dict(volume)
    novo["hu"] = hu
    return novo, {"n_pecas": int(n_pecas),
                  "guardadas": sorted(tamanhos[grandes].tolist(), reverse=True),
                  "cubinhos_apagados": int(apagar.sum())}