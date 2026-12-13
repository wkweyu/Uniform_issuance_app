-- Keep prior subject-teacher assignments when a different teacher is assigned
-- to the same class/subject/year. The legacy allocation schema keyed history
-- by teacher as well as class, subject, and year.
SET @teacher_allocations_new_unique_columns = (
  SELECT GROUP_CONCAT(column_name ORDER BY seq_in_index SEPARATOR ',')
  FROM information_schema.statistics
  WHERE table_schema = DATABASE()
    AND table_name = 'teacher_allocations'
    AND index_name = 'unique_school_class_subject_year'
    AND non_unique = 0
);
SET @teacher_allocations_drop_unique_sql = IF(
  @teacher_allocations_new_unique_columns = 'school_id,class_id,subject_id,academic_year_id',
  'ALTER TABLE `teacher_allocations` DROP INDEX `unique_school_class_subject_year`',
  'SELECT 1'
);
PREPARE teacher_allocations_drop_unique_stmt FROM @teacher_allocations_drop_unique_sql;
EXECUTE teacher_allocations_drop_unique_stmt;
DEALLOCATE PREPARE teacher_allocations_drop_unique_stmt;

SET @teacher_allocations_history_unique_columns = (
  SELECT GROUP_CONCAT(column_name ORDER BY seq_in_index SEPARATOR ',')
  FROM information_schema.statistics
  WHERE table_schema = DATABASE()
    AND table_name = 'teacher_allocations'
    AND index_name = 'unique_teacher_class_subject'
    AND non_unique = 0
);
SET @teacher_allocations_add_history_unique_sql = IF(
  @teacher_allocations_history_unique_columns IS NULL
    OR @teacher_allocations_history_unique_columns = 'teacher_id,class_id,subject_id,academic_year_id',
  'ALTER TABLE `teacher_allocations` ADD UNIQUE KEY `unique_teacher_class_subject` (`school_id`, `teacher_id`, `class_id`, `subject_id`, `academic_year_id`)',
  'SELECT 1'
);
SET @teacher_allocations_drop_legacy_unique_sql = IF(
  @teacher_allocations_history_unique_columns = 'teacher_id,class_id,subject_id,academic_year_id',
  'ALTER TABLE `teacher_allocations` DROP INDEX `unique_teacher_class_subject`',
  'SELECT 1'
);
PREPARE teacher_allocations_drop_legacy_unique_stmt FROM @teacher_allocations_drop_legacy_unique_sql;
EXECUTE teacher_allocations_drop_legacy_unique_stmt;
DEALLOCATE PREPARE teacher_allocations_drop_legacy_unique_stmt;

PREPARE teacher_allocations_add_history_unique_stmt FROM @teacher_allocations_add_history_unique_sql;
EXECUTE teacher_allocations_add_history_unique_stmt;
DEALLOCATE PREPARE teacher_allocations_add_history_unique_stmt;
