"""
Leitura do scan 3D - obj, mtl e texturas

o artec exporta 3 coisas que dependem umas das outras
obj ->  a geometria (vertices, triangulos, coords de textura)
mtl -> diz que imagem e de que material
png -> as texturas

aqui lê-se o ficheiro e verifica-se que esta completo antes de alinhar, se faltar
alguma coisa (mtl vazio, textura que nao existe, obj sem coords de textura)
da erro logo em vez de continuar com dados meio partidos

ligar os ficheiros sempre pelo conteudo (mtllib no obj, map_Kd no mtl) e nunca
pelo nome dos ficheiros, ja vi que os nomes nao batem certo.
os originais so sao lidos, nunca alterados
"""

from pathlib import Path
from pipeline.errors import FicheiroEmFalta, MalhaInvalida
import numpy as np

def ler_mtl(caminho_mtl):
    """Lê um ficheiro MTL e devolve {nome_do_material: textura ou None}."""
    #devolve um dicionário.
    # Exemplo do que devolve: {'material_0': 'scan_teste1_1.png', 'material_1': None}
    # Lê-se: o material_0 usa a imagem scan_teste1_1.png; o material_1 não tem imagem.

    caminho_mtl = Path(caminho_mtl)
    # Converte o texto que recebemos (ex: "C:\IML\...\x.mtl") num objeto Path,
    # para podermos usar os métodos dele na linha seguinte

    if not caminho_mtl.is_file():
        raise FicheiroEmFalta(f"O MTL não existe: {caminho_mtl}")
    # Se o ficheiro não existir, pára aqui e levanta o erro.
    # O f"...{caminho_mtl}" mete o caminho dentro da mensagem, para quem lê o erro saber QUAL ficheiro falta.

    materiais = {}
    # Dicionário vazio. Vai ser preenchido à medida que o mtl é lido
    atual = None
    # Guarda o nome do material
    # Começa em None porque ainda não lemos nenhum "newmtl"

    with open(caminho_mtl, encoding="utf-8", errors="replace") as f:
        # Abre o ficheiro só para leitura (nunca escrevemos nos originais)

        for linha in f:
            partes = linha.strip().split(maxsplit=1)
            # .strip() tira espaços e a quebra de linha das pontas.
            # .split(maxsplit=1) corta no primeiro espaço, para proteger nomes de ficheiro com espaços:

            if len(partes) < 2:
                continue
            # Linha vazia ou com uma palavra não interessa, salta para a próxima
            # "continue" = passa já à linha seguinte do ciclo

            chave, valor = partes
            # Separa a lista em duas variáveis
            # chave = "map_Kd", valor = "scan_teste1_1.png"

            if chave == "newmtl":
                atual = valor
                materiais[atual] = None
            # "newmtl material_0" = começa um material novo chamado material_0.
            # passa a ser o material "atual" e entra no dicionário
            # sem textura (None) até aparecer um map_Kd.

            elif chave == "map_Kd" and atual is not None:
                materiais[atual] = valor
            # "map_Kd scan_teste1_1.png" = a imagem de cor do material atual
            # substitui o None pelo nome da imagem
            # O "atual is not None" protege um MTL mal feito que tenha
            # map_Kd antes de qualquer newmtl

            # todas as outras linhas (Ka, Kd, Ks, Ns, comentários #...)
            # não entram em nenhum if, por isso são ignoradas.

    if not materiais:
        raise MalhaInvalida(f"O MTL não define nenhum material (está vazio?): {caminho_mtl}")
    # Chegámos ao fim do ficheiro. Se o dicionário continua vazio, o MTL não tinha nada de útil
    # "not materiais" é True quando o dicionário está vazio.

    return materiais
    # Devolve o dicionario a quem chamou a função.


def encontrar_texturas(caminho_mtl, materiais):
    """Para cada material com textura, encontra a imagem no disco."""
    pasta = Path(caminho_mtl).parent
    # .parent = a pasta onde esta o MTL. As texturas procuram-se a partir daqui,
    # porque o map_Kd costuma ter só o nome do ficheiro, sem pasta.

    texturas = {}

    for material, textura in materiais.items():
        # .items() dá os pares do dicionário que a ler_mtl devolveu:
        # ("material_0", "scan_teste1_1.png"), ("material_1", None)

        if textura is None:
            texturas[material] = None
            continue
        # material sem imagem: não há nada a procurar, passa ao seguint

        textura = textura.replace("\\", "/")
        # Se o MTL foi gravado no Windows com "pasta\img.png", troca para "/".
        # O Path entende "/" em qualquer sistema.

        candidatos = [pasta / textura, pasta / Path(textura).name]
        # Dois sítios onde a imagem pode estar:
        #  1) o caminho tal como está no MTL, a partir da pasta do MTL
        #  2) só o nome do ficheiro, na pasta do MTL. Salva os casos em que o
        #     exportador gravou um caminho absoluto de OUTRO computador,
        #     tipo "C:\Users\tecnico\Desktop\scan.png".
        # O "/" entre Path's junta caminhos: pasta / "img.png" = pasta\img.png

        encontrada = None
        for candidato in candidatos:
            if candidato.is_file():
                encontrada = candidato
                break
        # Experimenta os candidatos por ordem e fica com o primeiro que existe.
        # "break" sai do ciclo assim que encontra.

        if encontrada is None:
            raise FicheiroEmFalta(
                f"A textura '{textura}' do material '{material}' não existe na pasta {pasta}"
            )
        # Nenhum candidato existe: o MTL aponta para uma imagem que não está lá.

        texturas[material] = encontrada

    return texturas
    # Ex: {'material_0': Path('C:/IML/teste1/scan_teste1_1.png'), 'material_1': None}

