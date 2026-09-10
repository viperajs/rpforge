CREATE TABLE IF NOT EXISTS `audit_delivery_stats` (
  `citizenid` VARCHAR(64) NOT NULL,
  `deliveries` INT NOT NULL DEFAULT 0,
  `earnings` INT NOT NULL DEFAULT 0,
  `last_shift` TIMESTAMP NULL DEFAULT NULL,
  PRIMARY KEY (`citizenid`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
