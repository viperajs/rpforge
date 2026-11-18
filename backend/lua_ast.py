"""Lua 5.4 + CfxLua lexer and parser for static analysis of generated code.

FiveM runs Lua 5.4 with a few "CfxLua" extensions that stock Lua tooling
rejects: backtick hash literals (`WEAPON_PISTOL`), compound assignment
(x += 1, also -= *= /= ^= <<= >>= &= |=), safe navigation (a?.b, a?[k]),
// and /* */ comments,
`local a, b in t` unpacking, set constructors ({ .a }) and C-style comments.
The grammar here accepts all of them, so the security rules can analyse the
code FiveM actually runs.

Two consumers:
  * security_scan builds on the AST (handlers, calls, conditions, taint).
  * lua_lint feeds `to_lua54()` — the same source with the extensions
    rewritten to plain Lua 5.4, line numbers preserved — to the real Lua 5.4
    compiler, which stays the authority on syntax. This parser is not: when
    it disagrees with the compiler, analysis degrades, delivery does not.

Pure string processing: nothing here executes generated code.
"""

from __future__ import annotations

import re
from typing import Iterator, Optional

KEYWORDS = frozenset(
    "and break do else elseif end false for function goto if in local nil "
    "not or repeat return then true until while".split()
)

_OPS3 = ("...", "<<=", ">>=")
_OPS2 = ("..", "==", "~=", "<=", ">=", "<<", ">>", "//", "::",
         "+=", "-=", "*=", "/=", "^=", "&=", "|=", "?.", "?[")
_OPS1 = frozenset("+-*/%^#&~|<>=(){}[];:,.")

# CfxLua compound assignment operator -> the binary operator it applies.
COMPOUND_OPS = {"+=": "+", "-=": "-", "*=": "*", "/=": "/", "^=": "^",
                "<<=": "<<", ">>=": ">>", "&=": "&", "|=": "|"}

_NUMBER_RE = re.compile(
    r"0[xX](?:[0-9a-fA-F]+(?:\.[0-9a-fA-F]*)?|\.[0-9a-fA-F]+)(?:[pP][+-]?[0-9]+)?"
    r"|(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?"
)
_NAME_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")

_SIMPLE_ESCAPES = {"n": "\n", "t": "\t", "r": "\r", "a": "\a", "b": "\b",
                   "f": "\f", "v": "\v", "\\": "\\", '"': '"', "'": "'", "\n": "\n"}


class LuaSyntaxError(Exception):
    def __init__(self, message: str, line: int, col: int = 0):
        super().__init__(f"line {line}: {message}")
        self.message = message
        self.line = line
        self.col = col


class Token:
    __slots__ = ("type", "value", "line", "col", "start", "end")

    def __init__(self, type_: str, value, line: int, col: int, start: int, end: int):
        self.type = type_    # name | kw | num | str | hash | op | eof
        self.value = value   # decoded string for str/hash, text otherwise
        self.line = line
        self.col = col
        self.start = start
        self.end = end

    def __repr__(self) -> str:
        return f"Token({self.type}, {self.value!r}, line={self.line})"


def _long_bracket_level(src: str, i: int) -> int:
    """Level of a long bracket opening at src[i] == '[' ('[[' -> 0,
    '[==[' -> 2), or -1 when src[i:] is not a long-bracket opener."""
    j = i + 1
    while j < len(src) and src[j] == "=":
        j += 1
    if j < len(src) and src[j] == "[":
        return j - i - 1
    return -1


def _is_digit(c: str) -> bool:
    """A digit as Lua reads one: 0-9. Not `str.isdigit`, which is true for
    '²' and for other scripts' digits — the tokenizer then went looking for a
    number that was not there."""
    return "0" <= c <= "9"


