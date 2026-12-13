-- Ordered prerequisite for migration 055; the legacy table previously existed
-- only in the live database and its archived schema export.
CREATE TABLE IF NOT EXISTS `transport_routes` (
  `id` INT NOT NULL AUTO_INCREMENT,
  `name` VARCHAR(100) NOT NULL,
  `amount` DECIMAL(15,2) NOT NULL,
  `description` TEXT NULL,
  `is_active` TINYINT(1) NOT NULL DEFAULT 1,
  `created_at` TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_transport_routes_name` (`name`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
