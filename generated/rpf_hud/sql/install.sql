CREATE TABLE IF NOT EXISTS `hud_settings` (
    `citizenid`   VARCHAR(50) NOT NULL PRIMARY KEY,
    `showHealth`  TINYINT(1) NOT NULL DEFAULT 1,
    `showArmour`  TINYINT(1) NOT NULL DEFAULT 1,
    `showHunger`  TINYINT(1) NOT NULL DEFAULT 1,
    `showThirst`  TINYINT(1) NOT NULL DEFAULT 1,
    `showStamina` TINYINT(1) NOT NULL DEFAULT 1,
    `showVoice`   TINYINT(1) NOT NULL DEFAULT 1,
    `showVehicle` TINYINT(1) NOT NULL DEFAULT 1,
    `useMph`      TINYINT(1) NOT NULL DEFAULT 0,
    `scale`       FLOAT NOT NULL DEFAULT 1.0
);