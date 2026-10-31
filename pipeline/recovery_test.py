"""
teste de recuperacao: mexe-se uma copia da pele da tc com um movimento conhecido,
alinha-se, e mede-se quanto o metodo ficou longe de desfazer esse movimento.

o "scan falso" e a mesma pele, mas com pontos tirados ao calhas por cima dos triangulos:
mesma superficie, pontos diferentes (como um scan verdadeiro). com os mesmos vertices
cada ponto encontrava o seu gemeo e o erro dava 0,000 - batota.
"""
import numpy as np
import trimesh
import time
from pipeline.alignment.fine_base import icp
from pipeline.errors import ErroAlinhamento
from pipeline.prepare import subamostrar, calcular_normais
from pipeline.transforms import aplicar, deslocamento_rms, decompor


def scan_falso(malha, n_pontos, semente):
    """n_pontos ao calhas em cima dos triângulos da malha, cada um com a normal do seu triângulo."""
    pontos, triangulos = trimesh.sample.sample_surface(malha, n_pontos, seed=semente)
    normais = malha.face_normals[triangulos]
    return np.asarray(pontos), np.asarray(normais)
    # sample_surface escolhe os triângulos com probabilidade proporcional à área
    # (triângulo grande recebe mais pontos) e um sítio ao calhas dentro de cada um.
    

def ensaio_fino(pontos_falso, normais_falso, tc, normais_tc, movimento, resolver, voxel_mm, dist_max_mm):
    """Um ensaio da versão A: mexe o scan falso, corre SÓ o ICP a partir do zero, mede o erro.
    tc e normais_tc: a pele da TC já simplificada (calcula-se uma vez para todos os ensaios)."""
    pontos = aplicar(movimento, pontos_falso)
    normais = normais_falso @ movimento[:3, :3].T
    # O scan falso mexido. As normais só rodam (são direções, não sítios).

    scan = subamostrar(pontos, voxel_mm)
    normais_scan = calcular_normais(scan, voxel_mm, pontos, normais)
    # Exatamente a mesma preparação que o scan verdadeiro leva no correr().

    inicio = time.time()
    try:
        matriz, info = icp(scan, tc, np.eye(4), resolver, dist_max_mm,
                           normais_tc=normais_tc, normais_scan=normais_scan)
    except ErroAlinhamento as erro:
        return {"falhou": True, "motivo": str(erro), "tempo_s": time.time() - inicio}
    # Se o ICP rebentar, é um resultado ("falhou"), não um erro do programa.

    resto_mm, resto_graus = decompor(matriz @ movimento)
    # matriz @ movimento = o que sobra depois de mexer e "desmexer". Perfeito = nada (0 mm, 0°).
    return {"falhou": False,
            "erro_mm": deslocamento_rms(matriz, np.linalg.inv(movimento), scan),
            "resto_translacao_mm": resto_mm, "resto_rotacao_graus": resto_graus,
            "iteracoes": info["iteracoes"], "motivo": info["motivo_paragem"],
            "tempo_s": time.time() - inicio}
    # erro_mm = distância média entre onde cada ponto ficou e onde devia ter ficado.