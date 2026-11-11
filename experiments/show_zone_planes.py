r"""
figura da zona (versao atual do pipeline/zone.py): um corte coronal da tc e o esqueleto visto de frente, com os cortes desenhados.

- linha azul (horizontal): crista iliaca (fica o que esta acima)
- linhas vermelhas (verticais): planos sagitais pelo acromio (fica o que esta entre as duas)
- sombreado (escurecido): o que fica fora da zona
- pontos: ponta de fora da clavicula (A) ou bordo de dentro do acromio (A2), de cada lado

usa o pipeline/zone.py (os mesmos cortes que a app vai usar). so teste: nao entra na app nem na bd.
grava um png em --pasta_saida (dentro de assets/<caso>/).

uso:
  python -m experiments.show_zone_planes --ct <pasta da tc> --pasta_saida <assets\caso\experiments\landmarks_sem_mesa>
  opcional: --y <mm, LPS>  (o corte coronal; por omissao passa pelos ombros)
            --nome <nome>     (nome do png sem extensao, ex.: zona_planos_caso2; por omissao zona_planos_y<y>)
            --tese            (sem titulo geral, grava tambem PDF, para a tese; a legenda do latex explica)
"""
import argparse
import time
from pathlib import Path

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from pipeline.ct_io import listar_series, resumo_series, escolher_serie_superficie, ler_volume
from pipeline.surface import isolar_corpo
import pipeline.zone as zona_mod
from pipeline.zone import pecas_de_osso, encontrar_crista_iliaca, encontrar_acromios, LIMIAR_OSSO_HU

VERSAO = getattr(zona_mod, "VERSAO_ZONA", "?")


def pontos_dos_planos(acromio):
    """Para cada lado: (x, y, z) do ponto que deu o plano e o rótulo curto do método (A ou A2)."""
    pontos = {}
    for lado, v in acromio["lados"].items():
        if not v.get("valida"):
            continue
        if v.get("metodo_plano") == "clavícula":
            pontos[lado] = (v["info"]["ponta_fora"], "A")
        else:
            pontos[lado] = (v["a2"]["ponta_dentro"], "A2")
    return pontos


