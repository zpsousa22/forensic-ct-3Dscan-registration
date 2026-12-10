-- --------------------------------------------------------
-- Anfitrião:                    127.0.0.1
-- Versão do servidor:           8.0.44 - MySQL Community Server - GPL
-- SO do servidor:               Win64
-- HeidiSQL Versão:              12.14.0.7165
-- --------------------------------------------------------

/*!40101 SET @OLD_CHARACTER_SET_CLIENT=@@CHARACTER_SET_CLIENT */;
/*!40101 SET NAMES utf8 */;
/*!50503 SET NAMES utf8mb4 */;
/*!40103 SET @OLD_TIME_ZONE=@@TIME_ZONE */;
/*!40103 SET TIME_ZONE='+00:00' */;
/*!40014 SET @OLD_FOREIGN_KEY_CHECKS=@@FOREIGN_KEY_CHECKS, FOREIGN_KEY_CHECKS=0 */;
/*!40101 SET @OLD_SQL_MODE=@@SQL_MODE, SQL_MODE='NO_AUTO_VALUE_ON_ZERO' */;
/*!40111 SET @OLD_SQL_NOTES=@@SQL_NOTES, SQL_NOTES=0 */;


-- A despejar estrutura da base de dados para tese_oficial
CREATE DATABASE IF NOT EXISTS `tese_oficial` /*!40100 DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci */ /*!80016 DEFAULT ENCRYPTION='N' */;
USE `tese_oficial`;

-- A despejar estrutura para tabela tese_oficial.asset
CREATE TABLE IF NOT EXISTS `asset` (
  `asset_id` int NOT NULL AUTO_INCREMENT,
  `case_id` int NOT NULL,
  `operator_id` int NOT NULL,
  `date` date NOT NULL,
  `checks_filled_at` datetime DEFAULT NULL COMMENT 'Momento em que as respostas ao protocolo foram gravadas',
  `protocol_version` int DEFAULT NULL COMMENT 'Versao do protocolo das respostas. NULL = exame sem protocolo',
  PRIMARY KEY (`asset_id`),
  KEY `case_id` (`case_id`),
  KEY `fk_asset_operator` (`operator_id`),
  CONSTRAINT `asset_ibfk_1` FOREIGN KEY (`case_id`) REFERENCES `case` (`case_id`),
  CONSTRAINT `fk_asset_operator` FOREIGN KEY (`operator_id`) REFERENCES `operator` (`operator_id`)
) ENGINE=InnoDB AUTO_INCREMENT=66 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- Exportação de dados não seleccionada.

-- A despejar estrutura para tabela tese_oficial.auditevent
CREATE TABLE IF NOT EXISTS `auditevent` (
  `event_id` int NOT NULL AUTO_INCREMENT,
  `user_id` int NOT NULL,
  `case_id` int DEFAULT NULL,
  `asset_id` int DEFAULT NULL,
  `registration_id` int DEFAULT NULL,
  `model_3d_id` int DEFAULT NULL,
  `date` datetime NOT NULL,
  `action` varchar(255) NOT NULL,
  PRIMARY KEY (`event_id`),
  KEY `user_id` (`user_id`),
  KEY `case_id` (`case_id`),
  KEY `asset_id` (`asset_id`),
  KEY `fk_auditevent_registration` (`registration_id`),
  KEY `fk_auditevent_model3d` (`model_3d_id`),
  CONSTRAINT `auditevent_ibfk_1` FOREIGN KEY (`user_id`) REFERENCES `user` (`user_id`),
  CONSTRAINT `auditevent_ibfk_2` FOREIGN KEY (`case_id`) REFERENCES `case` (`case_id`),
  CONSTRAINT `auditevent_ibfk_3` FOREIGN KEY (`asset_id`) REFERENCES `asset` (`asset_id`),
  CONSTRAINT `fk_auditevent_model3d` FOREIGN KEY (`model_3d_id`) REFERENCES `model_3d` (`model_3d_id`),
  CONSTRAINT `fk_auditevent_registration` FOREIGN KEY (`registration_id`) REFERENCES `registration` (`registration_id`)
) ENGINE=InnoDB AUTO_INCREMENT=262 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- Exportação de dados não seleccionada.

