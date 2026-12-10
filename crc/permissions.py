"""Papéis e permissões da aplicação, num só sítio para não espalhar comparações de role pelos ficheiros.

O "admin" é a única conta fixa (criada com db/create_admin.py): a interface não permite criá-lo
nem promover outro utilizador a admin (ver ROLE_OPTIONS em UI/UI_users.py).
"""
ROLE_TECNICO = "Técnico"
ROLE_CONSULTOR = "Consultor"
ROLE_ADMIN = "admin"

# Ações da aplicação e os roles que as podem executar.
# `can()` ignora maiúsculas e espaços, por isso a capitalização usada aqui e na BD não importa.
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

# Diz se o role pode executar a ação (False se a ação não existir)
def can(role, action):
    allowed_roles = PERMISSIONS.get(action)
    if allowed_roles is None:
        return False

    normalized_role = _normalize(role)
    return any(_normalize(allowed) == normalized_role for allowed in allowed_roles)
