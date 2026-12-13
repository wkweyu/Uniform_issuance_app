-- Keep guardian admission-number joins compatible with studentinfo.AdmNo.

SET @db := DATABASE();
SET @sql := COALESCE((
  SELECT IF(
    parent_column.collation_name <> student_column.collation_name
      OR parent_column.character_set_name <> student_column.character_set_name,
    CONCAT(
      'ALTER TABLE `parentinfo` MODIFY COLUMN `admno` ',
      UPPER(parent_column.data_type),
      '(',
      parent_column.character_maximum_length,
      ') CHARACTER SET ',
      student_column.character_set_name,
      ' COLLATE ',
      student_column.collation_name,
      IF(parent_column.is_nullable = 'YES', ' NULL', ' NOT NULL')
    ),
    'SELECT 1'
  )
  FROM information_schema.columns parent_column
  JOIN information_schema.columns student_column
    ON student_column.table_schema = parent_column.table_schema
   AND student_column.table_name = 'studentinfo'
   AND student_column.column_name = 'AdmNo'
  WHERE parent_column.table_schema = @db
    AND parent_column.table_name = 'parentinfo'
    AND parent_column.column_name = 'admno'
    AND parent_column.data_type IN ('char', 'varchar')
    AND student_column.data_type IN ('char', 'varchar')
), 'SELECT 1');

PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;
