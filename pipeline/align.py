"""
alinhamento para a app: da tc (serie de superficie) e do scan (obj) ao resultado de uma receita.
junta numa so funcao o que os scripts de experiments fazem em passos separados
(export_ct_surface --sem_mesa -> run_pipeline -> measure_distances), sem metodos novos.
com a zona (pipeline/zone.py), mede tambem so nos pontos do scan dentro da zona (tronco + cabeca).
"""
import time
from pathlib import Path

import trimesh

from pipeline.ct_io import ler_volume
from pipeline.surface import extrair_pele, isolar_corpo, detetar_truncatura
from pipeline.pipelines import correr, PIPELINE_VERSION
from pipeline.distances import distancia_a_superficie, resumo_distancias
from pipeline.transforms import aplicar
from pipeline.errors import ErroAlinhamento
from pipeline.zone import na_zona

LIMIAR_HU = -500


def pele_da_tc(ficheiros_serie, caminho_stl, volume=None):
    """Tira a pele da TC e guarda-a em STL. Se o STL já existir, lê-o em vez de o calcular.
    Mesma sequência do export_ct_surface --sem_mesa: isolar_corpo (tira mesa, saco e coisas finas,
    enche pulmões e gás) e marching cubes a -500 HU, sem as paredes falsas do campo de visão.
    Se já houver o volume lido (a zona também precisa dele), passa-se em volume e não se lê outra vez."""
    caminho_stl = Path(caminho_stl)
    if caminho_stl.exists():
        return trimesh.load(caminho_stl, process=False)
    # A pele é a parte lenta (minutos): calcula-se uma vez por série e reutiliza-se nas receitas todas

    if volume is None:
        volume = ler_volume(ficheiros_serie)
    volume, _ = isolar_corpo(volume, limiar_hu=LIMIAR_HU)
    trunc = detetar_truncatura(volume, limiar_hu=LIMIAR_HU)
    vertices, faces, _ = extrair_pele(volume, limiar_hu=LIMIAR_HU, passo=1, excluir=trunc["zona_sem_medicao"])

    malha = trimesh.Trimesh(vertices, faces, process=False)
    caminho_stl.parent.mkdir(parents=True, exist_ok=True)
    malha.export(caminho_stl)
    return malha


def _metricas(d, pontos_pct):
    """Os números de uma avaliação (scan todo ou zona), a partir das distâncias de cada ponto."""
    res = resumo_distancias(d)
    return {
        "pontos_pct": pontos_pct,
        "mediana_mm": res["mediana_mm"],
        "rms_mm": res["rms_mm"],
        "p95_mm": res["p95_mm"],
        "max_mm": res["hausdorff_mm"],
        "ate_2mm_pct": 100 * res["fracao_ate_2mm"],
        "ate_5mm_pct": 100 * res["fracao_ate_5mm"],
    }


def alinhar(receita, malha_tc, scan, zona=None):
    """Corre uma receita e mede as distâncias no scan todo e, com uma zona completa, só na zona.
    Devolve um dicionário pronto a gravar; se a receita falhar, status = "falha" com o motivo.
    Sem zona (ou sem pontos do scan dentro dela), resultado["zona"] = None."""
    inicio = time.time()
    resultado = {"receita": receita, "versao": PIPELINE_VERSION, "avisos": []}

    malha_scan = trimesh.Trimesh(scan["vertices"], scan["faces"], process=False)
    try:
        r = correr(
            receita, scan["vertices"], malha_tc.vertices,
            normais_vertices_tc=malha_tc.vertex_normals,
            normais_vertices_scan=malha_scan.vertex_normals,
        )
    except ErroAlinhamento as e:
        # Falha "conhecida" do pipeline (portão do grosseiro, ICP divergiu...): regista-se e segue
        resultado.update({"status": "falha", "avisos": [str(e)], "duracao_s": time.time() - inicio})
        return resultado

    # Distâncias no scan todo, como o measure_distances: o scan alinhado com os vértices
    # repetidos juntos (process=True), para cada ponto contar uma vez
    alinhado = trimesh.Trimesh(aplicar(r["matriz"], scan["vertices"]), scan["faces"], process=True)
    d = distancia_a_superficie(alinhado.vertices, malha_tc.vertices, malha_tc.faces)

    # Só na zona: os mesmos pontos e as mesmas distâncias, ficam os que caem dentro (acima da crista,
    # entre os dois planos dos braços)
    metricas_zona = None
    if zona is not None and zona.get("completa"):
        dentro = na_zona(alinhado.vertices, zona)
        if dentro.any():
            metricas_zona = _metricas(d[dentro], 100 * float(dentro.mean()))
        else:
            resultado["avisos"].append("Nenhum ponto do scan dentro da zona.")

    resultado.update({
        "status": "sucesso",
        "matriz": r["matriz"].tolist(),
        "fitness_grosseiro": r["qualidade_grosseira"]["fitness"],
        "fitness_final": r["qualidade_final"]["fitness"],
        "rmse_mm": r["qualidade_final"]["rmse_mm"],
        "xi": r["xi_final"],
        "motivo_paragem": r["info_fino"].get("motivo_paragem"),
        # Porque é que o ICP parou; "maximo_de_iteracoes" = desistiu (não pode ser escolhida)
        "scan_todo": _metricas(d, 100.0),
        "zona": metricas_zona,
        "detalhe": r,  # tudo o resto (parâmetros, info do grosseiro e do fino), para o JSON
        "duracao_s": time.time() - inicio,
    })
    return resultado