-- A despejar estrutura para tabela tese_oficial.case
CREATE TABLE IF NOT EXISTS `case` (
  `case_id` int NOT NULL AUTO_INCREMENT,
  `user_id` int NOT NULL,
  `process_number` varchar(50) NOT NULL,
  `age` int DEFAULT NULL,
  `sex` varchar(10) DEFAULT NULL,
  `weight_kg` decimal(5,1) DEFAULT NULL COMMENT 'Peso do corpo (kg)',
  `height_cm` decimal(5,1) DEFAULT NULL COMMENT 'Altura do corpo (cm)',
  `health_conditions` text,
  `probable_cause` text,
  `admission_date` date DEFAULT NULL,
  `status` tinyint(1) NOT NULL,
  PRIMARY KEY (`case_id`),
  UNIQUE KEY `uq_case_process_number` (`process_number`),
  KEY `user_id` (`user_id`),
  CONSTRAINT `case_ibfk_1` FOREIGN KEY (`user_id`) REFERENCES `user` (`user_id`),
  CONSTRAINT `ck_case_height_cm` CHECK (((`height_cm` is null) or ((`height_cm` >= 30) and (`height_cm` <= 250)))),
  CONSTRAINT `ck_case_weight_kg` CHECK (((`weight_kg` is null) or ((`weight_kg` >= 1) and (`weight_kg` <= 300))))
) ENGINE=InnoDB AUTO_INCREMENT=36 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- Exportação de dados não seleccionada.

-- A despejar estrutura para tabela tese_oficial.ct
CREATE TABLE IF NOT EXISTS `ct` (
  `ct_id` int NOT NULL AUTO_INCREMENT,
  `asset_id` int NOT NULL,
  `link` text NOT NULL,
  `obs_param_change` text COMMENT 'Alteracao aos parametros do protocolo. NULL = nao',
  `obs_manipulacao` text COMMENT 'Manipulacao do corpo. NULL = nao',
  `obs_corpo_nao_exposto` text COMMENT 'Corpo nao exposto. NULL = nao',
  `obs_sem_fita` text COMMENT 'Fita da TC nao colocada/presa a mesa. NULL = nao',
  `obs_bracos_fora_posicao` text COMMENT 'Bracos nao ao lado do corpo. NULL = nao',
  `obs_fov_incompleto` text COMMENT 'Cabeca/tronco/ombros/umeros fora do FOV. NULL = nao',
  `obs_bracos_truncados` text COMMENT 'Antebracos/maos truncados. NULL = nao',
  `obs_contorno_truncado` text COMMENT 'Contorno truncado ou incompleto. NULL = nao',
  `obs_sem_obj_referencia` text COMMENT 'Objeto de referencia ausente do campo. NULL = nao',
  `obs_regioes_nao_fiaveis` text COMMENT 'Regioes nao fiaveis. NULL = nao',
  `obs_outras` text COMMENT 'Outras observacoes. NULL = nao',
  PRIMARY KEY (`ct_id`),
  UNIQUE KEY `asset_id` (`asset_id`),
  CONSTRAINT `ct_ibfk_1` FOREIGN KEY (`asset_id`) REFERENCES `asset` (`asset_id`),
  CONSTRAINT `ck_ct_obs_nao_vazio` CHECK ((((`obs_param_change` is null) or (char_length(trim(`obs_param_change`)) > 0)) and ((`obs_manipulacao` is null) or (char_length(trim(`obs_manipulacao`)) > 0)) and ((`obs_corpo_nao_exposto` is null) or (char_length(trim(`obs_corpo_nao_exposto`)) > 0)) and ((`obs_contorno_truncado` is null) or (char_length(trim(`obs_contorno_truncado`)) > 0)) and ((`obs_sem_obj_referencia` is null) or (char_length(trim(`obs_sem_obj_referencia`)) > 0)) and ((`obs_regioes_nao_fiaveis` is null) or (char_length(trim(`obs_regioes_nao_fiaveis`)) > 0)) and ((`obs_outras` is null) or (char_length(trim(`obs_outras`)) > 0)))),
  CONSTRAINT `ck_ct_obs_nao_vazio_v2` CHECK ((((`obs_sem_fita` is null) or (char_length(trim(`obs_sem_fita`)) > 0)) and ((`obs_bracos_fora_posicao` is null) or (char_length(trim(`obs_bracos_fora_posicao`)) > 0)) and ((`obs_fov_incompleto` is null) or (char_length(trim(`obs_fov_incompleto`)) > 0)) and ((`obs_bracos_truncados` is null) or (char_length(trim(`obs_bracos_truncados`)) > 0))))
) ENGINE=InnoDB AUTO_INCREMENT=35 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- Exportação de dados não seleccionada.

