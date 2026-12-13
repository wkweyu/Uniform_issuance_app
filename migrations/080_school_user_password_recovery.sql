-- Store school user recovery email addresses and short lived one-time token digests.
ALTER TABLE `users`
  MODIFY COLUMN `pwd` VARCHAR(255) NULL DEFAULT NULL,
  ADD COLUMN IF NOT EXISTS `email` VARCHAR(255) NULL,
  ADD COLUMN IF NOT EXISTS `failed_login_count` INT NOT NULL DEFAULT 0,
  ADD COLUMN IF NOT EXISTS `locked_until` DATETIME NULL,
  ADD KEY IF NOT EXISTS `idx_users_school_email` (`school_id`, `email`);

CREATE TABLE IF NOT EXISTS `password_reset_tokens` (
  `id` BIGINT NOT NULL AUTO_INCREMENT,
  `account_type` VARCHAR(16) NOT NULL,
  `user_id` INT NOT NULL,
  `school_id` INT NULL,
  `token_hash` CHAR(64) NOT NULL,
  `expires_at` DATETIME NOT NULL,
  `used_at` DATETIME NULL,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_password_reset_token_hash` (`token_hash`),
  KEY `ix_password_reset_expires` (`expires_at`),
  KEY `ix_password_reset_account` (`account_type`, `school_id`, `user_id`, `created_at`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