def tokenize(src: str, keep_comments: bool = False) -> "list[Token]":
    """Lua 5.4 + CfxLua tokens. Comments are dropped unless `keep_comments`
    (then they come back as type 'comment', for line-preserving rewrites)."""
    if src.startswith("﻿"):
        src = src[1:]
    tokens: "list[Token]" = []
    n = len(src)
    i = 0
    line = 1
    line_start = 0

    def err(message: str, at: int) -> LuaSyntaxError:
        return LuaSyntaxError(message, line, at - line_start + 1)

    # A '#!' first line is skipped by Lua's file loader.
    if src.startswith("#!"):
        nl = src.find("\n")
        i = n if nl == -1 else nl

    while i < n:
        c = src[i]
        if c == "\n":
            line += 1
            i += 1
            line_start = i
            continue
        if c in " \t\r\f\v":
            i += 1
            continue
        start, tok_line, col = i, line, i - line_start + 1

        # -- comments (and CfxLua /* */ block comments)
        if c == "-" and src.startswith("--", i):
            j = i + 2
            if j < n and src[j] == "[":
                level = _long_bracket_level(src, j)
                if level >= 0:
                    close = "]" + "=" * level + "]"
                    end = src.find(close, j + level + 2)
                    if end == -1:
                        raise err("unfinished long comment", i)
                    end += len(close)
                    text = src[i:end]
                    line += text.count("\n")
                    if "\n" in text:
                        line_start = start + text.rfind("\n") + 1
                    if keep_comments:
                        tokens.append(Token("comment", text, tok_line, col, start, end))
                    i = end
                    continue
            end = src.find("\n", i)
            end = n if end == -1 else end
            if keep_comments:
                tokens.append(Token("comment", src[i:end], tok_line, col, start, end))
            i = end
            continue
        if c == "/" and src.startswith("/*", i):
            end = src.find("*/", i + 2)
            if end == -1:
                raise err("unfinished C-style comment", i)
            end += 2
            text = src[i:end]
            line += text.count("\n")
            if "\n" in text:
                line_start = start + text.rfind("\n") + 1
            if keep_comments:
                tokens.append(Token("comment", text, tok_line, col, start, end))
            i = end
            continue

        # -- names / keywords
        if c.isalpha() or c == "_":
            m = _NAME_RE.match(src, i)
            word = m.group()
            tokens.append(Token("kw" if word in KEYWORDS else "name", word, tok_line, col, i, m.end()))
            i = m.end()
            continue

        # -- numbers
        if _is_digit(c) or (c == "." and i + 1 < n and _is_digit(src[i + 1])):
            m = _NUMBER_RE.match(src, i)
            end = m.end()
            if end < n and (src[end].isalnum() or src[end] in "_."):
                raise err(f"malformed number near '{src[i:end + 1]}'", i)
            tokens.append(Token("num", src[i:end], tok_line, col, i, end))
            i = end
            continue

        # -- long strings
        if c == "[":
            level = _long_bracket_level(src, i)
            if level >= 0:
                close = "]" + "=" * level + "]"
                body_start = i + level + 2
                end = src.find(close, body_start)
                if end == -1:
                    raise err("unfinished long string", i)
                body = src[body_start:end]
                if body.startswith("\r\n"):
                    body = body[2:]
                elif body.startswith("\n"):
                    body = body[1:]
                end += len(close)
                text = src[i:end]
                tokens.append(Token("str", body, tok_line, col, i, end))
                line += text.count("\n")
                if "\n" in text:
                    line_start = start + text.rfind("\n") + 1
                i = end
                continue

        # -- quoted strings ('...', "...", and CfxLua `...` hash literals)
        if c in "'\"`":
            j = i + 1
            out: "list[str]" = []
            while True:
                if j >= n:
                    raise err("unfinished string", i)
                d = src[j]
                if d == c:
                    j += 1
                    break
                if d == "\n":
                    raise err("unfinished string", i)
                if d == "\\":
                    if j + 1 >= n:
                        raise err("unfinished string", i)
                    e = src[j + 1]
                    if e in _SIMPLE_ESCAPES:
                        out.append(_SIMPLE_ESCAPES[e])
                        if e == "\n":
                            line += 1
                            line_start = j + 2
                        j += 2
                    elif e == "\r":
                        out.append("\n")
                        j += 3 if src.startswith("\r\n", j + 1) else 2
                        line += 1
                        line_start = j
                    elif e == "z":
                        j += 2
                        while j < n and src[j] in " \t\r\n\f\v":
                            if src[j] == "\n":
                                line += 1
                                line_start = j + 1
                            j += 1
                    elif e == "x":
                        hx = src[j + 2:j + 4]
                        if not re.fullmatch(r"[0-9a-fA-F]{2}", hx):
                            raise err("hexadecimal digit expected", j)
                        out.append(chr(int(hx, 16)))
                        j += 4
                    elif _is_digit(e):
                        m = re.match(r"[0-9]{1,3}", src[j + 1:j + 4])
                        val = int(m.group())
                        if val > 255:
                            raise err("decimal escape too large", j)
                        out.append(chr(val))
                        j += 1 + len(m.group())
                    elif e == "u":
                        m = re.match(r"\{([0-9a-fA-F]+)\}", src[j + 2:])
                        if not m:
                            raise err("missing '{' in \\u{xxxx}", j)
                        out.append(chr(min(int(m.group(1), 16), 0x10FFFF)))
                        j += 2 + m.end()
                    else:
                        raise err("invalid escape sequence", j)
                    continue
                out.append(d)
                j += 1
            tokens.append(Token("hash" if c == "`" else "str", "".join(out), tok_line, col, i, j))
            i = j
            continue

        # -- CfxLua C-style line comment. `//` is also Lua's floor division,
        # which needs a left operand on the same line: a `//` that starts its
        # line is a comment, and so is one with no operand before it (after
        # `=`, `(`, `,`, an operator or a keyword). Official resources use
        # `(a - b) // c` as division and never `//` as a trailing comment.
        if c == "/" and src.startswith("//", i):
            prev = next((t for t in reversed(tokens) if t.type != "comment"), None)
            operand_end = prev is not None and prev.line == line and (
                prev.type in ("name", "num", "str", "hash")
                or (prev.type == "op" and prev.value in (")", "]", "}", "..."))
                or (prev.type == "kw" and prev.value in ("true", "false", "nil")))
            if not operand_end:
                end = src.find("\n", i)
                end = n if end == -1 else end
                if keep_comments:
                    tokens.append(Token("comment", src[i:end], tok_line, col, start, end))
                i = end
                continue

        # -- operators
        three = src[i:i + 3]
        if three in _OPS3:
            tokens.append(Token("op", three, tok_line, col, i, i + 3))
            i += 3
            continue
        two = src[i:i + 2]
        if two in _OPS2:
            tokens.append(Token("op", two, tok_line, col, i, i + 2))
            i += 2
            continue
        if c in _OPS1:
            tokens.append(Token("op", c, tok_line, col, i, i + 1))
            i += 1
            continue
        raise err(f"unexpected symbol near '{c}'", i)

    tokens.append(Token("eof", "<eof>", line, i - line_start + 1, n, n))
    return tokens


