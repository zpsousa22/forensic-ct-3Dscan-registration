r"""
teste da zona v2 (ver claude/Zona_v2_Plano.md): o que mudaria nos planos sagitais com as 2 verificacoes novas.

no caso8 (autopsiado) a v1 tomou um bocado do esterno pela clavicula direita: a peca atravessava o meio,
foi a primeira da fila e passou os testes de barra e de comprimento. a v2 junta 2 verificacoes a cada peca:
  (a) a ponta de fora fica do lado certo do meio (direita: x < meio; esquerda: x > meio)
  (b) a ponta de fora fica a altura dos ombros (JANELA_OMBRO, a mesma janela das pecas: 75-95 % do corpo)
sem numeros novos. se uma peca falhar, passa-se a seguinte (como na v1); se nenhuma servir, A2 (como na v1).

para cada lado mostra TODAS as pecas candidatas, pela ordem em que a v1 as tenta, com os testes da v1 e os
2 novos, e qual seria escolhida na v1 e na v2. no fim: os planos v1 e v2 lado a lado e se a zona muda.

so le a tc e imprime no terminal: nao grava ficheiros, nao mexe na bd nem no pipeline/zone.py.

uso (na pasta do projeto; uma ou varias tc, ~2-3 min cada):
  python -m experiments.zone_v2_check --ct <pasta da tc> [<pasta da tc> ...]
"""
import argparse
import time

import numpy as np

from pipeline.ct_io import listar_series, resumo_series, escolher_serie_superficie, ler_volume
from pipeline.surface import isolar_corpo
from pipeline.zone import (pecas_de_osso, encontrar_acromios, comprimento_do_corpo, acromio_pela_omoplata,
                           _pecas_do_ombro, _separar_clavicula,
                           JANELA_OMBRO, ALONGAMENTO_MAX, COMPRIMENTO_CLAVICULA, ALTURA_MAX_OMOPLATA)


def testar_peca(volume, rotulos, peca, meio_x, lado, z_pes, comprimento):
    """Os testes da v1 (barra, comprimento) e os 2 novos (lado do meio, altura do ombro) de uma peça."""
    clavicula, caixa, info = _separar_clavicula(volume, rotulos, peca, meio_x, comprimento)
    pontos = info.pop("pontos")
    dist = np.abs(pontos[:, 0] - meio_x)
    fora = int(np.argmax(dist))
    x_fora, z_fora = float(pontos[fora, 0]), float(pontos[fora, 2])
    fracao_fora = (z_fora - z_pes) / comprimento
    # Igual à v1 (encontrar_acromios): ponta de fora = o ponto da clavícula mais longe do meio.

    a, b = COMPRIMENTO_CLAVICULA
    v1 = []
    if info["alongamento"] > ALONGAMENTO_MAX:
        v1.append(f"não é barra ({info['alongamento']:.2f})")
    if not a <= info["fracao_comprimento"] <= b:
        v1.append(f"comprimento {info['fracao_comprimento']:.1%}")

    novos = []
    lado_certo = x_fora < meio_x if lado == "direita" else x_fora > meio_x
    if not lado_certo:
        novos.append(f"ponta do lado errado ({x_fora - meio_x:+.0f} mm do meio)")
    if not JANELA_OMBRO[0] <= fracao_fora <= JANELA_OMBRO[1]:
        novos.append(f"ponta fora da altura dos ombros ({fracao_fora:.0%})")

    return {"peca": peca, "info": info, "resto": info.get("resto"), "caixa": caixa,
            "x_fora": x_fora, "z_fora": z_fora, "fracao_fora": fracao_fora,
            "problemas_v1": v1, "problemas_novos": novos}


def plano_a2(volume, rotulos, candidatas, meio_x, comprimento):
    """O A2 como na v1: maior peça do ombro com altura < 15 % do corpo, acrómio pela omoplata."""
    omoplatas = [p for p in candidatas if p["altura_mm"] < ALTURA_MAX_OMOPLATA * comprimento]
    if not omoplatas:
        return None
    omoplata = max(omoplatas, key=lambda p: p["volume_cm3"])
    mascara = rotulos[omoplata["caixa"]] == omoplata["peca"]
    a2 = acromio_pela_omoplata(volume, mascara, omoplata["caixa"], meio_x, comprimento)
    return None if a2 is None else (a2["x_mm"], omoplata["peca"])


