"""Nomes das tabelas da base de dados, num só sítio para não se repetirem pelos ficheiros, e o conversor de estado."""
CASE_TABLE = "Case"
USER_TABLE = "user"
ASSET_TABLE = "asset"
CT_TABLE = "ct"
SCAN_TABLE = "scan"
REGISTRATION_TABLE = "registration"
MODEL_3D_TABLE = "model_3d"
OPERATOR_TABLE = "operator"
AUDIT_TABLE = "auditevent"
CT_SERIES_TABLE = "ct_series"
REGISTRATION_METRIC_TABLE = "registration_metric"
REGISTRATION_RUN_TABLE = "registration_run"
CT_ZONE_TABLE = "ct_zone"

# Converte 'Ativo'/'Inativo' (ou qualquer valor "verdadeiro"/"falso") para o formato 1/0 usado na BD
def to_db_status(status_text):
    if isinstance(status_text, str):
        return 1 if status_text.strip().lower() == "ativo" else 0
    return 1 if status_text else 0