# ─── AST ──────────────────────────────────────────────────────────────────────

class Node:
    """Generic AST node. `kind` names the construct; the remaining attributes
    are its children, stored in source order so walk() visits code in the
    order it appears."""

    def __init__(self, kind: str, line: int, **fields):
        self.kind = kind
        self.line = line
        for key, value in fields.items():
            setattr(self, key, value)

    def attrs(self) -> "Iterator[tuple[str, object]]":
        for key, value in vars(self).items():
            if key not in ("kind", "line"):
                yield key, value

    def __repr__(self) -> str:
        inner = ", ".join(f"{k}={v!r}" for k, v in self.attrs()
                          if not isinstance(v, (list, Node)))
        return f"{self.kind}({inner})@{self.line}"


def iter_children(node: Node) -> "Iterator[Node]":
    for _, value in node.attrs():
        yield from _nodes_in(value)


def _nodes_in(value) -> "Iterator[Node]":
    if isinstance(value, Node):
        yield value
    elif isinstance(value, (list, tuple)):
        for item in value:
            yield from _nodes_in(item)


def walk(node, skip_functions: bool = False) -> "Iterator[Node]":
    """Depth-first, source-ordered traversal. With skip_functions the bodies
    of nested function expressions are not entered (the Function node itself
    is still yielded)."""
    stack = list(reversed(list(_nodes_in(node))))
    while stack:
        current = stack.pop()
        yield current
        if skip_functions and current.kind == "Function":
            continue
        stack.extend(reversed(list(iter_children(current))))


_BINARY_PRIORITY = {
    "or": (1, 1), "and": (2, 2),
    "<": (3, 3), ">": (3, 3), "<=": (3, 3), ">=": (3, 3), "~=": (3, 3), "==": (3, 3),
    "|": (4, 4), "~": (5, 5), "&": (6, 6), "<<": (7, 7), ">>": (7, 7),
    "..": (9, 8), "+": (10, 10), "-": (10, 10),
    "*": (11, 11), "/": (11, 11), "//": (11, 11), "%": (11, 11),
    "^": (14, 13),
}
_UNARY_PRIORITY = 12
_UNARY_OPS = ("not", "-", "#", "~")
_BLOCK_END = ("end", "else", "elseif", "until")


