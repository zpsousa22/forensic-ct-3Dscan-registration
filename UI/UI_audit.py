"""Ecrã Auditoria (só para o admin): consulta dos eventos registados pela aplicação."""
import tkinter as tk
from tkinter import ttk
from datetime import date

from crc.audit import get_audit_events
from crc.cases import get_all_cases
from crc.operator import get_all_users_basic
from UI.UI_utils import apply_zebra_tags, build_scrollable_frame, zebra_tag, DAY_OPTIONS, MONTH_OPTIONS
from UI.UI_theme import FONT_TITLE
YEAR_OPTIONS = [str(year) for year in range(2026, date.today().year + 1)]


# Mostra os eventos de auditoria numa tabela, com filtros por caso, utilizador e datas
def show_audit_page(parent):
    scrollable_frame = build_scrollable_frame(parent)

    ttk.Label(
        scrollable_frame,
        text="Auditoria",
        font=FONT_TITLE
    ).pack(anchor="w", pady=(0, 10))

    filters_frame = ttk.LabelFrame(scrollable_frame, text="Filtros", padding=10)
    filters_frame.pack(fill="x", pady=(0, 12))

    # Caso
    ttk.Label(filters_frame, text="Caso:").grid(row=0, column=0, padx=6, pady=6, sticky="w")
    cases = get_all_cases()
    case_options = {"Todos": None}
    for row in cases:
        case_id, process_number = row[0], row[2]
        case_options[f"{process_number} (#{case_id})"] = case_id
    case_var = tk.StringVar(value="Todos")
    ttk.Combobox(
        filters_frame, textvariable=case_var, values=list(case_options.keys()), state="readonly", width=25
    ).grid(row=0, column=1, padx=6, pady=6)

    # Utilizador
    ttk.Label(filters_frame, text="Utilizador:").grid(row=0, column=2, padx=6, pady=6, sticky="w")
    users = get_all_users_basic()
    user_options = {"Todos": None}
    for user_id, name in users:
        label = name if name else f"Utilizador #{user_id}"
        user_options[f"{label} (#{user_id})"] = user_id
    user_var = tk.StringVar(value="Todos")
    ttk.Combobox(
        filters_frame, textvariable=user_var, values=list(user_options.keys()), state="readonly", width=25
    ).grid(row=0, column=3, padx=6, pady=6)

    # Data De
    ttk.Label(filters_frame, text="De:").grid(row=1, column=0, padx=6, pady=6, sticky="w")
    from_frame = ttk.Frame(filters_frame)
    from_frame.grid(row=1, column=1, padx=6, pady=6, sticky="w")
    from_day_var = tk.StringVar(value="")
    from_month_var = tk.StringVar(value="")
    from_year_var = tk.StringVar(value="")
    ttk.Combobox(from_frame, values=DAY_OPTIONS, textvariable=from_day_var, width=4, state="readonly").pack(side="left")
    ttk.Label(from_frame, text="/").pack(side="left", padx=2)
    ttk.Combobox(from_frame, values=MONTH_OPTIONS, textvariable=from_month_var, width=4, state="readonly").pack(side="left")
    ttk.Label(from_frame, text="/").pack(side="left", padx=2)
    ttk.Combobox(from_frame, values=YEAR_OPTIONS, textvariable=from_year_var, width=6, state="readonly").pack(side="left")

    # Data Até
    ttk.Label(filters_frame, text="Até:").grid(row=1, column=2, padx=6, pady=6, sticky="w")
    to_frame = ttk.Frame(filters_frame)
    to_frame.grid(row=1, column=3, padx=6, pady=6, sticky="w")
    to_day_var = tk.StringVar(value="")
    to_month_var = tk.StringVar(value="")
    to_year_var = tk.StringVar(value="")
    ttk.Combobox(to_frame, values=DAY_OPTIONS, textvariable=to_day_var, width=4, state="readonly").pack(side="left")
    ttk.Label(to_frame, text="/").pack(side="left", padx=2)
    ttk.Combobox(to_frame, values=MONTH_OPTIONS, textvariable=to_month_var, width=4, state="readonly").pack(side="left")
    ttk.Label(to_frame, text="/").pack(side="left", padx=2)
    ttk.Combobox(to_frame, values=YEAR_OPTIONS, textvariable=to_year_var, width=6, state="readonly").pack(side="left")

    buttons_frame = ttk.Frame(filters_frame)
    buttons_frame.grid(row=2, column=0, columnspan=4, pady=(8, 0), sticky="w")

    table_frame = ttk.Frame(scrollable_frame)
    table_frame.pack(fill="both", expand=True)

    columns = ("date", "user", "case", "action")
    audit_table = ttk.Treeview(table_frame, columns=columns, show="headings", height=18)
    audit_table.heading("date", text="Data")
    audit_table.heading("user", text="Utilizador")
    audit_table.heading("case", text="Caso")
    audit_table.heading("action", text="Ação")

    audit_table.column("date", width=150, anchor="center", stretch=False)
    audit_table.column("user", width=160, anchor="w", stretch=False)
    audit_table.column("case", width=140, anchor="center", stretch=False)
    audit_table.column("action", width=400, anchor="w", stretch=True)

    apply_zebra_tags(audit_table)

    scrollbar_table = ttk.Scrollbar(table_frame, orient="vertical", command=audit_table.yview)
    audit_table.configure(yscrollcommand=scrollbar_table.set)

    audit_table.pack(side="left", fill="both", expand=True)
    scrollbar_table.pack(side="right", fill="y")

    def get_date_value(day_var, month_var, year_var):
        day = day_var.get().strip()
        month = month_var.get().strip()
        year = year_var.get().strip()
        if not day or not month or not year:
            return None
        return f"{year}-{month}-{day}"

    def refresh_table():
        for item_id in audit_table.get_children():
            audit_table.delete(item_id)

        case_id = case_options.get(case_var.get())
        user_id = user_options.get(user_var.get())
        date_from = get_date_value(from_day_var, from_month_var, from_year_var)
        date_to = get_date_value(to_day_var, to_month_var, to_year_var)

        rows = get_audit_events(case_id=case_id, user_id=user_id, date_from=date_from, date_to=date_to)

        if not rows:
            audit_table.insert(
                "",
                tk.END,
                values=("Sem resultados para os filtros aplicados", "", "", ""))
            return
        for index, row in enumerate(rows):
            event_date, user_name, event_user_id, process_number, action = row
            user_display = user_name if user_name else f"Utilizador #{event_user_id}"
            case_display = process_number if process_number else "-"
            row_tag = zebra_tag(index)
            audit_table.insert(
                "",
                tk.END,
                values=(str(event_date), user_display, case_display, action),
                tags=(row_tag,)
            )

    def clear_filters():
        case_var.set("Todos")
        user_var.set("Todos")
        from_day_var.set("")
        from_month_var.set("")
        from_year_var.set("")
        to_day_var.set("")
        to_month_var.set("")
        to_year_var.set("")
        refresh_table()

    ttk.Button(buttons_frame, text="Filtrar", command=refresh_table).pack(side="left", padx=5)
    ttk.Button(buttons_frame, text="Limpar Filtros", command=clear_filters).pack(side="left", padx=5)

    refresh_table()
