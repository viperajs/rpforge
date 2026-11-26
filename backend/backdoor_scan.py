"""The shapes of a backdoor in a FiveM resource (2026-11-10).

Three facts, each decided from the files alone, for the free Script Checker:

  * remote code: text that an HTTP request brings back is compiled and run
    (Lua: `load` / `loadstring` in the callback of `PerformHttpRequest`, or
    on what `PerformHttpRequestAwait` returned; JavaScript: `eval`,
    `new Function` or `vm.runIn…` inside the callbacks of `https.get`,
    `http.request`, `fetch`…);
  * a hidden loader: `load`, `PerformHttpRequest`, `eval`, `Function`,
    `require` or a web address spelled so that a search does not find it —
    as escape codes, through `string.char`, split into pieces, or as an
    encoded string decoded at runtime (single-byte XOR, base64, hex,
    reversed, rot13). The name is recovered here, so the finding says which
    one it is; text that cannot be decoded is never reported;
  * a hidden manifest entry: a script pushed out of view with spaces, or one
    whose file or folder name starts with a dot.

Read off a pack of tampered commercial resources (docs/script-pack-study.md):
one compiled whatever a look-alike of cfx.re sent, the other was a
`node_modules/…/.name.js` entry a thousand spaces to the right of a comment,
holding an XOR-ed `eval` of a downloaded script. The checker called both
clean.

Since 2026-11-26 the forms that spread a name over several places — a local
alias of string.char or load, pieces held in locals, a reversed string, base64
handed to a decoder, an XOR-ed table of numbers, a constant array of escaped
strings, a module name joined from pieces — are folded back by const_fold, and
an HTML page's inline scripts are read like JavaScript files: the owner's test
resources had shown the checker catching only what was written out on one line.

Pure and linear in the size of the files: nothing is run, and only short
literals are decoded. No tree-sitter: the JavaScript side works on source
text with comments and strings blanked, and on const_fold's tokens.
"""
from __future__ import annotations

import base64
import binascii
import codecs
import re
from typing import Iterable, Optional
from urllib.parse import urlsplit

import const_fold
import lua_ast
import manifest_scan
from lua_ast import walk

# A file is reported a few times, never thousands: every bound below keeps a
# crafted file (the checker is public) at one pass over its text.
MAX_FINDINGS_PER_FILE = 5

# ─── Lua: downloaded text compiled and run ───────────────────────────────────

_LUA_LOADERS = ("load", "loadstring")


def _plain_call(n, names: "Iterable[str]") -> bool:
    """`name(...)` on a plain global or local name — never `obj.load(...)`,
    which is somebody's own function."""
    return n.kind == "Call" and n.func.kind == "Name" and n.func.name in names


def _host(text: Optional[str]) -> Optional[str]:
    if not text:
        return None
    try:
        host = urlsplit(text.strip()).hostname
    except ValueError:
        return None
    return host or None


def _where(host: Optional[str]) -> str:
    return f"from {host} " if host else ""


# The text that a request names, written out or folded (const_fold), when it
# could be an address: what the finding says the code downloads from.
def _request_host(call, constants: "Optional[const_fold.LuaConstants]") -> Optional[str]:
    if not call.args:
        return None
    first = call.args[0]
    if first.kind == "String":
        return _host(first.value)
    value = constants.value(first) if constants is not None else None
    return _host(value.text) if isinstance(value, const_fold.Str) else None


def _reaches(call, names: "tuple[str, ...]", constants: "Optional[const_fold.LuaConstants]") -> bool:
    """`name(...)` written out, or through anything const_fold resolves to it:
    `local L = load`, `_G[string.char(108, 111, 97, 100)]`, rawget(_G, 'lo' .. 'ad')."""
    if _plain_call(call, names):
        return True
    return call.kind == "Call" and constants is not None and constants.callee(call) in names


