"""
script de inspecao - le a tc e o scan e imprime um resumo de tudo

e a primeira coisa a correr quando chegam dados novos, antes de alinhar.
nao faz nada de novo, so chama as funcoes do pipeline e mostra o resultado
"""
import argparse
import time

from pipeline.ct_io import listar_series, ler_volume
from pipeline.scan_io import ler_scan
from pipeline.units import detetar_unidades


def inspecionar_scan(caminho_obj):
    print("\n=== SCAN ===")
    inicio = time.time()
    # Guarda a hora de início, para no fim dizer quanto tempo demorou.

    scan = ler_scan(caminho_obj)
    unidades = detetar_unidades(scan["vertices"])
    # As tuas duas funções: lê tudo e descobre as unidades.

    print(f"OBJ:        {scan['obj']}")
    print(f"MTL:        {scan['mtl']}")
    for material, textura in scan["texturas"].items():
        print(f"Textura:    {material} -> {textura}")
    print(f"Pontos:     {len(scan['vertices']):,}")
    print(f"Triângulos: {len(scan['faces']):,}")
    # O :, põe separador de milhares: 499,998 em vez de 499998.

    x, y, z = unidades["tamanho"]
    print(f"Unidades:   {unidades['unidade']} (fator para mm: {unidades['fator_para_mm']})")
    print(f"Tamanho:    {x:.0f} x {y:.0f} x {z:.0f}  (sem os 0,5% extremos)")
    # O :.0f arredonda sem casas decimais.
    print(f"Tempo:      {time.time() - inicio:.0f} s")
    return scan, unidades


def inspecionar_tc(pasta, nome_serie):
    print("\n=== TC ===")
    inicio = time.time()
    series = listar_series(pasta)
    print(f"Pasta:        {pasta}")
    print(f"Séries:       {len(series)} encontradas")

    escolhidas = [s for s in series.values() if s["descricao"] == nome_serie]
    if len(escolhidas) != 1:
        raise SystemExit(f"Esperava 1 série chamada '{nome_serie}', encontrei {len(escolhidas)}.")
    # Procura a série pelo nome. Se não houver nenhuma (ou houver duas),
    # pára o script com uma mensagem clara em vez de escolher às cegas.

    serie = escolhidas[0]
    print(f"Série:        {serie['descricao']} | kernel {serie['kernel']} | {len(serie['ficheiros'])} ficheiros")

    volume = ler_volume(serie["ficheiros"])
    n_cortes, n_linhas, n_colunas = volume["hu"].shape
    dz, dy, dx = volume["espacamento_mm"]
    print(f"Volume:       {n_cortes} cortes x {n_linhas} x {n_colunas} pixels")
    print(f"Espaçamento:  {dz:.3f} mm entre cortes (espessura nominal {serie['espessura']})")
    # Mostra as duas lado a lado de propósito: assim vês sempre se há sobreposição.
    print(f"Pixel:        {dy:.3f} x {dx:.3f} mm")
    print(f"Tamanho:      {(n_cortes - 1) * dz:.0f} x {n_linhas * dy:.0f} x {n_colunas * dx:.0f} mm")
    print(f"HU:           min {volume['hu'].min():.0f} | max {volume['hu'].max():.0f}")
    print(f"Tempo:        {time.time() - inicio:.0f} s")
    return volume


def main():
    parser = argparse.ArgumentParser(description="Lê a TC e o scan e imprime um resumo.")
    parser.add_argument("--ct", default=r"C:\IML\CT", help="pasta da TC (DICOM)")
    parser.add_argument("--serie", default="Corpo Inteiro PM", help="descrição da série a usar")
    parser.add_argument("--obj", default=r"C:\IML\teste1\scan_teste1.obj", help="OBJ do scan")
    args = parser.parse_args()
    # Três opções, cada uma com um valor por defeito (os dados de teste).
    # Se não escreveres nada, usa esses. args.ct, args.serie e args.obj têm os valores.

    scan, unidades = inspecionar_scan(args.obj)
    volume = inspecionar_tc(args.ct, args.serie)

    print("\n=== COMPARAÇÃO ===")
    comprimento_tc = (volume["hu"].shape[0] - 1) * volume["espacamento_mm"][0]
    print(f"Zona coberta pela TC (cabeça-pés): {comprimento_tc:.0f} mm")
    print(f"Maior medida do scan:              {unidades['maior_mm']:.0f} mm")


if __name__ == "__main__":
    main()