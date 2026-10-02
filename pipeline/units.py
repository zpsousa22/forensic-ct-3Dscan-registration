import numpy as np

from pipeline.errors import UnidadesImpossiveis

# Quantos mm vale 1 unidade de cada tipo.
FATORES_PARA_MM = {"mm": 1, "cm": 10, "m": 1000}

# Tamanho plausível da maior medida de um corpo inteiro, em mm.
TAMANHO_MIN_MM = 300     # 30 cm
TAMANHO_MAX_MM = 2500    # 2,5 m
# Ficam em MAIÚSCULAS no topo por convenção: são valores fixos, e de fácil alteração se for necessário mudar a definição de "corpo humano plausível".


def tamanho_robusto(vertices):
    """Tamanho em cada eixo (x, y, z), ignorando os 0,5% de pontos mais extremos."""
    baixo = np.percentile(vertices, 0.5, axis=0)
    alto = np.percentile(vertices, 99.5, axis=0)
    # percentile(…, 0.5) = o valor abaixo do qual estão só 0,5% dos pontos.
    # axis=0 = faz a conta separadamente para a coluna x, a y e a z.
    # Um ponto perdido a 3 metros fica de fora e não estraga a medida.
    #  Serve para detetar as unidades, não é uma medida anatómica pode cortar partes reais e salientes (pés, nariz).
    return alto - baixo


def detetar_unidades(vertices):
    """Descobre em que unidade está o scan, pelo tamanho do corpo."""
    tamanho = tamanho_robusto(vertices)
    maior = tamanho.max()
    # A maior das três medidas = a altura do corpo (deitado).

    possiveis = []
    for unidade, fator in FATORES_PARA_MM.items():
        if TAMANHO_MIN_MM <= maior * fator <= TAMANHO_MAX_MM:
            possiveis.append(unidade)
    # Para cada unidade: "se fosse esta, o corpo teria quantos mm?"
    # Se der entre 300 e 2500, é possível.
    # Ex: maior = 1809 → mm: 1809 ✔   cm: 18 090 ✘   m: 1 809 000 ✘

    if len(possiveis) != 1:
        raise UnidadesImpossiveis(
            f"A maior medida do scan é {maior:.3f} (sem unidades). "
            f"Não encaixa num corpo entre {TAMANHO_MIN_MM} e {TAMANHO_MAX_MM} mm "
            f"em nenhuma unidade ({', '.join(FATORES_PARA_MM)})."
        )
    # Nenhuma encaixa: para e diz o valor medido, para se analisar o que se passa.
    # O :.3f mostra o número com 3 casas decimais.

    unidade = possiveis[0]
    return {
        "unidade": unidade,
        "fator_para_mm": FATORES_PARA_MM[unidade],
        "tamanho": tamanho,
        "maior_mm": maior * FATORES_PARA_MM[unidade],
    }
    # a função NÃO converte o scan só diz a unidade e o fator