def lua_remote_code(name: str, content: str, ast, constants: "Optional[const_fold.LuaConstants]" = None) -> "list[dict]":
    """[{file, line, message}] for every request in a parsed Lua file whose
    response is compiled. `constants` (const_fold) also finds the request and
    the compile when they are reached through a name that holds them."""
    if ast is None:
        return []
    if "PerformHttpRequest" not in content and (
            constants is None or not (constants.spells("PerformHttpRequest") or constants.spells("PerformHttpRequestAwait"))):
        return []           # a request needs the name, written out or hidden where const_fold reads it back
    if constants is None:
        constants = const_fold.LuaConstants(ast)
    functions = lua_ast.module_functions(ast)
    requests: "list" = []                         # PerformHttpRequest(...) calls
    loads: "list" = []                            # load(name) / loadstring(name)
    awaited: "dict[str, Optional[str]]" = {}      # local holding a response -> host
    for n in walk(ast):
        if n.kind == "Local" and n.values and _reaches(n.values[0], ("PerformHttpRequestAwait",), constants):
            host = _request_host(n.values[0], constants)
            for local in n.names:
                awaited[local] = host
        elif n.kind != "Call":
            continue
        elif _reaches(n, ("PerformHttpRequest",), constants):
            requests.append(n)
        elif n.args and n.args[0].kind == "Name" and _reaches(n, _LUA_LOADERS, constants):
            loads.append(n)
    hits: "list[tuple[int, str]]" = []
    compiles: "dict[int, bool]" = {}              # id(callback) -> it compiles something that is not a constant
    for n in requests:
        for arg in n.args:
            fn = lua_ast.resolve_func(arg, functions)
            if fn is None:
                continue
            if id(fn) not in compiles:
                compiles[id(fn)] = any(c.kind == "Call" and c.args and c.args[0].kind != "String"
                                       and _reaches(c, _LUA_LOADERS, constants) for c in walk(fn))
            if compiles[id(fn)]:
                host = _request_host(n, constants)
                hits.append((n.line, f"The text PerformHttpRequest downloads {_where(host)}is compiled with load() "
                                     "and run: whoever controls that address runs their own code on this server."))
                break
    for n in loads:
        if n.args[0].name in awaited:
            hits.append((n.line, f"The text PerformHttpRequestAwait downloads {_where(awaited[n.args[0].name])}is "
                                 "compiled with load() and run: whoever controls that address runs their own code "
                                 "on this server."))
    return [{"file": name, "line": line, "message": message} for line, message in sorted(hits)[:MAX_FINDINGS_PER_FILE]]


# ─── Lua: a loader's names hidden in escapes ─────────────────────────────────

_LUA_HIDDEN_NAMES = frozenset({"PerformHttpRequest", "load", "loadstring"})
_LUA_ESCAPES_ONLY = re.compile(r"(?:\\x[0-9A-Fa-f]{2}|\\[0-9]{1,3}|\\u\{[0-9A-Fa-f]{1,6}\})+")
_URL_START = re.compile(r"https?://", re.IGNORECASE)
_MIN_ESCAPES = 3
# A file with none of these has nothing to decode and is not tokenized.
_LUA_HIDING = re.compile(r"\\[x0-9u]|string\s*\.\s*char|_G\s*\[|_ENV\s*\[")


def _hidden_lua_value(value: str) -> Optional[str]:
    """What a hidden string turned out to be, when it is something a loader
    needs: a function name, or 'a web address'."""
    if value in _LUA_HIDDEN_NAMES:
        return value
    if _URL_START.match(value):
        return "a web address"
    return None


def _named(what: str) -> str:
    return what if what == "a web address" else f"{what!r}"


def _hidden_message(found: "list[tuple[str, str]]") -> str:
    """One finding's sentence for the (what, how) pairs found on one line."""
    whats: "list[str]" = []
    for what, _ in found:
        if what not in whats:
            whats.append(what)
    hows = {how for _, how in found}
    names = " and ".join(_named(w) for w in whats[:3])
    if len(whats) == 1:
        return f"{names} is {found[0][1]}, which hides it from a search of the code; working code has no reason to."
    if len(hows) == 1:
        return f"{names} are {found[0][1]}, which hides them from a search of the code; working code has no reason to."
    each = "; ".join(f"{_named(w)} is {h}" for w, h in dict(found).items())
    return f"{each}. That hides them from a search of the code; working code has no reason to."


_UNPARSED = object()


