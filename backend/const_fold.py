"""Constant folding for the Script Checker's backdoor rules (2026-11-26).

A loader hides the names it needs so that a search of the code finds
nothing: `local c = string.char` and then `_G[c(108,111,97,100)]`, `_G[a .. b
.. c]` over three locals, `("daol"):reverse()`, a base64 literal handed to a
decoder, a table of numbers XOR-ed with one byte, in JavaScript an array of
escaped strings indexed by a constant. The owner's test resources showed the
checker catching only the forms written out in one place. This module folds
those forms back into the text they build, and says which known function a
name or a call stands for (`L(body)` is `load(body)` when `L` is
`_G[c(108,111,97,100)]`), for backdoor_scan's hidden-loader and remote-code
rules and for script_checker's SaveResourceFile rule.

What is folded, and nothing else:

  Lua         string literals and numbers; locals assigned once (declared with
              a value and never written again) and their aliases of string.char,
              string.reverse, load, loadstring, PerformHttpRequest, _G, _ENV,
              rawget; string.char of numbers; `..` of folded strings;
              :reverse() and string.reverse of one; _G[k], _ENV[k] and
              rawget(_G, k); a field of a table constructor; base64 passed to a
              function that is not one of these, or called as a method on;
              a table of numbers that one XOR key turns into an address or a
              loader's name, in a file that XORs.
  JavaScript  string literals with their escapes; consts (declared once, never
              assigned again, no parameter of that name anywhere); arrays of
              them indexed by a number; `+`; templates whose parts fold;
              [..].join(sep), .split(sep), .reverse(); atob and
              Buffer.from(s, 'base64' | 'hex').toString().

Pure and bounded: nothing is run. Every step has a cap — the length of a
literal that is folded or decoded, of a string built, the pieces a string is
built from, the entries of a table or array, the arguments of string.char and
the depth of one fold — and each result is kept, so a crafted file costs a
pass over its nodes and tokens plus a constant for each. Whatever is not known
is None, and None is never reported.
"""
from __future__ import annotations

import base64
import binascii
import re
from typing import Optional

from lua_ast import final_name

# ─── caps ────────────────────────────────────────────────────────────────────

MAX_LITERAL_CHARS = 4096   # a literal longer than this is not folded: a name or an address is short
MAX_FOLDED_CHARS = 4096    # nor is a string that grows longer than this
MAX_PARTS = 64             # pieces a folded string may be built from
MAX_TABLE_ITEMS = 2048     # fields of a table, entries of an array
MAX_CHAR_ARGS = 512        # numbers string.char is folded for
MAX_DEPTH = 24             # one fold: an alias of an alias of … , a call inside a call
MAX_DECODE_CHARS = 8192    # a base64 or hex literal longer than this is not decoded
MAX_ARGS = 64              # arguments of a call that are read
MIN_XOR_ITEMS = 4

# ─── what is reported ────────────────────────────────────────────────────────

HOW_CHAR = "built with string.char from numbers"
HOW_SPLIT = "split into pieces that are joined at runtime"
HOW_REVERSE = "written backwards and reversed at runtime"
HOW_ESCAPES = "written as escape codes"
HOW_BASE64 = "stored encoded (base64) and decoded at runtime"
HOW_HEX = "stored encoded (hex) and decoded at runtime"


def how_xor(key: int) -> str:
    return f"stored encoded (XOR {key}) and decoded at runtime"


WEB_ADDRESS = "a web address"
# What string.char, pieces and reversing may spell in Lua (backdoor_scan's own list).
LUA_NAMES = frozenset({"PerformHttpRequest", "load", "loadstring"})
# What a decoded literal or an XOR table may be, in either language.
DECODED_NAMES = frozenset({"load", "loadstring", "PerformHttpRequest", "eval", "Function", "require"})
JS_NAMES = frozenset({"eval", "Function", "require"})
# Node's own modules that a loader reaches for: a require of one of these whose
# name is hidden is reported; any other module (./config) is not.
NODE_MODULES = frozenset({"child_process", "fs", "fs/promises", "net", "http", "https", "http2", "vm", "os",
                          "dgram", "worker_threads", "cluster", "process", "module", "tls", "dns", "inspector", "v8"})

_WEB_ADDRESS_RE = re.compile(r"https?://[^\s/]", re.IGNORECASE)
_BASE64_RE = re.compile(r"[A-Za-z0-9+/]{6,}={0,2}")
_HEX_RE = re.compile(r"(?:[0-9A-Fa-f]{2}){3,}")


def is_web_address(text: str) -> bool:
    return _WEB_ADDRESS_RE.match(text) is not None and text.isascii() and text.isprintable()


class Str:
    """A string the code builds: its text, and the pieces it was built from as
    (text, how) — how is None for text written plainly in one literal, else
    how that piece was hidden (HOW_*)."""
    __slots__ = ("text", "parts")

    def __init__(self, text: str, parts: "tuple[tuple[str, Optional[str]], ...]"):
        self.text = text
        self.parts = parts


def _plain(text: str) -> Str:
    return Str(text, ((text, None),))


def _hidden_piece(text: str, how: str) -> Str:
    return Str(text, ((text, how),))


class Num:
    __slots__ = ("value",)

    def __init__(self, value: int):
        self.value = value


class Ref:
    """A known global: a function (load, string.char, …) or a table (_G,
    string, globalThis, Buffer, …)."""
    __slots__ = ("name",)

    def __init__(self, name: str):
        self.name = name


def describe(value, names: "frozenset[str]") -> "Optional[tuple[str, str]]":
    """(what, how) when `value` is one of `names` or a web address and a
    search of the code would not find it, else None. A name is found when one
    piece written plainly holds it whole. An address is found when it starts
    in a plain piece: working code builds addresses from plain parts
    ('https' .. '://' .. host), so only one whose start was encoded,
    reversed or built from char codes counts."""
    if not isinstance(value, Str):
        return None
    text = value.text
    pieces = [p for p in value.parts if p[0]]
    if not pieces:
        return None
    if text in names:
        if any(how is None and part == text for part, how in pieces):
            return None
        if len(pieces) > 1:
            return text, HOW_SPLIT
        return (text, pieces[0][1]) if pieces[0][1] else None
    if is_web_address(text):
        how = pieces[0][1]
        return (WEB_ADDRESS, how) if how else None
    return None