def resumir_obj(caminho_obj):
    """Percorre o OBJ uma vez e conta o que lá está, sem guardar a geometria."""
    caminho_obj = Path(caminho_obj)
    if not caminho_obj.is_file():
        raise FicheiroEmFalta(f"O OBJ não existe: {caminho_obj}")
    # Mesmo princípio da ler_mtl: se não existe, pára já.

    contagens = {"v": 0, "vt": 0, "vn": 0, "f": 0}
    # O que vamos contar. Num OBJ cada linha começa por uma etiqueta:
    #   v  = vértice (um ponto x y z)
    #   vt = coordenada de textura (onde esse ponto cai na imagem PNG)
    #   vn = normal (para onde a superfície aponta naquele ponto)
    #   f  = face (um triângulo, feito de 3 vértices)

    mtllib = []
    # Os MTL que o OBJ diz usar (linha "mtllib scan_teste1.mtl").
    usemtl = []
    # Os materiais usados nas faces (linha "usemtl material_0").
    # Lista sem repetidos: só nos interessa QUAIS aparecem.

    with open(caminho_obj, encoding="utf-8", errors="replace") as f:
        for linha in f:
            partes = linha.split(maxsplit=1)
            # Igual à ler_mtl: primeira palavra/resto.
            if not partes:
                continue
            # salta linha vazia

            chave = partes[0]
            valor = partes[1].strip() if len(partes) > 1 else ""
            # Se a linha tiver só uma palavra, o valor fica "" em vez de dar erro.

            if chave in contagens:
                contagens[chave] += 1
            # É v, vt, vn ou f: soma 1 à contagem dessa etiqueta.

            elif chave == "mtllib" and valor:
                mtllib.append(valor)
            # Guarda o nome do MTL. O "and valor" ignora um mtllib sem nome.

            elif chave == "usemtl" and valor not in usemtl:
                usemtl.append(valor)
            # Guarda o material, só se ainda não estiver na lista.

    return {"contagens": contagens, "mtllib": mtllib, "usemtl": usemtl}

def ler_vertices(caminho_obj):
    """Lê só os vértices (linhas 'v') do OBJ para uma tabela N x 3."""
    caminho_obj = Path(caminho_obj)
    if not caminho_obj.is_file():
        raise FicheiroEmFalta(f"O OBJ não existe: {caminho_obj}")

    linhas = []
    with open(caminho_obj, encoding="utf-8", errors="replace") as f:
        for linha in f:
            if linha.startswith("v "):
                linhas.append(linha[2:])
    # Guarda só as linhas de vértice, sem o "v " do início.
    # O espaço em "v " é importante: sem ele, "vt" e "vn" também entravam.

    if not linhas:
        raise MalhaInvalida(f"O OBJ não tem vértices: {caminho_obj}")

    numeros = np.array(" ".join(linhas).split(), dtype=np.float64)
    # Junta tudo num texto só, parte nos espaços, e o numpy converte
    # tudo para números de uma vez (muito mais rápido que linha a linha).
    # Fica uma fila comprida: [x1, y1, z1, x2, y2, z2, ...]
    # float64 = precisão dupla, não se perdem dígitos.

    if numeros.size != 3 * len(linhas):
        raise MalhaInvalida(
            f"Há linhas 'v' que não têm exatamente 3 números "
            f"({numeros.size} números para {len(linhas)} vértices): {caminho_obj}"
        )
    # Cada vértice tem de ter x, y, z. Se não bate certo (ex: o exportador
    # meteu cor x y z r g b), pára e avisa em vez de adivinhar.

    return numeros.reshape(-1, 3)
    # Dobra a fila numa tabela: uma linha por vértice, 3 colunas (x, y, z).


