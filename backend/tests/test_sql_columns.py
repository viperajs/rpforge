"""sql-column-missing (sql_columns.py): a literal query names a column that
the resource's own table does not have.

    python3 tests/test_sql_columns.py
"""
import sys
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

import security_scan  # noqa: E402
import sql_columns  # noqa: E402
import verify_pipeline  # noqa: E402

RULE = "sql-column-missing"
AS_GENERATED = HERE / "fixtures" / "as_generated"

MANIFEST = """fx_version 'cerulean'
game 'gta5'
client_scripts { 'client.lua' }
server_scripts { '@oxmysql/lib/MySQL.lua', 'server.lua' }
dependencies { 'oxmysql' }
"""
SQL = """CREATE TABLE IF NOT EXISTS `shop_orders` (
    `id` INT NOT NULL AUTO_INCREMENT,
    `citizenid` VARCHAR(50) NOT NULL,
    `total` DECIMAL(10,2) NOT NULL DEFAULT 0,
    `status` ENUM('new','paid, sent') NOT NULL DEFAULT 'new', -- a comment, with a comma
    `created_at` TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (`id`),
    KEY `by_owner` (`citizenid`),
    CONSTRAINT `fk` FOREIGN KEY (`citizenid`) REFERENCES `players` (`citizenid`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
"""


def found(lua, sql=SQL, extra=(), sql_name="sql/install.sql"):
    files = [{"name": "fxmanifest.lua", "content": MANIFEST}, {"name": "client.lua", "content": "-- client"},
             {"name": "server.lua", "content": lua}, *extra]
    if sql is not None:
        files.append({"name": sql_name, "content": sql})
    return [f for f in security_scan.scan(files, "QBCore") if f["rule"] == RULE]


def query(text, sql=SQL):
    return found(f"MySQL.query.await([[{text}]], {{ 1 }})", sql)


class FiringTest(unittest.TestCase):
    def columns(self, text, sql=SQL):
        return [f["message"].split("`")[1] for f in query(text, sql)]

    def test_where_it_stands_and_what_it_says(self):
        (f,) = found("local a = 1\nlocal row = MySQL.single.await('SELECT total FROM shop_orders WHERE identifier = ?', { id })")
        self.assertEqual((f["severity"], f["file"], f["line"]), ("high", "server.lua", 2))
        for word in ("`identifier`", "`shop_orders`", "citizenid", "sql/install.sql"):
            self.assertIn(word, f["message"])

    def test_every_place_a_column_is_named(self):
        for text in ("SELECT owner FROM shop_orders",
                     "SELECT id, `owner`, total FROM `shop_orders` WHERE id = ?",
                     "SELECT DISTINCT owner FROM shop_orders",
                     "SELECT COUNT(owner) AS n FROM shop_orders",
                     "SELECT * FROM shop_orders WHERE owner = ?",
                     "SELECT * FROM shop_orders WHERE id = ? AND (owner = ? OR total > 5) LIMIT 1",
                     "SELECT * FROM shop_orders WHERE owner IN (?, ?)",
                     "SELECT * FROM shop_orders WHERE owner IS NOT NULL",
                     "SELECT * FROM shop_orders ORDER BY owner DESC LIMIT 5",
                     "SELECT * FROM shop_orders WHERE shop_orders.owner = ?",
                     "SELECT o.owner FROM shop_orders o",
                     "SELECT o.id FROM shop_orders AS o WHERE o.`owner` = ?",
                     "INSERT INTO shop_orders (citizenid, owner) VALUES (?, ?)",
                     "INSERT IGNORE INTO `shop_orders` (`owner`) VALUES (?)",
                     "REPLACE INTO shop_orders (owner) VALUES (?)",
                     "INSERT INTO shop_orders SET owner = ?",
                     "INSERT INTO shop_orders (id) VALUES (?) ON DUPLICATE KEY UPDATE owner = VALUES(owner)",
                     "UPDATE shop_orders SET owner = ? WHERE id = ?",
                     "UPDATE shop_orders SET total = total + 1, owner = ? WHERE id = ?",
                     "UPDATE shop_orders SET total = ? WHERE owner = ?",
                     "DELETE FROM shop_orders WHERE owner = ?;",
                     "delete from SHOP_ORDERS where OWNER = ?"):
            with self.subTest(text):
                self.assertEqual([c.lower() for c in self.columns(text)], ["owner"])

    def test_two_columns_in_one_query(self):
        self.assertEqual(self.columns("INSERT INTO shop_orders (owner, amount) VALUES (?, ?)"), ["owner", "amount"])

    def test_every_call_that_takes_a_query(self):
        q = "'DELETE FROM shop_orders WHERE owner = ?'"
        for call in (f"MySQL.update({q}, {{ 1 }})", f"MySQL.prepare.await({q}, {{ 1 }})",
                     f"MySQL.Async.execute({q}, {{}}, function() end)", f"exports.oxmysql:execute({q}, {{ 1 }})",
                     f"MySQL.transaction.await({{ {{ query = {q}, values = {{ 1 }} }} }})",
                     f"MySQL.transaction({{ {q} }}, {{ 1 }})",
                     "MySQL.update('DELETE FROM shop_orders ' .. 'WHERE owner = ?', { 1 })"):
            with self.subTest(call):
                self.assertEqual(len(found(call)), 1)

    def test_a_table_the_lua_creates(self):
        lua = ("MySQL.ready(function()\n  MySQL.query([[CREATE TABLE IF NOT EXISTS my_bans (id INT, reason TEXT)]])\nend)\n"
               "MySQL.query('SELECT id FROM my_bans WHERE license = ?', { 1 })")
        (f,) = found(lua, sql=None)
        self.assertEqual(f["line"], 4)
        self.assertIn("server.lua", f["message"])


