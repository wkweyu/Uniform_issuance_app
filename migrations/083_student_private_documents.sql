-- Private student photo/document metadata, explicit per-user permissions,
-- configurable categories, and append-only domain audit events.
-- File bytes are stored by the private storage adapter, never in this schema.

CREATE TABLE IF NOT EXISTS `student_document_categories` (
  `id` INT NOT NULL AUTO_INCREMENT,
  `school_id` INT NOT NULL,
  `category_code` VARCHAR(40) NOT NULL,
  `display_name` VARCHAR(100) NOT NULL,
  `is_active` TINYINT(1) NOT NULL DEFAULT 1,
  `sort_order` INT NOT NULL DEFAULT 100,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_student_doc_category_school_code` (`school_id`, `category_code`),
  KEY `idx_student_doc_category_school_active` (`school_id`, `is_active`, `sort_order`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

INSERT IGNORE INTO `student_document_categories`
  (`school_id`, `category_code`, `display_name`, `sort_order`)
SELECT schools.`id`, categories.`category_code`, categories.`display_name`, categories.`sort_order`
FROM `schools`
CROSS JOIN (
  SELECT 'STUDENT_PHOTO' AS category_code, 'Passport photograph' AS display_name, 10 AS sort_order
  UNION ALL SELECT 'BIRTH_CERTIFICATE', 'Birth certificate', 20
  UNION ALL SELECT 'ADMISSION', 'Admission documents', 30
  UNION ALL SELECT 'PREVIOUS_SCHOOL', 'Previous school records', 40
  UNION ALL SELECT 'TRANSFER', 'Transfer documents', 50
  UNION ALL SELECT 'GUARDIAN_AUTHORIZATION', 'Guardian authorization', 60
  UNION ALL SELECT 'OTHER', 'Other supporting documents', 100
) AS categories;

CREATE TABLE IF NOT EXISTS `student_documents` (
  `id` BIGINT NOT NULL AUTO_INCREMENT,
  `school_id` INT NOT NULL,
  `admno` VARCHAR(128) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci NOT NULL,
  `document_series_id` CHAR(36) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
  `version_no` INT NOT NULL DEFAULT 1,
  `replaces_document_id` BIGINT NULL,
  `category_code` VARCHAR(40) NOT NULL,
  `title` VARCHAR(160) NOT NULL,
  `reference` VARCHAR(160) NULL,
  `storage_backend` VARCHAR(16) NOT NULL,
  `object_key` VARCHAR(255) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
  `original_filename` VARCHAR(180) NOT NULL,
  `content_type` VARCHAR(100) NOT NULL,
  `file_size_bytes` BIGINT UNSIGNED NOT NULL,
  `sha256_checksum` CHAR(64) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
  `document_status` VARCHAR(16) NOT NULL DEFAULT 'ACTIVE',
  `verification_status` VARCHAR(16) NOT NULL DEFAULT 'NOT_REVIEWED',
  `uploaded_by` INT NOT NULL,
  `uploaded_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  `modified_by` INT NULL,
  `modified_at` DATETIME(6) NULL,
  `verified_by` INT NULL,
  `verified_at` DATETIME(6) NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_student_document_object_key` (`object_key`),
  UNIQUE KEY `uq_student_document_version` (`school_id`, `document_series_id`, `version_no`),
  KEY `idx_student_document_school_student_status` (`school_id`, `admno`, `document_status`, `category_code`, `uploaded_at`),
  KEY `idx_student_document_replacement` (`school_id`, `replaces_document_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS `student_document_events` (
  `id` BIGINT NOT NULL AUTO_INCREMENT,
  `school_id` INT NOT NULL,
  `document_id` BIGINT NOT NULL,
  `admno` VARCHAR(128) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci NOT NULL,
  `event_type` VARCHAR(24) NOT NULL,
  `actor_user_id` INT NOT NULL,
  `previous_value` VARCHAR(500) NULL,
  `new_value` VARCHAR(500) NULL,
  `reason` VARCHAR(500) NULL,
  `ip_address` VARCHAR(64) NULL,
  `occurred_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  PRIMARY KEY (`id`),
  KEY `idx_student_document_event_school_student_date` (`school_id`, `admno`, `occurred_at`, `id`),
  KEY `idx_student_document_event_document_date` (`school_id`, `document_id`, `occurred_at`, `id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS `student_document_permissions` (
  `id` BIGINT NOT NULL AUTO_INCREMENT,
  `user_id` INT NOT NULL,
  `school_id` INT NOT NULL,
  `permission_code` VARCHAR(24) NOT NULL,
  `granted_by` INT NOT NULL,
  `granted_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_student_document_permission` (`user_id`, `school_id`, `permission_code`),
  KEY `idx_student_document_permission_school_user` (`school_id`, `user_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS `student_document_permission_events` (
  `id` BIGINT NOT NULL AUTO_INCREMENT,
  `school_id` INT NOT NULL,
  `user_id` INT NOT NULL,
  `permission_code` VARCHAR(24) NOT NULL,
  `event_type` VARCHAR(16) NOT NULL,
  `changed_by` INT NOT NULL,
  `occurred_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  PRIMARY KEY (`id`),
  KEY `idx_student_document_permission_event_school_user_date`
    (`school_id`, `user_id`, `occurred_at`, `id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
