"""
Alinhamento grosseiro por FPFH + RANSAC.

1. Simplifica muito as duas peles (voxel de 10 mm): para o grosseiro chega e fica rápido.
2. FPFH: em cada ponto, uma "impressão digital" da forma da pele à volta (como as normais dos vizinhos
   se inclinam umas em relação às outras).
3. Emparelha pontos do scan e da TC com impressões digitais parecidas; muitos pares estão errados
   (há muita pele parecida).
4. RANSAC: tira 3 pares ao acaso, calcula a posição que eles dão e conta quantos outros pares concordam;
   repete muitas vezes e fica com a melhor.

Ao contrário do PCA, não depende da forma global do corpo nem adivinha o sentido dos eixos.
O FPFH e o RANSAC são os do Open3D (peças de base, como as normais): o grosseiro não tem ciclo nosso para
instrumentar.
"""
import numpy as np
import open3d as o3d

VOXEL_MM = 10.0   # simplificação só para o grosseiro (o ICP continua a usar a de 3 mm)
SEMENTE = 0       # o ransac tira pares ao acaso: semente fixa para ser repetível


# Nuvem do open3d com normais, simplificada por voxel (as normais são a média do cubo).
def nuvem_simplificada(pontos, normais, voxel_mm):
    nuvem = o3d.geometry.PointCloud()
    nuvem.points = o3d.utility.Vector3dVector(np.asarray(pontos, dtype=np.float64))
    nuvem.normals = o3d.utility.Vector3dVector(np.asarray(normais, dtype=np.float64))
    reduzida = nuvem.voxel_down_sample(voxel_mm)
    reduzida.normalize_normals()
    return reduzida
    # Usamos as NOSSAS normais (já viradas para fora); a média de várias normais
    # deixa de ter comprimento 1, por isso normaliza-se no fim.


# Uma impressão digital FPFH (33 números) por ponto, com vizinhos até 5 x voxel.
def impressoes_digitais(nuvem, voxel_mm):
    return o3d.pipelines.registration.compute_fpfh_feature(
        nuvem, o3d.geometry.KDTreeSearchParamHybrid(radius=5 * voxel_mm, max_nn=100))


# Devolve a matriz do alinhamento grosseiro por FPFH + RANSAC e a informação da votação.
def alinhar_fpfh(pontos_scan, pontos_tc, limiar_mm, normais_scan, normais_tc,
                 voxel_mm=VOXEL_MM, semente=SEMENTE):
    scan = nuvem_simplificada(pontos_scan, normais_scan, voxel_mm)
    tc = nuvem_simplificada(pontos_tc, normais_tc, voxel_mm)

    o3d.utility.random.seed(semente)
    reg = o3d.pipelines.registration
    resultado = reg.registration_ransac_based_on_feature_matching(
        scan, tc, impressoes_digitais(scan, voxel_mm), impressoes_digitais(tc, voxel_mm),
        mutual_filter=True,
        # Só fica um par se o ponto da TC também escolher aquele ponto do scan como o mais parecido.
        max_correspondence_distance=1.5 * voxel_mm,
        # Na votação, um par "concorda" se ficar a menos de 15 mm.
        estimation_method=reg.TransformationEstimationPointToPoint(False),
        # False = sem escala: só rotação e translação.
        ransac_n=3,
        checkers=[reg.CorrespondenceCheckerBasedOnEdgeLength(0.9),
                  reg.CorrespondenceCheckerBasedOnDistance(1.5 * voxel_mm)],
        # Filtros rápidos: deita fora logo os trios de pares que não fazem sentido.
        criteria=reg.RANSACConvergenceCriteria(100000, 0.999))
        # No máximo 100 mil tentativas; pára antes se tiver 99,9% de confiança.

    matriz = np.asarray(resultado.transformation).copy()
    return matriz, {"fitness_ransac": float(resultado.fitness),
                    "rmse_ransac_mm": float(resultado.inlier_rmse),
                    "pares_concordantes": len(resultado.correspondence_set),
                    "pontos_scan": len(scan.points), "pontos_tc": len(tc.points),
                    "voxel_mm": voxel_mm, "semente": semente}
