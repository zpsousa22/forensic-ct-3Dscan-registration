r"""
teste da zona v1 (tema b, passo 3): a crista iliaca encontra-se sozinha no osso da tc?

le a tc (a mesma serie que a app escolhe), parte o osso em pecas e imprime a tabela das maiores.
na peca do eixo do corpo (coluna + bacia + femures) mede a largura do osso para cada lado,
corte a corte, e procura o topo da zona larga de baixo (bacia) antes da coluna lombar estreita.

grava:
- perfil_largura_<limiar>HU.csv: o perfil todo (z, esquerda, direita), para ver num grafico
- ossos_crista_<limiar>HU.stl: o osso do eixo de 150 mm abaixo da crista ate ao corte (o topo da imagem = o corte)

e so teste: nao entra na app nem na bd. tudo o que grava fica em --pasta_saida (dentro de assets/<caso>/).

uso:
  python -m experiments.find_landmarks --ct <pasta da tc> --pasta_saida <assets\caso\experiments\landmarks>
  opcional: --limiar_osso 150 | --fracao_largo 0.6
"""
import argparse
import time
from pathlib import Path

import numpy as np
import trimesh

from pipeline.ct_io import listar_series, resumo_series, escolher_serie_superficie, ler_volume
from pipeline.surface import extrair_pele
from pipeline.zone import (pecas_de_osso, encontrar_crista_iliaca, indice_para_lps,
                           LIMIAR_OSSO_HU, FRACAO_LARGO)

JANELA_MM = (-150, 100)
# O perfil impresso vai de 150 mm abaixo a 100 mm acima da crista; o STL só até à crista.


