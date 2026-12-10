r"""
figuras da tese (4.3): a zona de avaliacao em varios casos (osso visto de frente, com os cortes desenhados).

figuras:
  zona_extremos : CASO19 (a % do scan na zona mais baixa) e CASO16 (a mais alta)
  zona_simetria : CASO6 (um plano por simetria)
  zona_a2       : os casos com algum plano pela A2 (CASO4, 9, 12, 13, 16), para ver se o ponto esta no acromio
  todos         : todos os casos com zona completa na bd (menos --excluir), em folhas de 4 paineis, para ver quais falharam
  --casos CASOa,CASOb : so estes casos numa figura (zona_falhas), a que vai para a tese depois de veres os que falharam
  --por_caso    : uma imagem por caso (zona_CASOn.png) na pasta "Imagens Zonas" do projeto, para ver os planos de todos
                  os casos e perceber falhas. Grava cada imagem logo que o caso acaba e salta os que ja la estao
                  (se parar, e so voltar a correr). Usa --excluir CASO1,CASO2,CASO7 para incluir tambem os de zona manual.

- a zona de cada caso le-se da bd (ct_zone: os valores finais que a app usou, incluindo a simetria e a reserva).
- o osso (HU > limiar do zone.py, sem mesa) visto de frente mostra as claviculas, as omoplatas, as costelas e a bacia.
- pontos amarelos: o osso que deu cada plano (A = ponta de fora da clavicula; A2 = bordo de dentro do acromio),
  calculados com o pipeline/zone.py e so desenhados se coincidirem com o plano guardado na bd (±3 mm). um plano por
  simetria nao tem ponto: e o espelho do outro lado.
- linha azul: crista iliaca; linhas vermelhas: planos sagitais; escurecido: o que fica fora da zona.
- por baixo de cada painel: o metodo de cada plano.

so teste: nao entra na app nem na bd. so le a bd e a tc.
grava png e pdf em assets\resultados\figuras_zona\ com a data e a hora no nome (nunca sobrescreve) e copia para a
pasta Transferencias (Downloads) e para a pasta GRAFICOS FINAIS do projeto.

uso (na pasta do projeto; ~4 min por caso a ler a tc):
  python -m experiments.figura_zona_casos                 (as tres figuras)
  python -m experiments.figura_zona_casos --figura a2     (so uma: extremos, simetria, a2 ou todos)
  python -m experiments.figura_zona_casos --casos CASO4,CASO9    (so estes, figura zona_falhas)
"""
import argparse
import shutil
import time
from datetime import datetime
from pathlib import Path

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from config import get_connection
from crc.add_asset import get_assets_dir, get_project_root
from crc.utils import ASSET_TABLE, CT_TABLE, CASE_TABLE, CT_SERIES_TABLE, CT_ZONE_TABLE
from pipeline.ct_io import listar_series, ler_volume
from pipeline.surface import isolar_corpo
from pipeline.zone import pecas_de_osso, encontrar_acromios, LIMIAR_OSSO_HU

FIGURAS = [("zona_extremos", ["CASO19", "CASO16"]), ("zona_simetria", ["CASO6"]),
           ("zona_a2", ["CASO4", "CASO9", "CASO12", "CASO13", "CASO16"])]
NOMES_METODO = {"clavicula": "clavícula (A)", "omoplata": "omoplata (A2)", "simetria": "simetria", "manual": "manual", None: "—"}
MARGEM_ABAIXO_CRISTA_MM = 250
MARGEM_ACIMA_CABECA_MM = 40
LARGURA_X_MM = 520
TOLERANCIA_PONTO_MM = 3.0


