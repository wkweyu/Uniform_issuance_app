-- Create the finance voucher table required by the existing finance services.
CREATE TABLE IF NOT EXISTS `finance_payment_vouchers` (
  `id` INT NOT NULL AUTO_INCREMENT,
  `school_id` INT NOT NULL DEFAULT 1,
  `voucher_no` VARCHAR(50) NOT NULL,
  `payee_name` VARCHAR(255) NOT NULL,
  `amount` DECIMAL(15,2) NOT NULL,
  `gross_amount` DECIMAL(15,2) NOT NULL DEFAULT 0.00,
  `vat_amount` DECIMAL(15,2) NOT NULL DEFAULT 0.00,
  `withholding_tax` DECIMAL(15,2) NOT NULL DEFAULT 0.00,
  `account_id` INT NULL,
  `supplier_id` INT NULL,
  `po_id` INT NULL,
  `payment_mode` ENUM('CASH', 'CHEQUE', 'MPESA', 'BANK_TRANSFER') NOT NULL,
  `cheque_no` VARCHAR(50) NULL,
  `description` TEXT NULL,
  `status` ENUM(
    'DRAFT', 'APPROVED', 'PENDING_VERIFICATION', 'PENDING_PAYMENT', 'PAID', 'CANCELLED'
  ) NOT NULL DEFAULT 'DRAFT',
  `transaction_id` INT NULL,
  `created_by` INT NULL,
  `verified_by` INT NULL,
  `authorized_by` INT NULL,
  `attachment_path` VARCHAR(255) NULL,
  `created_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_finance_payment_vouchers_school_no` (`school_id`, `voucher_no`),
  KEY `idx_finance_payment_vouchers_school_status` (`school_id`, `status`),
  KEY `idx_finance_payment_vouchers_school_created` (`school_id`, `created_at`),
  KEY `idx_finance_payment_vouchers_transaction` (`transaction_id`),
  CONSTRAINT `fk_finance_payment_vouchers_transaction`
    FOREIGN KEY (`transaction_id`) REFERENCES `finance_transactions` (`id`) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