-- A despejar estrutura para tabela tese_oficial.ct_series
CREATE TABLE IF NOT EXISTS `ct_series` (
  `ct_series_id` int NOT NULL AUTO_INCREMENT,
  `ct_id` int NOT NULL,
  `series_uid` varchar(128) NOT NULL COMMENT 'SeriesInstanceUID do DICOM',
  `description` varchar(255) DEFAULT NULL COMMENT 'SeriesDescription, ex.: Corpo Inteiro PM',
  `modality` varchar(16) DEFAULT NULL COMMENT 'CT, SR, ...',
  `image_type` varchar(255) DEFAULT NULL COMMENT 'ex.: ORIGINAL/PRIMARY/AXIAL ou LOCALIZER',
  `kernel` varchar(64) DEFAULT NULL COMMENT 'ConvolutionKernel, ex.: STANDARD, BONEPLUS',
  `n_slices` int NOT NULL COMMENT 'N.º de ficheiros/cortes da série',
  `slice_thickness_mm` decimal(7,3) DEFAULT NULL COMMENT 'Espessura nominal (SliceThickness)',
  `slice_spacing_mm` decimal(7,3) DEFAULT NULL COMMENT 'Distancia real entre cortes, calculada pelas posicoes',
  `pixel_spacing_mm` decimal(7,4) DEFAULT NULL COMMENT 'Tamanho do pixel no plano',
  `fov_mm` decimal(7,1) DEFAULT NULL COMMENT 'Campo de reconstrucao (ReconstructionDiameter)',
  `kvp` decimal(6,1) DEFAULT NULL COMMENT 'Tensao do tubo (KVP)',
  `exposure_mas` decimal(8,2) DEFAULT NULL COMMENT 'Exposicao em mAs (Exposure)',
  `acquisition_datetime` datetime DEFAULT NULL COMMENT 'Data e hora da aquisicao',
  `scanner_model` varchar(128) DEFAULT NULL COMMENT 'Fabricante e modelo do tomografo',
  `is_surface_series` tinyint(1) NOT NULL DEFAULT '0' COMMENT '1 = serie escolhida para a superficie (pele)',
  PRIMARY KEY (`ct_series_id`),
  UNIQUE KEY `uq_ct_series` (`ct_id`,`series_uid`),
  CONSTRAINT `fk_ct_series_ct` FOREIGN KEY (`ct_id`) REFERENCES `ct` (`ct_id`)
) ENGINE=InnoDB AUTO_INCREMENT=162 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- Exportação de dados não seleccionada.

-- A despejar estrutura para tabela tese_oficial.ct_zone
CREATE TABLE IF NOT EXISTS `ct_zone` (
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
  CONSTRAINT `ck_ct_zone_methods` CHECK ((((`right_method` is null) or (`right_method` in (_utf8mb4'clavicula',_utf8mb4'omoplata',_utf8mb4'simetria',_utf8mb4'manual'))) and ((`left_method` is null) or (`left_method` in (_utf8mb4'clavicula',_utf8mb4'omoplata',_utf8mb4'simetria',_utf8mb4'manual')))))
) ENGINE=InnoDB AUTO_INCREMENT=26 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- Exportação de dados não seleccionada.

-- A despejar estrutura para tabela tese_oficial.model_3d
CREATE TABLE IF NOT EXISTS `model_3d` (
  `model_3d_id` int NOT NULL AUTO_INCREMENT,
  `registration_id` int NOT NULL,
  `operator_id` int NOT NULL,
  `date` date NOT NULL,
  `link` text NOT NULL,
  PRIMARY KEY (`model_3d_id`),
  KEY `registration_id` (`registration_id`),
  KEY `fk_model3d_operator` (`operator_id`),
  CONSTRAINT `fk_model3d_operator` FOREIGN KEY (`operator_id`) REFERENCES `operator` (`operator_id`),
  CONSTRAINT `model_3d_ibfk_1` FOREIGN KEY (`registration_id`) REFERENCES `registration` (`registration_id`)
) ENGINE=InnoDB AUTO_INCREMENT=80 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- Exportação de dados não seleccionada.

