"""
Leitura do scan 3D (OBJ, MTL e texturas).

O Artec exporta três ficheiros que dependem uns dos outros: o OBJ (geometria: vértices, triângulos e coordenadas
de textura), o MTL (diz que imagem é de que material) e os PNG (as texturas).

Antes de alinhar, verifica-se que o scan está completo: se faltar alguma coisa (MTL vazio, textura inexistente,
OBJ sem coordenadas de textura) dá erro logo, em vez de continuar com dados a meio. Os ficheiros ligam-se sempre
pelo conteúdo (mtllib no OBJ, map_Kd no MTL) e nunca pelo nome, porque os nomes nem sempre batem certo.
Os originais só são lidos, nunca alterados.
"""

from pathlib import Path
from pipeline.errors import FicheiroEmFalta, MalhaInvalida
import numpy as np


# Lê um ficheiro MTL e devolve {nome_do_material: textura ou None}.
def ler_mtl(caminho_mtl):
    caminho_mtl = Path(caminho_mtl)

    if not caminho_mtl.is_file():
        raise FicheiroEmFalta(f"O MTL não existe: {caminho_mtl}")

    materiais = {}
    atual = None

    with open(caminho_mtl, encoding="utf-8", errors="replace") as f:
        for linha in f:
            # primeira palavra e resto (o resto pode ter espaços, ex.: nomes de ficheiro)
            partes = linha.strip().split(maxsplit=1)

            if len(partes) < 2:
                continue

            chave, valor = partes

            # "newmtl X" começa o material X (sem textura até aparecer um map_Kd);
            # "map_Kd img.png" é a imagem de cor do material atual. As outras linhas ignoram-se.
            if chave == "newmtl":
                atual = valor
                materiais[atual] = None
            elif chave == "map_Kd" and atual is not None:
                materiais[atual] = valor

    if not materiais:
        raise MalhaInvalida(f"O MTL não define nenhum material (está vazio?): {caminho_mtl}")

    return materiais


# Para cada material com textura, encontra a imagem no disco.
def encontrar_texturas(caminho_mtl, materiais):
    pasta = Path(caminho_mtl).parent

    texturas = {}

    for material, textura in materiais.items():
        if textura is None:
            texturas[material] = None
            continue

        textura = textura.replace("\\", "/")

        # O caminho do MTL, ou só o nome do ficheiro na pasta do MTL (o exportador pode ter
        # gravado um caminho absoluto de outro computador)
        candidatos = [pasta / textura, pasta / Path(textura).name]

        encontrada = None
        for candidato in candidatos:
            if candidato.is_file():
                encontrada = candidato
                break

        if encontrada is None:
            raise FicheiroEmFalta(
                f"A textura '{textura}' do material '{material}' não existe na pasta {pasta}"
            )

        texturas[material] = encontrada

    return texturas


# Percorre o OBJ uma vez e conta o que lá está, sem guardar a geometria.
def resumir_obj(caminho_obj):
    caminho_obj = Path(caminho_obj)
    if not caminho_obj.is_file():
        raise FicheiroEmFalta(f"O OBJ não existe: {caminho_obj}")

    # Etiquetas do OBJ: v = vértice, vt = coordenada de textura, vn = normal, f = face (triângulo)
    contagens = {"v": 0, "vt": 0, "vn": 0, "f": 0}

    mtllib = []   # MTL que o OBJ diz usar
    usemtl = []   # materiais usados nas faces, sem repetidos

    with open(caminho_obj, encoding="utf-8", errors="replace") as f:
        for linha in f:
            partes = linha.split(maxsplit=1)
            if not partes:
                continue

            chave = partes[0]
            valor = partes[1].strip() if len(partes) > 1 else ""

            if chave in contagens:
                contagens[chave] += 1
            elif chave == "mtllib" and valor:
                mtllib.append(valor)
            elif chave == "usemtl" and valor not in usemtl:
                usemtl.append(valor)

    return {"contagens": contagens, "mtllib": mtllib, "usemtl": usemtl}


# Lê só os vértices (linhas 'v') do OBJ para uma tabela N x 3.
def ler_vertices(caminho_obj):
    caminho_obj = Path(caminho_obj)
    if not caminho_obj.is_file():
        raise FicheiroEmFalta(f"O OBJ não existe: {caminho_obj}")

    linhas = []
    with open(caminho_obj, encoding="utf-8", errors="replace") as f:
        for linha in f:
            if linha.startswith("v "):
                linhas.append(linha[2:])

    if not linhas:
        raise MalhaInvalida(f"O OBJ não tem vértices: {caminho_obj}")

    # Converte tudo de uma vez (muito mais rápido do que linha a linha): [x1, y1, z1, x2, ...]
    numeros = np.array(" ".join(linhas).split(), dtype=np.float64)

    if numeros.size != 3 * len(linhas):
        raise MalhaInvalida(
            f"Há linhas 'v' que não têm exatamente 3 números "
            f"({numeros.size} números para {len(linhas)} vértices): {caminho_obj}"
        )

    return numeros.reshape(-1, 3)


