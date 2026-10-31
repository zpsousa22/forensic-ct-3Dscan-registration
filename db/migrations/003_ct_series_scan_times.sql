-- Migração 003: Bloco 2 do protocolo (31/10/2026)
-- 1) Séries da TC lidas automaticamente dos cabeçalhos DICOM (uma linha por série)
-- 2) Horas e n.º de passagens do scan
-- Corre-se uma única vez, na base de dados da app.
-- Nunca se guardam dados pessoais do DICOM (nome, n.º de doente): só parâmetros técnicos.

CREATE TABLE `ct_series` (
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
  `is_surface_series` tinyint(1) NOT NULL DEFAULT 0 COMMENT '1 = serie escolhida para a superficie (pele)',
  PRIMARY KEY (`ct_series_id`),
  UNIQUE KEY `uq_ct_series` (`ct_id`, `series_uid`),
  CONSTRAINT `fk_ct_series_ct` FOREIGN KEY (`ct_id`) REFERENCES `ct` (`ct_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

ALTER TABLE `scan`
  ADD COLUMN `scan_start_time` time DEFAULT NULL COMMENT 'Hora de inicio do scan' AFTER `link`,
  ADD COLUMN `scan_end_time` time DEFAULT NULL COMMENT 'Hora de fim do scan' AFTER `scan_start_time`,
  ADD COLUMN `n_passes` int DEFAULT NULL COMMENT 'N.º de passagens' AFTER `scan_end_time`;

ALTER TABLE `scan`
  ADD CONSTRAINT `ck_scan_tempos` CHECK (
    (`n_passes` IS NULL OR `n_passes` > 0) AND
    (`scan_start_time` IS NULL OR `scan_end_time` IS NULL OR `scan_end_time` >= `scan_start_time`)
  );