def mascara_fora(extent, forma, z_crista, x_dir, x_esq):
    """Imagem RGBA (preto semitransparente) que cobre o que fica fora da zona, na mesma grelha (z, x)."""
    nz, nx = forma
    xs = np.linspace(extent[0], extent[1], nx)
    zs = np.linspace(extent[2], extent[3], nz)
    X, Z = np.meshgrid(xs, zs)
    fora = np.zeros((nz, nx), dtype=bool)
    if z_crista is not None:
        fora |= Z < z_crista
    if x_dir is not None:
        fora |= X < x_dir
    if x_esq is not None:
        fora |= X > x_esq
    rgba = np.zeros((nz, nx, 4))
    rgba[..., 3] = np.where(fora, 0.6, 0.0)
    return rgba


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--ct", required=True)
    parser.add_argument("--pasta_saida", required=True)
    parser.add_argument("--y", type=float, default=None, help="y do corte coronal (mm, LPS); por omissão, pelos ombros")
    parser.add_argument("--nome", default=None, help="nome do PNG sem extensão")
    parser.add_argument("--tese", action="store_true", help="sem título geral e grava também PDF")
    args = parser.parse_args()

    inicio = time.time()
    uid, aviso = escolher_serie_superficie(resumo_series(args.ct))
    if uid is None:
        raise SystemExit(aviso)
    serie = listar_series(args.ct)[uid]
    volume = ler_volume(serie["ficheiros"])
    sem_mesa, _ = isolar_corpo(volume, limiar_hu=-500)
    # Os cortes calculam-se sem a mesa (como no find_landmarks); a figura mostra a TC original.
    rotulos, tabela, meio_x = pecas_de_osso(sem_mesa)
    crista = encontrar_crista_iliaca(sem_mesa, rotulos, tabela, meio_x)
    acromio = encontrar_acromios(sem_mesa, rotulos, tabela, meio_x)
    print(f"TC lida e cortes calculados em {time.time() - inicio:.0f} s")
    for a in crista["avisos"] + acromio["avisos"]:
        print(f"AVISO: {a}")

    z_crista = crista["z_mm"]
    x_dir = acromio.get("x_direita_mm")
    x_esq = acromio.get("x_esquerda_mm")
    pontos = pontos_dos_planos(acromio)
    print(f"Crista z = {z_crista}, plano direito x = {x_dir}, plano esquerdo x = {x_esq}")

    hu = volume["hu"]
    dz, dy, dx = volume["espacamento_mm"]
    x0, y0, z0 = volume["origem_mm"]
    nz, ny, nx = hu.shape
    extent = [x0 - dx / 2, x0 + (nx - 0.5) * dx, z0 - dz / 2, z0 + (nz - 0.5) * dz]
    # Cortes axiais direitos: coluna -> x, linha -> y, corte -> z (z sobe com o índice).

    if args.y is not None:
        y = args.y
    elif pontos:
        y = float(np.mean([p[0][1] for p in pontos.values()]))
    else:
        y = y0 + ny * dy / 2
    linha = int(np.clip(round((y - y0) / dy), 0, ny - 1))
    corte = hu[:, linha, :]
    osso = (sem_mesa["hu"] > LIMIAR_OSSO_HU).sum(axis=1)
    # Projeção do osso de frente: quantos cubinhos de osso há em cada (z, x), ao longo de y.

    sombra = mascara_fora(extent, (nz, nx), z_crista, x_dir, x_esq)

    fig, eixos = plt.subplots(1, 2, figsize=(9, 12), sharey=True)
    eixos[0].imshow(corte, cmap="gray", vmin=-160, vmax=240, origin="lower", extent=extent, aspect="equal")
    eixos[0].set_title(f"Corte coronal da TC em y = {y0 + linha * dy:.0f} mm")
    eixos[1].imshow(np.log1p(osso), cmap="bone", origin="lower", extent=extent, aspect="equal")
    eixos[1].set_title(f"Osso (> {LIMIAR_OSSO_HU} HU, sem mesa) visto de frente")

    for ax in eixos:
        # Sombreado como imagem por cima (zorder 2): escurece o que fica fora, visível em qualquer fundo.
        ax.imshow(sombra, origin="lower", extent=extent, aspect="equal", zorder=2, interpolation="nearest")
        if z_crista is not None:
            ax.axhline(z_crista, color="deepskyblue", lw=2, zorder=3, label=f"crista ilíaca (z = {z_crista:.0f})")
        for x, nome in ((x_dir, "direito"), (x_esq, "esquerdo")):
            if x is not None:
                ax.axvline(x, color="red", lw=2, zorder=3, label=f"plano {nome} (x = {x:.0f})")
        for lado, (p, metodo) in pontos.items():
            ax.plot(p[0], p[2], "o", color="yellow", ms=8, mec="black", zorder=4)
            # Rótulo para o lado de fora de cada ponto, para não se sobreporem.
            para_fora = -10 if p[0] < meio_x else 10
            ax.annotate(metodo, (p[0], p[2]), textcoords="offset points", xytext=(para_fora, 10),
                        ha="right" if para_fora < 0 else "left", color="yellow", fontsize=10,
                        fontweight="bold", zorder=4)
        ax.set_xlim(extent[0], extent[1])
        ax.set_ylim(extent[2], extent[3])
        ax.set_xlabel("x (mm, LPS)\n<- direita | esquerda ->")
    eixos[0].set_ylabel("z (mm)")
    eixos[0].legend(loc="lower right", fontsize=8)
    if args.tese:
        fig.tight_layout()
    else:
        fig.suptitle(f"Zona {VERSAO}: fica o que está acima da crista e entre os dois planos (escurecido = fora)")
        fig.tight_layout(rect=[0, 0, 1, 0.97])

    saida = Path(args.pasta_saida)
    saida.mkdir(parents=True, exist_ok=True)
    caminho = saida / (f"{args.nome}.png" if args.nome else f"zona_planos_y{y0 + linha * dy:.0f}.png")
    if caminho.exists():
        raise SystemExit(f"Já existe {caminho} - não sobrescrevo.")
    fig.savefig(caminho, dpi=150 if args.tese else 120)
    print(f"Gravado: {caminho}  (zona {VERSAO})")
    if args.tese:
        pdf = caminho.with_suffix(".pdf")
        fig.savefig(pdf)
        print(f"Gravado: {pdf}")


if __name__ == "__main__":
    main()
