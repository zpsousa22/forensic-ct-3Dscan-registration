# Perguntas do protocolo de aquisição (secção "Registos" do protocolo).
#
# Cada pergunta é Sim/Não. "Não" grava NULL na coluna respetiva; "Sim" grava a
# nota escrita pelo utilizador, que é obrigatória. A coluna na BD é sempre
# "obs_" + código da pergunta, por isso o código aqui e o nome da coluna andam
# sempre a par — ver db/migrations/001_protocol_checks.sql.

OBS_PREFIX = "obs_"

# (código, texto da pergunta). A ordem aqui é a ordem no formulário.
# Todas as perguntas estão formuladas para que "Sim" = há algo a registar.
CHECKS = {
    "ct": [
        ("param_change",        "Houve alteração aos parâmetros do protocolo?"),
        ("manipulacao",         "Houve manipulação do corpo?"),
        ("corpo_nao_exposto",   "O corpo não estava exposto?"),
        ("contorno_truncado",   "O contorno ficou truncado ou incompleto?"),
        ("sem_obj_referencia",  "O objeto de referência esteve ausente do campo?"),
        ("regioes_nao_fiaveis", "Há regiões não fiáveis?"),
        ("outras",              "Outras observações?"),
    ],
    "scan": [
        ("param_change",        "Houve alteração aos parâmetros do protocolo?"),
        ("manipulacao",         "Houve manipulação do corpo?"),
        ("perda_rastreio",      "Houve perdas de rastreio?"),
        ("sem_fecho_circuito",  "Não foi feito fecho de circuito?"),
        ("sem_obj_referencia",  "O objeto de referência esteve ausente do campo?"),
        ("regioes_nao_fiaveis", "Há regiões não fiáveis?"),
        ("outras",              "Outras observações?"),
    ],
}

# Texto de cada pergunta, para mostrar respostas já gravadas sem ter de saber a
# modalidade. Se um dia uma pergunta sair do protocolo, o texto dela fica aqui
# para os registos antigos continuarem legíveis.
LABELS = {codigo: texto for lista in CHECKS.values() for codigo, texto in lista}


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
        elif resposta == "sim" and not nota:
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
        valores[column_for(codigo)] = nota if (resposta == "sim" and nota) else None
    return valores