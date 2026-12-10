"""Vista de detalhe de um caso: os seus dados, os exames, os alinhamentos e os modelos 3D."""
import tkinter as tk
from tkinter import messagebox, ttk
from datetime import date
from auth import get_current_role
from crc.case_detailed import get_case_by_id, get_case_ct_rows, get_case_model_rows, get_case_scan_rows, toggle_case_status, update_case_details
from crc.permissions import can
from crc.registration import get_case_registration_runs
from UI.UI_popups import open_registration_popup, open_exam_popup, show_success, open_protocol_view_popup, open_registration_attempts_popup
from UI.UI_utils import open_file_external, open_folder_external, is_valid_age, parse_measure, WEIGHT_RANGE, HEIGHT_RANGE, DAY_OPTIONS, MONTH_OPTIONS, YEAR_OPTIONS
from UI.UI_theme import FONT_SUBTITLE

SEX_OPTIONS = ["Masculino", "Feminino"]


# Detalhe de um caso: dados à esquerda (editáveis por técnico e admin) e, à direita, os separadores
# Exames (CT e Scan), Alinhamentos e Modelos 3D. Cada tabela mostra os registos do caso aberto.
class CaseDetailedView:
    def __init__(self, parent, on_back=None, on_case_updated=None, session_user_id=None):
        self.on_back = on_back
        self.on_case_updated = on_case_updated
        self.session_user_id = session_user_id
        self.case_id = None
        self.edit_mode = False

        # Permissões calculadas uma vez por sessão (ver crc/permissions.py) —
        # usadas em _set_actions_enabled e ao criar os botões "+ Adicionar X".
        role = get_current_role()
        self.can_edit_case = can(role, "casos_criar_editar")
        self.can_toggle_case = can(role, "casos_fechar_apagar")
        self.can_edit_assets = can(role, "assets_editar")

        self.frame = ttk.Frame(parent)
        self.frame.pack(fill="both", expand=True)

        self.fields = {}
        self.status_var = tk.StringVar(value="Ativo")
        self.header_var = tk.StringVar(value="Detalhe do Caso")
        today = date.today()
        self.admission_day_var = tk.StringVar(value=f"{today.day:02d}")
        self.admission_month_var = tk.StringVar(value=f"{today.month:02d}")
        self.admission_year_var = tk.StringVar(value=str(today.year))

        self._build_ui()
        self._set_read_only(True)
        self._set_actions_enabled(False)

    def _build_ui(self):
        header = ttk.Frame(self.frame)
        header.pack(fill="x", pady=(0, 8))

        ttk.Label(header, textvariable=self.header_var, font=FONT_SUBTITLE).pack(side="left")
        ttk.Button(header, text="Voltar à Lista", command=self._go_back).pack(side="right")

        content = ttk.Frame(self.frame)
        content.pack(fill="both", expand=True)
        content.columnconfigure(0, weight=0)
        content.columnconfigure(1, weight=2)
        content.rowconfigure(0, weight=1)

        # --- Coluna fixa: Informações do Caso ---
        info_frame = ttk.LabelFrame(content, text="Informações do Caso", padding=10)
        info_frame.grid(row=0, column=0, sticky="nsew", padx=(0, 6))

        self._build_info_panel(info_frame)

        # --- Coluna com separadores: Exames / Alinhamentos / Modelos 3D ---
        notebook = ttk.Notebook(content)
        notebook.grid(row=0, column=1, sticky="nsew", padx=(6, 0))

        exams_tab = ttk.Frame(notebook, padding=10)
        notebook.add(exams_tab, text="Exames")
        exams_tab.columnconfigure(0, weight=1)
        exams_tab.columnconfigure(1, weight=1)
        exams_tab.rowconfigure(0, weight=1)

        self.ct_frame = ttk.LabelFrame(exams_tab, text="CT", padding=10)
        self.ct_frame.grid(row=0, column=0, sticky="nsew", padx=(0, 6))

        ct_buttons_row = ttk.Frame(self.ct_frame)
        ct_buttons_row.pack(side="top", fill="x", pady=(0, 6))
        self.ct_add_button = ttk.Button(
            ct_buttons_row, text="+ Adicionar CT", command=self._open_add_ct_dialog
        )
        self.ct_add_button.pack(side="right")
        self.ct_view_button = ttk.Button(
            ct_buttons_row, text="Visualizar", command=self._view_selected_ct
        )
        self.ct_view_button.pack(side="right", padx=(0, 6))

        self.scanner_frame = ttk.LabelFrame(exams_tab, text="Scanners 3D", padding=10)
        self.scanner_frame.grid(row=0, column=1, sticky="nsew", padx=(6, 0))

        scan_buttons_row = ttk.Frame(self.scanner_frame)
        scan_buttons_row.pack(side="top", fill="x", pady=(0, 6))
        self.scan_add_button = ttk.Button(
            scan_buttons_row, text="+ Adicionar Scan", command=self._open_add_scan_dialog
        )
        self.scan_add_button.pack(side="right")
        self.scan_view_button = ttk.Button(
            scan_buttons_row, text="Visualizar", command=self._view_selected_scan
        )
        self.scan_view_button.pack(side="right", padx=(0, 6))

        registration_tab = ttk.Frame(notebook, padding=10)
        notebook.add(registration_tab, text="Alinhamentos")

        self.registration_frame = ttk.LabelFrame(registration_tab, text="Alinhamentos", padding=10)
        self.registration_frame.pack(fill="both", expand=True)

        registration_buttons_row = ttk.Frame(self.registration_frame)
        registration_buttons_row.pack(side="top", fill="x", pady=(0, 6))
        self.registration_add_button = ttk.Button(
            registration_buttons_row, text="Alinhar", command=self._open_add_registration_dialog
        )
        self.registration_add_button.pack(side="right")
        self.registration_view_button = ttk.Button(
            registration_buttons_row, text="Abrir pasta", command=self._open_selected_registration_folder
        )
        self.registration_view_button.pack(side="right", padx=(0, 6))

        model_tab = ttk.Frame(notebook, padding=10)
        notebook.add(model_tab, text="Modelos 3D")

        self.model_frame = ttk.LabelFrame(model_tab, text="Modelos 3D", padding=10)
        self.model_frame.pack(fill="both", expand=True)

        model_buttons_row = ttk.Frame(self.model_frame)
        model_buttons_row.pack(side="top", fill="x", pady=(0, 6))
        # Os Modelos 3D já não se adicionam à mão: nascem do alinhamento (scan da tentativa escolhida
        # posto na posição da TC). Aqui só se veem e abrem
        self.model_view_button = ttk.Button(
            model_buttons_row, text="Visualizar", command=self._view_selected_model
        )
        self.model_view_button.pack(side="right")

        # Os botões de adicionar CT/Scan/Registration/Modelo3D ficam desabilitados
        # de vez para quem não tem permissão (crc/permissions.py, ação "assets_editar")
        if not self.can_edit_assets:
            self.ct_add_button.configure(state="disabled")
            self.scan_add_button.configure(state="disabled")
            self.registration_add_button.configure(state="disabled")

        self.scanner_table = self._create_media_table(self.scanner_frame, with_protocol=True)
        self.ct_table = self._create_media_table(self.ct_frame, with_protocol=True)
        self.registration_table = self._create_registration_table(self.registration_frame)
        self.model_table = self._create_media_table(self.model_frame)

        # Coluna Protocolo: mãozinha ao passar o rato, clique abre o pop-up com as respostas,
        # e as linhas a rejeitar ficam a vermelho
        for table, media_type in ((self.ct_table, "ct"), (self.scanner_table, "scan")):
            table.bind("<Motion>", lambda e, t=table: self._on_protocol_hover(e, t))
            table.bind("<Leave>", lambda e, t=table: t.configure(cursor=""))
            table.bind("<ButtonRelease-1>", lambda e, t=table, m=media_type: self._on_protocol_click(e, t, m))
            table.tag_configure("rejeitar", foreground="#b91c1c")

    def _build_info_panel(self, parent):
        labels = [
            ("Utilizador que registou:", "user_id"),
            ("Nº Processo:", "process_number"),
            ("Idade:", "age"),
            ("Sexo:", "sex"),
            ("Peso (kg):", "weight_kg"),
            ("Altura (cm):", "height_cm"),
            ("Condições de Saúde:", "health_conditions"),
            ("Causa Provável:", "probable_cause"),
            ("Data de Admissão:", "admission_date"),
        ]

        for idx, (text, key) in enumerate(labels):
            ttk.Label(parent, text=text).grid(row=idx, column=0, sticky="w", padx=6, pady=5)
            if key == "sex":
                combo_sex = ttk.Combobox(parent, values=SEX_OPTIONS, state="disabled", width=29)
                combo_sex.grid(row=idx, column=1, sticky="ew", padx=6, pady=5)
                self.fields[key] = combo_sex
            elif key == "admission_date":
                date_frame = ttk.Frame(parent)
                date_frame.grid(row=idx, column=1, sticky="w", padx=6, pady=5)

                day_combo = ttk.Combobox(
                    date_frame,
                    values=DAY_OPTIONS,
                    state="disabled",
                    textvariable=self.admission_day_var,
                    width=4,
                )
                month_combo = ttk.Combobox(
                    date_frame,
                    values=MONTH_OPTIONS,
                    state="disabled",
                    textvariable=self.admission_month_var,
                    width=4,
                )
                year_combo = ttk.Combobox(
                    date_frame,
                    values=YEAR_OPTIONS,
                    state="disabled",
                    textvariable=self.admission_year_var,
                    width=6,
                )

                day_combo.pack(side="left")
                ttk.Label(date_frame, text="/").pack(side="left", padx=3)
                month_combo.pack(side="left")
                ttk.Label(date_frame, text="/").pack(side="left", padx=3)
                year_combo.pack(side="left")

                self.fields[key] = (day_combo, month_combo, year_combo)
            else:
                entry = ttk.Entry(parent, width=32)
                entry.grid(row=idx, column=1, sticky="ew", padx=6, pady=5)
                self.fields[key] = entry

        linha_estado = len(labels)  # logo a seguir aos campos
        ttk.Label(parent, text="Estado:").grid(row=linha_estado, column=0, sticky="w", padx=6, pady=5)
        status_display = ttk.Label(parent, textvariable=self.status_var, width=29, anchor="w")
        status_display.grid(row=linha_estado, column=1, sticky="ew", padx=6, pady=5)

        buttons = ttk.Frame(parent)
        buttons.grid(row=linha_estado + 1, column=0, columnspan=2, sticky="w", padx=6, pady=(10, 0))

        self.btn_edit = ttk.Button(buttons, text="Editar", command=self._enable_edit)
        self.btn_edit.pack(side="left", padx=(0, 6))

        self.btn_save = ttk.Button(buttons, text="Guardar", command=self._save_changes)
        self.btn_save.pack(side="left", padx=(0, 6))

        self.btn_toggle_status = ttk.Button(buttons, text="Inativar", command=self._toggle_status)
        self.btn_toggle_status.pack(side="left")

        parent.grid_columnconfigure(1, weight=1)

    # Cria a tabela de um separador (com a coluna Protocolo só nos exames)
    def _create_media_table(self, parent, with_protocol=False):
        # CT e Scan levam a coluna "Protocolo"; Alinhamentos e Modelos 3D não
        columns = ("date", "operator", "reference")
        if with_protocol:
            columns += ("protocol",)

        # Barra para andar para o lado (o caminho da Referência é comprido).
        # Tem de ser arrumada ANTES da tabela, para ficar por baixo dela.
        xscroll = ttk.Scrollbar(parent, orient="horizontal")
        xscroll.pack(side="bottom", fill="x")

        table = ttk.Treeview(
            parent, columns=columns, show="headings", height=6,
            selectmode="browse", xscrollcommand=xscroll.set,
        )
        xscroll.configure(command=table.xview)

        table.heading("date", text="Data")
        table.heading("operator", text="Operador")
        table.heading("reference", text="Referência")

        table.column("date", width=95, anchor="center", stretch=False)
        table.column("operator", width=110, anchor="w", stretch=False)
        # A Referência nunca encolhe abaixo dos 380 px, para o caminho caber; a barra mostra o resto
        table.column("reference", width=380, minwidth=380, anchor="w", stretch=True)

        if with_protocol:
            table.heading("protocol", text="Protocolo")
            table.column("protocol", width=125, anchor="center", stretch=False)
            # Mostra o Protocolo antes da Referência, sem mudar a ordem dos valores
            # (o "Visualizar" continua a ler o caminho na 3.ª posição)
            table.configure(displaycolumns=("date", "operator", "protocol", "reference"))

        table.pack(fill="both", expand=True)
        table.insert("", tk.END, values=("-", "-", "Sem registos nesta fase"))

        return table

    # Preenche a tabela dos exames ou dos modelos (ou mostra "Sem registos nesta fase")
    def _fill_media_table(self, table, rows):
        for item_id in table.get_children():
            table.delete(item_id)

        if not rows:
            table.insert("", tk.END, values=("-", "-", "Sem registos nesta fase"))
            return

        for row in rows:
            # CT e Scan trazem (asset_id, data, operador, caminho, resumo do protocolo);
            # Alinhamentos e Modelos 3D trazem só (data, operador, caminho)
            if len(row) == 5:
                asset_id, media_date, media_operator, media_reference, protocol = row
                extra = (protocol,)
                iid = str(asset_id)  # identificação escondida da linha, para o pop-up do protocolo
                tags = ("rejeitar",) if "rejeitar" in protocol else ()
            else:
                media_date, media_operator, media_reference = row
                extra = ()
                iid = None  # o tkinter dá uma identificação automática
                tags = ()
            table.insert(
                "",
                tk.END,
                iid=iid,
                values=(
                    "" if media_date is None else str(media_date),
                    "" if media_operator is None else str(media_operator),
                    "" if media_reference is None else str(media_reference),
                ) + extra,
                tags=tags,
            )

    # Tabela do separador Alinhamentos: uma linha por alinhamento (um clique em "Alinhar").
    # A identificação escondida de cada linha é o registration_run_id; duplo clique abre as tentativas
    def _create_registration_table(self, parent):
        columns = ("started", "operator", "attempts", "selected", "folder")

        xscroll = ttk.Scrollbar(parent, orient="horizontal")
        xscroll.pack(side="bottom", fill="x")

        table = ttk.Treeview(
            parent, columns=columns, show="headings", height=6,
            selectmode="browse", xscrollcommand=xscroll.set,
        )
        xscroll.configure(command=table.xview)

        # (coluna, título, largura, alinhamento, estica)
        for key, text, width, anchor, stretch in (
            ("started", "Data", 120, "center", False),
            ("operator", "Operador", 110, "w", False),
            ("attempts", "Tentativas", 170, "w", False),
            ("selected", "Escolhida", 100, "center", False),
            ("folder", "Pasta", 380, "w", True),
        ):
            table.heading(key, text=text)
            table.column(key, width=width, minwidth=width if stretch else 20, anchor=anchor, stretch=stretch)
        table.tag_configure("interrompido", foreground="#b91c1c")
        # Cor pela escolha automática: verde com consenso, laranja sem consenso, vermelho sem escolha
        table.tag_configure("consenso", foreground="#1a7f37")
        table.tag_configure("sem_consenso", foreground="#b45309")
        table.tag_configure("sem_escolha", foreground="#b91c1c")

        table.pack(fill="both", expand=True)
        table.bind("<Double-1>", self._on_registration_double_click)
        table.insert("", tk.END, values=("-", "-", "Sem registos nesta fase", "", ""))
        return table

    # Devolve o asset_id da linha se o rato estiver em cima da célula "Protocolo"
    # de um exame; senão devolve None
    def _protocol_cell_at(self, event, table):
        if table.identify_region(event.x, event.y) != "cell":
            return None
        coluna = table.identify_column(event.x)  # "#1", "#2", ... pela ordem em que aparecem
        if table.column(coluna, "id") != "protocol":
            return None
        linha = table.identify_row(event.y)
        # Só as linhas de exames têm o asset_id (um número) como identificação
        return linha if linha.isdigit() else None

    def _on_protocol_hover(self, event, table):
        table.configure(cursor="hand2" if self._protocol_cell_at(event, table) else "")

    def _on_protocol_click(self, event, table, media_type):
        asset_id = self._protocol_cell_at(event, table)
        if asset_id:
            open_protocol_view_popup(self.frame, int(asset_id), media_type)

    def _load_ct_rows(self):
        if self.case_id is None:
            self._fill_media_table(self.ct_table, [])
            return

        ct_rows = get_case_ct_rows(self.case_id)
        self._fill_media_table(self.ct_table, ct_rows)

    def _load_scan_rows(self):
        if self.case_id is None:
            self._fill_media_table(self.scanner_table, [])
            return

        scan_rows = get_case_scan_rows(self.case_id)
        self._fill_media_table(self.scanner_table, scan_rows)

    def _load_registration_rows(self):
        table = self.registration_table
        for item_id in table.get_children():
            table.delete(item_id)

        runs = get_case_registration_runs(self.case_id) if self.case_id is not None else []
        if not runs:
            table.insert("", tk.END, values=("-", "-", "Sem registos nesta fase", "", ""))
            return

        for (run_id, started_at, operator_name, status, n_recipes, n_success, selected, link,
             has_consensus, selection_reason) in runs:
            if status == "concluido":
                attempts = f"{n_success or 0} de {n_recipes or 0} com sucesso"
            else:
                # "a_correr" só fica assim se a app fechou a meio: para quem vê, foi interrompido
                attempts = f"interrompido · {n_success or 0} de {n_recipes or 0} com sucesso"

            # A escolha: sem razão gravada = alinhamento de antes da escolha automática ("—", sem cor)
            if status != "concluido":
                tags = ("interrompido",)
            elif selected:
                tags = ("consenso",) if has_consensus else ("sem_consenso",)
            elif selection_reason:
                tags = ("sem_escolha",)
                selected = "nenhuma"
            else:
                tags = ()
            table.insert(
                "",
                tk.END,
                iid=str(run_id),  # identificação escondida da linha, para o duplo clique e o Abrir pasta
                values=(
                    started_at.strftime("%d/%m/%Y %Hh%M") if started_at else "",
                    operator_name or "",
                    attempts,
                    selected or "—",
                    link or "",
                ),
                tags=tags,
            )

    def _load_model_rows(self):
        if self.case_id is None:
            self._fill_media_table(self.model_table, [])
            return
        model_rows = get_case_model_rows(self.case_id)
        self._fill_media_table(self.model_table, model_rows)

    # Abre o ficheiro (ou a pasta) da linha selecionada
    def _view_selected_row(self, table):
        selected = table.selection()
        if not selected:
            messagebox.showwarning("Visualizar", "Seleciona primeiro uma linha da tabela.")
            return

        values = table.item(selected[0], "values")
        relative_path = values[2] if len(values) >= 3 else None
        # A linha "Sem registos nesta fase" tem "-" na data: não há ficheiro para abrir
        if not relative_path or values[0] == "-":
            messagebox.showwarning("Visualizar", "Esta linha não tem nenhum ficheiro associado.")
            return
        open_file_external(relative_path)

    # Botões "Visualizar" de cada tabela; todos chamam o _view_selected_row
    def _view_selected_ct(self):
        self._view_selected_row(self.ct_table)

    def _view_selected_scan(self):
        self._view_selected_row(self.scanner_table)

    # Alinhamentos: "Abrir pasta" abre no Explorador a pasta do alinhamento selecionado
    def _open_selected_registration_folder(self):
        selected = self.registration_table.selection()
        if not selected or not selected[0].isdigit():
            messagebox.showwarning("Abrir pasta", "Seleciona primeiro um alinhamento da tabela.")
            return
        open_folder_external(self.registration_table.item(selected[0], "values")[4])

    # Alinhamentos: duplo clique numa linha abre o resumo desse alinhamento (escolhida, razão, avisos)
    def _on_registration_double_click(self, event):
        linha = self.registration_table.identify_row(event.y)
        if not linha.isdigit():  # a linha "Sem registos" não tem alinhamento
            return
        data = self.registration_table.item(linha, "values")[0]
        open_registration_attempts_popup(
            self.frame, int(linha), f"Alinhamento de {data}",
            session_user_id=self.session_user_id, can_edit=self.can_edit_assets,
            on_model_created=self._load_model_rows,
        )

    def _view_selected_model(self):
        self._view_selected_row(self.model_table)

    # Abrem os pop-ups de adicionar CT, Scan e Alinhamento
    def _open_add_registration_dialog(self):
        if self.case_id is None:
            return
        process_number = self.fields["process_number"].get().strip()
        def on_finished(ok, mensagem):
            self._load_registration_rows()  # sempre: mesmo a meio, as receitas já gravadas aparecem
            self._load_model_rows()  # o Modelo 3D da escolhida nasce no fim do alinhamento
            if ok:
                show_success(self.frame, mensagem)
            else:
                messagebox.showerror("Alinhar", mensagem)
        open_registration_popup(self.frame, self.case_id, process_number, self.session_user_id, on_finished)

    def _open_add_ct_dialog(self):
        if self.case_id is None:
            return
        process_number = self.fields["process_number"].get().strip()
        def on_saved():
            self._load_ct_rows()
            show_success(self.frame, "O exame CT foi guardado com sucesso.")
        open_exam_popup(self.frame, on_saved, locked_case=(self.case_id, process_number), locked_type="CT")

    def _open_add_scan_dialog(self):
        if self.case_id is None:
            return
        process_number = self.fields["process_number"].get().strip()
        def on_saved():
            self._load_scan_rows()
            show_success(self.frame, "O exame foi gravado com sucesso.")
        open_exam_popup(self.frame, on_saved, locked_case=(self.case_id, process_number), locked_type="Scan")

    def _set_read_only(self, read_only):
        entry_state = "readonly" if read_only else "normal"
        sex_state = "disabled" if read_only else "readonly"

        for key, widget in self.fields.items():
            if key == "sex":
                widget.configure(state=sex_state)
                continue
            if key == "admission_date":
                date_state = "disabled" if read_only else "readonly"
                for date_widget in widget:
                    date_widget.configure(state=date_state)
                continue
            widget.configure(state=entry_state)

    def _set_admission_date_value(self, value):
        self.admission_day_var.set("")
        self.admission_month_var.set("")
        self.admission_year_var.set("")

        if value is None:
            return

        text = str(value).strip()
        if not text:
            return

        parts = None
        if "/" in text:
            parts = text.split("/")
            if len(parts) == 3:
                day, month, year = parts
            else:
                return
        elif "-" in text:
            parts = text.split("-")
            if len(parts) == 3 and len(parts[0]) == 4:
                year, month, day = parts
            elif len(parts) == 3:
                day, month, year = parts
            else:
                return
        else:
            return

        day = day.zfill(2)
        month = month.zfill(2)
        year = year.strip()

        if day in DAY_OPTIONS and month in MONTH_OPTIONS and year in YEAR_OPTIONS:
            self.admission_day_var.set(day)
            self.admission_month_var.set(month)
            self.admission_year_var.set(year)

    def _get_admission_date_value(self):
        day = self.admission_day_var.get().strip()
        month = self.admission_month_var.get().strip()
        year = self.admission_year_var.get().strip()

        if not day and not month and not year:
            return None, True

        if day not in DAY_OPTIONS or month not in MONTH_OPTIONS or year not in YEAR_OPTIONS:
            return None, False

        return f"{year}-{month}-{day}", True

    def _set_actions_enabled(self, enabled):
        # "enabled" reflete se há um caso aberto; can_edit_case/can_toggle_case
        # refletem a role (crc/permissions.py) — precisa das duas coisas para ligar.
        self.btn_edit.configure(state="normal" if enabled and self.can_edit_case else "disabled")
        self.btn_save.configure(state="disabled")
        self.btn_toggle_status.configure(state="normal" if enabled and self.can_toggle_case else "disabled")

    def _set_toggle_label(self, status_text):
        if status_text.strip().lower() == "ativo":
            self.btn_toggle_status.configure(text="Inativar")
        else:
            self.btn_toggle_status.configure(text="Reativar")

    def _go_back(self):
        if self.on_back:
            self.on_back()

    def _enable_edit(self):
        if self.case_id is None:
            return
        self.edit_mode = True
        self._set_read_only(False)
        self.btn_save.configure(state="normal")

    # Valida os campos e grava as alterações do caso
    def _save_changes(self):
        if self.case_id is None:
            return

        user_id = self.fields["user_id"].get().strip()
        process_number = self.fields["process_number"].get().strip()
        age_text = self.fields["age"].get().strip()
        if not is_valid_age(age_text):
            messagebox.showwarning("Idade inválida", "Introduz uma idade válida (entre 0 e 130), ou deixa em branco.")
            return
        age = age_text or None
        sex = self.fields["sex"].get().strip() or None
        ok_peso, weight_kg = parse_measure(self.fields["weight_kg"].get(), *WEIGHT_RANGE)
        if not ok_peso:
            messagebox.showwarning("Peso inválido", "Introduz o peso em kg (entre 1 e 300), ou deixa em branco.")
            return
        ok_altura, height_cm = parse_measure(self.fields["height_cm"].get(), *HEIGHT_RANGE)
        if not ok_altura:
            messagebox.showwarning("Altura inválida", "Introduz a altura em cm (entre 30 e 250), ou deixa em branco.")
            return
        health_conditions = self.fields["health_conditions"].get().strip() or None
        probable_cause = self.fields["probable_cause"].get().strip() or None
        admission_date, valid_admission_date = self._get_admission_date_value()
        status_text = self.status_var.get().strip() or "Ativo"

        if not valid_admission_date:
            messagebox.showwarning("Data inválida", "Seleciona uma data válida no formato dia/mês/ano.")
            return

        if not user_id or not process_number:
            messagebox.showwarning("Campos obrigatórios", "Utilizador e Nº Processo são obrigatórios.")
            return

        ok, error_message = update_case_details(
            self.case_id,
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
        if not ok:
            messagebox.showerror("Erro", error_message or "Não foi possível guardar as alterações do caso.")
            return

        self.edit_mode = False
        self._set_read_only(True)
        self.btn_save.configure(state="disabled")

        if self.on_case_updated:
            self.on_case_updated(self.case_id)

        show_success(self.frame, "As alterações do caso foram guardadas com sucesso.")

    # Pede confirmação e inativa ou reativa o caso
    def _toggle_status(self):
        if self.case_id is None:
            return

        current = self.status_var.get().strip() or "Ativo"
        action = "inativar" if current.lower() == "ativo" else "reativar"

        confirmed = messagebox.askyesno(
            "Confirmar alteração de estado",
            f"Pretendes {action} o caso ID {self.case_id}?",
        )
        if not confirmed:
            return

        next_status = toggle_case_status(self.case_id)
        if next_status is None:
            messagebox.showerror("Erro", "Não foi possível alterar o estado do caso.")
            return

        next_text = "Ativo" if int(next_status) == 1 else "Inativo"
        self.status_var.set(next_text)
        self._set_toggle_label(next_text)

        if self.on_case_updated:
            self.on_case_updated(self.case_id)

        show_success(self.frame, f"O caso foi {'ativado' if next_text == 'Ativo' else 'inativado'} com sucesso.")

    # Carrega o caso na vista e devolve False se não o conseguir ler
    def open_case(self, case_id):
        row = get_case_by_id(case_id)
        if row is None:
            messagebox.showerror("Erro", "Não foi possível carregar o detalhe do caso.")
            return False

        # Garante que os Entry podem ser atualizados antes de voltar ao modo leitura.
        self._set_read_only(False)

        (
            self.case_id,
            user_id,
            process_number,
            age,
            sex,
            health_conditions,
            probable_cause,
            admission_date,
            status,
            weight_kg,
            height_cm,
        ) = row

        self.header_var.set(f"Detalhe do Caso #{self.case_id}")

        self.fields["user_id"].delete(0, tk.END)
        self.fields["user_id"].insert(0, "" if user_id is None else str(user_id))

        self.fields["process_number"].delete(0, tk.END)
        self.fields["process_number"].insert(0, "" if process_number is None else str(process_number))

        self.fields["age"].delete(0, tk.END)
        self.fields["age"].insert(0, "" if age is None else str(age))

        self.fields["sex"].set("" if sex is None else str(sex))

        # Peso e altura: com vírgula, sem o ",0" quando é inteiro (63 em vez de 63,0)
        def medida(valor):
            if valor is None:
                return ""
            return f"{float(valor):g}".replace(".", ",")

        self.fields["weight_kg"].delete(0, tk.END)
        self.fields["weight_kg"].insert(0, medida(weight_kg))
        self.fields["height_cm"].delete(0, tk.END)
        self.fields["height_cm"].insert(0, medida(height_cm))

        self.fields["health_conditions"].delete(0, tk.END)
        self.fields["health_conditions"].insert(0, "" if health_conditions is None else str(health_conditions))

        self.fields["probable_cause"].delete(0, tk.END)
        self.fields["probable_cause"].insert(0, "" if probable_cause is None else str(probable_cause))

        self._set_admission_date_value(admission_date)

        status_text = "Ativo" if int(status) == 1 else "Inativo"
        self.status_var.set(status_text)
        self._set_toggle_label(status_text)

        self.edit_mode = False
        self._set_read_only(True)
        self._set_actions_enabled(True)
        self._load_scan_rows()
        self._load_ct_rows()
        self._load_registration_rows()
        self._load_model_rows()

        return True
