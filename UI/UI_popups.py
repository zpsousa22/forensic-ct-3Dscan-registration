"""Pop-ups da aplicação: operadores, exames, protocolo, alinhamentos, zona manual e password."""
import os
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from datetime import date
import queue
import threading

from crc.operator import insert_operator, get_all_users_basic, get_all_operators, get_or_create_operator_for_user
from crc.add_asset import copy_folder_to_assets, copy_scan_to_assets, remove_copied_asset
from crc.protocol_checks import validate_answers, label_for, REJECTION_CHECKS
from crc.registration import create_model_for_run, get_available_ct_for_registration, get_available_scan_for_registration, run_alignment_batch, get_run_attempts, get_run_summary, get_last_registration_run, get_run_zone_context, save_manual_zone, reevaluate_run_with_zone
from crc.users import change_own_password
from crc.cases import get_all_cases
from crc.case_detailed import insert_asset_with_media, get_exam_protocol, validate_scan_times
from UI.UI_utils import DAY_OPTIONS, MONTH_OPTIONS, YEAR_OPTIONS, is_valid_password
from UI.UI_theme import FONT_BODY
from UI.UI_protocol_checks import ProtocolChecksFrame


# Pop-up para criar um operador
def open_new_operator_dialog(parent, on_created):
    dialog = tk.Toplevel(parent)
    dialog.title("Novo Operador")
    dialog.resizable(False, False)
    dialog.transient(parent)
    dialog.grab_set()

    ttk.Label(dialog, text="Nome:").grid(row=0, column=0, padx=10, pady=10, sticky="w")
    entry_name = ttk.Entry(dialog, width=28)
    entry_name.grid(row=0, column=1, padx=10, pady=10)

    has_account_var = tk.BooleanVar(value=False)

    combo_user = ttk.Combobox(dialog, state="disabled", width=26)
    users = get_all_users_basic()
    linked_user_ids = {user_id for _operator_id, _name, user_id in get_all_operators() if user_id is not None}
    available_users = [(user_id, name) for user_id, name in users if user_id not in linked_user_ids]
    user_map = {f"{name} (ID {user_id})": user_id for user_id, name in available_users}
    combo_user["values"] = list(user_map.keys())

    def on_toggle_account():
        combo_user.configure(state="readonly" if has_account_var.get() else "disabled")

    ttk.Checkbutton(
        dialog,
        text="Tem conta no sistema?",
        variable=has_account_var,
        command=on_toggle_account,
    ).grid(row=1, column=0, columnspan=2, padx=10, pady=(0, 5), sticky="w")

    ttk.Label(dialog, text="Utilizador:").grid(row=2, column=0, padx=10, pady=10, sticky="w")
    combo_user.grid(row=2, column=1, padx=10, pady=10)

    def on_save():
        name = entry_name.get().strip()
        if not name:
            messagebox.showwarning("Nome obrigatório", "Escreve o nome do operador.", parent=dialog)
            return

        user_id = None
        if has_account_var.get():
            selected = combo_user.get()
            user_id = user_map.get(selected)

        ok, error_message = insert_operator(name, user_id)
        if ok:
            dialog.destroy()
            on_created(name)
        else:
            messagebox.showerror("Erro", error_message or "Não foi possível criar o operador.", parent=dialog)

    ttk.Button(dialog, text="Guardar", command=on_save).grid(row=3, column=0, columnspan=2, pady=15)


