CREATE TABLE IF NOT EXISTS `fee_sponsors` (
  `id` INT NOT NULL AUTO_INCREMENT,
  `school_id` INT NOT NULL,
  `name` VARCHAR(150) NOT NULL,
  `contact_person` VARCHAR(150) NULL,
  `email` VARCHAR(150) NULL,
  `phone` VARCHAR(40) NULL,
  `is_active` TINYINT(1) NOT NULL DEFAULT 1,
  `created_by` INT NULL,
  `created_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_fee_sponsors_school_name` (`school_id`, `name`),
  KEY `idx_fee_sponsors_school_active` (`school_id`, `is_active`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

ALTER TABLE `studentinfo`
  ADD COLUMN IF NOT EXISTS `sponsor_id` INT NULL,
  ADD KEY IF NOT EXISTS `idx_studentinfo_school_sponsor` (`school_id`, `sponsor_id`);

ALTER TABLE `fee_structures`
  ADD COLUMN IF NOT EXISTS `sponsor_id` INT NULL,
  ADD KEY IF NOT EXISTS `idx_fee_structures_school_sponsor` (`school_id`, `sponsor_id`);

ALTER TABLE `fee_ledger`
  ADD COLUMN IF NOT EXISTS `sponsor_id` INT NULL,
  ADD KEY IF NOT EXISTS `idx_fee_ledger_school_sponsor_period`
    (`school_id`, `sponsor_id`, `academic_year_id`, `term_id`, `type`);

ALTER TABLE `fee_voteheads`
  ADD COLUMN IF NOT EXISTS `finance_account_id` INT NULL,
  ADD KEY IF NOT EXISTS `idx_fee_voteheads_finance_account`
    (`school_id`, `finance_account_id`);

CREATE TABLE IF NOT EXISTS `fee_sponsor_invoices` (
  `id` INT NOT NULL AUTO_INCREMENT,
  `school_id` INT NOT NULL,
  `sponsor_id` INT NOT NULL,
  `academic_year_id` INT NOT NULL,
  `term_id` INT NOT NULL,
  `invoice_no` VARCHAR(40) NULL,
  `total_amount` DECIMAL(15,2) NOT NULL DEFAULT 0.00,
  `issued_on` DATE NOT NULL,
  `created_by` INT NULL,
  `created_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_fee_sponsor_invoice_number` (`school_id`, `invoice_no`),
  KEY `idx_fee_sponsor_invoice_scope`
    (`school_id`, `sponsor_id`, `academic_year_id`, `term_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS `fee_sponsor_invoice_items` (
  `id` INT NOT NULL AUTO_INCREMENT,
  `school_id` INT NOT NULL,
  `invoice_id` INT NOT NULL,
  `fee_ledger_id` INT NOT NULL,
  `student_id` VARCHAR(32) NOT NULL,
  `amount` DECIMAL(15,2) NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_fee_sponsor_invoice_ledger` (`school_id`, `fee_ledger_id`),
  KEY `idx_fee_sponsor_invoice_items_invoice` (`school_id`, `invoice_id`),
  KEY `idx_fee_sponsor_invoice_items_student` (`school_id`, `student_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
