-- Migração 006: as duas exportações do scan (02/11/2026)
-- A partir do caso 2, cada scan é exportado duas vezes do Artec Studio, cada uma com OBJ + MTL + PNG:
--   simples (sem preenchimento de buracos) -> fica no `link` de sempre e é o que o alinhamento usa
--   preenchido (com preenchimento)          -> coluna nova `link_filled`, só para visualização
-- Os scans antigos (ex.: CASO1) só têm uma exportação, a preenchida, no `link`; o `link_filled` fica vazio.
-- Corre-se uma única vez, na base de dados da app (tese_oficial).

ALTER TABLE `scan`
  ADD COLUMN `link_filled` varchar(255) DEFAULT NULL
    COMMENT 'OBJ da exportacao com preenchimento de buracos (so visualizacao); o link e a exportacao simples, usada no alinhamento'
    AFTER `link`;