class Parser:
    def __init__(self, src: str):
        self.tokens = tokenize(src)
        self.pos = 0
        self.vararg_stack = [True]  # the main chunk is a vararg function

    # -- token helpers
    @property
    def tok(self) -> Token:
        return self.tokens[self.pos]

    def peek(self, offset: int = 1) -> Token:
        return self.tokens[min(self.pos + offset, len(self.tokens) - 1)]

    def check(self, value: str) -> bool:
        t = self.tok
        return t.type in ("op", "kw") and t.value == value

    def accept(self, value: str) -> bool:
        if self.check(value):
            self.pos += 1
            return True
        return False

    def error(self, message: str, tok: Optional[Token] = None) -> LuaSyntaxError:
        t = tok or self.tok
        near = t.value if t.type != "str" else f'"{t.value[:20]}"'
        return LuaSyntaxError(f"{message} near '{near}'", t.line, t.col)

    def expect(self, value: str, opener: Optional[str] = None, opener_line: int = 0) -> Token:
        if self.check(value):
            t = self.tok
            self.pos += 1
            return t
        if opener and opener_line and opener_line != self.tok.line:
            raise self.error(f"'{value}' expected (to close '{opener}' at line {opener_line})")
        raise self.error(f"'{value}' expected")

    def name(self) -> str:
        t = self.tok
        if t.type != "name":
            raise self.error("<name> expected")
        self.pos += 1
        return t.value

    # -- blocks / statements
    def chunk(self) -> Node:
        body = self.block()
        if self.tok.type != "eof":
            raise self.error("'<eof>' expected")
        return Node("Chunk", 1, body=body)

    def block_follow(self, with_until: bool = True) -> bool:
        t = self.tok
        if t.type == "eof":
            return True
        return t.type == "kw" and t.value in (_BLOCK_END if with_until else _BLOCK_END[:3])

    def block(self) -> "list[Node]":
        stmts: "list[Node]" = []
        while not self.block_follow():
            if self.check("return"):
                stmts.append(self.retstat())
                break
            stmt = self.statement()
            if stmt is not None:
                stmts.append(stmt)
        return stmts

    def retstat(self) -> Node:
        line = self.tok.line
        self.pos += 1
        values: "list[Node]" = []
        if not self.block_follow() and not self.check(";"):
            values = self.exprlist()
        self.accept(";")
        if not self.block_follow():
            raise self.error("'end' expected (statement after 'return')")
        return Node("Return", line, values=values)

    def statement(self) -> Optional[Node]:
        t = self.tok
        line = t.line
        if t.type == "op" and t.value == ";":
            self.pos += 1
            return None
        if t.type == "op" and t.value == "::":
            self.pos += 1
            label = self.name()
            self.expect("::")
            return Node("Label", line, name=label)
        if t.type == "kw":
            kw = t.value
            if kw == "if":
                return self.ifstat()
            if kw == "while":
                self.pos += 1
                cond = self.expr()
                self.expect("do")
                body = self.block()
                self.expect("end", "while", line)
                return Node("While", line, cond=cond, body=body)
            if kw == "do":
                self.pos += 1
                body = self.block()
                self.expect("end", "do", line)
                return Node("Do", line, body=body)
            if kw == "for":
                return self.forstat()
            if kw == "repeat":
                self.pos += 1
                body = self.block()
                self.expect("until", "repeat", line)
                cond = self.expr()
                return Node("Repeat", line, body=body, cond=cond)
            if kw == "function":
                self.pos += 1
                target, is_method = self.funcname()
                func = self.funcbody(line, is_method)
                return Node("FunctionDecl", line, target=target, is_method=is_method, func=func)
            if kw == "local":
                self.pos += 1
                if self.accept("function"):
                    name = self.name()
                    func = self.funcbody(line, False)
                    return Node("LocalFunction", line, name=name, func=func)
                return self.localstat(line)
            if kw == "return":
                raise self.error("unexpected 'return'")
            if kw == "break":
                self.pos += 1
                return Node("Break", line)
            if kw == "goto":
                self.pos += 1
                return Node("Goto", line, label=self.name())
        return self.exprstat()

    def ifstat(self) -> Node:
        line = self.tok.line
        self.pos += 1
        clauses = []
        cond = self.expr()
        self.expect("then")
        clauses.append((cond, self.block()))
        orelse = None
        while True:
            if self.check("elseif"):
                self.pos += 1
                cond = self.expr()
                self.expect("then")
                clauses.append((cond, self.block()))
            elif self.check("else"):
                self.pos += 1
                orelse = self.block()
                self.expect("end", "if", line)
                break
            else:
                self.expect("end", "if", line)
                break
        return Node("If", line, clauses=clauses, orelse=orelse)

    def forstat(self) -> Node:
        line = self.tok.line
        self.pos += 1
        first = self.name()
        if self.accept("="):
            start = self.expr()
            self.expect(",")
            stop = self.expr()
            step = self.expr() if self.accept(",") else None
            self.expect("do")
            body = self.block()
            self.expect("end", "for", line)
            return Node("Fornum", line, var=first, start=start, stop=stop, step=step, body=body)
        names = [first]
        while self.accept(","):
            names.append(self.name())
        self.expect("in")
        exprs = self.exprlist()
        self.expect("do")
        body = self.block()
        self.expect("end", "for", line)
        return Node("Forin", line, names=names, exprs=exprs, body=body)

    def funcname(self) -> "tuple[Node, bool]":
        t = self.tok
        target = Node("Name", t.line, name=self.name())
        while self.check("."):
            self.pos += 1
            kt = self.tok
            target = Node("Index", kt.line, obj=target,
                          key=Node("String", kt.line, value=self.name()), dot=True, safe=False)
        if self.check(":"):
            self.pos += 1
            kt = self.tok
            target = Node("Index", kt.line, obj=target,
                          key=Node("String", kt.line, value=self.name()), dot=True, safe=False)
            return target, True
        return target, False

    def funcbody(self, line: int, is_method: bool) -> Node:
        self.expect("(")
        params: "list[str]" = ["self"] if is_method else []
        vararg = False
        if not self.check(")"):
            while True:
                if self.check("..."):
                    self.pos += 1
                    vararg = True
                    break
                params.append(self.name())
                if not self.accept(","):
                    break
        self.expect(")")
        self.vararg_stack.append(vararg)
        body = self.block()
        self.vararg_stack.pop()
        end_line = self.tok.line
        self.expect("end", "function", line)
        return Node("Function", line, params=params, is_vararg=vararg, body=body, end_line=end_line)

    def localstat(self, line: int) -> Node:
        names: "list[str]" = []
        attribs: "list[Optional[str]]" = []
        while True:
            names.append(self.name())
            attrib = None
            if self.check("<"):
                self.pos += 1
                attrib = self.name()
                if attrib not in ("const", "close"):
                    raise self.error(f"unknown attribute '{attrib}'")
                self.expect(">")
            attribs.append(attrib)
            if not self.accept(","):
                break
        values: "list[Node]" = []
        unpack = False
        if self.accept("="):
            values = self.exprlist()
        elif self.check("in"):  # CfxLua: local a, b in t
            self.pos += 1
            unpack = True
            values = self.exprlist()
        return Node("Local", line, names=names, attribs=attribs, values=values, unpack=unpack)

    def exprstat(self) -> Node:
        line = self.tok.line
        target = self.suffixedexp()
        if self.check("=") or self.check(","):
            targets = [target]
            while self.accept(","):
                targets.append(self.suffixedexp())
            for t in targets:
                if t.kind not in ("Name", "Index"):
                    raise self.error("syntax error")
            self.expect("=")
            values = self.exprlist()
            return Node("Assign", line, targets=targets, values=values)
        t = self.tok
        if t.type == "op" and t.value in COMPOUND_OPS:
            if target.kind not in ("Name", "Index"):
                raise self.error("syntax error")
            self.pos += 1
            value = self.expr()
            return Node("CompoundAssign", line, target=target, op=COMPOUND_OPS[t.value], value=value)
        if target.kind not in ("Call", "Method"):
            raise self.error("syntax error")
        return Node("CallStat", line, call=target)

    # -- expressions
    def exprlist(self) -> "list[Node]":
        exprs = [self.expr()]
        while self.accept(","):
            exprs.append(self.expr())
        return exprs

    def expr(self, limit: int = 0) -> Node:
        t = self.tok
        if (t.type == "kw" and t.value == "not") or (t.type == "op" and t.value in ("-", "#", "~")):
            self.pos += 1
            operand = self.expr(_UNARY_PRIORITY)
            left = Node("UnOp", t.line, op=t.value, operand=operand)
        else:
            left = self.simpleexp()
        while True:
            t = self.tok
            if t.type not in ("op", "kw") or t.value not in _BINARY_PRIORITY:
                break
            lprio, rprio = _BINARY_PRIORITY[t.value]
            if lprio <= limit:
                break
            self.pos += 1
            right = self.expr(rprio)
            left = Node("BinOp", t.line, op=t.value, left=left, right=right)
        return left

    def simpleexp(self) -> Node:
        t = self.tok
        line = t.line
        if t.type == "num":
            self.pos += 1
            return Node("Number", line, value=t.value)
        if t.type == "str":
            self.pos += 1
            return Node("String", line, value=t.value)
        if t.type == "hash":
            self.pos += 1
            return Node("Hash", line, value=t.value)
        if t.type == "kw":
            if t.value == "nil":
                self.pos += 1
                return Node("Nil", line)
            if t.value == "true":
                self.pos += 1
                return Node("True", line)
            if t.value == "false":
                self.pos += 1
                return Node("False", line)
            if t.value == "function":
                self.pos += 1
                return self.funcbody(line, False)
        if t.type == "op":
            if t.value == "...":
                if not self.vararg_stack[-1]:
                    raise self.error("cannot use '...' outside a vararg function")
                self.pos += 1
                return Node("Vararg", line)
            if t.value == "{":
                return self.table()
        return self.suffixedexp()

    def primaryexp(self) -> Node:
        t = self.tok
        if t.type == "name":
            self.pos += 1
            return Node("Name", t.line, name=t.value)
        if t.type == "op" and t.value == "(":
            self.pos += 1
            inner = self.expr()
            self.expect(")", "(", t.line)
            return Node("Paren", t.line, expr=inner)
        raise self.error("unexpected symbol")

    def suffixedexp(self) -> Node:
        e = self.primaryexp()
        while True:
            t = self.tok
            if t.type == "op":
                if t.value in (".", "?."):
                    self.pos += 1
                    kt = self.tok
                    e = Node("Index", t.line, obj=e, key=Node("String", kt.line, value=self.name()),
                             dot=True, safe=t.value == "?.")
                    continue
                if t.value in ("[", "?["):
                    self.pos += 1
                    key = self.expr()
                    self.expect("]")
                    e = Node("Index", t.line, obj=e, key=key, dot=False, safe=t.value == "?[")
                    continue
                if t.value == ":":
                    self.pos += 1
                    method = self.name()
                    args = self.callargs()
                    e = Node("Method", t.line, obj=e, name=method, args=args)
                    continue
                if t.value in ("(", "{"):
                    e = Node("Call", t.line, func=e, args=self.callargs())
                    continue
            elif t.type == "str":
                e = Node("Call", t.line, func=e, args=self.callargs())
                continue
            return e

    def callargs(self) -> "list[Node]":
        t = self.tok
        if t.type == "str":
            self.pos += 1
            return [Node("String", t.line, value=t.value)]
        if t.type == "op" and t.value == "{":
            return [self.table()]
        if t.type == "op" and t.value == "(":
            self.pos += 1
            if self.accept(")"):
                return []
            args = self.exprlist()
            self.expect(")", "(", t.line)
            return args
        raise self.error("function arguments expected")

    def table(self) -> Node:
        line = self.tok.line
        self.expect("{")
        fields: "list[Node]" = []
        while not self.check("}"):
            t = self.tok
            if t.type == "op" and t.value == "[":
                self.pos += 1
                key = self.expr()
                self.expect("]")
                self.expect("=")
                fields.append(Node("Field", t.line, key=key, value=self.expr(), named=True))
            elif t.type == "name" and self.peek().type == "op" and self.peek().value == "=":
                self.pos += 2
                fields.append(Node("Field", t.line, key=Node("String", t.line, value=t.value),
                                   value=self.expr(), named=True))
            elif t.type == "op" and t.value == "." and self.peek().type == "name":
                # CfxLua set constructor: { .a } is { a = true }
                self.pos += 1
                key_tok = self.tok
                self.pos += 1
                fields.append(Node("Field", t.line, key=Node("String", key_tok.line, value=key_tok.value),
                                   value=Node("True", key_tok.line), named=True))
            else:
                fields.append(Node("Field", t.line, key=None, value=self.expr(), named=False))
            if not (self.accept(",") or self.accept(";")):
                break
        self.expect("}", "{", line)
        return Node("Table", line, fields=fields)