-- A despejar estrutura para tabela tese_oficial.operator
CREATE TABLE IF NOT EXISTS `operator` (
  `operator_id` int NOT NULL AUTO_INCREMENT,
  `name` varchar(100) NOT NULL,
  `user_id` int DEFAULT NULL,
  PRIMARY KEY (`operator_id`),
  UNIQUE KEY `user_id` (`user_id`),
  CONSTRAINT `fk_operator_user` FOREIGN KEY (`user_id`) REFERENCES `user` (`user_id`)
) ENGINE=InnoDB AUTO_INCREMENT=12 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- Exportação de dados não seleccionada.

-- A despejar estrutura para tabela tese_oficial.registration
CREATE TABLE IF NOT EXISTS `registration` (
  `registration_id` int NOT NULL AUTO_INCREMENT,
  `registration_run_id` int NOT NULL COMMENT 'Alinhamento (clique) a que esta tentativa pertence',
  `link` text NOT NULL,
  `recipe` varchar(32) DEFAULT NULL COMMENT 'ex.: fpfh+gicp',
  `status` varchar(16) DEFAULT NULL COMMENT 'sucesso, aviso ou falha',
  `transform_matrix` json DEFAULT NULL COMMENT 'Matriz 4x4 (LPS) que leva o scan para o referencial da TC',
  `fitness_coarse_pct` decimal(5,2) DEFAULT NULL COMMENT 'Fitness depois do grosseiro (a 20 mm)',
  `fitness_final_pct` decimal(5,2) DEFAULT NULL COMMENT 'Fitness final do pipeline (a 5 mm)',
  `rmse_mm` decimal(7,3) DEFAULT NULL COMMENT 'RMSE final do pipeline',
  `overlap_xi_pct` decimal(5,2) DEFAULT NULL COMMENT 'Sobreposicao estimada (xi)',
  `duration_s` decimal(7,1) DEFAULT NULL,
  `warnings` text COMMENT 'Avisos do pipeline',
  `is_selected` tinyint(1) NOT NULL DEFAULT '0' COMMENT '1 = receita escolhida neste run',
  PRIMARY KEY (`registration_id`),
  KEY `idx_registration_registration_run` (`registration_run_id`),
  CONSTRAINT `fk_registration_registration_run` FOREIGN KEY (`registration_run_id`) REFERENCES `registration_run` (`registration_run_id`),
  CONSTRAINT `ck_registration_status` CHECK (((`status` is null) or (`status` in (_utf8mb4'sucesso',_utf8mb4'aviso',_utf8mb4'falha'))))
) ENGINE=InnoDB AUTO_INCREMENT=393 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- Exportação de dados não seleccionada.

-- A despejar estrutura para tabela tese_oficial.registration_metric
CREATE TABLE IF NOT EXISTS `registration_metric` (
  `registration_metric_id` int NOT NULL AUTO_INCREMENT,
  `registration_id` int NOT NULL,
  `zone` varchar(32) NOT NULL COMMENT 'scan_todo (scan inteiro) ou zona (tronco + cabeca)',
  `points_pct` decimal(5,2) DEFAULT NULL COMMENT 'Percentagem dos pontos do scan nesta avaliacao',
  `median_mm` decimal(7,3) DEFAULT NULL,
  `rms_mm` decimal(7,3) DEFAULT NULL,
  `p95_mm` decimal(7,3) DEFAULT NULL,
  `max_mm` decimal(7,3) DEFAULT NULL,
  `pct_le_2mm` decimal(5,2) DEFAULT NULL,
  `pct_le_5mm` decimal(5,2) DEFAULT NULL,
  PRIMARY KEY (`registration_metric_id`),
  UNIQUE KEY `uq_registration_metric` (`registration_id`,`zone`),
  CONSTRAINT `fk_registration_metric_registration` FOREIGN KEY (`registration_id`) REFERENCES `registration` (`registration_id`),
  CONSTRAINT `ck_registration_metric_zone` CHECK ((`zone` in (_utf8mb4'scan_todo',_utf8mb4'zona')))
) ENGINE=InnoDB AUTO_INCREMENT=748 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- Exportação de dados não seleccionada.

