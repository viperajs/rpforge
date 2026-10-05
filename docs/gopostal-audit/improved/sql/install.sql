CREATE TABLE IF NOT EXISTS `gopostal_progress` (
    `citizenid` VARCHAR(50) NOT NULL,
    `xp` INT UNSIGNED NOT NULL DEFAULT 0,
    `level` INT UNSIGNED NOT NULL DEFAULT 1,
    PRIMARY KEY (`citizenid`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- Tablet statistics and leaderboard names (also created automatically on resource start)
CREATE TABLE IF NOT EXISTS `gopostal_stats` (
    `citizenid` VARCHAR(50) NOT NULL,
    `name` VARCHAR(64) NOT NULL DEFAULT '',
    `routes` INT UNSIGNED NOT NULL DEFAULT 0,
    `packages` INT UNSIGNED NOT NULL DEFAULT 0,
    `damaged` INT UNSIGNED NOT NULL DEFAULT 0,
    `earned` BIGINT UNSIGNED NOT NULL DEFAULT 0,
    PRIMARY KEY (`citizenid`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;