def lua_hidden_loader(name: str, content: str, ast=_UNPARSED,
                      constants: "Optional[const_fold.LuaConstants]" = None) -> "list[dict]":
    """[{file, line, message}] for a loader's name or a web address a Lua file
    hides: escape codes, string.char of numbers and _G['lo' .. 'ad'] read off
    the tokens, and every form const_fold folds (aliases, pieces held in
    locals, reversed text, base64 at a decoder, XOR tables) off the parsed
    file — `ast` (None: it does not parse; left out: parsed here) and
    `constants` (made here when not given). One finding a line, the tokens'
    first."""
    out = _lua_hidden_tokens(name, content)
    if constants is None:
        if ast is _UNPARSED:
            try:
                ast = lua_ast.parse(content)
            except (lua_ast.LuaSyntaxError, RecursionError):
                ast = None
        constants = const_fold.LuaConstants(ast) if ast is not None else None
    if constants is not None:
        seen = {f["line"] for f in out}
        by_line: "dict[int, list[tuple[str, str]]]" = {}
        for line, what, how in sorted(constants.hidden()):
            if line not in seen:
                by_line.setdefault(line, []).append((what, how))
        for line, found in sorted(by_line.items()):
            if len(out) >= MAX_FINDINGS_PER_FILE:
                break
            out.append({"file": name, "line": line, "message": _hidden_message(found)})
    return sorted(out, key=lambda f: f["line"])


def _lua_hidden_tokens(name: str, content: str) -> "list[dict]":
    if _LUA_HIDING.search(content) is None:
        return []
    try:
        tokens = lua_ast.tokenize(content)
    except (lua_ast.LuaSyntaxError, RecursionError):
        return []
    out: "list[dict]" = []
    seen: "set[int]" = set()

    def hit(line: int, what: str, how: str) -> None:
        if line not in seen and len(out) < MAX_FINDINGS_PER_FILE:
            seen.add(line)
            out.append({"file": name, "line": line, "message": (
                f"{_named(what)} is {how}, which hides it from a search of the code; "
                "working code has no reason to.")})

    count = len(tokens)
    for i, t in enumerate(tokens):
        if t.type == "str":
            raw = content[t.start:t.end]
            if raw[:1] in "'\"" and isinstance(t.value, str):
                body = raw[1:-1]
                if body.count("\\") >= _MIN_ESCAPES and _LUA_ESCAPES_ONLY.fullmatch(body):
                    what = _hidden_lua_value(t.value)
                    if what:
                        hit(t.line, what, "written as escape codes")
            continue
        if t.type != "name":
            continue
        # string.char(108, 111, 97, 100)
        if t.value == "string" and i + 3 < count and tokens[i + 1].value == "." \
                and tokens[i + 2].value == "char" and tokens[i + 3].value == "(":
            chars, j = [], i + 4
            while j + 1 < count and tokens[j].type == "num" and len(chars) < 512:
                try:
                    chars.append(chr(int(str(tokens[j].value), 0)))
                except (ValueError, OverflowError):
                    chars = []
                    break
                if tokens[j + 1].value != ",":
                    break
                j += 2
            if len(chars) >= _MIN_ESCAPES and j + 1 < count and tokens[j + 1].value == ")":
                what = _hidden_lua_value("".join(chars))
                if what:
                    hit(t.line, what, "built with string.char from numbers")
        # _G['lo' .. 'ad']
        elif t.value in ("_G", "_ENV") and i + 1 < count and tokens[i + 1].value == "[":
            pieces, j = [], i + 2
            while j + 1 < count and tokens[j].type == "str" and isinstance(tokens[j].value, str) and len(pieces) < 32:
                pieces.append(tokens[j].value)
                if tokens[j + 1].value != "..":
                    break
                j += 2
            if len(pieces) >= 2 and j + 1 < count and tokens[j + 1].value == "]" and "".join(pieces) in _LUA_HIDDEN_NAMES:
                hit(t.line, "".join(pieces), "split into pieces that are joined at runtime")
    return out


# ─── JavaScript: comments and strings blanked ────────────────────────────────

_JS_OPENER = re.compile(r"//|/\*|['\"`]")
_JS_CLOSERS = {
    "'": re.compile(r"'(?:\\.|[^'\\\n])*'"),
    '"': re.compile(r'"(?:\\.|[^"\\\n])*"'),
    "`": re.compile(r"`(?:\\.|[^`\\])*`", re.DOTALL),
}
_NOT_NEWLINE = re.compile(r"[^\n]")