def decode(text: str, how: str, seen: "dict[tuple[str, str], Optional[str]]") -> Optional[str]:
    """The text a base64 or hex literal holds, when it decodes to printable
    UTF-8; else None. `seen` is the file's own record of what it decoded, so a
    literal read from many places is decoded once (and nothing of one check is
    kept for the next)."""
    key = (how, text)
    if key in seen:
        return seen[key]
    plain = None
    if len(text) <= MAX_DECODE_CHARS:
        try:
            if how == HOW_BASE64 and _BASE64_RE.fullmatch(text) and len(text) % 4 != 1:
                plain = base64.b64decode(text + "=" * (-len(text) % 4), validate=True).decode("utf-8")
            elif how == HOW_HEX and _HEX_RE.fullmatch(text):
                plain = binascii.unhexlify(text).decode("utf-8")
        except (ValueError, UnicodeError, binascii.Error):
            plain = None
        if plain is not None and not plain.isprintable():
            plain = None
    seen[key] = plain
    return plain


def _number(text: str) -> Optional[int]:
    """An integer literal's value (Lua or JavaScript); None for anything else."""
    text = text.replace("_", "")
    try:
        if text[:2].lower() == "0x":
            return int(text, 16) if not any(c in text for c in ".pP") else None
        if any(c in text for c in ".eE"):
            value = float(text)
            return int(value) if value.is_integer() and abs(value) < 2 ** 53 else None
        return int(text)
    except (ValueError, OverflowError):
        return None


def _xor_text(codes: "list[int]") -> "Optional[tuple[str, int]]":
    """(text, key) when one key in 1..255 turns `codes` into a web address or
    a loader's name. The key is read off the first number against what the
    text would start with, so each table costs one pass, not 255."""
    first = codes[0]
    for start in "hH":
        key = first ^ ord(start)
        if 1 <= key <= 255 and all(32 <= c ^ key < 127 for c in codes[:12]):
            text = "".join(chr(c ^ key) for c in codes)
            if is_web_address(text):
                return text, key
    for name in sorted(DECODED_NAMES):
        if len(name) == len(codes):
            key = first ^ ord(name[0])
            if 1 <= key <= 255 and all(c ^ key == ord(ch) for c, ch in zip(codes, name)):
                return name, key
    return None


# ─── Lua ─────────────────────────────────────────────────────────────────────

_LUA_TABLES = frozenset({"_G", "_ENV", "string"})
_LUA_FUNCTIONS = frozenset({"load", "loadstring", "PerformHttpRequest", "PerformHttpRequestAwait", "rawget",
                            "GetCurrentResourceName", "SaveResourceFile"})
_LUA_GLOBALS = _LUA_TABLES | _LUA_FUNCTIONS
_STRING_MEMBERS = {"char": "string.char", "reverse": "string.reverse"}
# The string library's own methods: the text they are called on is not decoded.
_STRING_METHODS = frozenset({"byte", "find", "format", "gmatch", "gsub", "len", "lower", "match", "rep", "sub",
                             "upper", "pack", "unpack", "packsize", "reverse"})


class Binding:
    """A local: the expression it was declared with (None: a parameter, a loop
    variable, a local function, or no value), whether anything writes it
    again, and whether anything writes into it as a table."""
    __slots__ = ("init", "mutated", "fields_mutated")

    def __init__(self, init=None):
        self.init = init
        self.mutated = False
        self.fields_mutated = False


_LEAVES = frozenset({"String", "Number", "Nil", "True", "False", "Vararg", "Hash"})


class _Seen:
    """What the scope pass noticed on its way, so that no second walk is
    needed: the calls, methods and indexes in source order, the tables that
    are the size of an encoded address, and whether anything XORs."""
    __slots__ = ("nodes", "tables", "xors")

    def __init__(self):
        self.nodes: list = []
        self.tables: list = []
        self.xors = False


def _resolve(chunk, seen: "Optional[_Seen]" = None) -> "tuple[dict[int, Optional[Binding]], dict[str, int]]":
    """({id(Name node): its Binding, or None for a global}, {global name: how
    many times the chunk assigns it}), with Lua's scoping: a local is seen
    after its statement, a local function inside its own body, a repeat's
    locals by its until. Iterative: deeply nested code takes no Python stack."""
    refs: "dict[int, Optional[Binding]]" = {}
    assigned: "dict[str, int]" = {}
    scopes: "list[dict[str, Binding]]" = [{}]
    seen = seen if seen is not None else _Seen()
    nodes, tables = seen.nodes, seen.tables

    def lookup(name: str) -> Optional[Binding]:
        for scope in reversed(scopes):
            if name in scope:
                return scope[name]
        return None

    stack: list = [("stmts", chunk.body)]
    while stack:
        item = stack.pop()
        op = item[0]
        if op == "expr":
            e = item[1]
            if e is None or e.kind in _LEAVES:
                continue
            k = e.kind
            if k == "Name":
                refs[id(e)] = lookup(e.name)
            elif k == "Index":
                nodes.append(e)
                stack.append(("expr", e.key))
                stack.append(("expr", e.obj))
            elif k == "Call" or k == "Method":
                nodes.append(e)
                if final_name(e) in ("bxor", "BXOR"):
                    seen.xors = True
                stack.extend(("expr", a) for a in reversed(e.args))
                stack.append(("expr", e.func if k == "Call" else e.obj))
            elif k == "BinOp":
                if e.op == "~":
                    seen.xors = True
                stack.append(("expr", e.right))
                stack.append(("expr", e.left))
            elif k == "UnOp":
                stack.append(("expr", e.operand))
            elif k == "Paren":
                stack.append(("expr", e.expr))
            elif k == "Table":
                if MIN_XOR_ITEMS <= len(e.fields) <= MAX_TABLE_ITEMS:
                    tables.append(e)
                for f in reversed(e.fields):
                    if f.value.kind not in _LEAVES:
                        stack.append(("expr", f.value))
                    if f.key is not None and f.key.kind not in _LEAVES:
                        stack.append(("expr", f.key))
            elif k == "Function":
                stack += [("pop",), ("stmts", e.body), ("names", e.params), ("push",)]
        elif op == "stmts":
            stack.extend(("stmt", s) for s in reversed(item[1]))
        elif op == "stmt":
            s = item[1]
            k = s.kind
            if k == "Local":
                stack.append(("local", s))
                stack.extend(("expr", v) for v in reversed(s.values))
            elif k == "LocalFunction":
                stack += [("expr", s.func), ("names", [s.name])]
            elif k == "FunctionDecl":
                stack += [("expr", s.func), ("targets", [s.target])]
            elif k == "Assign":
                stack.append(("targets", s.targets))
                stack.extend(("expr", v) for v in reversed(s.values))
            elif k == "CompoundAssign":
                stack += [("targets", [s.target]), ("expr", s.value)]
            elif k == "CallStat":
                stack.append(("expr", s.call))
            elif k == "Return":
                stack.extend(("expr", v) for v in reversed(s.values))
            elif k == "Do":
                stack += [("pop",), ("stmts", s.body), ("push",)]
            elif k == "While":
                stack += [("pop",), ("stmts", s.body), ("push",), ("expr", s.cond)]
            elif k == "Repeat":
                stack += [("pop",), ("expr", s.cond), ("stmts", s.body), ("push",)]
            elif k == "If":
                if s.orelse is not None:
                    stack += [("pop",), ("stmts", s.orelse), ("push",)]
                for cond, block in reversed(s.clauses):
                    stack += [("pop",), ("stmts", block), ("push",), ("expr", cond)]
            elif k == "Fornum":
                stack += [("pop",), ("stmts", s.body), ("names", [s.var]), ("push",),
                          ("expr", s.step), ("expr", s.stop), ("expr", s.start)]
            elif k == "Forin":
                stack += [("pop",), ("stmts", s.body), ("names", s.names), ("push",)]
                stack.extend(("expr", e) for e in reversed(s.exprs))
        elif op == "push":
            scopes.append({})
        elif op == "pop":
            scopes.pop()
        elif op == "names":
            for name in item[1]:
                scopes[-1][name] = Binding()
        elif op == "local":
            s = item[1]
            for i, name in enumerate(s.names):
                init = s.values[i] if not s.unpack and i < len(s.values) else None
                scopes[-1][name] = Binding(init)
        elif op == "targets":
            for t in item[1]:
                if t.kind == "Name":
                    b = lookup(t.name)
                    refs[id(t)] = b
                    if b is not None:
                        b.mutated = True
                    else:
                        assigned[t.name] = assigned.get(t.name, 0) + 1
                else:
                    if t.kind == "Index" and t.obj.kind == "Name":
                        b = lookup(t.obj.name)
                        if b is not None:
                            b.fields_mutated = True
                    stack.append(("expr", t))
    return refs, assigned


