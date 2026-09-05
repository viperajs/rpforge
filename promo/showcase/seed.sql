-- Demo data for the rpf_mdt showcase. The schema itself is NOT here — it is
-- the resource's own generated sql/install.sql, loaded first and unmodified.

INSERT INTO mdt_citizens (citizenid, firstname, lastname, dob, licences, criminal_record) VALUES
 ('LSPD00417','Marcus','Mendoza','1991-04-02','driver, weapon','2 x possession, 1 x GTA'),
 ('LSPD00418','Elena','Mendoza','1994-11-19','driver',NULL),
 ('LSPD00921','Dmitri','Volkov','1986-02-27','driver, pilot','armed robbery (pending)'),
 ('LSPD01330','Aisha','Bello','1999-07-08','driver',NULL);

INSERT INTO mdt_vehicles (plate, owner, model, colour, stolen) VALUES
 ('47KTZ881','LSPD00417','Sultan RS','matte black',1),
 ('88REX204','LSPD00417','Rebla GTS','white',0),
 ('12VOL777','LSPD00921','Kuruma (armoured)','grey',1),
 ('55BEL003','LSPD01330','Issi Sport','pink',0);

INSERT INTO mdt_warrants (citizenid, citizen_name, reason, status, created_at) VALUES
 ('LSPD00921','Dmitri Volkov','Armed robbery — Fleeca, Route 68','active',1756900000),
 ('LSPD00417','Marcus Mendoza','Failure to appear — GTA charge','active',1756901200);

INSERT INTO mdt_reports (title, description, involved, charges, officer, created_at) VALUES
 ('Pursuit terminated on Senora Fwy','Suspect vehicle (47KTZ881) spiked at mile 12. Driver detained without incident.','Marcus Mendoza','Evading, reckless driving','Officer J. Park',1756890000);
