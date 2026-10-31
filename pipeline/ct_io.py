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
from datetime import datetime
from pipeline.errors import EspacamentoNaoUniforme, SerieInconsistente, GantryInclinada, ErroAlinhamento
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
                "exposicoes": [],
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

        series[uid]["exposicoes"].append(ds.get("Exposure"))
        # O mAs deste corte (com modulação automática da corrente, muda de corte para corte)

    return series   

def posicoes_dos_cortes(ficheiros, tolerancia=1e-4):
    """Lê a posição de cada corte e põe os ficheiros por ordem ao longo da pilha."""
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
        # Lê a orientação de TODOS os cortes e compara com a do primeiro
        # A tolerância (0.0001) só serve para ignorar arredondamentos

    posicoes = np.array(posicoes)
    normal = np.cross(orientacao[:3], orientacao[3:])
    distancia = posicoes @ normal
    ordem = np.argsort(distancia)
    return distancia[ordem], posicoes[ordem], normal, [ficheiros[i] for i in ordem]
    # Devolve as posições (já ordenadas) e a normal, porque a função seguinte precisa delas para ver a inclinação.


def espacamento_entre_cortes(ficheiros, tolerancia_mm=0.01, angulo_max_graus=0.5):
    """Calcula a distância real entre cortes, a partir das posições.

    NUNCA usar o SliceThickness como distância entre cortes. A espessura é
    a largura de cada fatia; a distância é de quanto em quanto foram tiradas.
    Em reconstruções sobrepostas são diferentes.

    Caso real (TC de teste, série "Corpo Inteiro PM"): SliceThickness = 1.25 mm,
    distância real = 1.0 mm. Usar a espessura esticava o corpo 25%
    (1,78 m -> 2,22 m) sem dar erro nenhum.
    """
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
    # A direção em que a pilha avança: do primeiro corte para o último.
    # Dividir pelo comprimento (norm) deixa-a com tamanho 1, só a direção.

    cosseno = abs(direcao_pilha @ normal)                                         
    angulo = np.degrees(np.arccos(min(cosseno, 1.0)))                             
    # O ângulo entre as duas direções. Se a pilha está direita, dá 0°.
    # O min(…, 1.0) protege contra arredondamentos tipo 1.0000000002,
    # que fariam o arccos dar erro.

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

def campo_de_visao(ficheiros):
    """O que a TC 'viu': o círculo de reconstrução (no plano do corte), o primeiro e o último corte,
    e a posição do doente. Só lê cabeçalhos."""
    ordenados = espacamento_entre_cortes(ficheiros)["ficheiros_ordenados"]
    primeiro = pydicom.dcmread(ordenados[0], stop_before_pixels=True)
    ultimo = pydicom.dcmread(ordenados[-1], stop_before_pixels=True)

    orientacao = np.array([float(x) for x in primeiro.ImageOrientationPatient])
    if not np.allclose(orientacao, [1, 0, 0, 0, 1, 0], atol=1e-3):
        raise SerieInconsistente("Cortes não axiais: o campo de visão só está feito para cortes axiais.")
    # Com cortes axiais "direitos", as colunas andam em x e as linhas em y (LPS).

    linhas, colunas = int(primeiro.Rows), int(primeiro.Columns)
    passo_linhas, passo_colunas = [float(x) for x in primeiro.PixelSpacing]
    x0, y0, z_primeiro = [float(v) for v in primeiro.ImagePositionPatient]
    z_ultimo = float(ultimo.ImagePositionPatient[2])
    # ImagePositionPatient = onde fica o canto (centro do 1º pixel) de cada corte.

    centro = (x0 + (colunas - 1) * passo_colunas / 2, y0 + (linhas - 1) * passo_linhas / 2)
    raio = min(colunas * passo_colunas, linhas * passo_linhas) / 2
    # O círculo de reconstrução é o maior círculo que cabe na imagem quadrada.

    return {"centro_xy_mm": centro, "raio_mm": raio,
            "z_min_mm": min(z_primeiro, z_ultimo), "z_max_mm": max(z_primeiro, z_ultimo),
            "posicao_doente": str(primeiro.get("PatientPosition", ""))}


def _numero(valor):
    """Converte um valor do DICOM num número; devolve None se não existir ou não for número."""
    try:
        return float(valor)
    except (TypeError, ValueError):
        return None

def _media(valores):
    """Média dos valores que existem (ignora os vazios), com 2 casas; None se não houver nenhum."""
    validos = [v for v in valores if v is not None]
    return round(sum(validos) / len(validos), 2) if validos else None

def _data_hora(ds):
    """Junta a data e a hora da aquisição num datetime (ou None se faltar).
    Usa AcquisitionDate/Time; se não houver, SeriesDate/Time; por fim StudyDate/Time."""
    data = ds.get("AcquisitionDate") or ds.get("SeriesDate") or ds.get("StudyDate")
    hora = ds.get("AcquisitionTime") or ds.get("SeriesTime") or ds.get("StudyTime")
    if not data or not hora:
        return None
    hora = str(hora).split(".")[0].ljust(6, "0")[:6]
    # A hora vem tipo "112355.123" ou "1123": fica só HHMMSS
    try:
        return datetime.strptime(f"{data}{hora}", "%Y%m%d%H%M%S")
    except ValueError:
        return None


def resumo_series(pasta):
    """Parâmetros técnicos de cada série da pasta, para guardar na BD (tabela ct_series).
    Lê só cabeçalhos. Nunca devolve dados do doente (nome, n.º, data de nascimento)."""
    resumo = []
    for uid, s in listar_series(pasta).items():
        ds = pydicom.dcmread(s["ficheiros"][0], stop_before_pixels=True)

        espacamento = None
        if "AXIAL" in s["tipo"] and len(s["ficheiros"]) > 1:
            try:
                espacamento = float(espacamento_entre_cortes(s["ficheiros"])["espacamento_mm"])
            except (ErroAlinhamento, AttributeError, ValueError):
                espacamento = None
        # Espaçamento real só nas séries axiais. Se a série tiver um problema de geometria
        # (corte em falta, gantry inclinada...), fica vazio e a série não pode ser escolhida.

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


def escolher_serie_superficie(resumo):
    """Escolhe a série para extrair a pele. Devolve (series_uid, aviso).
    Obrigatório: TC, original e axial, kernel de tecidos moles, espaçamento constante.
    Preferência: cumprir o protocolo, depois cortes mais finos, depois mais cortes.
    series_uid é None se nenhuma servir; aviso é None se estiver tudo conforme."""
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