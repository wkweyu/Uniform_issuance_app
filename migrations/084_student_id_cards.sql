-- School-scoped student card configuration, immutable issuance history and audit events.
-- Student photographs continue to use the existing private-document storage service.

ALTER TABLE `studentinfo`
  ADD UNIQUE KEY IF NOT EXISTS `uq_studentinfo_school_admno` (`school_id`, `AdmNo`);

CREATE TABLE IF NOT EXISTS `student_id_card_settings` (
  `school_id` INT NOT NULL,
  `primary_color` CHAR(7) NOT NULL DEFAULT '#1e40af',
  `secondary_color` CHAR(7) NOT NULL DEFAULT '#6d28d9',
  `orientation` VARCHAR(12) NOT NULL DEFAULT 'portrait',
  `expiry_months` SMALLINT UNSIGNED NULL,
  `footer_text` VARCHAR(180) NOT NULL DEFAULT '',
  `updated_by` INT NOT NULL,
  `updated_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  PRIMARY KEY (`school_id`),
  CONSTRAINT `chk_student_id_card_settings_orientation`
    CHECK (`orientation` IN ('portrait', 'landscape')),
  CONSTRAINT `chk_student_id_card_settings_expiry`
    CHECK (`expiry_months` IS NULL OR (`expiry_months` BETWEEN 1 AND 120)),
  CONSTRAINT `fk_student_id_card_settings_school`
    FOREIGN KEY (`school_id`) REFERENCES `schools` (`id`) ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS `student_id_cards` (
  `id` BIGINT NOT NULL AUTO_INCREMENT,
  `school_id` INT NOT NULL,
  `admno` VARCHAR(20) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci NOT NULL,
  `card_serial` VARCHAR(48) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
  `card_token` VARCHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
  `card_status` VARCHAR(16) NOT NULL DEFAULT 'ACTIVE',
  `active_admno` VARCHAR(20) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci
    GENERATED ALWAYS AS (CASE WHEN `card_status` = 'ACTIVE' THEN `admno` ELSE NULL END) PERSISTENT,
  `issued_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  `expires_at` DATE NULL,
  `issued_by` INT NOT NULL,
  `replaced_card_id` BIGINT NULL,
  `revoked_at` DATETIME(6) NULL,
  `revoked_by` INT NULL,
  `revocation_reason` VARCHAR(500) NULL,
  `modified_at` DATETIME(6) NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_student_id_card_school_serial` (`school_id`, `card_serial`),
  UNIQUE KEY `uq_student_id_card_token` (`card_token`),
  UNIQUE KEY `uq_student_id_card_active_student` (`school_id`, `active_admno`),
  UNIQUE KEY `uq_student_id_card_school_id` (`school_id`, `id`),
  KEY `idx_student_id_card_school_status_expiry` (`school_id`, `card_status`, `expires_at`),
  KEY `idx_student_id_card_school_student_history` (`school_id`, `admno`, `id`),
  KEY `idx_student_id_card_replacement` (`school_id`, `replaced_card_id`),
  CONSTRAINT `chk_student_id_card_status`
    CHECK (`card_status` IN ('ACTIVE', 'EXPIRED', 'REVOKED', 'REPLACED')),
  CONSTRAINT `fk_student_id_card_school`
    FOREIGN KEY (`school_id`) REFERENCES `schools` (`id`) ON DELETE RESTRICT,
  CONSTRAINT `fk_student_id_card_student`
    FOREIGN KEY (`school_id`, `admno`) REFERENCES `studentinfo` (`school_id`, `AdmNo`) ON DELETE RESTRICT,
  CONSTRAINT `fk_student_id_card_replacement`
    FOREIGN KEY (`school_id`, `replaced_card_id`) REFERENCES `student_id_cards` (`school_id`, `id`) ON DELETE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS `student_id_card_events` (
  `id` BIGINT NOT NULL AUTO_INCREMENT,
  `school_id` INT NOT NULL,
  `card_id` BIGINT NOT NULL,
  `admno` VARCHAR(20) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci NOT NULL,
  `event_type` VARCHAR(20) NOT NULL,
  `actor_user_id` INT NOT NULL,
  `details` VARCHAR(500) NULL,
  `ip_address` VARCHAR(64) NULL,
  `occurred_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  PRIMARY KEY (`id`),
  KEY `idx_student_id_card_event_student_date` (`school_id`, `admno`, `occurred_at`, `id`),
  KEY `idx_student_id_card_event_card_date` (`school_id`, `card_id`, `occurred_at`, `id`),
  CONSTRAINT `fk_student_id_card_event_school`
    FOREIGN KEY (`school_id`) REFERENCES `schools` (`id`) ON DELETE RESTRICT,
  CONSTRAINT `fk_student_id_card_event_card`
    FOREIGN KEY (`school_id`, `card_id`) REFERENCES `student_id_cards` (`school_id`, `id`) ON DELETE RESTRICT,
  CONSTRAINT `fk_student_id_card_event_student`
    FOREIGN KEY (`school_id`, `admno`) REFERENCES `studentinfo` (`school_id`, `AdmNo`) ON DELETE RESTRICT,
  CONSTRAINT `chk_student_id_card_event_type`
    CHECK (`event_type` IN ('ISSUED', 'REPLACED', 'REVOKED', 'REPRINTED', 'EXPIRED'))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
