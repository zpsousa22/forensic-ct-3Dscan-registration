r"""
teste da correcao da zona v2 (12/11): margem do lado do meio na ponta da clavicula.

a v2 exige que a ponta de fora da clavicula fique do lado certo do meio. no caso10 (autopsiado) o corpo
do esterno ficou com a ponta uns mm do lado certo e a ~76 % do corpo, passou as 2 verificacoes e deu o
plano direito no meio do peito. correcao: a ponta tem de estar do lado certo por MAIS do que a tolerancia
que o codigo ja da ao meio (ALEM_DO_MEIO_MAX = 3 % do comprimento do corpo: o meio calculado pode estar
torto ~25 mm). sem numeros novos.

para cada lado mostra TODAS as pecas candidatas, pela ordem da v2, com a distancia da ponta ao meio
(positiva = lado certo), e qual seria escolhida com a v2 atual e com a v2 corrigida. no fim: os planos
das duas lado a lado, se a zona muda, e um resumo de todos os casos.

so le a tc e imprime no terminal: nao grava ficheiros, nao mexe na bd nem no pipeline/zone.py.

uso (na pasta do projeto; ~2-3 min por tc):
  python -m experiments.zone_margin_check --ct <pasta da tc> [<pasta da tc> ...]
"""
import argparse
import time

import numpy as np

from pipeline.ct_io import listar_series, resumo_series, escolher_serie_superficie, ler_volume
from pipeline.surface import isolar_corpo
from pipeline.zone import (pecas_de_osso, encontrar_acromios, comprimento_do_corpo, acromio_pela_omoplata,
                           _pecas_do_ombro, _separar_clavicula,
                           JANELA_OMBRO, ALONGAMENTO_MAX, COMPRIMENTO_CLAVICULA, ALTURA_MAX_OMOPLATA,
                           ALEM_DO_MEIO_MAX)


def testar_peca(volume, rotulos, peca, meio_x, lado, z_pes, comprimento):
    """Os testes da v2 atual (barra, comprimento, lado, altura) e o da correção (lado com margem)."""
    clavicula, caixa, info = _separar_clavicula(volume, rotulos, peca, meio_x, comprimento)
    pontos = info.pop("pontos")
    dist = np.abs(pontos[:, 0] - meio_x)
    fora = int(np.argmax(dist))
    x_fora, z_fora = float(pontos[fora, 0]), float(pontos[fora, 2])
    fracao_fora = (z_fora - z_pes) / comprimento
    lado_mm = (meio_x - x_fora) if lado == "direita" else (x_fora - meio_x)
    # Distância da ponta ao meio com sinal: positiva = do lado certo, negativa = do lado errado.

    a, b = COMPRIMENTO_CLAVICULA
    v2 = []
    if info["alongamento"] > ALONGAMENTO_MAX:
        v2.append(f"não é barra ({info['alongamento']:.2f})")
    if not a <= info["fracao_comprimento"] <= b:
        v2.append(f"comprimento {info['fracao_comprimento']:.1%}")
    if lado_mm <= 0:
        v2.append("ponta do lado errado")
    if not JANELA_OMBRO[0] <= fracao_fora <= JANELA_OMBRO[1]:
        v2.append(f"ponta fora da altura dos ombros ({fracao_fora:.0%})")
    # Igual ao encontrar_acromios de agora (v2).

    margem = ALEM_DO_MEIO_MAX * comprimento
    nova = []
    if 0 < lado_mm <= margem:
        nova.append(f"ponta só {lado_mm:.0f} mm do lado certo (margem {margem:.0f} mm)")
    # A correção: com a ponta do lado errado já chumba na v2; aqui chumba também se estiver do lado
    # certo por menos do que a tolerância do meio.

    return {"x_fora": x_fora, "z_fora": z_fora, "fracao_fora": fracao_fora, "lado_mm": lado_mm,
            "info": info, "problemas_v2": v2, "problemas_novos": nova}