class _Tab:
    """A table constructor's fields: named ones by key, the rest in order."""
    __slots__ = ("named", "items")

    def __init__(self, node):
        self.named: "dict[str, object]" = {}
        self.items: "list[object]" = []
        for f in node.fields:
            if not f.named:
                self.items.append(f.value)
            elif f.key.kind == "String":
                self.named[f.key.value] = f.value


class LuaConstants:
    """What a parsed Lua file's expressions are known to be. The scopes are
    resolved when it is made; values are folded when asked for, each once."""

    def __init__(self, ast):
        self.ast = ast
        self._seen = _Seen()
        self._refs, self._assigned = _resolve(ast, self._seen) if ast is not None else ({}, {})
        self._memo: "dict[int, object]" = {}
        self._cut = False
        self._events: "list[tuple[int, str, str]]" = []
        self._reported: "set[int]" = set()
        self._decoded: "dict[tuple[str, str], Optional[str]]" = {}
        self._scanned = False

    # -- queries
    def binding(self, name_node) -> Optional[Binding]:
        """The local a Name node reads or writes; None for a global."""
        return self._refs.get(id(name_node))

    def value(self, node):
        """Str, Num, Ref, a table, or None (not known)."""
        return self._value(node, 0)

    def callee(self, call) -> Optional[str]:
        """The known global a call reaches ('load', 'PerformHttpRequest', …)."""
        target = self.value(call.func) if call.kind == "Call" else None
        return target.name if isinstance(target, Ref) else None

    def hidden(self) -> "list[tuple[int, str, str]]":
        """(line, what, how) for every loader's name and web address the file
        spells so that a search does not find it, on the line of the call,
        index or table that spells it (escape codes are backdoor_scan's)."""
        if not self._scanned and self.ast is not None:
            self._scanned = True
            for n in self._seen.nodes:
                self.value(n)
            if self._seen.xors:          # numbers XOR-ed into an address: only where something XORs
                for t in self._seen.tables:
                    self._xor_table(t)
        return self._events

    def spells(self, name: str) -> bool:
        """Whether the file hides `name` (hidden() lists it): a call of it may
        not name it anywhere."""
        return any(what == name for _, what, _ in self.hidden())

    # -- folding
    def _value(self, node, depth: int):
        if node is None:
            return None
        key = id(node)
        if key in self._memo:
            return self._memo[key]
        if depth > MAX_DEPTH:
            self._cut = True
            return None
        outer, self._cut = self._cut, False
        v = self._fold(node, depth)
        if not self._cut:
            self._memo[key] = v
        self._cut = self._cut or outer
        return v

    def _fold(self, node, depth: int):
        k = node.kind
        if k == "String":
            return _plain(node.value) if len(node.value) <= MAX_LITERAL_CHARS else None
        if k == "Number":
            v = _number(node.value)
            return Num(v) if v is not None else None
        if k == "Paren":
            return self._value(node.expr, depth + 1)
        if k == "Name":
            b = self._refs.get(id(node))
            if b is None:
                if node.name in _LUA_GLOBALS and not self._assigned.get(node.name):
                    return Ref(node.name)
                return None
            if b.mutated or b.init is None:
                return None
            v = self._value(b.init, depth + 1)
            return None if b.fields_mutated and isinstance(v, _Tab) else v
        if k == "Index":
            return self._index(node, depth)
        if k == "Call":
            return self._call(node, depth)
        if k == "Method":
            return self._method(node, depth)
        if k == "BinOp" and node.op == "..":
            return self._concat(node, depth)
        if k == "Table":
            return _Tab(node) if len(node.fields) <= MAX_TABLE_ITEMS else None
        return None

    def _global(self, node, key, depth: int):
        """_G[key], _ENV[key], rawget(_G, key): the global it names, reported
        when the name is hidden."""
        if not isinstance(key, Str) or key.text not in _LUA_GLOBALS:
            return None
        self._note(node.line, key, LUA_NAMES)
        return Ref(key.text)

    def _index(self, node, depth: int):
        obj = self._value(node.obj, depth + 1)
        if obj is None:
            return None
        key = self._value(node.key, depth + 1)
        if isinstance(obj, Ref):
            if obj.name in ("_G", "_ENV"):
                return self._global(node, key, depth)
            if obj.name == "string" and isinstance(key, Str) and key.text in _STRING_MEMBERS:
                return Ref(_STRING_MEMBERS[key.text])
            return None
        if isinstance(obj, _Tab):
            if isinstance(key, Str):
                return self._value(obj.named.get(key.text), depth + 1)
            if isinstance(key, Num) and 1 <= key.value <= len(obj.items):
                return self._value(obj.items[key.value - 1], depth + 1)
        return None

    def _call(self, node, depth: int):
        callee = self._value(node.func, depth + 1)
        name = callee.name if isinstance(callee, Ref) else None
        if name == "string.char":
            if not node.args or len(node.args) > MAX_CHAR_ARGS:
                return None
            codes = []
            for a in node.args:
                v = self._value(a, depth + 1)
                if not isinstance(v, Num) or not 0 <= v.value <= 255:
                    return None
                codes.append(v.value)
            return self._made(node.line, _hidden_piece("".join(map(chr, codes)), HOW_CHAR), LUA_NAMES)
        if name == "string.reverse":
            return self._reversed(node.line, self._value(node.args[0], depth + 1) if node.args else None)
        if name == "rawget":
            if len(node.args) < 2:
                return None
            table = self._value(node.args[0], depth + 1)
            if isinstance(table, Ref) and table.name in ("_G", "_ENV"):
                return self._global(node, self._value(node.args[1], depth + 1), depth)
            return None
        if name is None:
            return self._decoder(node.line, node.args, depth)
        return None

    def _method(self, node, depth: int):
        if node.name == "reverse" and not node.args:
            return self._reversed(node.line, self._value(node.obj, depth + 1))
        if node.name in _STRING_METHODS:
            return None
        return self._decoder(node.line, [node.obj, *node.args], depth)

    def _decoder(self, line: int, args, depth: int):
        """A function this file does not know, handed base64: the text it
        decodes to, when that is a loader's name or an address (it is then
        reported, and the call stands for that text)."""
        for a in list(args)[:MAX_ARGS]:
            v = self._value(a, depth + 1)
            if isinstance(v, Str):
                plain = decode(v.text, HOW_BASE64, self._decoded)
                if plain is not None:
                    s = _hidden_piece(plain, HOW_BASE64)
                    if describe(s, DECODED_NAMES):
                        return self._made(line, s, DECODED_NAMES)
        return None

    def _reversed(self, line: int, v):
        if not isinstance(v, Str):
            return None
        return self._made(line, _hidden_piece(v.text[::-1], HOW_REVERSE), LUA_NAMES)

    def _concat(self, node, depth: int):
        # a .. (b .. (c .. d)): `..` is right-associative, read here without recursion
        operands, n = [], node
        while n.kind == "BinOp" and n.op == ".." and len(operands) <= MAX_PARTS:
            operands.append(n.left)
            n = n.right
        operands.append(n)
        if len(operands) > MAX_PARTS:
            return None
        parts: "list[tuple[str, Optional[str]]]" = []
        size = 0
        for o in operands:
            v = self._value(o, depth + 1)
            if isinstance(v, Num):
                v = _plain(str(v.value))
            if not isinstance(v, Str):
                return None
            size += len(v.text)
            parts.extend(v.parts)
            if size > MAX_FOLDED_CHARS or len(parts) > MAX_PARTS:
                return None
        return Str("".join(p[0] for p in parts), tuple(parts))

    def _made(self, line: int, s: Str, names) -> Str:
        """A string the file builds by hiding it: reported where it is built."""
        self._note(line, s, names)
        return s

    def _note(self, line: int, s: Str, names) -> None:
        if id(s) in self._reported:
            return
        d = describe(s, names)
        if d:
            self._reported.add(id(s))
            self._events.append((line, d[0], d[1]))

    def _xor_table(self, node) -> None:
        codes = []
        for f in node.fields:
            if f.named or f.value.kind != "Number":
                return
            v = _number(f.value.value)
            if v is None or not 0 <= v <= 255:
                return
            codes.append(v)
        found = _xor_text(codes)
        if found:
            text, key = found
            what = text if text in DECODED_NAMES else WEB_ADDRESS
            self._events.append((node.line, what, how_xor(key)))