class QuietTest(unittest.TestCase):
    def quiet(self, lua, sql=SQL, **kw):
        self.assertEqual(found(lua, sql, **kw), [])

    def test_columns_the_table_has(self):
        for text in ("SELECT id, total AS owner FROM shop_orders WHERE citizenid = ? ORDER BY owner",
                     "SELECT COUNT(*) owner FROM shop_orders GROUP BY citizenid",
                     "SELECT o.ID, `o`.`Total` FROM shop_orders o WHERE o.status = 'owner = 1'",
                     "SELECT total * 2 AS twice, NULL, 1, 'x', CURRENT_TIMESTAMP FROM shop_orders",
                     "SELECT * FROM shop_orders WHERE created_at < NOW() - INTERVAL 1 DAY AND NOT status = 'new'",
                     "SELECT * FROM shop_orders WHERE created_at + INTERVAL 7 DAY > NOW()",
                     "SELECT * FROM shop_orders WHERE total BETWEEN ? AND ? AND status LIKE ?",
                     "SELECT * FROM shop_orders WHERE citizenid = @owner AND total = :amount FOR UPDATE",
                     "SELECT * FROM shop_orders WHERE JSON_EXTRACT(status, '$.owner') = ?",
                     "SELECT IF(total > 5, 'a', 'b') AS size FROM shop_orders ORDER BY RAND()",
                     "SELECT CASE WHEN total > 1 THEN 1 ELSE 0 END AS big FROM shop_orders ORDER BY big",
                     "INSERT INTO shop_orders (citizenid, total) VALUES (?, ?) AS new ON DUPLICATE KEY UPDATE total = new.total",
                     "INSERT INTO shop_orders (citizenid) VALUES (?) ON DUPLICATE KEY UPDATE total = VALUES(total) -- owner = 1",
                     "INSERT INTO shop_orders VALUES (?, ?, ?, ?, ?)",
                     "UPDATE shop_orders SET status = 'paid', total = GREATEST(total - ?, 0) WHERE id = ? /* owner */",
                     "SELECT MAX(id) FROM shop_orders", "SELECT EXISTS(SELECT 1 FROM shop_orders WHERE owner = ?)"):
            with self.subTest(text):
                self.assertEqual(query(text), [])

    def test_what_it_cannot_resolve(self):
        for text in ("SELECT owner FROM shop_orders o JOIN players p ON p.citizenid = o.citizenid",
                     "SELECT owner FROM shop_orders, players",
                     "SELECT owner FROM shop_orders WHERE id IN (SELECT id FROM other WHERE owner = ?)",
                     "SELECT owner FROM shop_orders UNION SELECT owner FROM others",
                     "SELECT owner FROM (SELECT 1 AS owner) shop_orders",
                     "SELECT owner FROM otherdb.shop_orders",
                     "UPDATE shop_orders o INNER JOIN players p ON 1 SET o.owner = ?",
                     "SELECT p.owner FROM shop_orders o",
                     "SELECT id FROM shop_orders; SELECT owner FROM players",
                     "INSERT INTO shop_orders (id) SELECT owner FROM players",
                     "WITH x AS (SELECT 1) SELECT owner FROM shop_orders",
                     "SHOW COLUMNS FROM shop_orders LIKE 'owner'", "owner = 1", ""):
            with self.subTest(text):
                self.assertEqual(query(text), [])

    def test_select_star(self):
        self.quiet("MySQL.query('SELECT * FROM shop_orders')")
        self.quiet("MySQL.query('SELECT o.* FROM shop_orders o')")

    def test_a_query_built_at_runtime(self):
        self.quiet("MySQL.query('SELECT ' .. column .. ' FROM shop_orders WHERE owner = ?', { 1 })")
        self.quiet("MySQL.query(('SELECT %s FROM shop_orders WHERE owner = ?'):format(c), { 1 })")
        self.quiet("MySQL.query(Queries.Owner, { 1 })")
        self.quiet("print('SELECT owner FROM shop_orders')")

    def test_a_table_the_resource_does_not_create(self):
        self.quiet("MySQL.query('SELECT nothing FROM player_things')")
        self.quiet("MySQL.query('SELECT owner FROM shop_orders')", sql=None)

    def test_a_table_the_frameworks_already_have(self):
        # CREATE TABLE IF NOT EXISTS changes nothing on a server that has it, with columns this file does not list.
        for name in ("player_vehicles", "owned_vehicles", "users", "players"):
            self.quiet(f"MySQL.query('SELECT mods FROM {name} WHERE plate = ?')",
                       sql=f"CREATE TABLE IF NOT EXISTS `{name}` (`id` INT, `plate` VARCHAR(8));")

    def test_a_column_added_later(self):
        for add in ("ALTER TABLE shop_orders ADD COLUMN owner VARCHAR(50) NULL AFTER id;",
                    "ALTER TABLE `shop_orders` ADD `owner` INT, ADD INDEX (`owner`);",
                    "ALTER TABLE shop_orders ADD COLUMN IF NOT EXISTS owner INT;",
                    "ALTER TABLE shop_orders ADD (owner INT, other INT);",
                    "ALTER TABLE shop_orders CHANGE COLUMN citizenid owner VARCHAR(60);",
                    "ALTER TABLE shop_orders RENAME COLUMN citizenid TO owner;",
                    "ALTER TABLE shop_orders DROP COLUMN total, ADD COLUMN owner INT;",
                    "CREATE TABLE shop_orders (owner INT);"):
            with self.subTest(add):
                self.quiet("MySQL.query('SELECT owner FROM shop_orders')", sql=SQL + add)
                self.quiet(f"MySQL.query([[{add}]])\nMySQL.query('SELECT owner FROM shop_orders')")

    def test_a_change_that_does_not_add_it_keeps_the_finding(self):
        for other in ("ALTER TABLE shop_orders ADD INDEX (citizenid);", "ALTER TABLE shop_orders MODIFY total INT;",
                      "ALTER TABLE shop_orders ADD PRIMARY KEY (id), MODIFY id INT AUTO_INCREMENT;",
                      "ALTER TABLE shop_orders ADD COLUMN extra INT;", "INSERT INTO shop_orders (id) VALUES (1);",
                      "-- ALTER TABLE shop_orders ADD COLUMN owner INT;", "DROP TABLE IF EXISTS shop_orders;"):
            with self.subTest(other):
                self.assertEqual(len(found("MySQL.query('SELECT owner FROM shop_orders')", SQL + other)), 1)

    def test_a_table_whose_columns_cannot_be_read(self):
        for sql in ("CREATE TABLE shop_orders LIKE players;", "CREATE TABLE shop_orders (LIKE players);",
                    "CREATE TABLE shop_orders AS SELECT * FROM players;",
                    "CREATE TABLE shop_orders (id INT) SELECT * FROM players;", "CREATE TABLE shop_orders (id INT,",
                    SQL + "RENAME TABLE other TO shop_orders;", SQL + "ALTER TABLE other RENAME TO shop_orders;",
                    SQL + "ALTER TABLE shop_orders ADD @column INT;"):
            with self.subTest(sql[-60:]):
                self.quiet("MySQL.query('SELECT owner FROM shop_orders')", sql=sql)

    def test_a_migration_built_at_runtime_may_add_anything(self):
        use = "\nMySQL.query('SELECT owner FROM shop_orders')"
        for lua in ("MySQL.query('ALTER TABLE ' .. t .. ' ADD COLUMN owner INT')",
                    "MySQL.query(('ALTER TABLE %s ADD COLUMN owner INT'):format(t))",
                    "MySQL.query('ALTER TABLE shop_orders ADD COLUMN ' .. name .. ' INT')",
                    "MySQL.query(('ALTER TABLE shop_orders ADD COLUMN `%s` INT'):format(name))"):
            with self.subTest(lua):
                self.quiet(lua + use)
        self.quiet("MySQL.query('SELECT owner FROM shop_orders')",
                   extra=[{"name": "migrate.lua", "content": "MySQL.query('ALTER TABLE shop_orders ADD owner INT' (("}])
        self.quiet("MySQL.query('SELECT owner FROM shop_orders')",
                   extra=[{"name": "server/db.js", "content": "q(`ALTER TABLE ${t} ADD COLUMN owner INT`)"}])


