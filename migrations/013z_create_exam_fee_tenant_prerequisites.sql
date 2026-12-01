-- Create the exam and fee tables required by migration 014 before tenant hardening.
-- These tables were previously created only by standalone SQL files that the
-- ordered migration runner does not execute.

ALTER TABLE `grading_details`
  ADD COLUMN IF NOT EXISTS `class_teacher_remarks` VARCHAR(255) NULL,
  ADD COLUMN IF NOT EXISTS `principal_remarks` VARCHAR(255) NULL;

CREATE TABLE IF NOT EXISTS `exam_series` (
  `id` INT NOT NULL AUTO_INCREMENT,
  `name` VARCHAR(100) NOT NULL,
  `academic_year_id` INT NOT NULL,
  `term` INT NOT NULL,
  `is_active` TINYINT(1) NOT NULL DEFAULT 1,
  `is_locked` TINYINT(1) NOT NULL DEFAULT 0,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `created_by` INT NULL,
  PRIMARY KEY (`id`),
  KEY `idx_exam_series_academic_year` (`academic_year_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

ALTER TABLE `exam_series`
  ADD COLUMN IF NOT EXISTS `academic_year_id` INT NOT NULL DEFAULT 1,
  ADD COLUMN IF NOT EXISTS `term` INT NOT NULL DEFAULT 1,
  ADD COLUMN IF NOT EXISTS `created_by` INT NULL;

CREATE TABLE IF NOT EXISTS `exam_marks` (
  `id` INT NOT NULL AUTO_INCREMENT,
  `exam_id` INT NOT NULL,
  `student_id` VARCHAR(32) NOT NULL,
  `subject_id` INT NOT NULL,
  `mark` DECIMAL(5,2) NULL,
  `grade_id` INT NULL,
  `is_absent` TINYINT(1) NOT NULL DEFAULT 0,
  `remarks` VARCHAR(255) NULL,
  `p_remarks` VARCHAR(255) NULL,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `unique_student_exam_subject` (`exam_id`, `student_id`, `subject_id`),
  KEY `idx_exam_marks_exam` (`exam_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

ALTER TABLE `exam_marks`
  ADD COLUMN IF NOT EXISTS `exam_id` INT NOT NULL DEFAULT 1,
  ADD COLUMN IF NOT EXISTS `student_id` VARCHAR(32) NOT NULL DEFAULT '',
  ADD COLUMN IF NOT EXISTS `subject_id` INT NOT NULL DEFAULT 1,
  ADD COLUMN IF NOT EXISTS `p_remarks` VARCHAR(255) NULL;

CREATE TABLE IF NOT EXISTS `fee_structures` (
  `id` INT NOT NULL AUTO_INCREMENT,
  `academic_year_id` INT NOT NULL,
  `term_id` INT NOT NULL,
  `class_id` INT NULL,
  `class_group_code` VARCHAR(50) NOT NULL,
  `student_category` VARCHAR(50) NOT NULL DEFAULT 'Day',
  `total_amount` DECIMAL(15,2) NOT NULL DEFAULT 0.00,
  `created_by` INT NULL,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `school_id` INT NOT NULL DEFAULT 1,
  PRIMARY KEY (`id`),
  UNIQUE KEY `unique_structure_scope`
    (`school_id`, `academic_year_id`, `term_id`, `class_group_code`, `student_category`, `class_id`),
  KEY `idx_fee_structures_academic_year_id` (`academic_year_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

ALTER TABLE `fee_structures`
  ADD COLUMN IF NOT EXISTS `class_id` INT NULL,
  ADD COLUMN IF NOT EXISTS `school_id` INT NOT NULL DEFAULT 1;

CREATE TABLE IF NOT EXISTS `fee_adjustments` (
  `id` INT NOT NULL AUTO_INCREMENT,
  `admno` VARCHAR(32) NOT NULL,
  `academic_year_id` INT NOT NULL,
  `term_id` INT NOT NULL,
  `amount` DECIMAL(15,2) NOT NULL,
  `reason` TEXT NULL,
  `approved_by` INT NULL,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `idx_fee_adjustments_admno` (`admno`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

ALTER TABLE `fee_adjustments`
  ADD COLUMN IF NOT EXISTS `admno` VARCHAR(32) NOT NULL DEFAULT '',
  ADD COLUMN IF NOT EXISTS `approved_by` INT NULL;
