"""
Leitura da TC a partir da pasta DICOM (por exemplo, o CD do hospital).

Cada ficheiro DICOM é um corte. O mesmo exame tem várias séries misturadas na mesma pasta (topograma,
filtro suave, filtro de osso, reformatações...), separadas pelo SeriesInstanceUID do cabeçalho.
O DICOMDIR não é usado: percorre-se a pasta toda e leem-se primeiro só os cabeçalhos (rápido) e os
pixels apenas da série escolhida. Nunca se copiam dados do doente (nome, número...) para lado nenhum.
"""

from pathlib import Path
import numpy as np
from datetime import datetime
from pipeline.errors import EspacamentoNaoUniforme, SerieInconsistente, GantryInclinada, ErroAlinhamento
import pydicom
from pydicom.errors import InvalidDicomError

from pipeline.errors import FicheiroEmFalta


# Percorre a pasta da TC, lê só os cabeçalhos e agrupa os ficheiros por série.
def listar_series(pasta):
    pasta = Path(pasta)
    if not pasta.is_dir():
        raise FicheiroEmFalta(f"A pasta da TC não existe: {pasta}")

    # código da série -> informação dessa série
    series = {}

    # Num CD do hospital as imagens estão em subpastas (A\B\C...), por isso percorre-se tudo
    for caminho in pasta.rglob("*"):
        if not caminho.is_file():
            continue

        # Só o cabeçalho (stop_before_pixels), que é o que torna a função rápida.
        # Os ficheiros que não são DICOM (visualizador, .INF...) dão erro e são ignorados.
        try:
            ds = pydicom.dcmread(caminho, stop_before_pixels=True)
        except (InvalidDicomError, OSError):
            continue

        # O DICOMDIR (índice do CD) é DICOM mas não tem série, por isso cai aqui e é ignorado
        uid = ds.get("SeriesInstanceUID")
        if uid is None:
            continue

        if uid not in series:
            series[uid] = {
                "descricao": str(ds.get("SeriesDescription", "")),
                "modalidade": str(ds.get("Modality", "")),
                "kernel": str(ds.get("ConvolutionKernel", "")),
                "espessura": ds.get("SliceThickness"),
                "tipo": list(ds.get("ImageType", [])),
                "ficheiros": [],
                "exposicoes": [],
            }
        series[uid]["ficheiros"].append(caminho)
        # O mAs de cada corte (com modulação automática da corrente, muda de corte para corte)
        series[uid]["exposicoes"].append(ds.get("Exposure"))

    return series


# Lê a posição de cada corte e põe os ficheiros por ordem ao longo da pilha.
def posicoes_dos_cortes(ficheiros, tolerancia=1e-4):
    posicoes = []
    orientacao = None
    for caminho in ficheiros:
        ds = pydicom.dcmread(caminho, stop_before_pixels=True)
        posicoes.append([float(x) for x in ds.ImagePositionPatient])

        esta = np.array([float(x) for x in ds.ImageOrientationPatient])
        if orientacao is None:
            orientacao = esta
        elif np.abs(esta - orientacao).max() > tolerancia:
            raise SerieInconsistente(
                f"O corte {caminho} tem orientação diferente do primeiro corte"
            )

    posicoes = np.array(posicoes)
    normal = np.cross(orientacao[:3], orientacao[3:])
    distancia = posicoes @ normal
    ordem = np.argsort(distancia)
    return distancia[ordem], posicoes[ordem], normal, [ficheiros[i] for i in ordem]


