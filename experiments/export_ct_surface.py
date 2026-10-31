"""
exporta a pele da tc para stl, para ver no slicer

uso (a partir da pasta projeto):
    python -m experiments.export_ct_surface
    python -m experiments.export_ct_surface --limiar -300 --passo 1
"""
import argparse
import time
from pathlib import Path

import trimesh

from pipeline.ct_io import listar_series, ler_volume
from pipeline.surface import extrair_pele, isolar_corpo, detetar_truncatura, manter_pecas_grandes, remover_mesa_por_presenca, encher_interior


def main():
    parser = argparse.ArgumentParser(description="Extrai a pele da TC e grava em STL.")
    parser.add_argument("--ct", default=r"C:\IML\CT")
    parser.add_argument("--serie", default="Corpo Inteiro PM")
    parser.add_argument("--limiar", type=float, default=-500, help="limiar em HU")
    parser.add_argument("--passo", type=int, default=1, help="1 = detalhe total, 2 = mais leve")
    parser.add_argument("--pasta_saida", default=r"C:\IML\resultados")
    parser.add_argument("--sem_mesa", action="store_true", help="remove mesa e saco antes de extrair")
    parser.add_argument("--fantoma", action="store_true", help="manequim oco: mesa pelo mapa de presença + encher o interior")
    args = parser.parse_args()

    
    # Nome do caso, tirado do caminho da TC: ...\assets\CASO1_9\CT\... -> "CASO1"
    # (o "_9" do fim da pasta é o número interno do caso na BD)
    partes = Path(args.ct).parts
    caso = None
    if "assets" in partes:
        i = partes.index("assets")
        if i + 1 < len(partes):
            caso = partes[i + 1].rsplit("_", 1)[0]

    # Nome simples no caso normal (cadáver: --sem_mesa, -500 HU, passo 1): pele_tc_CASO1.stl
    # Só se acrescenta ao nome o que for diferente do normal, para se saber sempre como foi feito
    extras = [caso] if caso else []
    if args.fantoma:
        extras.append("fantoma")
    elif not args.sem_mesa:
        extras.append("com_mesa")
    if args.limiar != -500:
        extras.append(f"{args.limiar:.0f}HU")
    if args.passo != 1:
        extras.append(f"passo{args.passo}")
    nome = "pele_tc" + "".join(f"_{e}" for e in extras) + ".stl"
    saida = Path(args.pasta_saida) / nome
    
    if saida.exists():
        raise SystemExit(f"Já existe {saida} - não sobrescrevo. Apaga-o à mão se quiseres repetir.")
    # Regra da especificação: nunca sobrescrever resultados.
    # O nome leva o limiar e o passo, para saberes sempre como foi feito.

    inicio = time.time()
    series = listar_series(args.ct)
    serie = [s for s in series.values() if s["descricao"] == args.serie][0]
    volume = ler_volume(serie["ficheiros"])
    print(f"TC lida em {time.time() - inicio:.0f} s")

    if args.fantoma:
      inicio = time.time()
      volume, info = remover_mesa_por_presenca(volume, limiar_hu=args.limiar)
      volume = encher_interior(volume, limiar_hu=args.limiar)
      volume, info_borracha = isolar_corpo(volume, limiar_hu=args.limiar)
      print(f"Borracha (boneco já cheio): {info_borracha['cubinhos_removidos']:,} cubinhos removidos")
      print(f"Mesa (presença) removida e interior cheio em {time.time() - inicio:.0f} s: "
            f"{info['pixeis_mesa']:,} píxeis de mesa por corte")

    if args.sem_mesa:
        inicio = time.time()
        volume, info_borracha = isolar_corpo(volume, limiar_hu=args.limiar)
        print(f"Borracha (cadáver): {info_borracha['cubinhos_removidos']:,} cubinhos removidos "
              f"em {time.time() - inicio:.0f} s")
    # Corpo real é cheio: a borracha sozinha tira mesa, saco e fitas, sem encher nada.
   
    trunc = detetar_truncatura(volume, limiar_hu=args.limiar)
    if trunc["cortes_cortados_lado"] or trunc["cortado_no_inicio"] or trunc["cortado_no_fim"]:
        print("AVISO: a TC corta o corpo - não cumpre o protocolo.")
        print(f"  de lado em {trunc['cortes_cortados_lado']} cortes "
              f"({trunc['fracao_cortes_lado']:.0%} do total)")
        print(f"  cortado no início: {trunc['cortado_no_inicio']} | no fim: {trunc['cortado_no_fim']}")
    else:
        print("TC sem cortes no corpo.")

    inicio = time.time()
    vertices, faces, n_removidas = extrair_pele(volume, limiar_hu=args.limiar, passo=args.passo, excluir=trunc["zona_sem_medicao"])
    print(f"Pele extraída em {time.time() - inicio:.0f} s: {len(vertices):,} pontos, {len(faces):,} triângulos "
          f"({n_removidas:,} triângulos de paredes falsas removidos)")
    
    minimo = vertices.min(axis=0)
    maximo = vertices.max(axis=0)
    print(f"Tamanho: {maximo[0]-minimo[0]:.0f} x {maximo[1]-minimo[1]:.0f} x {maximo[2]-minimo[2]:.0f} mm (x, y, z do doente)")

    saida.parent.mkdir(parents=True, exist_ok=True)
    trimesh.Trimesh(vertices, faces, process=False).export(saida)
    # process=False = grava os triângulos tal como estão, sem "arrumar" nada às escondidas.
    print(f"Gravado: {saida} ({saida.stat().st_size / 1e6:.0f} MB)")


if __name__ == "__main__":
    main()