# ─── JavaScript ──────────────────────────────────────────────────────────────

_JS_ESCAPE = re.compile(r"\\(?:x([0-9A-Fa-f]{2})|u\{([0-9A-Fa-f]{1,6})\}|u([0-9A-Fa-f]{4})|([0-7]{1,3})|(.))", re.DOTALL)
_JS_SIMPLE_ESCAPES = {"n": "\n", "t": "\t", "r": "\r", "b": "\b", "f": "\f", "v": "\v", "0": "\0"}


def js_cook(body: str) -> str:
    """The value of a JavaScript string literal's body (no quotes)."""
    if "\\" not in body:
        return body

    def one(m: "re.Match") -> str:
        hexa, brace, uni, octal, other = m.groups()
        try:
            if hexa or uni:
                return chr(int(hexa or uni, 16))
            if brace:
                return chr(int(brace, 16))
            if octal:
                return chr(int(octal, 8))
        except (ValueError, OverflowError):
            return ""
        return _JS_SIMPLE_ESCAPES.get(other, other)
    return _JS_ESCAPE.sub(one, body)


# One expression for every token, tried at each position: a token costs one
# match. A string that does not close runs to the end of its line (its quote
# group's last character is then not the quote); a template, a block comment
# and the } that closes a ${ are read by js_tokens itself.
_JS_TOKEN = re.compile(
    r"(?P<nl>\n)"
    r"|(?P<ws>[ \t\r\f\v\u00a0\ufeff\u2028\u2029]+)"
    r"|(?P<lc>//[^\n]*)"
    r"|(?P<bc>/\*)"
    r"|(?P<str>'(?:\\[\s\S]|[^'\\\n])*'?|\"(?:\\[\s\S]|[^\"\\\n])*\"?)"
    r"|(?P<tpl>[`}])"
    r"|(?P<num>0[xX][0-9a-fA-F_]+n?|0[bBoO][0-7_]+n?|(?:[0-9][0-9_]*(?:\.[0-9_]*)?|\.[0-9][0-9_]*)(?:[eE][+-]?[0-9]+)?n?)"
    r"|(?P<name>[A-Za-z_$\u0080-\uffff][0-9A-Za-z_$\u0080-\uffff]*)"
    r"|(?P<punct>>>>=|\.\.\.|===|!==|\*\*=|<<=|>>=|>>>|&&=|\|\|=|\?\?=|=>|==|!=|<=|>=|&&|\|\||\?\?"
    r"|\?\.(?![0-9])|\+\+|--|\+=|-=|\*=|/=|%=|&=|\|=|\^=|\*\*|<<|>>|[\s\S])")