def parse(src: str) -> Node:
    """Parse Lua 5.4 + CfxLua source into a Chunk node. Raises LuaSyntaxError."""
    return Parser(src).chunk()


# ─── AST queries (shared by security_scan and nui_contract) ──────────────────

def dotted(e: Optional[Node]) -> Optional[str]:
    """'a.b.c' for Name/Index chains with constant string keys
    (exports['qb-core'] -> 'exports.qb-core'); None otherwise."""
    if e is None:
        return None
    if e.kind == "Name":
        return e.name
    if e.kind == "Index" and e.key.kind == "String":
        base = dotted(e.obj)
        return f"{base}.{e.key.value}" if base else None
    if e.kind == "Paren":
        return dotted(e.expr)
    return None


def call_name(c: Node) -> Optional[str]:
    """'RegisterNetEvent', 'QBCore.Functions.GetPlayer', 'exports.qbx_core:GetPlayer'."""
    if c.kind == "Call":
        return dotted(c.func)
    if c.kind == "Method":
        base = dotted(c.obj)
        return f"{base}:{c.name}" if base else f"?:{c.name}"
    return None


def final_name(c: Node) -> Optional[str]:
    """The last name segment of a call: 'GetPlayer' for QBCore.Functions.GetPlayer()."""
    if c.kind == "Method":
        return c.name
    if c.kind == "Call":
        f = c.func
        while f.kind == "Paren":
            f = f.expr
        if f.kind == "Name":
            return f.name
        if f.kind == "Index" and f.key.kind == "String":
            return f.key.value
    return None


