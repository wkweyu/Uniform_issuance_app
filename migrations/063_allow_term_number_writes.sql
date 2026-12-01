-- Current application writes `term_number`; allow inserts when an older
-- schema still has the legacy required `term` column.

SET @db := DATABASE();

SET @sql = (
  SELECT IF(
    COUNT(*) > 0,
    'ALTER TABLE `uniform_term_dates` MODIFY COLUMN `term` INT NULL',
    'SELECT 1'
  )
  FROM information_schema.columns
  WHERE table_schema = @db
    AND table_name = 'uniform_term_dates'
    AND column_name = 'term'
    AND is_nullable = 'NO'
);

PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;