_JS_TEMPLATE_BODY = re.compile(r"(?:\\[\s\S]|[^`\\$]|\$(?!\{))*")


class Tok:
    """A JavaScript token. kind: name, num, str, tpl (a template's text between
    its substitutions: part full, head, mid or tail), punct, eof. `value` is a
    string's or template piece's text with its escapes read; `escaped` says
    whether it had any."""
    __slots__ = ("kind", "text", "value", "line", "escaped", "part")

    def __init__(self, kind, text, line, value=None, escaped=False, part=None):
        self.kind = kind
        self.text = text
        self.line = line
        self.value = value
        self.escaped = escaped
        self.part = part


def js_tokens(src: str) -> "list[Tok]":
    """The tokens of a JavaScript source, comments left out. One pass. A
    regular expression is not told from division (the checker's other
    JavaScript readers do not either); a quote that does not close runs to the
    end of its line, a comment or template that does not close to the end of
    the file."""
    toks: "list[Tok]" = []
    i, n, line = 0, len(src), 1
    depth = 0                       # open { brackets, to find the } that closes a ${
    holes: "list[int]" = []         # the depth at each open ${
    match = _JS_TOKEN.match
    while i < n:
        m = match(src, i)
        kind = m.lastgroup
        if kind == "nl":
            line += 1
            i += 1
            continue
        if kind == "ws" or kind == "lc":
            i = m.end()
            continue
        if kind == "bc":
            end = src.find("*/", i + 2)
            end = n if end == -1 else end + 2
            line += src.count("\n", i, end)
            i = end
            continue
        if kind == "str":
            text = m.group()
            closed = len(text) > 1 and text[-1] == text[0] and not _ends_in_escape(text)
            raw = text[1:-1] if closed else text[1:]
            toks.append(Tok("str", raw, line, js_cook(raw), "\\" in raw))
            line += raw.count("\n")
            i = m.end()
            continue
        c = src[i]
        if kind == "tpl" and (c == "`" or (holes and depth == holes[-1] + 1)):
            opening = c == "`"
            if not opening:
                holes.pop()
                depth -= 1
            end = _JS_TEMPLATE_BODY.match(src, i + 1).end()
            raw = src[i + 1:end]
            if end < n and src[end] == "$":
                part = "head" if opening else "mid"
                holes.append(depth)
                depth += 1
                nxt = end + 2
            else:
                part = "full" if opening else "tail"
                nxt = min(end + 1, n)
            toks.append(Tok("tpl", raw, line, js_cook(raw), "\\" in raw, part))
            line += raw.count("\n")
            i = nxt
            continue
        p = m.group()
        if kind == "num" or kind == "name":
            toks.append(Tok(kind, p, line))
        else:                       # punctuation, and a } that closes no ${
            if p == "{":
                depth += 1
            elif p == "}":
                depth = max(0, depth - 1)
            toks.append(Tok("punct", p, line))
        i = m.end()
    toks.append(Tok("eof", "", line))
    return toks


def _ends_in_escape(text: str) -> bool:
    """Whether the last character of a quoted run is escaped (`'abc\\'`)."""
    body = text[1:-1]
    return (len(body) - len(body.rstrip("\\"))) % 2 == 1


class Arr:
    __slots__ = ("items", "how")

    def __init__(self, items, how=None):
        self.items = items
        self.how = how


class Buf:
    """What Buffer.from made: its text and how it was decoded."""
    __slots__ = ("text", "how")

    def __init__(self, text, how):
        self.text = text
        self.how = how


class Member:
    """A method picked off a known value (an array's join, a buffer's toString)."""
    __slots__ = ("obj", "name")

    def __init__(self, obj, name):
        self.obj = obj
        self.name = name


JS_HOLDERS = frozenset({"globalThis", "global", "window", "self", "this"})
_JS_GLOBALS = JS_HOLDERS | {"Buffer", "atob", "require"}
_JS_DECLARE = frozenset({"const", "let", "var"})
_JS_ASSIGN = frozenset({"=", "+=", "-=", "*=", "/=", "%=", "**=", "<<=", ">>=", ">>>=", "&=", "|=", "^=",
                        "&&=", "||=", "??="})
_JS_KEYWORDS = frozenset(
    "await break case catch class const continue debugger default delete do else export extends false finally for "
    "function if import in instanceof let new null of return static super switch this throw true try typeof "
    "undefined var void while with yield async get set".split())
# A line break ends a statement unless the token before it, or after it, carries the expression on.
_JS_CONTINUES = frozenset({"+", "-", "*", "/", "%", "**", "=", ",", "(", "[", "{", ".", "?.", "?", ":", "&&", "||",
                           "??", "=>", "==", "===", "!=", "!==", "<", ">", "<=", ">=", "&", "|", "^", "<<", ">>",
                           ">>>", "!", "~"} | _JS_ASSIGN)
_JS_FOLD_HINT = re.compile(r"(?:globalThis|global|window|self|this)\s*\[|\brequire\s*\(|\batob\s*\(|\bBuffer\s*\.\s*from\s*\(")


