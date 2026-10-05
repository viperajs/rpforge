CREATE TABLE IF NOT EXISTS `fishing_stats` (
    `citizenid` VARCHAR(50) NOT NULL,
    `caught` INT NOT NULL DEFAULT 0,
    PRIMARY KEY (`citizenid`)
);