# Calcula a distância real entre cortes, a partir das posições.
#
# NUNCA usar o SliceThickness como distância entre cortes. A espessura é
# a largura de cada fatia; a distância é de quanto em quanto foram tiradas.
# Em reconstruções sobrepostas são diferentes.
#
# Caso real (TC de teste, série "Corpo Inteiro PM"): SliceThickness = 1.25 mm,
# distância real = 1.0 mm. Usar a espessura esticava o corpo 25%
# (1,78 m -> 2,22 m) sem dar erro nenhum.
def espacamento_entre_cortes(ficheiros, tolerancia_mm=0.01, angulo_max_graus=0.5):
    distancia, posicoes, normal, ordenados = posicoes_dos_cortes(ficheiros)
    passos = np.diff(distancia)

    if (passos <= 0).any():
        raise EspacamentoNaoUniforme("Há cortes na mesma posição (duplicados?)")

    mediana = np.median(passos)
    if np.abs(passos - mediana).max() > tolerancia_mm:
        raise EspacamentoNaoUniforme(
            f"Distância entre cortes não é constante: varia entre "
            f"{passos.min():.3f} e {passos.max():.3f} mm"
        )

    direcao_pilha = posicoes[-1] - posicoes[0]
    direcao_pilha = direcao_pilha / np.linalg.norm(direcao_pilha)
    # Ângulo entre a direção em que a pilha avança (do primeiro corte ao último) e a normal dos cortes:
    # 0° se a pilha está direita. O min(..., 1.0) evita que arredondamentos façam o arccos dar erro.

    cosseno = abs(direcao_pilha @ normal)
    angulo = np.degrees(np.arccos(min(cosseno, 1.0)))

    if angulo > angulo_max_graus:
        raise GantryInclinada(
            f"A pilha de cortes avança inclinada {angulo:.2f} graus em relação "
            f"aos cortes (gantry inclinada?)"
        )

    return {
        "espacamento_mm": mediana,
        "n_cortes": len(ordenados),
        "comprimento_mm": distancia[-1] - distancia[0],
        "min_mm": passos.min(),
        "max_mm": passos.max(),
        "inclinacao_graus": angulo,
        "ficheiros_ordenados": ordenados,
    }


# Lê os pixels da série e monta o volume 3D em unidades Hounsfield (HU).
def ler_volume(ficheiros):
    info = espacamento_entre_cortes(ficheiros)
    ordenados = info["ficheiros_ordenados"]

    primeiro = pydicom.dcmread(ordenados[0])
    linhas, colunas = int(primeiro.Rows), int(primeiro.Columns)
    pixel = [float(x) for x in primeiro.PixelSpacing]
    # (tamanho da imagem e do pixel lidos do primeiro corte; os outros têm de ser iguais)

    volume = np.empty((len(ordenados), linhas, colunas), dtype=np.float32)

    for i, caminho in enumerate(ordenados):
        ds = pydicom.dcmread(caminho)

        if (int(ds.Rows), int(ds.Columns)) != (linhas, colunas) or [float(x) for x in ds.PixelSpacing] != pixel:
            raise SerieInconsistente(f"O corte {caminho} tem tamanho ou pixel diferente dos outros")

        declive = float(ds.get("RescaleSlope", 1))
        intercecao = float(ds.get("RescaleIntercept", 0))
        volume[i] = ds.pixel_array * declive + intercecao
        # Converte para HU; o declive e a interceção leem-se em cada corte porque podem variar

    return {
        "hu": volume,
        "espacamento_mm": (info["espacamento_mm"], pixel[0], pixel[1]),
        # (entre cortes, entre linhas, entre colunas), pela mesma ordem do volume
        "origem_mm": [float(x) for x in primeiro.ImagePositionPatient],
        # posição no espaço do canto do primeiro corte
        "orientacao": [float(x) for x in primeiro.ImageOrientationPatient],
        "frame_of_reference": str(primeiro.get("FrameOfReferenceUID", "")),
        # sistema de coordenadas do exame (partilhado pelas séries da mesma aquisição)
    }


# Converte um valor do DICOM num número; devolve None se não existir ou não for número.
def _numero(valor):
    try:
        return float(valor)
    except (TypeError, ValueError):
        return None


# Média dos valores que existem (ignora os vazios), com 2 casas; None se não houver nenhum.
def _media(valores):
    validos = [v for v in valores if v is not None]
    return round(sum(validos) / len(validos), 2) if validos else None


# Junta a data e a hora da aquisição num datetime (ou None se faltar).
# Usa AcquisitionDate/Time; se não houver, SeriesDate/Time; por fim StudyDate/Time.
def _data_hora(ds):
    data = ds.get("AcquisitionDate") or ds.get("SeriesDate") or ds.get("StudyDate")
    hora = ds.get("AcquisitionTime") or ds.get("SeriesTime") or ds.get("StudyTime")
    if not data or not hora:
        return None
    hora = str(hora).split(".")[0].ljust(6, "0")[:6]
    # a hora vem tipo "112355.123" ou "1123": fica só HHMMSS
    try:
        return datetime.strptime(f"{data}{hora}", "%Y%m%d%H%M%S")
    except ValueError:
        return None


