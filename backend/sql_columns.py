"""Queries that name a column the resource's own table does not have
(2027-01-01).

MySQL refuses such a query ("Unknown column"), so the handler behind it stops
there. generated/rpf_bankheist_esx was converted from QBCore: its Lua reads
`identifier`, its sql/install.sql still creates `citizenid`, and its report
called the unchanged .sql a pass (FiveM-Forge trial, 2026-12-30).

One finding, sql-column-missing. The columns are those of every CREATE TABLE
and ALTER TABLE in the resource's .sql files and Lua strings; the queries are
the literal ones its Lua hands to oxmysql, mysql-async or ghmattimysql.

It stays quiet about what it cannot be sure of:
  * a table the resource does not create, or an official resource creates too
    (data/framework_contracts.json): CREATE TABLE IF NOT EXISTS changes
    nothing where player_vehicles already is;
  * a table whose columns cannot be read in full: LIKE, AS SELECT, a rename, a
    statement cut off. A migration built at runtime may change any table;
  * a query with a join, a second SELECT, a second statement or a part made at
    runtime, SELECT *, and the names a query gives its own results (AS);
  * any word that does not stand where only a column can.

Pure: runs nothing and opens no database, linear in the text.
"""
from __future__ import annotations

import re
from typing import Iterable, Iterator, NamedTuple, Optional

import net_events
from lua_ast import call_name, final_name, is_call, walk

RULE = "sql-column-missing"

MAX_LISTED_COLUMNS = 12   # of the table, in one message

_TOKEN = re.compile(r"""
    (?P<skip>\s+|--[ \t\r\n][^\n]*|--\Z|\#[^\n]*|/\*.*?(?:\*/|\Z))
  | `(?P<quoted>(?:[^`]|``)*)`
  | (?P<string>'(?:[^'\\]|\\.|'')*'|"(?:[^"\\]|\\.|"")*")
  | (?P<param>[@:]\w+|\?+)
  | (?P<number>\d[\w.]*)
  | (?P<word>[A-Za-z_$\u0080-\uffff][\w$]*)
  | (?P<op><=>|<=|>=|<>|!=|:=|\|\||&&)
  | (?P<other>.)
""", re.VERBOSE | re.DOTALL)

_DDL = re.compile(r"\b(?:CREATE\s+(?:TEMPORARY\s+)?|ALTER\s+|RENAME\s+)TABLE\b", re.IGNORECASE)
_DML = frozenset({"SELECT", "INSERT", "REPLACE", "UPDATE", "DELETE"})
_SQL_CALL = re.compile(r"^(?:MySQL\b|exports\.(?:oxmysql|ghmattimysql|mysql-async)\b)")
# A key definition in CREATE TABLE, not a column.
_KEYS = frozenset({"PRIMARY", "KEY", "INDEX", "UNIQUE", "CONSTRAINT", "FOREIGN", "FULLTEXT", "SPATIAL", "CHECK"})
# What ALTER TABLE can do without a column this module would not know of.
_HARMLESS = frozenset({"MODIFY", "DROP", "ALTER", "ENGINE", "AUTO_INCREMENT", "DEFAULT", "CHARSET", "CHARACTER",
                       "COLLATE", "COMMENT", "CONVERT", "ROW_FORMAT", "ORDER", "ENABLE", "DISABLE", "FORCE"})
_COMPARE = frozenset({"=", "<", ">", "<=", ">=", "<>", "!=", "<=>"})
_COMPARE_WORDS = frozenset({"IN", "IS", "LIKE", "BETWEEN", "NOT", "REGEXP", "RLIKE"})
_AGGREGATES = frozenset({"COUNT", "SUM", "MIN", "MAX", "AVG"})
# Words that end a table's name or a clause, so none of them is an alias.
_CLAUSES = frozenset({"WHERE", "ORDER", "GROUP", "LIMIT", "HAVING", "FOR", "SET", "VALUES", "VALUE", "ON", "USE",
                      "FORCE", "IGNORE", "LOCK", "OFFSET", "PROCEDURE", "INTO", "PARTITION", "WINDOW", "RETURNING"})