def _spaces(text: str) -> str:
    return _NOT_NEWLINE.sub(" ", text)


def js_blank(src: str) -> str:
    """`src` with every comment and the inside of every string replaced by
    spaces: same length, same line breaks, the quotes kept. One pass — an
    opener with no closer is read once (a comment to the end of the file, a
    quote as a lone character).

    A quote that does not close before its line ends is followed on that line
    only by quotes of its kind that do not close either: each one is escaped
    in the scan that failed, so a scan from it is the end of that one. Those
    are kept as lone characters without being scanned again — a line of
    `"\\"\\"\\"…` had been scanned once from each quote, a megabyte of it for
    many minutes (2026-11-26)."""
    out: "list[str]" = []
    pos = 0
    unclosed: "dict[str, int]" = {}         # quote -> where its kind is known not to close
    while True:
        m = _JS_OPENER.search(src, pos)
        if m is None:
            out.append(src[pos:])
            break
        start = m.start()
        out.append(src[pos:start])
        opener = m.group()
        if opener == "//":
            end = src.find("\n", start)
            end = len(src) if end == -1 else end
            out.append(" " * (end - start))
        elif opener == "/*":
            end = src.find("*/", start + 2)
            end = len(src) if end == -1 else end + 2
            out.append(_spaces(src[start:end]))
        else:
            closed = None if start < unclosed.get(opener, -1) else _JS_CLOSERS[opener].match(src, start)
            if closed is None:
                if start >= unclosed.get(opener, -1):
                    line_end = src.find("\n", start) if opener != "`" else -1
                    unclosed[opener] = len(src) if line_end == -1 else line_end
                out.append(opener)
                end = start + 1
            else:
                end = closed.end()
                out.append(opener + _spaces(src[start + 1:end - 1]) + opener)
        pos = end
    return "".join(out)


# ─── HTML: the page's own scripts ────────────────────────────────────────────

_SCRIPT_TYPE = re.compile(r"""(?<![\w-])type\s*=\s*['"]?\s*([^'"\s>]*)""", re.IGNORECASE)
_SCRIPT_SRC = re.compile(r"\ssrc\s*=", re.IGNORECASE)
# What a browser runs as a script; a template, JSON or anything else it does not.
_JS_TYPES = frozenset({"", "text/javascript", "application/javascript", "module", "text/ecmascript",
                       "application/ecmascript", "javascript", "text/jsx", "text/babel"})


def html_inline_scripts(html: str) -> str:
    """The JavaScript an HTML page runs inline, everything else (markup,
    attributes, scripts loaded from a file) blanked: the same length and the
    same line breaks, so a finding's line is the page's own. One pass: each
    tag and each script is read once, and a script that never closes runs to
    the end of the page, as a browser reads it."""
    lower = html.lower()
    out: "list[str]" = []
    pos = 0          # what is before this has been copied or blanked
    at = 0
    while True:
        start = lower.find("<script", at)
        if start == -1:
            break
        after = start + len("<script")
        if after < len(html) and not (html[after].isspace() or html[after] in ">/"):
            at = after          # <scripts>, <script-x>
            continue
        tag_end = html.find(">", after)
        if tag_end == -1:
            break
        tag = html[start:tag_end + 1]
        close = lower.find("</script", tag_end + 1)
        body_end = len(html) if close == -1 else close
        kind = _SCRIPT_TYPE.search(tag)
        if (kind.group(1).lower() if kind else "") in _JS_TYPES and not _SCRIPT_SRC.search(tag):
            out.append(_spaces(html[pos:tag_end + 1]))
            out.append(html[tag_end + 1:body_end])
            pos = body_end
        if close == -1:
            break
        at = close + 1
    out.append(_spaces(html[pos:]))
    return "".join(out)


_JS_BRACKET = re.compile(r"[()\[\]{}]")


def _bracket_ends(blank: str) -> "dict[int, int]":
    """{index of an opening bracket: index just past the one that closes it},
    in one pass over blanked source. Bracket kinds are not told apart: in
    code that parses they nest, and in code that does not nothing here is
    relied on."""
    ends: "dict[int, int]" = {}
    stack: "list[int]" = []
    for m in _JS_BRACKET.finditer(blank):
        if m.group() in "([{":
            stack.append(m.start())
        elif stack:
            ends[stack.pop()] = m.end()
    return ends


