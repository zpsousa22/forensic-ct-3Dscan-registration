"""
zona de avaliacao v1 (tema b): os cortes que dizem que pontos do scan entram na avaliacao.

os cortes calculam-se so a partir da tc (uma vez por caso), nunca a partir de um alinhamento,
por isso sao iguais para as 9 tentativas.

por agora: crista iliaca (corte axial de baixo; fica o que esta acima).
a seguir: acromio (cortes sagitais dos bracos) e a funcao que aplica os cortes ao scan.

historia: a 1a versao (4/11) procurava o osso da anca como peca separada. falhou no caso1:
a 200 hu a bacia sai colada aos femures e ao sacro (articulacoes estreitas num cadaver idoso)
e a regra escolheu a caixa toracica. a 2a versao usava a largura do esqueleto corte a corte
em mm fixos (75 mm); esta usa a mesma largura, mas relativa a bacia e ao comprimento do proprio corpo.
"""
import numpy as np
from scipy import ndimage

LIMIAR_OSSO_HU = 200
# Osso = acima de 200 HU. A crista de um cadáver idoso é osso fino e poroso: um limiar alto parte-a aos bocados.

# Tudo relativo ao corpo (princípio 2a): proporções do comprimento do corpo e da largura da própria bacia.
# Só a cintura mínima fica em mm, porque é tolerância de medição (~10 cortes), não tamanho do corpo.

JANELA_ANCA = (0.50, 0.55)
# Fração do comprimento do corpo (0 = pés, 1 = topo do crânio) onde se mede a largura de referência da bacia.
# A anca fica a ~50 % da altura e a crista a ~60 %: entre 50 e 55 % estamos sempre na bacia/anca.

JANELA_CRISTA = (0.50, 0.70)
# A crista só se procura aqui; costelas e ombros (acima de 70 %) nunca podem ser escolhidos.
# CASO1 e caso 2: crista a ~62 %.

FRACAO_LARGO = 0.55
# Um corte é "largo" de um lado se o osso vai a mais de 55 % da largura de referência da bacia desse lado.
# Congelado a 4/11 com os 3 casos de desenvolvimento (TESTE008, CASO1, caso 2): pior coluna lombar 0,45,
# pior bacia acima da anca 0,67 -> 0,55 fica a meio (folga ~0,10 e ~0,12). Não se mexe mais.

CINTURA_MIN_MM = 10
# A crista é o último corte largo antes de pelo menos 10 mm seguidos de coluna estreita.

N_PECAS_TABELA = 15
# Quantas das maiores peças de osso se descrevem (as outras são grãos e ossos pequenos).


def indice_para_lps(volume, k, linha, coluna):
    """Converte (corte, linha, coluna) do volume em coordenadas do doente (LPS, mm).
    Mesma conta do extrair_pele (surface.py). Aceita números ou listas de índices (um ponto por linha)."""
    dz, dy, dx = volume["espacamento_mm"]
    orientacao = np.array(volume["orientacao"])
    dir_linhas, dir_colunas = orientacao[:3], orientacao[3:]
    normal = np.cross(dir_linhas, dir_colunas)
    k, linha, coluna = (np.atleast_1d(np.asarray(v, dtype=float))[:, None] for v in (k, linha, coluna))
    return (np.array(volume["origem_mm"])
            + coluna * dx * dir_linhas
            + linha * dy * dir_colunas
            + k * dz * normal)


