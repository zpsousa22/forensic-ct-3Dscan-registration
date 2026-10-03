"""
leitura da tc a partir da pasta dicom (ex: cd do hospital)

cada ficheiro dicom = um corte. o mesmo exame tem varias series misturadas
na mesma pasta (topograma, filtro suave, filtro osso, reformatacoes,
screen saves...) e separam-se pelo SeriesInstanceUID do cabecalho

o dicomdir nao e usado, percorre-se a pasta toda e le-se cada ficheiro
primeiro so os cabecalhos (rapido), pixels so da serie escolhida
nunca se copiam dados do doente (nome, id...) para lado nenhum
"""

from pathlib import Path
import numpy as np
from pipeline.errors import EspacamentoNaoUniforme, SerieInconsistente
import pydicom
from pydicom.errors import InvalidDicomError
# pydicom = a biblioteca que sabe ler ficheiros DICOM.

from pipeline.errors import FicheiroEmFalta


def listar_series(pasta):
    """Percorre a pasta da TC, lê só os cabeçalhos e agrupa os ficheiros por série."""
    pasta = Path(pasta)
    if not pasta.is_dir():
        raise FicheiroEmFalta(f"A pasta da TC não existe: {pasta}")

    series = {}
    # Dicionário: código da série -> informação dessa série.

    for caminho in pasta.rglob("*"):
        # rglob("*") = todos os ficheiros desta pasta E das subpastas, a qualquer
        # profundidade. Num CD do hospital as imagens estão escondidas em
        # subpastas tipo A\B\C, por isso não basta olhar para o primeiro nível.

        if not caminho.is_file():
            continue
        # Pastas não interessam, só ficheiros.

        try:
            ds = pydicom.dcmread(caminho, stop_before_pixels=True)
        except (InvalidDicomError, OSError):
            continue
        # Tenta ler como DICOM. stop_before_pixels=True = lê só o cabeçalho,
        # pára antes da imagem. É isto que torna a função rápida.
        # Se o ficheiro não for DICOM (o .exe do visualizador, o .INF, o Java),
        # o pydicom dá erro e nós simplesmente passamos ao próximo.
        # "try/except" = "tenta isto; se der este erro, faz aquilo em vez de rebentar".

        uid = ds.get("SeriesInstanceUID")
        if uid is None:
            continue
        # O código da série. O DICOMDIR (o índice do CD) é DICOM mas não tem
        # série, por isso cai aqui e é ignorado — não confiamos nele.

        if uid not in series:
            series[uid] = {
                "descricao": str(ds.get("SeriesDescription", "")),
                "modalidade": str(ds.get("Modality", "")),
                "kernel": str(ds.get("ConvolutionKernel", "")),
                "espessura": ds.get("SliceThickness"),
                "tipo": list(ds.get("ImageType", [])),
                "ficheiros": [],
            }
        # Primeira vez que vemos esta série: guarda a informação dela.
        # .get("Nome", "") = vai buscar esse campo ao cabeçalho; se não existir,
        # usa "" em vez de rebentar.
        #   descricao  = o nome que o técnico deu (ex: "Corpo 1.0 suave")
        #   modalidade = CT, MR, etc.
        #   kernel     = o filtro de reconstrução (suave ou duro)
        #   espessura  = espessura nominal do corte, em mm
        #   tipo       = ex: ORIGINAL/PRIMARY/AXIAL, ou LOCALIZER (o topograma)
        # Repara: NÃO guardamos nome nem dados do doente.

        series[uid]["ficheiros"].append(caminho)
        # Junta este ficheiro à lista da sua série.

    return series   

def posicoes_dos_cortes(ficheiros):
    """Lê a posição de cada corte e põe os ficheiros por ordem ao longo da pilha."""
    posicoes = []
    orientacao = None
    for caminho in ficheiros:
        ds = pydicom.dcmread(caminho, stop_before_pixels=True)
        posicoes.append([float(x) for x in ds.ImagePositionPatient])
        # O canto do corte no espaço (x, y, z) em mm.
        if orientacao is None:
            orientacao = [float(x) for x in ds.ImageOrientationPatient]
        # Para onde apontam as linhas e as colunas da imagem. Basta ler do primeiro.

    posicoes = np.array(posicoes)
    direcao_linhas = np.array(orientacao[:3])
    direcao_colunas = np.array(orientacao[3:])
    normal = np.cross(direcao_linhas, direcao_colunas)
    # A "normal" é a direção perpendicular aos cortes, ou seja, a direção em que a
    # pilha avança. O produto vetorial (cross) de duas direções da imagem dá-a.
    # Numa TC normal é simplesmente o eixo z (cabeça-pés).

    distancia = posicoes @ normal
    # Projeta cada posição nessa direção: dá um número por corte,
    # "quantos mm este corte está ao longo da pilha".

    ordem = np.argsort(distancia)
    # argsort = a ordem que põe as distâncias de menor para maior.
    return distancia[ordem], [ficheiros[i] for i in ordem]


