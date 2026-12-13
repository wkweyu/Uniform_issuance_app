-- Fee structure services use this flag to prevent edits to locked terms.
ALTER TABLE `fee_structures`
  ADD COLUMN IF NOT EXISTS `is_locked` TINYINT(1) NOT NULL DEFAULT 0;