# A bare word of these is a value or a part of the language, never a column.
_NOT_COLUMNS = frozenset({
    "NULL", "TRUE", "FALSE", "DEFAULT", "CURRENT_TIMESTAMP", "CURRENT_DATE", "CURRENT_TIME", "CURRENT_USER",
    "LOCALTIME", "LOCALTIMESTAMP", "UTC_TIMESTAMP", "UTC_DATE", "UTC_TIME", "SYSDATE", "NOT", "EXISTS", "CASE",
    "WHEN", "THEN", "ELSE", "END", "BINARY", "INTERVAL", "ALL", "ANY", "SOME", "MATCH", "ROW", "SQL_CALC_FOUND_ROWS",
    "AND", "OR", "XOR", "DIV", "MOD", "ASC", "DESC", "_ROWID", "ROWNUM",
}) | _CLAUSES | _COMPARE_WORDS


class Token(NamedTuple):
    kind: str      # quoted, string, param, number, word, op, other
    text: str
    upper: str     # of a word, in capitals; "" for everything else

    @property
    def is_name(self) -> bool:
        return self.kind in ("word", "quoted")


class Finding(NamedTuple):
    rule: str
    file: str
    line: int
    message: str


class Table:
    """What the resource's files say about one table."""

    def __init__(self, name: str):
        self.name = name
        self.columns: "dict[str, str]" = {}   # lower-case -> as written
        self.files: "list[str]" = []
        self.created = False
        self.certain = True

    def add(self, column: str) -> None:
        self.columns.setdefault(column.lower(), column)


_END = Token("other", "", "")


def tokens(sql: str) -> "list[Token]":
    out = []
    for m in _TOKEN.finditer(sql):
        kind = m.lastgroup
        if kind == "skip":
            continue
        text = m.group(kind)
        out.append(Token(kind, text, text.upper() if kind == "word" else ""))
    return out


def _split(toks: "list[Token]", separator: str) -> "list[list[Token]]":
    """The tokens between the separators that stand outside brackets."""
    parts: "list[list[Token]]" = [[]]
    depth = 0
    for t in toks:
        if t.kind == "other" and t.text in "()":
            depth += 1 if t.text == "(" else -1
        if t.kind == "other" and t.text == separator and depth <= 0:
            parts.append([])
        else:
            parts[-1].append(t)
    return parts


def _closing(toks: "list[Token]", start: int) -> Optional[int]:
    """Index of the bracket that closes the one at `start`."""
    depth = 0
    for i in range(start, len(toks)):
        if toks[i].kind == "other" and toks[i].text in "()":
            depth += 1 if toks[i].text == "(" else -1
            if depth == 0:
                return i
    return None


def _words(toks: "list[Token]", at: int, *words: str) -> bool:
    return [t.upper for t in toks[at:at + len(words)]] == list(words)


# ─── the tables ──────────────────────────────────────────────────────────────

