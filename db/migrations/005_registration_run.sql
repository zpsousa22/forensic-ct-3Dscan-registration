-- Migração 005: o alinhamento (um por clique) separado das tentativas (uma por receita) (01/11/2026)
-- registration_run (nova): o ALINHAMENTO = um clique em "Alinhar" (TC + scan, quem, quando, pasta, resumo, escolha)
-- registration: passa a ser a TENTATIVA (uma receita), ligada ao seu alinhamento por registration_run_id
-- Corre-se uma única vez, na base de dados da app (tese_oficial).

-- 1) Tabela nova: o alinhamento
CREATE TABLE `registration_run` (
  `registration_run_id` int NOT NULL AUTO_INCREMENT,
  `run_uuid` varchar(36) NOT NULL COMMENT 'Codigo unico do clique (os 8 primeiros caracteres estao no nome da pasta)',
  `ct_id` int NOT NULL,
  `scan_id` int NOT NULL,
  `ct_series_id` int DEFAULT NULL COMMENT 'Serie da TC usada para a pele',
  `operator_id` int NOT NULL,
  `started_at` datetime NOT NULL,
  `duration_s` decimal(7,1) DEFAULT NULL COMMENT 'Duracao total do clique',
  `link` varchar(255) DEFAULT NULL COMMENT 'Pasta do alinhamento, dentro de Registration',
  `pipeline_version` varchar(16) DEFAULT NULL,
  `interval_ct_scan_min` int DEFAULT NULL COMMENT 'Minutos entre a aquisicao da TC e o inicio do scan',
  `status` varchar(16) NOT NULL DEFAULT 'a_correr' COMMENT 'a_correr, concluido ou interrompido',
  `n_recipes` int DEFAULT NULL COMMENT 'Tentativas gravadas',
  `n_success` int DEFAULT NULL COMMENT 'Tentativas com sucesso',
  `selection_reason` varchar(255) DEFAULT NULL COMMENT 'Porque foi escolhida a tentativa (ou porque nenhuma foi)',
  PRIMARY KEY (`registration_run_id`),
  UNIQUE KEY `uq_registration_run_uuid` (`run_uuid`),
  CONSTRAINT `fk_registration_run_ct` FOREIGN KEY (`ct_id`) REFERENCES `ct` (`ct_id`),
  CONSTRAINT `fk_registration_run_scan` FOREIGN KEY (`scan_id`) REFERENCES `scan` (`scan_id`),
  CONSTRAINT `fk_registration_run_ct_series` FOREIGN KEY (`ct_series_id`) REFERENCES `ct_series` (`ct_series_id`),
  CONSTRAINT `fk_registration_run_operator` FOREIGN KEY (`operator_id`) REFERENCES `operator` (`operator_id`),
  CONSTRAINT `ck_registration_run_status` CHECK (`status` IN ('a_correr', 'concluido', 'interrompido'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- 2) Cada tentativa passa a dizer a que alinhamento pertence
ALTER TABLE `registration`
  ADD COLUMN `registration_run_id` int DEFAULT NULL COMMENT 'Alinhamento (clique) a que esta tentativa pertence' AFTER `registration_id`,
  ADD KEY `idx_registration_registration_run` (`registration_run_id`),
  ADD CONSTRAINT `fk_registration_registration_run` FOREIGN KEY (`registration_run_id`) REFERENCES `registration_run` (`registration_run_id`);

-- 3) Os alinhamentos que já existem: um por cada run_id (ontem 3825d659, hoje a6778224)
--    A pasta é o link da tentativa sem o nome do ficheiro
INSERT INTO `registration_run` (run_uuid, ct_id, scan_id, ct_series_id, operator_id, started_at, duration_s, link,
                                pipeline_version, interval_ct_scan_min, status, n_recipes, n_success)
SELECT r.run_id, MIN(r.ct_id), MIN(r.scan_id), MIN(r.ct_series_id), MIN(r.operator_id),
       MIN(r.date), SUM(r.duration_s),
       MIN(LEFT(r.link, CHAR_LENGTH(r.link) - CHAR_LENGTH(SUBSTRING_INDEX(r.link, '/', -1)) - 1)),
       MIN(r.pipeline_version), MIN(r.interval_ct_scan_min), 'concluido',
       COUNT(*), SUM(r.status = 'sucesso')
FROM `registration` r
WHERE r.run_id IS NOT NULL
GROUP BY r.run_id;

-- A hora certa do clique de hoje (a coluna date da registration só tinha o dia)
UPDATE `registration_run` SET started_at = '2026-11-01 16:23:00' WHERE run_uuid LIKE 'a6778224%';

-- 4) Ligar cada tentativa ao seu alinhamento (as linhas 1 a 4, do stub antigo, ficam sem alinhamento)
UPDATE `registration` r
JOIN `registration_run` rr ON rr.run_uuid = r.run_id
SET r.registration_run_id = rr.registration_run_id;

-- 5) Tirar da registration o que passou a ser do alinhamento
ALTER TABLE `registration`
  DROP FOREIGN KEY `fk_registration_ct_series`,
  DROP INDEX `idx_registration_run`;

ALTER TABLE `registration`
  DROP COLUMN `run_id`,
  DROP COLUMN `ct_series_id`,
  DROP COLUMN `pipeline_version`,
  DROP COLUMN `interval_ct_scan_min`,
  DROP COLUMN `selection_reason`;