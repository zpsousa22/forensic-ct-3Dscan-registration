"""Testa o alarme de divergência do ICP: tem de tocar quando deve e só quando deve.

Uso:  python -m tests.test_fine_base
"""
import numpy as np
import trimesh

from pipeline.alignment.fine_base import icp
from pipeline.alignment.fine_p2p import resolver_ponto_a_ponto
from pipeline.alignment.fine_p2pl import resolver_ponto_a_plano
from pipeline.errors import IcpDivergiu
from pipeline.transforms import construir, aplicar

forma = trimesh.creation.icosphere(subdivisions=4, radius=1)
forma.apply_scale([100, 70, 150])
# Elipsoide com 3 eixos diferentes. NÃO usar uma esfera: numa esfera o scan pode rodar
# à vontade sem se afastar da pele, e o ponto-a-plano fica a rodar para sempre.
tc = np.asarray(forma.vertices)
normais = np.asarray(forma.vertex_normals)


# Um 'resolver' que de propósito empurra o scan 5 mm para o lado em cada volta.
def resolver_estragado(origem, destino, *resto):
    passo = np.eye(4)
    passo[:3, 3] = [5.0, 0, 0]
    return passo


# 1) Fogo a sério: o alarme TEM de tocar
scan = tc + [1.0, 0, 0]
try:
    icp(scan, tc, np.eye(4), resolver_estragado, dist_max_mm=50)
    raise AssertionError("o alarme não tocou com um ICP a fugir")
except IcpDivergiu as erro:
    print("1) fogo a sério -> tocou:", erro)

# 2) Sem fogo: um ICP normal (p2p) a partir de um desvio pequeno NÃO pode tocar
movimento = construir((5, -3, 4), (10, -5, 8))
matriz, info = icp(aplicar(movimento, tc), tc, np.eye(4), resolver_ponto_a_ponto, dist_max_mm=50)
print(f"2) p2p normal -> não tocou; {info['iteracoes']} iterações, parou por {info['motivo_paragem']}")

# 3) Sem fogo, caso limite: p2pl a chegar a erro ~0 (pontos idênticos).
matriz, info = icp(aplicar(movimento, tc), tc, np.eye(4), resolver_ponto_a_plano, dist_max_mm=50,
                   normais_tc=normais)
print(f"3) p2pl até erro ~0 -> não tocou; {info['iteracoes']} iterações, parou por {info['motivo_paragem']}")

print("OK")