class Schema:
    def __init__(self):
        self.tables: "dict[str, Table]" = {}
        self.anything = False   # a statement that may create or change any table

    def _table(self, name: str) -> Table:
        return self.tables.setdefault(name.lower(), Table(name))

    def read(self, sql: str, file: str) -> None:
        """Every CREATE, ALTER and RENAME TABLE in a text of SQL."""
        if not _DDL.search(sql):
            return
        for statement in _split(tokens(sql), ";"):
            self._statement(statement, file)

    def _statement(self, toks: "list[Token]", file: str) -> None:
        if _words(toks, 0, "RENAME", "TABLE"):
            for t in toks[2:]:
                if t.is_name and t.upper != "TO":
                    self._table(t.text).certain = False
            return
        at = 2 if _words(toks, 0, "CREATE", "TABLE") else 3 if _words(toks, 0, "CREATE", "TEMPORARY", "TABLE") else 0
        create = at > 0
        if not create:
            if not _words(toks, 0, "ALTER", "TABLE"):
                # One inside something else: a procedure, a string handed to PREPARE, a bracket too many.
                self.anything = self.anything or any(
                    _words(toks, i, "TABLE") and toks[i - 1].upper in ("CREATE", "ALTER", "RENAME", "TEMPORARY")
                    for i in range(1, len(toks))) or any(t.kind == "string" and _DDL.search(t.text) for t in toks)
                return
            at = 2
        for condition in (("IF", "NOT", "EXISTS"), ("IF", "EXISTS")):
            if _words(toks, at, *condition):
                at += len(condition)
        if at < len(toks) - 2 and toks[at + 1].text == "." and toks[at].is_name:
            at += 2   # database.table
        if at >= len(toks) or not toks[at].is_name:
            self.anything = True
            return
        table = self._table(toks[at].text)
        if file not in table.files:
            table.files.append(file)
        if create:
            self._create(table, toks, at + 1)
        else:
            for action in _split(toks[at + 1:], ","):
                self._alter(table, action)
                if _words(action, 0, "RENAME") and len(action) > 1 and action[-1].is_name \
                        and action[1].upper not in ("COLUMN", "INDEX", "KEY"):
                    self._table(action[-1].text).certain = False   # it has the other table's columns now

    @staticmethod
    def _create(table: Table, toks: "list[Token]", at: int) -> None:
        end = _closing(toks, at) if at < len(toks) and toks[at].text == "(" else None
        if end is None or any(t.upper in ("SELECT", "LIKE", "AS") for t in toks[end + 1:]):
            table.certain = False
            return
        table.created = True
        for definition in _split(toks[at + 1:end], ","):
            first = definition[0] if definition else _END
            if first.upper in _KEYS:
                continue
            if not first.is_name or first.upper == "LIKE" or len(definition) < 2:
                table.certain = False
            else:
                table.add(first.text)

    @staticmethod
    def _alter(table: Table, action: "list[Token]") -> None:
        """A column that is dropped or renamed stays known: the order the
        statements run in is not."""
        what = action[0].upper if action else ""
        rest = action[1:]
        if what in _HARMLESS:
            return
        if what == "ADD":
            if rest and rest[0].upper in _KEYS:
                return
            rest = rest[1:] if rest and rest[0].upper == "COLUMN" else rest
            if _words(rest, 0, "IF", "NOT", "EXISTS"):
                rest = rest[3:]
            if rest and rest[0].text == "(":
                end = _closing(rest, 0)
                columns = [d[0] for d in _split(rest[1:end], ",") if d] if end is not None else []
            else:
                columns = rest[:1]
        elif what == "CHANGE":
            rest = rest[1:] if rest and rest[0].upper == "COLUMN" else rest
            columns = rest[1:2]
        elif what == "RENAME" and rest and rest[0].upper == "COLUMN":
            columns = rest[3:4] if len(rest) > 2 and rest[2].upper == "TO" else []
        elif what == "RENAME" and rest and rest[0].upper in ("INDEX", "KEY"):
            return
        else:
            columns = []
        if not columns or not all(c.is_name for c in columns):
            table.certain = False
        for c in columns:
            if c.is_name:
                table.add(c.text)

    def certain(self, name: str) -> Optional[Table]:
        """The table, when the resource creates it and all its columns are known."""
        table = self.tables.get(name.lower())
        if self.anything or table is None or not table.created or not table.certain:
            return None
        return table


def created(text: str) -> "set[str]":
    """Lower-case names of the tables a file's text creates, in .sql or in
    strings of code; for tools/sync_framework_contracts.py."""
    return {m.group(1).lower() for m in re.finditer(
        r"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?[`'\"]?([A-Za-z_]\w*)[`'\"]?\s*\(", text, re.IGNORECASE)}


