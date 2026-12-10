"""Tema visual da aplicação: cores, tipos de letra e estilos dos widgets."""
from tkinter import ttk

# Paleta de cores da app: verde-água (teal) escuro
COLOR_BG = "#f4f7f7"             # fundo geral das janelas
COLOR_SURFACE = "#ffffff"        # fundo de cards/tabelas/campos
COLOR_PRIMARY = "#0f766e"        # teal escuro — botões, cabeçalhos, destaques
COLOR_PRIMARY_HOVER = "#0d5f58"  # teal mais escuro — hover/pressed
COLOR_PRIMARY_LIGHT = "#ccfbf1"  # teal claro — seleção/realce suave
COLOR_TEXT = "#1e293b"           # texto principal
COLOR_TEXT_MUTED = "#64748b"     # texto secundário
COLOR_BORDER = "#cbd5e1"         # linhas/contornos

# Tipografia da app: 4 estilos reutilizáveis, em vez de tamanhos soltos espalhados pelo código
FONT_TITLE = ("Segoe UI", 16, "bold")       # títulos de página: Home, Gestão de Casos, Gestão de Utilizadores, Auditoria
FONT_SUBTITLE = ("Segoe UI", 12, "bold")    # cabeçalhos de secção: Lista de Casos, Novo Caso, cards, nome do caso, topo do menu
FONT_BODY = ("Segoe UI", 10)                # texto normal
FONT_CAPTION = ("Segoe UI", 10, "italic")   # texto secundário / estados vazios


# Aplica a paleta de cores da app a esta janela (root). Chamar logo a seguir a cada tk.Tk() novo,
# antes de criar os widgets dessa janela.
def apply_theme(root):
    style = ttk.Style(root)
    style.theme_use("clam")  # necessário para o Windows aceitar cores personalizadas

    root.configure(bg=COLOR_BG)

    style.configure(".", font=("Segoe UI", 10), background=COLOR_BG, foreground=COLOR_TEXT)
    style.configure("TFrame", background=COLOR_BG)
    style.configure("TLabel", background=COLOR_BG, foreground=COLOR_TEXT)
    style.configure("TLabelframe", background=COLOR_BG, foreground=COLOR_TEXT, bordercolor=COLOR_BORDER)
    style.configure("TLabelframe.Label", background=COLOR_BG, foreground=COLOR_PRIMARY, font=("Segoe UI", 10, "bold"))
    style.configure("TSeparator", background=COLOR_BORDER)

    style.configure(
        "TButton",
        background=COLOR_PRIMARY,
        foreground="white",
        padding=(10, 6),
        borderwidth=0,
        font=("Segoe UI", 10),
    )
    style.map(
        "TButton",
        background=[("active", COLOR_PRIMARY_HOVER), ("disabled", COLOR_BORDER)],
        foreground=[("disabled", COLOR_TEXT_MUTED)],
    )

    style.configure("TEntry", fieldbackground=COLOR_SURFACE, bordercolor=COLOR_BORDER, padding=4)
    style.configure("TCombobox", fieldbackground=COLOR_SURFACE, padding=4)

    style.configure(
        "Treeview",
        background=COLOR_SURFACE,
        fieldbackground=COLOR_SURFACE,
        foreground=COLOR_TEXT,
        rowheight=26,
        bordercolor=COLOR_BORDER,
    )
    style.configure(
        "Treeview.Heading",
        background=COLOR_PRIMARY,
        foreground="white",
        font=("Segoe UI", 10, "bold"),
    )
    style.map("Treeview.Heading", background=[("active", COLOR_PRIMARY_HOVER)])
    style.map("Treeview", background=[("selected", COLOR_PRIMARY_LIGHT)], foreground=[("selected", COLOR_TEXT)])

    style.configure("TNotebook", background=COLOR_BG, bordercolor=COLOR_BORDER)
    style.configure("TNotebook.Tab", background=COLOR_SURFACE, foreground=COLOR_TEXT, padding=(12, 6))
    style.map("TNotebook.Tab", background=[("selected", COLOR_PRIMARY)], foreground=[("selected", "white")])

    style.configure(
        "Nav.TButton",
        background=COLOR_SURFACE,
        foreground=COLOR_TEXT,
        padding=(12, 8),
        borderwidth=0,
    )
    style.map("Nav.TButton", background=[("active", COLOR_PRIMARY_LIGHT)])

    style.configure(
        "NavActive.TButton",
        background=COLOR_PRIMARY,
        foreground="white",
        padding=(12, 8),
        borderwidth=0,
    )
    style.map("NavActive.TButton", background=[("active", COLOR_PRIMARY_HOVER)])
