-- Restore fee votehead fields required by the current fee services.
ALTER TABLE `fee_voteheads`
  ADD COLUMN IF NOT EXISTS `priority` INT NOT NULL DEFAULT 99,
  ADD COLUMN IF NOT EXISTS `is_mandatory` TINYINT(1) NOT NULL DEFAULT 1,
  ADD COLUMN IF NOT EXISTS `applicable_student_group_id` INT NULL DEFAULT NULL;