def plano_a2(volume, rotulos, candidatas, meio_x, comprimento):
    """O A2 como no zone.py: maior peça do ombro com altura < 15 % do corpo, acrómio pela omoplata."""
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
        return None
    serie = listar_series(pasta_ct)[uid]
    volume = ler_volume(serie["ficheiros"])
    sem_mesa, _ = isolar_corpo(volume, limiar_hu=-500)
    del volume
    rotulos, tabela, meio_x = pecas_de_osso(sem_mesa)
    z_pes, z_cabeca = comprimento_do_corpo(tabela)
    comprimento = z_cabeca - z_pes
    margem = ALEM_DO_MEIO_MAX * comprimento
    print(f"  TC lida em {time.time() - inicio:.0f} s | meio x = {meio_x:.0f} mm | corpo {comprimento:.0f} mm | "
          f"margem do meio (3 %) = {margem:.0f} mm")

    atual = encontrar_acromios(sem_mesa, rotulos, tabela, meio_x)
    # A v2 tal como a app a corre (para confirmar que este teste a reproduz).

    planos = {}
    for lado in ("direita", "esquerda"):
        candidatas = _pecas_do_ombro(tabela, lado, z_pes, comprimento)
        print(f"\n  {lado.upper()}: {len(candidatas)} peça(s) candidata(s), pela ordem da v2")
        if not candidatas:
            planos[lado] = (None, "nenhum", None, "nenhum")
            continue
        print(f"    {'peça':>5} {'cm3':>4} | {'compr.':>6} {'along.':>6} {'ponta x':>7} {'lado mm':>7} "
              f"{'%corpo':>6} | v2 atual / v2 corrigida")
        esc_v2 = esc_nova = None
        for peca in candidatas:
            t = testar_peca(sem_mesa, rotulos, peca, meio_x, lado, z_pes, comprimento)
            ok_v2 = not t["problemas_v2"]
            ok_nova = ok_v2 and not t["problemas_novos"]
            marca = []
            if ok_v2 and esc_v2 is None:
                esc_v2 = (t, peca)
                marca.append("◀ v2")
            if ok_nova and esc_nova is None:
                esc_nova = (t, peca)
                marca.append("◀ corrigida")
            motivos = "; ".join(t["problemas_v2"] + t["problemas_novos"]) or "passa tudo"
            print(f"    {peca['peca']:5d} {peca['volume_cm3']:4.0f} | {t['info']['fracao_comprimento']:6.1%} "
                  f"{t['info']['alongamento']:6.2f} {t['x_fora']:7.0f} {t['lado_mm']:+7.0f} {t['fracao_fora']:6.0%} | "
                  f"{motivos} {' '.join(marca)}")
            # Ao contrário do zone.py, testa todas (não pára na primeira válida), para se ver a fila inteira.

        def plano(escolhida):
            if escolhida is not None:
                return escolhida[0]["x_fora"], f"clavícula, peça {escolhida[1]['peca']}"
            a2 = plano_a2(sem_mesa, rotulos, candidatas, meio_x, comprimento)
            return (None, "nenhum") if a2 is None else (a2[0], f"A2, omoplata peça {a2[1]}")

        planos[lado] = (*plano(esc_v2), *plano(esc_nova))

    print("\n  Planos      v2 atual                            v2 corrigida")
    muda = False
    for lado in ("direita", "esquerda"):
        x1, m1, x2, m2 = planos[lado]
        f = lambda x: "—" if x is None else f"x = {x:.0f}"
        igual = x1 == x2
        muda = muda or not igual
        print(f"    {lado:<9} {f(x1):<9} ({m1:<22})  {f(x2):<9} ({m2})  {'igual' if igual else '← MUDA'}")
    if (planos["direita"][0], planos["esquerda"][0]) != (atual.get("x_direita_mm"), atual.get("x_esquerda_mm")):
        print("  ATENÇÃO: a v2 deste teste não bate com a encontrar_acromios do zone.py — ver antes de continuar.")
    print(f"\n  Zona: {'MUDA com a correção' if muda else 'igual com e sem a correção'}")
    return muda


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--ct", nargs="+", required=True, help="uma ou mais pastas de TC")
    args = parser.parse_args()
    resumo = []
    for pasta in args.ct:
        print(f"\n=== {pasta} ===")
        resumo.append((pasta, um_caso(pasta)))
    print("\n=== Resumo ===")
    for pasta, muda in resumo:
        print(f"  {pasta}: {'sem série de superfície' if muda is None else ('MUDA' if muda else 'igual')}")


if __name__ == "__main__":
    main()
