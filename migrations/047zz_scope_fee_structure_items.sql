-- Migration 047zz: scope fee-structure items to their owning school.
-- Backfill existing rows from the parent fee structure before enforcing
-- the tenant column required by fee services and migration 048.

ALTER TABLE `fee_structure_items`
  ADD COLUMN IF NOT EXISTS `school_id` INT NULL DEFAULT 1 AFTER `amount`;

UPDATE `fee_structure_items` items
JOIN `fee_structures` structures
  ON structures.`id` = items.`fee_structure_id`
SET items.`school_id` = structures.`school_id`;

UPDATE `fee_structure_items`
SET `school_id` = 1
WHERE `school_id` IS NULL;

ALTER TABLE `fee_structure_items`
  MODIFY COLUMN `school_id` INT NOT NULL DEFAULT 1,
  ADD KEY IF NOT EXISTS `idx_fee_structure_items_school_id` (`school_id`);
