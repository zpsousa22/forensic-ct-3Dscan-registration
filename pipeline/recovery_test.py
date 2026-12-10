"""
Teste de recuperação: mexe-se uma cópia da pele da TC com um movimento conhecido, alinha-se, e mede-se
quanto o método ficou longe de desfazer esse movimento.

O "scan falso" é a mesma pele, mas com pontos tirados ao acaso por cima dos triângulos: mesma superfície,
pontos diferentes (como um scan verdadeiro). Com os mesmos vértices, cada ponto encontrava o seu gémeo
e o erro dava 0,000, o que seria batota.
"""
import numpy as np
import trimesh
import time
from pipeline.alignment.fine_base import icp
from pipeline.errors import ErroAlinhamento
from pipeline.prepare import subamostrar, calcular_normais
from pipeline.transforms import aplicar, deslocamento_rms, decompor


# n_pontos ao acaso em cima dos triângulos da malha, cada um com a normal do seu triângulo.
def scan_falso(malha, n_pontos, semente):
    # sample_surface escolhe os triângulos com probabilidade proporcional à área
    pontos, triangulos = trimesh.sample.sample_surface(malha, n_pontos, seed=semente)
    normais = malha.face_normals[triangulos]
    return np.asarray(pontos), np.asarray(normais)


# Um ensaio da versão A: mexe o scan falso, corre SÓ o ICP a partir do zero, mede o erro.
# tc e normais_tc: a pele da TC já simplificada (calcula-se uma vez para todos os ensaios).
def ensaio_fino(pontos_falso, normais_falso, tc, normais_tc, movimento, resolver, voxel_mm, dist_max_mm):
    # as normais só rodam (são direções, não sítios)
    pontos = aplicar(movimento, pontos_falso)
    normais = normais_falso @ movimento[:3, :3].T

    # a mesma preparação que o scan verdadeiro leva em correr()
    scan = subamostrar(pontos, voxel_mm)
    normais_scan = calcular_normais(scan, voxel_mm, pontos, normais)

    inicio = time.time()
    try:
        matriz, info = icp(scan, tc, np.eye(4), resolver, dist_max_mm,
                           normais_tc=normais_tc, normais_scan=normais_scan)
    except ErroAlinhamento as erro:  # se o ICP rebentar é um resultado ("falhou"), não um erro do programa
        return {"falhou": True, "motivo": str(erro), "tempo_s": time.time() - inicio}

    # o que sobra depois de mexer e "desmexer": perfeito = nada (0 mm, 0°)
    resto_mm, resto_graus = decompor(matriz @ movimento)
    return {"falhou": False,
            "erro_mm": deslocamento_rms(matriz, np.linalg.inv(movimento), scan),
            "resto_translacao_mm": resto_mm, "resto_rotacao_graus": resto_graus,
            "iteracoes": info["iteracoes"], "motivo": info["motivo_paragem"],
            "tempo_s": time.time() - inicio}
