import os, sys
import shutil
from datetime import datetime

#Função para identificar o diretório do projeto
def get_project_root():
    # Quando o programa é empacotado num .exe (PyInstaller), sys.frozen existe e é True.
    # Nesse caso, __file__ aponta para uma pasta temporária que muda a cada execução,
    # por isso usamos a localização do próprio .exe (essa sim é estável).
    if getattr(sys, 'frozen', False):
        return os.path.dirname(sys.executable)
    # A correr como script normal (.py), __file__ é estável e podemos confiar nele.
    return os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))

#Função para identificar o diretório de assets
def get_assets_dir():
    """Return assets directory located inside the project folder."""
    project_root = get_project_root()
    return os.path.join(project_root, "assets")

#Função para criar a pasta do caso e as subpastas de tipo
MEDIA_SUBFOLDERS = ["CT", "Scan", "Registration", "Modelo3D"]
def create_case_folders(case_id, process_number):
    """Cria a pasta do caso (nomeada 'processnumber_caseid') e as 4 subpastas de tipo."""
    folder_name = f"{process_number}_{case_id}"
    case_folder = os.path.join(get_assets_dir(), folder_name)
    for subfolder in MEDIA_SUBFOLDERS:
        os.makedirs(os.path.join(case_folder, subfolder), exist_ok=True)
    return case_folder

#Função que verifia se o caminho de destino já existe e, se sim, cria um novo nome com timestamp
def _build_unique_destination(destination_path):
    if not os.path.exists(destination_path):
        return destination_path

    folder, filename = os.path.split(destination_path)
    name, ext = os.path.splitext(filename)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return os.path.join(folder, f"{name}_{timestamp}{ext}")

#Função para copiar a imagem selecionada para a pasta de assets e retornar o caminho relativo de destino
def copy_image_to_assets(source_image_path, case_id, process_number, media_type):
    """Copy selected image to the case's specific subfolder and return relative destination path."""
    if not source_image_path:
        return False, "Nenhuma imagem selecionada.", None

    if not os.path.isfile(source_image_path):
        return False, "O ficheiro selecionado não existe.", None

    # Mesmo formato de nome usado em create_case_folders (crc/add_asset.py) - tem de coincidir
    folder_name = f"{process_number}_{case_id}"
    destination_dir = os.path.join(get_assets_dir(), folder_name, media_type)
    # Rede de segurança: a pasta já devia existir (criada com o caso), mas garante por precaução
    os.makedirs(destination_dir, exist_ok=True)

    # Gera um nome de ficheiro consistente (caso + tipo + data/hora), mantendo a extensão original
    _, extension = os.path.splitext(source_image_path)
    timestamp = datetime.now().strftime("%d-%m-%Y")
    generated_filename = f"caso{case_id}_{media_type}_{timestamp}{extension}"

    destination_path = os.path.join(destination_dir, generated_filename)
    destination_path = _build_unique_destination(destination_path)

    try:
        shutil.copy2(source_image_path, destination_path)
        relative_destination = os.path.relpath(destination_path, get_project_root())
        # Troca \ por / para evitar que o MySQL interprete sequências tipo \t como caracteres especiais
        # (foi assim que os caminhos antigos ficaram corrompidos nos dados de teste)
        relative_destination = relative_destination.replace("\\", "/")
        return True, "Imagem adicionada com sucesso.", relative_destination
    except OSError as exc:
        return False, f"Erro ao copiar imagem: {exc}", None

#Função que verifica se um ficheiro é DICOM: os ficheiros DICOM têm a palavra "DICM"
def _is_dicom_file(path):
    try:
        with open(path, "rb") as f:
            f.seek(128)
            return f.read(4) == b"DICM"
    except OSError:
        return False


#Função que percorre uma pasta (e subpastas) e devolve (n.º de ficheiros DICOM, tamanho total em bytes)
def _scan_dicom_folder(folder):
    n_dicom = 0
    total_bytes = 0
    for root, _dirs, files in os.walk(folder):
        for name in files:
            path = os.path.join(root, name)
            total_bytes += os.path.getsize(path)
            if _is_dicom_file(path):
                n_dicom += 1
    return n_dicom, total_bytes


