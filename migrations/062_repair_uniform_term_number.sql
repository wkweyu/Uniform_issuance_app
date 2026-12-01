-- Align the legacy term column with the term_number field used by current routes.
-- Older schema.sql creates `term`; newer application code expects `term_number`.

SET @db := DATABASE();

SET @sql = (
  SELECT IF(
    COUNT(*) = 0,
    'ALTER TABLE `uniform_term_dates` ADD COLUMN `term_number` INT NULL',
    'SELECT 1'
  )
  FROM information_schema.columns
  WHERE table_schema = @db
    AND table_name = 'uniform_term_dates'
    AND column_name = 'term_number'
);

PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;

SET @sql = (
  SELECT IF(
    COUNT(*) > 0,
    'UPDATE `uniform_term_dates` SET `term_number` = `term` WHERE `term_number` IS NULL',
    'SELECT 1'
  )
  FROM information_schema.columns
  WHERE table_schema = @db
    AND table_name = 'uniform_term_dates'
    AND column_name = 'term'
);

PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;
