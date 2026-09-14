# Papéis e permissões da aplicação — sítio único para não espalhar comparações  de role por vários ficheiro
#
# "admin" é a única conta fixa (seed na BD); não é criável/promovível pela UI
# (ver ROLE_OPTIONS em UI/UI_users.py).

ROLE_TECNICO = "Técnico"
ROLE_CONSULTOR = "Consultor"
ROLE_ADMIN = "admin"

# Cada ação da matriz de permissões e que roles a podem executar.
# A comparação em `can()` ignora maiúsculas/minúsculas e espaços, por isso não
# importa a capitalização exata usada aqui nem a guardada na BD.
PERMISSIONS = {
    "ver_casos": [ROLE_TECNICO, ROLE_CONSULTOR, ROLE_ADMIN],
    "casos_criar_editar": [ROLE_TECNICO, ROLE_ADMIN],
    "casos_fechar_apagar": [ROLE_ADMIN],
    "assets_editar": [ROLE_TECNICO, ROLE_ADMIN],
    "visualizador_usar": [ROLE_TECNICO, ROLE_CONSULTOR, ROLE_ADMIN],
    "utilizadores_gerir": [ROLE_ADMIN],
    "audit_ver": [ROLE_ADMIN],
    "password_reset_outro": [ROLE_ADMIN],
}


def _normalize(role):
    return (role or "").strip().lower()

def can(role, action):
    #Devolve True se `role` tiver permissão para `action`.
    allowed_roles = PERMISSIONS.get(action)
    if allowed_roles is None:
        return False

    normalized_role = _normalize(role)
    return any(_normalize(allowed) == normalized_role for allowed in allowed_roles)
