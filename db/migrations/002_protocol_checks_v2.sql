-- Migração 002: perguntas do protocolo v2 (29/10/2026)
-- Corre-se uma única vez, na base de dados da app.

-- 1) Versão do protocolo em cada exame
ALTER TABLE `asset`
  ADD COLUMN `protocol_version` int DEFAULT NULL
    COMMENT 'Versao do protocolo das respostas. NULL = exame sem protocolo'
    AFTER `checks_filled_at`;

-- Os exames que já têm respostas foram feitos com a versão 1
UPDATE `asset` SET `protocol_version` = 1 WHERE `checks_filled_at` IS NOT NULL;

-- 2) Perguntas novas da TC
ALTER TABLE `ct`
  ADD COLUMN `obs_sem_fita` text
    COMMENT 'Fita da TC nao colocada/presa a mesa. NULL = nao' AFTER `obs_corpo_nao_exposto`,
  ADD COLUMN `obs_bracos_fora_posicao` text
    COMMENT 'Bracos nao ao lado do corpo. NULL = nao' AFTER `obs_sem_fita`,
  ADD COLUMN `obs_fov_incompleto` text
    COMMENT 'Cabeca/tronco/ombros/umeros fora do FOV. NULL = nao' AFTER `obs_bracos_fora_posicao`,
  ADD COLUMN `obs_bracos_truncados` text
    COMMENT 'Antebracos/maos truncados. NULL = nao' AFTER `obs_fov_incompleto`;

-- 3) Pergunta nova do scan
ALTER TABLE `scan`
  ADD COLUMN `obs_corpo_nao_exposto` text
    COMMENT 'Corpo nao exposto. NULL = nao' AFTER `obs_manipulacao`;

-- 4) Regra "nota não pode ficar vazia" para as colunas novas
ALTER TABLE `ct`
  ADD CONSTRAINT `ck_ct_obs_nao_vazio_v2` CHECK (
    (`obs_sem_fita` IS NULL OR CHAR_LENGTH(TRIM(`obs_sem_fita`)) > 0) AND
    (`obs_bracos_fora_posicao` IS NULL OR CHAR_LENGTH(TRIM(`obs_bracos_fora_posicao`)) > 0) AND
    (`obs_fov_incompleto` IS NULL OR CHAR_LENGTH(TRIM(`obs_fov_incompleto`)) > 0) AND
    (`obs_bracos_truncados` IS NULL OR CHAR_LENGTH(TRIM(`obs_bracos_truncados`)) > 0)
  );

ALTER TABLE `scan`
  ADD CONSTRAINT `ck_scan_obs_nao_vazio_v2` CHECK (
    `obs_corpo_nao_exposto` IS NULL OR CHAR_LENGTH(TRIM(`obs_corpo_nao_exposto`)) > 0
  );