def espacamento_entre_cortes(ficheiros, tolerancia_mm=0.01):
    """Calcula a distância real entre cortes, a partir das posições (nunca da espessura)."""
    #NUNCA usar o SliceThickness como distância entre cortes. A espessura é
    #a largura de cada fatia; a distância é de quanto em quanto foram tiradas.
    #Em reconstruções sobrepostas são diferentes.
    distancia, ordenados = posicoes_dos_cortes(ficheiros)
    passos = np.diff(distancia)
    # diff = diferença entre cada valor e o seguinte. São os passos entre cortes.

    if (passos <= 0).any():
        raise EspacamentoNaoUniforme("Há cortes na mesma posição (duplicados?)")

    mediana = np.median(passos)
    if np.abs(passos - mediana).max() > tolerancia_mm:
        raise EspacamentoNaoUniforme(
            f"Distância entre cortes não é constante: varia entre "
            f"{passos.min():.3f} e {passos.max():.3f} mm"
        )
    # Todos os passos têm de ser iguais (com 0,01 mm de folga para arredondamentos).

    return {
        "espacamento_mm": mediana,
        "n_cortes": len(ordenados),
        "comprimento_mm": distancia[-1] - distancia[0],
        "min_mm": passos.min(),
        "max_mm": passos.max(),
        "ficheiros_ordenados": ordenados,
    }


def ler_volume(ficheiros):
    """Lê os pixels da série e monta o volume 3D em unidades Hounsfield (HU)."""
    info = espacamento_entre_cortes(ficheiros)
    ordenados = info["ficheiros_ordenados"]
    # Aproveita a função anterior: verifica o espaçamento E dá a ordem certa.

    primeiro = pydicom.dcmread(ordenados[0])
    linhas, colunas = int(primeiro.Rows), int(primeiro.Columns)
    pixel = [float(x) for x in primeiro.PixelSpacing]
    # Tamanho da imagem (ex: 512 x 512) e tamanho de cada pixel em mm (ex: 0.9 x 0.9).
    # Lidos do primeiro corte; os outros têm de ser iguais.

    volume = np.empty((len(ordenados), linhas, colunas), dtype=np.float32)
    # Reserva o bloco 3D de uma vez: (cortes, linhas, colunas).
    # float32 = números com casas decimais, 4 bytes cada.

    for i, caminho in enumerate(ordenados):
        ds = pydicom.dcmread(caminho)
        # Desta vez SEM stop_before_pixels: lê a imagem também.

        if (int(ds.Rows), int(ds.Columns)) != (linhas, colunas) or [float(x) for x in ds.PixelSpacing] != pixel:
            raise SerieInconsistente(f"O corte {caminho} tem tamanho ou pixel diferente dos outros")

        declive = float(ds.get("RescaleSlope", 1))
        intercecao = float(ds.get("RescaleIntercept", 0))
        volume[i] = ds.pixel_array * declive + intercecao
        # pixel_array = a imagem do corte (512 x 512 valores crus).
        # Converte para HU e põe na posição i da pilha.
        # O declive e a interceção leem-se em CADA corte, porque podem variar.

    return {
        "hu": volume,
        "espacamento_mm": (info["espacamento_mm"], pixel[0], pixel[1]),
        # (entre cortes, entre linhas, entre colunas) — pela mesma ordem do volume.
        "origem_mm": [float(x) for x in primeiro.ImagePositionPatient],
        # Onde fica no espaço o canto do primeiro corte.
        "orientacao": [float(x) for x in primeiro.ImageOrientationPatient],
        "frame_of_reference": str(primeiro.get("FrameOfReferenceUID", "")),
        # Código do "sistema de coordenadas" do exame. Séries da mesma
        # aquisição partilham-no — útil mais tarde.
    }