# ─── the queries ─────────────────────────────────────────────────────────────

class Query(NamedTuple):
    table: str
    columns: "list[str]"


def _operand(toks: "list[Token]", at: int, names: "set[str]") -> "Optional[tuple[str, int]]":
    """(column, index after it) for `column` or `table.column` at `at`, when
    the table is the query's own."""
    if at >= len(toks) or not toks[at].is_name:
        return None
    if at + 2 < len(toks) and toks[at + 1].text == "." and toks[at + 2].is_name:
        if toks[at].text.lower() not in names or (at + 3 < len(toks) and toks[at + 3].text in (".", "(")):
            return None
        return toks[at + 2].text, at + 3
    if toks[at].upper in _NOT_COLUMNS or (at + 1 < len(toks) and toks[at + 1].text in (".", "(")):
        return None
    return toks[at].text, at + 1


def _selected(items: "list[Token]", names: "set[str]") -> "tuple[list[str], set[str]]":
    """(the columns a SELECT names, the names it gives its results)."""
    columns: "list[str]" = []
    aliases: "set[str]" = set()
    for item in _split(items, ","):
        while item and item[0].upper in ("DISTINCT", "DISTINCTROW", "ALL", "SQL_CALC_FOUND_ROWS"):
            item = item[1:]
        if len(item) > 1 and item[-1].is_name and item[-2].text != "." and item[-1].upper not in _NOT_COLUMNS:
            aliases.add(item[-1].text.lower())
            item = item[:-2] if item[-2].upper == "AS" else item[:-1]
        elif len(item) > 2 and item[-2].upper == "AS":
            aliases.add(item[-1].text.strip("'\"").lower())
            item = item[:-2]
        if len(item) > 3 and item[0].upper in _AGGREGATES and item[1].text == "(" and item[-1].text == ")":
            item = item[2:-1]
            item = item[1:] if item[0].upper == "DISTINCT" else item
        found = _operand(item, 0, names)
        if found and found[1] == len(item):
            columns.append(found[0])
    return columns, aliases


def _compared(toks: "list[Token]", names: "set[str]") -> "list[str]":
    """Columns at the start of a comparison: after WHERE, AND, OR, NOT or an
    opening bracket of such, and before an operator."""
    columns = []
    opening = True
    for i, t in enumerate(toks):
        if opening:
            found = _operand(toks, i, names)
            if found and found[1] < len(toks) and (toks[found[1]].text in _COMPARE
                                                  or toks[found[1]].upper in _COMPARE_WORDS):
                columns.append(found[0])
        opening = t.upper in ("AND", "OR", "XOR", "NOT") or t.text in ("&&", "||") or (t.text == "(" and opening)
    return columns


def _assigned(toks: "list[Token]", names: "set[str]") -> "list[str]":
    """`a = …, t.b = …` -> a, b."""
    columns = []
    for part in _split(toks, ","):
        found = _operand(part, 0, names)
        if found and found[1] < len(part) and part[found[1]].text == "=":
            columns.append(found[0])
    return columns


def _ordered(toks: "list[Token]", names: "set[str]", aliases: "set[str]") -> "list[str]":
    columns = []
    for part in _split(toks, ","):
        found = _operand(part, 0, names)
        if found and (found[1] == len(part) or part[found[1]].upper in ("ASC", "DESC")) \
                and found[0].lower() not in aliases:
            columns.append(found[0])
    return columns


def _clauses(toks: "list[Token]") -> "dict[str, list[Token]]":
    """The tokens after WHERE, ORDER BY, GROUP BY, SET, … up to the next
    clause, for the ones outside brackets; under "" what stands before them."""
    out: "dict[str, list[Token]]" = {"": []}
    current = out[""]
    depth = 0
    for i, t in enumerate(toks):
        if t.kind == "other" and t.text in "()":
            depth += 1 if t.text == "(" else -1
        if depth == 0 and t.upper in _CLAUSES and not (i and toks[i - 1].text == "."):
            current = out.setdefault(t.upper, [])
        else:
            current.append(t)
    for name in ("ORDER", "GROUP"):
        if name in out:
            out[name] = out[name][1:]   # BY
    return out


