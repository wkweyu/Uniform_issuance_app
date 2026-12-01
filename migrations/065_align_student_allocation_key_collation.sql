-- Keep modern class allocation student identifiers compatible with the
-- canonical studentinfo.AdmNo key on this database.

SET @db := DATABASE();
SET @sql := COALESCE((
  SELECT IF(
    allocation_column.collation_name <> student_column.collation_name
      OR allocation_column.character_set_name <> student_column.character_set_name,
    CONCAT(
      'ALTER TABLE `class_allocation` MODIFY COLUMN `student_id` ',
      UPPER(student_column.data_type),
      '(',
      student_column.character_maximum_length,
      ') CHARACTER SET ',
      student_column.character_set_name,
      ' COLLATE ',
      student_column.collation_name,
      ' NOT NULL'
    ),
    'SELECT 1'
  )
  FROM information_schema.columns allocation_column
  JOIN information_schema.columns student_column
    ON student_column.table_schema = allocation_column.table_schema
   AND student_column.table_name = 'studentinfo'
   AND student_column.column_name = 'AdmNo'
  WHERE allocation_column.table_schema = @db
    AND allocation_column.table_name = 'class_allocation'
    AND allocation_column.column_name = 'student_id'
    AND allocation_column.data_type IN ('char', 'varchar')
    AND student_column.data_type IN ('char', 'varchar')
), 'SELECT 1');

PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;
