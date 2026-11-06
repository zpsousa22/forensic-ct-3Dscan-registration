-- Migração 010: sai a tabela report (06/11/2026)
-- A report (relatório ligado a um exame) nunca foi usada: está vazia, nenhuma tabela aponta para ela e a app
-- não tem ecrã para relatórios. Decidido (Zé, 6/11): fica como trabalho futuro e sai da BD.
-- Corre-se uma única vez, na base de dados da app (tese_oficial). A app funciona antes e depois.
-- Ao mesmo tempo sai do crc/case_detailed.py o ramo "report" (código morto) da gravação de exames.

-- Confirmação antes de apagar: tem de dar 0
SELECT COUNT(*) AS linhas_na_report FROM `report`;

DROP TABLE IF EXISTS `report`;