def read_query(sql: str) -> Optional[Query]:
    """The one table a statement works on and the columns it surely names;
    None when it is anything this cannot resolve."""
    toks = tokens(sql)
    while toks and toks[-1].text == ";":
        toks.pop()
    kind = toks[0].upper if toks else ""
    if kind not in _DML or any(t.text == ";" for t in toks) or sum(t.upper == "SELECT" for t in toks) > (kind == "SELECT") \
            or any(t.upper in ("JOIN", "UNION", "STRAIGHT_JOIN", "INTERSECT", "EXCEPT") for t in toks):
        return None

    if kind == "SELECT" or kind == "DELETE":
        depth, start = 0, None
        for i, t in enumerate(toks):
            if t.kind == "other" and t.text in "()":
                depth += 1 if t.text == "(" else -1
            elif depth == 0 and t.upper == "FROM" and toks[i - 1].text != ".":
                start = i
                break
        if start is None or (kind == "DELETE" and start != 1):
            return None
        at = start + 1
    elif kind == "UPDATE":
        at = 1
    else:
        at = 1
        while at < len(toks) and toks[at].upper in ("IGNORE", "DELAYED", "LOW_PRIORITY", "HIGH_PRIORITY"):
            at += 1
        at += at < len(toks) and toks[at].upper == "INTO"
    while kind == "UPDATE" and at < len(toks) and toks[at].upper in ("IGNORE", "LOW_PRIORITY"):
        at += 1
    if at >= len(toks) or not toks[at].is_name or toks[at].upper in _NOT_COLUMNS:
        return None
    table = toks[at].text
    names = {table.lower()}
    rest = toks[at + 1:]
    if rest and rest[0].text in (".", ","):
        return None

    if kind in ("INSERT", "REPLACE"):
        columns: "list[str]" = []
        if rest and rest[0].text == "(":
            end = _closing(rest, 0)
            if end is None:
                return None
            for part in _split(rest[1:end], ","):
                found = _operand(part, 0, names)
                if found and found[1] == len(part):
                    columns.append(found[0])
            rest = rest[end + 1:]
        elif rest and rest[0].upper == "SET":
            columns += _assigned(_clauses(rest).get("SET", []), names)
        for i in range(len(rest)):
            if _words(rest, i, "ON", "DUPLICATE", "KEY", "UPDATE"):
                columns += _assigned(rest[i + 4:], names)
                break
        return Query(table, columns)

    if rest and (rest[0].upper == "AS" or (rest[0].is_name and rest[0].upper not in _CLAUSES)):
        alias = rest[1] if rest[0].upper == "AS" and len(rest) > 1 else rest[0]
        if not alias.is_name:
            return None
        names.add(alias.text.lower())
        rest = rest[2 if rest[0].upper == "AS" else 1:]
    clauses = _clauses(rest)
    if clauses[""]:
        return None   # a comma, a bracket, an alias too many: not one table
    columns, aliases = _selected(toks[1:start], names) if kind == "SELECT" else ([], set())
    if kind == "UPDATE":
        columns += _assigned(clauses.get("SET", []), names)
    columns += _compared(clauses.get("WHERE", []), names)
    for name in ("GROUP", "ORDER"):
        columns += _ordered(clauses.get(name, []), names, aliases)
    return Query(table, columns)


# ─── the resource ────────────────────────────────────────────────────────────

def literal(e) -> Optional[str]:
    """The text of a string, or of strings joined with `..`; None when a part
    is made at runtime."""
    parts: "list[str]" = []
    stack = [e]
    while stack:
        x = stack.pop()
        if x.kind == "Paren":
            stack.append(x.expr)
        elif x.kind == "BinOp" and x.op == "..":
            stack += [x.right, x.left]
        elif x.kind == "String":
            parts.append(x.value)
        else:
            return None
    return "".join(parts)


