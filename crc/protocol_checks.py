# Perguntas do protocolo de aquisição (secção "Registos" do protocolo).
#
# Cada pergunta é Sim/Não. "Não" grava NULL na coluna respetiva; "Sim" grava a
# nota escrita pelo utilizador. A nota é obrigatória, exceto nas perguntas de
# OPTIONAL_NOTE: aí, se ficar vazia, grava-se o texto de EMPTY_NOTE_TEXT.
# A coluna na BD é sempre "obs_" + código da pergunta, por isso o código aqui e
# o nome da coluna andam sempre a par — ver db/migrations/ (001 e 002).
#
# Sempre que a lista de perguntas mudar, sobe-se o PROTOCOL_VERSION (e, se houver
# perguntas novas, faz-se a migração com as colunas novas).

# Versão das perguntas (v2 = protocolo de 29/10/2026). Grava-se em cada exame.
PROTOCOL_VERSION = 2

# Texto gravado quando a resposta é "Sim" numa pergunta de nota opcional e a nota ficou vazia
EMPTY_NOTE_TEXT = "Sim"

OBS_PREFIX = "obs_"

# (código, texto da pergunta). A ordem aqui é a ordem no formulário.
# Todas as perguntas estão formuladas para que "Sim" = há algo a registar.
CHECKS = {
    "ct": [
        ("param_change",        "Houve alteração aos parâmetros do protocolo?"),
        ("corpo_nao_exposto",   "O corpo estava tapado, para além da fita/pano da bacia?"),
        ("sem_fita",            "A fita da TC estava ausente?"),
        ("bracos_fora_posicao", "Algum braço estava fora da posição correta?"),
        ("fov_incompleto",      "A cabeça, o tronco, os ombros ou os úmeros ficaram fora do campo de reconstrução?"),
        ("bracos_truncados",    "Os antebraços ou as mãos ficaram truncados?"),
        ("regioes_nao_fiaveis", "Há regiões não fiáveis, para além da zona da fita/pano e das zonas apoiadas na mesa?"),
        ("outras",              "Outras observações?"),
    ],
    "scan": [
        ("param_change",        "Houve alteração aos parâmetros do protocolo?"),
        ("manipulacao",         "Houve manipulação do corpo entre TC e o Scan?"),
        ("corpo_nao_exposto",   "O corpo estava tapado, para além da fita/pano da bacia?"),
        ("perda_rastreio",      "Houve perdas de rastreio?"),
        ("sem_fecho_circuito",  "Faltou fazer o fecho de circuito?"),
        ("regioes_nao_fiaveis", "Há regiões não fiáveis, para além da zona da fita/pano e das zonas apoiadas na mesa?"),
        ("outras",              "Outras observações?"),
    ],
}
# Perguntas em que basta o "Sim": a caixa de nota aparece, mas pode ficar vazia
OPTIONAL_NOTE = {"sem_fita", "sem_fecho_circuito", "manipulacao", "outras"}

# Texto de cada pergunta, para mostrar respostas já gravadas sem ter de saber a
# modalidade. Se um dia uma pergunta sair do protocolo, o texto dela fica aqui
# para os registos antigos continuarem legíveis.

# Perguntas que saíram do protocolo (as colunas continuam na BD com os registos antigos)
RETIRED_LABELS = {
    "contorno_truncado":  "O contorno ficou truncado ou incompleto? (protocolo v1)",
    "sem_obj_referencia": "O objeto de referência esteve ausente do campo? (protocolo v1)",
}

LABELS = {**RETIRED_LABELS}
LABELS.update({codigo: texto for lista in CHECKS.values() for codigo, texto in lista})

#Função que devolve as perguntas de uma modalidade ("ct" ou "scan")
def get_checks(media_type):
    return CHECKS.get(media_type, [])


#Função que devolve o nome da coluna na BD para um código de pergunta
def column_for(code):
    return OBS_PREFIX + code


#Função que devolve o texto de uma pergunta a partir do código
def label_for(code):
    return LABELS.get(code, code)


#Função que valida as respostas antes de gravar.
# `answers` é {codigo: {"resposta": "sim"|"nao"|"", "nota": texto}}.
# Devolve (True, None) se estiver tudo bem, ou (False, mensagem) se faltar algo.
def validate_answers(media_type, answers):
    perguntas = get_checks(media_type)
    if not perguntas:
        return False, "Tipo de exame inválido."

    sem_resposta = []
    sem_nota = []

    for codigo, texto in perguntas:
        registo = answers.get(codigo) or {}
        resposta = (registo.get("resposta") or "").strip().lower()
        nota = (registo.get("nota") or "").strip()

        if resposta not in ("sim", "nao"):
            sem_resposta.append(texto)
        elif resposta == "sim" and not nota and codigo not in OPTIONAL_NOTE:
            sem_nota.append(texto)

    if sem_resposta:
        return False, "Falta responder a: " + "; ".join(sem_resposta)
    if sem_nota:
        return False, "Respondeste 'Sim' sem escrever a nota em: " + "; ".join(sem_nota)

    return True, None


#Função que converte as respostas no dicionário {coluna: valor} que vai para o INSERT.
# "Não" fica None (NULL na BD); "Sim" fica com a nota já sem espaços à volta.
# Nunca devolve string vazia — é isso que o CHECK da BD também impede.
def to_columns(media_type, answers):
    valores = {}
    for codigo, _texto in get_checks(media_type):
        registo = answers.get(codigo) or {}
        resposta = (registo.get("resposta") or "").strip().lower()
        nota = (registo.get("nota") or "").strip()
        if resposta == "sim":
            valores[column_for(codigo)] = nota or EMPTY_NOTE_TEXT
        else:
            valores[column_for(codigo)] = None
    return valores

# Perguntas cujo "Sim" é critério de rejeição do protocolo: o exame não deve ser considerado
REJECTION_CHECKS = {"corpo_nao_exposto", "fov_incompleto"}


#Função que resume as respostas de um exame num texto curto, para a coluna "Protocolo".
# `notes` é {codigo: nota ou None}, como vem da BD. Sem versão = exame sem protocolo.
def protocol_summary(protocol_version, notes):
    if protocol_version is None:
        return "—"
    registos = [codigo for codigo, nota in notes.items() if nota]
    if any(codigo in REJECTION_CHECKS for codigo in registos):
        return f"v{protocol_version} · ⚠ rejeitar"
    if not registos:
        return f"v{protocol_version} · OK"
    return f"v{protocol_version} · {len(registos)} registo(s)"