def um_caso(pasta_ct):
    inicio = time.time()
    uid, aviso = escolher_serie_superficie(resumo_series(pasta_ct))
    if uid is None:
        print(f"  {aviso}")
        return
    serie = listar_series(pasta_ct)[uid]
    volume = ler_volume(serie["ficheiros"])
    sem_mesa, _ = isolar_corpo(volume, limiar_hu=-500)
    del volume
    rotulos, tabela, meio_x = pecas_de_osso(sem_mesa)
    z_pes, z_cabeca = comprimento_do_corpo(tabela)
    comprimento = z_cabeca - z_pes
    print(f"  TC lida em {time.time() - inicio:.0f} s | meio x = {meio_x:.0f} mm | corpo z {z_pes:.0f} a {z_cabeca:.0f} "
          f"({comprimento:.0f} mm) | ombros (75-95 %): z {z_pes + JANELA_OMBRO[0] * comprimento:.0f} "
          f"a {z_pes + JANELA_OMBRO[1] * comprimento:.0f}")

    v1 = encontrar_acromios(sem_mesa, rotulos, tabela, meio_x)
    # A v1 tal como a app a corre (para comparar).

    planos = {}
    for lado in ("direita", "esquerda"):
        candidatas = _pecas_do_ombro(tabela, lado, z_pes, comprimento)
        print(f"\n  {lado.upper()}: {len(candidatas)} peça(s) candidata(s), pela ordem da v1")
        if not candidatas:
            planos[lado] = (None, None, None, None)
            continue
        print(f"    {'peça':>5} {'cm3':>4} {'dist.meio':>9} {'z topo':>7} | {'compr.':>6} {'along.':>6} "
              f"{'ponta x':>7} {'ponta z':>7} {'%corpo':>6} | v1 / v2")
        escolhida_v1 = escolhida_v2 = None
        for peca in candidatas:
            t = testar_peca(sem_mesa, rotulos, peca, meio_x, lado, z_pes, comprimento)
            ok_v1 = not t["problemas_v1"]
            ok_v2 = ok_v1 and not t["problemas_novos"]
            marca = []
            if ok_v1 and escolhida_v1 is None:
                escolhida_v1 = t
                marca.append("◀ v1")
            if ok_v2 and escolhida_v2 is None:
                escolhida_v2 = t
                marca.append("◀ v2")
            motivos = "; ".join(t["problemas_v1"] + t["problemas_novos"]) or "passa tudo"
            print(f"    {peca['peca']:5d} {peca['volume_cm3']:4.0f} {peca['distancia_meio_mm']:9.0f} "
                  f"{peca['z_topo_mm']:7.0f} | {t['info']['fracao_comprimento']:6.1%} {t['info']['alongamento']:6.2f} "
                  f"{t['x_fora']:7.0f} {t['z_fora']:7.0f} {t['fracao_fora']:6.0%} | {motivos} {' '.join(marca)}")
            # Ao contrário da v1, testa todas (não pára na primeira válida), para se ver a fila inteira.

        def plano(escolhida):
            if escolhida is not None:
                return escolhida["x_fora"], f"clavícula, peça {escolhida['peca']['peca']}"
            a2 = plano_a2(sem_mesa, rotulos, candidatas, meio_x, comprimento)
            return (None, "nenhum") if a2 is None else (a2[0], f"A2, omoplata peça {a2[1]}")

        x1, m1 = plano(escolhida_v1)
        x2, m2 = plano(escolhida_v2)
        planos[lado] = (x1, m1, x2, m2)

    print("\n  Planos      v1                                  v2")
    muda = False
    for lado in ("direita", "esquerda"):
        x1, m1, x2, m2 = planos[lado]
        f = lambda x: "—" if x is None else f"x = {x:.0f}"
        igual = x1 == x2
        muda = muda or not igual
        print(f"    {lado:<9} {f(x1):<9} ({m1:<22})  {f(x2):<9} ({m2})  {'igual' if igual else '← MUDA'}")
    xv1 = v1.get("x_direita_mm"), v1.get("x_esquerda_mm")
    if (planos["direita"][0], planos["esquerda"][0]) != xv1:
        print(f"  ATENÇÃO: a v1 deste teste não bate com a encontrar_acromios ({xv1}) — ver antes de continuar.")
    print(f"\n  Zona: {'MUDA com a v2' if muda else 'igual na v1 e na v2'}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--ct", nargs="+", required=True, help="uma ou mais pastas de TC")
    args = parser.parse_args()
    for pasta in args.ct:
        print(f"\n=== {pasta} ===")
        um_caso(pasta)


if __name__ == "__main__":
    main()
