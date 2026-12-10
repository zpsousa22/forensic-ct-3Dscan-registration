"""
zona de avaliacao v2 (tema b; v1 congelada a 5/11, v2 a 9/11): os cortes que dizem que pontos do scan entram na avaliacao.

os cortes calculam-se so a partir da tc (uma vez por caso), nunca a partir de um alinhamento,
por isso sao iguais para as 9 tentativas.

crista iliaca (corte axial de baixo; fica o que esta acima) - congelada a 4/11.
acromio (cortes sagitais dos bracos) - em teste. metal (proteses) - so aviso.
zona completa: calcular_zona (uma vez por tc) e na_zona (que pontos do scan alinhado ficam dentro).

historia: a 1a versao (4/11) procurava o osso da anca como peca separada. falhou no caso1:
a 200 hu a bacia sai colada aos femures e ao sacro (articulacoes estreitas num cadaver idoso)
e a regra escolheu a caixa toracica. a 2a versao usava a largura do esqueleto corte a corte
em mm fixos (75 mm); esta usa a mesma largura, mas relativa a bacia e ao comprimento do proprio corpo.

v2 (9/11): no caso8 (autopsiado) o corpo do esterno, serrado e solto, passou como clavicula direita (barra
com o comprimento certo, junto ao meio -> 1a da fila); o plano ficou do lado esquerdo, a meio do torax.
a v2 junta 2 verificacoes a ponta de fora de cada peca candidata: do lado certo do meio e a altura dos
ombros (JANELA_OMBRO). sem numeros novos. testado com experiments/zone_v2_check.py: so o caso8 muda
(caso1, caso 2, caso3 a caso7 iguais). ver claude/Zona_v2_Plano.md.
correcao (12/11): no caso10 (autopsiado) o esterno ficou com a ponta 39 mm do lado certo e passou; a ponta
passa a ter de estar do lado certo por mais de MARGEM_PONTA_MEIO (5 % do corpo). so o caso10 muda.
correcao (19/11): as mesmas verificacoes (lado certo por mais de 5 % e altura dos ombros) passam a valer
tambem para o ponto do A2 (omoplata). no caso14 o A2 esquerdo dava um ponto a meio do peito. se o A2 chumbar,
o plano desse lado fica nao encontrado (zona incompleta, sem escolha).
regras finais (decididas pelo ze a 19/11, continua a ser a "v2"; testadas com experiments/zone_final_check.py):
  planos sagitais, de cada lado: 1) clavicula (A); 2) A2 (omoplata) com as verificacoes acima;
                                 3) simetria: o plano do outro lado (A ou A2) espelhado pelo meio do corpo.
  corte axial: 1) crista iliaca; 2) reserva: 62 % do comprimento do corpo (CRISTA_RESERVA).
  as duas reservas deixam sempre aviso. so mudaram o caso6 e o caso14 (plano por simetria) e o caso15
  (crista pela reserva, mas continua incompleta: os dois A2 chumbam e nao ha lado bom para espelhar).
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
        ll = np.nonzero(peca.any(axis=(0, 2)))[0]
        x_centro = float(indice_para_lps(volume, 0, 0, c0 + np.nonzero(peca)[2].mean())[0, 0])

        tabela.append({
            "peca": i,
            "volume_cm3": float(volumes[i] * dz * dy * dx / 1000),
            "altura_mm": float((cortes[-1] - cortes[0] + 1) * dz),
            "largura_mm": float(abs(x[1] - x[0]) + dx),
            "profundidade_mm": float((ll[-1] - ll[0] + 1) * dy),
            # Profundidade = de frente para trás (eixo y).
            "z_topo_mm": float(z.max()),
            "z_baixo_mm": float(z.min()),
            "lado": "esquerda" if x_centro > meio_x else "direita",
            "atravessa_meio": bool(x.min() < meio_x < x.max()),
            "distancia_meio_mm": 0.0 if x.min() < meio_x < x.max() else float(np.abs(x - meio_x).min()),
            "alem_do_meio_mm": float(min(x.max() - meio_x, meio_x - x.min())) if x.min() < meio_x < x.max() else 0.0,
            # Quanto a peça passa para o outro lado do meio (0 se não o atravessa).
            # Quão perto do meio do corpo chega a peça (0 se o atravessa).
            "caixa": caixa,
            # caixa = fatias de índices onde a peça está (para recortar sem varrer o volume todo).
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


# ---------------------------------------------------------------------------------------------
# Acrómio (cortes sagitais) - em teste (4/11)
#
# 1.a tentativa (falhou no CASO1): procurar uma peça "esterno + clavículas". Não existe: a 200 HU cada
# clavícula sai colada à omoplata (articulação acromioclavicular) e a omoplata ao úmero (ombro),
# tudo numa peça com o braço, o antebraço e a mão (visto no Slicer, 4/11).
# 2.a tentativa (falhou no CASO1): "comer" 1 a 3 cubinhos à superfície da peça do braço para partir as
# articulações. À direita separou a clavícula com 1; à esquerda a articulação aguentou mais do que a
# própria clavícula (porosa), que se partiu aos bocados com 2 e 3.
# 3.a tentativa (esta): watershed com marcadores. Duas "fontes" - a ponta de dentro da clavícula (o ponto
# da peça mais perto do meio do corpo) e a parte de baixo da peça (omoplata de baixo, úmero) - enchem o
# osso, mais depressa no osso grosso; encontram-se no sítio mais estreito entre as duas, que deve ser a
# articulação acromioclavicular. Não come osso nenhum.
# A ponta de fora da clavícula = articulação acromioclavicular = bordo de dentro do acrómio.

JANELA_OMBRO = (0.75, 0.95)
# Fração do comprimento do corpo onde tem de estar o topo da peça do braço (ombro).

FONTE_CLAVICULA = 0.005
# Fonte 1 = osso da peça a menos de 0,5 % do comprimento do corpo (~9 mm) do ponto mais perto do meio.

FONTE_RESTO = 0.03
# Fonte 2 = osso da peça mais de 3 % do comprimento do corpo (~50 mm) abaixo da ponta de dentro da clavícula.
# A clavícula sobe para fora (nunca desce tanto), a omoplata e o úmero descem muito mais.

RECORTE_ABAIXO = 0.08
# Só se trabalha na parte de cima da peça: até 8 % do comprimento do corpo (~140 mm) abaixo da ponta de dentro.

ALONGAMENTO_MAX = 0.35
# Forma pela direção do próprio osso: grossura / comprimento (raiz dos 2 maiores valores próprios).
# Barra ~0,2 seja qual for a inclinação; clavícula + omoplata ~0,6 ou mais.

ALEM_DO_MEIO_MAX = 0.03
# Uma peça do ombro pode passar o meio até 3 % do comprimento do corpo (~50 mm): a ponta de dentro da
# clavícula fica junto ao esterno e, com o meio calculado um pouco torto (TESTE008: ~25 mm), passa para o
# "outro lado". A caixa torácica passa mais de 100 mm para os dois lados e continua fora.

MARGEM_PONTA_MEIO = 0.05
# A ponta de fora da clavícula tem de estar do seu lado do meio por mais de 5 % do comprimento do corpo
# (correção de 12/11). Medido (ct_zone, 12/11): clavículas 117-191 mm do meio = 7,5-11 % do corpo; corpo do
# esterno solto (autopsiados) 2,1 % (CASO10, 39 mm) ou do lado errado (CASO8, -40 mm). 5 % fica a meio
# entre o pior esterno e a clavícula mais curta (como o FRACAO_LARGO da crista).

ALTURA_MAX_OMOPLATA = 0.15
# Plano A2: a omoplata é a maior peça do ombro com menos de 15 % do comprimento do corpo de altura
# (um braço inteiro tem ~35-40 %).

TOPO_ACROMIO = 0.015
# Plano A2: o acrómio = osso da metade de fora da omoplata até 1,5 % do comprimento do corpo (~27 mm)
# abaixo do ponto mais alto dessa metade, ligado a esse ponto.

COMPRIMENTO_CLAVICULA = (0.06, 0.10)
# Comprimento da clavícula em fração do comprimento do corpo (~8 % da altura). Apanha "pedaço partido"
# (curto) e "clavícula + omoplata" (comprido).


def _pecas_do_ombro(tabela, lado, z_pes, comprimento):
    """Peças candidatas desse lado (passam o meio no máximo 3 %, topo à altura dos ombros), da mais perto do meio
    para a mais longe: a que contém a clavícula chega perto do esterno.
    Histórico: 1.o "a maior" - falhou no caso 2 esquerdo (o ombro separou-se; a maior era úmero + antebraço);
    2.o "só a mais perto do meio" - apanhou um grão de 2 cm3 junto ao esterno. Agora tentam-se por ordem
    e fica a primeira que dá uma clavícula válida."""
    candidatas = [l for l in tabela[1:]
                  if l["lado"] == lado and l["alem_do_meio_mm"] <= ALEM_DO_MEIO_MAX * comprimento
                  and JANELA_OMBRO[0] <= (l["z_topo_mm"] - z_pes) / comprimento <= JANELA_OMBRO[1]]
    return sorted(candidatas, key=lambda l: (l["distancia_meio_mm"], -l["alem_do_meio_mm"]))


def forma_do_osso(pontos):
    """Comprimento ao longo do osso e alongamento (grossura / comprimento) pela direção do próprio osso (PCA)."""
    if len(pontos) < 10:
        return {"comprimento_mm": 0.0, "alongamento": 1.0}
    # Quase nada de osso: não é uma clavícula (e não dá para medir forma).
    centrados = pontos - pontos.mean(axis=0)
    valores, vetores = np.linalg.eigh(np.cov(centrados.T))
    # eigh dá os valores próprios do mais pequeno para o maior.
    ao_longo = centrados @ vetores[:, -1]
    return {"comprimento_mm": float(ao_longo.max() - ao_longo.min()),
            "alongamento": float(np.sqrt(valores[-2] / valores[-1]))}


def _separar_clavicula(volume, rotulos, peca, meio_x, comprimento_corpo):
    """Separa a clavícula dentro da peça do braço por watershed. Devolve (máscara, caixa do recorte, info)."""
    from skimage.segmentation import watershed
    dz, dy, dx = volume["espacamento_mm"]
    caixa = peca["caixa"]
    mascara = rotulos[caixa] == peca["peca"]
    k0, l0, c0 = caixa[0].start, caixa[1].start, caixa[2].start

    x_col = indice_para_lps(volume, 0, 0, c0 + np.arange(mascara.shape[2]))[:, 0]
    z_k = indice_para_lps(volume, k0 + np.arange(mascara.shape[0]), 0, 0)[:, 2]
    dist_meio = np.abs(x_col - meio_x)

    cols_com_osso = mascara.any(axis=(0, 1))
    d_min = dist_meio[cols_com_osso].min()
    perto = mascara & (dist_meio <= d_min + FONTE_CLAVICULA * comprimento_corpo)[None, None, :]
    z_dentro = float(z_k[np.nonzero(perto)[0]].mean())
    # Fonte 1: o osso da peça mais perto do meio = a ponta de dentro da clavícula (junto ao esterno).

    em_cima = z_k >= z_dentro - RECORTE_ABAIXO * comprimento_corpo
    ks = np.nonzero(em_cima)[0]
    corte = slice(ks.min(), ks.max() + 1)
    mascara, perto, z_k = mascara[corte], perto[corte], z_k[corte]
    # Só a parte de cima da peça (ombro): mais rápido e sem a mão e o antebraço.

    resto = mascara & (z_k <= z_dentro - FONTE_RESTO * comprimento_corpo)[:, None, None]
    espessura = ndimage.distance_transform_edt(mascara, sampling=(dz, dy, dx))
    # Grossura do osso em cada cubinho (distância à superfície, em mm).
    if resto.any():
        marcadores = np.zeros(mascara.shape, dtype=np.int32)
        marcadores[resto] = 2
        marcadores[perto] = 1
        regioes = watershed(-espessura, marcadores, mask=mascara)
        # A água enche do grosso para o fino; as duas fontes encontram-se no sítio mais estreito entre elas.
        clavicula = regioes == 1
        metodo = "watershed"
    else:
        regioes = mascara.astype(np.int32)
        clavicula = mascara
        metodo = "peça sozinha"
        # Sem osso lá em baixo: a peça inteira é a candidata (clavícula solta, ou um grão que vai falhar).

    caixa_recorte = (slice(k0 + corte.start, k0 + corte.stop), caixa[1], caixa[2])
    resto_regiao = (regioes == 2) if metodo == "watershed" else None
    k, l, c = np.nonzero(clavicula)
    pontos = indice_para_lps(volume, caixa_recorte[0].start + k, l0 + l, c0 + c)
    info = forma_do_osso(pontos)
    info["volume_cm3"] = float(clavicula.sum() * dz * dy * dx / 1000)
    info["fracao_comprimento"] = info["comprimento_mm"] / comprimento_corpo
    info["metodo"] = metodo
    info["espessura_fronteira_mm"] = float(np.median(espessura[
        clavicula & ndimage.binary_dilation(regioes == 2)])) if (regioes == 2).any() else None
    # Grossura do osso onde as duas águas se encontraram: deve ser pequena (uma ponte fina = a articulação).
    return clavicula, caixa_recorte, {**info, "pontos": pontos, "resto": resto_regiao}


def acromio_pela_omoplata(volume, mascara, caixa, meio_x, comprimento_corpo):
    """Plano A2: bordo de dentro do acrómio tirado da omoplata (máscara recortada com a sua caixa).
    Metade de fora da omoplata -> parte mais alta (acrómio) -> ponto mais perto do meio."""
    k, l, c = np.nonzero(mascara)
    if len(k) < 10:
        return None
    pontos = indice_para_lps(volume, caixa[0].start + k, caixa[1].start + l, caixa[2].start + c)
    dist = np.abs(pontos[:, 0] - meio_x)
    fora = dist > np.median(dist)
    # Metade de fora: tira o ângulo superior da omoplata, que fica junto à coluna e também é alto.
    z_topo = pontos[fora, 2].max()
    no_topo = fora & (pontos[:, 2] >= z_topo - TOPO_ACROMIO * comprimento_corpo)

    topo = np.zeros(mascara.shape, dtype=bool)
    topo[k[no_topo], l[no_topo], c[no_topo]] = True
    bocados, _ = ndimage.label(topo)
    i_mais_alto = np.flatnonzero(no_topo)[np.argmax(pontos[no_topo, 2])]
    acromio = bocados == bocados[k[i_mais_alto], l[i_mais_alto], c[i_mais_alto]]
    # Só o bocado ligado ao ponto mais alto (o acrómio), não outros ossos que calhem à mesma altura.

    ka, la, ca = np.nonzero(acromio)
    pa = indice_para_lps(volume, caixa[0].start + ka, caixa[1].start + la, caixa[2].start + ca)
    da = np.abs(pa[:, 0] - meio_x)
    dentro = int(np.argmin(da))
    return {"x_mm": float(pa[dentro, 0]), "distancia_meio_mm": float(da[dentro]),
            "ponta_dentro": pa[dentro].tolist(), "ponta_fora_mm": float(da.max()),
            "volume_cm3": float(acromio.sum() * np.prod(volume["espacamento_mm"]) / 1000),
            "mascara": acromio}


def encontrar_acromios(volume, rotulos, tabela, meio_x):
    """Planos sagitais pelo bordo de dentro do acrómio = ponta de fora da clavícula, de cada lado.
    Não inventa: encontrado = False (ou um lado em falta) com o motivo."""
    z_pes, z_cabeca = comprimento_do_corpo(tabela)
    comprimento = z_cabeca - z_pes
    avisos, lados = [], {}

    for lado in ("esquerda", "direita"):
        candidatas = _pecas_do_ombro(tabela, lado, z_pes, comprimento)
        if not candidatas:
            avisos.append(f"Nenhuma peça do ombro da {lado}.")
            continue
        tentativas = []
        for peca in candidatas:
            clavicula, caixa, info = _separar_clavicula(volume, rotulos, peca, meio_x, comprimento)
            pontos = info.pop("pontos")
            dist = np.abs(pontos[:, 0] - meio_x)
            fora = int(np.argmax(dist))
            info.update({"x_mm": float(pontos[fora, 0]), "distancia_meio_mm": float(dist[fora]),
                         "ponta_fora": pontos[fora].tolist(), "distancia_meio_dentro_mm": float(dist.min()),
                         "fracao_corpo": float((pontos[fora, 2] - z_pes) / comprimento)})
            # A ponta de fora calcula-se antes dos testes (v2): as 2 verificações novas usam-na.

            problemas = []
            if info["alongamento"] > ALONGAMENTO_MAX:
                problemas.append(f"não é barra (alongamento {info['alongamento']:.2f})")
            a, b = COMPRIMENTO_CLAVICULA
            if not a <= info["fracao_comprimento"] <= b:
                problemas.append(f"comprimento {info['comprimento_mm']:.0f} mm = {info['fracao_comprimento']:.1%} do corpo")
            lado_mm = (meio_x - info["x_mm"]) if lado == "direita" else (info["x_mm"] - meio_x)
            # Distância da ponta ao meio com sinal: positiva = do lado certo.
            margem_mm = MARGEM_PONTA_MEIO * comprimento
            if lado_mm <= 0:
                problemas.append(f"ponta do lado errado ({info['x_mm'] - meio_x:+.0f} mm do meio)")
            elif lado_mm <= margem_mm:
                problemas.append(f"ponta só {lado_mm:.0f} mm do lado certo (mínimo {margem_mm:.0f} mm)")
            if not JANELA_OMBRO[0] <= info["fracao_corpo"] <= JANELA_OMBRO[1]:
                problemas.append(f"ponta fora da altura dos ombros ({info['fracao_corpo']:.0%})")
            # v2 (9/11): a ponta de fora da clavícula fica do seu lado do corpo e à altura dos ombros.
            # CASO8 (autopsiado): o corpo do esterno, serrado e solto, passava a barra e o comprimento, mas
            # tinha a ponta 40 mm do lado errado e a 72 % do corpo.
            # Correção (12/11): "do lado certo" passou a ser por mais de MARGEM_PONTA_MEIO. CASO10 (autopsiado):
            # o esterno tinha a ponta só 39 mm do lado certo (2,1 % do corpo) e a 75 %, e passava.
            tentativa = {"peca": peca, "clavicula": clavicula, "caixa": caixa, "info": info,
                         "valida": not problemas, "problemas": problemas}
            tentativas.append(tentativa)
            if not problemas:
                break
            # Esta peça não deu uma clavícula: passa à seguinte (mais longe do meio).
        escolhida = tentativas[-1]
        lados[lado] = {**escolhida, "tentativas": tentativas, "metodo_plano": None}
        if escolhida["valida"]:
            lados[lado]["metodo_plano"] = "clavícula"
            resto = escolhida["info"].get("resto")
            if resto is not None:
                a2 = acromio_pela_omoplata(volume, resto, escolhida["caixa"], meio_x, comprimento)
                lados[lado]["comparacao_a2"] = a2
                # Nos lados em que a clavícula funcionou, calcula também o A2 na omoplata (o "resto" do
                # watershed) para medir o erro do substituto.
            continue

        avisos.append(f"À {lado}: nenhuma das {len(tentativas)} peças do ombro deu uma clavícula; "
                      f"plano pelo acrómio da omoplata (A2).")
        omoplatas = [p for p in candidatas if p["altura_mm"] < ALTURA_MAX_OMOPLATA * comprimento]
        if not omoplatas:
            avisos.append(f"À {lado}: sem omoplata separada para o A2.")
            continue
        omoplata = max(omoplatas, key=lambda p: p["volume_cm3"])
        mascara = rotulos[omoplata["caixa"]] == omoplata["peca"]
        a2 = acromio_pela_omoplata(volume, mascara, omoplata["caixa"], meio_x, comprimento)
        if a2 is None:
            continue
        lado_mm = (meio_x - a2["x_mm"]) if lado == "direita" else (a2["x_mm"] - meio_x)
        fracao_a2 = (a2["ponta_dentro"][2] - z_pes) / comprimento
        margem_mm = MARGEM_PONTA_MEIO * comprimento
        problemas_a2 = []
        if lado_mm <= 0:
            problemas_a2.append(f"ponto do lado errado ({a2['x_mm'] - meio_x:+.0f} mm do meio)")
        elif lado_mm <= margem_mm:
            problemas_a2.append(f"ponto só {lado_mm:.0f} mm do lado certo (mínimo {margem_mm:.0f} mm)")
        if not JANELA_OMBRO[0] <= fracao_a2 <= JANELA_OMBRO[1]:
            problemas_a2.append(f"ponto fora da altura dos ombros ({fracao_a2:.0%})")
        lados[lado]["a2_rejeitado"] = {**a2, "problemas": problemas_a2} if problemas_a2 else None
        if problemas_a2:
            avisos.append(f"À {lado}: o A2 também não serve ({'; '.join(problemas_a2)}): plano não encontrado.")
            continue
        # Correção (19/11): as mesmas verificações da clavícula (lado certo por mais de MARGEM_PONTA_MEIO e
        # altura dos ombros) aplicam-se ao ponto do A2. CASO14: o A2 esquerdo deu um ponto a meio do peito,
        # ~50 mm do meio, e era aceite sem verificação.
        lados[lado].update({"metodo_plano": "acrómio pela omoplata (A2)", "omoplata": omoplata, "a2": a2,
                            "valida": True, "peca": omoplata})
        lados[lado]["info"] = {**lados[lado]["info"], "x_mm": a2["x_mm"]}

    validos = {l: v for l, v in lados.items() if v.get("valida")}
    resultado = {"encontrado": len(validos) == 2, "lados": lados, "avisos": avisos}
    for lado, v in validos.items():
        resultado[f"x_{lado}_mm"] = v["info"]["x_mm"]
    return resultado


# ---------------------------------------------------------------------------------------------
# Metal (próteses, parafusos) - só aviso

LIMIAR_METAL_HU = 2500
# Osso mais denso ~2000 HU; o metal satura a TC (3071 na GE do IML). Acima de 2500 = metal.

MIN_VOXEIS_METAL = 20
# Um corte só conta como "com metal" se tiver pelo menos isto (ignora píxeis soltos de ruído).

JUNTAR_METAL = 0.02
# Zonas de metal a menos de 2 % do comprimento do corpo umas das outras contam como uma só.

AVISO_METAL_MIN_VOXEIS = 1000
# Só se avisa com metal a sério (prótese, parafusos). Grãos de 20-200 cubinhos (fecho do saco, clipes,
# elétrodos) davam dezenas de falsos alarmes no TESTE008.


def encontrar_metal(volume, tabela):
    """Em que alturas do corpo há metal. Devolve lista de zonas (fração do corpo de início e fim)."""
    z_pes, z_cabeca = comprimento_do_corpo(tabela)
    por_corte = np.array([(volume["hu"][k] > LIMIAR_METAL_HU).sum() for k in range(volume["hu"].shape[0])])
    com_metal = por_corte >= MIN_VOXEIS_METAL
    zonas = []
    bandas, n = ndimage.label(com_metal)
    for b in range(1, n + 1):
        ks = np.where(bandas == b)[0]
        z = indice_para_lps(volume, ks[[0, -1]], 0, 0)[:, 2]
        f = (np.sort(z) - z_pes) / (z_cabeca - z_pes)
        zona = {"fracao_inicio": float(f[0]), "fracao_fim": float(f[1]), "voxeis": int(por_corte[ks].sum())}
        if zonas and zona["fracao_inicio"] - zonas[-1]["fracao_fim"] <= JUNTAR_METAL:
            zonas[-1]["fracao_fim"] = zona["fracao_fim"]
            zonas[-1]["voxeis"] += zona["voxeis"]
        else:
            zonas.append(zona)
    return zonas


def avisos_metal(zonas):
    """Avisos se houver metal à altura da bacia/anca (estraga a crista) ou dos ombros (acrómio)."""
    avisos = []
    for zona in zonas:
        if zona["voxeis"] < AVISO_METAL_MIN_VOXEIS:
            continue
        for nome, (a, b) in (("bacia/anca (crista)", (0.45, 0.70)), ("ombros (acrómio)", (0.75, 0.90))):
            # Ombros só até 90 %: a 92 % está a boca (obturações e coroas dão metal e não interessam).
            if zona["fracao_inicio"] <= b and zona["fracao_fim"] >= a:
                avisos.append(f"Metal entre {zona['fracao_inicio']:.0%} e {zona['fracao_fim']:.0%} do corpo, "
                              f"à altura da {nome}: prótese? Verificar no Slicer.")
    return avisos


# ---------------------------------------------------------------------------------------------
# A zona completa (passo 4)

VERSAO_ZONA = "v2"
# v1 (5/11) -> v2 (9/11): verificação do lado e da altura da ponta da clavícula (ver encontrar_acromios).
# Correções sem mudar a versão (com o acordo do orientador): margem de 5 % (12/11), verificação do A2 e
# as duas reservas abaixo (19/11).

CRISTA_RESERVA = 0.62
# Reserva (19/11) se a crista não for encontrada (próteses da anca: CASO15): 62 % do comprimento do corpo.
# Desenvolvimento: crista a 61,7-62,8 %; casos de teste: 60,4-64,4 % (a reserva fica a -43 a +29 mm da crista).

METODO_SIMETRIA = "simetria"
# Reserva (19/11) de um plano sagital quando a clavícula e o A2 falham desse lado: o plano do outro lado
# (clavícula ou A2, nunca outro plano por simetria) espelhado pelo meio do corpo. Nos casos em que os dois
# lados existem, o espelho fica a 14 mm do plano real (mediana; pior ±31 mm).


def _reservas(zona):
    """As duas reservas (19/11), sempre com aviso: plano por simetria e crista pelos 62 %."""
    for lado, outro in (("direita", "esquerda"), ("esquerda", "direita")):
        x_outro = zona[f"x_{outro}_mm"]
        if zona[f"x_{lado}_mm"] is None and x_outro is not None and zona[f"metodo_{outro}"] != METODO_SIMETRIA:
            zona[f"x_{lado}_mm"] = 2 * zona["meio_x_mm"] - x_outro
            zona[f"metodo_{lado}"] = METODO_SIMETRIA
            zona["avisos"].append(f"À {lado}: plano por simetria (espelho do plano da {outro} pelo meio do corpo, "
                                  f"x = {zona[f'x_{lado}_mm']:.0f}).")
    if zona["z_crista_mm"] is None:
        zona["z_crista_mm"] = zona["z_pes_mm"] + CRISTA_RESERVA * (zona["z_cabeca_mm"] - zona["z_pes_mm"])
        zona["avisos"].append(f"Crista pela reserva: {CRISTA_RESERVA:.0%} do comprimento do corpo "
                              f"(z = {zona['z_crista_mm']:.0f}).")


def calcular_zona(volume):
    """Os cortes da zona v2 a partir da TC (uma vez por TC; iguais para as 9 tentativas).
    Devolve um resumo pequeno (só números e texto, pronto a gravar em JSON)."""
    from pipeline.surface import isolar_corpo
    sem_mesa, _ = isolar_corpo(volume, limiar_hu=-500)
    # Sem a mesa: senão o apoio da cabeça e o tampo passam os 200 HU e entram nas peças de osso.
    rotulos, tabela, meio_x = pecas_de_osso(sem_mesa)
    crista = encontrar_crista_iliaca(sem_mesa, rotulos, tabela, meio_x)
    acromio = encontrar_acromios(sem_mesa, rotulos, tabela, meio_x)
    lados = acromio["lados"]
    zona = {
        "versao": VERSAO_ZONA,
        "z_crista_mm": crista["z_mm"],
        "x_direita_mm": acromio.get("x_direita_mm"),
        "x_esquerda_mm": acromio.get("x_esquerda_mm"),
        "metodo_direita": lados.get("direita", {}).get("metodo_plano"),
        "metodo_esquerda": lados.get("esquerda", {}).get("metodo_plano"),
        "meio_x_mm": meio_x,
        "z_pes_mm": crista["z_pes_mm"],
        "z_cabeca_mm": crista["z_cabeca_mm"],
        "avisos": crista["avisos"] + acromio["avisos"] + avisos_metal(encontrar_metal(sem_mesa, tabela)),
        # Metal na bacia ou nos ombros: só aviso (a zona não muda), para se confirmar a crista e o acrómio.
    }
    _reservas(zona)
    zona["completa"] = None not in (zona["z_crista_mm"], zona["x_direita_mm"], zona["x_esquerda_mm"])
    if not zona["completa"]:
        zona["avisos"].append("Zona incompleta: falta pelo menos um corte; não se avalia na zona.")
    return zona


def na_zona(pontos, zona):
    """Verdadeiro nos pontos (LPS, já alinhados) acima da crista e entre os dois planos sagitais."""
    if not zona.get("completa"):
        raise ValueError("A zona está incompleta: não dá para dizer que pontos estão dentro.")
    pontos = np.asarray(pontos)
    x_min, x_max = sorted((zona["x_direita_mm"], zona["x_esquerda_mm"]))
    return (pontos[:, 2] >= zona["z_crista_mm"]) & (pontos[:, 0] >= x_min) & (pontos[:, 0] <= x_max)
