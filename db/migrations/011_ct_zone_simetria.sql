-- Migração 011: o plano sagital da zona também pode ser "simetria" (20/11/2026)
-- Regras finais da zona (Zé, 19/11; continua a ser a v2): se a clavícula e o A2 falharem de um lado, o plano
-- desse lado é o do outro lado espelhado pelo meio do corpo (com aviso). Na ct_zone fica right/left_method = 'simetria'.
-- Só muda a lista de valores permitidos da ct_zone; não mexe em dados nem noutras tabelas.
-- Corre-se uma única vez, na base de dados da app (tese_oficial), ANTES de abrir a app ou recalcular zonas
-- (senão a BD recusa gravar 'simetria').

ALTER TABLE `ct_zone`
  DROP CHECK `ck_ct_zone_methods`;

ALTER TABLE `ct_zone`
  ADD CONSTRAINT `ck_ct_zone_methods` CHECK (
    (`right_method` IS NULL OR `right_method` IN ('clavicula', 'omoplata', 'simetria')) AND
    (`left_method` IS NULL OR `left_method` IN ('clavicula', 'omoplata', 'simetria'))
  );
