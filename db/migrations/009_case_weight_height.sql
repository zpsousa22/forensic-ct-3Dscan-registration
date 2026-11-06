-- Migração 009: peso e altura do corpo no caso (06/11/2026)
-- Até aqui o peso e a altura eram escritos à mão num campo de texto (ex.: "63Kg 172cm Autopsiado"):
-- não dava para fazer contas e cada um escrevia à sua maneira. Passam a ter colunas próprias, numéricas.
-- Opcionais (podem ficar vazios se o IML não souber), com limites para não entrar lixo.
-- Os casos que já existem passam-se à mão na app (o texto antigo fica nos campos de texto até ser limpo).
-- Corre-se uma única vez, na base de dados da app (tese_oficial).
-- Ao mesmo tempo mudam crc/cases.py, crc/case_detailed.py, UI/UI_cases.py, UI/UI_case_detailed.py e UI/UI_utils.py.

ALTER TABLE `Case`
  ADD COLUMN `weight_kg` decimal(5,1) DEFAULT NULL COMMENT 'Peso do corpo (kg)' AFTER `sex`,
  ADD COLUMN `height_cm` decimal(5,1) DEFAULT NULL COMMENT 'Altura do corpo (cm)' AFTER `weight_kg`,
  ADD CONSTRAINT `ck_case_weight_kg` CHECK (`weight_kg` IS NULL OR (`weight_kg` >= 1 AND `weight_kg` <= 300)),
  ADD CONSTRAINT `ck_case_height_cm` CHECK (`height_cm` IS NULL OR (`height_cm` >= 30 AND `height_cm` <= 250));
