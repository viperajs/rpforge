CREATE TABLE IF NOT EXISTS `mdt_citizens` (
    `citizenid`       VARCHAR(50) PRIMARY KEY,
    `firstname`       VARCHAR(50) NOT NULL,
    `lastname`        VARCHAR(50) NOT NULL,
    `dob`             VARCHAR(20) DEFAULT NULL,
    `photo`           TEXT DEFAULT NULL,
    `licences`        TEXT DEFAULT NULL,
    `criminal_record` TEXT DEFAULT NULL,
    INDEX `idx_name` (`firstname`, `lastname`)
);

CREATE TABLE IF NOT EXISTS `mdt_vehicles` (
    `plate`  VARCHAR(12) PRIMARY KEY,
    `owner`  VARCHAR(50) NOT NULL,
    `model`  VARCHAR(50) DEFAULT NULL,
    `colour` VARCHAR(50) DEFAULT NULL,
    `stolen` TINYINT(1) NOT NULL DEFAULT 0,
    INDEX `idx_owner` (`owner`)
);

CREATE TABLE IF NOT EXISTS `mdt_reports` (
    `id`          INT AUTO_INCREMENT PRIMARY KEY,
    `title`       VARCHAR(100) NOT NULL,
    `description` TEXT NOT NULL,
    `involved`    TEXT DEFAULT NULL,
    `charges`     TEXT DEFAULT NULL,
    `officer`     VARCHAR(100) NOT NULL,
    `created_at`  INT NOT NULL,
    INDEX `idx_created` (`created_at`)
);

CREATE TABLE IF NOT EXISTS `mdt_warrants` (
    `id`           INT AUTO_INCREMENT PRIMARY KEY,
    `citizenid`    VARCHAR(50) NOT NULL,
    `citizen_name` VARCHAR(100) NOT NULL,
    `reason`       TEXT DEFAULT NULL,
    `status`       VARCHAR(20) NOT NULL DEFAULT 'active',
    `served_by`    VARCHAR(100) DEFAULT NULL,
    `served_at`    INT DEFAULT NULL,
    `created_at`   INT NOT NULL,
    INDEX `idx_status` (`status`),
    INDEX `idx_citizenid` (`citizenid`)
);