CREATE TABLE IF NOT EXISTS `ps_heist_cooldowns` (
    `citizenid` VARCHAR(50) NOT NULL PRIMARY KEY,
    `last_heist` INT NOT NULL
);