class JsConstants:
    """What a JavaScript source's expressions are known to be, read at the
    places a hidden loader shows itself: a global called through a computed
    name (globalThis[k](…)), require(…), atob(…) and Buffer.from(…)."""

    def __init__(self, src: str):
        self.toks = js_tokens(src) if _JS_FOLD_HINT.search(src) else [Tok("eof", "", 1)]
        self._match: "dict[int, int]" = {}
        self._rmatch: "dict[int, int]" = {}
        self._brackets()
        self._inits: "dict[str, int]" = {}
        self.declared: "set[str]" = set()
        self._bindings()
        self._memo: "dict[int, tuple]" = {}
        self._consts: "dict[str, object]" = {}
        self._cut = False
        self._events: "list[tuple]" = []
        self._reported: "set[int]" = set()
        self._decoded: "dict[tuple[str, str], Optional[str]]" = {}
        # in the order they are declared: a const built from earlier ones is folded
        # from theirs, so a long chain of them costs no deeper a fold than one
        for name, _ in sorted(self._inits.items(), key=lambda kv: kv[1]):
            self.const(name)

    # -- structure
    def _brackets(self) -> None:
        stack: "list[int]" = []
        for i, t in enumerate(self.toks):
            if (t.kind == "punct" and t.text in ("(", "[", "{")) or (t.kind == "tpl" and t.part == "head"):
                stack.append(i)
            elif t.kind == "punct" and t.text in (")", "]", "}"):
                if stack and self.toks[stack[-1]].kind == "punct":
                    j = stack.pop()
                    self._match[j], self._rmatch[i] = i, j
            elif t.kind == "tpl" and t.part == "tail":
                if stack and self.toks[stack[-1]].kind == "tpl":
                    j = stack.pop()
                    self._match[j], self._rmatch[i] = i, j

    def _is(self, i: int, *texts: str) -> bool:
        t = self.toks[i] if i < len(self.toks) else self.toks[-1]
        return t.kind == "punct" and t.text in texts

    def _skip(self, k: int) -> int:
        """The index of the ',' ';' or closing bracket that ends the expression
        at k, over balanced brackets, or of the token a line break ends it at."""
        toks = self.toks
        last = len(toks) - 1
        while k < last:
            t = toks[k]
            if t.kind == "punct" and t.text in (",", ";", ")", "]", "}"):
                return k
            if (t.kind == "punct" and t.text in ("(", "[", "{")) or (t.kind == "tpl" and t.part == "head"):
                end = self._match.get(k)
                if end is None:
                    return last
                k = end + 1
            else:
                k += 1
            if k < last and self._breaks(k):
                return k
        return last

    def _breaks(self, k: int) -> bool:
        """Whether a line break before token k ends the statement."""
        prev, t = self.toks[k - 1], self.toks[k]
        if t.line == prev.line:
            return False
        carries = lambda x: x.kind == "punct" and x.text in _JS_CONTINUES  # noqa: E731
        return not carries(prev) and not carries(t) and not (t.kind == "tpl" and t.part != "full")

    def _bindings(self) -> None:
        """Every name the source declares, and the consts: declared once, with a
        value, never assigned again, and no parameter, function or class of the
        same name anywhere (a name used in two scopes is never folded)."""
        toks = self.toks
        count: "dict[str, int]" = {}
        other: "set[str]" = set()
        written: "set[str]" = set()
        at_declaration: "set[int]" = set()

        def names_in(lo: int, hi: int, into: "set[str]") -> None:
            into.update(t.text for t in toks[lo:hi] if t.kind == "name" and t.text not in _JS_KEYWORDS)

        for i, t in enumerate(toks):
            prev = toks[i - 1] if i else None
            after_dot = prev is not None and prev.kind == "punct" and prev.text in (".", "?.")
            if t.kind == "name" and t.text in _JS_DECLARE and not after_dot:
                j = i + 1
                while j < len(toks) - 1:
                    d = toks[j]
                    if d.kind == "name" and d.text not in _JS_KEYWORDS:
                        at_declaration.add(j)
                        count[d.text] = count.get(d.text, 0) + 1
                        if self._is(j + 1, "="):
                            self._inits[d.text] = j + 2
                            end = self._skip(j + 2)
                        else:
                            other.add(d.text)
                            end = j + 1
                    elif self._is(j, "{", "[") and j in self._match:
                        names_in(j, self._match[j], other)
                        end = self._skip(self._match[j] + 1)
                    else:
                        break
                    if not self._is(end, ","):
                        break
                    j = end + 1
            elif t.kind == "name" and t.text in ("function", "class") and not after_dot:
                j = i + 1
                if self._is(j, "*"):
                    j += 1
                if toks[j].kind == "name":
                    other.add(toks[j].text)
                    j += 1
                if self._is(j, "(") and j in self._match:
                    names_in(j, self._match[j], other)
            elif t.kind == "name" and t.text == "catch" and self._is(i + 1, "(") and i + 1 in self._match:
                names_in(i + 1, self._match[i + 1], other)
            elif t.kind == "punct" and t.text == "=>" and prev is not None:
                if prev.kind == "name":
                    other.add(prev.text)
                elif self._is(i - 1, ")") and i - 1 in self._rmatch:
                    names_in(self._rmatch[i - 1], i - 1, other)
            elif (t.kind == "punct" and t.text == "(" and prev is not None and prev.kind == "name"
                  and prev.text not in _JS_KEYWORDS and i in self._match and self._is(self._match[i] + 1, "{")):
                names_in(i, self._match[i], other)      # a method: name(params) { … }
            elif t.kind == "punct" and t.text in _JS_ASSIGN and prev is not None:
                if prev.kind == "name" and not after_dot_at(toks, i - 1) and i - 1 not in at_declaration:
                    written.add(prev.text)
                elif self._is(i - 1, "]", "}") and i - 1 in self._rmatch:
                    names_in(self._rmatch[i - 1], i - 1, written)     # [a, b] = …, ({ a } = …)
            elif t.kind == "punct" and t.text in ("++", "--"):
                for x in (prev, toks[i + 1]):
                    if x is not None and x.kind == "name":
                        written.add(x.text)
        self.declared = set(count) | other
        self._inits = {name: at for name, at in self._inits.items()
                       if count.get(name) == 1 and name not in other and name not in written}

    # -- folding
    def const(self, name: str, depth: int = 0):
        """A const's value, or None. A value folded past MAX_DEPTH is not kept."""
        if name in self._consts:
            return self._consts[name]
        at = self._inits.get(name)
        if at is None:
            return None
        if depth > MAX_DEPTH:
            self._cut = True
            return None
        self._consts[name] = None          # while it is folded: a const that reads itself is not known
        outer, self._cut = self._cut, False
        v, end = self.expr(at, depth + 1)
        if not (self._is(end, ",", ";", ")", "]", "}") or self.toks[end].kind == "eof" or self._breaks(end)):
            v = None
        if self._cut:
            del self._consts[name]
        else:
            self._consts[name] = v
        self._cut = self._cut or outer
        return v

    def expr(self, i: int, depth: int = 0):
        """(value, index after it) for the expression at token i, as far as
        `+` joins it: anything of lower precedence (?:, ||, comparisons) ends
        it, and the caller checks that what follows is what it expects."""
        hit = self._memo.get(i)
        if hit is not None:
            return hit
        if depth > MAX_DEPTH:
            self._cut = True
            return None, self._skip(i)
        outer, self._cut = self._cut, False
        v, j = self._unary(i, depth)
        while self._is(j, "+", "-", "*", "/", "%", "**"):
            plus = self.toks[j].text == "+"
            w, j = self._unary(j + 1, depth)
            v = _js_plus(v, w) if plus else None
        if not self._cut:
            self._memo[i] = (v, j)
        self._cut = self._cut or outer
        return v, j

    def _unary(self, i: int, depth: int):
        t = self.toks[i]
        if (t.kind == "punct" and t.text in ("!", "-", "+", "~")) or (
                t.kind == "name" and t.text in ("typeof", "void", "delete", "await", "new")):
            if depth >= MAX_DEPTH:
                self._cut = True
                return None, self._skip(i + 1)
            _, j = self._unary(i + 1, depth + 1)
            return None, j
        return self._postfix(i, depth)

    def _postfix(self, i: int, depth: int):
        v, j = self._primary(i, depth)
        toks = self.toks
        while True:
            t = toks[j]
            if t.kind == "punct" and t.text in (".", "?.") and toks[j + 1].kind == "name":
                v = _js_member(v, toks[j + 1].text)
                j += 2
            elif t.kind == "punct" and t.text == "?." and self._is(j + 1, "(", "["):
                j += 1
            elif t.kind == "punct" and t.text == "[":
                close = self._match.get(j)
                if close is None:
                    return None, len(toks) - 1
                key, end = self.expr(j + 1, depth + 1)
                v = _js_index(v, key) if end == close else None
                j = close + 1
            elif t.kind == "punct" and t.text == "(":
                close = self._match.get(j)
                if close is None:
                    return None, len(toks) - 1
                v = self._call(v, self.args(j, depth), t.line)
                j = close + 1
            elif t.kind == "tpl" and t.part in ("full", "head"):      # a tagged template
                v = None
                j = j + 1 if t.part == "full" else self._match.get(j, len(toks) - 2) + 1
            else:
                return v, j

    def args(self, open_at: int, depth: int = 0) -> list:
        """The values of a call's arguments; None for one not known."""
        close = self._match.get(open_at)
        if close is None:
            return []
        out = []
        k = open_at + 1
        while k < close and len(out) < MAX_ARGS:
            if self._is(k, "..."):
                break
            v, end = self.expr(k, depth + 1)
            if end != close and not self._is(end, ","):
                v, end = None, self._skip(end)
            out.append(v)
            if end >= close or not self._is(end, ","):
                break
            k = end + 1
        return out

    def _primary(self, i: int, depth: int):
        t = self.toks[i]
        if t.kind in ("str", "tpl") and (t.kind == "str" or t.part == "full"):
            if len(t.value) > MAX_LITERAL_CHARS:
                return None, i + 1
            return Str(t.value, ((t.value, HOW_ESCAPES if t.escaped else None),)), i + 1
        if t.kind == "tpl" and t.part == "head":
            return self._template(i, depth)
        if t.kind == "num":
            v = _number(t.text.rstrip("n"))
            return (Num(v) if v is not None else None), i + 1
        if t.kind == "name":
            if t.text in self._inits:
                return self.const(t.text, depth + 1), i + 1
            if t.text in _JS_GLOBALS and t.text not in self.declared:
                return Ref(t.text), i + 1
            return None, i + 1
        if t.kind == "punct" and t.text == "[":
            return self._array(i, depth)
        if t.kind == "punct" and t.text == "(":
            close = self._match.get(i)
            if close is None:
                return None, len(self.toks) - 1
            v, end = self.expr(i + 1, depth + 1)
            return (v if end == close else None), close + 1
        if t.kind == "punct" and t.text == "{" and i in self._match:
            return None, self._match[i] + 1
        return None, i + 1

    def _template(self, i: int, depth: int):
        close = self._match.get(i)
        if close is None:
            return None, len(self.toks) - 1
        head = self.toks[i]
        parts = [(head.value, HOW_ESCAPES if head.escaped else None)]
        k = i + 1
        while True:
            v, end = self.expr(k, depth + 1)
            t = self.toks[end]
            if t.kind != "tpl" or t.part not in ("mid", "tail") or end > close:
                return None, close + 1
            if isinstance(v, Num):
                v = _plain(str(v.value))
            if not isinstance(v, Str):
                return None, close + 1
            parts.extend(v.parts)
            parts.append((t.value, HOW_ESCAPES if t.escaped else None))
            if len(parts) > MAX_PARTS:
                return None, close + 1
            if t.part == "tail":
                break
            k = end + 1
        parts = [p for p in parts if p[0]]
        text = "".join(p[0] for p in parts)
        if len(text) > MAX_FOLDED_CHARS:
            return None, close + 1
        return Str(text, tuple(parts) or ((text, None),)), close + 1

    def _array(self, i: int, depth: int):
        close = self._match.get(i)
        if close is None:
            return None, len(self.toks) - 1
        items: list = []
        k = i + 1
        while k < close:
            if len(items) >= MAX_TABLE_ITEMS or self._is(k, "...", ","):
                return None, close + 1
            v, end = self.expr(k, depth + 1)
            if end != close and not self._is(end, ","):
                return None, close + 1
            items.append(v)
            if end == close:
                break
            k = end + 1
        return Arr(tuple(items)), close + 1

    def _call(self, callee, args: list, line: int):
        if isinstance(callee, Member):
            return _js_method(callee, args)
        if isinstance(callee, Ref):
            if callee.name == "atob" and args and isinstance(args[0], Str):
                plain = decode(args[0].text, HOW_BASE64, self._decoded)
                return self._made(line, _hidden_piece(plain, HOW_BASE64)) if plain is not None else None
            if callee.name == "Buffer.from" and args and isinstance(args[0], Str):
                enc = args[1].text.lower() if len(args) > 1 and isinstance(args[1], Str) else "utf8"
                how = {"base64": HOW_BASE64, "hex": HOW_HEX}.get(enc)
                plain = decode(args[0].text, how, self._decoded) if how else None
                if plain is None:
                    return None
                self._made(line, _hidden_piece(plain, how))
                return Buf(plain, how)
            return None
        if callee is None:      # a function of the file's own: base64 it decodes to a name stands for that name
            for a in args:
                if isinstance(a, Str):
                    plain = decode(a.text, HOW_BASE64, self._decoded)
                    if plain is not None and (plain in DECODED_NAMES or plain in NODE_MODULES or is_web_address(plain)):
                        return self._made(line, _hidden_piece(plain, HOW_BASE64))
        return None

    def _made(self, line: int, s: Str) -> Str:
        if id(s) not in self._reported:
            d = describe(s, DECODED_NAMES)
            if d:
                self._reported.add(id(s))
                self._events.append(("decoded", line, d[0], d[1]))
        return s

    # -- the places a hidden loader shows itself
    def events(self) -> "list[tuple]":
        """("call", line, name, how, argument text or None) for a global called
        through a hidden name; ("require", line, module, how) for one of
        NODE_MODULES required by a hidden name; ("decoded", line, what, how)
        for a loader's name or an address atob or Buffer.from decodes."""
        toks = self.toks
        for i, t in enumerate(toks):
            if t.kind != "name" or (i and toks[i - 1].kind == "punct" and toks[i - 1].text in (".", "?.")):
                continue
            if t.text in JS_HOLDERS and t.text not in self.declared and self._is(i + 1, "["):
                close = self._match.get(i + 1)
                if close is None:
                    continue
                key, end = self.expr(i + 2)
                if end != close:
                    continue
                direct = self._is(close + 1, "(")
                if not direct and not (self._is(close + 1, ".", "?.") and toks[close + 2].text in ("call", "apply")):
                    continue
                d = describe(key, JS_NAMES)
                if d:
                    first = self.args(close + 1)[:1] if direct else []
                    text = first[0].text if first and isinstance(first[0], Str) else None
                    self._events.append(("call", t.line, d[0], d[1], text))
            elif t.text == "require" and "require" not in self.declared and self._is(i + 1, "("):
                arg = (self.args(i + 1) or [None])[0]
                if isinstance(arg, Str):
                    module = arg.text[5:] if arg.text.startswith("node:") else arg.text
                    how = _module_hidden(arg, module) if module in NODE_MODULES else None
                    if how:
                        self._events.append(("require", t.line, arg.text, how))
            elif (t.text == "atob" and "atob" not in self.declared and self._is(i + 1, "(")) or (
                    t.text == "Buffer" and "Buffer" not in self.declared and self._is(i + 1, ".")
                    and toks[i + 2].text == "from" and self._is(i + 3, "(")):
                self._postfix(i, 0)
        return sorted(self._events, key=lambda e: e[1])


