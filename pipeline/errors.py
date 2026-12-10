"""Erros do alinhamento TC <-> scan 3D.

Cada modo de falha tem a sua classe. Assim a interface consegue dizer
o que falhou ("o MTL está vazio") em vez de um erro genérico.

Todas herdam de ErroAlinhamento: quem chama o alinhamento pode apanhar
só esta classe e fica com todos os erros nossos, sem engolir bugs.

Só existem aqui os erros que algum código já usa. Os outros entram
quando o código que os levanta for escrito.
"""


# Base de todos os erros do alinhamento.
class ErroAlinhamento(Exception):
    pass


# Um ficheiro de que dependemos não existe (OBJ, MTL, textura...).
class FicheiroEmFalta(ErroAlinhamento):
    pass


# O ficheiro existe mas o conteúdo não serve (MTL vazio, sem textura...).
class MalhaInvalida(ErroAlinhamento):
    pass


# A distância entre cortes da TC não é constante (corte em falta, duplicado...).
class EspacamentoNaoUniforme(ErroAlinhamento):
    pass


# Os cortes da série não têm todos o mesmo tamanho ou tamanho de pixel.
class SerieInconsistente(ErroAlinhamento):
    pass


# Os cortes da TC não estão todos alinhados.
class GantryInclinada(ErroAlinhamento):
    pass


# Dois eixos do corpo têm tamanho quase igual - o PCA não os consegue distinguir.
class PCADegenerado(ErroAlinhamento):
    pass


# O ICP perdeu-se: os pares a menos de dist_max desapareceram (o scan fugiu da TC).
class IcpDivergiu(ErroAlinhamento):
    pass


# Depois do alinhamento grosseiro, o scan ficou longe demais da TC para o ICP começar.
class GrosseiroFalhou(ErroAlinhamento):
    pass