-- A despejar estrutura para tabela tese_oficial.registration_run
CREATE TABLE IF NOT EXISTS `registration_run` (
  `registration_run_id` int NOT NULL AUTO_INCREMENT,
  `run_uuid` varchar(36) NOT NULL COMMENT 'Codigo unico do clique (os 8 primeiros caracteres estao no nome da pasta)',
  `ct_id` int NOT NULL,
  `scan_id` int NOT NULL,
  `ct_series_id` int DEFAULT NULL COMMENT 'Serie da TC usada para a pele',
  `ct_zone_id` int DEFAULT NULL COMMENT 'Zona usada para avaliar e escolher',
  `operator_id` int NOT NULL,
  `started_at` datetime NOT NULL,
  `duration_s` decimal(7,1) DEFAULT NULL COMMENT 'Duracao total do clique',
  `link` varchar(255) DEFAULT NULL COMMENT 'Pasta do alinhamento, dentro de Registration',
  `pipeline_version` varchar(16) DEFAULT NULL,
  `interval_ct_scan_min` int DEFAULT NULL COMMENT 'Minutos entre a aquisicao da TC e o inicio do scan',
  `status` varchar(16) NOT NULL DEFAULT 'a_correr' COMMENT 'a_correr, concluido ou interrompido',
  `n_recipes` int DEFAULT NULL COMMENT 'Tentativas gravadas',
  `n_success` int DEFAULT NULL COMMENT 'Tentativas com sucesso',
  `has_consensus` tinyint(1) DEFAULT NULL COMMENT '1 = consenso, 0 = sem consenso, vazio = nenhuma tentativa valida',
  `selection_reason` varchar(255) DEFAULT NULL COMMENT 'Porque foi escolhida a tentativa (ou porque nenhuma foi)',
  PRIMARY KEY (`registration_run_id`),
  UNIQUE KEY `uq_registration_run_uuid` (`run_uuid`),
  KEY `fk_registration_run_ct` (`ct_id`),
  KEY `fk_registration_run_scan` (`scan_id`),
  KEY `fk_registration_run_ct_series` (`ct_series_id`),
  KEY `fk_registration_run_operator` (`operator_id`),
  KEY `fk_registration_run_ct_zone` (`ct_zone_id`),
  CONSTRAINT `fk_registration_run_ct` FOREIGN KEY (`ct_id`) REFERENCES `ct` (`ct_id`),
  CONSTRAINT `fk_registration_run_ct_series` FOREIGN KEY (`ct_series_id`) REFERENCES `ct_series` (`ct_series_id`),
  CONSTRAINT `fk_registration_run_ct_zone` FOREIGN KEY (`ct_zone_id`) REFERENCES `ct_zone` (`ct_zone_id`),
  CONSTRAINT `fk_registration_run_operator` FOREIGN KEY (`operator_id`) REFERENCES `operator` (`operator_id`),
  CONSTRAINT `fk_registration_run_scan` FOREIGN KEY (`scan_id`) REFERENCES `scan` (`scan_id`),
  CONSTRAINT `ck_registration_run_status` CHECK ((`status` in (_utf8mb4'a_correr',_utf8mb4'concluido',_utf8mb4'interrompido')))
) ENGINE=InnoDB AUTO_INCREMENT=46 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- Exportação de dados não seleccionada.