#Função para copiar a pasta DICOM da TC para a pasta de assets do caso e devolver o caminho relativo.
# A pasta é copiada inteira (com subpastas); os ficheiros lá dentro mantêm o nome original.
def copy_folder_to_assets(source_folder, case_id, process_number, media_type):
    if not source_folder:
        return False, "Nenhuma pasta selecionada.", None

    if not os.path.isdir(source_folder):
        return False, "A pasta selecionada não existe.", None

    n_dicom, total_bytes = _scan_dicom_folder(source_folder)
    if n_dicom == 0:
        return False, "A pasta selecionada não tem ficheiros DICOM.", None

    # Mesmo formato de nome usado em create_case_folders - tem de coincidir
    folder_name = f"{process_number}_{case_id}"
    destination_dir = os.path.join(get_assets_dir(), folder_name, media_type)
    os.makedirs(destination_dir, exist_ok=True)

    # Confirma que há espaço no disco antes de começar (margem de 10%)
    free_bytes = shutil.disk_usage(destination_dir).free
    if free_bytes < total_bytes * 1.1:
        needed_gb = total_bytes / 1024**3
        free_gb = free_bytes / 1024**3
        return False, f"Sem espaço no disco: a pasta tem {needed_gb:.1f} GB e só há {free_gb:.1f} GB livres.", None

    timestamp = datetime.now().strftime("%d-%m-%Y")
    destination_path = os.path.join(destination_dir, f"caso{case_id}_{media_type}_{timestamp}")
    destination_path = _build_unique_destination(destination_path)

    try:
        shutil.copytree(source_folder, destination_path)
    except OSError as exc:
        # Se a cópia falhar a meio (ex.: pen retirada), apaga o que já foi copiado
        shutil.rmtree(destination_path, ignore_errors=True)
        return False, f"Erro ao copiar a pasta: {exc}", None

    relative_destination = os.path.relpath(destination_path, get_project_root()).replace("\\", "/")
    return True, f"Pasta copiada com sucesso ({n_dicom} ficheiros DICOM).", relative_destination

#Função que apaga uma cópia feita para assets/ (ficheiro ou pasta), a partir do caminho relativo gravado.
# Usada quando a gravação na BD falha depois da cópia, para não ficar lixo em assets/.
def remove_copied_asset(relative_path):
    if not relative_path:
        return
    full_path = os.path.abspath(os.path.join(get_project_root(), relative_path))
    # Segurança: só apaga coisas que estejam dentro da pasta assets/
    if not full_path.startswith(os.path.abspath(get_assets_dir())):
        return
    if os.path.isdir(full_path):
        shutil.rmtree(full_path, ignore_errors=True)
    elif os.path.isfile(full_path):
        os.remove(full_path)

#Função que lê um ficheiro de texto (OBJ ou MTL) e devolve os nomes de ficheiro que aparecem
# a seguir a uma palavra-chave (ex.: "mtllib" no OBJ, "map_Kd" no MTL), em minúsculas
def _referenced_names(text_path, keyword):
    names = []
    with open(text_path, "r", encoding="utf-8", errors="ignore") as f:
        for line in f:
            parts = line.strip().split(maxsplit=1)
            if len(parts) == 2 and parts[0] == keyword:
                name = parts[1].strip()
                # Linhas com opções (ex.: "map_Kd -s 1 1 1 textura.png"): o nome é a última palavra
                if name.startswith("-"):
                    name = name.split()[-1]
                names.append(name.lower())
    return names


#Função que confirma que os ficheiros escolhidos são um scan completo e do mesmo scan:
# 1 OBJ, 1 MTL e as texturas PNG; o OBJ aponta para o MTL escolhido e o MTL para os PNG escolhidos.
def _check_scan_files(paths):
    objs = [p for p in paths if p.lower().endswith(".obj")]
    mtls = [p for p in paths if p.lower().endswith(".mtl")]
    pngs = [p for p in paths if p.lower().endswith(".png")]

    if len(objs) != 1 or len(mtls) != 1 or not pngs or len(paths) != len(objs) + len(mtls) + len(pngs):
        return False, "Seleciona os ficheiros do scan: 1 OBJ, 1 MTL e a(s) textura(s) PNG."

    obj, mtl = objs[0], mtls[0]
    mtl_name = os.path.basename(mtl).lower()
    if mtl_name not in _referenced_names(obj, "mtllib"):
        return False, f"O OBJ não aponta para '{os.path.basename(mtl)}'. Os ficheiros não são do mesmo scan."

    textures = set(_referenced_names(mtl, "map_Kd"))
    if not textures:
        return False, "O MTL não aponta para nenhuma textura."

    selected = {os.path.basename(p).lower() for p in pngs}
    missing = textures - selected
    extra = selected - textures
    if missing:
        return False, "Faltam texturas referidas no MTL: " + ", ".join(sorted(missing))
    if extra:
        return False, "Estas imagens não são deste scan: " + ", ".join(sorted(extra))

    return True, None