# Lê os triângulos (linhas 'f') e o material de cada um.
def ler_faces(caminho_obj):
    caminho_obj = Path(caminho_obj)
    if not caminho_obj.is_file():
        raise FicheiroEmFalta(f"O OBJ não existe: {caminho_obj}")

    faces_v = []            # para cada triângulo, os 3 vértices
    faces_vt = []           # para cada triângulo, as 3 coordenadas de textura
    material_da_face = []   # para cada triângulo, o material em vigor
    material_atual = None   # muda sempre que aparece um "usemtl"

    with open(caminho_obj, encoding="utf-8", errors="replace") as f:
        for numero_linha, linha in enumerate(f, start=1):
            if linha.startswith("usemtl"):
                partes = linha.split(maxsplit=1)
                material_atual = partes[1].strip() if len(partes) > 1 else None
            elif linha.startswith("f "):
                # "f 12/15 13/16 14/17" -> ["12/15", "13/16", "14/17"]
                cantos = linha.split()[1:]

                # O OBJ permite polígonos, mas o Artec só exporta triângulos
                if len(cantos) != 3:
                    raise MalhaInvalida(
                        f"Linha {numero_linha}: face com {len(cantos)} vértices "
                        f"— só aceitamos triângulos: {caminho_obj}"
                    )

                v = []
                vt = []
                for canto in cantos:
                    # "12/15", "12" ou "12//7" (vértice/textura/normal); 0 = canto sem coordenada de textura
                    partes = canto.split("/")
                    v.append(int(partes[0]))
                    if len(partes) > 1 and partes[1] != "":
                        vt.append(int(partes[1]))
                    else:
                        vt.append(0)

                faces_v.append(v)
                faces_vt.append(vt)
                material_da_face.append(material_atual)

    if not faces_v:
        raise MalhaInvalida(f"O OBJ não tem faces: {caminho_obj}")

    faces_v = np.array(faces_v, dtype=np.int64)
    faces_vt = np.array(faces_vt, dtype=np.int64)

    # Índices negativos (relativos ao fim) são raros e confusos: recusam-se em vez de se interpretar mal
    if (faces_v < 1).any() or (faces_vt < 0).any():
        raise MalhaInvalida(
            f"O OBJ usa índices negativos (relativos), que não são suportados: {caminho_obj}"
        )

    # O OBJ conta a partir de 1 e o numpy a partir de 0; nos vt, o "sem textura" passa de 0 para -1
    return faces_v - 1, faces_vt - 1, material_da_face


# Lê o scan completo (OBJ + MTL + texturas) e verifica que está tudo coerente.
def ler_scan(caminho_obj):
    caminho_obj = Path(caminho_obj)

    # 1) Que MTL é que o OBJ pede?
    resumo = resumir_obj(caminho_obj)
    if len(resumo["mtllib"]) != 1:
        raise MalhaInvalida(
            f"O OBJ devia apontar para 1 MTL e aponta para {len(resumo['mtllib'])}: {caminho_obj}"
        )
    caminho_mtl = caminho_obj.parent / resumo["mtllib"][0]

    # 2) e 3) Ler o MTL e confirmar que as fotos existem.
    materiais = ler_mtl(caminho_mtl)
    texturas = encontrar_texturas(caminho_mtl, materiais)

    # 4) Pontos e triângulos.
    vertices = ler_vertices(caminho_obj)
    faces_v, faces_vt, material_da_face = ler_faces(caminho_obj)

    # 5) Verificar que os triângulos não apontam para o vazio nem para fotos que não existem.
    if faces_v.max() >= len(vertices):
        raise MalhaInvalida(f"Há triângulos que apontam para pontos que não existem: {caminho_obj}")
    # Se o maior número usado pelos triângulos for maior que o último ponto,
    # há triângulos a apontar para o vazio.

    if (faces_vt < 0).any():
        raise MalhaInvalida(f"Há triângulos sem posição na foto — essas zonas ficariam sem cor: {caminho_obj}")
    # -1 era o "sem textura" (lembra-te: o 0 do OBJ passou a -1).

    if faces_vt.max() >= resumo["contagens"]["vt"]:
        raise MalhaInvalida(f"Há triângulos que apontam para posições na foto que não existem: {caminho_obj}")

    for material in set(material_da_face):
        if material not in materiais:
            raise MalhaInvalida(f"Há triângulos com o material '{material}', que não existe no MTL")
        if texturas[material] is None:
            raise MalhaInvalida(f"Há triângulos com o material '{material}', que não tem foto")
    # (todos os materiais usados têm de existir no MTL e ter foto: nunca se inventa cor onde não há dados)

    return {
        "obj": caminho_obj,
        "mtl": caminho_mtl,
        "texturas": texturas,
        "vertices": vertices,
        "faces": faces_v,
        "faces_vt": faces_vt,
    }