def is_call(n: Node) -> bool:
    return n.kind in ("Call", "Method")


def string_value(e: Optional[Node]) -> Optional[str]:
    return e.value if e is not None and e.kind == "String" else None


def module_functions(ast: Optional[Node]) -> "dict[str, Node]":
    """name -> Function node for every function a file binds to a plain name
    (local function f, function f, local f = function, f = function)."""
    out: "dict[str, Node]" = {}
    if ast is None:
        return out
    for n in walk(ast):
        if n.kind == "LocalFunction":
            out[n.name] = n.func
        elif n.kind == "FunctionDecl" and n.target.kind == "Name":
            out[n.target.name] = n.func
        elif n.kind == "Local":
            for name, value in zip(n.names, n.values):
                if value.kind == "Function":
                    out[name] = value
        elif n.kind == "Assign":
            for target, value in zip(n.targets, n.values):
                if target.kind == "Name" and value.kind == "Function":
                    out[target.name] = value
    return out


def resolve_func(arg: Optional[Node], functions: "dict[str, Node]") -> Optional[Node]:
    """The Function a handler argument denotes: a function literal, or a name
    bound in `functions` (see module_functions)."""
    if arg is None:
        return None
    if arg.kind == "Function":
        return arg
    if arg.kind == "Name":
        return functions.get(arg.name)
    return None


