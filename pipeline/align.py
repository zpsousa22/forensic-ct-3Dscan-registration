"""
alinhamento para a app: da tc (serie de superficie) e do scan (obj) ao resultado de uma receita.
junta numa so funcao o que os scripts de experiments fazem em passos separados
(export_ct_surface --sem_mesa -> run_pipeline -> measure_distances), sem metodos novos.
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

LIMIAR_HU = -500


def pele_da_tc(ficheiros_serie, caminho_stl):
    """Tira a pele da TC e guarda-a em STL. Se o STL já existir, lê-o em vez de o calcular.
    Mesma sequência do export_ct_surface --sem_mesa: isolar_corpo (tira mesa, saco e coisas finas,
    enche pulmões e gás) e marching cubes a -500 HU, sem as paredes falsas do campo de visão."""
    caminho_stl = Path(caminho_stl)
    if caminho_stl.exists():
        return trimesh.load(caminho_stl, process=False)
    # A pele é a parte lenta (minutos): calcula-se uma vez por série e reutiliza-se nas receitas todas

    volume = ler_volume(ficheiros_serie)
    volume, _ = isolar_corpo(volume, limiar_hu=LIMIAR_HU)
    trunc = detetar_truncatura(volume, limiar_hu=LIMIAR_HU)
    vertices, faces, _ = extrair_pele(volume, limiar_hu=LIMIAR_HU, passo=1, excluir=trunc["zona_sem_medicao"])

    malha = trimesh.Trimesh(vertices, faces, process=False)
    caminho_stl.parent.mkdir(parents=True, exist_ok=True)
    malha.export(caminho_stl)
    return malha


def alinhar(receita, malha_tc, scan):
    """Corre uma receita e mede as distâncias no scan todo.
    Devolve um dicionário pronto a gravar; se a receita falhar, status = "falha" com o motivo."""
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
    res = resumo_distancias(d)

    resultado.update({
        "status": "sucesso",
        "matriz": r["matriz"].tolist(),
        "fitness_grosseiro": r["qualidade_grosseira"]["fitness"],
        "fitness_final": r["qualidade_final"]["fitness"],
        "rmse_mm": r["qualidade_final"]["rmse_mm"],
        "xi": r["xi_final"],
        "scan_todo": {
            "pontos_pct": 100.0,
            "mediana_mm": res["mediana_mm"],
            "rms_mm": res["rms_mm"],
            "p95_mm": res["p95_mm"],
            "max_mm": res["hausdorff_mm"],
            "ate_2mm_pct": 100 * res["fracao_ate_2mm"],
            "ate_5mm_pct": 100 * res["fracao_ate_5mm"],
        },
        "detalhe": r,  # tudo o resto (parâmetros, info do grosseiro e do fino), para o JSON
        "duracao_s": time.time() - inicio,
    })
    return resultado


# --- Stub antigo: a app ainda o usa. Sai quando a app passar a chamar o alinhar. ---
def run_alignment(ct_path, scan_path, destination_path):
    try:
        with open(destination_path, "w") as output_file:
            output_file.write(f"CT: {ct_path}\n")
            output_file.write(f"Scan: {scan_path}\n")
        return True, None
    except OSError as exc:
        return False, f"Erro ao gerar o ficheiro de registration: {exc}"