class RealCaseTest(unittest.TestCase):
    def files(self, name):
        root = AS_GENERATED / name
        return [{"name": p.relative_to(root).as_posix(), "content": p.read_text(encoding="utf-8")}
                for p in sorted(root.rglob("*")) if p.is_file()]

    def test_the_converted_heist_reads_a_column_the_sql_does_not_create(self):
        for framework in ("ESX", None):
            hits = [f for f in security_scan.scan(self.files("rpf_bankheist_esx"), framework) if f["rule"] == RULE]
            self.assertEqual([(f["file"], f["line"], f["severity"]) for f in hits],
                             [("server.lua", 101, "high"), ("server.lua", 162, "high")])
            self.assertTrue(all("`identifier`" in f["message"] and "citizenid" in f["message"] for f in hits))

    def test_the_qbcore_original_is_consistent(self):
        for name in ("rpf_bankheist", "rpf_hud"):
            self.assertEqual([f for f in security_scan.scan(self.files(name), None) if f["rule"] == RULE], [])

    def test_it_joins_the_one_correction(self):
        report = verify_pipeline.static_report(self.files("rpf_bankheist_esx"), "ESX", None, "heist")
        self.assertIn(RULE, [f["rule"] for f in verify_pipeline.retry_findings(report)])
        self.assertNotIn(RULE, " ".join(verify_pipeline.blocking_errors(report)))


class CostTest(unittest.TestCase):
    def test_a_long_schema_and_many_queries(self):
        sql = "CREATE TABLE t (" + ", ".join(f"c{i} INT" for i in range(5000)) + ");"
        lua = "\n".join(f"MySQL.query('SELECT c{i}, d FROM t WHERE c{i} = ?')" for i in range(5000))
        started = time.process_time()
        files = [security_scan.LuaFile("server.lua", lua, "server")]
        parsed = time.process_time()
        self.assertEqual(len(sql_columns.judge([{"name": "a.sql", "content": sql}], files)), 5000)
        self.assertLess(time.process_time() - parsed, 4.0, f"parsing took {parsed - started:.1f} s")

    def test_odd_input_costs_no_more_than_its_length(self):
        for text in ("(" * 50_000, "CREATE TABLE " * 20_000, "CREATE TABLE a (" + "(" * 50_000, "`" * 50_001,
                     "'" * 50_001, "/*" * 50_000, "ALTER TABLE a ADD " * 20_000):
            with self.subTest(text[:20]):
                started = time.process_time()
                found("MySQL.query('SELECT owner FROM shop_orders')", text)
                self.assertLess(time.process_time() - started, 2.0)


if __name__ == "__main__":
    unittest.main()