# Pop-up para adicionar um exame (CT ou Scan) a um caso: escolhe-se o caso, o operador, o tipo, os
# ficheiros e responde-se às perguntas do protocolo. locked_case e locked_type fixam o caso e o tipo.
def open_exam_popup(parent, on_saved, locked_case=None, locked_type=None):
    operators = get_all_operators()
    if not operators:
        messagebox.showwarning("Adicionar Imagem/Exame", "Ainda não existe nenhum operador registado.")
        return

    if locked_case is None:
        cases = get_all_cases()
        if not cases:
            messagebox.showwarning("Adicionar Imagem/Exame", "Ainda não existe nenhum caso criado.")
            return

    dialog = tk.Toplevel(parent)
    dialog.title("Adicionar Imagem/Exame")
    dialog.transient(parent)
    dialog.grab_set()

    operator_options = {f"{name} (ID {operator_id})": operator_id for operator_id, name, user_id in operators}
    # Tipo -> valor que insert_asset_with_media espera ("ct"/"scan"); o texto do dropdown ("CT"/"Scan") já bate certo com o nome da subpasta
    type_options = {"CT": "ct", "Scan": "scan"}

    ttk.Label(dialog, text="Caso:").grid(row=0, column=0, sticky="w", padx=8, pady=6)
    if locked_case is None:
        # Cada caso guarda (case_id, process_number) — precisamos dos dois: o id para a BD, o process_number para a pasta
        case_options = {f"{row[2]} (#{row[0]})": (row[0], row[2]) for row in cases}
        case_var = tk.StringVar(value=list(case_options.keys())[0])
        ttk.Combobox(
            dialog, textvariable=case_var, values=list(case_options.keys()), state="readonly", width=35
        ).grid(row=0, column=1, padx=8, pady=6)
    else:
        locked_label = f"{locked_case[1]} (#{locked_case[0]})"
        case_options = {locked_label: locked_case}
        case_var = tk.StringVar(value=locked_label)
        ttk.Label(dialog, text=locked_label).grid(row=0, column=1, sticky="w", padx=8, pady=6)

    ttk.Label(dialog, text="Tipo:").grid(row=1, column=0, sticky="w", padx=8, pady=6)
    if locked_type is None:
        type_var = tk.StringVar(value=list(type_options.keys())[0])
        type_combo = ttk.Combobox(
            dialog, textvariable=type_var, values=list(type_options.keys()), state="readonly", width=35
        )
        type_combo.grid(row=1, column=1, padx=8, pady=6)
    else:
        type_var = tk.StringVar(value=locked_type)
        ttk.Label(dialog, text=locked_type).grid(row=1, column=1, sticky="w", padx=8, pady=6)

    ttk.Label(dialog, text="Operador:").grid(row=2, column=0, sticky="w", padx=8, pady=6)
    operator_var = tk.StringVar(value=list(operator_options.keys())[0])
    ttk.Combobox(
        dialog, textvariable=operator_var, values=list(operator_options.keys()), state="readonly", width=35
    ).grid(row=2, column=1, padx=8, pady=6)

    ttk.Label(dialog, text="Data:").grid(row=3, column=0, sticky="w", padx=8, pady=6)
    date_frame = ttk.Frame(dialog)
    date_frame.grid(row=3, column=1, sticky="w", padx=8, pady=6)
    today = date.today()
    day_var = tk.StringVar(value=f"{today.day:02d}")
    month_var = tk.StringVar(value=f"{today.month:02d}")
    year_var = tk.StringVar(value=str(today.year))
    ttk.Combobox(date_frame, values=DAY_OPTIONS, textvariable=day_var, width=4, state="readonly").pack(side="left")
    ttk.Label(date_frame, text="/").pack(side="left", padx=3)
    ttk.Combobox(date_frame, values=MONTH_OPTIONS, textvariable=month_var, width=4, state="readonly").pack(side="left")
    ttk.Label(date_frame, text="/").pack(side="left", padx=3)
    ttk.Combobox(date_frame, values=YEAR_OPTIONS, textvariable=year_var, width=6, state="readonly").pack(side="left")

    # Linha da TC: a pasta DICOM. Só aparece quando o tipo é CT (o scan tem os seus botões no quadro "Scan 3D").
    ct_title = ttk.Label(dialog, text="Pasta da TC:")
    ct_title.grid(row=4, column=0, sticky="w", padx=8, pady=6)
    link_var = tk.StringVar(value="Nenhuma pasta selecionada")
    ct_link_label = ttk.Label(dialog, textvariable=link_var, width=35)
    ct_link_label.grid(row=4, column=1, sticky="w", padx=8, pady=6)

    # Guarda só a origem; a cópia para assets/ só acontece ao carregar em Guardar.
    # Na TC é a pasta; no scan é a exportação SIMPLES (a PREENCHIDA fica em selected_filled).
    selected_source = {"value": None, "label": ""}
    selected_filled = {"value": None, "label": ""}

    def choose_file():
        # A TC é uma pasta DICOM (centenas/milhares de ficheiros), não um ficheiro
        source = filedialog.askdirectory(title="Selecionar pasta DICOM da TC", parent=dialog)
        if not source:
            return
        selected_source["value"] = source
        selected_source["label"] = source
        link_var.set(source)

    ct_button = ttk.Button(dialog, text="Selecionar", command=choose_file)
    ct_button.grid(row=5, column=1, sticky="w", padx=8, pady=(0, 6))

    # Quadro do scan — só aparece quando o tipo é Scan.
    # Primeiro os ficheiros (as duas exportações do Artec), depois as horas e as passagens.
    HORAS = [f"{h:02d}" for h in range(24)]
    MINUTOS = [f"{m:02d}" for m in range(60)]

    scan_frame = ttk.LabelFrame(dialog, text="Scan 3D")
    scan_frame.grid(row=6, column=0, columnspan=2, sticky="ew", padx=8, pady=(8, 0))

    # Cada exportação são vários ficheiros (OBJ + MTL + PNG): escolhem-se todos de uma vez (Ctrl+clique)
    unfilled_var = tk.StringVar(value="Nenhum ficheiro selecionado")
    filled_var = tk.StringVar(value="Nenhum ficheiro selecionado")

    # Abre a janela para escolher uma exportação e guarda a escolha em "destino"
    def choose_scan_export(destino, texto_var, titulo):
        source = list(filedialog.askopenfilenames(
            title=titulo,
            filetypes=[("Scan 3D", "*.obj *.mtl *.png"), ("Todos os ficheiros", "*.*")],
            parent=dialog,
        ))
        if not source:
            return
        destino["value"] = source
        destino["label"] = ", ".join(os.path.basename(p) for p in source)
        texto_var.set(destino["label"])

    ttk.Label(scan_frame, text="1. Exportação simples (sem preenchimento) — usada no alinhamento").grid(
        row=0, column=0, columnspan=2, sticky="w", padx=8, pady=(6, 2)
    )
    ttk.Button(
        scan_frame, text="Selecionar simples",
        command=lambda: choose_scan_export(
            selected_source, unfilled_var, "Scan SIMPLES (sem preenchimento): OBJ, MTL e PNG (Ctrl+clique)"
        ),
    ).grid(row=1, column=0, sticky="w", padx=8, pady=2)
    ttk.Label(scan_frame, textvariable=unfilled_var, wraplength=260).grid(row=1, column=1, sticky="w", padx=8, pady=2)

    ttk.Label(scan_frame, text="2. Exportação preenchida (com preenchimento) — só para visualizar").grid(
        row=2, column=0, columnspan=2, sticky="w", padx=8, pady=(8, 2)
    )
    ttk.Button(
        scan_frame, text="Selecionar preenchido",
        command=lambda: choose_scan_export(
            selected_filled, filled_var, "Scan PREENCHIDO (com preenchimento): OBJ, MTL e PNG (Ctrl+clique)"
        ),
    ).grid(row=3, column=0, sticky="w", padx=8, pady=2)
    ttk.Label(scan_frame, textvariable=filled_var, wraplength=260).grid(row=3, column=1, sticky="w", padx=8, pady=2)

    ttk.Separator(scan_frame, orient="horizontal").grid(row=4, column=0, columnspan=2, sticky="ew", padx=8, pady=8)

    # Cria uma hora com duas listas, [HH] : [MM], e devolve as variáveis das duas
    def time_picker(row, text):
        ttk.Label(scan_frame, text=text).grid(row=row, column=0, sticky="w", padx=8, pady=4)
        frame = ttk.Frame(scan_frame)
        frame.grid(row=row, column=1, sticky="w", padx=8, pady=4)
        hora = tk.StringVar(value="")
        minuto = tk.StringVar(value="")
        ttk.Combobox(frame, values=HORAS, textvariable=hora, width=4, state="readonly").pack(side="left")
        ttk.Label(frame, text=":").pack(side="left", padx=3)
        ttk.Combobox(frame, values=MINUTOS, textvariable=minuto, width=4, state="readonly").pack(side="left")
        return hora, minuto

    scan_start_h, scan_start_m = time_picker(5, "Hora de início:")
    scan_end_h, scan_end_m = time_picker(6, "Hora de fim:")

    ttk.Label(scan_frame, text="N.º de passagens:").grid(row=7, column=0, sticky="w", padx=8, pady=4)
    scan_passes = tk.StringVar(value="")
    ttk.Spinbox(
        scan_frame, from_=1, to=50, textvariable=scan_passes, width=5
    ).grid(row=7, column=1, sticky="w", padx=8, pady=(4, 8))

    # Mostra a linha da TC ou o quadro do scan, consoante o tipo escolhido
    def update_scan_fields():
        if type_options[type_var.get()] == "scan":
            scan_frame.grid()
            for widget in (ct_title, ct_link_label, ct_button):
                widget.grid_remove()
        else:
            scan_frame.grid_remove()
            for widget in (ct_title, ct_link_label, ct_button):
                widget.grid()

    # Devolve o texto onde se mostra o progresso da cópia (a linha da TC ou a do scan simples)
    def source_var():
        return link_var if type_options[type_var.get()] == "ct" else unfilled_var

    update_scan_fields()

    # Perguntas do protocolo — mudam consoante seja CT ou Scan
    checks_frame = ProtocolChecksFrame(dialog, type_options[type_var.get()])
    checks_frame.grid(row=7, column=0, columnspan=2, sticky="ew", padx=8, pady=(8, 4))

    # Se o tipo não estiver fixo, trocar de CT para Scan troca também as perguntas
    if locked_type is None:
        def on_type_changed(_event=None):
            checks_frame.rebuild(type_options[type_var.get()])
            update_scan_fields()
            # Trocar de tipo invalida o que estava escolhido (pasta da TC ≠ ficheiro do scan)
            selected_source["value"] = None
            link_var.set("Nenhuma pasta selecionada")
            unfilled_var.set("Nenhum ficheiro selecionado")
            selected_filled["value"] = None
            filled_var.set("Nenhum ficheiro selecionado")
        type_combo.bind("<<ComboboxSelected>>", on_type_changed)

    def save():
        case_id, process_number = case_options.get(case_var.get(), (None, None))
        operator_id = operator_options.get(operator_var.get())
        media_type = type_options.get(type_var.get())
        source_path = selected_source["value"]

        if case_id is None or operator_id is None:
            messagebox.showwarning("Adicionar Imagem/Exame", "Escolhe um caso e um operador.")
            return

        if not source_path:
            aviso = "Seleciona a pasta da TC." if media_type == "ct" else "Seleciona a exportação simples do scan."
            messagebox.showwarning("Adicionar Imagem/Exame", aviso)
            return

        if media_type == "scan" and not selected_filled["value"]:
            messagebox.showwarning("Adicionar Imagem/Exame", "Seleciona também o scan preenchido.")
            return

        # Valida as respostas ANTES de copiar: não vale a pena copiar 2 GB para depois falhar
        answers = checks_frame.get_values()
        ok, error_message = validate_answers(media_type, answers)
        if not ok:
            messagebox.showerror("Adicionar Imagem/Exame", error_message)
            return

        # Scan: as horas e as passagens também se validam antes de copiar
        scan_times = None
        if media_type == "scan":
            escolhas = (scan_start_h, scan_start_m, scan_end_h, scan_end_m, scan_passes)
            if not all(v.get() for v in escolhas):
                messagebox.showerror(
                    "Adicionar Imagem/Exame",
                    "Escolhe as horas de início e de fim e o n.º de passagens do scan.",
                )
                return
            ok, error_message, scan_times = validate_scan_times(
                f"{scan_start_h.get()}:{scan_start_m.get()}",
                f"{scan_end_h.get()}:{scan_end_m.get()}",
                scan_passes.get(),
            )
            if not ok:
                messagebox.showerror("Adicionar Imagem/Exame", error_message)
                return

        exam_date = f"{year_var.get()}-{month_var.get()}-{day_var.get()}"
        folder_name = type_var.get()  # "CT" ou "Scan" — mesmo nome da subpasta

        # Na thread: a cópia para assets/ (a TC são milhares de ficheiros, minutos) e a gravação na BD
        # (na TC lê também os cabeçalhos das séries). A thread nunca mexe na janela: deixa o resultado
        # numa caixa (queue) e a janela vai lá buscá-lo, como no "Alinhar"
        caixa = queue.Queue()

        def trabalhador():
            try:
                link_filled = None
                if media_type == "ct":
                    ok, message, link = copy_folder_to_assets(source_path, case_id, process_number, folder_name)
                else:
                    ok, message, link, link_filled = copy_scan_to_assets(
                        source_path, selected_filled["value"], case_id, process_number, folder_name
                    )
                if not ok:
                    caixa.put((False, message))
                    return
                ok, error_message = insert_asset_with_media(
                    case_id, operator_id, exam_date, link, media_type, answers, scan_times=scan_times,
                    link_filled=link_filled,
                )
                if not ok:
                    # A BD não gravou: apaga a cópia para não ficar lixo em assets/
                    # Na TC o link é a pasta; no scan o link é o OBJ dentro da subpasta unfilled/,
                    # por isso apaga-se a pasta de cima (com as duas subpastas)
                    remove_copied_asset(link if media_type == "ct" else os.path.dirname(os.path.dirname(link)))
                    caixa.put((False, error_message))
                    return
                caixa.put((True, None))
            except Exception as e:
                print("Erro inesperado ao gravar o exame:", e)
                caixa.put((False, f"Erro inesperado: {e}"))

        def ver_caixa():
            try:
                ok, mensagem = caixa.get_nowait()
            except queue.Empty:
                dialog.after(300, ver_caixa)
                return
            a_gravar["valor"] = False
            progresso.stop()
            progresso.grid_remove()
            dialog.config(cursor="")
            if not ok:
                guardar_button.configure(state="normal")
                source_var().set(selected_source["label"])
                messagebox.showerror("Adicionar Imagem/Exame", mensagem, parent=dialog)
                return
            dialog.destroy()
            on_saved()

        # Bloqueia o Guardar, mostra que está a trabalhar e arranca a thread
        a_gravar["valor"] = True
        guardar_button.configure(state="disabled")
        source_var().set("A copiar e a gravar... (a TC pode demorar alguns minutos)")
        dialog.config(cursor="watch")
        progresso.grid()
        progresso.start(15)
        threading.Thread(target=trabalhador, daemon=True).start()
        ver_caixa()

    # Barra "a trabalhar" (não sabe quanto falta: anda de um lado para o outro); só aparece ao gravar
    progresso = ttk.Progressbar(dialog, mode="indeterminate", length=300)
    progresso.grid(row=9, column=0, columnspan=2, padx=8, pady=(0, 8))
    progresso.grid_remove()

    guardar_button = ttk.Button(dialog, text="Guardar", command=save)
    guardar_button.grid(row=8, column=0, columnspan=2, pady=(10, 8))

    # Enquanto copia e grava, a janela não fecha (a thread ainda está a trabalhar)
    a_gravar = {"valor": False}

    def ao_fechar():
        if a_gravar["valor"]:
            messagebox.showwarning("Adicionar Imagem/Exame", "Ainda está a copiar e a gravar. Espera que acabe.",
                                   parent=dialog)
            return
        dialog.destroy()
    dialog.protocol("WM_DELETE_WINDOW", ao_fechar)


