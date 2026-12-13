-- Use the subjectName column created by the ordered core migration while
-- preserving names from older schemas that called it subjName.

ALTER TABLE `subjects`
  ADD COLUMN IF NOT EXISTS `subjectName` VARCHAR(100) NULL;

SET @db := DATABASE();
SET @sql := (
  SELECT IF(
    COUNT(*) > 0,
    'UPDATE `subjects` SET `subjectName` = `subjName` WHERE `subjectName` IS NULL',
    'SELECT 1'
  )
  FROM information_schema.columns
  WHERE table_schema = @db
    AND table_name = 'subjects'
    AND column_name = 'subjName'
);

PREPARE stmt FROM @sql;
EXECUTE stmt;
DEALLOCATE PREPARE stmt;