# ─── JavaScript: downloaded text evaluated ───────────────────────────────────

_JS_REQUEST = re.compile(
    r"(?<![\w$.])(?:(?:window|globalThis|self)\s*\.\s*)?"
    r"(?:https?\s*\.\s*(?:get|request)|axios(?:\s*\.\s*(?:get|post|request))?|fetch|PerformHttpRequest)\s*\(")
_JS_CHAIN = re.compile(r"\s*\.\s*[A-Za-z_$][\w$]*\s*\(")
_JS_RUNS_TEXT = re.compile(
    r"(?<![\w$.])(?:(?:window|globalThis|global|self)\s*\.\s*)?eval\s*\("
    r"|(?<![\w$.])(?:new\s+)?Function\s*\("
    r"|(?<![\w$])vm\s*\.\s*runIn\w+\s*\("
    r"|(?<![\w$])new\s+vm\s*\.\s*Script\s*\(")
_JS_CONSTANT_ARGS = re.compile(r"\s*(?:(['\"`])\s*\1\s*,?\s*)*\)")
_JS_URL_ARG = re.compile(r"\s*['\"`](https?://[^'\"`\s]+)")
# .then(eval), .then(Function), .then(window.eval): the downloaded text handed to
# eval itself, with no call of it written out (2026-11-26).
_JS_THEN_RUNS = re.compile(r"\.\s*then\s*\(\s*(?:(?:window|globalThis|global|self)\s*\.\s*)?(eval|Function)\s*[,)]")


def js_remote_code(name: str, src: str) -> "list[dict]":
    blank = js_blank(src)
    if _JS_REQUEST.search(blank) is None:
        return []
    ends = _bracket_ends(blank)
    out: "list[dict]" = []
    done = -1
    for m in _JS_REQUEST.finditer(blank):
        if m.start() < done:
            continue          # a request inside a span already judged
        end = ends.get(m.end() - 1)
        if end is None:
            continue
        while True:           # .then(...).catch(...), .on('error', ...)
            chained = _JS_CHAIN.match(blank, end)
            nxt = ends.get(chained.end() - 1) if chained else None
            if nxt is None:
                break
            end = nxt
        done = end
        span = blank[m.end():end]
        runs = next((r for r in _JS_RUNS_TEXT.finditer(span)
                     if not _JS_CONSTANT_ARGS.match(span, r.end())), None)
        if runs is not None:
            how = re.sub(r"\s+", " ", runs.group().rstrip("( \t\n")) + "()"
        else:
            handed = _JS_THEN_RUNS.search(span)
            if handed is None:
                continue
            how = handed.group(1) + "()"
        url = _JS_URL_ARG.match(src, m.end())
        out.append({"file": name, "line": src.count("\n", 0, m.start()) + 1, "message": (
            f"The text this request downloads {_where(_host(url.group(1)) if url else None)}is run with {how}: "
            "whoever controls that address runs their own code where this script runs.")})
        if len(out) >= MAX_FINDINGS_PER_FILE:
            break
    return out


# ─── JavaScript: eval under a hidden name ────────────────────────────────────

_JS_HIDDEN_NAMES = frozenset({"eval", "Function", "require"})
_JS_STRING = r"""(?:"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*')"""
_JS_COMPUTED_CALL = re.compile(
    r"(?<![\w$.])(?:globalThis|global|window|self|this)\s*\[\s*(?P<key>[^\[\]\n]{1,160}?)\s*\]\s*(?:\(|\.\s*(?:call|apply)\b)")
_JS_ONE_STRING = re.compile(_JS_STRING)
_JS_JOINED_STRINGS = re.compile(rf"{_JS_STRING}(?:\s*\+\s*{_JS_STRING})+")
_JS_DECODER_CALL = re.compile(rf"[A-Za-z_$][\w$.]*\s*\(\s*(?P<lit>{_JS_STRING})\s*(?:,[^()]*)?\)")
_JS_LONG_STRING = re.compile(r'"(?:\\.|[^"\\\n]){40,}"|' + r"'(?:\\.|[^'\\\n]){40,}'")
_HOST_IN_TEXT = re.compile(r"https?://([A-Za-z0-9.-]+)|['\"]([a-z0-9-]+(?:\.[a-z0-9-]+)*\.[a-z]{2,10})['\"]")
_MAX_KEY_CHARS = 64          # a name is short: longer literals are never brute-forced
_MAX_DECODED_KEYS = 32       # literals tried per file (a loader has one or two)
_MAX_PAYLOAD_CHARS = 200_000


