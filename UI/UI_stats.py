"""Ecrã Estatísticas: cartões e gráficos com os números de crc/stats.py."""
import tkinter as tk
from tkinter import ttk

from matplotlib.figure import Figure
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg

from crc.stats import get_stats
from UI.UI_utils import build_scrollable_frame
from UI.UI_theme import COLOR_SURFACE, COLOR_BORDER, COLOR_PRIMARY, COLOR_TEXT, COLOR_TEXT_MUTED, FONT_TITLE, FONT_BODY

# Cores da escolha (as mesmas da tabela dos alinhamentos e do resumo)
COR_CONSENSO = "#1a7f37"
COR_SEM_CONSENSO = "#f59e0b"
COR_SEM_ESCOLHA = "#b91c1c"
LIMITE_MEDIANA_MM = 2.0  # condição mínima: mediana na zona <= 2 mm (pipeline/selection.py)
ORDEM_METODOS = ["trim+curv", "trim", "gicp", "p2pl", "p2p"]


# Cria um cartão branco com contorno e título, e devolve o sítio onde se põe o conteúdo
def _cartao(parent, titulo):
    cartao = tk.Frame(parent, bg=COLOR_SURFACE, highlightbackground=COLOR_BORDER, highlightthickness=1,
                      padx=14, pady=12)
    tk.Label(cartao, text=titulo, bg=COLOR_SURFACE, fg=COLOR_PRIMARY, font=(FONT_BODY[0], 11, "bold"),
             anchor="w").pack(fill="x")
    return cartao


# Mete um gráfico do matplotlib dentro de um cartão
def _desenhar(cartao, figura):
    canvas = FigureCanvasTkAgg(figura, master=cartao)
    canvas.draw()
    canvas.get_tk_widget().pack(fill="both", expand=True, pady=(6, 0))


def _figura(largura, altura):
    figura = Figure(figsize=(largura, altura), dpi=100, facecolor=COLOR_SURFACE)
    return figura, figura.add_subplot(111)


def _aviso_vazio(cartao, texto):
    tk.Label(cartao, text=texto, bg=COLOR_SURFACE, fg=COLOR_TEXT_MUTED, font=(FONT_BODY[0], 10, "italic"),
             anchor="w", justify="left").pack(fill="x", pady=(10, 4))


