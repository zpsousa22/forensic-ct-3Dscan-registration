-- Migração 008: tirar da registration (tentativa) o que é do alinhamento (registration_run) (05/11/2026)
-- A TC, o scan, o operador e a data estavam repetidos em cada uma das 9 tentativas; são do alinhamento
-- (um clique), que já os tem desde a 005. Fica o link (JSON de cada tentativa).
-- O registration_run_id passa a obrigatório: todas as tentativas têm alinhamento (confirmado a 5/11: 0 sem).
-- Corre-se uma única vez, na base de dados da app (tese_oficial).
-- Ao mesmo tempo mudam o crc/registration.py (o INSERT da tentativa) e o crc/case_detailed.py (lista dos Modelos 3D).

-- 1) Tirar as chaves estrangeiras dessas colunas
ALTER TABLE `registration`
  DROP FOREIGN KEY `fk_registration_operator`,
  DROP FOREIGN KEY `registration_ibfk_1`,
  DROP FOREIGN KEY `registration_ibfk_2`;

-- 2) Tirar as colunas (os índices delas saem com elas) e tornar obrigatório o alinhamento
ALTER TABLE `registration`
  DROP COLUMN `ct_id`,
  DROP COLUMN `scan_id`,
  DROP COLUMN `operator_id`,
  DROP COLUMN `date`,
  MODIFY `registration_run_id` int NOT NULL COMMENT 'Alinhamento (clique) a que esta tentativa pertence';
