# distancias do scan alinhado a pele da tc
# mede de ponto a superficie (ao triangulo mais proximo) e nao so ao vertice mais proximo
# por isso da valores mais justos que o quality.py, que e so para guiar o alinhamento

import numpy as np
import open3d as o3d


def distancia_a_superficie(pontos, vertices_tc, faces_tc):
    """Para cada ponto, a distância (mm) ao triângulo mais próximo da malha da TC."""
    pontos = np.asarray(pontos, dtype=np.float64)
    vertices_tc = np.asarray(vertices_tc, dtype=np.float64)
    faces_tc = np.asarray(faces_tc, dtype=np.int64)

    # verificar antes de entrar no open3d: lá dentro um erro pode crashar sem mensagem
    if pontos.ndim != 2 or pontos.shape[1] != 3 or len(pontos) == 0:
        raise ValueError(f"pontos tem de ser (N, 3) com N > 0; veio {pontos.shape}")
    if not np.isfinite(pontos).all():
        raise ValueError("pontos tem NaN ou infinito")
    if faces_tc.ndim != 2 or faces_tc.shape[1] != 3 or len(faces_tc) == 0:
        raise ValueError(f"faces tem de ser (F, 3) com F > 0; veio {faces_tc.shape}")
    if faces_tc.min() < 0 or faces_tc.max() >= len(vertices_tc):
        raise ValueError("faces referem vértices que não existem")

    # monta a malha da TC no formato "novo" do open3d (tensores)
    malha = o3d.t.geometry.TriangleMesh()
    malha.vertex.positions = o3d.core.Tensor(vertices_tc.astype(np.float32))
    malha.triangle.indices = o3d.core.Tensor(faces_tc.astype(np.int32))

    # a "cena" organiza os triângulos para as perguntas serem rápidas
    cena = o3d.t.geometry.RaycastingScene()
    cena.add_triangles(malha)

    # pergunta: a que distância está cada ponto da superfície?
    consulta = o3d.core.Tensor(pontos.astype(np.float32))
    return cena.compute_distance(consulta).numpy().astype(np.float64)


def resumo_distancias(distancias):
    """Resume as distâncias em poucos números (todos em mm, menos as frações)."""
    distancias = np.asarray(distancias, dtype=np.float64)
    if distancias.ndim != 1 or len(distancias) == 0:
        raise ValueError("distancias tem de ser um vetor não vazio")
    return {
        "mediana_mm": float(np.median(distancias)),             # o ponto "típico"
        "rms_mm": float(np.sqrt((distancias ** 2).mean())),    # média que castiga os grandes
        "p95_mm": float(np.percentile(distancias, 95)),        # 95% dos pontos estão abaixo disto
        "hausdorff_mm": float(distancias.max()),               # o pior ponto; Hausdorff só num sentido (scan -> TC)
        "fracao_ate_2mm": float((distancias <= 2).mean()),     # fração (0 a 1) de pontos "verdes"
        "fracao_ate_5mm": float((distancias <= 5).mean()),
    }

# --- zona sobreposta: que pele do scan conta na avaliação (igual para os 9 métodos) ---
# critérios congelados em 2026-10-09 (ver to-do), antes dos resultados a sério:
# 1. fora: pele virada para a mesa (o scanner não a vê com o corpo deitado)
# 2. fora: o que a TC não viu (fora do campo de reconstrução)   <- ainda por fazer

DIRECAO_MESA = {
    "HFS": (0.0, 1.0, 0.0),   # de barriga para cima: mesa do lado das costas (+y em LPS)
    "FFS": (0.0, 1.0, 0.0),
    "HFP": (0.0, -1.0, 0.0),  # de barriga para baixo: mesa do lado da frente (-y)
    "FFP": (0.0, -1.0, 0.0),
}
ANGULO_MESA_GRAUS = 60.0


def virados_para_a_mesa(normais, posicao_doente, angulo_max_graus=ANGULO_MESA_GRAUS):
    """Verdadeiro nos pontos cuja normal aponta para a mesa (a menos de angulo_max da vertical).

    normais: (N, 3), JÁ na orientação da TC (LPS) - ou seja, depois de alinhar o scan.
    posicao_doente: o PatientPosition do DICOM (HFS, FFS, HFP, FFP).
    """
    if posicao_doente not in DIRECAO_MESA:
        raise ValueError(f"Posição do doente '{posicao_doente}' não suportada "
                         f"(só {', '.join(DIRECAO_MESA)}): não sei para que lado está a mesa.")
    mesa = np.array(DIRECAO_MESA[posicao_doente])
    return np.asarray(normais) @ mesa > np.cos(np.radians(angulo_max_graus))
    # Produto escalar = cosseno do ângulo entre a normal e a direção da mesa.
    # Maior que cos(60°) = 0,5 -> a normal aponta para a mesa com menos de 60° de inclinação.


FRACAO_CORONAL = 0.75  # coronal a 80 % da espessura do corpo, a contar da frente
def plano_coronal(vertices_tc, fracao=FRACAO_CORONAL):
    """y (LPS) do plano coronal que tira as costas: a 'fracao' da espessura do corpo, a contar da frente."""
    frente, costas = np.percentile(np.asarray(vertices_tc)[:, 1], [1, 99])
    # Percentis em vez de mínimo/máximo: um ponto solto não mexe no plano.
    return float(frente + fracao * (costas - frente))