-- Migração 004: resultados do alinhamento (31/10/2026)
-- registration: uma linha por receita corrida num par TC + scan. As receitas do mesmo
--   clique em "Alinhar" partilham o run_id; uma delas fica escolhida.
-- registration_metric (nova): as duas avaliações de cada alinhamento,
--   scan todo e zona (tronco + cabeça).
-- Corre-se uma única vez, na base de dados da app (tese_oficial).

-- 1) Colunas novas na registration: o que é do alinhamento
ALTER TABLE `registration`
  ADD COLUMN `run_id` varchar(36) DEFAULT NULL COMMENT 'Igual para as receitas corridas juntas no mesmo clique',
  ADD COLUMN `recipe` varchar(32) DEFAULT NULL COMMENT 'ex.: fpfh+gicp',
  ADD COLUMN `pipeline_version` varchar(16) DEFAULT NULL,
  ADD COLUMN `ct_series_id` int DEFAULT NULL COMMENT 'Serie da TC usada para a pele',
  ADD COLUMN `status` varchar(16) DEFAULT NULL COMMENT 'sucesso, aviso ou falha',
  ADD COLUMN `transform_matrix` json DEFAULT NULL COMMENT 'Matriz 4x4 (LPS) que leva o scan para o referencial da TC',
  ADD COLUMN `fitness_coarse_pct` decimal(5,2) DEFAULT NULL COMMENT 'Fitness depois do grosseiro (a 20 mm)',
  ADD COLUMN `fitness_final_pct` decimal(5,2) DEFAULT NULL COMMENT 'Fitness final do pipeline (a 5 mm)',
  ADD COLUMN `rmse_mm` decimal(7,3) DEFAULT NULL COMMENT 'RMSE final do pipeline',
  ADD COLUMN `overlap_xi_pct` decimal(5,2) DEFAULT NULL COMMENT 'Sobreposicao estimada (xi)',
  ADD COLUMN `interval_ct_scan_min` int DEFAULT NULL COMMENT 'Minutos entre a aquisicao da TC e o inicio do scan',
  ADD COLUMN `duration_s` decimal(7,1) DEFAULT NULL,
  ADD COLUMN `warnings` text COMMENT 'Avisos do pipeline',
  ADD COLUMN `is_selected` tinyint(1) NOT NULL DEFAULT 0 COMMENT '1 = receita escolhida neste run',
  ADD COLUMN `selection_reason` varchar(255) DEFAULT NULL;

-- 2) Índice e regras da registration
ALTER TABLE `registration`
  ADD KEY `idx_registration_run` (`run_id`),
  ADD CONSTRAINT `fk_registration_ct_series` FOREIGN KEY (`ct_series_id`) REFERENCES `ct_series` (`ct_series_id`),
  ADD CONSTRAINT `ck_registration_status` CHECK (`status` IS NULL OR `status` IN ('sucesso', 'aviso', 'falha'));

-- 3) Tabela nova: as duas avaliações de cada alinhamento (scan todo e zona)
CREATE TABLE `registration_metric` (
  `registration_metric_id` int NOT NULL AUTO_INCREMENT,
  `registration_id` int NOT NULL,
  `zone` varchar(32) NOT NULL COMMENT 'scan_todo (scan inteiro) ou zona (tronco + cabeca)',
  `zone_version` varchar(16) DEFAULT NULL COMMENT 'Versao dos planos da zona (ex.: v1); vazio no scan todo',
  `points_pct` decimal(5,2) DEFAULT NULL COMMENT 'Percentagem dos pontos do scan nesta avaliacao',
  `median_mm` decimal(7,3) DEFAULT NULL,
  `rms_mm` decimal(7,3) DEFAULT NULL,
  `p95_mm` decimal(7,3) DEFAULT NULL,
  `max_mm` decimal(7,3) DEFAULT NULL,
  `pct_le_2mm` decimal(5,2) DEFAULT NULL,
  `pct_le_5mm` decimal(5,2) DEFAULT NULL,
  PRIMARY KEY (`registration_metric_id`),
  UNIQUE KEY `uq_registration_metric` (`registration_id`, `zone`, `zone_version`),
  CONSTRAINT `fk_registration_metric_registration` FOREIGN KEY (`registration_id`) REFERENCES `registration` (`registration_id`),
  CONSTRAINT `ck_registration_metric_zone` CHECK (`zone` IN ('scan_todo', 'zona'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;