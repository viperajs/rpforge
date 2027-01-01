CREATE TABLE IF NOT EXISTS `ps_heist_cooldowns` (
    `identifier` VARCHAR(50) NOT NULL PRIMARY KEY,
    `last_heist` INT NOT NULL
);