# Parâmetros técnicos de cada série da pasta, para guardar na BD (tabela ct_series).
# Lê só cabeçalhos. Nunca devolve dados do doente (nome, n.º, data de nascimento).
def resumo_series(pasta):
    resumo = []
    for uid, s in listar_series(pasta).items():
        ds = pydicom.dcmread(s["ficheiros"][0], stop_before_pixels=True)

        espacamento = None
        if "AXIAL" in s["tipo"] and len(s["ficheiros"]) > 1:
            try:
                espacamento = float(espacamento_entre_cortes(s["ficheiros"])["espacamento_mm"])
            except (ErroAlinhamento, AttributeError, ValueError):
                espacamento = None
        # Espaçamento real só nas séries axiais. Se a geometria tiver um problema (corte em falta,
        # gantry inclinada...), fica vazio e a série não pode ser escolhida.

        pixel = ds.get("PixelSpacing")
        modelo = " ".join(str(x) for x in (ds.get("Manufacturer", ""), ds.get("ManufacturerModelName", "")) if x)

        resumo.append({
            "series_uid": str(uid),
            "description": s["descricao"],
            "modality": s["modalidade"],
            "image_type": "/".join(s["tipo"]),
            "kernel": s["kernel"],
            "n_slices": len(s["ficheiros"]),
            "slice_thickness_mm": _numero(s["espessura"]),
            "slice_spacing_mm": espacamento,
            "pixel_spacing_mm": _numero(pixel[0]) if pixel else None,
            "fov_mm": _numero(ds.get("ReconstructionDiameter")),
            "kvp": _numero(ds.get("KVP")),
            "exposure_mas": _media([_numero(x) for x in s["exposicoes"]]),
            "acquisition_datetime": _data_hora(ds),
            "scanner_model": modelo.strip() or None,
        })
    return resumo


# Kernels de tecidos moles do tomógrafo do IML (GE). Lista branca: só estes são aceites.
# Se o tomógrafo mudar, acrescentar aqui os nomes de tecidos moles do equipamento novo.
KERNELS_TECIDOS_MOLES = ("STANDARD", "SOFT")
# Limites do protocolo para a série de superfície
ESPESSURA_MAX_MM = 1.25
ESPACAMENTO_MAX_MM = 1.0


# Escolhe a série para extrair a pele. Devolve (series_uid, aviso).
# Obrigatório: TC, original e axial, kernel de tecidos moles, espaçamento constante.
# Preferência: cumprir o protocolo, depois cortes mais finos, depois mais cortes.
# series_uid é None se nenhuma servir; aviso é None se estiver tudo conforme.
def escolher_serie_superficie(resumo):
    candidatas = [
        s for s in resumo
        if s["modality"] == "CT"
        and "ORIGINAL" in s["image_type"] and "AXIAL" in s["image_type"]
        and (s["kernel"] or "").strip().upper() in KERNELS_TECIDOS_MOLES
        and s["slice_thickness_mm"] is not None
        and s["slice_spacing_mm"] is not None
    ]
    if not candidatas:
        return None, "Não há nenhuma série de tecidos moles válida para extrair a superfície."

    def cumpre_protocolo(s):
        # A pequena folga (0,001 mm) evita falhar por arredondamentos tipo 1.0000001
        return (s["slice_thickness_mm"] <= ESPESSURA_MAX_MM + 0.001
                and s["slice_spacing_mm"] <= ESPACAMENTO_MAX_MM + 0.001)

    melhor = min(candidatas, key=lambda s: (not cumpre_protocolo(s), s["slice_thickness_mm"], -s["n_slices"]))

    aviso = None
    if not cumpre_protocolo(melhor):
        aviso = (f"A série escolhida ({melhor['description']}) não cumpre o protocolo: "
                 f"espessura {melhor['slice_thickness_mm']:.2f} mm, "
                 f"espaçamento {melhor['slice_spacing_mm']:.2f} mm.")
    return melhor["series_uid"], aviso
