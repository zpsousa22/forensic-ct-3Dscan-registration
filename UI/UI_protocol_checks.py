"""Bloco de perguntas do protocolo de aquisição, partilhado pelos pop-ups de CT e de Scan."""
import tkinter as tk
from tkinter import ttk

from crc.protocol_checks import get_checks


# Bloco de perguntas Sim/Não do protocolo, para usar nos pop-ups de CT e de Scan.
# Nenhuma resposta vem pré-selecionada: a resposta tem de ser deliberada.
# Responder "Sim" abre a caixa de nota; responder "Não" esconde-a.
class ProtocolChecksFrame(ttk.LabelFrame):
    def __init__(self, parent, media_type, **kwargs):
        super().__init__(parent, text="Registo do protocolo", **kwargs)
        self.columnconfigure(0, weight=1)
        self._linhas = {}
        self.media_type = None
        self.rebuild(media_type)

    # (Re)constrói as perguntas; usa-se também quando se troca de CT para Scan
    def rebuild(self, media_type):
        for widget in self.winfo_children():
            widget.destroy()
        self._linhas = {}
        self.media_type = media_type

        for indice, (codigo, pergunta) in enumerate(get_checks(media_type)):
            self._criar_pergunta(indice, codigo, pergunta)

    def _criar_pergunta(self, indice, codigo, pergunta):
        linha = ttk.Frame(self)
        linha.grid(row=indice * 2, column=0, sticky="ew", padx=8, pady=(6, 0))
        linha.columnconfigure(0, weight=1)

        ttk.Label(linha, text=pergunta, wraplength=300, justify="left").grid(
            row=0, column=0, sticky="w"
        )

        var = tk.StringVar(value="")  # vazio = ainda não respondeu
        botoes = ttk.Frame(linha)
        botoes.grid(row=0, column=1, sticky="e", padx=(10, 0))
        botao_sim = ttk.Radiobutton(
            botoes, text="Sim", value="sim", variable=var,
            command=lambda c=codigo: self._on_resposta(c),
        )
        botao_sim.pack(side="left")
        botao_nao = ttk.Radiobutton(
            botoes, text="Não", value="nao", variable=var,
            command=lambda c=codigo: self._on_resposta(c),
        )
        botao_nao.pack(side="left", padx=(8, 0))

        # A caixa de nota existe desde o início mas só aparece quando a resposta é "Sim"
        nota_frame = ttk.Frame(self)
        nota_frame.grid(row=indice * 2 + 1, column=0, sticky="ew", padx=(24, 8), pady=(2, 0))
        nota = tk.Text(nota_frame, height=2, width=42, wrap="word")
        nota.pack(fill="x")
        nota_frame.grid_remove()

        self._linhas[codigo] = {
            "var": var, "nota_frame": nota_frame, "nota": nota,
            "botoes": (botao_sim, botao_nao),
        }

    def _on_resposta(self, codigo):
        campos = self._linhas.get(codigo)
        if campos is None:
            return
        if campos["var"].get() == "sim":
            campos["nota_frame"].grid()
            campos["nota"].focus_set()
        else:
            campos["nota_frame"].grid_remove()

    # Devolve as respostas no formato que o insert_asset_with_media espera
    def get_values(self):
        respostas = {}
        for codigo, campos in self._linhas.items():
            respostas[codigo] = {
                "resposta": campos["var"].get(),
                "nota": campos["nota"].get("1.0", "end").strip(),
            }
        return respostas

    # Preenche o bloco a partir do que está na BD: {codigo: nota ou None}
    def set_values(self, valores):
        for codigo, campos in self._linhas.items():
            nota = valores.get(codigo)
            campos["nota"].delete("1.0", "end")
            if nota:
                campos["var"].set("sim")
                campos["nota"].insert("1.0", nota)
                campos["nota_frame"].grid()
            else:
                campos["var"].set("nao")
                campos["nota_frame"].grid_remove()

    # Bloqueia o bloco para só se poder ler (pop-up do protocolo).
    # Chamar DEPOIS do set_values: com a caixa de nota bloqueada já não se consegue escrever lá dentro.
    def set_read_only(self):
        for campos in self._linhas.values():
            for botao in campos["botoes"]:
                botao.state(["disabled"])
            campos["nota"].configure(state="disabled")