def exportar_osso(volume, rotulos, peca, z_min, z_max, caminho):
    """Grava em STL (LPS) a superfície da peça entre z_min e z_max. Recorta à volta para ser rápido."""
    z_cortes = indice_para_lps(volume, np.arange(rotulos.shape[0]), 0, 0)[:, 2]
    ks = np.where((z_cortes >= z_min) & (z_cortes <= z_max))[0]
    mascara = rotulos[ks.min():ks.max() + 1] == peca
    _, l, c = np.nonzero(mascara)
    l0, c0 = l.min(), c.min()
    recorte = np.pad(mascara[:, l0:l.max() + 1, c0:c.max() + 1].astype(np.float32), 1)
    # Uma borda de zeros à volta para a superfície fechar.

    pequeno = dict(volume)
    pequeno["hu"] = recorte
    pequeno["origem_mm"] = indice_para_lps(volume, ks.min() - 1, l0 - 1, c0 - 1)[0].tolist()
    # O canto do recorte passa a ser a origem: o extrair_pele põe tudo no sítio certo.
    vertices, faces, _ = extrair_pele(pequeno, limiar_hu=0.5, passo=2)
    trimesh.Trimesh(vertices, faces, process=False).export(caminho)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--ct", required=True, help="pasta da TC do caso (ex.: assets\\CASO1_9\\CT\\...)")
    parser.add_argument("--pasta_saida", required=True)
    parser.add_argument("--limiar_osso", type=float, default=LIMIAR_OSSO_HU)
    parser.add_argument("--fracao_largo", type=float, default=FRACAO_LARGO)
    args = parser.parse_args()

    sufixo = f"{args.limiar_osso:.0f}HU_rel{args.fracao_largo:.2f}"
    saida = Path(args.pasta_saida)
    saida_stl = saida / f"ossos_crista_{sufixo}.stl"
    saida_csv = saida / f"perfil_largura_{sufixo}.csv"
    for caminho in (saida_stl, saida_csv):
        if caminho.exists():
            raise SystemExit(f"Já existe {caminho} - não sobrescrevo.")

    inicio = time.time()
    uid, aviso = escolher_serie_superficie(resumo_series(args.ct))
    if uid is None:
        raise SystemExit(aviso)
    serie = listar_series(args.ct)[uid]
    print(f"Série: {serie['descricao']} ({len(serie['ficheiros'])} cortes)" + (f" | AVISO: {aviso}" if aviso else ""))
    volume = ler_volume(serie["ficheiros"])
    print(f"TC lida em {time.time() - inicio:.0f} s")

    inicio = time.time()
    rotulos, tabela, meio_x = pecas_de_osso(volume, limiar_osso_hu=args.limiar_osso)
    crista = encontrar_crista_iliaca(volume, rotulos, tabela, meio_x, fracao_largo=args.fracao_largo)
    print(f"Osso > {args.limiar_osso:.0f} HU partido em peças e perfil medido em {time.time() - inicio:.0f} s "
          f"| meio do corpo x = {meio_x:.0f} mm")

    print()
    print(" peça | volume cm3 | altura mm | largura mm | z baixo | z topo | lado     | meio")
    for l in tabela:
        print(f"{l['peca']:5d} | {l['volume_cm3']:10.0f} | {l['altura_mm']:9.0f} | {l['largura_mm']:10.0f} | "
              f"{l['z_baixo_mm']:7.0f} | {l['z_topo_mm']:6.0f} | {l['lado']:8s} | {'sim' if l['atravessa_meio'] else ''}"
              + ("   <<< eixo" if l["peca"] == crista["peca_eixo"] else ""))
    print()

    p = crista["perfil"]
    saida.mkdir(parents=True, exist_ok=True)
    np.savetxt(saida_csv, np.column_stack([p["z_mm"], p["fracao_corpo"], p["esquerda_mm"], p["direita_mm"]]),
               delimiter=";", fmt="%.3f", header="z_mm;fracao_corpo;esquerda_mm;direita_mm", comments="")
    print(f"Gravado: {saida_csv}")

    for a in crista["avisos"]:
        print(f"AVISO: {a}")
    if not crista["encontrada"]:
        print("Crista ilíaca NÃO encontrada. Perfil de 20 em 20 mm, para ver onde está a bacia:")
        centro, passo = None, 20
    else:
        centro, passo = crista["z_mm"], 10

    ref, lim = crista["referencia_mm"], crista["limiar_mm"]
    print(f"\nCorpo: pés z = {crista['z_pes_mm']:.0f}, crânio z = {crista['z_cabeca_mm']:.0f} "
          f"({crista['z_cabeca_mm'] - crista['z_pes_mm']:.0f} mm)")
    print(f"Bacia de referência (50-55 % do corpo): esquerda {ref['esquerda']:.0f} mm, direita {ref['direita']:.0f} mm "
          f"-> largo = esquerda >= {lim['esquerda']:.0f} mm, direita >= {lim['direita']:.0f} mm ({args.fracao_largo:.0%})")
    print("\nLargura do osso do eixo para cada lado do meio (mm e fração da bacia de referência):")
    print("  z mm | % corpo | esquerda      | direita")
    for z0 in np.arange(np.floor(p["z_mm"].min()), p["z_mm"].max(), passo):
        if centro is not None and not (centro + JANELA_MM[0] <= z0 <= centro + JANELA_MM[1]):
            continue
        i = int(np.argmin(np.abs(p["z_mm"] - z0)))
        marca = "   <<< crista" if centro is not None and abs(p["z_mm"][i] - centro) < passo / 2 else ""
        fe = p["esquerda_mm"][i] / ref["esquerda"] if ref["esquerda"] else 0
        fd = p["direita_mm"][i] / ref["direita"] if ref["direita"] else 0
        print(f"{p['z_mm'][i]:6.0f} | {p['fracao_corpo'][i]:6.0%}  | {p['esquerda_mm'][i]:4.0f} ({fe:4.2f}) | "
              f"{p['direita_mm'][i]:4.0f} ({fd:4.2f}){marca}")

    if not crista["encontrada"]:
        return

    def mm(z):
        return "não encontrado" if z is None else f"{z:.0f} mm"
    dif = crista["diferenca_mm"]
    print(f"\nTopo da crista: esquerda z = {mm(crista['z_esquerda_mm'])}, direita z = {mm(crista['z_direita_mm'])}"
          + (f" (diferença {dif:.0f} mm)" if dif is not None else ""))
    print(f"Corte axial da zona: z = {crista['z_mm']:.0f} mm = {crista['fracao_do_corpo']:.1%} do comprimento do corpo "
          f"(a mais alta; fica o que está acima)")
    print("No Slicer: o S de um ponto é igual a este z. Vai ao corte axial com S = esse valor.")

    exportar_osso(volume, rotulos, crista["peca_eixo"],
                  crista["z_mm"] + JANELA_MM[0], crista["z_mm"], saida_stl)
    print(f"Gravado: {saida_stl}")


if __name__ == "__main__":
    main()
