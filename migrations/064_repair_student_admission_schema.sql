-- Align fresh/older local schemas with the legacy student model used by the
-- current student listing, admission, profile and class-allocation services.
-- All student fields are additive and nullable/defaulted to preserve records.

ALTER TABLE `studentinfo`
  ADD COLUMN IF NOT EXISTS `parentID` VARCHAR(128) NULL,
  ADD COLUMN IF NOT EXISTS `MName` VARCHAR(64) NULL,
  ADD COLUMN IF NOT EXISTS `SName` VARCHAR(64) NULL,
  ADD COLUMN IF NOT EXISTS `Sex` VARCHAR(10) NULL,
  ADD COLUMN IF NOT EXISTS `DoB` VARCHAR(32) NULL,
  ADD COLUMN IF NOT EXISTS `birth` VARCHAR(32) NULL,
  ADD COLUMN IF NOT EXISTS `Religion` VARCHAR(32) NULL,
  ADD COLUMN IF NOT EXISTS `boarding` VARCHAR(8) NULL,
  ADD COLUMN IF NOT EXISTS `category` VARCHAR(32) NULL DEFAULT 'Day',
  ADD COLUMN IF NOT EXISTS `route_id` INT NULL,
  ADD COLUMN IF NOT EXISTS `alt_contact` VARCHAR(64) NULL,
  ADD COLUMN IF NOT EXISTS `stream` VARCHAR(16) NULL,
  ADD COLUMN IF NOT EXISTS `blocked` VARCHAR(8) NOT NULL DEFAULT 'NO',
  ADD COLUMN IF NOT EXISTS `Date_Adm` DATETIME NULL,
  ADD COLUMN IF NOT EXISTS `email` VARCHAR(128) NULL,
  ADD COLUMN IF NOT EXISTS `notes` TEXT NULL;

ALTER TABLE `classes`
  ADD COLUMN IF NOT EXISTS `class_group` VARCHAR(50) NULL,
  ADD COLUMN IF NOT EXISTS `academic_year_id` INT NULL,
  ADD COLUMN IF NOT EXISTS `class_group_code` VARCHAR(20) NULL,
  ADD COLUMN IF NOT EXISTS `stream_code` VARCHAR(10) NULL,
  ADD COLUMN IF NOT EXISTS `display_name` VARCHAR(100) NULL,
  ADD COLUMN IF NOT EXISTS `is_active` TINYINT(1) NOT NULL DEFAULT 1,
  ADD COLUMN IF NOT EXISTS `created_by` INT NULL,
  ADD COLUMN IF NOT EXISTS `created_at` TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP,
  ADD COLUMN IF NOT EXISTS `updated_at` TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP;

ALTER TABLE `classallocation`
  ADD COLUMN IF NOT EXISTS `AllcDate` DATETIME NULL;

SET @db := DATABASE();
SET @sql := (
  SELECT IF(
    COUNT(*) = 0,
    'ALTER TABLE `classallocation` ADD COLUMN `allocationID` INT GENERATED ALWAYS AS (`id`) VIRTUAL',
    'SELECT 1'
  )
  FROM information_schema.columns
  WHERE table_schema = @db
    AND table_name = 'classallocation'
    AND column_name = 'allocationID'
);
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;

SET @sql := (
  SELECT IF(
    COUNT(*) > 0,
    'ALTER TABLE `class_allocation` MODIFY COLUMN `student_id` VARCHAR(20) NOT NULL',
    'SELECT 1'
  )
  FROM information_schema.columns
  WHERE table_schema = @db
    AND table_name = 'class_allocation'
    AND column_name = 'student_id'
    AND data_type IN ('tinyint', 'smallint', 'mediumint', 'int', 'bigint')
);
PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;

CREATE TABLE IF NOT EXISTS `student_groups` (
  `id` INT NOT NULL AUTO_INCREMENT,
  `name` VARCHAR(50) NOT NULL,
  `description` TEXT NULL,
  `is_active` TINYINT(1) NOT NULL DEFAULT 1,
  `school_id` INT NOT NULL DEFAULT 1,
  `created_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_student_groups_school_name` (`school_id`, `name`),
  KEY `idx_student_groups_school_id` (`school_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

ALTER TABLE `student_groups`
  ADD COLUMN IF NOT EXISTS `school_id` INT NOT NULL DEFAULT 1,
  ADD COLUMN IF NOT EXISTS `description` TEXT NULL,
  ADD COLUMN IF NOT EXISTS `is_active` TINYINT(1) NOT NULL DEFAULT 1,
  ADD COLUMN IF NOT EXISTS `created_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  ADD KEY IF NOT EXISTS `idx_student_groups_school_id` (`school_id`),
  ADD UNIQUE KEY IF NOT EXISTS `uq_student_groups_school_name` (`school_id`, `name`);
