-- Ordered prerequisites for migration 016 and procurement/finance services.
-- These tables were previously created only by standalone SQL scripts.

CREATE TABLE IF NOT EXISTS `suppliers` (
  `supplierID` INT NOT NULL AUTO_INCREMENT,
  `company` VARCHAR(64) DEFAULT NULL,
  `cert_no` VARCHAR(32) DEFAULT NULL,
  `pin_no` VARCHAR(32) DEFAULT NULL,
  `lastName` VARCHAR(16) DEFAULT NULL,
  `firstName` VARCHAR(16) DEFAULT NULL,
  `natID_ppNo` INT DEFAULT NULL,
  `jobTitle` VARCHAR(32) DEFAULT NULL,
  `email` VARCHAR(32) DEFAULT NULL,
  `businessPhone` VARCHAR(32) DEFAULT NULL,
  `mobilePhone` VARCHAR(16) DEFAULT NULL,
  `address` VARCHAR(64) DEFAULT NULL,
  `town` VARCHAR(24) DEFAULT NULL,
  `webPage` VARCHAR(64) DEFAULT NULL,
  `c_size` INT DEFAULT NULL,
  `c_start` VARCHAR(32) DEFAULT NULL,
  `c_stop` VARCHAR(32) DEFAULT NULL,
  `items` TEXT DEFAULT NULL,
  `in_operation` VARCHAR(1) NOT NULL DEFAULT 'Y',
  `regDate` VARCHAR(32) DEFAULT NULL,
  `_date` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  `notess` TEXT DEFAULT NULL,
  PRIMARY KEY (`supplierID`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS `staffdepts` (
  `deptID` INT NOT NULL AUTO_INCREMENT,
  `dept` VARCHAR(16) NOT NULL,
  `regDate` VARCHAR(32) NOT NULL,
  `idChar` VARCHAR(1) NOT NULL,
  `_date` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`deptID`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS `purchase_orders` (
  `id` INT NOT NULL AUTO_INCREMENT,
  `po_number` VARCHAR(20) NOT NULL,
  `supplier_id` INT NOT NULL,
  `department_id` INT NULL,
  `order_date` DATE NOT NULL,
  `expected_delivery_date` DATE NULL,
  `total_amount` DECIMAL(15,2) NOT NULL DEFAULT 0.00,
  `status` ENUM('DRAFT', 'PENDING_APPROVAL', 'ORDERED', 'RECEIVED', 'CANCELLED') NOT NULL DEFAULT 'DRAFT',
  `payment_status` ENUM('UNPAID', 'PARTIAL', 'PAID') NOT NULL DEFAULT 'UNPAID',
  `notes` TEXT NULL,
  `approved_by` INT NULL,
  `created_by` INT NULL,
  `created_at` DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_purchase_orders_po_number` (`po_number`),
  KEY `idx_purchase_orders_supplier_id` (`supplier_id`),
  KEY `idx_purchase_orders_department_id` (`department_id`),
  CONSTRAINT `fk_purchase_orders_supplier`
    FOREIGN KEY (`supplier_id`) REFERENCES `suppliers` (`supplierID`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS `purchase_order_items` (
  `id` INT NOT NULL AUTO_INCREMENT,
  `po_id` INT NOT NULL,
  `description` VARCHAR(255) NOT NULL,
  `quantity` DECIMAL(10,2) NOT NULL,
  `unit_price` DECIMAL(15,2) NOT NULL,
  `total_price` DECIMAL(15,2) AS (`quantity` * `unit_price`) STORED,
  PRIMARY KEY (`id`),
  KEY `idx_purchase_order_items_po_id` (`po_id`),
  CONSTRAINT `fk_purchase_order_items_po`
    FOREIGN KEY (`po_id`) REFERENCES `purchase_orders` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS `supplier_payments` (
  `id` INT NOT NULL AUTO_INCREMENT,
  `po_id` INT NOT NULL,
  `transaction_id` INT NULL,
  `amount` DECIMAL(15,2) NOT NULL,
  `payment_date` DATE NOT NULL,
  `payment_mode` VARCHAR(50) NULL,
  `reference_no` VARCHAR(100) NULL,
  `created_by` INT NULL,
  PRIMARY KEY (`id`),
  KEY `idx_supplier_payments_po_id` (`po_id`),
  CONSTRAINT `fk_supplier_payments_po`
    FOREIGN KEY (`po_id`) REFERENCES `purchase_orders` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS `procurement_requisitions` (
  `id` INT NOT NULL AUTO_INCREMENT,
  `req_number` VARCHAR(20) NOT NULL,
  `department_id` INT NULL,
  `requested_by` INT NOT NULL,
  `academic_year_id` INT NULL,
  `request_date` DATE NOT NULL,
  `total_estimated_amount` DECIMAL(15,2) NOT NULL DEFAULT 0.00,
  `status` ENUM('DRAFT', 'PENDING_APPROVAL', 'APPROVED', 'REJECTED', 'CONVERTED_TO_PO') NOT NULL DEFAULT 'DRAFT',
  `justification` TEXT NULL,
  `approved_by` INT NULL,
  `approved_at` DATETIME NULL,
  `created_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_procurement_requisitions_req_number` (`req_number`),
  KEY `idx_procurement_requisitions_department_id` (`department_id`),
  KEY `idx_procurement_requisitions_requested_by` (`requested_by`),
  CONSTRAINT `fk_procurement_requisitions_requested_by`
    FOREIGN KEY (`requested_by`) REFERENCES `users` (`userNo`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS `procurement_requisition_items` (
  `id` INT NOT NULL AUTO_INCREMENT,
  `requisition_id` INT NOT NULL,
  `description` VARCHAR(255) NOT NULL,
  `quantity` DECIMAL(10,2) NOT NULL,
  `estimated_unit_price` DECIMAL(15,2) NOT NULL DEFAULT 0.00,
  `item_id` INT NULL,
  PRIMARY KEY (`id`),
  KEY `idx_procurement_requisition_items_requisition_id` (`requisition_id`),
  KEY `idx_procurement_requisition_items_item_id` (`item_id`),
  CONSTRAINT `fk_procurement_requisition_items_requisition`
    FOREIGN KEY (`requisition_id`) REFERENCES `procurement_requisitions` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS `procurement_quotations` (
  `id` INT NOT NULL AUTO_INCREMENT,
  `requisition_id` INT NULL,
  `supplier_id` INT NOT NULL,
  `quotation_reference` VARCHAR(100) NULL,
  `quotation_date` DATE NULL,
  `amount` DECIMAL(15,2) NOT NULL,
  `valid_until` DATE NULL,
  `is_winner` TINYINT(1) NOT NULL DEFAULT 0,
  `notes` TEXT NULL,
  `file_path` VARCHAR(255) NULL,
  `created_by` INT NULL,
  `created_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `idx_procurement_quotations_requisition_id` (`requisition_id`),
  KEY `idx_procurement_quotations_supplier_id` (`supplier_id`),
  CONSTRAINT `fk_procurement_quotations_requisition`
    FOREIGN KEY (`requisition_id`) REFERENCES `procurement_requisitions` (`id`) ON DELETE SET NULL,
  CONSTRAINT `fk_procurement_quotations_supplier`
    FOREIGN KEY (`supplier_id`) REFERENCES `suppliers` (`supplierID`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS `procurement_grns` (
  `id` INT NOT NULL AUTO_INCREMENT,
  `grn_number` VARCHAR(20) NOT NULL,
  `po_id` INT NOT NULL,
  `received_date` DATE NOT NULL,
  `received_by` INT NOT NULL,
  `delivery_note_ref` VARCHAR(100) NULL,
  `notes` TEXT NULL,
  `file_path` VARCHAR(255) NULL,
  `created_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_procurement_grns_grn_number` (`grn_number`),
  KEY `idx_procurement_grns_po_id` (`po_id`),
  CONSTRAINT `fk_procurement_grns_po`
    FOREIGN KEY (`po_id`) REFERENCES `purchase_orders` (`id`),
  CONSTRAINT `fk_procurement_grns_received_by`
    FOREIGN KEY (`received_by`) REFERENCES `users` (`userNo`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS `procurement_grn_items` (
  `id` INT NOT NULL AUTO_INCREMENT,
  `grn_id` INT NOT NULL,
  `po_item_id` INT NOT NULL,
  `quantity_received` DECIMAL(10,2) NOT NULL,
  PRIMARY KEY (`id`),
  KEY `idx_procurement_grn_items_grn_id` (`grn_id`),
  KEY `idx_procurement_grn_items_po_item_id` (`po_item_id`),
  CONSTRAINT `fk_procurement_grn_items_grn`
    FOREIGN KEY (`grn_id`) REFERENCES `procurement_grns` (`id`) ON DELETE CASCADE,
  CONSTRAINT `fk_procurement_grn_items_po_item`
    FOREIGN KEY (`po_item_id`) REFERENCES `purchase_order_items` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS `assets_registry` (
  `id` INT NOT NULL AUTO_INCREMENT,
  `asset_name` VARCHAR(255) NOT NULL,
  `tag_number` VARCHAR(100) NULL,
  `category` VARCHAR(50) NULL,
  `purchase_date` DATE NULL,
  `purchase_value` DECIMAL(15,2) NULL,
  `location` VARCHAR(100) NULL,
  `condition_status` ENUM('EXCELLENT', 'GOOD', 'FAIR', 'POOR', 'DISPOSED') NOT NULL DEFAULT 'EXCELLENT',
  `assigned_to_staff_id` INT NULL,
  `po_id` INT NULL,
  `grn_item_id` INT NULL,
  `created_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_assets_registry_tag_number` (`tag_number`),
  KEY `idx_assets_registry_po_id` (`po_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS `procurement_budgets` (
  `id` INT NOT NULL AUTO_INCREMENT,
  `department_id` INT NOT NULL,
  `academic_year_id` INT NOT NULL,
  `category` VARCHAR(50) NOT NULL,
  `allocated_amount` DECIMAL(15,2) NOT NULL,
  `spent_amount` DECIMAL(15,2) NOT NULL DEFAULT 0.00,
  `created_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `idx_procurement_budgets_year_department` (`academic_year_id`, `department_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS `finance_accounts` (
  `id` INT NOT NULL AUTO_INCREMENT,
  `code` VARCHAR(20) NOT NULL,
  `name` VARCHAR(100) NOT NULL,
  `type` ENUM('ASSET', 'LIABILITY', 'EQUITY', 'INCOME', 'EXPENSE') NOT NULL,
  `parent_id` INT NULL,
  `is_active` TINYINT(1) NOT NULL DEFAULT 1,
  `created_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_finance_accounts_code` (`code`),
  KEY `idx_finance_accounts_parent_id` (`parent_id`),
  CONSTRAINT `fk_finance_accounts_parent`
    FOREIGN KEY (`parent_id`) REFERENCES `finance_accounts` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS `finance_transactions` (
  `id` INT NOT NULL AUTO_INCREMENT,
  `transaction_date` DATE NOT NULL,
  `reference_no` VARCHAR(100) NOT NULL,
  `description` TEXT NULL,
  `created_by` INT NULL,
  `created_at` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `idx_finance_transactions_date` (`transaction_date`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS `finance_ledger_entries` (
  `id` INT NOT NULL AUTO_INCREMENT,
  `transaction_id` INT NOT NULL,
  `account_id` INT NOT NULL,
  `supplier_id` INT NULL,
  `debit` DECIMAL(15,2) NOT NULL DEFAULT 0.00,
  `credit` DECIMAL(15,2) NOT NULL DEFAULT 0.00,
  `note` TEXT NULL,
  `is_reconciled` TINYINT(1) NOT NULL DEFAULT 0,
  PRIMARY KEY (`id`),
  KEY `idx_finance_ledger_entries_transaction_id` (`transaction_id`),
  KEY `idx_finance_ledger_entries_account_id` (`account_id`),
  CONSTRAINT `fk_finance_ledger_entries_transaction`
    FOREIGN KEY (`transaction_id`) REFERENCES `finance_transactions` (`id`) ON DELETE CASCADE,
  CONSTRAINT `fk_finance_ledger_entries_account`
    FOREIGN KEY (`account_id`) REFERENCES `finance_accounts` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