def ler_faces(caminho_obj):
    """Lê os triângulos (linhas 'f') e o material de cada um."""
    caminho_obj = Path(caminho_obj)
    if not caminho_obj.is_file():
        raise FicheiroEmFalta(f"O OBJ não existe: {caminho_obj}")

    faces_v = []            # para cada triângulo, os 3 vértices
    faces_vt = []           # para cada triângulo, as 3 coordenadas de textura
    material_da_face = []   # para cada triângulo, o material em vigor
    material_atual = None   # muda sempre que aparece um "usemtl"

    with open(caminho_obj, encoding="utf-8", errors="replace") as f:
        for numero_linha, linha in enumerate(f, start=1):
            # enumerate dá também o número da linha, para as mensagens de erro
            # dizerem ONDE está o problema.

            if linha.startswith("usemtl"):
                partes = linha.split(maxsplit=1)
                material_atual = partes[1].strip() if len(partes) > 1 else None
            # A partir daqui, todas as faces pertencem a este material,
            # até aparecer outro "usemtl".

            elif linha.startswith("f "):
                cantos = linha.split()[1:]
                # "f 12/15 13/16 14/17" -> ["12/15", "13/16", "14/17"]
                # O [1:] deita fora o "f".

                if len(cantos) != 3:
                    raise MalhaInvalida(
                        f"Linha {numero_linha}: face com {len(cantos)} vértices "
                        f"— só aceitamos triângulos: {caminho_obj}"
                    )
                # O OBJ permite quadrados e polígonos. O Artec só exporta
                # triângulos; se aparecer outra coisa, pára e avisa.

                v = []
                vt = []
                for canto in cantos:
                    partes = canto.split("/")
                    # "12/15" -> ["12", "15"]   |   "12" -> ["12"]   |   "12//7" -> ["12", "", "7"]
                    v.append(int(partes[0]))
                    if len(partes) > 1 and partes[1] != "":
                        vt.append(int(partes[1]))
                    else:
                        vt.append(0)
                    # 0 = "este canto não tem coordenada de textura".

                faces_v.append(v)
                faces_vt.append(vt)
                material_da_face.append(material_atual)

    if not faces_v:
        raise MalhaInvalida(f"O OBJ não tem faces: {caminho_obj}")

    faces_v = np.array(faces_v, dtype=np.int64)
    faces_vt = np.array(faces_vt, dtype=np.int64)
    # Listas -> tabelas numpy de 1 000 000 x 3 números inteiros.

    if (faces_v < 1).any() or (faces_vt < 0).any():
        raise MalhaInvalida(
            f"O OBJ usa índices negativos (relativos), que não são suportados: {caminho_obj}"
        )
    # O formato OBJ permite "-1" = "o último vértice que apareceu".
    # É raro e confuso; se aparecer, recusamos em vez de interpretar mal.

    return faces_v - 1, faces_vt - 1, material_da_face
    # O OBJ conta a partir de 1; o Python e o numpy a partir de 0.
    # Subtrair 1 converte. Nos vt, o "sem textura" passa de 0 para -1.

def ler_scan(caminho_obj):
    """Lê o scan completo (OBJ + MTL + texturas) e verifica que está tudo coerente."""
    caminho_obj = Path(caminho_obj)

    # 1) Que MTL é que o OBJ pede?
    resumo = resumir_obj(caminho_obj)
    if len(resumo["mtllib"]) != 1:
        raise MalhaInvalida(
            f"O OBJ devia apontar para 1 MTL e aponta para {len(resumo['mtllib'])}: {caminho_obj}"
        )
    caminho_mtl = caminho_obj.parent / resumo["mtllib"][0]
    # O MTL procura-se na mesma pasta do OBJ.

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
        # set() tira os repetidos: de um milhão de 'material_0' fica só um.
        if material not in materiais:
            raise MalhaInvalida(f"Há triângulos com o material '{material}', que não existe no MTL")
        if texturas[material] is None:
            raise MalhaInvalida(f"Há triângulos com o material '{material}', que não tem foto")
    # Todos os materiais usados têm de existir no MTL E ter foto.
    # É a regra "nunca inventar cor onde não há dados".

    # Tudo bem: devolve o pacote.
    return {
        "obj": caminho_obj,
        "mtl": caminho_mtl,
        "texturas": texturas,
        "vertices": vertices,
        "faces": faces_v,
        "faces_vt": faces_vt,
    }

def exportar_scan_alinhado(caminho_obj, matriz, pasta_destino, nome_obj):
    """Grava uma cópia do scan (OBJ + MTL + texturas) já posta na posição da TC pela matriz 4x4.

    Só mudam as linhas 'v' (pontos: roda e desloca) e 'vn' (normais: só roda). Tudo o resto
    (coordenadas da textura 'vt', triângulos 'f', materiais) fica igual, por isso a textura não se estraga.
    O MTL e as imagens copiam-se para a mesma pasta, com o map_Kd a apontar só para o nome da imagem.
    Os originais só são lidos. Devolve o caminho do OBJ novo."""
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
    texturas = encontrar_texturas(caminho_mtl, ler_mtl(caminho_mtl))
    # As mesmas verificações da leitura: se faltar o MTL ou uma imagem, pára antes de gravar o que quer que seja.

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
                # O mesmo que transforms.aplicar, um ponto de cada vez: rodar e depois deslocar.
            elif linha.startswith("vn "):
                x, y, z = map(float, linha.split()[1:4])
                linha = (f"vn {r00 * x + r01 * y + r02 * z:.6f} {r10 * x + r11 * y + r12 * z:.6f} "
                         f"{r20 * x + r21 * y + r22 * z:.6f}\n")
                # As normais são direções: só rodam, não se deslocam.
            elif linha.startswith("mtllib "):
                linha = f"mtllib {nome_mtl}\n"
            f_out.write(linha)
    os.replace(temporario, caminho_novo)
    return caminho_novo
