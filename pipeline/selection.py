"""
Escolha automática da tentativa (tema B, passos 5-7): entre as tentativas de um alinhamento, qual fica escolhida
e porquê. Sem BD, sem interface, sem prints: só decide e devolve.

1. Condições mínimas (passo 5), medidas na zona: sucesso, não parou por máximo de iterações, >= 50 % dos pontos
   a <= 5 mm, mediana <= 2 mm. Se nenhuma passa: "nenhuma tentativa válida", sem escolha.
2. Consenso (passo 6): tentativas que põem o scan no mesmo sítio (deslocamento RMS na zona <= 2 mm entre todas
   as do grupo), com pelo menos 2 métodos finos diferentes. Se não há, escolhe-se na mesma, "sem consenso".
3. Desempate (passo 7): menor mediana na zona, depois mais pontos a <= 2 mm, depois grosseiro FPFH.

Cada tentativa é um dicionário com: receita, status, motivo_paragem, matriz (4x4) e as métricas da zona
(mediana_mm, ate2_pct, ate5_pct).
"""
from itertools import combinations

import numpy as np

from pipeline.transforms import aplicar, deslocamento_rms
from pipeline.zone import na_zona

# >= 50 % dos pontos da zona a <= 5 mm (a maioria do tronco encosta).
ATE5_MIN_PCT = 50.0
# Mediana na zona <= 2 mm (~2 píxeis/cortes da TC).
MEDIANA_MAX_MM = 2.0
# O ICP chegou ao limite de iterações sem convergir: desistiu, não pode ser escolhida.
MOTIVO_DESISTIU = "maximo_de_iteracoes"
# Duas tentativas concordam se o scan muda de sítio <= 2 mm (RMS, na zona) de uma para a outra.
LIMITE_CONSENSO_MM = 2.0
# Há consenso com pelo menos 2 métodos finos diferentes a concordar.
MIN_METODOS_CONSENSO = 2
# Medianas a menos disto contam como empatadas.
EMPATE_MEDIANA_MM = 0.01


# 'fpfh+trim+curv' -> 'trim+curv'; 'pca+gicp' -> 'gicp'. O consenso conta métodos finos, não receitas.
def metodo_fino(receita):
    return receita.split("+", 1)[1]


# Lista dos motivos por que a tentativa chumba (vazia = passa).
def condicoes_minimas(tentativa):
    motivos = []
    if tentativa["status"] != "sucesso":
        return [f"estado {tentativa['status']}"]
    if tentativa.get("motivo_paragem") == MOTIVO_DESISTIU:
        motivos.append("o ICP parou por máximo de iterações")
    if tentativa["ate5_pct"] < ATE5_MIN_PCT:
        motivos.append(f"só {tentativa['ate5_pct']:.1f} % a <= 5 mm (mínimo {ATE5_MIN_PCT:.0f} %)")
    if tentativa["mediana_mm"] > MEDIANA_MAX_MM:
        motivos.append(f"mediana {tentativa['mediana_mm']:.2f} mm > {MEDIANA_MAX_MM:.0f} mm")
    return motivos


# Tabela (n x n) de quanto o scan muda de sítio entre cada par de tentativas (mm, RMS, na zona).
# Para o par (a, b) usam-se os pontos do scan que caem na zona com a matriz de a.
def deslocamentos(tentativas, pontos_scan, zona):
    n = len(tentativas)
    tabela = np.zeros((n, n))
    for i, j in combinations(range(n), 2):
        ma = np.asarray(tentativas[i]["matriz"], dtype=np.float64)
        mb = np.asarray(tentativas[j]["matriz"], dtype=np.float64)
        dentro = na_zona(aplicar(ma, pontos_scan), zona)
        tabela[i, j] = tabela[j, i] = deslocamento_rms(ma, mb, pontos_scan[dentro])
    return tabela


# O maior grupo de tentativas válidas que concordam todas entre si (todas a <= LIMITE_CONSENSO_MM).
# Prefere o grupo com mais métodos finos diferentes; depois o com mais tentativas.
# Devolve (índices do grupo, métodos finos do grupo, há consenso?).
def consenso(validas, tabela):
    melhor, chave_melhor = [], (-1, -1)
    for tamanho in range(len(validas), 0, -1):
        for grupo in combinations(range(len(validas)), tamanho):
            if all(tabela[a, b] <= LIMITE_CONSENSO_MM for a, b in combinations(grupo, 2)):
                metodos = {metodo_fino(validas[k]["receita"]) for k in grupo}
                chave = (len(metodos), len(grupo))
                if chave > chave_melhor:
                    melhor, chave_melhor = list(grupo), chave
    # Com 9 tentativas no máximo há 511 grupos possíveis: experimentam-se todos.
    metodos = sorted({metodo_fino(validas[k]["receita"]) for k in melhor})
    return melhor, metodos, len(metodos) >= MIN_METODOS_CONSENSO


# Passo 7: menor mediana na zona -> mais pontos a <= 2 mm -> grosseiro FPFH. Devolve (escolhida, critério).
def desempatar(candidatas):
    menor = min(c["mediana_mm"] for c in candidatas)
    empatadas = [c for c in candidatas if c["mediana_mm"] - menor < EMPATE_MEDIANA_MM]
    if len(empatadas) == 1:
        return empatadas[0], f"menor mediana na zona ({menor:.2f} mm)"
    maior = max(c["ate2_pct"] for c in empatadas)
    empatadas = [c for c in empatadas if c["ate2_pct"] == maior]
    if len(empatadas) == 1:
        return empatadas[0], f"mediana empatada ({menor:.2f} mm); mais pontos a <= 2 mm ({maior:.1f} %)"
    fpfh = [c for c in empatadas if c["receita"].startswith("fpfh")]
    escolhida = sorted(fpfh or empatadas, key=lambda c: c["receita"])[0]
    # Ordenar pelo nome só garante que, num empate total, a escolha é sempre a mesma.
    return escolhida, f"empate total (mediana {menor:.2f} mm, {maior:.1f} % a <= 2 mm); grosseiro FPFH"


# Aplica os passos 5-7. Devolve um dicionário com a escolhida (ou None), a razão em texto
# (vai para selection_reason) e o caminho até lá (chumbadas, tabela, grupo).
def escolher(tentativas, pontos_scan, zona):
    chumbadas = {t["receita"]: condicoes_minimas(t) for t in tentativas}
    chumbadas = {r: m for r, m in chumbadas.items() if m}
    validas = [t for t in tentativas if t["receita"] not in chumbadas]
    resultado = {"chumbadas": chumbadas, "validas": [t["receita"] for t in validas],
                 "tabela": None, "grupo": [], "metodos": [], "ha_consenso": False}
    if not validas:
        return {**resultado, "escolhida": None, "razao": "nenhuma tentativa válida"}

    tabela = deslocamentos(validas, pontos_scan, zona)
    grupo, metodos, ha_consenso = consenso(validas, tabela)
    candidatas = [validas[k] for k in grupo] if ha_consenso else validas
    escolhida, criterio = desempatar(candidatas)
    if ha_consenso:
        razao = f"consenso de {len(metodos)} métodos finos ({', '.join(metodos)}); {criterio}"
    else:
        razao = f"sem consenso; {criterio}"
    return {**resultado, "tabela": tabela, "grupo": [validas[k]["receita"] for k in grupo],
            "metodos": metodos, "ha_consenso": ha_consenso,
            "escolhida": escolhida["receita"], "razao": razao}