# ─── CfxLua -> Lua 5.4 rewrite (for the real compiler) ────────────────────────

_CLOSERS = {")": "(", "]": "[", "}": "{"}


def _bracket_matches(tokens: "list[Token]") -> "dict[int, int]":
    """{index of a closing bracket: index of the bracket that opens it}, in one
    pass. Each bracket kind is matched on its own, ignoring the other kinds (a
    `?[` opens a `]`), and a closer nothing opens is left out. Looking each
    closer up by walking back through the tokens was quadratic: a file of
    `) += 1` lines (105 KB) held the single worker for ten seconds."""
    open_stacks: "dict[str, list[int]]" = {"(": [], "[": [], "{": []}
    matches: "dict[int, int]" = {}
    for i, t in enumerate(tokens):
        if t.type != "op":
            continue
        v = "[" if t.value == "?[" else t.value
        if v in open_stacks:
            open_stacks[v].append(i)
        elif v in _CLOSERS:
            stack = open_stacks[_CLOSERS[v]]
            if stack:
                matches[i] = stack.pop()
    return matches


def _lhs_start(tokens: "list[Token]", op_index: int, matches: "dict[int, int]") -> int:
    """Index of the first token of the suffixed expression that ends right
    before tokens[op_index] (a compound assignment operator), or -1."""
    j = op_index - 1
    while j >= 0:
        t = tokens[j]
        if t.type == "op" and t.value in _CLOSERS:
            k = matches.get(j, -1)
            if k < 0:
                return -1
            prev = tokens[k - 1] if k > 0 else None
            continues = prev is not None and (
                prev.type in ("name", "str")
                or (prev.type == "op" and prev.value in (")", "]", "}")))
            if t.value == ")" and not continues:
                return k  # a parenthesised prefix: (expr).x += 1
            j = k - 1
            continue
        if t.type == "name":
            prev = tokens[j - 1] if j > 0 else None
            if prev is not None and prev.type == "op" and prev.value in (".", ":", "?."):
                j -= 2
                continue
            return j
        if t.type == "str":
            j -= 1
            continue
        return -1
    return -1


