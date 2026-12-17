-- Record future Active/Blocked transitions without fabricating legacy history.
-- No foreign key is added because admission-number types vary across the legacy schema.
CREATE TABLE IF NOT EXISTS `student_status_history` (
  `id` BIGINT NOT NULL AUTO_INCREMENT,
  `school_id` INT NOT NULL,
  `admno` VARCHAR(128) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci NOT NULL,
  `previous_status` VARCHAR(16) NOT NULL,
  `new_status` VARCHAR(16) NOT NULL,
  `reason` VARCHAR(500) NOT NULL,
  `changed_by` INT NOT NULL,
  `effective_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `idx_student_status_hist_school_student_date` (`school_id`, `admno`, `effective_at`, `id`),
  KEY `idx_student_status_hist_school_user_date` (`school_id`, `changed_by`, `effective_at`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
