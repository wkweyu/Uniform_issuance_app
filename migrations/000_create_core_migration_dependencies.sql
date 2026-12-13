-- Create core tables required by the ordered migrations on a fresh database.

CREATE TABLE IF NOT EXISTS `users` (
  `userNo` INT(11) NOT NULL AUTO_INCREMENT,
  `StaffID` VARCHAR(6) DEFAULT NULL,
  `username` VARCHAR(32) NOT NULL,
  `pwd` VARCHAR(255) DEFAULT '123456',
  `domainID` INT(11) DEFAULT NULL,
  `access_flag` TINYINT(4) DEFAULT 1,
  `dateReg` VARCHAR(32) DEFAULT NULL,
  `RegStaffID` VARCHAR(6) DEFAULT NULL,
  `TA` INT(1) DEFAULT 0,
  `_date` TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`userNo`),
  UNIQUE KEY `uq_users_username` (`username`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS `academic_years` (
  `id` INT(11) NOT NULL AUTO_INCREMENT,
  `year` INT(11) NOT NULL,
  `name` VARCHAR(50) NOT NULL,
  `start_date` DATE NOT NULL,
  `end_date` DATE NOT NULL,
  `is_current` BOOLEAN DEFAULT FALSE,
  `created_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_academic_years_year` (`year`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS `grading_scales` (
  `id` INT(11) NOT NULL AUTO_INCREMENT,
  `name` VARCHAR(100) NOT NULL,
  `description` TEXT,
  `is_default` BOOLEAN DEFAULT FALSE,
  `created_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_grading_scales_name` (`name`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS `grading_details` (
  `id` INT(11) NOT NULL AUTO_INCREMENT,
  `scale_id` INT(11) NOT NULL,
  `grade` VARCHAR(5) NOT NULL,
  `min_mark` DECIMAL(5,2) NOT NULL,
  `max_mark` DECIMAL(5,2) NOT NULL,
  `points` INT(11) DEFAULT 0,
  `remarks` VARCHAR(100),
  PRIMARY KEY (`id`),
  CONSTRAINT `fk_grading_details_scale`
    FOREIGN KEY (`scale_id`) REFERENCES `grading_scales` (`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS `parentinfo` (
  `parentid` INT(11) NOT NULL,
  `admno` VARCHAR(32) DEFAULT NULL,
  `initial` VARCHAR(5) DEFAULT '',
  `pName` VARCHAR(128) DEFAULT '',
  `phone1` VARCHAR(16) DEFAULT '',
  `email` VARCHAR(128) DEFAULT '',
  `phone2` VARCHAR(16) DEFAULT '',
  `nationalID` VARCHAR(32) DEFAULT '',
  `address` VARCHAR(128) DEFAULT '',
  `hometown` VARCHAR(128) DEFAULT '',
  `regDate` VARCHAR(32) DEFAULT '',
  `_date` TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`parentid`),
  UNIQUE KEY `uq_parentinfo_admno` (`admno`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS `class_allocation` (
  `id` INT(11) NOT NULL AUTO_INCREMENT,
  `student_id` INT(11) NOT NULL,
  `class_id` INT(11) NOT NULL,
  `academic_year_id` INT(11) NOT NULL,
  `allocation_date` DATE NOT NULL,
  `promoted_from_id` INT(11) DEFAULT NULL,
  `is_current` BOOLEAN DEFAULT TRUE,
  `created_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  `updated_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_class_allocation_student_year` (`student_id`, `academic_year_id`),
  KEY `idx_class_allocation_class` (`class_id`),
  KEY `idx_class_allocation_year` (`academic_year_id`),
  KEY `idx_class_allocation_promoted_from` (`promoted_from_id`),
  CONSTRAINT `fk_class_allocation_class`
    FOREIGN KEY (`class_id`) REFERENCES `classes` (`classID`) ON DELETE RESTRICT,
  CONSTRAINT `fk_class_allocation_year`
    FOREIGN KEY (`academic_year_id`) REFERENCES `academic_years` (`id`) ON DELETE RESTRICT,
  CONSTRAINT `fk_class_allocation_promoted_from`
    FOREIGN KEY (`promoted_from_id`) REFERENCES `class_allocation` (`id`) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS `stream_settings` (
  `id` INT(11) NOT NULL AUTO_INCREMENT,
  `school_id` INT(11) NOT NULL DEFAULT 1,
  `code` VARCHAR(10) NOT NULL,
  `name` VARCHAR(100) NOT NULL,
  `is_active` BOOLEAN DEFAULT TRUE,
  `created_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `unique_stream_per_school` (`school_id`, `code`),
  KEY `idx_is_active` (`is_active`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS `class_group_settings` (
  `id` INT(11) NOT NULL AUTO_INCREMENT,
  `code` VARCHAR(20) NOT NULL,
  `name` VARCHAR(100) NOT NULL,
  `min_grade` VARCHAR(50) DEFAULT NULL,
  `max_grade` VARCHAR(50) DEFAULT NULL,
  `display_order` INT(11) DEFAULT 0,
  `created_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_class_group_settings_code` (`code`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS `subjects` (
  `subjectNo` INT(11) NOT NULL AUTO_INCREMENT,
  `subjectName` VARCHAR(100) NOT NULL,
  `code` VARCHAR(50) DEFAULT NULL,
  `is_active` BOOLEAN DEFAULT TRUE,
  PRIMARY KEY (`subjectNo`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS `class_subjects` (
  `id` INT(11) NOT NULL AUTO_INCREMENT,
  `class_id` INT(11) NOT NULL,
  `subject_id` INT(11) NOT NULL,
  `is_compulsory` BOOLEAN DEFAULT TRUE,
  `is_active` BOOLEAN DEFAULT TRUE,
  PRIMARY KEY (`id`),
  UNIQUE KEY `unique_class_subject` (`class_id`, `subject_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS `fee_ledger` (
  `id` INT(11) NOT NULL AUTO_INCREMENT,
  PRIMARY KEY (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

SET @bootstrap_ddl = IF(
  (SELECT COUNT(*) FROM information_schema.COLUMNS
   WHERE TABLE_SCHEMA = DATABASE()
     AND TABLE_NAME = 'studentinfo'
     AND COLUMN_NAME = 'student_group_id') = 0,
  'ALTER TABLE `studentinfo` ADD COLUMN `student_group_id` INT NULL',
  'SELECT 1'
);
PREPARE bootstrap_stmt FROM @bootstrap_ddl;
EXECUTE bootstrap_stmt;
DEALLOCATE PREPARE bootstrap_stmt;

SET @bootstrap_ddl = IF(
  (SELECT COUNT(*) FROM information_schema.COLUMNS
   WHERE TABLE_SCHEMA = DATABASE()
     AND TABLE_NAME = 'classallocation'
     AND COLUMN_NAME = 'feegrp') = 0,
  'ALTER TABLE `classallocation` ADD COLUMN `feegrp` VARCHAR(32) NULL',
  'SELECT 1'
);
PREPARE bootstrap_stmt FROM @bootstrap_ddl;
EXECUTE bootstrap_stmt;
DEALLOCATE PREPARE bootstrap_stmt;
