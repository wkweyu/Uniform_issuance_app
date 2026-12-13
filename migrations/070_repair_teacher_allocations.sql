-- Restore the tenant-scoped subject-teacher allocation table used by the
-- Classes dashboard, allocation form, and Exams access checks.
-- Existing rows are preserved. The conditional column additions make this
-- safe to resume if an older table is present or the migration stopped midway.
CREATE TABLE IF NOT EXISTS `teacher_allocations` (
  `id` INT(11) NOT NULL AUTO_INCREMENT,
  `teacher_id` INT(11) NOT NULL,
  `class_id` INT(11) NOT NULL,
  `subject_id` INT(11) NOT NULL,
  `academic_year_id` INT(11) NOT NULL,
  `allocation_date` DATE NULL,
  `is_active` BOOLEAN DEFAULT TRUE,
  `school_id` INT(11) NOT NULL,
  `created_at` TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `unique_school_class_subject_year` (`school_id`, `class_id`, `subject_id`, `academic_year_id`),
  KEY `idx_teacher_allocations_teacher` (`teacher_id`),
  KEY `idx_teacher_allocations_class` (`class_id`),
  KEY `idx_teacher_allocations_subject` (`subject_id`),
  KEY `idx_teacher_allocations_year` (`academic_year_id`),
  KEY `idx_teacher_allocations_school` (`school_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

SET @teacher_allocations_has_school_id = (
  SELECT COUNT(*)
  FROM information_schema.columns
  WHERE table_schema = DATABASE()
    AND table_name = 'teacher_allocations'
    AND column_name = 'school_id'
);
SET @teacher_allocations_school_id_sql = IF(
  @teacher_allocations_has_school_id = 0,
  'ALTER TABLE `teacher_allocations` ADD COLUMN `school_id` INT(11) NULL',
  'SELECT 1'
);
PREPARE teacher_allocations_school_id_stmt FROM @teacher_allocations_school_id_sql;
EXECUTE teacher_allocations_school_id_stmt;
DEALLOCATE PREPARE teacher_allocations_school_id_stmt;

SET @teacher_allocations_has_allocation_date = (
  SELECT COUNT(*)
  FROM information_schema.columns
  WHERE table_schema = DATABASE()
    AND table_name = 'teacher_allocations'
    AND column_name = 'allocation_date'
);
SET @teacher_allocations_allocation_date_sql = IF(
  @teacher_allocations_has_allocation_date = 0,
  'ALTER TABLE `teacher_allocations` ADD COLUMN `allocation_date` DATE NULL',
  'SELECT 1'
);
PREPARE teacher_allocations_allocation_date_stmt FROM @teacher_allocations_allocation_date_sql;
EXECUTE teacher_allocations_allocation_date_stmt;
DEALLOCATE PREPARE teacher_allocations_allocation_date_stmt;

-- Older installations did not store tenant_id on this table. Derive it from
-- the authoritative class ownership while leaving orphaned rows untouched.
UPDATE `teacher_allocations` AS ta
JOIN `classes` AS c ON c.`classID` = ta.`class_id`
SET ta.`school_id` = c.`school_id`
WHERE ta.`school_id` IS NULL;