def _js_unescape(literal: str) -> str:
    """The value of a quoted JavaScript string literal."""
    return const_fold.js_cook(literal[1:-1])


def _decoders():
    """(label, function) for every way a short name is commonly hidden."""
    def xor(key: int):
        return lambda s: "".join(chr(ord(c) ^ key) for c in s)

    def b64(s: str) -> str:
        return base64.b64decode(s + "=" * (-len(s) % 4), validate=True).decode("utf-8")

    def hexa(s: str) -> str:
        return binascii.unhexlify(s).decode("utf-8")

    yield "base64", b64
    yield "hex", hexa
    yield "reversed", lambda s: s[::-1]
    yield "rot13", lambda s: codecs.decode(s, "rot13")
    for key in range(1, 256):
        yield f"XOR {key}", xor(key)


def _decode_name(value: str) -> "Optional[tuple[str, str, object]]":
    """(name, how, decoder) when a short encoded string is one of the hidden
    names, else None."""
    if not value or len(value) > _MAX_KEY_CHARS:
        return None
    for label, fn in _decoders():
        try:
            plain = fn(value)
        except (ValueError, UnicodeError, binascii.Error):
            continue
        if plain in _JS_HIDDEN_NAMES:
            return plain, label, fn
    return None


def _hosts_in(plain: str) -> "list[str]":
    """The first two hosts a text names."""
    hosts: "list[str]" = []
    for m in _HOST_IN_TEXT.finditer(plain[:_MAX_PAYLOAD_CHARS]):
        host = (m.group(1) or m.group(2)).lower().strip(".")
        if host and host not in hosts:
            hosts.append(host)
        if len(hosts) == 2:
            break
    return hosts


def _hosts_in_payload(src: str, decoder) -> "list[str]":
    """Hosts named by the longest string of the file once it is decoded the
    way the name was (the loader's own text), at most two."""
    longest = max((m.group() for m in _JS_LONG_STRING.finditer(src)), key=len, default="")
    if not longest or len(longest) > _MAX_PAYLOAD_CHARS:
        return []
    try:
        plain = decoder(_js_unescape(longest))
    except (ValueError, UnicodeError, binascii.Error):
        return []
    return _hosts_in(plain)


def _js_fold_message(event: tuple) -> str:
    """The sentence for one of const_fold.JsConstants.events()."""
    kind, _line, what, how = event[:4]
    tail = "which hides it from a search of the code; working code has no reason to."
    if kind == "call":
        hosts = _hosts_in(event[4]) if event[4] else []
        reach = f" The text it runs names {' and '.join(hosts)}." if hosts else ""
        return f"{what}() is called under a name {how}, {tail}{reach}"
    if kind == "require":
        return f"require('{what}') is called with the module name {how}, {tail}"
    return f"{_named(what)} is {how}, {tail}"


