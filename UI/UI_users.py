"""Ecrã de gestão de utilizadores e operadores (só para o admin)."""
import tkinter as tk
from tkinter import ttk, messagebox

from crc.users import get_all_users, insert_user, update_user
from crc.operator import get_all_operators
from UI.UI_theme import COLOR_TEXT_MUTED, FONT_TITLE, FONT_SUBTITLE, FONT_CAPTION
from UI.UI_popups import open_new_operator_dialog, show_success
from UI.UI_utils import apply_zebra_tags, build_scrollable_frame, zebra_tag, is_valid_length, is_valid_password


ROLE_OPTIONS = [
    "Técnico",
    "Consultor",
]


# Ecrã de gestão (só admin): utilizadores e operadores. O botão do topo alterna entre as duas vistas.
def show_users_page(parent):
    # Scrollable frame para permitir scroll vertical caso o conteúdo seja maior que a janela
    scrollable_frame = build_scrollable_frame(parent)

    # Cabeçalho da página
    top_header = ttk.Frame(scrollable_frame)
    top_header.pack(fill="x", pady=(0, 10))

    title_var = tk.StringVar(value="Gestão de Utilizadores")
    ttk.Label(
        top_header,
        textvariable=title_var,
        font=FONT_TITLE
    ).pack(side="left")

    toggle_button = ttk.Button(top_header, text="Ver Operadores")
    toggle_button.pack(side="right")

    header_frame = ttk.Frame(scrollable_frame)
    header_frame.pack(fill="x", pady=(0, 12))

    ttk.Label(
        header_frame,
        text="Painel de gestão rápido para consulta e manutenção de utilizadores",
        foreground="#666666"
    ).pack(anchor="w")

    users_view = ttk.Frame(scrollable_frame)
    users_view.pack(fill="both", expand=True)

    operators_view = ttk.Frame(scrollable_frame)
    # operators_view só é "packed" quando se alterna para lá (ver toggle_view no fim)

    # Bloco de gestão de utilizadores
    main_frame = ttk.Frame(users_view)
    main_frame.pack(fill="both", expand=True)
    main_frame.columnconfigure(0, weight=3)
    main_frame.columnconfigure(1, weight=1)
    main_frame.rowconfigure(0, weight=1)

    list_frame = ttk.LabelFrame(main_frame, text="Tabela", padding=10)
    list_frame.grid(row=0, column=0, sticky="nsew", padx=(0, 12))

    table_header = ttk.Frame(list_frame)
    table_header.pack(fill="x", pady=(0, 8))

    ttk.Label(
        table_header,
        text="Lista de Utilizadores",
        font=FONT_SUBTITLE
    ).pack(side="left")

    search_frame = ttk.Frame(table_header)
    search_frame.pack(side="right")

    ttk.Label(search_frame, text="Pesquisar:").pack(side="left", padx=(0, 6))
    search_var = tk.StringVar(value="")
    entry_search = ttk.Entry(search_frame, textvariable=search_var, width=30)
    entry_search.pack(side="left")
    results_count_var = tk.StringVar(value="")
    ttk.Label(search_frame, textvariable=results_count_var, foreground=COLOR_TEXT_MUTED).pack(side="left", padx=(10, 0))

    table_frame = ttk.Frame(list_frame)
    table_frame.pack(fill="both", expand=True)

    columns = ("user_id", "name", "role", "status")
    users_table = ttk.Treeview(table_frame, columns=columns, show="headings", height=16)
    users_table.heading("user_id", text="ID")
    users_table.heading("name", text="Nome")
    users_table.heading("role", text="Perfil")
    users_table.heading("status", text="Estado")

    users_table.column("user_id", width=60, anchor="center", stretch=False)
    users_table.column("name", width=180, anchor="w", stretch=True)
    users_table.column("role", width=180, anchor="w", stretch=True)
    users_table.column("status", width=100, anchor="center", stretch=False)

    apply_zebra_tags(users_table)

    scrollbar_table = ttk.Scrollbar(table_frame, orient="vertical", command=users_table.yview)
    users_table.configure(yscrollcommand=scrollbar_table.set)

    users_table.pack(side="left", fill="both", expand=True)
    scrollbar_table.pack(side="right", fill="y")

    empty_state_label = ttk.Label(
        table_frame,
        text="Ainda não há utilizadores registados.",
        foreground=COLOR_TEXT_MUTED,
        font=FONT_CAPTION,
    )

    form_frame = ttk.LabelFrame(main_frame, text="Formulário", padding=15)
    form_frame.grid(row=0, column=1, sticky="nsew")
    form_frame.columnconfigure(1, weight=1)

    form_state_var = tk.StringVar(value="Novo utilizador")
    ttk.Label(
        form_frame,
        textvariable=form_state_var,
        foreground="#666666"
    ).grid(row=0, column=0, columnspan=2, padx=8, pady=(0, 8), sticky="w")

    ttk.Label(form_frame, text="Nome:").grid(row=1, column=0, padx=8, pady=8, sticky="w")
    entry_name = ttk.Entry(form_frame, width=28)
    entry_name.grid(row=1, column=1, padx=8, pady=8, sticky="ew")

    password_label_var = tk.StringVar(value="Password:")
    ttk.Label(form_frame, textvariable=password_label_var).grid(row=2, column=0, padx=8, pady=8, sticky="w")
    entry_password = ttk.Entry(form_frame, width=28, show="*")
    entry_password.grid(row=2, column=1, padx=8, pady=8, sticky="ew")

    ttk.Label(form_frame, text="Role:").grid(row=3, column=0, padx=8, pady=8, sticky="w")
    combo_role = ttk.Combobox(
        form_frame,
        values=ROLE_OPTIONS,
        state="readonly",
        width=26
    )
    combo_role.grid(row=3, column=1, padx=8, pady=8, sticky="ew")
    combo_role.set(ROLE_OPTIONS[0])

    ttk.Label(form_frame, text="Estado:").grid(row=4, column=0, padx=8, pady=8, sticky="w")
    status_field_frame = ttk.Frame(form_frame)
    status_field_frame.grid(row=4, column=1, padx=8, pady=8, sticky="ew")
    status_field_frame.columnconfigure(0, weight=1)

    combo_status = ttk.Combobox(
        status_field_frame,
        values=["Ativo", "Inativo"],
        state="readonly",
        width=26
    )
    combo_status.grid(row=0, column=0, sticky="ew")
    combo_status.set("Ativo")

    status_value_var = tk.StringVar(value="Ativo")
    status_value_label = ttk.Label(status_field_frame, textvariable=status_value_var)

    buttons_frame = ttk.Frame(form_frame)
    buttons_frame.grid(row=5, column=0, columnspan=2, pady=12, sticky="w")

    selected_user_id = tk.StringVar(value="")
    form_mode = tk.StringVar(value="insert")
    user_map = {}

    def clear_form():
        selected_user_id.set("")
        entry_name.delete(0, tk.END)
        entry_password.delete(0, tk.END)
        password_label_var.set("Password:")
        combo_role.configure(state="readonly")
        combo_role.set(ROLE_OPTIONS[0])
        combo_status.set("Ativo")
        status_value_var.set("Ativo")
        status_value_label.grid_remove()
        combo_status.grid()
        users_table.selection_remove(*users_table.selection())
        form_mode.set("insert")
        form_state_var.set("Novo utilizador")
        render_action_buttons()

    def set_edit_mode(user_id, status_text):
        selected_user_id.set(str(user_id))
        form_mode.set("edit")
        form_state_var.set(f"A editar utilizador ID {user_id}")
        password_label_var.set("Nova Password (deixar em branco para manter):")
        status_value_var.set(status_text)

        combo_status.grid_remove()
        status_value_label.grid(row=0, column=0, sticky="w")
        render_action_buttons(status_text)

    # Valores atuais do formulário
    def get_status_text():
        if form_mode.get() == "edit":
            return status_value_var.get().strip() or "Ativo"
        return combo_status.get().strip() or "Ativo"

    def render_action_buttons(status_text=None):
        for widget in buttons_frame.winfo_children():
            widget.destroy()

        if form_mode.get() == "edit":
            toggle_label = "Tornar Inativo"
            if status_text == "Inativo":
                toggle_label = "Tornar Ativo"

            toggle_state = "disabled" if combo_role.get().strip().lower() == "admin" else "normal"

            ttk.Button(buttons_frame, text="Atualizar", command=on_update).pack(side="left", padx=5)
            ttk.Button(buttons_frame, text=toggle_label, command=on_toggle_status, state=toggle_state).pack(side="left", padx=5)
            ttk.Button(buttons_frame, text="Novo Utilizador", command=clear_form).pack(side="left", padx=5)
            return

        ttk.Button(buttons_frame, text="Inserir", command=on_insert).pack(side="left", padx=5)
        ttk.Button(buttons_frame, text="Limpar", command=clear_form).pack(side="left", padx=5)

    def get_filtered_rows(rows):
        query = search_var.get().strip().lower()
        if not query:
            return rows

        filtered = []
        for row in rows:
            user_id, name, role, status = row
            status_text = "Ativo" if int(status) == 1 else "Inativo"
            searchable_text = f"{user_id} {name} {role} {status_text}"
            if query in searchable_text.lower():
                filtered.append(row)
        return filtered

    def refresh_users():
        for item_id in users_table.get_children():
            users_table.delete(item_id)
        user_map.clear()

        rows = get_filtered_rows(get_all_users())
        for index, row in enumerate(rows):
            user_id, name, role, status = row
            status_text = "Ativo" if int(status) == 1 else "Inativo"
            user_id_str = str(user_id)
            user_map[user_id_str] = row
            row_tag = zebra_tag(index)
            users_table.insert(
                "",
                tk.END,
                iid=user_id_str,
                values=(user_id, name, role, status_text),
                tags=(row_tag,)
            )
        count = len(rows)
        results_count_var.set(f"{count} resultado{'s' if count != 1 else ''} encontrado{'s' if count != 1 else ''}")

        if count == 0:
            if search_var.get().strip():
                empty_state_label.configure(text="Nenhum utilizador encontrado para a pesquisa.")
            else:
                empty_state_label.configure(text="Ainda não há utilizadores registados.")
            empty_state_label.place(relx=0.5, rely=0.4, anchor="center")
        else:
            empty_state_label.place_forget()

    def on_select_user(_event):
        selected = users_table.selection()
        if not selected:
            return

        user_id = selected[0]
        row = user_map.get(user_id)
        if row is None:
            return

        user_id, name, role, status = row

        entry_name.delete(0, tk.END)
        entry_name.insert(0, name)
        entry_password.delete(0, tk.END)
        # Se o utilizador for o admin, o Role fica fixo (label), sem dropdown editável
        combo_role.set(role)
        combo_role.configure(state="disabled" if role.strip().lower() == "admin" else "readonly")
        status_text = "Ativo" if int(status) == 1 else "Inativo"
        combo_status.set(status_text)
        set_edit_mode(user_id, status_text)

    def on_insert():
        name = entry_name.get().strip()
        password = entry_password.get().strip()
        role = combo_role.get().strip()
        status_text = combo_status.get().strip() or "Ativo"

        if not name or not password or not role:
            return

        if not is_valid_length(name, 100):
            messagebox.showwarning("Utilizadores", "O nome não pode ter mais de 100 caracteres.")
            return

        if not is_valid_length(password, 50):
            messagebox.showwarning("Utilizadores", "A password não pode ter mais de 50 caracteres.")
            return

        if not is_valid_password(password):
            messagebox.showwarning("Utilizadores", "A password tem de ter pelo menos 8 caracteres, incluindo maiúscula, minúscula e número.")
            return

        ok, error_message = insert_user(name, password, role, status_text)
        if ok:
            refresh_users()
            clear_form()
            show_success(parent, "Utilizador foi criado com sucesso!")
        else:
            messagebox.showerror("Utilizadores", error_message)

    def on_update():
        user_id = selected_user_id.get().strip()
        name = entry_name.get().strip()
        password = entry_password.get().strip()
        role = combo_role.get().strip()
        status_text = get_status_text()

        if not user_id or not name or not role:
            return

        if not is_valid_length(name, 100):
            messagebox.showwarning("Utilizadores", "O nome não pode ter mais de 100 caracteres.")
            return

        if password:
            if not is_valid_length(password, 50):
                messagebox.showwarning("Utilizadores", "A password não pode ter mais de 50 caracteres.")
                return

            if not is_valid_password(password):
                messagebox.showwarning("Utilizadores", "A password tem de ter pelo menos 8 caracteres, incluindo maiúscula, minúscula e número.")
                return

        ok, error_message = update_user(user_id, name, password, role, status_text)
        if ok:
            refresh_users()
            form_state_var.set(f"A editar utilizador ID {user_id}")
            render_action_buttons(status_text)
            show_success(parent, f"Utilizador ID {user_id} foi atualizado com sucesso!")
        else:
            messagebox.showerror("Utilizadores", error_message)

    def on_toggle_status():
        user_id = selected_user_id.get().strip()
        if not user_id:
            return

        current_status = get_status_text()
        new_status = "Inativo" if current_status == "Ativo" else "Ativo"
        ok, error_message = update_user(user_id, entry_name.get().strip(), entry_password.get().strip(), combo_role.get().strip(), new_status)
        if ok:
            status_value_var.set(new_status)
            refresh_users()
            render_action_buttons(new_status)
            show_success(parent, f"Utilizador ID {user_id} foi {('ativado' if new_status == 'Ativo' else 'inativado')} com sucesso!")
        else:
            messagebox.showerror("Utilizadores", error_message)

    users_table.bind("<<TreeviewSelect>>", on_select_user)

    render_action_buttons()

    search_var.trace_add("write", lambda *_: refresh_users())

    # Bloco de gestão de operadores
    operators_main_frame = ttk.Frame(operators_view)
    operators_main_frame.pack(fill="both", expand=True)

    operators_header = ttk.Frame(operators_main_frame)
    operators_header.pack(fill="x", pady=(0, 8))

    ttk.Label(
        operators_header,
        text="Lista de Operadores",
        font=FONT_SUBTITLE
    ).pack(side="left")

    def refresh_operators():
        for item_id in operators_table.get_children():
            operators_table.delete(item_id)

        rows = get_all_operators()
        for index, row in enumerate(rows):
            operator_id, name, user_id = row
            row_tag = zebra_tag(index)
            operators_table.insert(
                "",
                tk.END,
                iid=str(operator_id),
                values=(operator_id, name, "-" if user_id is None else user_id),
                tags=(row_tag,)
            )
        if len(rows) == 0:
            operators_empty_label.place(relx=0.5, rely=0.4, anchor="center")
        else:
            operators_empty_label.place_forget()

    def open_new_operator():
        open_new_operator_dialog(parent, lambda _name: refresh_operators())

    ttk.Button(operators_header, text="Novo Operador", command=open_new_operator).pack(side="right")

    operators_table_frame = ttk.Frame(operators_main_frame)
    operators_table_frame.pack(fill="both", expand=True)

    operators_columns = ("operator_id", "name", "user_id")
    operators_table = ttk.Treeview(operators_table_frame, columns=operators_columns, show="headings", height=16)
    operators_table.heading("operator_id", text="ID")
    operators_table.heading("name", text="Nome")
    operators_table.heading("user_id", text="Utilizador")

    operators_table.column("operator_id", width=80, anchor="center", stretch=False)
    operators_table.column("name", width=260, anchor="w", stretch=True)
    operators_table.column("user_id", width=100, anchor="center", stretch=False)

    apply_zebra_tags(operators_table)

    operators_scrollbar = ttk.Scrollbar(operators_table_frame, orient="vertical", command=operators_table.yview)
    operators_table.configure(yscrollcommand=operators_scrollbar.set)

    operators_table.pack(side="left", fill="both", expand=True)
    operators_scrollbar.pack(side="right", fill="y")

    operators_empty_label = ttk.Label(
        operators_table_frame,
        text="Ainda não há operadores registados.",
        foreground=COLOR_TEXT_MUTED,
        font=FONT_CAPTION,
    )

    # Alternar entre os dois blocos de gestão (utilizadores e operadores)
    current_view = {"mode": "users"}

    def toggle_view():
        if current_view["mode"] == "users":
            users_view.pack_forget()
            operators_view.pack(fill="both", expand=True)
            title_var.set("Gestão de Operadores")
            toggle_button.configure(text="Ver Utilizadores")
            current_view["mode"] = "operators"
            refresh_operators()
        else:
            operators_view.pack_forget()
            users_view.pack(fill="both", expand=True)
            title_var.set("Gestão de Utilizadores")
            toggle_button.configure(text="Ver Operadores")
            current_view["mode"] = "users"

    toggle_button.configure(command=toggle_view)

    refresh_users()
