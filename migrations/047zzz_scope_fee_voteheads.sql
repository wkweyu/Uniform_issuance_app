-- Migration 047zzz: scope fee voteheads to their owning school.
-- Preserve existing global definitions for the default school and make them
-- available to other schools before fee-structure items are seeded.

ALTER TABLE `fee_voteheads`
  ADD COLUMN IF NOT EXISTS `school_id` INT NULL DEFAULT 1 AFTER `id`;

UPDATE `fee_voteheads`
SET `school_id` = 1
WHERE `school_id` IS NULL;

ALTER TABLE `fee_voteheads`
  MODIFY COLUMN `school_id` INT NOT NULL DEFAULT 1,
  DROP INDEX IF EXISTS `uq_fee_voteheads_name`,
  DROP INDEX IF EXISTS `name`,
  ADD KEY IF NOT EXISTS `idx_fee_voteheads_school_id` (`school_id`);

INSERT INTO `fee_voteheads`
  (`school_id`, `name`, `description`, `is_active`)
SELECT
  schools.`id`,
  default_voteheads.`name`,
  default_voteheads.`description`,
  default_voteheads.`is_active`
FROM `schools`
JOIN `fee_voteheads` default_voteheads
  ON default_voteheads.`school_id` = 1
WHERE schools.`id` <> 1
  AND NOT EXISTS (
    SELECT 1
    FROM `fee_voteheads` existing
    WHERE existing.`school_id` = schools.`id`
      AND existing.`name` = default_voteheads.`name`
  );

ALTER TABLE `fee_voteheads`
  ADD UNIQUE KEY IF NOT EXISTS `uq_fee_voteheads_school_name` (`school_id`, `name`);
