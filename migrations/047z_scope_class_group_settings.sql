-- Migration 047z: scope class-group configuration to each school.
-- Existing global class groups are assigned to the default school and copied
-- to other schools so tenant-scoped lookups and fee seeding remain available.

ALTER TABLE `class_group_settings`
  ADD COLUMN IF NOT EXISTS `school_id` INT NULL DEFAULT 1 AFTER `id`;

UPDATE `class_group_settings`
SET `school_id` = 1
WHERE `school_id` IS NULL;

ALTER TABLE `class_group_settings`
  MODIFY COLUMN `school_id` INT NOT NULL DEFAULT 1,
  DROP INDEX IF EXISTS `uq_class_group_settings_code`,
  DROP INDEX IF EXISTS `code`,
  DROP INDEX IF EXISTS `unique_code`,
  ADD KEY IF NOT EXISTS `idx_class_group_settings_school_id` (`school_id`),
  ADD UNIQUE KEY IF NOT EXISTS `uq_class_group_settings_school_code` (`school_id`, `code`);

INSERT INTO `class_group_settings`
  (`school_id`, `code`, `name`, `min_grade`, `max_grade`, `display_order`)
SELECT
  schools.`id`,
  default_groups.`code`,
  default_groups.`name`,
  default_groups.`min_grade`,
  default_groups.`max_grade`,
  default_groups.`display_order`
FROM `schools`
JOIN `class_group_settings` default_groups
  ON default_groups.`school_id` = 1
WHERE schools.`id` <> 1
  AND NOT EXISTS (
    SELECT 1
    FROM `class_group_settings` existing
    WHERE existing.`school_id` = schools.`id`
      AND existing.`code` = default_groups.`code`
  );
