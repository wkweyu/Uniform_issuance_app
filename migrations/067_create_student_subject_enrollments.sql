-- Provide the tenant-scoped student subject table used by student profiles
-- and the class-management enrollment services.

CREATE TABLE IF NOT EXISTS `student_subjects` (
  `id` INT NOT NULL AUTO_INCREMENT,
  `class_allocation_id` INT NOT NULL,
  `subject_id` INT NOT NULL,
  `enrollment_date` DATE NULL,
  `is_active` TINYINT(1) NOT NULL DEFAULT 1,
  `school_id` INT NOT NULL DEFAULT 1,
  `created_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `updated_at` TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `unique_student_subject` (`class_allocation_id`, `subject_id`),
  KEY `idx_student_subjects_school_id` (`school_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

ALTER TABLE `student_subjects`
  ADD COLUMN IF NOT EXISTS `enrollment_date` DATE NULL,
  ADD COLUMN IF NOT EXISTS `is_active` TINYINT(1) NOT NULL DEFAULT 1,
  ADD COLUMN IF NOT EXISTS `school_id` INT NOT NULL DEFAULT 1,
  ADD COLUMN IF NOT EXISTS `created_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  ADD COLUMN IF NOT EXISTS `updated_at` TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  ADD UNIQUE KEY IF NOT EXISTS `unique_student_subject` (`class_allocation_id`, `subject_id`),
  ADD KEY IF NOT EXISTS `idx_student_subjects_school_id` (`school_id`);

UPDATE `student_subjects` enrollments
JOIN `class_allocation` allocations
  ON allocations.id = enrollments.class_allocation_id
SET enrollments.school_id = allocations.school_id
WHERE enrollments.school_id <> allocations.school_id;
