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
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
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
