"""
receitas de alinhamento: que grosseiro + que fino, e a sequencia comum para todas

os parametros estao num so sitio e sao iguais para todas as receitas
(senao a comparacao deixa de ser justa).
PIPELINE_VERSION sobe sempre que algo muda os resultados - nunca misturar versoes.
"""
import numpy as np
from scipy.spatial import cKDTree
from pipeline.alignment.coarse_pca import alinhar_pca
from pipeline.alignment.coarse_fpfh import alinhar_fpfh
from pipeline.alignment.fine_base import icp
from pipeline.alignment.fine_p2p import resolver_ponto_a_ponto
from pipeline.alignment.fine_p2pl import resolver_ponto_a_plano
from pipeline.alignment.fine_trim import resolver_trim, estimar_xi
from pipeline.alignment.fine_gicp import resolver_gicp
from pipeline.alignment.sampling import amostrar_por_curvatura
from pipeline.errors import GrosseiroFalhou
from pipeline.prepare import subamostrar, calcular_normais
from pipeline.quality import avaliar
from pipeline.transforms import aplicar

PIPELINE_VERSION = "0.3"
# 0.3 (2/11/2026): saiu o alarme de divergência do erro robusto no fine_base.icp (falsos alarmes).

PARAMETROS = {
    "voxel_mm": 3.0,                  # tamanho do cubo da simplificação
    "limiar_grosseiro_mm": 20.0,      # "encostado" depois do grosseiro (ainda está a cm)
    "fitness_minimo_grosseiro": 0.2,  # o portão: abaixo disto não se segue para o ICP
    "dist_max_icp_mm": 50.0,          # pares mais longe do que isto não contam no ICP
    "limiar_qualidade_mm": 5.0,       # "encostado" na avaliação final
}

RECEITAS = {
    "pca+p2p": {"grosseiro": alinhar_pca, "fino": resolver_ponto_a_ponto, "precisa_normais": False, "precisa_normais_scan": False},
    "fpfh+p2p": {"grosseiro": alinhar_fpfh, "fino": resolver_ponto_a_ponto, "precisa_normais": True, "precisa_normais_scan": True},
    "pca+p2pl": {"grosseiro": alinhar_pca, "fino": resolver_ponto_a_plano, "precisa_normais": True, "precisa_normais_scan": False},
    "fpfh+p2pl": {"grosseiro": alinhar_fpfh, "fino": resolver_ponto_a_plano, "precisa_normais": True, "precisa_normais_scan": True},
    "pca+trim": {"grosseiro": alinhar_pca, "fino": resolver_trim, "precisa_normais": True, "precisa_normais_scan": False},
    "fpfh+trim": {"grosseiro": alinhar_fpfh, "fino": resolver_trim, "precisa_normais": True, "precisa_normais_scan": True},
    "fpfh+trim+curv": {"grosseiro": alinhar_fpfh, "fino": resolver_trim, "precisa_normais": True, "precisa_normais_scan": True, "curvatura": True},
    "pca+gicp": {"grosseiro": alinhar_pca, "fino": resolver_gicp, "precisa_normais": True, "precisa_normais_scan": True},
    "fpfh+gicp": {"grosseiro": alinhar_fpfh, "fino": resolver_gicp, "precisa_normais": True, "precisa_normais_scan": True},
}
# Cada receita diz só QUE peças usa. Acrescentar uma receita = acrescentar uma linha.   



def correr(nome_receita, vertices_scan, vertices_tc, parametros=PARAMETROS, normais_vertices_tc=None, normais_vertices_scan=None):
    """Corre uma receita do princípio ao fim e devolve tudo o que interessa guardar."""
    receita = RECEITAS[nome_receita]
    p = parametros

    scan = subamostrar(vertices_scan, p["voxel_mm"])
    tc = subamostrar(vertices_tc, p["voxel_mm"])
    # As duas peles com o mesmo voxel.
    normais_tc = None
    if receita["precisa_normais"]:
        if normais_vertices_tc is None:
            raise ValueError(f"A receita {nome_receita} precisa das normais da malha da TC.")
        normais_tc = calcular_normais(tc, p["voxel_mm"], vertices_tc, normais_vertices_tc)
    # Normais nos pontos simplificados da TC, viradas para fora com a ajuda da malha completa.

    normais_scan = None
    if receita["precisa_normais_scan"]:
        if normais_vertices_scan is None:
            raise ValueError(f"A receita {nome_receita} precisa das normais da malha do scan.")
        normais_scan = calcular_normais(scan, p["voxel_mm"], vertices_scan, normais_vertices_scan)
    # O mesmo para o scan (só o GICP precisa: usa a forma da pele dos dois lados).

    matriz_grosseira, info_grosseiro = receita["grosseiro"](scan, tc, p["limiar_grosseiro_mm"],normais_scan=normais_scan, normais_tc=normais_tc)
    # Todos os grosseiros recebem as normais; o PCA ignora-as, o FPFH precisa delas.
    qualidade_grosseira = avaliar(matriz_grosseira, scan, tc, p["limiar_grosseiro_mm"])

    if qualidade_grosseira["fitness"] < p["fitness_minimo_grosseiro"]:
        raise GrosseiroFalhou(
            f"Depois do alinhamento grosseiro só {qualidade_grosseira['fitness']:.0%} do scan ficou a menos de "
            f"{p['limiar_grosseiro_mm']} mm da TC (mínimo {p['fitness_minimo_grosseiro']:.0%}). Não sigo para o ICP."
        )
    # O portão. Falhar alto aqui é melhor do que dar ao ICP um ponto de partida inútil.

    scan_icp, normais_scan_icp = scan, normais_scan
    if receita.get("curvatura"):
        escolhidos = amostrar_por_curvatura(scan)
        scan_icp = scan[escolhidos]
        normais_scan_icp = normais_scan[escolhidos] if normais_scan is not None else None
    # Só o ICP usa a amostra. O grosseiro e as avaliações usam o scan todo,
    # para os números serem comparáveis com as outras receitas.

    matriz_final, info_fino = icp(scan_icp, tc, matriz_grosseira, receita["fino"], p["dist_max_icp_mm"], normais_tc=normais_tc, normais_scan=normais_scan_icp)
    qualidade_final = avaliar(matriz_final, scan, tc, p["limiar_qualidade_mm"])
    # O ICP começa onde o grosseiro acabou. A avaliação final é a função partilhada.
    distancias, _ = cKDTree(tc).query(aplicar(matriz_final, scan), distance_upper_bound=p["dist_max_icp_mm"])
    xi_final = estimar_xi(distancias[np.isfinite(distancias)] ** 2)
    # Sobreposição estimada: que fração dos pares (a menos de dist_max) encaixa bem no fim.
    # Calcula-se igual para todas as receitas, para se poder comparar.

    return {"receita": nome_receita, "versao": PIPELINE_VERSION, "parametros": dict(p),
            "matriz": matriz_final, "matriz_grosseira": matriz_grosseira,
            "qualidade_grosseira": qualidade_grosseira, "info_grosseiro": info_grosseiro,
            "info_fino": info_fino, "qualidade_final": qualidade_final, "xi_final": xi_final}