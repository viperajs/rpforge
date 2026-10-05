-- Optional: server/main.lua creates this table on start if it is missing.
-- Same schema as qb-inventory 2.x, so existing stash contents keep working.
-- Player items stay in players.inventory; nothing here touches that column.
CREATE TABLE IF NOT EXISTS `inventories` (
  `id` INT(11) NOT NULL AUTO_INCREMENT,
  `identifier` VARCHAR(50) NOT NULL,
  `items` LONGTEXT NULL DEFAULT NULL,
  PRIMARY KEY (`identifier`),
  KEY `id` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
