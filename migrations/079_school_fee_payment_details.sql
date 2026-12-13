-- Editable payment instructions displayed on printed fee structures.
ALTER TABLE `school_settings`
  ADD COLUMN IF NOT EXISTS `bank_name` VARCHAR(100)
    CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci NULL,
  ADD COLUMN IF NOT EXISTS `bank_branch` VARCHAR(100)
    CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci NULL,
  ADD COLUMN IF NOT EXISTS `bank_account_name` VARCHAR(150)
    CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci NULL,
  ADD COLUMN IF NOT EXISTS `bank_account_number` VARCHAR(50)
    CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci NULL,
  ADD COLUMN IF NOT EXISTS `paybill_number` VARCHAR(50)
    CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci NULL,
  ADD COLUMN IF NOT EXISTS `paybill_account` VARCHAR(100)
    CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci NULL,
  ADD COLUMN IF NOT EXISTS `payment_instructions` TEXT
    CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci NULL;
