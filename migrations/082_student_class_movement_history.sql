-- Preserve same-academic-year class changes that overwrite class_allocation.class_id.
-- This is forward-only: do not infer historical moves from current allocation rows.
CREATE TABLE IF NOT EXISTS `student_class_movement_history` (
  `id` BIGINT NOT NULL AUTO_INCREMENT,
  `school_id` INT NOT NULL,
  `student_id` VARCHAR(128) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci NOT NULL,
  `academic_year_id` INT NOT NULL,
  `from_class_id` INT NOT NULL,
  `to_class_id` INT NOT NULL,
  `movement_source` VARCHAR(64) NOT NULL,
  `reason` VARCHAR(500) NULL,
  `changed_by` INT NULL,
  `changed_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  PRIMARY KEY (`id`),
  KEY `idx_student_class_move_student_year_date`
    (`school_id`, `student_id`, `academic_year_id`, `changed_at`, `id`),
  KEY `idx_student_class_move_classes`
    (`school_id`, `from_class_id`, `to_class_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