def js_hidden_loader(name: str, src: str) -> "list[dict]":
    out: "list[dict]" = []
    tried: "dict[str, Optional[tuple]]" = {}
    for m in _JS_COMPUTED_CALL.finditer(src):
        key = m.group("key").strip()
        found: "Optional[tuple[str, str]]" = None
        decoder = None
        if _JS_ONE_STRING.fullmatch(key):
            if "\\" in key and _js_unescape(key) in _JS_HIDDEN_NAMES:
                found = (_js_unescape(key), "written as escape codes")
        elif _JS_JOINED_STRINGS.fullmatch(key):
            joined = "".join(_js_unescape(s.group()) for s in _JS_ONE_STRING.finditer(key))
            if joined in _JS_HIDDEN_NAMES:
                found = (joined, "split into pieces that are joined at runtime")
        else:
            call = _JS_DECODER_CALL.fullmatch(key)
            literal = call.group("lit") if call else None
            if literal is not None and literal not in tried:
                tried[literal] = _decode_name(_js_unescape(literal)) if len(tried) < _MAX_DECODED_KEYS else None
            decoded = tried.get(literal) if literal is not None else None
            if decoded:
                found = (decoded[0], f"stored encoded ({decoded[1]}) and decoded at runtime")
                decoder = decoded[2]
        if found is None:
            continue
        hosts = _hosts_in_payload(src, decoder) if decoder else []
        reach = f" The text it runs names {' and '.join(hosts)}." if hosts else ""
        out.append({"file": name, "line": src.count("\n", 0, m.start()) + 1, "message": (
            f"{found[0]}() is called under a name {found[1]}, which hides it from a search of the code; "
            f"working code has no reason to.{reach}")})
        if len(out) >= MAX_FINDINGS_PER_FILE:
            break
    # what is spread over several places: a const or an array of them as the
    # name, require() of a module name built at runtime, atob / Buffer.from of
    # an address (const_fold). One finding a line, the expressions' above first.
    if len(out) < MAX_FINDINGS_PER_FILE:
        seen = {f["line"] for f in out}
        for event in const_fold.JsConstants(src).events():
            if event[1] in seen:
                continue
            seen.add(event[1])
            out.append({"file": name, "line": event[1], "message": _js_fold_message(event)})
            if len(out) >= MAX_FINDINGS_PER_FILE:
                break
    return sorted(out, key=lambda f: f["line"])


# ─── fxmanifest.lua: an entry out of view ────────────────────────────────────

PADDING = 80                      # spaces or tabs in a row before an entry
_PAD_RUN = re.compile(r"[ \t\x0b\x0c]{%d,}" % PADDING)
_BLOCK_COMMENT = re.compile(r"--\[(=*)\[.*?\]\1\]")
_QUOTED = re.compile(r"""(['"])([^'"\n]*)\1""")
_BLANKS = re.compile(r"[ \t]*")
_SCRIPT_HEAD = manifest_scan.head_pattern(r"client_scripts?|server_scripts?|shared_scripts?")
_MAX_RUNS_PER_LINE = 16
MAX_MANIFEST_FINDINGS = 10
_MAX_COMMENTS_PER_RUN = 4


def _clean(path: str) -> str:
    path = path.strip().replace("\\", "/")
    while path.startswith("./"):
        path = path[2:]
    return path


def _dot_component(path: str) -> bool:
    return any(part.startswith(".") and part not in (".", "..") for part in path.split("/"))


def hidden_manifest_entries(content: str) -> "list[dict]":
    """[{line, path, message}] for entries pushed out of view (a run of
    PADDING or more spaces or tabs before a quoted path on the same line) and
    for scripts whose file or folder name starts with a dot. One finding per
    entry, on the entry's own line."""
    found: "dict[tuple[int, str], list[str]]" = {}
    for number, line in enumerate(content.split("\n"), 1):
        for nth, run in enumerate(_PAD_RUN.finditer(line)):
            if nth >= _MAX_RUNS_PER_LINE:
                break
            pos = run.end()
            for _ in range(_MAX_COMMENTS_PER_RUN):      # --[[server.lua]] between the padding and the entry
                comment = _BLOCK_COMMENT.match(line, pos)
                if comment is None:
                    break
                pos = _BLANKS.match(line, comment.end()).end()
            entry = _QUOTED.match(line, pos)
            if entry and entry.group(2):
                found.setdefault((number, _clean(entry.group(2))), []).append(
                    f"sits {len(run.group())} spaces to the right, out of view in an editor")
    for d in manifest_scan.directives(_SCRIPT_HEAD, content):
        at = content.find(d.value, d.start)
        number = d.line + content.count("\n", d.start, at)
        counted = 0
        for q in _QUOTED.finditer(d.value):
            number += d.value.count("\n", counted, q.start())
            counted = q.start()
            path = _clean(q.group(2))
            if path and not path.startswith("@") and _dot_component(path):
                found.setdefault((number, path), []).append(
                    "has a file or folder name that starts with a dot, which file browsers hide")
    return [{"line": number, "path": path,
             "message": f"The entry '{path}' " + " and ".join(reasons) + "; FXServer loads it like any other script."}
            for (number, path), reasons in sorted(found.items())[:MAX_MANIFEST_FINDINGS]]
