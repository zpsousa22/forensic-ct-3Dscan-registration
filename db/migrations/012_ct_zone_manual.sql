ALTER TABLE `ct_zone` DROP CHECK `ck_ct_zone_methods`;
ALTER TABLE `ct_zone`
  ADD CONSTRAINT `ck_ct_zone_methods` CHECK (
    (`right_method` IS NULL OR `right_method` IN ('clavicula', 'omoplata', 'simetria', 'manual')) AND
    (`left_method` IS NULL OR `left_method` IN ('clavicula', 'omoplata', 'simetria', 'manual'))
  );