def after_dot_at(toks: "list[Tok]", i: int) -> bool:
    return i > 0 and toks[i - 1].kind == "punct" and toks[i - 1].text in (".", "?.")


def _module_hidden(arg: Str, module: str) -> Optional[str]:
    """How a required module's name is hidden, or None when one plain piece
    names it whole ('child_process', 'node:child_process', or 'node:' +
    'child_process')."""
    pieces = [p for p in arg.parts if p[0]]
    if not pieces or any(how is None and part in (module, "node:" + module) for part, how in pieces):
        return None
    if len(pieces) > 1:
        return HOW_SPLIT
    return pieces[0][1]


def _js_plus(a, b):
    if isinstance(a, Num) and isinstance(b, Num):
        return Num(a.value + b.value) if abs(a.value + b.value) < 2 ** 53 else None
    if isinstance(a, Num):
        a = _plain(str(a.value))
    if isinstance(b, Num):
        b = _plain(str(b.value))
    if not isinstance(a, Str) or not isinstance(b, Str):
        return None
    if len(a.text) + len(b.text) > MAX_FOLDED_CHARS or len(a.parts) + len(b.parts) > MAX_PARTS:
        return None
    return Str(a.text + b.text, a.parts + b.parts)


def _js_member(v, name: str):
    return _js_index(v, _plain(name))


