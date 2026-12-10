"""Funções de apoio da interface: scroll, validação de campos e abertura de ficheiros e pastas."""
from datetime import date
import os
import tkinter as tk
from tkinter import ttk, messagebox

from crc.add_asset import get_project_root

DAY_OPTIONS = [f"{day:02d}" for day in range(1, 32)]
MONTH_OPTIONS = [f"{month:02d}" for month in range(1, 13)]
YEAR_OPTIONS = [str(year) for year in range(1900, date.today().year + 1)]


# Cria uma área com scroll vertical dentro de parent e devolve o frame onde se põe o conteúdo
def build_scrollable_frame(parent):
    canvas = tk.Canvas(parent)
    scrollbar = ttk.Scrollbar(parent, orient="vertical", command=canvas.yview)

    scrollable_frame = ttk.Frame(canvas)

    scrollable_frame.bind(
        "<Configure>",
        lambda _event: canvas.configure(scrollregion=canvas.bbox("all")),
    )

    canvas.create_window((0, 0), window=scrollable_frame, anchor="nw", tags="frame")
    canvas.configure(yscrollcommand=scrollbar.set)

    canvas.bind(
        "<Configure>",
        lambda event: canvas.itemconfig("frame", width=event.width),
    )

    canvas.pack(side="left", fill="both", expand=True)
    scrollbar.pack(side="right", fill="y")

    return scrollable_frame


# Aplica cores alternadas (zebra) às linhas de uma tabela (Treeview)
def apply_zebra_tags(treeview):
    treeview.tag_configure("odd", background="#f3f6fa")
    treeview.tag_configure("even", background="#ffffff")


def zebra_tag(index):
    return "even" if index % 2 == 0 else "odd"


# Diz se o texto da idade está vazio (campo opcional) ou é um número inteiro razoável (0 a 130)
def is_valid_age(age_text):
    age_text = age_text.strip()
    if not age_text:
        return True
    return age_text.isdigit() and 0 <= int(age_text) <= 130


# Lê um número com casas decimais (peso, altura), aceitando vírgula ou ponto.
# Devolve (True, None) se estiver vazio (é opcional), (True, número) se for válido e estiver entre
# minimo e maximo, (False, None) se não for (os limites são os mesmos da BD: migração 009)
def parse_measure(text, minimo, maximo):
    text = text.strip().replace(",", ".")
    if not text:
        return True, None
    try:
        valor = float(text)
    except ValueError:
        return False, None
    if not (minimo <= valor <= maximo):
        return False, None
    return True, round(valor, 1)


# Limites do peso e da altura (iguais aos CHECK da BD, migração 009)
WEIGHT_RANGE = (1, 300)
HEIGHT_RANGE = (30, 250)


# Diz se o texto cabe na coluna correspondente da BD
def is_valid_length(text, max_length):
    return len(text) <= max_length


# Diz se a password tem pelo menos 8 caracteres, 1 maiúscula, 1 minúscula e 1 número
def is_valid_password(password):
    if len(password) < 8:
        return False
    has_upper = any(char.isupper() for char in password)
    has_lower = any(char.islower() for char in password)
    has_digit = any(char.isdigit() for char in password)
    return has_upper and has_lower and has_digit


# Abre um ficheiro (a partir do caminho relativo guardado na BD) com a caixa "Abrir com..." do Windows,
# sem depender de nenhuma aplicação fixa. Se o caminho for uma pasta (a TC), abre-a no Explorador
def open_file_external(relative_path):
    if not relative_path or relative_path == "Sem registos nesta fase":
        messagebox.showwarning("Visualizar", "Esta linha não tem ficheiro associado.")
        return

    absolute_path = os.path.join(get_project_root(), relative_path)

    # A TC está guardada como pasta (DICOM): abre-se a pasta no Explorador
    if os.path.isdir(absolute_path):
        os.startfile(absolute_path)
        return

    if not os.path.isfile(absolute_path):
        messagebox.showerror("Visualizar", f"Ficheiro não encontrado:\n{absolute_path}")
        return

    os.startfile(absolute_path, "openas")


# Abre uma pasta no Explorador (a partir do caminho relativo guardado na BD)
def open_folder_external(relative_path):
    if not relative_path:
        messagebox.showwarning("Abrir pasta", "Esta linha não tem pasta associada.")
        return

    absolute_path = os.path.join(get_project_root(), relative_path)

    if not os.path.isdir(absolute_path):
        messagebox.showerror("Abrir pasta", f"Pasta não encontrada:\n{absolute_path}")
        return

    os.startfile(absolute_path)