def _ler_zona(cursor, caso):
    """A zona guardada do caso, com a pasta da TC e a série (a mesma da pele)."""
    cursor.execute(
        f"""
            SELECT z.complete, z.crest_z_mm, z.right_x_mm, z.left_x_mm, z.right_method, z.left_method,
                   z.midline_x_mm, z.head_z_mm, cs.series_uid, c.link
            FROM `{CT_ZONE_TABLE}` z
            JOIN `{CT_SERIES_TABLE}` cs ON cs.ct_series_id = z.ct_series_id
            JOIN `{CT_TABLE}` c         ON c.ct_id = cs.ct_id
            JOIN `{ASSET_TABLE}` a      ON a.asset_id = c.asset_id
            JOIN `{CASE_TABLE}` k       ON k.case_id = a.case_id
            WHERE k.process_number = %s
        """,
        (caso,),
    )
    linhas = cursor.fetchall()
    if len(linhas) != 1:
        raise SystemExit(f"{caso}: esperava 1 zona na ct_zone e ha {len(linhas)}.")
    zona = linhas[0]
    if not zona["complete"]:
        raise SystemExit(f"{caso}: a zona esta incompleta, nao se desenha.")
    return zona


def _osso_e_pontos(zona):
    """Le a tc do caso e devolve a projecao do osso de frente, a grelha (extent) e os pontos dos planos."""
    pasta = Path(get_project_root()) / zona["link"]
    series = listar_series(str(pasta))
    if zona["series_uid"] not in series:
        raise SystemExit("A serie da zona nao esta na pasta da TC.")
    volume = ler_volume(series[zona["series_uid"]]["ficheiros"])
    sem_mesa, _ = isolar_corpo(volume, limiar_hu=-500)
    rotulos, tabela, meio_x = pecas_de_osso(sem_mesa)
    acromio = encontrar_acromios(sem_mesa, rotulos, tabela, meio_x)

    dz, dy, dx = volume["espacamento_mm"]
    x0, y0, z0 = volume["origem_mm"]
    nz, ny, nx = volume["hu"].shape
    extent = [x0 - dx / 2, x0 + (nx - 0.5) * dx, z0 - dz / 2, z0 + (nz - 0.5) * dz]
    osso = np.log1p((sem_mesa["hu"] > LIMIAR_OSSO_HU).sum(axis=1))

    pontos = []
    for v in acromio["lados"].values():
        if not v.get("valida"):
            continue
        if v.get("metodo_plano") == "clavícula":
            pontos.append((v["info"]["ponta_fora"], "A"))
        else:
            pontos.append((v["a2"]["ponta_dentro"], "A2"))
    del volume, sem_mesa
    return osso, extent, pontos


def _pontos_que_coincidem(caso, zona, pontos):
    """Fica so com os pontos que batem com um dos planos guardados na bd (±3 mm)."""
    planos = (float(zona["right_x_mm"]), float(zona["left_x_mm"]))
    ficam = []
    for p, rotulo in pontos:
        if min(abs(p[0] - x) for x in planos) <= TOLERANCIA_PONTO_MM:
            ficam.append((p, rotulo))
        else:
            print(f"  {caso}: ponto {rotulo} em x = {p[0]:.1f} não coincide com os planos da BD ({planos[0]:.1f} / "
                  f"{planos[1]:.1f}); não desenho.")
    return ficam


def mascara_fora(extent, forma, z_crista, x_dir, x_esq):
    """Imagem RGBA (preto semitransparente) que cobre o que fica fora da zona, na mesma grelha (z, x)."""
    nz, nx = forma
    xs = np.linspace(extent[0], extent[1], nx)
    zs = np.linspace(extent[2], extent[3], nz)
    X, Z = np.meshgrid(xs, zs)
    fora = (Z < z_crista) | (X < x_dir) | (X > x_esq)
    rgba = np.zeros((nz, nx, 4))
    rgba[..., 3] = np.where(fora, 0.6, 0.0)
    return rgba