# Grava uma cópia do scan (OBJ + MTL + texturas) já posta na posição da TC pela matriz 4x4.
#
# Só mudam as linhas 'v' (pontos: roda e desloca) e 'vn' (normais: só roda). Tudo o resto
# (coordenadas da textura 'vt', triângulos 'f', materiais) fica igual, por isso a textura não se estraga.
# O MTL e as imagens copiam-se para a mesma pasta, com o map_Kd a apontar só para o nome da imagem.
# Os originais só são lidos. Devolve o caminho do OBJ novo.
def exportar_scan_alinhado(caminho_obj, matriz, pasta_destino, nome_obj):
    import os
    import shutil

    caminho_obj = Path(caminho_obj)
    pasta_destino = Path(pasta_destino)

    resumo = resumir_obj(caminho_obj)
    if len(resumo["mtllib"]) != 1:
        raise MalhaInvalida(
            f"O OBJ devia apontar para 1 MTL e aponta para {len(resumo['mtllib'])}: {caminho_obj}"
        )
    caminho_mtl = caminho_obj.parent / resumo["mtllib"][0]
    # As mesmas verificações da leitura: se faltar o MTL ou uma imagem, pára antes de gravar o que quer que seja
    texturas = encontrar_texturas(caminho_mtl, ler_mtl(caminho_mtl))

    pasta_destino.mkdir(parents=True, exist_ok=True)

    # 1) As imagens: copiadas com o mesmo nome
    for textura in set(t for t in texturas.values() if t is not None):
        shutil.copy2(textura, pasta_destino / textura.name)

    # 2) O MTL: igual, mas o map_Kd passa a ter só o nome da imagem (já está ao lado)
    nome_mtl = Path(resumo["mtllib"][0].replace("\\", "/")).name
    with open(caminho_mtl, encoding="utf-8", errors="replace") as f_in, \
            open(pasta_destino / nome_mtl, "w", encoding="utf-8", newline="\n") as f_out:
        for linha in f_in:
            partes = linha.strip().split(maxsplit=1)
            if len(partes) == 2 and partes[0] == "map_Kd":
                linha = f"map_Kd {Path(partes[1].replace(chr(92), '/')).name}\n"
            f_out.write(linha)

    # 3) O OBJ, linha a linha (são ~160 MB: não se carrega tudo de uma vez).
    # Grava-se primeiro com outro nome e só no fim se troca: nunca fica um OBJ a meio com o nome certo.
    r = np.asarray(matriz, dtype=np.float64)
    r00, r01, r02, tx = r[0]
    r10, r11, r12, ty = r[1]
    r20, r21, r22, tz = r[2]
    caminho_novo = pasta_destino / nome_obj
    temporario = caminho_novo.with_suffix(".obj.parcial")
    with open(caminho_obj, encoding="utf-8", errors="replace") as f_in, \
            open(temporario, "w", encoding="utf-8", newline="\n") as f_out:
        for linha in f_in:
            if linha.startswith("v "):
                x, y, z = map(float, linha.split()[1:4])
                linha = (f"v {r00 * x + r01 * y + r02 * z + tx:.6f} {r10 * x + r11 * y + r12 * z + ty:.6f} "
                         f"{r20 * x + r21 * y + r22 * z + tz:.6f}\n")
                # o mesmo que transforms.aplicar, um ponto de cada vez: rodar e depois deslocar
            elif linha.startswith("vn "):
                x, y, z = map(float, linha.split()[1:4])
                linha = (f"vn {r00 * x + r01 * y + r02 * z:.6f} {r10 * x + r11 * y + r12 * z:.6f} "
                         f"{r20 * x + r21 * y + r22 * z:.6f}\n")
                # as normais são direções: só rodam, não se deslocam
            elif linha.startswith("mtllib "):
                linha = f"mtllib {nome_mtl}\n"
            f_out.write(linha)
    os.replace(temporario, caminho_novo)
    return caminho_novo
