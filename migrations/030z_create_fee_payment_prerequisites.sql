-- Ordered fee module prerequisites used by migrations 031 onward.
-- These objects were previously created only by standalone SQL files.

ALTER TABLE `fee_ledger`
  ADD COLUMN IF NOT EXISTS `admno` VARCHAR(32) NULL,
  ADD COLUMN IF NOT EXISTS `academic_year_id` INT NULL,
  ADD COLUMN IF NOT EXISTS `term_id` INT NULL,
  ADD COLUMN IF NOT EXISTS `type` ENUM('CHARGE', 'PAYMENT', 'ADJUSTMENT', 'REFUND') NULL,
  ADD COLUMN IF NOT EXISTS `votehead_id` INT NULL,
  ADD COLUMN IF NOT EXISTS `amount` DECIMAL(15,2) NOT NULL DEFAULT 0.00,
  ADD COLUMN IF NOT EXISTS `balance_after` DECIMAL(15,2) NOT NULL DEFAULT 0.00,
  ADD COLUMN IF NOT EXISTS `description` TEXT NULL,
  ADD COLUMN IF NOT EXISTS `reference_no` VARCHAR(100) NULL,
  ADD COLUMN IF NOT EXISTS `transaction_date` DATE NULL,
  ADD COLUMN IF NOT EXISTS `created_by` INT NULL,
  ADD COLUMN IF NOT EXISTS `created_at` TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP;

CREATE TABLE IF NOT EXISTS `fee_voteheads` (
  `id` INT NOT NULL AUTO_INCREMENT,
  `name` VARCHAR(100) NOT NULL,
  `description` TEXT NULL,
  `is_active` TINYINT(1) NOT NULL DEFAULT 1,
  `created_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_fee_voteheads_name` (`name`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS `fee_structure_items` (
  `id` INT NOT NULL AUTO_INCREMENT,
  `fee_structure_id` INT NOT NULL,
  `votehead_id` INT NOT NULL,
  `amount` DECIMAL(15,2) NOT NULL,
  `created_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `idx_fee_structure_items_structure_id` (`fee_structure_id`),
  KEY `idx_fee_structure_items_votehead_id` (`votehead_id`),
  CONSTRAINT `fk_fee_structure_items_structure`
    FOREIGN KEY (`fee_structure_id`) REFERENCES `fee_structures` (`id`) ON DELETE CASCADE,
  CONSTRAINT `fk_fee_structure_items_votehead`
    FOREIGN KEY (`votehead_id`) REFERENCES `fee_voteheads` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS `fee_payments` (
  `id` INT NOT NULL AUTO_INCREMENT,
  `ledger_id` INT NOT NULL,
  `admno` VARCHAR(32) NOT NULL,
  `payment_mode` ENUM('CASH', 'CHEQUE', 'MPESA', 'BANK_TRANSFER', 'OTHER') NOT NULL,
  `reference_number` VARCHAR(100) NOT NULL,
  `bank_name` VARCHAR(100) NULL,
  `payment_date` DATE NOT NULL,
  `amount` DECIMAL(15,2) NOT NULL,
  `status` ENUM('COMPLETED', 'PENDING', 'CANCELLED', 'REVERSED') NOT NULL DEFAULT 'COMPLETED',
  `received_by` INT NULL,
  `created_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_fee_payments_reference` (`payment_mode`, `reference_number`),
  KEY `idx_fee_payments_ledger_id` (`ledger_id`),
  KEY `idx_fee_payments_admno` (`admno`),
  CONSTRAINT `fk_fee_payments_ledger`
    FOREIGN KEY (`ledger_id`) REFERENCES `fee_ledger` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS `fee_receipts` (
  `id` INT NOT NULL AUTO_INCREMENT,
  `payment_id` INT NOT NULL,
  `receipt_no` VARCHAR(50) NOT NULL,
  `issued_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `issued_by` INT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_fee_receipts_receipt_no` (`receipt_no`),
  KEY `idx_fee_receipts_payment_id` (`payment_id`),
  CONSTRAINT `fk_fee_receipts_payment`
    FOREIGN KEY (`payment_id`) REFERENCES `fee_payments` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS `fee_payment_allocations` (
  `id` INT NOT NULL AUTO_INCREMENT,
  `payment_id` INT NOT NULL,
  `votehead_id` INT NOT NULL,
  `amount` DECIMAL(15,2) NOT NULL,
  PRIMARY KEY (`id`),
  KEY `idx_fee_payment_allocations_payment_id` (`payment_id`),
  KEY `idx_fee_payment_allocations_votehead_id` (`votehead_id`),
  CONSTRAINT `fk_fee_payment_allocations_payment`
    FOREIGN KEY (`payment_id`) REFERENCES `fee_payments` (`id`) ON DELETE CASCADE,
  CONSTRAINT `fk_fee_payment_allocations_votehead`
    FOREIGN KEY (`votehead_id`) REFERENCES `fee_voteheads` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS `fee_reallocation_log` (
  `id` INT NOT NULL AUTO_INCREMENT,
  `original_admno` VARCHAR(32) NULL,
  `new_admno` VARCHAR(32) NULL,
  `reference_no` VARCHAR(100) NULL,
  `amount` DECIMAL(15,2) NULL,
  `reason` TEXT NULL,
  `reallocated_by` INT NULL,
  `reallocated_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS `fee_waiver_categories` (
  `id` INT NOT NULL AUTO_INCREMENT,
  `name` VARCHAR(100) NOT NULL,
  `discount_type` ENUM('PERCENTAGE', 'FIXED') NOT NULL,
  `value` DECIMAL(15,2) NOT NULL,
  `is_active` TINYINT(1) NOT NULL DEFAULT 1,
  `created_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_fee_waiver_categories_name` (`name`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS `student_waivers` (
  `id` INT NOT NULL AUTO_INCREMENT,
  `admno` VARCHAR(32) NOT NULL,
  `category_id` INT NOT NULL,
  `academic_year_id` INT NOT NULL,
  `term_id` INT NOT NULL,
  `status` ENUM('ACTIVE', 'EXPIRED', 'REVOKED') NOT NULL DEFAULT 'ACTIVE',
  `assigned_by` INT NULL,
  `created_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `idx_student_waivers_admno` (`admno`),
  KEY `idx_student_waivers_category_id` (`category_id`),
  CONSTRAINT `fk_student_waivers_category`
    FOREIGN KEY (`category_id`) REFERENCES `fee_waiver_categories` (`id`),
  CONSTRAINT `fk_student_waivers_academic_year`
    FOREIGN KEY (`academic_year_id`) REFERENCES `academic_years` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
