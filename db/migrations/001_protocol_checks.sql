-- Migração 001: registo do protocolo de aquisição nos exames de CT e Scan (set. 2026)
-- Reconstruída a 31/10/2026 a partir do esquema exportado do HeidiSQL (a original não foi guardada).
-- NÃO correr numa BD que já tem estas colunas: serve de registo e para instalar a BD de raiz.

-- 1) Quando foram gravadas as respostas ao protocolo
ALTER TABLE `asset`
  ADD COLUMN `checks_filled_at` datetime DEFAULT NULL
    COMMENT 'Momento em que as respostas ao protocolo foram gravadas';

-- 2) Perguntas do protocolo na TC (NULL = "Não"; texto = nota do "Sim")
ALTER TABLE `ct`
  ADD COLUMN `obs_param_change` text COMMENT 'Alteracao aos parametros do protocolo. NULL = nao',
  ADD COLUMN `obs_manipulacao` text COMMENT 'Manipulacao do corpo. NULL = nao',
  ADD COLUMN `obs_corpo_nao_exposto` text COMMENT 'Corpo nao exposto. NULL = nao',
  ADD COLUMN `obs_contorno_truncado` text COMMENT 'Contorno truncado ou incompleto. NULL = nao',
  ADD COLUMN `obs_sem_obj_referencia` text COMMENT 'Objeto de referencia ausente do campo. NULL = nao',
  ADD COLUMN `obs_regioes_nao_fiaveis` text COMMENT 'Regioes nao fiaveis. NULL = nao',
  ADD COLUMN `obs_outras` text COMMENT 'Outras observacoes. NULL = nao';

-- 3) Perguntas do protocolo no Scan
ALTER TABLE `scan`
  ADD COLUMN `obs_param_change` text COMMENT 'Alteracao aos parametros do protocolo. NULL = nao',
  ADD COLUMN `obs_manipulacao` text COMMENT 'Manipulacao do corpo. NULL = nao',
  ADD COLUMN `obs_perda_rastreio` text COMMENT 'Perdas de rastreio. NULL = nao',
  ADD COLUMN `obs_sem_fecho_circuito` text COMMENT 'Fecho de circuito nao realizado. NULL = nao',
  ADD COLUMN `obs_sem_obj_referencia` text COMMENT 'Objeto de referencia ausente do campo. NULL = nao',
  ADD COLUMN `obs_regioes_nao_fiaveis` text COMMENT 'Regioes nao fiaveis. NULL = nao',
  ADD COLUMN `obs_outras` text COMMENT 'Outras observacoes. NULL = nao';

-- 4) Regra "nota não pode ficar vazia": ou NULL ("Não"), ou texto a sério
ALTER TABLE `ct`
  ADD CONSTRAINT `ck_ct_obs_nao_vazio` CHECK (
    (`obs_param_change` IS NULL OR CHAR_LENGTH(TRIM(`obs_param_change`)) > 0) AND
    (`obs_manipulacao` IS NULL OR CHAR_LENGTH(TRIM(`obs_manipulacao`)) > 0) AND
    (`obs_corpo_nao_exposto` IS NULL OR CHAR_LENGTH(TRIM(`obs_corpo_nao_exposto`)) > 0) AND
    (`obs_contorno_truncado` IS NULL OR CHAR_LENGTH(TRIM(`obs_contorno_truncado`)) > 0) AND
    (`obs_sem_obj_referencia` IS NULL OR CHAR_LENGTH(TRIM(`obs_sem_obj_referencia`)) > 0) AND
    (`obs_regioes_nao_fiaveis` IS NULL OR CHAR_LENGTH(TRIM(`obs_regioes_nao_fiaveis`)) > 0) AND
    (`obs_outras` IS NULL OR CHAR_LENGTH(TRIM(`obs_outras`)) > 0)
  );

ALTER TABLE `scan`
  ADD CONSTRAINT `ck_scan_obs_nao_vazio` CHECK (
    (`obs_param_change` IS NULL OR CHAR_LENGTH(TRIM(`obs_param_change`)) > 0) AND
    (`obs_manipulacao` IS NULL OR CHAR_LENGTH(TRIM(`obs_manipulacao`)) > 0) AND
    (`obs_perda_rastreio` IS NULL OR CHAR_LENGTH(TRIM(`obs_perda_rastreio`)) > 0) AND
    (`obs_sem_fecho_circuito` IS NULL OR CHAR_LENGTH(TRIM(`obs_sem_fecho_circuito`)) > 0) AND
    (`obs_sem_obj_referencia` IS NULL OR CHAR_LENGTH(TRIM(`obs_sem_obj_referencia`)) > 0) AND
    (`obs_regioes_nao_fiaveis` IS NULL OR CHAR_LENGTH(TRIM(`obs_regioes_nao_fiaveis`)) > 0) AND
    (`obs_outras` IS NULL OR CHAR_LENGTH(TRIM(`obs_outras`)) > 0)
  );