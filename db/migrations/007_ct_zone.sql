-- Migração 007: zona de avaliação (tronco + cabeça) guardada por TC (05/11/2026)
-- ct_zone (nova): uma linha por série da TC (a mesma da pele), calculada uma vez a partir do osso.
-- registration_run: que zona usou e se houve consenso entre as tentativas.
-- registration_metric: sai a zone_version (só há uma versão da zona).
-- Corre-se uma única vez, na base de dados da app (tese_oficial).
-- Ao mesmo tempo muda o crc/registration.py (o INSERT das métricas deixa de usar a zone_version).

-- 1) Tabela nova: a zona de cada série da TC
CREATE TABLE `ct_zone` (
  `ct_zone_id` int NOT NULL AUTO_INCREMENT,
  `ct_series_id` int NOT NULL COMMENT 'Serie da TC de onde saiu a zona (a mesma da pele)',
  `complete` tinyint(1) NOT NULL COMMENT '1 = crista e os dois planos encontrados; 0 = falta algum (nao se avalia na zona)',
  `crest_z_mm` decimal(7,1) DEFAULT NULL COMMENT 'Topo da crista iliaca (LPS z): fica o que esta acima',
  `right_x_mm` decimal(7,1) DEFAULT NULL COMMENT 'Plano sagital direito (LPS x)',
  `left_x_mm` decimal(7,1) DEFAULT NULL COMMENT 'Plano sagital esquerdo (LPS x)',
  `right_method` varchar(16) DEFAULT NULL COMMENT 'clavicula (principal) ou omoplata (reserva); vazio = nao encontrado',
  `left_method` varchar(16) DEFAULT NULL COMMENT 'clavicula (principal) ou omoplata (reserva); vazio = nao encontrado',
  `midline_x_mm` decimal(7,1) DEFAULT NULL COMMENT 'Meio do corpo (LPS x)',
  `feet_z_mm` decimal(7,1) DEFAULT NULL COMMENT 'Osso mais baixo (pes)',
  `head_z_mm` decimal(7,1) DEFAULT NULL COMMENT 'Topo do cranio',
  `warnings` text COMMENT 'Avisos (metal, plano pela reserva, nao encontrado)',
  `computed_at` datetime NOT NULL,
  PRIMARY KEY (`ct_zone_id`),
  UNIQUE KEY `uq_ct_zone_series` (`ct_series_id`),
  CONSTRAINT `fk_ct_zone_ct_series` FOREIGN KEY (`ct_series_id`) REFERENCES `ct_series` (`ct_series_id`),
  CONSTRAINT `ck_ct_zone_methods` CHECK (
    (`right_method` IS NULL OR `right_method` IN ('clavicula', 'omoplata')) AND
    (`left_method` IS NULL OR `left_method` IN ('clavicula', 'omoplata'))
  )
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- 2) O alinhamento diz que zona usou e se houve consenso
ALTER TABLE `registration_run`
  ADD COLUMN `ct_zone_id` int DEFAULT NULL COMMENT 'Zona usada para avaliar e escolher' AFTER `ct_series_id`,
  ADD COLUMN `has_consensus` tinyint(1) DEFAULT NULL COMMENT '1 = consenso, 0 = sem consenso, vazio = nenhuma tentativa valida' AFTER `n_success`,
  ADD CONSTRAINT `fk_registration_run_ct_zone` FOREIGN KEY (`ct_zone_id`) REFERENCES `ct_zone` (`ct_zone_id`);

-- 3) Sai a zone_version das métricas (a chave única passa a ser tentativa + zona)
--    Tirar e pôr a chave no mesmo ALTER: a chave estrangeira da registration_id precisa sempre de um índice.
ALTER TABLE `registration_metric`
  DROP INDEX `uq_registration_metric`,
  ADD UNIQUE KEY `uq_registration_metric` (`registration_id`, `zone`);

ALTER TABLE `registration_metric`
  DROP COLUMN `zone_version`;