def _queries(e) -> "Iterator[tuple[str, int]]":
    """The literal queries in a call's first argument: the query itself or, for
    a transaction, those in its table."""
    text = literal(e)
    if text is not None:
        yield text, _first_line(e)
    elif e.kind == "Table":
        for field in e.fields:
            if field.value is not None and (not field.named or (field.key is not None and field.key.kind == "String"
                                                                and field.key.value == "query")):
                yield from _queries(field.value)


def _first_line(e) -> int:
    """Where a joined text starts: a BinOp's own line is its operator's."""
    while e.kind in ("BinOp", "Paren"):
        e = e.left if e.kind == "BinOp" else e.expr
    return e.line


def _read_strings(schema: Schema, f) -> None:
    """The CREATE and ALTER TABLE in a Lua file's strings. One that is put
    together at runtime may be about any table and any column."""
    inside: "set[int]" = set()    # strings that are part of a text already read, or of one nobody can read
    for n in walk(f.ast):
        if n.kind == "BinOp" and n.op == ".." and id(n) not in inside:
            text = literal(n)
            for part in walk(n):
                inside.add(id(part))
                if text is None and part.kind == "String" and _DDL.search(part.value):
                    schema.anything = True
            if text is not None:
                schema.read(text, f.name)
        elif is_call(n) and final_name(n) in ("format", "gsub", "rep"):
            for part in walk(n):
                if part.kind == "String" and _DDL.search(part.value):
                    inside.add(id(part))
                    schema.anything = True
        elif n.kind == "String" and id(n) not in inside:
            schema.read(n.value, f.name)


def read_schema(files: "Iterable[dict]", lua_files: "Iterable") -> Schema:
    schema = Schema()
    for f in files:
        name = f.get("name") or ""
        if name.lower().endswith(".sql"):
            schema.read(f.get("content") or "", name)
        elif name.lower().endswith((".js", ".ts")) and _DDL.search(f.get("content") or ""):
            schema.anything = True
    for f in lua_files:
        if f.ast is not None:
            if _DDL.search(f.content):
                _read_strings(schema, f)
        elif _DDL.search(f.content):
            schema.anything = True
    return schema


def judge(files: "Iterable[dict]", lua_files: "Iterable") -> "list[Finding]":
    """The rule over a resource: its files ({name, content}) for the SQL, its
    Lua files (.name, .content, .ast or None)."""
    lua_files = list(lua_files)
    schema = read_schema(files, lua_files)
    shared = net_events.contracts()["tables"]
    for name in shared:
        schema.tables.pop(name, None)
    if schema.anything or not any(t.created and t.certain for t in schema.tables.values()):
        return []
    findings: "list[Finding]" = []
    for f in lua_files:
        if f.ast is None or f.role == "client":
            continue
        for n in walk(f.ast):
            if not is_call(n) or not n.args or not _SQL_CALL.match(call_name(n) or ""):
                continue
            for text, line in _queries(n.args[0]):
                query = read_query(text)
                table = schema.certain(query.table) if query else None
                if table is None:
                    continue
                for column in dict.fromkeys(c for c in query.columns if c.lower() not in table.columns):
                    findings.append(_finding(f.name, line, column, table))
    return findings


def _finding(file: str, line: int, column: str, table: Table) -> Finding:
    has = list(table.columns.values())
    more = f" and {len(has) - MAX_LISTED_COLUMNS} more" if len(has) > MAX_LISTED_COLUMNS else ""
    return Finding(RULE, file, line, (
        f"The query names the column `{column[:80]}`, and `{table.name[:80]}` has none: {' and '.join(table.files[:3])} "
        f"gives it {', '.join(c[:40] for c in has[:MAX_LISTED_COLUMNS])}{more}. MySQL refuses the query, so the code "
        "after it does not run."))