-- A despejar estrutura para tabela tese_oficial.scan
CREATE TABLE IF NOT EXISTS `scan` (
  `scan_id` int NOT NULL AUTO_INCREMENT,
  `asset_id` int NOT NULL,
  `link` text NOT NULL,
  `link_filled` varchar(255) DEFAULT NULL COMMENT 'OBJ da exportacao com preenchimento de buracos (so visualizacao); o link e a exportacao simples, usada no alinhamento',
  `scan_start_time` time DEFAULT NULL COMMENT 'Hora de inicio do scan',
  `scan_end_time` time DEFAULT NULL COMMENT 'Hora de fim do scan',
  `n_passes` int DEFAULT NULL COMMENT 'N.º de passagens',
  `obs_param_change` text COMMENT 'Alteracao aos parametros do protocolo. NULL = nao',
  `obs_manipulacao` text COMMENT 'Manipulacao do corpo. NULL = nao',
  `obs_corpo_nao_exposto` text COMMENT 'Corpo nao exposto. NULL = nao',
  `obs_perda_rastreio` text COMMENT 'Perdas de rastreio. NULL = nao',
  `obs_sem_fecho_circuito` text COMMENT 'Fecho de circuito nao realizado. NULL = nao',
  `obs_sem_obj_referencia` text COMMENT 'Objeto de referencia ausente do campo. NULL = nao',
  `obs_regioes_nao_fiaveis` text COMMENT 'Regioes nao fiaveis. NULL = nao',
  `obs_outras` text COMMENT 'Outras observacoes. NULL = nao',
  PRIMARY KEY (`scan_id`),
  UNIQUE KEY `asset_id` (`asset_id`),
  CONSTRAINT `scan_ibfk_1` FOREIGN KEY (`asset_id`) REFERENCES `asset` (`asset_id`),
  CONSTRAINT `ck_scan_obs_nao_vazio` CHECK ((((`obs_param_change` is null) or (char_length(trim(`obs_param_change`)) > 0)) and ((`obs_manipulacao` is null) or (char_length(trim(`obs_manipulacao`)) > 0)) and ((`obs_perda_rastreio` is null) or (char_length(trim(`obs_perda_rastreio`)) > 0)) and ((`obs_sem_fecho_circuito` is null) or (char_length(trim(`obs_sem_fecho_circuito`)) > 0)) and ((`obs_sem_obj_referencia` is null) or (char_length(trim(`obs_sem_obj_referencia`)) > 0)) and ((`obs_regioes_nao_fiaveis` is null) or (char_length(trim(`obs_regioes_nao_fiaveis`)) > 0)) and ((`obs_outras` is null) or (char_length(trim(`obs_outras`)) > 0)))),
  CONSTRAINT `ck_scan_obs_nao_vazio_v2` CHECK (((`obs_corpo_nao_exposto` is null) or (char_length(trim(`obs_corpo_nao_exposto`)) > 0))),
  CONSTRAINT `ck_scan_tempos` CHECK ((((`n_passes` is null) or (`n_passes` > 0)) and ((`scan_start_time` is null) or (`scan_end_time` is null) or (`scan_end_time` >= `scan_start_time`))))
) ENGINE=InnoDB AUTO_INCREMENT=32 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- Exportação de dados não seleccionada.

-- A despejar estrutura para tabela tese_oficial.user
CREATE TABLE IF NOT EXISTS `user` (
  `user_id` int NOT NULL AUTO_INCREMENT,
  `name` varchar(100) DEFAULT NULL,
  `password` varchar(255) NOT NULL,
  `role` varchar(50) NOT NULL,
  `status` tinyint(1) NOT NULL,
  PRIMARY KEY (`user_id`)
) ENGINE=InnoDB AUTO_INCREMENT=12 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- Exportação de dados não seleccionada.

-- A despejar estrutura para disparador tese_oficial.trig_auditevent_no_delete
SET @OLDTMP_SQL_MODE=@@SQL_MODE, SQL_MODE='NO_AUTO_VALUE_ON_ZERO';
DELIMITER //
CREATE TRIGGER `trig_auditevent_no_delete` BEFORE DELETE ON `auditevent` FOR EACH ROW BEGIN
    SIGNAL SQLSTATE '45000'
    SET MESSAGE_TEXT = 'A tabela auditevent é imutável: não é permitido apagar eventos de auditoria.';
END//
DELIMITER ;
SET SQL_MODE=@OLDTMP_SQL_MODE;

-- A despejar estrutura para disparador tese_oficial.trig_auditevent_no_update
SET @OLDTMP_SQL_MODE=@@SQL_MODE, SQL_MODE='NO_AUTO_VALUE_ON_ZERO';
DELIMITER //
CREATE TRIGGER `trig_auditevent_no_update` BEFORE UPDATE ON `auditevent` FOR EACH ROW BEGIN
    SIGNAL SQLSTATE '45000'
    SET MESSAGE_TEXT = 'A tabela auditevent é imutável: não é permitido alterar eventos de auditoria.';
END//
DELIMITER ;
SET SQL_MODE=@OLDTMP_SQL_MODE;

/*!40103 SET TIME_ZONE=IFNULL(@OLD_TIME_ZONE, 'system') */;
/*!40101 SET SQL_MODE=IFNULL(@OLD_SQL_MODE, '') */;
/*!40014 SET FOREIGN_KEY_CHECKS=IFNULL(@OLD_FOREIGN_KEY_CHECKS, 1) */;
/*!40101 SET CHARACTER_SET_CLIENT=@OLD_CHARACTER_SET_CLIENT */;
/*!40111 SET SQL_NOTES=IFNULL(@OLD_SQL_NOTES, 1) */;