def to_lua54(src: str) -> str:
    """Rewrite the CfxLua extensions to plain Lua 5.4 with the same line
    numbering, so the stock Lua 5.4 compiler can judge the syntax of what is
    left. Semantics are not preserved (a hash becomes 0, `x *= a + b` becomes
    `x = x * a + b`) — only syntactic validity, which is all a compile check
    needs. Raises LuaSyntaxError when even the tokens are invalid."""
    if src.startswith("﻿"):
        src = src[1:]
    tokens = tokenize(src, keep_comments=True)
    code = [t for t in tokens if t.type != "comment"]
    replace: "dict[int, str]" = {}   # token.start -> replacement text
    matches = _bracket_matches(code)
    # A compound assignment repeats its left side, and left sides nest only in
    # broken code (`((a += 1) += 1) += 1`), where each level would copy all the
    # ones inside it: a megabyte of that grew to gigabytes. Real code's left
    # sides never add up to more than the source, so past that the rest is left
    # for the compiler to report.
    lhs_budget = len(src)
    for idx, t in enumerate(code):
        if t.type == "hash":
            replace[t.start] = "0"
        elif t.type == "op" and t.value in ("?.", "?["):
            replace[t.start] = t.value[1]
        elif t.type == "op" and t.value in COMPOUND_OPS:
            first = _lhs_start(code, idx, matches)
            if first < 0:
                continue  # leave it; the compiler reports the error
            lhs_budget -= code[idx - 1].end - code[first].start
            if lhs_budget < 0:
                continue
            lhs = src[code[first].start:code[idx - 1].end]
            lhs = re.sub(r"`[^`\n]*`", "0", lhs).replace("?.", ".").replace("?[", "[")
            replace[t.start] = f"= {lhs} {COMPOUND_OPS[t.value]}"
        elif t.type == "kw" and t.value == "in":
            # local a, b in t  ->  local a, b = t   (not the generic `for ... in`)
            k = idx - 1
            while k >= 0 and (code[k].type == "name"
                              or (code[k].type == "op" and code[k].value in (",", "<", ">"))):
                k -= 1
            if k >= 0 and code[k].type == "kw" and code[k].value == "local":
                replace[t.start] = "="
        elif (t.type == "op" and t.value == "." and idx + 1 < len(code)
              and code[idx + 1].type == "name" and idx > 0
              and code[idx - 1].type == "op" and code[idx - 1].value in ("{", ",", ";")):
            # set constructor field { .a }  ->  { a = true }
            replace[t.start] = ""
            replace[code[idx + 1].start] = f"{code[idx + 1].value} = true"

    out: "list[str]" = []
    last = 0
    for t in tokens:
        if t.type == "comment":
            if t.value.startswith(("/*", "//")):   # C-style comments: blanked, newlines kept
                out.append(src[last:t.start])
                out.append(re.sub(r"[^\n]", " ", t.value))
                last = t.end
            continue
        if t.start in replace:
            out.append(src[last:t.start])
            out.append(replace[t.start])
            last = t.end
    out.append(src[last:])
    return "".join(out)
