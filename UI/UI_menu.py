import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from UI.UI_popups import open_exam_popup, show_success, open_change_password_popup
from UI.UI_users import show_users_page
from UI.UI_cases import show_cases_page
from UI.UI_audit import show_audit_page
from crc.permissions import can


def run_menu(user):
    user_id, role, status = user

    root = tk.Tk()
    root.title("Menu Principal")
    root.geometry("1000x600")
    root.minsize(900, 550)

    # Topo
    top_frame = ttk.Frame(root, padding=10)
    top_frame.pack(fill="x")

    ttk.Label(
        top_frame,
        text=f"Utilizador: {user_id} | Role: {role}",
        font=("Arial", 11, "bold")
    ).pack(side="left")

    def logout():
        root.destroy()
        from UI.UI_login import login
        login()

    ttk.Button(top_frame, text="Logout", command=logout).pack(side="right")
    def open_change_password():
        def on_changed():
            show_success(root, "A tua password foi alterada com sucesso.")
        open_change_password_popup(root, user_id, on_changed)

    ttk.Button(top_frame, text="Alterar Password", command=open_change_password).pack(side="right", padx=(0, 8))

    ttk.Separator(root, orient="horizontal").pack(fill="x")

    # Barra de navegação (horizontal)
    nav_frame = ttk.Frame(root, padding=10)
    nav_frame.pack(fill="x")

    # Zona principal
    main_frame = ttk.Frame(root)
    main_frame.pack(fill="both", expand=True)

    # Conteúdo central
    content_frame = ttk.Frame(main_frame, padding=15)
    content_frame.pack(fill="both", expand=True)

    def clear_content():
        for widget in content_frame.winfo_children():
            widget.destroy()

    def create_action_card(parent, title, description, button_text, command):
        normal_bg = "#f4f6fb"
        hover_bg = "#e6ecfb"

        card = tk.Frame(parent, bg=normal_bg, bd=1, relief="solid", padx=16, pady=14, cursor="hand2")

        title_label = tk.Label(
            card,
            text=title,
            font=("Arial", 12, "bold"),
            bg=normal_bg,
            anchor="w",
            justify="left"
        )
        title_label.pack(anchor="w")

        desc_label = tk.Label(
            card,
            text=description,
            font=("Arial", 10),
            bg=normal_bg,
            fg="#374151",
            anchor="w",
            justify="left",
            wraplength=320
        )
        desc_label.pack(anchor="w", pady=(6, 12))

        action_btn = ttk.Button(card, text=button_text, command=command)
        action_btn.pack(anchor="w")

        def on_enter(_event):
            card.configure(bg=hover_bg)
            title_label.configure(bg=hover_bg)
            desc_label.configure(bg=hover_bg)

        def on_leave(_event):
            card.configure(bg=normal_bg)
            title_label.configure(bg=normal_bg)
            desc_label.configure(bg=normal_bg)

        for widget in (card, title_label, desc_label):
            widget.bind("<Enter>", on_enter)
            widget.bind("<Leave>", on_leave)
            widget.bind("<Button-1>", lambda _event: command())

        return card

    def show_home():
        clear_content()

        ttk.Label(
            content_frame,
            text="Home",
            font=("Arial", 16, "bold")
        ).pack(anchor="w", pady=(0, 6))

        ttk.Label(
            content_frame,
            text="Escolhe uma acao rapida para continuar.",
            font=("Arial", 10),
            foreground="#4b5563"
        ).pack(anchor="w", pady=(0, 16))

        options_frame = ttk.Frame(content_frame)
        options_frame.pack(fill="both", expand=True)
        options_frame.columnconfigure(0, weight=1)
        options_frame.columnconfigure(1, weight=1)

        def open_add_image():
            def on_saved():
                show_success(root, "Exame gravado com sucesso.")
            open_exam_popup(root, on_saved)

        cards = [
            (
                "Gerir Utilizadores",
                "Criar, editar ou consultar contas e papeis no sistema.",
                "Abrir Utilizadores",
                open_users,
            ),
            (
                "Gerir Casos",
                "Aceder aos processos, atualizar estado e rever detalhes clinicos.",
                "Abrir Casos",
                open_cases,
            ),
            (
                "Adicionar nova Imagem",
                "Registar uma nova imagem associada a um caso.",
                "Adicionar Imagem",
                open_add_image,
            ),
            (
                "Consultar Estatisticas",
                "Visualizar indicadores gerais e atividade recente do sistema.",
                "Ver Estatisticas",
                lambda: messagebox.showinfo("Estatísticas", "Funcionalidade em desenvolvimento."),
            ),
        ]

        # "Gerir Utilizadores" só aparece para quem tem permissão (ver crc/permissions.py) —
        # este card é a mesma ação que o botão "Users" da barra de navegação, por isso
        # segue exatamente a mesma regra.
        if not can(role, "utilizadores_gerir"):
            cards = [card for card in cards if card[0] != "Gerir Utilizadores"]

        # "Adicionar nova Imagem" cria um asset (CT/Scan) — mesma restrição que os
        # botões "+ Adicionar CT/Scan" no detalhe do caso.
        if not can(role, "assets_editar"):
            cards = [card for card in cards if card[0] != "Adicionar nova Imagem"]

        for index, (title, description, button_text, command) in enumerate(cards):
            row = index // 2
            column = index % 2
            card = create_action_card(options_frame, title, description, button_text, command)
            card.grid(row=row, column=column, sticky="nsew", padx=8, pady=8)

    def open_users():
        clear_content()
        show_users_page(content_frame)

    def open_cases():
        clear_content()
        show_cases_page(content_frame, user_id)

    def open_audit():
        clear_content()
        show_audit_page(content_frame)

    ttk.Button(nav_frame, text="Home", command=show_home).pack(side="left", padx=5)
    if can(role, "utilizadores_gerir"):
        ttk.Button(nav_frame, text="Users", command=open_users).pack(side="left", padx=5)
    ttk.Button(nav_frame, text="Cases", command=open_cases).pack(side="left", padx=5)
    if can(role, "audit_ver"):
        ttk.Button(nav_frame, text="Audit", command=open_audit).pack(side="left", padx=5)

    show_home()
    root.mainloop()