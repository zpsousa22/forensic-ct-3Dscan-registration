"""Ecrã Casos: lista de casos com pesquisa e formulário para criar um caso novo."""
import tkinter as tk
from tkinter import messagebox, ttk
from datetime import date

from auth import get_current_role
from crc.cases import get_all_cases, insert_case
from crc.permissions import can
from UI.UI_popups import show_success
from UI.UI_case_detailed import CaseDetailedView
from UI.UI_theme import COLOR_TEXT_MUTED, FONT_TITLE, FONT_SUBTITLE, FONT_CAPTION
from UI.UI_utils import apply_zebra_tags, build_scrollable_frame, zebra_tag, is_valid_age, parse_measure, WEIGHT_RANGE, HEIGHT_RANGE, DAY_OPTIONS, MONTH_OPTIONS, YEAR_OPTIONS

SEX_OPTIONS = ["Masculino", "Feminino"]


# Ecrã dos casos: lista com pesquisa; clicar num caso abre o detalhe. O formulário cria um caso novo.
def show_cases_page(parent, user_id):
    # Página com scroll
    scrollable_frame = build_scrollable_frame(parent)

    # Conteúdo da página: a lista de casos e, noutra vista, o formulário de novo caso

    ttk.Label(
        scrollable_frame,
        text="Gestão de Processos",
        font=FONT_TITLE
    ).pack(anchor="w", pady=(0, 10))

    list_page = ttk.Frame(scrollable_frame)
    list_page.pack(fill="both", expand=True, pady=(0, 15))

    detail_page = ttk.Frame(scrollable_frame)
    form_page = ttk.Frame(scrollable_frame)

    # TABELA
    content_frame = ttk.Frame(list_page)
    content_frame.pack(fill="both", expand=True)
    content_frame.columnconfigure(0, weight=1)
    content_frame.rowconfigure(0, weight=1)

    list_frame = ttk.LabelFrame(content_frame, text="", padding=10)
    list_frame.grid(row=0, column=0, sticky="nsew")

    header_frame = ttk.Frame(list_frame)
    header_frame.pack(fill="x", pady=(0, 8))

    ttk.Label(header_frame, text="Lista de Casos").pack(side="left")

    search_controls = ttk.Frame(header_frame)
    search_controls.pack(side="right")

    ttk.Label(search_controls, text="Pesquisar:").pack(side="left", padx=(0, 6))
    search_var = tk.StringVar()
    entry_search = ttk.Entry(search_controls, textvariable=search_var, width=36)
    entry_search.pack(side="left")
    results_count_var = tk.StringVar(value="")
    ttk.Label(search_controls, textvariable=results_count_var, foreground=COLOR_TEXT_MUTED).pack(side="left", padx=(10, 0))

    def open_form_page():
        clear_form()
        list_page.pack_forget()
        form_page.pack(fill="both", expand=True, pady=(0, 15))
        form_page.after_idle(entry_process.focus_set)

    if can(get_current_role(), "casos_criar_editar"):
        ttk.Button(search_controls, text="Novo caso", command=open_form_page).pack(side="left", padx=(10, 0))

    table_frame = ttk.Frame(list_frame)
    table_frame.pack(fill="both", expand=True)

    columns = (
        "process_number",
        "user_id",
        "age",
        "sex",
        "health_conditions",
        "probable_cause",
        "admission_date",
        "status"
    )
    cases_table = ttk.Treeview(table_frame, columns=columns, show="headings", height=14)
    cases_table.heading("process_number", text="Nº Processo")
    cases_table.heading("user_id", text="Utilizador que registou")
    cases_table.heading("age", text="Idade")
    cases_table.heading("sex", text="Sexo")
    cases_table.heading("health_conditions", text="Condições de Saúde")
    cases_table.heading("probable_cause", text="Causa Provável")
    cases_table.heading("admission_date", text="Data de Admissão")
    cases_table.heading("status", text="Estado")

    cases_table.column("process_number", width=170, anchor="w", stretch=False)
    cases_table.column("user_id", width=150, anchor="center", stretch=False)
    cases_table.column("age", width=70, anchor="center", stretch=False)
    cases_table.column("sex", width=80, anchor="center", stretch=False)
    cases_table.column("health_conditions", width=220, anchor="w", stretch=True)
    cases_table.column("probable_cause", width=220, anchor="w", stretch=True)
    cases_table.column("admission_date", width=140, anchor="center", stretch=False)
    cases_table.column("status", width=100, anchor="center", stretch=False)

    apply_zebra_tags(cases_table)

    scrollbar_table = ttk.Scrollbar(table_frame, orient="vertical", command=cases_table.yview)
    scrollbar_table_x = ttk.Scrollbar(table_frame, orient="horizontal", command=cases_table.xview)
    cases_table.configure(yscrollcommand=scrollbar_table.set, xscrollcommand=scrollbar_table_x.set)

    table_frame.grid_rowconfigure(0, weight=1)
    table_frame.grid_columnconfigure(0, weight=1)

    cases_table.grid(row=0, column=0, sticky="nsew")
    scrollbar_table.grid(row=0, column=1, sticky="ns")
    scrollbar_table_x.grid(row=1, column=0, sticky="ew")

    empty_state_label = ttk.Label(
        table_frame,
        text="Ainda não há casos registados.",
        foreground=COLOR_TEXT_MUTED,
        font=FONT_CAPTION,
    )

    # FORMULÁRIO
    form_content = ttk.Frame(form_page)
    form_content.pack(fill="both", expand=True)
    form_content.columnconfigure(0, weight=1)

    form_header = ttk.Frame(form_content)
    form_header.pack(fill="x", pady=(0, 10))

    ttk.Label(
        form_header,
        text="Novo Caso",
        font=FONT_SUBTITLE
    ).pack(side="left")

    def open_list_page():
        detail_page.pack_forget()
        form_page.pack_forget()
        list_page.pack(fill="both", expand=True, pady=(0, 15))
        list_page.after_idle(entry_search.focus_set)

    ttk.Button(form_header, text="Voltar", command=open_list_page).pack(side="right")

    form_frame = ttk.LabelFrame(form_content, text="", padding=15)
    form_frame.pack(fill="x")
    form_frame.columnconfigure(1, weight=1)

    ttk.Label(form_frame, text="Utilizador que registou:").grid(row=0, column=0, padx=8, pady=8, sticky="w")
    ttk.Label(form_frame, text=str(user_id)).grid(row=0, column=1, padx=8, pady=8, sticky="w")

    ttk.Label(form_frame, text="Nº Processo:").grid(row=1, column=0, padx=8, pady=8, sticky="w")
    entry_process = ttk.Entry(form_frame, width=30)
    entry_process.grid(row=1, column=1, padx=8, pady=8, sticky="ew")

    ttk.Label(form_frame, text="Idade:").grid(row=2, column=0, padx=8, pady=8, sticky="w")
    entry_age = ttk.Entry(form_frame, width=30)
    entry_age.grid(row=2, column=1, padx=8, pady=8, sticky="ew")

    ttk.Label(form_frame, text="Sexo:").grid(row=3, column=0, padx=8, pady=8, sticky="w")
    combo_sex = ttk.Combobox(
        form_frame,
        values=SEX_OPTIONS,
        state="readonly",
        width=27
    )
    combo_sex.grid(row=3, column=1, padx=8, pady=8, sticky="ew")
    combo_sex.set(SEX_OPTIONS[0])

    # Peso e altura: números (opcionais), com colunas próprias na BD (migração 009)
    ttk.Label(form_frame, text="Peso (kg):").grid(row=4, column=0, padx=8, pady=8, sticky="w")
    entry_weight = ttk.Entry(form_frame, width=30)
    entry_weight.grid(row=4, column=1, padx=8, pady=8, sticky="ew")

    ttk.Label(form_frame, text="Altura (cm):").grid(row=5, column=0, padx=8, pady=8, sticky="w")
    entry_height = ttk.Entry(form_frame, width=30)
    entry_height.grid(row=5, column=1, padx=8, pady=8, sticky="ew")

    ttk.Label(form_frame, text="Condições de Saúde:").grid(row=6, column=0, padx=8, pady=8, sticky="w")
    entry_health = ttk.Entry(form_frame, width=30)
    entry_health.grid(row=6, column=1, padx=8, pady=8, sticky="ew")

    ttk.Label(form_frame, text="Causa Provável:").grid(row=7, column=0, padx=8, pady=8, sticky="w")
    entry_cause = ttk.Entry(form_frame, width=30)
    entry_cause.grid(row=7, column=1, padx=8, pady=8, sticky="ew")

    ttk.Label(form_frame, text="Data de Admissão:").grid(row=8, column=0, padx=8, pady=8, sticky="w")
    today = date.today()
    admission_day_var = tk.StringVar(value=f"{today.day:02d}")
    admission_month_var = tk.StringVar(value=f"{today.month:02d}")
    admission_year_var = tk.StringVar(value=str(today.year))

    date_frame = ttk.Frame(form_frame)
    date_frame.grid(row=8, column=1, padx=8, pady=8, sticky="w")

    combo_day = ttk.Combobox(
        date_frame,
        values=DAY_OPTIONS,
        state="readonly",
        textvariable=admission_day_var,
        width=4,
    )
    combo_month = ttk.Combobox(
        date_frame,
        values=MONTH_OPTIONS,
        state="readonly",
        textvariable=admission_month_var,
        width=4,
    )
    combo_year = ttk.Combobox(
        date_frame,
        values=YEAR_OPTIONS,
        state="readonly",
        textvariable=admission_year_var,
        width=6,
    )

    combo_day.pack(side="left")
    ttk.Label(date_frame, text="/").pack(side="left", padx=3)
    combo_month.pack(side="left")
    ttk.Label(date_frame, text="/").pack(side="left", padx=3)
    combo_year.pack(side="left")

    ttk.Label(form_frame, text="Estado:").grid(row=9, column=0, padx=8, pady=8, sticky="w")
    combo_status = ttk.Combobox(
        form_frame,
        values=["Ativo", "Inativo"],
        state="readonly",
        width=27
    )
    combo_status.grid(row=9, column=1, padx=8, pady=8, sticky="ew")
    combo_status.set("Ativo")

    buttons_frame = ttk.Frame(form_frame)
    buttons_frame.grid(row=10, column=0, columnspan=2, pady=10, sticky="w")

    selected_case_id = tk.StringVar(value="")
    case_map = {}
    all_rows = []

    def on_case_updated(case_id):
        refresh_cases()
        if case_id is not None:
            case_id_str = str(case_id)
            if case_id_str in case_map:
                cases_table.selection_set(case_id_str)
                cases_table.focus(case_id_str)

    detail_view = CaseDetailedView(
        detail_page,
        on_back=open_list_page,
        on_case_updated=on_case_updated,
        session_user_id=user_id,
    )

    def clear_form():
        selected_case_id.set("")
        entry_process.delete(0, tk.END)
        entry_age.delete(0, tk.END)
        combo_sex.set(SEX_OPTIONS[0])
        entry_weight.delete(0, tk.END)
        entry_height.delete(0, tk.END)
        entry_health.delete(0, tk.END)
        entry_cause.delete(0, tk.END)
        today_date = date.today()
        admission_day_var.set(f"{today_date.day:02d}")
        admission_month_var.set(f"{today_date.month:02d}")
        admission_year_var.set(str(today_date.year))
        combo_status.set("Ativo")
        cases_table.selection_remove(*cases_table.selection())

    def get_admission_date_value():
        day = admission_day_var.get().strip()
        month = admission_month_var.get().strip()
        year = admission_year_var.get().strip()

        if day not in DAY_OPTIONS or month not in MONTH_OPTIONS or year not in YEAR_OPTIONS:
            return None

        return f"{year}-{month}-{day}"

    # Preenche a tabela com as linhas dadas
    def render_cases(rows):
        for item_id in cases_table.get_children():
            cases_table.delete(item_id)
        case_map.clear()

        for index, row in enumerate(rows):
            case_id, user_id, process_number, age, sex, health_conditions, probable_cause, admission_date, status, *_ = row
            status_text = "Ativo" if int(status) == 1 else "Inativo"
            case_id_str = str(case_id)

            case_map[case_id_str] = row
            row_tag = zebra_tag(index)
            cases_table.insert(
                "",
                tk.END,
                iid=case_id_str,
                values=(
                    process_number,
                    user_id,
                    "-" if age is None else age,
                    "-" if sex is None else sex,
                    "-" if health_conditions is None else health_conditions,
                    "-" if probable_cause is None else probable_cause,
                    admission_date,
                    status_text
                ),
                tags=(row_tag,)
            )
        count = len(rows)
        results_count_var.set(f"{count} resultado{'s' if count != 1 else ''} encontrado{'s' if count != 1 else ''}")

        if count == 0:
            if search_var.get().strip():
                empty_state_label.configure(text="Nenhum caso encontrado para a pesquisa.")
            else:
                empty_state_label.configure(text="Ainda não há casos registados.")
            empty_state_label.place(relx=0.5, rely=0.4, anchor="center")
        else:
            empty_state_label.place_forget()

    # Diz se algum campo da linha contém o texto pesquisado
    def matches_filter(row, query):
        if not query:
            return True

        case_id, user_id, process_number, age, sex, health_conditions, probable_cause, admission_date, status, *_ = row
        status_text = "Ativo" if int(status) == 1 else "Inativo"

        searchable_fields = [
            case_id,
            user_id,
            process_number,
            age,
            sex,
            health_conditions,
            probable_cause,
            admission_date,
            status_text,
        ]
        searchable_text = " ".join("" if value is None else str(value).lower() for value in searchable_fields)
        return query in searchable_text

    def apply_filter(*_args):
        query = search_var.get().strip().lower()
        filtered_rows = [row for row in all_rows if matches_filter(row, query)]
        render_cases(filtered_rows)

    def refresh_cases():
        nonlocal all_rows
        all_rows = get_all_cases()
        apply_filter()

    def on_select_case(_event):
        selected = cases_table.selection()
        if not selected:
            return

        case_id = selected[0]
        row = case_map.get(case_id)
        if row is None:
            return

        selected_case_id.set(str(case_id))

    def open_case_detail():
        case_id = selected_case_id.get().strip()
        if not case_id:
            selected = cases_table.selection()
            if not selected:
                return
            case_id = selected[0]

        ok = detail_view.open_case(case_id)
        if ok:
            list_page.pack_forget()
            detail_page.pack(fill="both", expand=True, pady=(0, 15))

    def open_list_page():
        detail_page.pack_forget()
        form_page.pack_forget()
        list_page.pack(fill="both", expand=True, pady=(0, 15))

    # Devolve o case_id da linha debaixo do rato, ou None se ali não houver um caso
    # (cabeçalho, espaço vazio por baixo das linhas)
    def case_at(event):
        if cases_table.identify_region(event.x, event.y) != "cell":
            return None
        case_id = cases_table.identify_row(event.y)
        return case_id if case_id in case_map else None

    def on_cases_hover(event):
        cases_table.configure(cursor="hand2" if case_at(event) else "")

    def on_case_click(event):
        case_id = case_at(event)
        if case_id is None:
            return
        cases_table.selection_set(case_id)
        selected_case_id.set(case_id)
        open_case_detail()

    # Valida o formulário e cria o caso
    def on_insert():
        process_number = entry_process.get().strip()
        age_text = entry_age.get().strip()
        if not is_valid_age(age_text):
            messagebox.showwarning("Idade inválida", "Introduz uma idade válida (entre 0 e 130), ou deixa em branco.")
            return
        age = age_text or None
        sex = combo_sex.get().strip() or None
        ok_peso, weight_kg = parse_measure(entry_weight.get(), *WEIGHT_RANGE)
        if not ok_peso:
            messagebox.showwarning("Peso inválido", "Introduz o peso em kg (entre 1 e 300), ou deixa em branco.")
            return
        ok_altura, height_cm = parse_measure(entry_height.get(), *HEIGHT_RANGE)
        if not ok_altura:
            messagebox.showwarning("Altura inválida", "Introduz a altura em cm (entre 30 e 250), ou deixa em branco.")
            return
        health_conditions = entry_health.get().strip() or None
        probable_cause = entry_cause.get().strip() or None
        admission_date = get_admission_date_value()
        status_text = combo_status.get().strip() or "Ativo"

        if admission_date is None:
            messagebox.showwarning("Data inválida", "Seleciona uma data de admissão válida.")
            return

        if not process_number:
            messagebox.showwarning("Campos obrigatórios", "O Nº de Processo é obrigatório.")
            return

        ok, error_message = insert_case(
            user_id,
            process_number,
            age,
            sex,
            health_conditions,
            probable_cause,
            admission_date,
            status_text,
            weight_kg=weight_kg,
            height_cm=height_cm,
        )
        if ok:
            refresh_cases()
            clear_form()
            open_list_page()
            show_success(parent, "O caso foi criado com sucesso!")
        else:
            messagebox.showerror("Erro ao inserir caso", error_message or "Não foi possível inserir o caso.")

    cases_table.bind("<<TreeviewSelect>>", on_select_case)
    # Um clique numa linha abre o caso; a mãozinha mostra que se pode clicar
    cases_table.bind("<Motion>", on_cases_hover)
    cases_table.bind("<Leave>", lambda _e: cases_table.configure(cursor=""))
    cases_table.bind("<ButtonRelease-1>", on_case_click)

    ttk.Button(buttons_frame, text="Inserir", command=on_insert).pack(side="left", padx=5)
    ttk.Button(buttons_frame, text="Limpar", command=clear_form).pack(side="left", padx=5)
    ttk.Button(buttons_frame, text="Cancelar", command=open_list_page).pack(side="left", padx=5)

    search_var.trace_add("write", apply_filter)
    entry_search.focus_set()

    refresh_cases()