def pecas_de_osso(volume, limiar_osso_hu=LIMIAR_OSSO_HU, n_pecas=N_PECAS_TABELA):
    """Parte o osso em peças 3D separadas e descreve as maiores.
    Devolve (rotulos, tabela, meio_x): rotulos = número da peça em cada cubinho (0 = não é osso);
    tabela = uma linha por peça, da maior para a menor; meio_x = x do meio do corpo (LPS, mm)."""
    dz, dy, dx = volume["espacamento_mm"]
    osso = volume["hu"] > limiar_osso_hu
    rotulos, _ = ndimage.label(osso)
    del osso
    # label: cada osso que não toca nos outros recebe um número (6 vizinhos: só faces, não cantos).

    volumes = np.bincount(rotulos.ravel())
    volumes[0] = 0
    maiores = [int(i) for i in np.argsort(volumes)[::-1][:n_pecas] if volumes[i] > 0]
    caixas = ndimage.find_objects(rotulos)
    # find_objects: a "caixa" de cada peça, para não varrer o volume todo outra vez.

    meio_x = _meio_do_corpo_x(volume, rotulos, maiores[0])

    tabela = []
    for i in maiores:
        caixa = caixas[i - 1]
        peca = rotulos[caixa] == i
        k0, c0 = caixa[0].start, caixa[2].start

        cortes = np.where(peca.any(axis=(1, 2)))[0]
        z = indice_para_lps(volume, k0 + cortes[[0, -1]], 0, 0)[:, 2]
        cc = np.nonzero(peca.any(axis=(0, 1)))[0]
        x = indice_para_lps(volume, 0, 0, c0 + cc[[0, -1]])[:, 0]
        x_centro = float(indice_para_lps(volume, 0, 0, c0 + np.nonzero(peca)[2].mean())[0, 0])

        tabela.append({
            "peca": i,
            "volume_cm3": float(volumes[i] * dz * dy * dx / 1000),
            "altura_mm": float((cortes[-1] - cortes[0] + 1) * dz),
            "largura_mm": float(abs(x[1] - x[0]) + dx),
            "z_topo_mm": float(z.max()),
            "z_baixo_mm": float(z.min()),
            "lado": "esquerda" if x_centro > meio_x else "direita",
            "atravessa_meio": bool(x.min() < meio_x < x.max()),
        })
        # No LPS, x positivo = esquerda do doente.
    return rotulos, tabela, meio_x


def _meio_do_corpo_x(volume, rotulos, peca_eixo):
    """x do meio do corpo (LPS, mm) = mediana do x da peça do eixo (coluna + bacia + fémures + crânio).
    Só a peça do eixo, que é simétrica: a mesa e os braços (às vezes cortados pelo campo de visão)
    puxavam o meio para um dos lados (TESTE008: a coluna lombar ficava quase toda à direita do meio)."""
    pesos = np.zeros(rotulos.shape[2], dtype=np.int64)
    for k in range(rotulos.shape[0]):
        pesos += (rotulos[k] == peca_eixo).sum(axis=0)
    # Corte a corte, para não criar outro volume inteiro na memória.
    mediana_col = np.searchsorted(np.cumsum(pesos), pesos.sum() / 2)
    return float(indice_para_lps(volume, 0, 0, mediana_col)[0, 0])


def perfil_largura(volume, rotulos, peca, meio_x):
    """Em cada corte, até onde vai o osso da peça para cada lado do meio do corpo.
    Devolve (z, esquerda, direita) em mm, com z a subir (dos pés para a cabeça); 0 onde não há osso."""
    colunas = np.zeros(rotulos.shape[::2], dtype=bool)
    for k in range(rotulos.shape[0]):
        colunas[k] = (rotulos[k] == peca).any(axis=0)
    # colunas: (cortes, colunas) - em cada corte, que colunas têm osso desta peça.
    # Corte a corte para não criar outro volume inteiro na memória.

    tem = colunas.any(axis=1)
    primeira = colunas.argmax(axis=1)
    ultima = colunas.shape[1] - 1 - colunas[:, ::-1].argmax(axis=1)
    x1 = indice_para_lps(volume, 0, 0, primeira)[:, 0]
    x2 = indice_para_lps(volume, 0, 0, ultima)[:, 0]
    x_min, x_max = np.minimum(x1, x2), np.maximum(x1, x2)

    esquerda = np.where(tem, np.clip(x_max - meio_x, 0, None), 0.0)
    direita = np.where(tem, np.clip(meio_x - x_min, 0, None), 0.0)
    z = indice_para_lps(volume, np.arange(len(tem)), 0, 0)[:, 2]

    ordem = np.argsort(z)
    return z[ordem], esquerda[ordem], direita[ordem]