# Ecrã das Estatísticas: totais, resultado da escolha automática, método escolhido e mediana na zona por caso.
# Só lê a base de dados (crc/stats.py). O botão Atualizar volta a calcular tudo.
def show_stats_page(parent):
    pagina = build_scrollable_frame(parent)

    def atualizar():
        for widget in parent.winfo_children():
            widget.destroy()
        show_stats_page(parent)

    cabecalho = ttk.Frame(pagina)
    cabecalho.pack(fill="x", pady=(0, 10))
    ttk.Label(cabecalho, text="Estatísticas", font=FONT_TITLE).pack(side="left")
    ttk.Button(cabecalho, text="Atualizar", command=atualizar).pack(side="right")

    dados = get_stats()
    if dados is None:
        ttk.Label(pagina, text="Não foi possível ler a base de dados.", foreground=COR_SEM_ESCOLHA).pack(anchor="w")
        return

    # 1) Faixa de totais
    t = dados["totais"]
    duracao = t["duracao_media_s"]
    duracao_txt = "—" if duracao is None else f"{int(duracao // 60)}:{int(round(duracao % 60)):02d}"
    faixa = tk.Frame(pagina, bg=COLOR_SURFACE, highlightbackground=COLOR_BORDER, highlightthickness=1)
    faixa.pack(fill="x", pady=(0, 12))
    totais = (
        ("Casos", f"{t['casos']}", f"{t['casos_ativos']} ativos"),
        ("Exames (TC · scan)", f"{t['tc']} · {t['scans']}", ""),
        ("Alinhamentos", f"{t['alinhamentos']}", "concluídos"),
        ("Tempo médio por alinhamento", duracao_txt, "min:s"),
    )
    for i, (rotulo, valor, nota) in enumerate(totais):
        faixa.columnconfigure(i, weight=1, uniform="totais")
        celula = tk.Frame(faixa, bg=COLOR_SURFACE, padx=16, pady=10)
        celula.grid(row=0, column=i, sticky="nsew")
        tk.Label(celula, text=rotulo, bg=COLOR_SURFACE, fg=COLOR_TEXT_MUTED, font=FONT_BODY, anchor="w").pack(fill="x")
        tk.Label(celula, text=valor, bg=COLOR_SURFACE, fg=COLOR_TEXT, font=(FONT_BODY[0], 20, "bold"),
                 anchor="w").pack(fill="x")
        if nota:
            tk.Label(celula, text=nota, bg=COLOR_SURFACE, fg=COLOR_TEXT_MUTED, font=(FONT_BODY[0], 9),
                     anchor="w").pack(fill="x")

    linha = ttk.Frame(pagina)
    linha.pack(fill="x", pady=(0, 12))
    linha.columnconfigure(0, weight=1, uniform="linha")
    linha.columnconfigure(1, weight=1, uniform="linha")

    # 2) Resultado da escolha automática: uma barra empilhada
    e = dados["escolha"]
    cartao = _cartao(linha, "Resultado da escolha automática")
    cartao.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
    total_escolha = e["com_consenso"] + e["sem_consenso"] + e["sem_escolha"]
    if total_escolha == 0:
        _aviso_vazio(cartao, "Ainda não há alinhamentos com escolha automática.")
    else:
        figura, eixo = _figura(5, 1.1)
        inicio = 0
        for valor, cor in ((e["com_consenso"], COR_CONSENSO), (e["sem_consenso"], COR_SEM_CONSENSO),
                           (e["sem_escolha"], COR_SEM_ESCOLHA)):
            if valor:
                eixo.barh(0, valor, left=inicio, color=cor, height=0.6)
            inicio += valor
        eixo.set_xlim(0, total_escolha)
        eixo.axis("off")
        figura.subplots_adjust(left=0.01, right=0.99, top=0.95, bottom=0.05)
        _desenhar(cartao, figura)
        legenda = tk.Frame(cartao, bg=COLOR_SURFACE)
        legenda.pack(fill="x", pady=(6, 0))
        for texto, valor, cor in (("Com consenso", e["com_consenso"], COR_CONSENSO),
                                  ("Sem consenso", e["sem_consenso"], COR_SEM_CONSENSO),
                                  ("Sem escolha", e["sem_escolha"], COR_SEM_ESCOLHA)):
            tk.Label(legenda, text="■", bg=COLOR_SURFACE, fg=cor, font=FONT_BODY).pack(side="left")
            tk.Label(legenda, text=f"{texto} {valor} ({100 * valor / total_escolha:.0f} %)", bg=COLOR_SURFACE,
                     fg=COLOR_TEXT, font=FONT_BODY).pack(side="left", padx=(2, 14))

    # 3) Método escolhido: barras horizontais por método fino
    metodos = dados["metodos"]
    cartao = _cartao(linha, "Método escolhido")
    cartao.grid(row=0, column=1, sticky="nsew", padx=(6, 0))
    if not metodos:
        _aviso_vazio(cartao, "Ainda não há tentativas escolhidas.")
    else:
        nomes = [m for m in ORDEM_METODOS if m in metodos] + sorted(m for m in metodos if m not in ORDEM_METODOS)
        valores = [metodos[m] for m in nomes]
        figura, eixo = _figura(5, 0.35 * len(nomes) + 0.5)
        eixo.barh(nomes, valores, color=COLOR_PRIMARY, height=0.6)
        eixo.invert_yaxis()
        for i, valor in enumerate(valores):
            eixo.text(valor, i, f" {valor}", va="center", fontsize=9, color=COLOR_TEXT)
        eixo.set_xlim(0, max(valores) * 1.15)
        eixo.xaxis.set_visible(False)
        for lado in ("top", "right", "bottom"):
            eixo.spines[lado].set_visible(False)
        eixo.tick_params(axis="y", labelsize=9, length=0)
        figura.tight_layout()
        _desenhar(cartao, figura)
        tk.Label(cartao, text="Conta o método fino (pca+X e fpfh+X juntos).", bg=COLOR_SURFACE,
                 fg=COLOR_TEXT_MUTED, font=(FONT_BODY[0], 9), anchor="w").pack(fill="x")

    # 4) Mediana na zona da escolhida, por caso, com a linha dos 2 mm
    medianas = dados["medianas"]
    cartao = _cartao(pagina, "Mediana na zona da tentativa escolhida, por caso")
    cartao.pack(fill="x")
    if not medianas:
        _aviso_vazio(cartao, "Ainda não há casos com tentativa escolhida.")
    else:
        casos = [caso for caso, _ in medianas]
        valores = [valor for _, valor in medianas]
        figura, eixo = _figura(10, 2.8)
        eixo.bar(casos, valores, color=COLOR_PRIMARY, width=0.6)
        eixo.axhline(LIMITE_MEDIANA_MM, color=COR_SEM_ESCOLHA, linestyle="--", linewidth=1)
        eixo.text(len(casos) - 0.5, LIMITE_MEDIANA_MM, " 2 mm (condição mínima)", color=COR_SEM_ESCOLHA,
                  fontsize=8, va="bottom", ha="right")
        eixo.set_ylim(0, max(LIMITE_MEDIANA_MM * 1.2, max(valores) * 1.15))
        eixo.set_ylabel("mm", fontsize=9)
        for lado in ("top", "right"):
            eixo.spines[lado].set_visible(False)
        eixo.tick_params(labelsize=9)
        figura.tight_layout()
        _desenhar(cartao, figura)
        tk.Label(cartao, text="Em cada caso conta o alinhamento mais recente com tentativa escolhida.",
                 bg=COLOR_SURFACE, fg=COLOR_TEXT_MUTED, font=(FONT_BODY[0], 9), anchor="w").pack(fill="x")
