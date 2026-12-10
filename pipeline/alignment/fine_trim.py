"""
ICP aparado (trimmed ICP, Chetverikov et al.): em cada iteração só os pares mais encostados contam.

Os piores (zonas que mexeram entre exames, zonas que só um dos lados tem) ficam de fora e deixam de puxar
o alinhamento. A fração que fica (xi) escolhe-se sozinha em cada iteração: o valor que minimiza
erro(xi) / xi**(1 + lambda). Sem o denominador, o "melhor" era ficar só com meia dúzia de pares perfeitos;
o denominador castiga ficar com poucos.

Depois de deitar fora os piores pares, o passo calcula-se com o ponto-a-plano.
"""
import numpy as np

from pipeline.alignment.fine_p2pl import resolver_ponto_a_plano

XI_MIN = 0.2   # nunca ficar com menos de 20% dos pares
LAMBDA = 2.0   # valor proposto por chetverikov et al. (referência a confirmar)


# Fração de pares a manter, a partir das distâncias ao quadrado de cada par.
def estimar_xi(dist2, xi_min=XI_MIN, lam=LAMBDA):
    ordenadas = np.sort(dist2)
    n = len(ordenadas)
    k = np.arange(1, n + 1)
    xi = k / n
    # Para cada k possível: ficar com os k melhores pares = ficar com a fração k/n.

    erro = np.cumsum(ordenadas) / k
    # Erro médio dos k melhores (soma acumulada / quantos são) - todos os k de uma vez.

    custo = erro / xi ** (1 + lam)
    custo[xi < xi_min] = np.inf
    return float(xi[np.argmin(custo)])
    # O xi com menor custo. Abaixo de xi_min não é permitido (infinito = nunca escolhido).


# Igual ao ponto-a-plano, mas antes deita fora os piores pares (fica só com a fração xi).
def resolver_trim(origem, destino, normais_destino, normais_origem=None):
    dist2 = ((origem - destino) ** 2).sum(axis=1)
    xi = estimar_xi(dist2)
    k = max(3, int(round(xi * len(dist2))))
    melhores = np.argsort(dist2)[:k]
    # Os índices dos k pares mais encostados.

    return resolver_ponto_a_plano(origem[melhores], destino[melhores], normais_destino[melhores])