def _js_index(v, key):
    if isinstance(v, Arr):
        if isinstance(key, Num):
            return v.items[key.value] if 0 <= key.value < len(v.items) else None
        if isinstance(key, Str) and key.text in ("join", "reverse"):
            return Member(v, key.text)
        return None
    if isinstance(v, Str) and isinstance(key, Str) and key.text in ("split", "toString"):
        return Member(v, key.text)
    if isinstance(v, Buf) and isinstance(key, Str) and key.text == "toString":
        return Member(v, "toString")
    if isinstance(v, Ref) and v.name == "Buffer" and isinstance(key, Str) and key.text == "from":
        return Ref("Buffer.from")
    return None


def _js_method(m: Member, args: list):
    obj, name = m.obj, m.name
    if name == "toString":
        if isinstance(obj, Buf) and (not args or (isinstance(args[0], Str) and args[0].text.lower() in ("utf8", "utf-8"))):
            return _hidden_piece(obj.text, obj.how)
        return obj if isinstance(obj, Str) and not args else None
    if name == "split" and isinstance(obj, Str) and args and isinstance(args[0], Str):
        sep = args[0].text
        pieces = list(obj.text) if sep == "" else obj.text.split(sep)
        if len(pieces) > MAX_TABLE_ITEMS:
            return None
        how = obj.parts[0][1] if len(obj.parts) == 1 else None
        return Arr(tuple(Str(p, ((p, how),)) for p in pieces))
    if name == "reverse" and isinstance(obj, Arr) and not args:
        return Arr(tuple(reversed(obj.items)), HOW_REVERSE)
    if name == "join" and isinstance(obj, Arr):
        sep = args[0] if args else _plain(",")
        if not isinstance(sep, Str):
            return None
        items = []
        for item in obj.items:
            if isinstance(item, Num):
                item = _plain(str(item.value))
            if not isinstance(item, Str):
                return None
            items.append(item)
        text = sep.text.join(item.text for item in items)
        if len(text) > MAX_FOLDED_CHARS:
            return None
        if obj.how:
            return _hidden_piece(text, obj.how)
        parts: "list[tuple[str, Optional[str]]]" = []
        for n, item in enumerate(items):
            if n and sep.text:
                parts.extend(sep.parts)
            parts.extend(item.parts)
            if len(parts) > MAX_PARTS:
                return None
        return Str(text, tuple(parts))
    return None