# ---------------------------------------------------------------------------------------------
# Encaixar o scan preenchido no simples (para o Modelo 3D com o preenchido)

RECEITA_ENCAIXE = "fpfh+trim"
# O mesmo método do alinhamento à TC: o trim ignora os remendos dos buracos (não têm par no simples).
ENCAIXE_MEDIANA_MAX_MM = 0.5
ENCAIXE_P95_MAX_MM = 1.0
# "Encaixou bem": é a mesma superfície, por isso tem de dar muito abaixo da resolução da TC (~1 mm).
# Caso 2 (5/11): mediana 0,009 mm, P95 0,03 mm; um encaixe errado dá milímetros ou centímetros.


def encaixar_preenchido(caminho_simples, caminho_preenchido):
    """Encaixa a exportação preenchida do Artec na simples (no caso 2 vinham a 501 mm uma da outra).
    Devolve a matriz preenchido -> simples e quão bem encaixou (distância de cada ponto do simples
    à superfície do preenchido já encaixado; devia dar quase zero). aceite = passou os dois limites."""
    from pipeline.scan_io import ler_scan
    import numpy as np

    inicio = time.time()
    simples = ler_scan(caminho_simples)
    preenchido = ler_scan(caminho_preenchido)
    malha_simples = trimesh.Trimesh(simples["vertices"], simples["faces"], process=True)
    malha_preenchido = trimesh.Trimesh(preenchido["vertices"], preenchido["faces"], process=True)
    # process=True junta os vértices repetidos (costuras da textura): cada ponto conta uma vez.

    r = correr(
        RECEITA_ENCAIXE, malha_preenchido.vertices, malha_simples.vertices,
        normais_vertices_tc=malha_simples.vertex_normals,
        normais_vertices_scan=malha_preenchido.vertex_normals,
    )
    matriz = r["matriz"]
    d = distancia_a_superficie(malha_simples.vertices, aplicar(matriz, malha_preenchido.vertices),
                               malha_preenchido.faces)
    res = resumo_distancias(d)
    cosseno = (np.trace(matriz[:3, :3]) - 1) / 2
    return {
        "receita": RECEITA_ENCAIXE,
        "matriz": matriz,
        "deslocamento_mm": float(np.linalg.norm(matriz[:3, 3])),
        "rotacao_graus": float(np.degrees(np.arccos(np.clip(cosseno, -1, 1)))),
        "mediana_mm": res["mediana_mm"],
        "p95_mm": res["p95_mm"],
        "max_mm": res["hausdorff_mm"],
        "aceite": res["mediana_mm"] <= ENCAIXE_MEDIANA_MAX_MM and res["p95_mm"] <= ENCAIXE_P95_MAX_MM,
        "limites_mm": {"mediana": ENCAIXE_MEDIANA_MAX_MM, "p95": ENCAIXE_P95_MAX_MM},
        "motivo_paragem": r["info_fino"].get("motivo_paragem"),
        "duracao_s": time.time() - inicio,
    }