def comprimento_do_corpo(tabela):
    """z dos pés e do topo do crânio (LPS, mm). Crânio = topo da peça do eixo; pés = osso mais baixo das peças grandes.
    Se a mesa passar dos pés, o comprimento fica um pouco maior (margem da TC, poucos %)."""
    return min(l["z_baixo_mm"] for l in tabela), tabela[0]["z_topo_mm"]


def _crista_de_um_lado(fracao, meia, dz, fracao_largo):
    """Índice da crista de um lado (último corte largo antes da cintura) e a largura de referência; None se não houver."""
    na_anca = (fracao >= JANELA_ANCA[0]) & (fracao <= JANELA_ANCA[1])
    referencia = float(np.median(meia[na_anca])) if na_anca.any() else 0.0
    if referencia <= 0:
        return None, referencia
    largo = meia >= fracao_largo * referencia

    n_cintura = int(np.ceil(CINTURA_MIN_MM / dz))
    janela = np.where((fracao >= JANELA_CRISTA[0]) & (fracao <= JANELA_CRISTA[1]))[0]
    ultimo_largo = None
    estreitos = 0
    for i in janela:
        if largo[i]:
            ultimo_largo, estreitos = i, 0
        elif ultimo_largo is not None:
            estreitos += 1
            if estreitos >= n_cintura:
                return ultimo_largo, referencia
    # A subir a partir dos 50 %: a crista é o último corte largo antes de n_cintura cortes estreitos seguidos.
    # Buracos mais curtos do que a cintura (osso poroso) não contam.
    return None, referencia


def encontrar_crista_iliaca(volume, rotulos, tabela, meio_x, fracao_largo=FRACAO_LARGO):
    """Topo da crista ilíaca pela largura do esqueleto do eixo do corpo, corte a corte, tudo relativo ao corpo.

    1. peça do eixo = a maior peça de osso (coluna + bacia + fémures colados)
    2. em cada corte, até onde vai o osso para cada lado do meio
    3. de cada lado: referência = largura mediana entre 50 e 55 % do comprimento do corpo (bacia);
       a subir dos 50 aos 70 %, a crista = último corte com mais de 60 % da referência antes da coluna lombar estreita
    4. z do corte = a crista mais alta das duas (tira mais, para nenhum bocado da bacia ou do pano entrar)
    Não inventa: se não encontrar, encontrada = False com o motivo."""
    avisos = []
    eixo = tabela[0]
    if not eixo["atravessa_meio"]:
        avisos.append("A maior peça de osso não atravessa o meio do corpo: pode não ser o eixo.")

    z, esquerda, direita = perfil_largura(volume, rotulos, eixo["peca"], meio_x)
    dz = volume["espacamento_mm"][0]
    z_pes, z_cabeca = comprimento_do_corpo(tabela)
    fracao = (z - z_pes) / (z_cabeca - z_pes)

    cristas, referencias = {}, {}
    for lado, meia in (("esquerda", esquerda), ("direita", direita)):
        i, referencias[lado] = _crista_de_um_lado(fracao, meia, dz, fracao_largo)
        if i is None:
            avisos.append(f"Crista da {lado} não encontrada entre {JANELA_CRISTA[0]:.0%} e {JANELA_CRISTA[1]:.0%} "
                          f"do comprimento do corpo.")
        else:
            cristas[lado] = float(z[i])

    z_crista = max(cristas.values()) if cristas else None
    return {
        "encontrada": bool(cristas),
        "z_mm": z_crista,
        "z_esquerda_mm": cristas.get("esquerda"),
        "z_direita_mm": cristas.get("direita"),
        "diferenca_mm": abs(cristas["esquerda"] - cristas["direita"]) if len(cristas) == 2 else None,
        "fracao_do_corpo": (z_crista - z_pes) / (z_cabeca - z_pes) if cristas else None,
        "z_pes_mm": z_pes,
        "z_cabeca_mm": z_cabeca,
        "referencia_mm": referencias,
        "limiar_mm": {lado: fracao_largo * r for lado, r in referencias.items()},
        "peca_eixo": eixo["peca"],
        "perfil": {"z_mm": z, "esquerda_mm": esquerda, "direita_mm": direita, "fracao_corpo": fracao},
        "avisos": avisos,
    }