#Subpastas das duas exportações do scan (protocolo, 02/11/2026)
SCAN_UNFILLED_SUBFOLDER = "unfilled"   # sem preenchimento de buracos: é o que o alinhamento usa
SCAN_FILLED_SUBFOLDER = "filled"       # com preenchimento de buracos: só para visualização


#Função para copiar as duas exportações do scan (cada uma OBJ + MTL + PNG) para uma pasta própria em
# assets/, cada exportação na sua subpasta, e devolver os caminhos relativos dos dois OBJ (simples, preenchido).
# Os ficheiros mantêm o nome original (o OBJ e o MTL apontam uns para os outros pelo nome);
# quem leva o nome novo é a pasta. As subpastas evitam choques quando o Artec dá o mesmo nome às duas.
def copy_scan_to_assets(unfilled_paths, filled_paths, case_id, process_number, media_type):
    if not unfilled_paths or not filled_paths:
        return False, "Seleciona as duas exportações do scan: a simples e a preenchida.", None, None

    for nome, paths in (("simples", unfilled_paths), ("preenchido", filled_paths)):
        ok, message = _check_scan_files(paths)
        if not ok:
            return False, f"Scan {nome}: {message}", None, None

    obj_unfilled = next(p for p in unfilled_paths if p.lower().endswith(".obj"))
    obj_filled = next(p for p in filled_paths if p.lower().endswith(".obj"))
    if os.path.normcase(os.path.abspath(obj_unfilled)) == os.path.normcase(os.path.abspath(obj_filled)):
        return False, "Escolheste o mesmo OBJ para o scan simples e para o preenchido.", None, None

    total_bytes = sum(os.path.getsize(p) for p in unfilled_paths + filled_paths)

    folder_name = f"{process_number}_{case_id}"
    destination_dir = os.path.join(get_assets_dir(), folder_name, media_type)
    os.makedirs(destination_dir, exist_ok=True)

    # Confirma que há espaço no disco antes de começar (margem de 10%)
    free_bytes = shutil.disk_usage(destination_dir).free
    if free_bytes < total_bytes * 1.1:
        needed_gb = total_bytes / 1024**3
        free_gb = free_bytes / 1024**3
        return False, f"Sem espaço no disco: o scan tem {needed_gb:.1f} GB e só há {free_gb:.1f} GB livres.", None, None

    timestamp = datetime.now().strftime("%d-%m-%Y")
    destination_path = os.path.join(destination_dir, f"caso{case_id}_{media_type}_{timestamp}")
    destination_path = _build_unique_destination(destination_path)

    try:
        for subfolder, paths in ((SCAN_UNFILLED_SUBFOLDER, unfilled_paths), (SCAN_FILLED_SUBFOLDER, filled_paths)):
            os.makedirs(os.path.join(destination_path, subfolder))
            for path in paths:
                shutil.copy2(path, os.path.join(destination_path, subfolder))
    except OSError as exc:
        # Se a cópia falhar a meio (ex.: pen retirada), apaga o que já foi copiado (as duas subpastas)
        shutil.rmtree(destination_path, ignore_errors=True)
        return False, f"Erro ao copiar o scan: {exc}", None, None

    #Caminho relativo do OBJ dentro da sua subpasta, com / em vez de \ (por causa do MySQL)
    def relative_obj(subfolder, obj):
        obj_destination = os.path.join(destination_path, subfolder, os.path.basename(obj))
        return os.path.relpath(obj_destination, get_project_root()).replace("\\", "/")

    n_ficheiros = len(unfilled_paths) + len(filled_paths)
    return (True, f"Scan copiado com sucesso ({n_ficheiros} ficheiros, 2 exportações).",
            relative_obj(SCAN_UNFILLED_SUBFOLDER, obj_unfilled), relative_obj(SCAN_FILLED_SUBFOLDER, obj_filled))