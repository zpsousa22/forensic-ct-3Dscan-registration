r"""
teste da zona v1 (tema b, passo 3): a crista iliaca encontra-se sozinha no osso da tc?

le a tc (a mesma serie que a app escolhe), parte o osso em pecas e imprime a tabela das maiores.
na peca do eixo do corpo (coluna + bacia + femures) mede a largura do osso para cada lado,
corte a corte, e procura o topo da zona larga de baixo (bacia) antes da coluna lombar estreita.

grava:
- perfil_largura_<limiar>HU.csv: o perfil todo (z, esquerda, direita), para ver num grafico
- ossos_crista_<limiar>HU.stl: o osso do eixo de 150 mm abaixo da crista ate ao corte (o topo da imagem = o corte)
- clavicula_esquerda.stl / clavicula_direita.stl: a clavicula separada dentro da peca do braco
- ombro_peca_<n>.stl (uma por peca que passa pela altura dos ombros) e ombro_eixo.stl: para ver no slicer o que e cada peca

antes de procurar osso tira a mesa, o saco e os apoios com o isolar_corpo (o mesmo que a app usa para a pele).
se um ficheiro ja existir, nao o grava outra vez (mas corre e imprime tudo).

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
from pipeline.surface import extrair_pele, isolar_corpo
from pipeline.zone import (pecas_de_osso, encontrar_crista_iliaca, indice_para_lps,
                           encontrar_acromios, encontrar_metal, avisos_metal,
                           LIMIAR_OSSO_HU, FRACAO_LARGO, LIMIAR_METAL_HU)

JANELA_MM = (-150, 100)
# O perfil impresso vai de 150 mm abaixo a 100 mm acima da crista; o STL só até à crista.


def exportar_mascara(volume, mascara, caixa, caminho):
    """Grava em STL (LPS) uma máscara recortada (com a caixa de onde veio)."""
    recorte = np.pad(mascara.astype(np.float32), 1)
    pequeno = dict(volume)
    pequeno["hu"] = recorte
    pequeno["origem_mm"] = indice_para_lps(volume, caixa[0].start - 1, caixa[1].start - 1,
                                           caixa[2].start - 1)[0].tolist()
    vertices, faces, _ = extrair_pele(pequeno, limiar_hu=0.5, passo=1)
    trimesh.Trimesh(vertices, faces, process=False).export(caminho)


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

    inicio = time.time()
    uid, aviso = escolher_serie_superficie(resumo_series(args.ct))
    if uid is None:
        raise SystemExit(aviso)
    serie = listar_series(args.ct)[uid]
    print(f"Série: {serie['descricao']} ({len(serie['ficheiros'])} cortes)" + (f" | AVISO: {aviso}" if aviso else ""))
    volume = ler_volume(serie["ficheiros"])
    print(f"TC lida em {time.time() - inicio:.0f} s")

    inicio = time.time()
    volume, info = isolar_corpo(volume, limiar_hu=-500)
    print(f"Mesa, saco e apoios tirados (isolar_corpo) em {time.time() - inicio:.0f} s: "
          f"{info['cubinhos_removidos']:,} cubinhos removidos")

    inicio = time.time()
    rotulos, tabela, meio_x = pecas_de_osso(volume, limiar_osso_hu=args.limiar_osso)
    crista = encontrar_crista_iliaca(volume, rotulos, tabela, meio_x, fracao_largo=args.fracao_largo)
    print(f"Osso > {args.limiar_osso:.0f} HU partido em peças e perfil medido em {time.time() - inicio:.0f} s "
          f"| meio do corpo x = {meio_x:.0f} mm")

    print()
    acromio = encontrar_acromios(volume, rotulos, tabela, meio_x)
    pecas_braco = {v["peca"]["peca"] for v in acromio["lados"].values() if v.get("valida")}
    print(" peça | volume cm3 | altura mm | largura mm | prof. mm | z baixo | z topo | lado     | meio")
    for l in tabela:
        marca = "   <<< eixo" if l["peca"] == crista["peca_eixo"] else ("   <<< ombro" if l["peca"] in pecas_braco else "")
        print(f"{l['peca']:5d} | {l['volume_cm3']:10.0f} | {l['altura_mm']:9.0f} | {l['largura_mm']:10.0f} | "
              f"{l['profundidade_mm']:8.0f} | {l['z_baixo_mm']:7.0f} | {l['z_topo_mm']:6.0f} | {l['lado']:8s} | "
              f"{'sim' if l['atravessa_meio'] else '   '}{marca}")
    print()

    p = crista["perfil"]
    saida.mkdir(parents=True, exist_ok=True)
    if saida_csv.exists():
        print(f"Já existe {saida_csv} - não gravo outra vez.")
    else:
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

    if crista["encontrada"]:
        mostrar_crista(crista, volume, rotulos, saida_stl)
    mostrar_acromio(acromio, crista, meio_x, volume, rotulos, saida)
    exportar_pecas_do_ombro(volume, rotulos, tabela, crista, saida)

    print("\n=== Metal (> {:.0f} HU) ===".format(LIMIAR_METAL_HU))
    zonas = encontrar_metal(volume, tabela)
    if not zonas:
        print("Sem metal.")
    for zona in zonas:
        print(f"  metal entre {zona['fracao_inicio']:.0%} e {zona['fracao_fim']:.0%} do corpo ({zona['voxeis']} cubinhos)")
    for a in avisos_metal(zonas):
        print(f"AVISO: {a}")


def exportar_pecas_do_ombro(volume, rotulos, tabela, crista, saida):
    """Um STL por cada peça que passa pela altura dos ombros (75-95 % do corpo), e a parte da peça do eixo
    a essa altura. Só para olhar no Slicer e saber o que é cada peça (clavícula, omoplata, úmero, costelas)."""
    z_pes, z_cabeca = crista["z_pes_mm"], crista["z_cabeca_mm"]
    z_min = z_pes + 0.75 * (z_cabeca - z_pes)
    z_max = z_pes + 0.95 * (z_cabeca - z_pes)
    print(f"\n=== Peças à altura dos ombros (75-95 % do corpo: z {z_min:.0f} a {z_max:.0f}) ===")
    for l in tabela:
        if l["z_topo_mm"] < z_min or l["z_baixo_mm"] > z_max or l["volume_cm3"] < 5:
            continue
        # Menos de 5 cm3 = grãos e ossinhos soltos; não ajudam a perceber o ombro.
        eixo = l["peca"] == crista["peca_eixo"]
        caminho = saida / ("ombro_eixo.stl" if eixo else f"ombro_peca_{l['peca']}.stl")
        print(f"  peça {l['peca']:5d}{' (eixo)' if eixo else ''}: {l['volume_cm3']:.0f} cm3, lado {l['lado']}, "
              f"largura {l['largura_mm']:.0f}, prof. {l['profundidade_mm']:.0f}, z {l['z_baixo_mm']:.0f} a {l['z_topo_mm']:.0f}"
              f" -> {caminho.name}")
        if caminho.exists():
            continue
        if eixo:
            exportar_osso(volume, rotulos, l["peca"], z_min, z_max, caminho)
        else:
            exportar_osso(volume, rotulos, l["peca"], l["z_baixo_mm"] - 1, l["z_topo_mm"] + 1, caminho)
    print("No Slicer: abre os ombro_*.stl com cores diferentes e diz o que é cada um.")


def mostrar_crista(crista, volume, rotulos, saida_stl):
    def mm(z):
        return "não encontrado" if z is None else f"{z:.0f} mm"
    dif = crista["diferenca_mm"]
    print(f"\nTopo da crista: esquerda z = {mm(crista['z_esquerda_mm'])}, direita z = {mm(crista['z_direita_mm'])}"
          + (f" (diferença {dif:.0f} mm)" if dif is not None else ""))
    print(f"Corte axial da zona: z = {crista['z_mm']:.0f} mm = {crista['fracao_do_corpo']:.1%} do comprimento do corpo "
          f"(a mais alta; fica o que está acima)")
    print("No Slicer: o S de um ponto é igual a este z. Vai ao corte axial com S = esse valor.")

    if saida_stl.exists():
        print(f"Já existe {saida_stl} - não gravo outra vez.")
    else:
        exportar_osso(volume, rotulos, crista["peca_eixo"],
                      crista["z_mm"] + JANELA_MM[0], crista["z_mm"], saida_stl)
        print(f"Gravado: {saida_stl}")


def mostrar_acromio(acromio, crista, meio_x, volume, rotulos, saida):
    print("\n=== Acrómio (cortes sagitais, watershed) ===")
    for a in acromio["avisos"]:
        print(f"AVISO: {a}")
    for lado, v in acromio["lados"].items():
        print(f"  {lado}:")
        for t in v["tentativas"]:
            peca, info = t["peca"], t["info"]
            fronteira = info["espessura_fronteira_mm"]
            fx, fy, fz = info["ponta_fora"]
            print(f"    peça {peca['peca']} ({peca['volume_cm3']:.0f} cm3, chega a {peca['distancia_meio_mm']:.0f} mm do meio), "
                  f"{info['metodo']}: bocado {info['volume_cm3']:.0f} cm3, {info['comprimento_mm']:.0f} mm "
                  f"({info['fracao_comprimento']:.1%} do corpo), alongamento {info['alongamento']:.2f}"
                  + (f", fronteira {fronteira:.1f} mm" if fronteira is not None else "")
                  + (" -> É CLAVÍCULA" if t["valida"] else " -> rejeitado: " + "; ".join(t["problemas"])))
        if v.get("metodo_plano") == "acrómio pela omoplata (A2)":
            a2, om = v["a2"], v["omoplata"]
            print(f"    A2: omoplata = peça {om['peca']} ({om['volume_cm3']:.0f} cm3, {om['altura_mm']:.0f} mm de altura); "
                  f"acrómio {a2['volume_cm3']:.0f} cm3, bordo de dentro x = {a2['x_mm']:.0f} "
                  f"(a {a2['distancia_meio_mm']:.0f} mm do meio), ponta de fora a {a2['ponta_fora_mm']:.0f} mm")
            caminho = saida / f"acromio_{lado}.stl"
            if not caminho.exists():
                exportar_mascara(volume, a2["mascara"], om["caixa"], caminho)
                print(f"    Gravado: {caminho}")
            continue
        if not v["valida"]:
            continue
        info = v["info"]
        a2 = v.get("comparacao_a2")
        if a2 is not None:
            print(f"    comparação: A2 (acrómio pela omoplata) daria x = {a2['x_mm']:.0f} "
                  f"(a {a2['distancia_meio_mm']:.0f} mm do meio) -> diferença para a clavícula "
                  f"{abs(a2['x_mm'] - info['x_mm']):.0f} mm")
            caminho = saida / f"acromio_{lado}.stl"
            if not caminho.exists():
                exportar_mascara(volume, a2["mascara"], v["caixa"], caminho)
                print(f"    Gravado: {caminho} (para comparar com a clavícula)")
        fx, fy, fz = info["ponta_fora"]
        print(f"    ponta de dentro a {info['distancia_meio_dentro_mm']:.0f} mm do meio; ponta de fora: x = {fx:.0f}, "
              f"y = {fy:.0f}, z = {fz:.0f} ({info['fracao_corpo']:.0%} do corpo), a {info['distancia_meio_mm']:.0f} mm do meio")
        caminho = saida / f"clavicula_{lado}.stl"
        if caminho.exists():
            print(f"    Já existe {caminho} - não gravo outra vez.")
        else:
            exportar_mascara(volume, v["clavicula"], v["caixa"], caminho)
            print(f"    Gravado: {caminho}")
    if acromio["encontrado"]:
        xd, xe = acromio["x_direita_mm"], acromio["x_esquerda_mm"]
        print(f"Planos sagitais: x = {xd:.0f} (direita, {acromio['lados']['direita']['metodo_plano']}) e "
              f"x = {xe:.0f} (esquerda, {acromio['lados']['esquerda']['metodo_plano']}); "
              f"fica o que está entre os dois ({abs(xe - xd):.0f} mm)")
    else:
        print("Acrómio NÃO encontrado dos dois lados.")
    print("No Slicer: x positivo aparece como L (esquerda) e x negativo como R (direita), com o mesmo número. "
          "Abre os clavicula_*.stl com os ombro_peca_*.stl e vê se cada um é só a clavícula e se acaba no acrómio.")

if __name__ == "__main__":
    main()