def desenhar_painel(ax, caso, zona, osso, extent, pontos, altura_mm, mostrar_legenda):
    z_crista = float(zona["crest_z_mm"])
    x_dir = float(zona["right_x_mm"])
    x_esq = float(zona["left_x_mm"])
    meio = float(zona["midline_x_mm"])
    ax.set_facecolor("black")
    ax.imshow(osso, cmap="bone", origin="lower", extent=extent, aspect="equal")
    sombra = mascara_fora(extent, osso.shape, z_crista, x_dir, x_esq)
    ax.imshow(sombra, origin="lower", extent=extent, aspect="equal", zorder=2, interpolation="nearest")
    ax.axhline(z_crista, color="deepskyblue", lw=2, zorder=3, label="crista ilíaca")
    ax.axvline(x_dir, color="red", lw=2, zorder=3, label="planos sagitais")
    ax.axvline(x_esq, color="red", lw=2, zorder=3)
    for p, rotulo in pontos:
        ax.plot(p[0], p[2], "o", color="yellow", ms=8, mec="black", zorder=4)
        para_fora = -10 if p[0] < meio else 10
        ax.annotate(rotulo, (p[0], p[2]), textcoords="offset points", xytext=(para_fora, 10),
                    ha="right" if para_fora < 0 else "left", color="yellow", fontsize=10, fontweight="bold",
                    zorder=4)
    topo = float(zona["head_z_mm"]) + MARGEM_ACIMA_CABECA_MM
    ax.set_xlim(meio - LARGURA_X_MM / 2, meio + LARGURA_X_MM / 2)
    ax.set_ylim(topo - altura_mm, topo)
    ax.set_yticks([])
    ax.set_title(caso)
    ax.set_xlabel(f"x (mm)\ndireito: {NOMES_METODO.get(zona['right_method'], zona['right_method'])}  |  "
                  f"esquerdo: {NOMES_METODO.get(zona['left_method'], zona['left_method'])}", fontsize=9)
    if mostrar_legenda:
        ax.legend(loc="lower right", fontsize=7)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--pasta_saida", default=str(Path(get_assets_dir()) / "resultados" / "figuras_zona"))
    parser.add_argument("--figura", choices=["extremos", "simetria", "a2", "todos"], default=None,
                        help="so esta figura (por omissao, extremos, simetria e a2)")
    parser.add_argument("--casos", default=None, help="so estes casos, numa figura zona_falhas (ex.: CASO4,CASO9)")
    parser.add_argument("--excluir", default="CASO1,CASO2,CASO7,CASO15",
                        help="casos que nao entram em --figura todos")
    parser.add_argument("--por_caso", action="store_true",
                        help="uma imagem por caso na pasta Imagens Zonas (salta os que ja la estao)")
    args = parser.parse_args()
    if args.casos:
        figuras = [("zona_falhas", [c.strip() for c in args.casos.split(",") if c.strip()])]
    elif args.figura == "todos" or args.por_caso:
        figuras = None  # preenche-se depois de ler a bd
    else:
        figuras = [(n, g) for n, g in FIGURAS if args.figura is None or n == f"zona_{args.figura}"]
        casos = list(dict.fromkeys(c for _, grupo in figuras for c in grupo))

    conn = get_connection()
    if conn is None:
        raise SystemExit("Não foi possível ligar à base de dados.")
    cursor = conn.cursor(dictionary=True)
    try:
        if figuras is None:
            excluir = {c.strip() for c in args.excluir.split(",") if c.strip()}
            cursor.execute(
                f"""
                    SELECT k.process_number AS caso
                    FROM `{CT_ZONE_TABLE}` z
                    JOIN `{CT_SERIES_TABLE}` cs ON cs.ct_series_id = z.ct_series_id
                    JOIN `{CT_TABLE}` c         ON c.ct_id = cs.ct_id
                    JOIN `{ASSET_TABLE}` a      ON a.asset_id = c.asset_id
                    JOIN `{CASE_TABLE}` k       ON k.case_id = a.case_id
                    WHERE z.complete = 1
                """
            )
            todos = sorted({linha["caso"] for linha in cursor.fetchall() if linha["caso"] not in excluir},
                           key=lambda c: int("".join(ch for ch in c if ch.isdigit()) or 0))
            figuras = [(f"zona_todos_{i // 4 + 1}", todos[i:i + 4]) for i in range(0, len(todos), 4)]
            casos = todos
            print(f"Casos com zona completa: {', '.join(todos)}")
        elif args.casos:
            casos = figuras[0][1]
        zonas = {caso: _ler_zona(cursor, caso) for caso in casos}
    finally:
        cursor.close()
        conn.close()

    altura = max(float(z["head_z_mm"]) + MARGEM_ACIMA_CABECA_MM - (float(z["crest_z_mm"]) - MARGEM_ABAIXO_CRISTA_MM)
                 for z in zonas.values())
    if args.por_caso:
        # Uma imagem por caso, gravada logo que o caso acaba (nao fica tudo na memoria); salta as que ja existem
        pasta = Path(get_project_root()) / "Imagens Zonas"
        pasta.mkdir(parents=True, exist_ok=True)
        for caso in casos:
            png = pasta / f"zona_{caso}.png"
            if png.exists():
                print(f"{caso}: já existe {png.name}, salto.")
                continue
            inicio = time.time()
            z = zonas[caso]
            osso, extent, pontos = _osso_e_pontos(z)
            pontos = _pontos_que_coincidem(caso, z, pontos)
            fig, ax = plt.subplots(1, 1, figsize=(5.5, 9))
            desenhar_painel(ax, caso, z, osso, extent, pontos, altura, mostrar_legenda=True)
            fig.tight_layout()
            fig.savefig(png, dpi=150)
            plt.close(fig)
            print(f"{caso}: gravado {png} ({time.time() - inicio:.0f} s; planos {z['right_method']} / {z['left_method']})")
        print(f"Imagens em {pasta}")
        return

    dados = {}
    for caso in casos:
        inicio = time.time()
        osso, extent, pontos = _osso_e_pontos(zonas[caso])
        z = zonas[caso]
        print(f"{caso}: TC lida e osso calculado em {time.time() - inicio:.0f} s; crista z = {float(z['crest_z_mm']):.1f}, "
              f"planos x = {float(z['right_x_mm']):.1f} / {float(z['left_x_mm']):.1f} "
              f"({z['right_method']} / {z['left_method']})")
        dados[caso] = (osso, extent, _pontos_que_coincidem(caso, z, pontos))

    saida = Path(args.pasta_saida)
    saida.mkdir(parents=True, exist_ok=True)
    carimbo = datetime.now().strftime("%Y-%m-%d_%Hh%M")
    transferencias = Path.home() / "Downloads"
    finais = Path(get_project_root()) / "GRAFICOS FINAIS"  # onde ficam as figuras finais da tese
    finais.mkdir(parents=True, exist_ok=True)
    for nome_fig, grupo in figuras:
        fig, eixos = plt.subplots(1, len(grupo), figsize=(3.8 * len(grupo), 8), squeeze=False)
        for i, caso in enumerate(grupo):
            osso, extent, pontos = dados[caso]
            desenhar_painel(eixos[0][i], caso, zonas[caso], osso, extent, pontos, altura,
                            mostrar_legenda=(i == len(grupo) - 1))
        fig.tight_layout()
        png, pdf = saida / f"{nome_fig}_{carimbo}.png", saida / f"{nome_fig}_{carimbo}.pdf"
        if png.exists() or pdf.exists():
            raise SystemExit(f"Já existe {png.name} - não sobrescrevo.")
        fig.savefig(png, dpi=150)
        fig.savefig(pdf)
        plt.close(fig)
        print(f"Gravado: {png}\nGravado: {pdf}")
        shutil.copy2(png, finais / png.name)
        shutil.copy2(pdf, finais / pdf.name)
        print(f"Copiado para: {finais}")
        if transferencias.is_dir():
            shutil.copy2(png, transferencias / png.name)
            shutil.copy2(pdf, transferencias / pdf.name)
            print(f"Copiado para: {transferencias}")
        else:
            print(f"Pasta {transferencias} não encontrada; não copiei.")


if __name__ == "__main__":
    main()