# Pop-up só de leitura com as respostas do protocolo de um exame (CT ou Scan)
def open_protocol_view_popup(parent, asset_id, media_type):
    dados = get_exam_protocol(asset_id, media_type)
    if dados is None:
        messagebox.showerror("Protocolo", "Não foi possível obter as respostas deste exame.")
        return
    if dados["versao"] is None:
        messagebox.showinfo("Protocolo", "Este exame foi registado sem protocolo.")
        return

    titulo = "CT" if media_type == "ct" else "Scan"
    dialog = tk.Toplevel(parent)
    dialog.title(f"Protocolo — {titulo}")
    dialog.resizable(False, False)
    dialog.transient(parent)
    dialog.grab_set()

    # Cabeçalho: versão e quando foi preenchido; no scan, também as horas e as passagens
    preenchido = dados["preenchido_em"]
    texto_data = preenchido.strftime("%d/%m/%Y %H:%M") if preenchido else "—"
    cabecalho = f"Protocolo v{dados['versao']} · preenchido a {texto_data}"

    scan = dados.get("scan")
    if scan and scan["inicio"] is not None and scan["fim"] is not None:
        # O MySQL devolve as horas como "tempo desde a meia-noite": converte-se para minutos
        inicio_min = int(scan["inicio"].total_seconds() // 60)
        fim_min = int(scan["fim"].total_seconds() // 60)
        cabecalho += (
            f"\nScan das {inicio_min // 60:02d}:{inicio_min % 60:02d}"
            f" às {fim_min // 60:02d}:{fim_min % 60:02d} ({fim_min - inicio_min} min)"
        )
        if scan["passagens"]:
            cabecalho += f" · {scan['passagens']} passagens"

    ttk.Label(dialog, text=cabecalho, justify="left").grid(
        row=0, column=0, sticky="w", padx=10, pady=(10, 4)
    )

    # Aviso em destaque se algum "Sim" for critério de rejeição do protocolo
    rejeicoes = [
        label_for(codigo) for codigo, nota in dados["notas"].items()
        if nota and codigo in REJECTION_CHECKS
    ]
    if rejeicoes:
        tk.Label(
            dialog,
            text="⚠ Segundo o protocolo, este exame não deve ser considerado:\n" + "\n".join(rejeicoes),
            fg="#b91c1c", font=(FONT_BODY[0], FONT_BODY[1], "bold"),
            justify="left", wraplength=420,
        ).grid(row=1, column=0, sticky="w", padx=10, pady=(0, 6))

    # O mesmo bloco de perguntas do formulário, com as respostas e bloqueado
    bloco = ProtocolChecksFrame(dialog, media_type)
    bloco.grid(row=2, column=0, sticky="ew", padx=10, pady=4)
    bloco.set_values(dados["notas"])
    bloco.set_read_only()

    ttk.Button(dialog, text="Fechar", command=dialog.destroy).grid(row=3, column=0, pady=(8, 10))


# Pop-up do alinhamento: escolhe-se a TC e o scan e corre-se as receitas todas numa thread,
# com barra de progresso. A thread nunca mexe na janela: deixa recados numa caixa (queue)
# e a janela vai lá buscá-los de 0,2 em 0,2 s.
def open_registration_popup(parent, case_id, process_number, session_user_id, on_finished):
    ct_rows = get_available_ct_for_registration(case_id)
    if not ct_rows:
        messagebox.showwarning("Alinhar", "Este caso ainda não tem nenhum CT.")
        return

    scan_rows = get_available_scan_for_registration(case_id)
    if not scan_rows:
        messagebox.showwarning("Alinhar", "Este caso ainda não tem nenhum Scan.")
        return

    operator_id = get_or_create_operator_for_user(session_user_id)
    if operator_id is None:
        messagebox.showerror("Alinhar", "Não foi possível identificar o operador da sessão.")
        return

    dialog = tk.Toplevel(parent)
    dialog.title("Alinhar")
    dialog.resizable(False, False)
    dialog.transient(parent)
    dialog.grab_set()

    ct_options = {
        f"#{ct_id} - {ct_date} - {operator_name}": ct_id
        for ct_id, ct_date, operator_name, ct_link in ct_rows
    }
    scan_options = {
        f"#{scan_id} - {scan_date} - {operator_name}": scan_id
        for scan_id, scan_date, operator_name, scan_link in scan_rows
    }

    ttk.Label(dialog, text="CT:").grid(row=0, column=0, sticky="w", padx=8, pady=6)
    ct_var = tk.StringVar(value=list(ct_options.keys())[0])
    ct_combo = ttk.Combobox(
        dialog, textvariable=ct_var, values=list(ct_options.keys()), state="readonly", width=35
    )
    ct_combo.grid(row=0, column=1, padx=8, pady=6)

    ttk.Label(dialog, text="Scan:").grid(row=1, column=0, sticky="w", padx=8, pady=6)
    scan_var = tk.StringVar(value=list(scan_options.keys())[0])
    scan_combo = ttk.Combobox(
        dialog, textvariable=scan_var, values=list(scan_options.keys()), state="readonly", width=35
    )
    scan_combo.grid(row=1, column=1, padx=8, pady=6)

    # A barra e a frase do que está a fazer (vazias até se carregar em Alinhar)
    progress = ttk.Progressbar(dialog, mode="determinate", length=320)
    progress.grid(row=2, column=0, columnspan=2, padx=8, pady=(10, 2))
    status_var = tk.StringVar(value="")
    ttk.Label(dialog, textvariable=status_var).grid(row=3, column=0, columnspan=2, padx=8, pady=(0, 6))

    caixa = queue.Queue()
    a_correr = {"valor": False}  # dicionário para as funções de dentro poderem mudar o valor

    # O X não fecha enquanto as receitas correm
    def ao_fechar():
        if a_correr["valor"]:
            messagebox.showwarning("Alinhar", "O alinhamento ainda está a correr. Espera que acabe.", parent=dialog)
            return
        dialog.destroy()
    dialog.protocol("WM_DELETE_WINDOW", ao_fechar)

    # Corre na thread: faz o trabalho pesado e só deixa recados na caixa
    def trabalhador(ct_id, scan_id):
        try:
            ok, resumo, erro = run_alignment_batch(
                ct_id, scan_id, operator_id,
                report=lambda passo, total, texto: caixa.put(("progresso", passo, total, texto)),
            )
        except Exception as e:
            print("Erro inesperado no alinhamento:", e)
            ok, resumo, erro = False, None, f"Erro inesperado: {e}"
        caixa.put(("fim", ok, resumo, erro))

    # Corre na janela: vai buscar os recados e atualiza a barra
    def ver_caixa():
        try:
            while True:
                recado = caixa.get_nowait()
                if recado[0] == "progresso":
                    _, passo, total, texto = recado
                    progress.configure(maximum=total, value=passo - 1)
                    status_var.set(texto)
                else:
                    _, ok, resumo, erro = recado
                    terminar(ok, resumo, erro)
                    return  # acabou: não volta a ver a caixa
        except queue.Empty:
            pass
        dialog.after(200, ver_caixa)

    def terminar(ok, resumo, erro):
        a_correr["valor"] = False
        receitas = (resumo or {}).get("receitas", [])
        n_ok = sum(1 for r in receitas if r["status"] == "sucesso")
        n_falha = len(receitas) - n_ok
        falhas = "1 falhou" if n_falha == 1 else f"{n_falha} falharam"  # singular quando é só uma
        mensagem = f"{len(receitas)} receitas gravadas: {n_ok} com sucesso, {falhas}."
        if ok and resumo.get("escolhida"):
            mensagem += f"\nEscolhida: {resumo['escolhida']}."
            if resumo.get("modelos_3d"):
                mensagem += f"\nModelos 3D gravados: {', '.join(resumo['modelos_3d'])} (separador Modelos 3D)."
            for aviso in resumo.get("avisos_modelos_3d", []):
                mensagem += f"\n{aviso}"
        elif ok:
            mensagem += f"\nSem tentativa escolhida: {resumo.get('razao') or '—'}"
        if not ok:
            mensagem = f"{erro}\n\nAntes de parar: {mensagem}"
        dialog.destroy()
        on_finished(ok, mensagem)

    def alinhar_click():
        ct_id = ct_options.get(ct_var.get())
        scan_id = scan_options.get(scan_var.get())
        if ct_id is None or scan_id is None:
            messagebox.showwarning("Alinhar", "Escolhe um CT e um Scan.", parent=dialog)
            return

        # Se este par já foi alinhado, pergunta antes de repetir (evita alinhamentos repetidos por engano)
        anterior = get_last_registration_run(ct_id, scan_id)
        if anterior is not None and not messagebox.askyesno(
            "Alinhar",
            f"Este par TC + scan já foi alinhado a {anterior:%d/%m/%Y} às {anterior:%Hh%M}.\n\nQueres alinhar outra vez?",
            parent=dialog,
        ):
            return

        # Bloqueia tudo e arranca o trabalhador
        a_correr["valor"] = True
        ct_combo.configure(state="disabled")
        scan_combo.configure(state="disabled")
        alinhar_button.configure(state="disabled")
        status_var.set("A começar…")
        threading.Thread(target=trabalhador, args=(ct_id, scan_id), daemon=True).start()
        ver_caixa()

    alinhar_button = ttk.Button(dialog, text="Alinhar", command=alinhar_click)
    alinhar_button.grid(row=4, column=0, columnspan=2, pady=(6, 8))


# Números com vírgula e as casas certas; "—" quando não há valor (ex.: tentativa que falhou)
def _numero(valor, casas):
    return "—" if valor is None else f"{float(valor):.{casas}f}".replace(".", ",")


# Pop-up do resumo de um alinhamento, para o perito: a tentativa escolhida, porquê, os números dela na zona
# (tronco + cabeça), os avisos e os Modelos 3D. O botão "Ver as N tentativas" abre a tabela de todas.
# Se faltar algum Modelo 3D (alinhamentos antigos, preenchido ainda por fazer, ficheiros apagados),
# há um botão para o gravar.
def open_registration_attempts_popup(parent, registration_run_id, title, session_user_id=None, can_edit=False,
                                     on_model_created=None):
    resumo = get_run_summary(registration_run_id)
    if resumo is None:
        messagebox.showwarning("Alinhamento", "Não foi possível ler este alinhamento.", parent=parent)
        return

    dialog = tk.Toplevel(parent)
    dialog.title(title)
    dialog.resizable(False, False)
    dialog.transient(parent)
    dialog.grab_set()

    frame = ttk.Frame(dialog, padding=14)
    frame.pack(fill="both", expand=True)
    negrito = (FONT_BODY[0], FONT_BODY[1], "bold")
    largura = 560  # largura do texto, em píxeis, antes de passar à linha seguinte

    def linha(rotulo, texto, row, cor=None, fonte=None):
        ttk.Label(frame, text=rotulo, font=negrito).grid(row=row, column=0, sticky="nw", padx=(0, 10), pady=3)
        ttk.Label(frame, text=texto, foreground=cor or "black", font=fonte or FONT_BODY, wraplength=largura,
                  justify="left", anchor="w").grid(row=row, column=1, sticky="w", pady=3)
        # ttk.Label (e nao tk.Label): fica com o fundo da janela, sem a caixa cinzenta por tras do texto

    # 1) A escolhida (ou que não houve escolha)
    if resumo["escolhida"]:
        cor = "#1a7f37" if resumo["consenso"] else "#b45309"
        linha("Escolhida:", resumo["escolhida"], 0, cor=cor, fonte=negrito)
    elif resumo["razao"]:
        linha("Escolhida:", "nenhuma", 0, cor="#b91c1c", fonte=negrito)
    else:
        linha("Escolhida:", "—  (alinhamento anterior à escolha automática)", 0)

    # 2) Porquê
    if resumo["razao"]:
        linha("Porquê:", resumo["razao"], 1, cor=None if resumo["escolhida"] else "#b91c1c")

    # 3) Os números da escolhida na zona
    if resumo["escolhida"] and resumo["mediana_mm"] is not None:
        linha(
            "Na zona (tronco + cabeça):",
            f"mediana {_numero(resumo['mediana_mm'], 2)} mm  ·  ≤ 2 mm {_numero(resumo['ate2_pct'], 1)} %  ·  "
            f"≤ 5 mm {_numero(resumo['ate5_pct'], 1)} %",
            2,
        )

    # 4) Avisos: sem consenso primeiro (a laranja), depois os da zona e os da escolhida
    avisos = list(resumo["avisos"])
    row = 3
    if resumo["escolhida"] and not resumo["consenso"]:
        linha("Avisos:", "• As tentativas não concordaram entre si: confirmar o alinhamento.", row, cor="#b45309")
        row += 1
    for i, aviso in enumerate(avisos):
        linha("Avisos:" if row == 3 and i == 0 else "", f"• {aviso}", row)
        row += 1

    # 5) Os Modelos 3D da escolhida (simples e preenchido)
    for tipo, link, existe in resumo["modelos_3d"]:
        if existe:
            linha(f"Modelo 3D ({tipo}):", link, row)
        else:
            linha(f"Modelo 3D ({tipo}):", f"{link}  (ficheiros em falta)", row, cor="#b91c1c")
        row += 1

    # 6) Botões
    botoes = ttk.Frame(frame)
    botoes.grid(row=row, column=0, columnspan=2, pady=(12, 0))
    estado_var = tk.StringVar()
    ttk.Label(frame, textvariable=estado_var).grid(row=row + 1, column=0, columnspan=2, pady=(6, 0))

    if resumo["escolhida"] and resumo["faltam_modelos"] and can_edit:
        caixa = queue.Queue()

        # Na thread: grava os OBJ (1-2 min) e deixa o resultado na caixa
        def trabalhador(operator_id):
            try:
                caixa.put(create_model_for_run(registration_run_id, operator_id))
            except Exception as e:
                print("Erro inesperado ao gerar o Modelo 3D:", e)
                caixa.put((None, None, f"Erro inesperado: {e}"))

        # Na janela: espera pelo resultado sem a bloquear
        def ver_caixa():
            try:
                feitos, avisos, erro = caixa.get_nowait()
            except queue.Empty:
                dialog.after(300, ver_caixa)
                return
            if erro:
                estado_var.set("")
                gerar_button.configure(state="normal")
                fechar_button.configure(state="normal")
                messagebox.showerror("Modelo 3D", erro, parent=dialog)
                return
            dialog.destroy()
            if on_model_created:
                on_model_created()
            texto = (f"Modelos 3D gravados: {', '.join(feitos)} (separador Modelos 3D)." if feitos
                     else "Nenhum Modelo 3D novo gravado.")
            if avisos:
                texto += "\n\n" + "\n".join(avisos)
            if feitos:
                show_success(parent, texto)
            else:
                messagebox.showwarning("Modelos 3D", texto, parent=parent)

        def gerar_click():
            operator_id = get_or_create_operator_for_user(session_user_id)
            if operator_id is None:
                messagebox.showerror("Modelo 3D", "Não foi possível identificar o operador da sessão.", parent=dialog)
                return
            gerar_button.configure(state="disabled")
            fechar_button.configure(state="disabled")
            estado_var.set("A gravar os Modelos 3D… (1 a 2 minutos)")
            threading.Thread(target=trabalhador, args=(operator_id,), daemon=True).start()
            ver_caixa()

        gerar_button = ttk.Button(botoes, text="Gerar Modelos 3D em falta", command=gerar_click)
        gerar_button.pack(side="left", padx=6)

    # Zona automática falhou e não há escolha: o perito pode definir a zona à mão
    if resumo.get("zona_incompleta") and not resumo["escolhida"] and can_edit:
        def zona_manual_click():
            def depois_de_gravar():
                dialog.destroy()
                if on_model_created:
                    on_model_created()
            _open_manual_zone_popup(dialog, registration_run_id, depois_de_gravar)
        ttk.Button(botoes, text="Definir zona manual", command=zona_manual_click).pack(side="left", padx=6)

    # Zona completa (por ex. a manual) mas sem escolha: reavaliar as tentativas já gravadas, sem alinhar outra vez
    if resumo.get("zona_completa") and not resumo["escolhida"] and resumo["razao"] and can_edit:
        caixa_r = queue.Queue()

        def trabalhador_r(operator_id):
            try:
                caixa_r.put(reevaluate_run_with_zone(registration_run_id, operator_id, lambda p, t, txt: None))
            except Exception as e:
                print("Erro inesperado ao reavaliar:", e)
                caixa_r.put((False, None, f"Erro inesperado: {e}"))

        def ver_caixa_r():
            try:
                ok, res, erro = caixa_r.get_nowait()
            except queue.Empty:
                dialog.after(300, ver_caixa_r)
                return
            if not ok:
                estado_var.set("")
                reavaliar_button.configure(state="normal")
                fechar_button.configure(state="normal")
                messagebox.showerror("Reavaliar", erro, parent=dialog)
                return
            dialog.destroy()
            if on_model_created:
                on_model_created()
            texto = f"Escolhida: {res['escolhida'] or 'nenhuma'}\n\n{res['razao']}"
            if res["avisos_modelos_3d"]:
                texto += "\n\n" + "\n".join(res["avisos_modelos_3d"])
            messagebox.showinfo("Reavaliar", texto, parent=parent)

        def reavaliar_click():
            operator_id = get_or_create_operator_for_user(session_user_id)
            if operator_id is None:
                messagebox.showerror("Reavaliar", "Não foi possível identificar o operador da sessão.", parent=dialog)
                return
            reavaliar_button.configure(state="disabled")
            fechar_button.configure(state="disabled")
            estado_var.set("A reavaliar com a zona gravada… (alguns minutos)")
            threading.Thread(target=trabalhador_r, args=(operator_id,), daemon=True).start()
            ver_caixa_r()

        reavaliar_button = ttk.Button(botoes, text="Reavaliar com a zona gravada", command=reavaliar_click)
        reavaliar_button.pack(side="left", padx=6)

    attempts = get_run_attempts(registration_run_id)
    if attempts:
        ttk.Button(
            botoes, text=f"Ver as {len(attempts)} tentativas",
            command=lambda: _open_attempts_table(dialog, attempts, f"{title} · tentativas"),
        ).pack(side="left", padx=6)
    fechar_button = ttk.Button(botoes, text="Fechar", command=dialog.destroy)
    fechar_button.pack(side="left", padx=6)
    dialog.bind("<Escape>", lambda _e: dialog.destroy() if str(fechar_button["state"]) != "disabled" else None)
    dialog.protocol("WM_DELETE_WINDOW", lambda: dialog.destroy() if str(fechar_button["state"]) != "disabled" else None)
    # Enquanto se gravam os Modelos 3D a janela não fecha (a thread ainda precisa dela)


# Pop-up para definir a zona à mão (zona automática incompleta): z da crista e x dos dois planos, em LPS e mm,
# lidos na TC (Slicer: x_LPS = -x_RAS). Grava com método "manual"; depois é preciso alinhar outra vez.
def _open_manual_zone_popup(parent, registration_run_id, on_saved):
    contexto = get_run_zone_context(registration_run_id)
    if contexto is None:
        messagebox.showwarning("Zona manual", "Não foi possível ler a zona deste alinhamento.", parent=parent)
        return

    dialog = tk.Toplevel(parent)
    dialog.title("Definir zona manual")
    dialog.resizable(False, False)
    dialog.transient(parent)
    dialog.grab_set()

    frame = ttk.Frame(dialog, padding=14)
    frame.pack(fill="both", expand=True)

    texto = ("Valores marcados na TC, em LPS e mm (no Slicer, x_LPS = −x_RAS). A zona fica gravada como manual e "
             "o aviso fica registado. Depois de gravar, reavaliar o alinhamento: a escolha volta a ser calculada com esta zona, sem alinhar outra vez.")
    ttk.Label(frame, text=texto, wraplength=460, justify="left").grid(row=0, column=0, columnspan=2, sticky="w")

    dicas = []
    if contexto["meio_x_mm"] is not None and contexto["margem_mm"] is not None:
        meio, margem = contexto["meio_x_mm"], contexto["margem_mm"]
        dicas = [f"z entre {contexto['crista_z_min']:.0f} e {contexto['crista_z_max']:.0f}",
                 f"x < {meio - margem:.0f}  (meio do corpo: x = {meio:.0f})",
                 f"x > {meio + margem:.0f}  (meio do corpo: x = {meio:.0f})"]
    campos = []
    for i, rotulo in enumerate(["Crista ilíaca, z (mm):", "Plano direito, x (mm):", "Plano esquerdo, x (mm):"]):
        ttk.Label(frame, text=rotulo).grid(row=i + 1, column=0, sticky="w", pady=4, padx=(0, 10))
        entrada = ttk.Entry(frame, width=12)
        entrada.grid(row=i + 1, column=1, sticky="w", pady=4)
        if dicas:
            ttk.Label(frame, text=dicas[i], foreground="#6b7280").grid(row=i + 1, column=2, sticky="w", padx=(10, 0))
        campos.append(entrada)
    campos[0].focus_set()

    def ler(entrada, nome):
        try:
            return float(entrada.get().strip().replace(",", "."))
        except ValueError:
            messagebox.showwarning("Zona manual", f"Valor inválido em: {nome}.", parent=dialog)
            return None

    def gravar():
        z = ler(campos[0], "crista ilíaca")
        xd = ler(campos[1], "plano direito")
        xe = ler(campos[2], "plano esquerdo")
        if None in (z, xd, xe):
            return
        ok, mensagem = save_manual_zone(registration_run_id, z, xd, xe)
        if not ok:
            messagebox.showwarning("Zona manual", mensagem, parent=dialog)
            return
        dialog.destroy()
        messagebox.showinfo("Zona manual", mensagem + "\n\nAbre o resumo do alinhamento e carrega em \"Reavaliar com a zona gravada\" (não alinha outra vez).",
                            parent=parent)
        on_saved()  # só depois da mensagem: fecha a janela do resumo, que é o parent da mensagem

    botoes = ttk.Frame(frame)
    botoes.grid(row=4, column=0, columnspan=3, pady=(12, 0))
    ttk.Button(botoes, text="Gravar", command=gravar).pack(side="left", padx=6)
    ttk.Button(botoes, text="Cancelar", command=dialog.destroy).pack(side="left", padx=6)
    dialog.bind("<Escape>", lambda _e: dialog.destroy())


# Pop-up só de leitura com todas as tentativas (uma por receita) de um alinhamento e as métricas na zona.
# As falhas ficam a vermelho e a escolhida a verde.
def _open_attempts_table(parent, attempts, title):
    dialog = tk.Toplevel(parent)
    dialog.title(title)
    dialog.transient(parent)
    dialog.grab_set()

    # (coluna, título, largura, alinhamento)
    columns = (
        ("recipe", "Receita", 115, "w"),
        ("status", "Estado", 70, "center"),
        ("median", "Mediana na zona (mm)", 170, "e"),
        ("le2", "≤ 2 mm na zona (%)", 135, "e"),
        ("le5", "≤ 5 mm na zona (%)", 135, "e"),
        ("warnings", "Avisos", 380, "w"),
    )

    frame = ttk.Frame(dialog, padding=10)
    frame.pack(fill="both", expand=True)

    # Barra para andar para o lado (os avisos podem ser compridos); arrumada antes da tabela, para ficar por baixo
    xscroll = ttk.Scrollbar(frame, orient="horizontal")
    xscroll.pack(side="bottom", fill="x")

    table = ttk.Treeview(
        frame, columns=[c[0] for c in columns], show="headings",
        height=len(attempts), selectmode="browse", xscrollcommand=xscroll.set,
    )
    xscroll.configure(command=table.xview)
    for key, text, width, anchor in columns:
        table.heading(key, text=text)
        table.column(key, width=width, minwidth=width, anchor=anchor, stretch=(key == "warnings"))
    table.tag_configure("falha", foreground="#b91c1c")
    table.tag_configure("escolhida", foreground="#1a7f37")

    for recipe, status, median, le2, le5, warnings, is_selected in attempts:
        tags = ("falha",) if status == "falha" else ("escolhida",) if is_selected else ()
        table.insert(
            "", tk.END,
            values=(recipe, status, _numero(median, 2), _numero(le2, 1), _numero(le5, 1), warnings or ""),
            tags=tags,
        )
    table.pack(fill="both", expand=True)

    ttk.Button(dialog, text="Fechar", command=dialog.destroy).pack(pady=(0, 10))
    dialog.bind("<Escape>", lambda _e: dialog.destroy())


# Janela de confirmação, com o texto dado
def show_success(parent, message, title="Ação concluída com sucesso"):
    dialog = tk.Toplevel(parent)
    dialog.title(title)
    dialog.resizable(False, False)
    dialog.transient(parent)
    dialog.grab_set()

    tk.Label(
        dialog, text=message, fg="#1a7f37", font=(FONT_BODY[0], FONT_BODY[1], "bold"),
        wraplength=280, justify="left", padx=20, pady=15
    ).pack()

    ttk.Button(dialog, text="OK", command=dialog.destroy).pack(pady=(0, 15))
    dialog.bind("<Return>", lambda _e: dialog.destroy())


# Pop-up em que o utilizador altera a própria password (pede a atual e a nova duas vezes)
def open_change_password_popup(parent, user_id, on_changed):
    dialog = tk.Toplevel(parent)
    dialog.title("Alterar Password")
    dialog.resizable(False, False)
    dialog.transient(parent)
    dialog.grab_set()

    ttk.Label(dialog, text="Password atual:").grid(row=0, column=0, padx=10, pady=8, sticky="w")
    entry_current = ttk.Entry(dialog, width=28, show="*")
    entry_current.grid(row=0, column=1, padx=10, pady=8)

    ttk.Label(dialog, text="Nova password:").grid(row=1, column=0, padx=10, pady=8, sticky="w")
    entry_new = ttk.Entry(dialog, width=28, show="*")
    entry_new.grid(row=1, column=1, padx=10, pady=8)

    ttk.Label(dialog, text="Confirmar nova password:").grid(row=2, column=0, padx=10, pady=8, sticky="w")
    entry_confirm = ttk.Entry(dialog, width=28, show="*")
    entry_confirm.grid(row=2, column=1, padx=10, pady=8)

    def on_save():
        current_password = entry_current.get().strip()
        new_password = entry_new.get().strip()
        confirm_password = entry_confirm.get().strip()

        if not current_password or not new_password or not confirm_password:
            messagebox.showwarning("Alterar Password", "Preenche todos os campos.", parent=dialog)
            return

        if new_password != confirm_password:
            messagebox.showwarning("Alterar Password", "A nova password e a confirmação não são iguais.", parent=dialog)
            return

        if not is_valid_password(new_password):
            messagebox.showwarning(
                "Alterar Password",
                "A nova password tem de ter pelo menos 8 caracteres, incluindo maiúscula, minúscula e número.",
                parent=dialog,
            )
            return

        ok, error_message = change_own_password(user_id, current_password, new_password)
        if not ok:
            messagebox.showerror("Alterar Password", error_message, parent=dialog)
            return

        dialog.destroy()
        on_changed()

    ttk.Button(dialog, text="Guardar", command=on_save).grid(row=3, column=0, columnspan=2, pady=15)
