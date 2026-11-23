"""What a resource's Lua sends its NUI page, and what it answers the page's
NUI callbacks — read without running it (Design mode, 2026-11-23).

Design mode shows a generated page the way the game shows it, so it needs the
messages the client Lua really sends (SendNUIMessage) and the answers the page
really gets (cb(...)). Real resources build both before they send them: a
payload a helper returns, a local table filled field by field, a message made
from a helper's parameters, an answer the server gives, which the database
gives it. A literal-only reading found none of that, so a HUD opened on its
settings menu and an MDT search threw on `{"ok":true}`.

This is a small abstract interpreter over lua_ast. It runs every handler of
the client Lua — commands, events, NUI callbacks, threads, exports, the
files' top-level code — with what can be known: literals, Config, the
resource's own functions and tables, the arguments of each call site. What
can't be known (a native's result, a value set elsewhere at run time) stays
Unknown, with the kind the code shows (a comparison is a boolean, arithmetic a
number), and is given a sample value at the end (nui_samples).

  - A local table gets its constructor and every later `t.x = …`.
  - An `if` whose condition is unknown runs every branch; what follows sees
    the richest state: per field, the value that shows more (a table with
    more in it, a value over nothing, a flag that is on), ties going to the
    branch — `else` first — so a HUD is in its vehicle, its rings full.
  - A call to a resource function runs it with the call's arguments: one
    message per call site, `openUI('settings')` and `openUI('pause')` alike.
  - `a and 'show' or 'hide'` is both: one message per literal branch.
  - A callback that asks the server (lib.callback.await, TriggerCallback,
    TriggerServerCallback) gets what the server's registration returns or
    passes to its own cb; a database read gives rows shaped by its SELECT.

Every message is recorded with where it was sent from: by code that takes NUI
focus (SetNuiFocus with a first argument other than `false`, anywhere on the
stack) — a screen — or not. nui_preview turns that into roles and screens.

Nothing is executed, and the work is bounded: a step budget for the whole
resource (MAX_STEPS), at most MAX_DEPTH nested calls, each function entered at
most MAX_CALLS_PER_FUNCTION times per handler, loops run once (a known list
or table up to MAX_ITERATIONS items), strings and payloads capped. Past a
limit a value is Unknown, never an error. Pure.
"""
from __future__ import annotations

import json
import math
import re
from collections import deque
from typing import Optional

import lua_ast
import nui_samples

Node = lua_ast.Node

MAX_STEPS = 150_000
MAX_DEPTH = 6
MAX_CALLS_PER_FUNCTION = 24
MAX_ITERATIONS = 60
MAX_NEST = 150
MAX_STRING = 4000
MAX_TABLE_ITEMS = 200
MAX_PAYLOAD_NODES = 2000
MAX_SHALLOW_SENDS = 40
MAX_MODES = 6
# A field whose value picks what a screen shows: a screen for each word it can be.
_MODE_FIELDS = re.compile(r"^(?:mode|panel|view|tab|page|screen|section|menu|app|step|stage|kind|type|state)$",
                          re.IGNORECASE)
SHALLOW_STEPS = 3000
MAX_SQL = 20_000
ROWS = 3
NESTED_ROWS = 2

SEND = frozenset({"SendNUIMessage", "SendNuiMessage"})
_NUI_REGISTER = frozenset({"RegisterNUICallback", "RegisterNuiCallback", "RegisterRawNuiCallback"})
_EVENT_REGISTER = frozenset({"RegisterNetEvent", "AddEventHandler", "RegisterClientEvent", "RegisterServerEvent"})
_THREADS = frozenset({"CreateThread", "CreateThreadNow", "SetTimeout"})
_SERVER_REGISTER = frozenset({"CreateCallback", "RegisterServerCallback"})
_CLIENT_ASK = frozenset({"TriggerCallback", "TriggerServerCallback"})
_BOOL_NATIVE = re.compile(r"^(?:Is|Has|Does|Are|Can|Network(?:Is|Has|Does))[A-Z]")

_DB_KINDS = {
    "query": "rows", "fetchAll": "rows", "fetch": "rows", "rawExecute": "rows",
    "single": "row", "fetchSingle": "row", "prepare": "row",
    "scalar": "number", "fetchScalar": "number",
    "insert": "number", "update": "number", "execute": "execute",
}


# ─── values ───────────────────────────────────────────────────────────────────

class Unknown:
    """A value only the running game knows. `kind` is what the code says it is:
    'number', 'bool', 'string', 'table' or None; `default`, the value a file's
    local starts with before the game changes it (`local position = 'right'`),
    which the page is sent when it shows something."""
    __slots__ = ("kind", "default", "words")

    def __init__(self, kind: Optional[str] = None, default=None, words=None):
        self.kind = kind
        self.default = default
        self.words = words

    def __repr__(self) -> str:
        return f"Unknown({self.kind or ''})"


class _Many(list):
    """What a call nothing is known about returns: as many unknown values as
    are asked for (`local x, y = GetScriptGfxPosition(…)`)."""


UNKNOWN = Unknown()
U_NUM, U_BOOL, U_STR, U_TABLE = Unknown("number"), Unknown("bool"), Unknown("string"), Unknown("table")
_UNKNOWN_OF = {None: UNKNOWN, "number": U_NUM, "bool": U_BOOL, "string": U_STR, "table": U_TABLE}


class _Falsy:
    """The falsy value of a condition that is not known: nil or false."""

    def __repr__(self) -> str:
        return "FALSY"


FALSY = _Falsy()


class Choice:
    """One of several values, when what picks between them is not known."""
    __slots__ = ("options",)

    def __init__(self, options: list):
        self.options = options

    @staticmethod
    def of(options: list):
        flat = []
        for o in options:
            for x in (o.options if isinstance(o, Choice) else [o]):
                if not any(x is y or (type(x) is type(y) and _plain(x) and x == y) for y in flat):
                    flat.append(x)
        return flat[0] if len(flat) == 1 else Choice(flat[:8])


class Func:
    __slots__ = ("node", "scope", "file")

    def __init__(self, node: Node, scope, file):
        self.node, self.scope, self.file = node, scope, file


class Sink:
    """The `cb` a NUI callback (or a QBCore/ESX server callback) is given:
    what it is called with."""
    __slots__ = ("answers",)

    def __init__(self):
        self.answers: list = []


class Rows(list):
    """Rows a database read returns."""


class _Returned(list):
    """The values of one `return`; `literal` when its first is written as a
    literal."""
    literal = False


class _Varargs:
    __slots__ = ("values",)

    def __init__(self, values):
        self.values = list(values)


def _plain(v) -> bool:
    return v is None or isinstance(v, (bool, int, float, str))


def _known(v) -> bool:
    return not isinstance(v, (Unknown, Choice, _Falsy))


def truth(v) -> Optional[bool]:
    """Lua truthiness: True, False, or None when it can't be known."""
    if v is None or v is False or v is FALSY:
        return False
    if isinstance(v, Unknown):
        return None
    if isinstance(v, Choice):
        found = {truth(o) for o in v.options}
        return found.pop() if len(found) == 1 else None
    return True


def kind_of(v) -> Optional[str]:
    if isinstance(v, bool):
        return "bool"
    if isinstance(v, (int, float)):
        return "number"
    if isinstance(v, str):
        return "string"
    if isinstance(v, (dict, list)):
        return "table"
    if isinstance(v, Unknown):
        return v.kind
    if isinstance(v, Choice):
        kinds = {kind_of(o) for o in v.options if o is not FALSY}
        return kinds.pop() if len(kinds) == 1 else None
    return None


def _trivial(v) -> bool:
    return v is False or v == 0 and not isinstance(v, bool) or v == "" or (isinstance(v, (dict, list)) and not v)


def richness(v, budget: Optional[list] = None, depth: int = 0) -> float:
    """How much of a value would show: nothing 0, a zero, an empty string or
    an off flag .5, any other value (or one the game fills in) 1, a table 1
    plus its contents."""
    if budget is None:
        budget = [400]
    budget[0] -= 1
    if v is None or v is FALSY:
        return 0.0
    if isinstance(v, (dict, list)):
        if not v:
            return 0.5
        if depth > 6 or budget[0] <= 0:
            return 1.0
        items = v.values() if isinstance(v, dict) else v
        total = 1.0
        for i, x in enumerate(items):
            if i >= 50 or budget[0] <= 0:
                break
            total += richness(x, budget, depth + 1)
        return total
    if isinstance(v, Choice):
        return max((richness(o, budget, depth) for o in v.options), default=0.0)
    if _trivial(v):
        return 0.5
    return 1.0


def _lua_str(v) -> Optional[str]:
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, int):
        return str(v)
    if isinstance(v, float):
        if v != v or v in (math.inf, -math.inf):
            return None
        return str(int(v)) + ".0" if v.is_integer() and abs(v) < 1e15 else repr(v)
    if isinstance(v, str):
        return v
    return None


def _number(text: str):
    try:
        return int(text, 0)
    except ValueError:
        try:
            value = float(text)
        except ValueError:
            return U_NUM
        return value if value == value and value not in (math.inf, -math.inf) else U_NUM


def _poor(v) -> bool:
    return v is None or v is FALSY or v is False or (isinstance(v, (dict, list)) and not v) or failure(v)


def failure(v) -> bool:
    """A table that says it failed: {ok = false, ...}, {success = false}, {error = ...}."""
    if not isinstance(v, dict):
        return False
    for key in ("ok", "success", "status"):
        if v.get(key) is False:
            return True
    return ("error" in v or "err" in v) and v.get("ok") is not True and v.get("success") is not True


def choose(candidates: list):
    """The value to go on with among those a function returns (or a callback
    answers): never nil, an empty table or a failure when anything else is
    there; the richest table; else the last."""
    if not candidates:
        return None
    settled = []
    for c in candidates:
        if isinstance(c, Choice):
            good = [o for o in c.options if not _poor(o)]
            c = Choice.of(good) if good else c
        settled.append(c)
    candidates = settled
    pool = [c for c in candidates if not _poor(c)] or candidates
    tables = [c for c in pool if isinstance(c, (dict, list))
              or (isinstance(c, Choice) and any(isinstance(o, (dict, list)) for o in c.options))]
    if tables:
        best, best_rich = None, -1.0
        for c in tables:
            r = richness(c)
            if r >= best_rich:
                best, best_rich = c, r
        return best
    return pool[-1]


# ─── SQL: the columns a SELECT gives ─────────────────────────────────────────

_SQL_COMMENT_RE = re.compile(r"--[^\n]*|/\*.*?\*/", re.DOTALL)
_SQL_SELECT_RE = re.compile(r"\s*select\s+(?:distinct\s+|all\s+)?", re.IGNORECASE)
_SQL_ALIAS_RE = re.compile(r"\s+as\s+[`\"']?([A-Za-z_]\w{0,63})[`\"']?\s*$", re.IGNORECASE)
_SQL_IMPLICIT_RE = re.compile(r"(?:\)|[\w`\"])\s+[`\"]?([A-Za-z_]\w{0,63})[`\"]?\s*$")
_SQL_COLUMN_RE = re.compile(r"(?:[`\"]?\w+[`\"]?\s*\.\s*)*[`\"]?([A-Za-z_]\w{0,63})[`\"]?")
_SQL_KEYWORDS = frozenset({"end", "null", "asc", "desc", "distinct", "and", "or", "not", "then", "else", "when",
                           "case", "is", "in", "like", "from", "true", "false", "unsigned", "signed"})


def select_columns(sql: str) -> "Optional[list[str]]":
    """The keys of a row `sql` returns (`SELECT a, t.b, CONCAT(x, y) AS c` →
    a, b, c), or None for `*`, a query that is not a SELECT, or one that
    can't be read. One pass."""
    if not isinstance(sql, str) or len(sql) > MAX_SQL:
        return None
    text = _SQL_COMMENT_RE.sub(" ", sql)
    m = _SQL_SELECT_RE.match(text)
    if not m:
        return None
    parts, depth, quote, i, start, n = [], 0, None, m.end(), m.end(), len(text)
    while i < n:
        c = text[i]
        if quote:
            if c == quote:
                quote = None
        elif c in "'\"`":
            quote = c
        elif c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
        elif depth == 0 and c == ",":
            parts.append(text[start:i])
            start = i + 1
        elif depth == 0 and c in "fF" and text[i:i + 4].lower() == "from" \
                and not (text[i - 1].isalnum() or text[i - 1] == "_") \
                and (i + 4 >= n or not (text[i + 4].isalnum() or text[i + 4] == "_")):
            break
        i += 1
    parts.append(text[start:i])
    keys: "list[str]" = []
    for part in parts:
        p = " ".join(part.split())
        if not p:
            return None
        if p == "*" or p.endswith(".*"):
            return None
        alias = _SQL_ALIAS_RE.search(p)
        if alias:
            key = alias.group(1)
        else:
            implicit = _SQL_IMPLICIT_RE.search(p)
            column = _SQL_COLUMN_RE.fullmatch(p)
            if column:
                key = column.group(1)
            elif implicit and implicit.group(1).lower() not in _SQL_KEYWORDS:
                key = implicit.group(1)
            else:
                continue
        if key.lower() not in _SQL_KEYWORDS and key not in keys:
            keys.append(key)
        if len(keys) >= 40:
            break
    return keys or None


# ─── scopes ───────────────────────────────────────────────────────────────────

class Scope:
    __slots__ = ("vars", "parent")

    def __init__(self, parent=None):
        self.vars: dict = {}
        self.parent = parent


class FileScope(Scope):
    """A file's top-level locals. `mutable`: the ones code assigns again — at
    run time they hold whatever the game last put there, so a handler reads
    them as Unknown (`local settings = nil`, filled when the player loads)."""
    __slots__ = ("file", "mutable", "initial", "words")

    def __init__(self, file):
        super().__init__(None)
        self.file = file
        self.mutable: "set[str]" = set()
        self.initial: dict = {}
        # The words code sets a local to (`panelMode = 'market'`): a screen each.
        self.words: "dict[str, list[str]]" = {}


class FileInfo:
    def __init__(self, lua_file, index: int):
        self.name = lua_file.name
        self.ast = lua_file.ast
        self.role = lua_file.role
        self.index = index
        self.scope = FileScope(self)
        self.sends: "list[Node]" = []
        self.nui_registrations: "list[Node]" = []
        self.home: "dict[int, Node]" = {}         # id(send or registration) → its function (None: top level)
        self.focus: "set[int]" = set()            # id(Function) that take NUI focus
        self.functions: "dict[str, Node]" = {}    # lua_ast.module_functions, from the same pass
        self.server_registrations: "list[tuple[str, str, Node]]" = []
        if self.ast is not None:
            self._scan()

    def _scan(self) -> None:
        """One pass over the file: its sends, NUI callbacks, the functions
        that take focus, the names bound to functions, server callbacks, and
        which top-level locals code assigns again."""
        top_locals: "dict[str, Optional[Node]]" = {}
        for stmt in self.ast.body:
            if stmt.kind == "Local":
                for i, name in enumerate(stmt.names):
                    top_locals[name] = stmt.values[i] if i < len(stmt.values) else None
            elif stmt.kind == "LocalFunction":
                top_locals[stmt.name] = stmt.func
        assigned: "dict[str, list]" = {}
        stack: list = [(n, None) for n in reversed(self.ast.body)]
        while stack:
            n, fn = stack.pop()
            kind = n.kind
            if kind == "Function":
                inner = n
            else:
                inner = fn
                if kind == "Assign":
                    for i, t in enumerate(n.targets):
                        value = n.values[i] if i < len(n.values) else None
                        if t.kind == "Name":
                            assigned.setdefault(t.name, []).append(value)
                            if value is not None and value.kind == "Function":
                                self.functions[t.name] = value
                elif kind == "CompoundAssign":
                    if n.target.kind == "Name":
                        assigned.setdefault(n.target.name, []).append(None)
                elif kind == "LocalFunction":
                    self.functions[n.name] = n.func
                elif kind == "FunctionDecl":
                    if n.target.kind == "Name":
                        self.functions[n.target.name] = n.func
                elif kind == "Local":
                    for name, value in zip(n.names, n.values):
                        if value.kind == "Function":
                            self.functions[name] = value
                elif kind == "Call":
                    name = lua_ast.final_name(n)
                    if name in SEND:
                        self.sends.append(n)
                        self.home[id(n)] = fn
                    elif name in _NUI_REGISTER:
                        self.nui_registrations.append(n)
                        self.home[id(n)] = fn
                    elif name == "SetNuiFocus":
                        if fn is not None and n.args and n.args[0].kind != "False":
                            self.focus.add(id(fn))
                    elif n.args and n.args[0].kind == "String":
                        dotted = lua_ast.dotted(n.func) or ""
                        if dotted == "lib.callback.register" or name in _SERVER_REGISTER:
                            self.server_registrations.append(
                                (n.args[0].value, "lib" if dotted == "lib.callback.register" else "cb", n.args[-1]))
            children = []
            for value in n.__dict__.values():
                if isinstance(value, Node):
                    children.append(value)
                elif isinstance(value, (list, tuple)):
                    pending = [value]
                    while pending:
                        seq = pending.pop()
                        for item in seq:
                            if isinstance(item, Node):
                                children.append(item)
                            elif isinstance(item, (list, tuple)):
                                pending.append(item)
            stack.extend((c, inner) for c in reversed(children))
        for name, first in top_locals.items():
            later = assigned.get(name)
            if not later:
                continue
            words = [v.value for v in [first] + later if v is not None and v.kind == "String"
                     and 0 < len(v.value) <= 40]
            if len(set(words)) > 1:
                self.scope.words[name] = list(dict.fromkeys(words))[:MAX_MODES]
            # `local closeUI` … `closeUI = function(...) end`: a function declared ahead of its body.
            if (first is None or first.kind in ("Nil", "Function")) and all(
                    v is not None and v.kind == "Function" for v in later) and len(later) == 1:
                continue
            self.scope.mutable.add(name)


# ─── a run: one handler, from its first line ─────────────────────────────────

class OutOfSteps(Exception):
    pass


class _Log:
    __slots__ = ("gen", "entries", "parent")

    def __init__(self, gen: int, parent):
        self.gen, self.entries, self.parent = gen, [], parent


_ABSENT = object()


class Frame:
    __slots__ = ("fn", "file", "bound", "returns", "screen")

    def __init__(self, fn: Optional[Node], file: FileInfo, bound: dict):
        self.fn, self.file, self.bound = fn, file, bound
        self.returns: list = []
        self.screen = None


class ScreenRun:
    """Messages sent while code that took NUI focus ran: one screen."""

    def __init__(self, frame: Frame, root: tuple, order: int):
        self.frame = frame
        self.root = root
        self.order = order
        self.records: "list[int]" = []
        self.openers: "list[int]" = []


class Record:
    __slots__ = ("payload", "text", "sampled", "samples", "file", "line", "order", "screen", "opener", "root",
                 "index")

    def __init__(self, **kw):
        for k, v in kw.items():
            setattr(self, k, v)


class Budget:
    def __init__(self, steps: int = MAX_STEPS):
        self.left = steps


class Program:
    """One side of a resource (client or server): its files, globals, the
    handlers still to run, and what they sent."""

    def __init__(self, files: "list[FileInfo]", budget: Budget, usage: nui_samples.PageUsage,
                 server: "Optional[Program]" = None):
        self.files = files
        self.budget = budget
        self.usage = usage
        self.server = server
        self.globals: dict = {}
        self.queue: deque = deque()
        self.seen: "set[int]" = set()
        self.reached: "set[int]" = set()
        self.records: "list[Record]" = []
        self.screens: "list[ScreenRun]" = []
        self.callbacks: "list[dict]" = []
        self.registrations: "dict[str, tuple]" = {}
        self.answers: dict = {}
        self.order = 0
        self.cut = False                    # the budget or the nesting stopped a handler short

    # -- handlers
    def enqueue(self, func: Func, kind: str, name=None) -> None:
        if id(func.node) in self.seen:
            return
        self.seen.add(id(func.node))
        self.queue.append((func, kind, name))

    def run(self) -> None:
        self.chunks()
        self._drain()
        # Code no handler reached (a branch never taken, a function only
        # called from where we stopped): its own function, from its first line.
        for f in self.files:
            for node in f.sends + f.nui_registrations:
                fn = f.home.get(id(node))
                if id(node) in self.reached or fn is None or id(fn) in self.seen:
                    continue
                self.enqueue(Func(fn, f.scope, f), "other")
                self._drain()
        # A send still not reached (nested past MAX_NEST, the budget spent):
        # its table as written, with what the file itself knows.
        shallow = 0
        for f in self.files:
            for node in f.sends:
                if not self.cut or id(node) in self.reached or not node.args or shallow >= MAX_SHALLOW_SENDS:
                    continue
                shallow += 1
                self.budget, spent = Budget(SHALLOW_STEPS), self.budget
                try:
                    run = Run(self, ("other", None), shallow=True)
                    frame = Frame(f.home.get(id(node)), f, {})
                    run.push(frame)
                    try:
                        run.emit(run.eval(node.args[0], f.scope), node)
                    finally:
                        run.pop(frame)
                except (OutOfSteps, RecursionError):
                    pass
                finally:
                    self.budget = spent

    def chunks(self) -> None:
        """Every file's top-level code, shared files first: Config, the
        files' own locals and functions, the handlers they register."""
        for f in self.files:
            if f.ast is not None:
                self._guarded(lambda f=f: Run(self, ("chunk", None), chunk=True).chunk(f))
        for f in self.files:
            for name in f.scope.mutable:
                if name in f.scope.vars:
                    f.scope.initial[name] = f.scope.vars[name]

    def _drain(self) -> None:
        while self.queue and self.budget.left > 0:
            func, kind, name = self.queue.popleft()
            self._guarded(lambda: Run(self, (kind, name)).handler(func))

    def _guarded(self, job) -> None:
        if self.budget.left <= 0:
            return
        try:
            job()
        except (OutOfSteps, RecursionError):
            pass

    # -- the server's side of a callback
    def answer(self, name) -> object:
        if self.server is None or not isinstance(name, str):
            return UNKNOWN
        return self.server.server_answer(name)

    def server_answer(self, name: str):
        if name in self.answers:
            return self.answers[name]
        self.answers[name] = UNKNOWN            # asked again while it runs: unknown
        found = self.registrations.get(name)
        if found is None or self.budget.left <= 0:
            return UNKNOWN
        kind, func = found
        value = UNKNOWN
        try:
            value = Run(self, ("server", name)).server_handler(func, kind)
        except (OutOfSteps, RecursionError):
            pass
        self.answers[name] = value
        return value


class Run:
    def __init__(self, program: Program, root: tuple, chunk: bool = False, shallow: bool = False):
        self.p = program
        self.root = root
        self.is_chunk = chunk
        self.shallow = shallow                      # a table as written: no calls followed
        self.frames: "list[Frame]" = []
        self.views: "dict[int, dict]" = {}
        self.globals: dict = {}
        # What a run's own writes lie over: id(view) → its FileScope, id(globals) → None.
        self.overlays: "dict[int, Optional[FileScope]]" = {id(self.globals): None}
        self.log: Optional[_Log] = None
        self.gen = 0
        self.born: "dict[int, int]" = {}
        self.keep: list = []
        self.calls: "dict[int, int]" = {}
        self.nest = 0
        self.trips = 1                              # body runs of the loops this statement is in
        self.screen: Optional[ScreenRun] = None

    # -- bookkeeping
    def tick(self, n: int = 1) -> None:
        self.p.budget.left -= n
        if self.p.budget.left <= 0:
            self.p.cut = True
            raise OutOfSteps()

    def new(self, obj):
        self.born[id(obj)] = self.log.gen if self.log is not None else 0
        self.keep.append(obj)
        return obj

    def scope(self, parent) -> Scope:
        s = Scope(parent)
        self.new(s.vars)
        return s

    def write(self, container, key, value) -> None:
        log = self.log
        if isinstance(container, list):
            if not isinstance(key, int) or key < 0 or key > len(container):
                return
            if log is not None and self.born.get(id(container), -1) < log.gen:
                log.entries.append((container, key, key < len(container),
                                    container[key] if key < len(container) else None))
            if key == len(container):
                if len(container) < MAX_TABLE_ITEMS:
                    container.append(value)
            else:
                container[key] = value
            return
        if log is not None and self.born.get(id(container), -1) < log.gen:
            log.entries.append((container, key, key in container, container.get(key)))
        if key in container or len(container) < MAX_TABLE_ITEMS:
            container[key] = value

    def begin(self) -> _Log:
        self.gen += 1
        self.log = _Log(self.gen, self.log)
        return self.log

    def end(self, log: _Log) -> dict:
        finals: dict = {}
        for c, k, _had, _old in log.entries:
            key = (id(c), k)
            if key not in finals:
                if isinstance(c, list):
                    finals[key] = (c, k, k < len(c), c[k] if k < len(c) else None)
                else:
                    finals[key] = (c, k, k in c, c.get(k))
        for c, k, had, old in reversed(log.entries):
            if isinstance(c, list):
                if had and k < len(c):
                    c[k] = old
                elif not had:
                    del c[k:]
            elif had:
                c[k] = old
            else:
                c.pop(k, None)
        self.log = log.parent
        return finals

    def join(self, branches: "list[dict]") -> None:
        """Every field a branch set, at the richest value any branch gave it
        (or the one before, when that shows more); ties to the earliest branch
        in `branches` — the caller lists `else` first."""
        keys: dict = {}
        for finals in branches:
            for key, entry in finals.items():
                keys.setdefault(key, entry[:2])
        for key, (c, k) in keys.items():
            best, best_rich = _ABSENT, -1.0
            for finals in branches:
                entry = finals.get(key)
                if entry is None:
                    continue
                r = richness(entry[3]) if entry[2] else -0.5
                if r > best_rich:
                    best, best_rich = entry, r
            if isinstance(c, list):
                before_present = k < len(c)
                before = c[k] if before_present else None
            else:
                before_present = k in c
                before = c.get(k)
                if not before_present and id(c) in self.overlays:
                    # Not set in this run: what the file or the globals hold —
                    # at run time, for a local the game changes, unknown.
                    before_present, before = True, self.underneath(c, k)
            if best is _ABSENT or (before_present and richness(before) > best_rich):
                continue
            value = best[3] if best[2] else None
            if before_present and before is not None:
                # A value worked out, then set again in a special case (a
                # clamp, a fallback): the worked-out value. A real default —
                # true, 1.0, 'right', a `useMph = false` — beats a value only
                # the game knows; a placeholder 0 or '', or a state flag that
                # starts off (`inVehicle = false`), does not.
                if isinstance(before, Unknown) and _plain(value) and value is not None:
                    continue
                if isinstance(value, Unknown) and _plain(before) and (
                        not _trivial(before) or (before is False and not nui_samples.FLAG_TRUE.match(str(k)))):
                    continue
            if best[2]:
                self.write(c, k, best[3])
            elif before_present and not isinstance(c, list):
                self.write(c, k, None)

    # -- frames and screens
    def push(self, frame: Frame) -> None:
        self.frames.append(frame)
        if self.screen is None and frame.fn is not None and id(frame.fn) in frame.file.focus:
            self.p.order += 1
            self.screen = frame.screen = ScreenRun(frame, self.root, self.p.order)

    def pop(self, frame: Frame) -> None:
        self.frames.pop()
        if frame.screen is not None:
            self.p.screens.append(frame.screen)
            self.screen = None

    @property
    def frame(self) -> Frame:
        return self.frames[-1]

    # -- entry points
    def chunk(self, f: FileInfo) -> None:
        frame = Frame(None, f, {})
        self.push(frame)
        try:
            self.block(f.ast.body, f.scope)
        finally:
            self.pop(frame)

    def handler(self, func: Func) -> None:
        kind, name = self.root
        params = func.node.params
        args: list = [UNKNOWN] * len(params)
        if kind == "nui":
            sink = Sink()
            if params:
                args[0] = U_TABLE
            if len(params) > 1:
                args[1] = sink
            self.invoke(func, args)
            self.p.callbacks.append({"name": name, "sink": sink, "file": func.file.name,
                                     "line": func.node.line})
            return
        if kind == "command" and params:
            args[0] = U_NUM
        self.invoke(func, args)

    def server_handler(self, func: Func, kind: str):
        params = func.node.params
        args: list = [UNKNOWN] * len(params)
        if params:
            args[0] = U_NUM                                # source
        sink = None
        if kind == "cb" and len(params) > 1:
            sink = args[1] = Sink()
        frame = self.invoke(func, args, keep_frame=True)
        if kind == "cb":
            return choose(sink.answers) if sink is not None and sink.answers else UNKNOWN
        returns = [rs[0] if rs else None for rs in frame.returns] if frame is not None else []
        return choose(returns) if returns else None

    def invoke(self, func: Func, args: list, keep_frame: bool = False):
        fn = func.node
        scope = self.scope(func.scope)
        for i, p in enumerate(fn.params):
            scope.vars[p] = args[i] if i < len(args) else None
        if fn.is_vararg:
            scope.vars["..."] = _Varargs(args[len(fn.params):])
        bound = {p: args[i] for i, p in enumerate(fn.params) if i < len(args) and isinstance(args[i], str)}
        frame = Frame(fn, func.file, bound)
        self.push(frame)
        try:
            self.block(fn.body, scope)
        finally:
            self.pop(frame)
        return frame if keep_frame else None

    def call_function(self, func: Func, args: list) -> list:
        """A call to one of the resource's functions: run it with these
        arguments; what it returns."""
        fn = func.node
        if self.shallow or len(self.frames) >= MAX_DEPTH or any(f.fn is fn for f in self.frames):
            return [UNKNOWN]
        count = self.calls.get(id(fn), 0)
        if count >= MAX_CALLS_PER_FUNCTION:
            return [UNKNOWN]
        self.calls[id(fn)] = count + 1
        frame = self.invoke(func, args, keep_frame=True)
        if not frame.returns:
            return [None]
        firsts = [rs[0] if rs else None for rs in frame.returns]
        picked = choose(firsts)
        for rs in reversed(frame.returns):
            if (rs[0] if rs else None) is picked:
                return rs
        return [picked]

    def results(self, values: list) -> list:
        """What a call to a resource function gives its caller. A plain value
        it returns as written (`return 0` in a GetPlayerCash stub, `return
        true`) is the game's to fill: only its kind is kept. A value it works
        out (`return v`, `return Config.Max`) is kept."""
        if not getattr(values, "literal", False):
            return list(values)
        return [_as_result(v) for v in values]

    # -- statements
    def block(self, stmts: list, scope: Scope) -> bool:
        """Runs a block; True when every path through it ends (return,
        break, goto)."""
        self.nest += 1
        try:
            if self.nest > MAX_NEST:
                self.p.cut = True
                return False
            for st in stmts:
                self.tick()
                k = st.kind
                if k == "Local":
                    self.local(st, scope)
                elif k == "Assign":
                    self.assign(st, scope)
                elif k == "CompoundAssign":
                    current = self.eval(st.target, scope)
                    value = self.arith(st.op, current, self.eval(st.value, scope))
                    self.store(st.target, value, scope)
                elif k == "CallStat":
                    self.call(st.call, scope)
                elif k == "If":
                    if self.if_(st, scope):
                        return True
                elif k in ("While", "Repeat"):
                    if k == "While" and truth(self.eval(st.cond, scope)) is False:
                        continue
                    self.block(st.body, self.scope(scope))
                elif k == "Fornum":
                    self.fornum(st, scope)
                elif k == "Forin":
                    self.forin(st, scope)
                elif k == "Do":
                    if self.block(st.body, self.scope(scope)):
                        return True
                elif k == "Return":
                    returned = _Returned(self.values(st.values, scope))
                    returned.literal = bool(st.values) and st.values[0].kind in ("Number", "String", "True", "False")
                    self.frame.returns.append(returned)
                    return True
                elif k in ("Break", "Goto"):
                    return True
                elif k == "LocalFunction":
                    scope.vars[st.name] = Func(st.func, scope, self.frame.file)
                elif k == "FunctionDecl":
                    self.store(st.target, Func(st.func, scope, self.frame.file), scope)
            return False
        finally:
            self.nest -= 1

    def local(self, st: Node, scope: Scope) -> None:
        if st.unpack:
            source = self.eval(st.values[0], scope) if st.values else None
            for name in st.names:
                scope.vars[name] = self.index(source, name)
            return
        values = self.values(st.values, scope, len(st.names))
        for i, name in enumerate(st.names):
            scope.vars[name] = values[i] if i < len(values) else None

    def assign(self, st: Node, scope: Scope) -> None:
        values = self.values(st.values, scope, len(st.targets))
        for i, target in enumerate(st.targets):
            self.store(target, values[i] if i < len(values) else None, scope)

    def store(self, target: Node, value, scope: Scope) -> None:
        if target.kind == "Name":
            self.set_name(target.name, value, scope)
        elif target.kind == "Index":
            obj = self.eval(target.obj, scope)
            key = self.eval(target.key, scope)
            self.set_index(obj, key, value)

    def set_index(self, obj, key, value) -> None:
        if isinstance(obj, dict):
            if isinstance(key, bool) or not isinstance(key, (str, int, float)):
                return
            if isinstance(key, float):
                if not key.is_integer():
                    return
                key = int(key)
            self.write(obj, str(key), value)
        elif isinstance(obj, list):
            if isinstance(key, (int, float)) and not isinstance(key, bool) and float(key).is_integer():
                self.write(obj, int(key) - 1, value)
            elif isinstance(key, str):
                # A named field on a list: from now on it is a table of both.
                pass

    def if_(self, st: Node, scope: Scope) -> bool:
        branches: "list[tuple[int, dict]]" = []
        fallthrough = True
        clauses = list(st.clauses)
        for position, (cond, body) in enumerate(clauses):
            t = truth(self.eval(cond, scope))
            if t is False:
                continue
            log = self.begin()
            try:
                ended = self.block(body, self.scope(scope))
            finally:
                finals = self.end(log)
            if not ended:
                branches.append((position + 1, finals))
            if t is True:
                fallthrough = False
                break
        else:
            if st.orelse is not None:
                log = self.begin()
                try:
                    ended = self.block(st.orelse, self.scope(scope))
                finally:
                    finals = self.end(log)
                if not ended:
                    branches.append((0, finals))
                fallthrough = False
        if not branches:
            return not fallthrough
        branches.sort(key=lambda b: b[0])                 # `else` first, then the clauses in order
        self.join([b[1] for b in branches])
        return False

    def fornum(self, st: Node, scope: Scope) -> None:
        """`for i = a, b` with known bounds runs each step (`slots[i] = …`
        fills every slot), as long as the loops it is in run at most
        MAX_ITERATIONS bodies together; otherwise once, with i the start."""
        start = self.eval(st.start, scope)
        stop = self.eval(st.stop, scope)
        step = self.eval(st.step, scope) if st.step is not None else 1
        steps = None
        if _isnum(start) and _isnum(stop) and _isnum(step) and step != 0:
            n = math.floor((stop - start) / step) + 1
            steps = max(0, n) if n == n and abs(n) < 1e9 else None
        if steps is not None and steps * self.trips <= MAX_ITERATIONS:
            outer = self.trips
            self.trips = outer * max(1, steps)
            try:
                for i in range(steps):
                    inner = self.scope(scope)
                    inner.vars[st.var] = start + i * step
                    self.block(st.body, inner)
            finally:
                self.trips = outer
            return
        inner = self.scope(scope)
        inner.vars[st.var] = start if _isnum(start) else U_NUM
        self.block(st.body, inner)

    def forin(self, st: Node, scope: Scope) -> None:
        items = None
        if len(st.exprs) == 1 and st.exprs[0].kind == "Call" and lua_ast.final_name(st.exprs[0]) in ("pairs",
                                                                                                    "ipairs"):
            target = self.eval(st.exprs[0].args[0], scope) if st.exprs[0].args else None
            if isinstance(target, list):
                items = [(i + 1, v) for i, v in enumerate(target[:MAX_ITERATIONS])]
            elif isinstance(target, dict):
                if lua_ast.final_name(st.exprs[0]) == "ipairs":
                    items = []
                    while str(len(items) + 1) in target and len(items) < MAX_ITERATIONS:
                        items.append((len(items) + 1, target[str(len(items) + 1)]))
                else:
                    items = list(target.items())[:MAX_ITERATIONS]
        if items is None:
            inner = self.scope(scope)
            for name in st.names:
                inner.vars[name] = UNKNOWN
            self.block(st.body, inner)
            return
        for key, value in items:
            inner = self.scope(scope)
            if st.names:
                inner.vars[st.names[0]] = key
            if len(st.names) > 1:
                inner.vars[st.names[1]] = value
            self.block(st.body, inner)

    # -- names
    def underneath(self, overlay: dict, name: str):
        """What `name` is when this run hasn't set it: the file's local (a
        mutable one unknown) or the program's global."""
        s = self.overlays.get(id(overlay))
        if s is None:
            return self.p.globals.get(name, UNKNOWN) if not self.is_chunk else None
        if name in s.vars and name in s.mutable:
            start = s.initial.get(name)
            return Unknown(kind_of(start), start if _plain(start) else None, s.words.get(name))
        return s.vars.get(name)

    def lookup(self, name: str, scope: Optional[Scope]):
        s = scope
        while s is not None:
            if isinstance(s, FileScope):
                view = self.views.get(id(s))
                if view is not None and name in view:
                    return view[name]
                if name in s.vars:
                    if not self.is_chunk and name in s.mutable:
                        start = s.initial.get(name)
                        return Unknown(kind_of(start), start if _plain(start) else None, s.words.get(name))
                    return s.vars[name]
                break
            if name in s.vars:
                return s.vars[name]
            s = s.parent
        if name in self.globals:
            return self.globals[name]
        if name in self.p.globals:
            return self.p.globals[name]
        return UNKNOWN                                     # FiveM's own: PlayerPedId, LocalPlayer, exports…

    def set_name(self, name: str, value, scope: Optional[Scope]) -> None:
        s = scope
        while s is not None:
            if isinstance(s, FileScope):
                if name in s.vars:
                    if self.is_chunk:
                        self.write(s.vars, name, value)
                    else:
                        view = self.views.get(id(s))
                        if view is None:
                            view = self.views[id(s)] = {}
                            self.overlays[id(view)] = s
                        self.write(view, name, value)
                    return
                break
            if name in s.vars:
                self.write(s.vars, name, value)
                return
            s = s.parent
        self.write(self.p.globals if self.is_chunk else self.globals, name, value)

    # -- expressions
    def values(self, nodes: list, scope: Scope, want: int = 0) -> list:
        """An expression list's values, the last call or `...` spread out."""
        out = []
        for i, n in enumerate(nodes):
            if i == len(nodes) - 1 and n.kind in ("Call", "Method", "Vararg"):
                if n.kind == "Vararg":
                    v = self.lookup("...", scope)
                    out.extend(v.values if isinstance(v, _Varargs) else [UNKNOWN])
                else:
                    rs = self.call(n, scope)
                    if isinstance(rs, _Many):
                        rs = rs + [UNKNOWN] * max(0, want - len(out) - len(rs))
                    out.extend(rs or [None])
            else:
                out.append(self.eval(n, scope))
        if want and len(out) < want:
            out.extend([None] * (want - len(out)))
        return out

    def eval(self, node: Optional[Node], scope: Scope):
        if node is None:
            return None
        self.tick()
        self.nest += 1
        try:
            if self.nest > MAX_NEST:
                self.p.cut = True
                return UNKNOWN
            k = node.kind
            if k == "String":
                return node.value
            if k == "Number":
                return _number(node.value)
            if k == "True":
                return True
            if k == "False":
                return False
            if k == "Nil":
                return None
            if k == "Name":
                return self.lookup(node.name, scope)
            if k == "Index":
                return self.index(self.eval(node.obj, scope), self.eval(node.key, scope))
            if k in ("Call", "Method"):
                rs = self.call(node, scope)
                return rs[0] if rs else None
            if k == "Paren":
                return self.eval(node.expr, scope)
            if k == "Function":
                return Func(node, scope, self.frame.file)
            if k == "Table":
                return self.table(node, scope)
            if k == "BinOp":
                return self.binop(node, scope)
            if k == "UnOp":
                return self.unop(node, scope)
            if k == "Vararg":
                v = self.lookup("...", scope)
                return v.values[0] if isinstance(v, _Varargs) and v.values else UNKNOWN
            if k == "Hash":
                return U_NUM
            return UNKNOWN
        finally:
            self.nest -= 1

    def index(self, obj, key):
        if isinstance(obj, dict):
            if isinstance(key, float) and key.is_integer():
                key = int(key)
            if isinstance(key, (str, int)) and not isinstance(key, bool):
                return obj.get(str(key))
            return UNKNOWN
        if isinstance(obj, list):
            if isinstance(key, (int, float)) and not isinstance(key, bool) and float(key).is_integer():
                i = int(key) - 1
                return obj[i] if 0 <= i < len(obj) else None
            if isinstance(key, str):
                return None
            return UNKNOWN
        if isinstance(obj, Choice):
            return Choice.of([self.index(o, key) for o in obj.options if o is not FALSY])
        return UNKNOWN

    def table(self, node: Node, scope: Scope):
        named: dict = {}
        positional: list = []
        fields = node.fields
        for i, field in enumerate(fields):
            if len(named) + len(positional) >= MAX_TABLE_ITEMS:
                break
            if field.named:
                key = self.eval(field.key, scope)
                if isinstance(key, float) and key.is_integer():
                    key = int(key)
                if isinstance(key, bool) or not isinstance(key, (str, int)):
                    continue
                named[str(key)] = self.eval(field.value, scope)
            elif i == len(fields) - 1 and field.value.kind in ("Call", "Method", "Vararg"):
                positional.extend(self.values([field.value], scope)[:MAX_TABLE_ITEMS])
            else:
                positional.append(self.eval(field.value, scope))
        if named and positional:
            out = {**{str(i + 1): v for i, v in enumerate(positional)}, **named}
        else:
            out = named if named or not positional else positional
        return self.new(out)

    def binop(self, node: Node, scope: Scope):
        op = node.op
        if op == "and":
            left = self.eval(node.left, scope)
            t = truth(left)
            if t is False:
                return left
            right = self.eval(node.right, scope)
            if t is True:
                return right
            return Choice.of([right, FALSY])
        if op == "or":
            left = self.eval(node.left, scope)
            t = truth(left)
            if t is True:
                return left
            right = self.eval(node.right, scope)
            if t is False:
                return right
            if isinstance(left, Choice):
                return Choice.of([o if truth(o) is not False else right for o in left.options])
            return _UNKNOWN_OF.get(kind_of(left) or kind_of(right), UNKNOWN)
        left = self.eval(node.left, scope)
        right = self.eval(node.right, scope)
        if op in ("==", "~="):
            if _known(left) and _known(right):
                same = left is right if isinstance(left, (dict, list, Func)) else (
                    type(left) is type(right) or (_isnum(left) and _isnum(right))) and left == right
                return same if op == "==" else not same
            return U_BOOL
        if op in ("<", "<=", ">", ">="):
            if (_isnum(left) and _isnum(right)) or (isinstance(left, str) and isinstance(right, str)):
                return {"<": left < right, "<=": left <= right, ">": left > right, ">=": left >= right}[op]
            return U_BOOL
        if op == "..":
            a, b = _lua_str(left) if not isinstance(left, bool) else None, \
                _lua_str(right) if not isinstance(right, bool) else None
            if a is not None and b is not None and len(a) + len(b) <= MAX_STRING:
                return a + b
            return U_STR
        return self.arith(op, left, right)

    def arith(self, op: str, left, right):
        if not (_isnum(left) and _isnum(right)):
            return U_NUM
        try:
            if op == "+":
                value = left + right
            elif op == "-":
                value = left - right
            elif op == "*":
                value = left * right
            elif op == "/":
                value = left / right
            elif op == "//":
                value = math.floor(left / right)
            elif op == "%":
                value = left - math.floor(left / right) * right
            elif op == "^":
                value = float(left) ** float(right)
            else:
                return U_NUM
        except (ZeroDivisionError, OverflowError, ValueError, TypeError):
            return U_NUM
        if isinstance(value, complex) or (isinstance(value, float) and (value != value or abs(value) > 1e15)):
            return U_NUM
        if isinstance(value, int) and abs(value) > 10 ** 15:
            return U_NUM
        return value

    def unop(self, node: Node, scope: Scope):
        value = self.eval(node.operand, scope)
        if node.op == "not":
            t = truth(value)
            return U_BOOL if t is None else not t
        if node.op == "-":
            return -value if _isnum(value) else U_NUM
        if node.op == "#":
            if isinstance(value, (list, str)):
                return len(value)
            if isinstance(value, dict):
                n = 0
                while str(n + 1) in value:
                    n += 1
                return n
            return U_NUM
        return U_NUM

    # -- calls
    def args(self, nodes: list, scope: Scope) -> list:
        return self.values(nodes, scope)

    def call(self, node: Node, scope: Scope) -> list:
        self.tick()
        if node.kind == "Method":
            obj = self.eval(node.obj, scope)
            args = self.args(node.args, scope)
            return self.method(obj, node.name, args)
        name = lua_ast.dotted(node.func)
        final = lua_ast.final_name(node)
        if final in SEND and name in SEND:
            payload = self.eval(node.args[0], scope) if node.args else None
            self.emit(payload, node)
            return []
        callee = self.eval(node.func, scope)
        args = self.args(node.args, scope)
        if isinstance(callee, Sink):
            callee.answers.append(args[0] if args else None)
            return []
        if isinstance(callee, Func):
            return self.results(self.call_function(callee, args))
        known = self.api(name or "", final or "", args, node)
        if known is not None:
            return known
        self.handlers_in(args, "other")
        if final and _BOOL_NATIVE.match(final):
            return _Many([U_BOOL])
        return _Many([UNKNOWN])

    def handlers_in(self, values: list, kind: str, name=None, depth: int = 0) -> None:
        """Functions handed to a call nothing is known about (ox_target,
        lib.registerContext, a radial menu…) run later, each from its first
        line; one in an option table goes by the option's label."""
        for v in values[:20]:
            if isinstance(v, Func):
                self.p.enqueue(v, kind, name)
            elif isinstance(v, dict) and depth < 3:
                label = next((v[k] for k in ("label", "title", "name") if isinstance(v.get(k), str) and v[k].strip()),
                             None)
                if label is not None and any(isinstance(x, Func) for x in v.values()):
                    self.handlers_in(list(v.values()), "option", label[:60], depth + 1)
                else:
                    self.handlers_in(list(v.values()), kind, name, depth + 1)
            elif isinstance(v, list) and depth < 3:
                self.handlers_in(v, kind, name, depth + 1)

    def api(self, name: str, final: str, args: list, node: Node) -> Optional[list]:
        p = self.p
        first = args[0] if args else None
        func_args = [a for a in args if isinstance(a, Func)]
        # Handlers: run later, each from its first line.
        if final == "RegisterCommand" and name == "RegisterCommand":
            for f in func_args:
                p.enqueue(f, "command", first if isinstance(first, str) else None)
            return [None]
        if final in _NUI_REGISTER:
            for f in func_args:
                p.enqueue(f, "nui", first if isinstance(first, str) else None)
            return [None]
        if final in _EVENT_REGISTER:
            event = first if isinstance(first, str) else None
            for f in func_args:
                if event and event.startswith("__cfx_nui:"):
                    p.enqueue(f, "nui", event.split(":", 1)[1])
                else:
                    p.enqueue(f, "event", event)
            return [None]
        if final in _THREADS and name in (final, f"Citizen.{final}"):
            for f in func_args:
                p.enqueue(f, "thread")
            return [None]
        if name == "exports" and final == "exports":
            for f in func_args:
                p.enqueue(f, "export", first if isinstance(first, str) else None)
            return [None]
        if name == "lib.callback.register" or final in _SERVER_REGISTER:
            if isinstance(first, str) and func_args:
                p.registrations.setdefault(first, ("lib" if name == "lib.callback.register" else "cb",
                                                   func_args[0]))
            return [None]
        # The client asks the server.
        if name == "lib.callback.await":
            return [p.answer(first)]
        if name == "lib.callback" and func_args:
            self.call_function(func_args[0], [p.answer(first)])
            return [None]
        if final in _CLIENT_ASK and func_args:
            self.call_function(func_args[0], [p.answer(first)])
            return [None]
        # The database.
        db = self.database(name, final, args)
        if db is not None:
            return db
        return self.builtin(name, final, args)

    def database(self, name: str, final: str, args: list) -> Optional[list]:
        parts = name.split(".")
        if not parts or parts[0] != "MySQL":
            return None
        verb = next((x for x in reversed(parts[1:]) if x in _DB_KINDS), None)
        if verb is None:
            return None
        result = self.db_result(_DB_KINDS[verb], args[0] if args else None)
        funcs = [a for a in args[1:] if isinstance(a, Func)]
        if funcs:
            self.call_function(funcs[0], [result])
            return [None]
        return [result]

    def db_result(self, kind: str, sql):
        columns = select_columns(sql) if isinstance(sql, str) else None
        if kind == "execute":
            kind = "rows" if columns else "number"
        if kind == "number":
            return U_NUM
        if columns is None:
            return U_TABLE
        if kind == "row":
            return self.new({c: UNKNOWN for c in columns})
        return self.new(Rows(self.new({c: UNKNOWN for c in columns}) for _ in range(ROWS)))

    def builtin(self, name: str, final: str, args: list) -> Optional[list]:
        a = args[0] if args else None
        if name == "tostring":
            s = _lua_str(a) if a is not None else "nil"
            return [s if s is not None and _known(a) else U_STR]
        if name == "tonumber":
            if _isnum(a):
                return [a]
            if isinstance(a, str):
                value = _number(a.strip()) if a.strip() else None
                return [value if not isinstance(value, Unknown) else None]
            return [U_NUM]
        if name == "type":
            if a is None:
                return ["nil"]
            kind = kind_of(a)
            if isinstance(a, Func):
                return ["function"]
            names = {"bool": "boolean", "number": "number", "string": "string", "table": "table"}
            return [names[kind]] if kind in names else [U_STR]
        if name.startswith("math."):
            nums = [x for x in args if _isnum(x)]
            op = final
            if len(nums) == len(args) and nums:
                try:
                    if op == "floor":
                        return [math.floor(nums[0])]
                    if op == "ceil":
                        return [math.ceil(nums[0])]
                    if op == "abs":
                        return [abs(nums[0])]
                    if op == "max":
                        return [max(nums)]
                    if op == "min":
                        return [min(nums)]
                    if op == "sqrt" and nums[0] >= 0:
                        return [math.sqrt(nums[0])]
                except (OverflowError, ValueError):
                    pass
            return [U_NUM]
        if name in ("string.upper", "string.lower") and isinstance(a, str):
            return [a.upper() if final == "upper" else a.lower()]
        if name == "string.len" and isinstance(a, str):
            return [len(a)]
        if name.startswith("string."):
            return [U_NUM if final in ("len", "byte", "find") else U_STR]
        if name == "table.insert" and args:
            target = args[0]
            if isinstance(target, list):
                if len(args) == 2:
                    self.write(target, len(target), args[1])
                elif len(args) >= 3 and _isnum(args[1]) and float(args[1]).is_integer():
                    i = int(args[1]) - 1
                    if 0 <= i <= len(target) and len(target) < MAX_TABLE_ITEMS:
                        target.insert(i, args[2])
            elif isinstance(target, dict) and len(args) == 2:
                n = 0
                while str(n + 1) in target:
                    n += 1
                self.write(target, str(n + 1), args[1])
            return []
        if name == "table.concat" and isinstance(a, list):
            sep = args[1] if len(args) > 1 and isinstance(args[1], str) else ""
            parts = [_lua_str(x) for x in a]
            if all(isinstance(x, (str, int, float)) and not isinstance(x, bool) for x in a) and None not in parts:
                text = sep.join(parts)
                return [text if len(text) <= MAX_STRING else U_STR]
            return [U_STR]
        if name in ("table.unpack", "unpack") and isinstance(a, list):
            return list(a[:MAX_TABLE_ITEMS])
        if name == "pcall" and args:
            if isinstance(args[0], Func):
                return [True] + self.results(self.call_function(args[0], args[1:]))
            return [U_BOOL, UNKNOWN]
        if name in ("json.encode",):
            return [U_STR]
        if name in ("json.decode",):
            return [U_TABLE]
        if name in ("Wait", "Citizen.Wait", "print", "RegisterKeyMapping", "TriggerEvent", "TriggerServerEvent",
                    "SetNuiFocus", "SetNuiFocusKeepInput"):
            return []
        return None

    def method(self, obj, name: str, args: list) -> list:
        if isinstance(obj, str):
            if name in ("upper", "lower"):
                return [obj.upper() if name == "upper" else obj.lower()]
            if name == "len":
                return [len(obj)]
            if name == "sub" and args and _isnum(args[0]):
                i = int(args[0])
                j = int(args[1]) if len(args) > 1 and _isnum(args[1]) else -1
                n = len(obj)
                i = max(1, i if i > 0 else n + i + 1)
                j = min(n, j if j >= 0 else n + j + 1)
                return [obj[i - 1:j] if i <= j else ""]
            return [U_NUM if name in ("find", "byte") else U_STR]
        if isinstance(obj, dict):
            fn = obj.get(name)
            if isinstance(fn, Func):
                return self.results(self.call_function(fn, [obj] + args))
        self.handlers_in(args, "other")
        if _BOOL_NATIVE.match(name):
            return _Many([U_BOOL])
        return _Many([UNKNOWN])

    # -- messages
    def emit(self, payload, node: Node) -> None:
        p = self.p
        p.reached.add(id(node))
        for option in (payload.options if isinstance(payload, Choice) else [payload]):
            if not isinstance(option, dict):
                continue
            key = next((k for k in _DISPATCH_KEYS if k in option), None)
            value = option.get(key) if key else None
            values = [o for o in value.options if isinstance(o, str)] if isinstance(value, Choice) else [value]
            for v in values or [value]:
                message = dict(option)
                if key is not None:
                    message[key] = v
                for variant in self.modes(message, key):
                    self.record(variant, node)

    def modes(self, message: dict, key: Optional[str]) -> "list[dict]":
        """A message sent while a screen opens, once for each word its mode
        field can be (`mode = remaining > 0 and 'butcher' or 'license'`,
        `panelMode` set to 'rental' or 'market'): each is a screen of its own."""
        if self.screen is None:
            return [message]
        for field, value in message.items():
            if field == key or not _MODE_FIELDS.match(field):
                continue
            if isinstance(value, Choice):
                words = [o for o in value.options if isinstance(o, str) and o]
            elif isinstance(value, Unknown) and value.words:
                words = list(value.words)
            else:
                continue
            if len(words) > 1:
                return [{**message, field: w} for w in words[:MAX_MODES]]
        return [message]

    def record(self, message: dict, node: Node) -> None:
        p = self.p
        key = next((k for k in _DISPATCH_KEYS if isinstance(message.get(k), str)), None)
        payload, sampled, count = finalize(message, p.usage, message.get(key) if key else None)
        if not isinstance(payload, dict) or not payload:
            return
        text = json.dumps(payload, sort_keys=True)
        p.order += 1
        frame = self.frame
        screen = self.screen
        rec = Record(payload=payload, text=text, sampled=sampled, samples=count, file=frame.file.name, line=node.line,
                     order=p.order, screen=screen, opener=screen is not None and screen.frame is frame,
                     root=self.root, index=frame.file.index)
        p.records.append(rec)
        if screen is not None:
            screen.records.append(len(p.records) - 1)
            if rec.opener:
                screen.openers.append(len(p.records) - 1)


_DISPATCH_KEYS = ("type", "action", "event", "cmd", "method")


def _isnum(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _as_result(v):
    """What a call to a resource function gives its caller: its tables (a
    payload a helper builds), its choices — and, for a plain value, only its
    kind: `GetPlayerCash()` returns 0 in a stub, a real amount in the game."""
    if isinstance(v, (dict, list, Choice, Func, Sink, Unknown)) or v is None or v is FALSY:
        return v
    return _UNKNOWN_OF.get(kind_of(v), UNKNOWN)


# ─── a value as the page gets it ──────────────────────────────────────────────

class _Overflow(Exception):
    pass


def finalize(value, usage: nui_samples.PageUsage, context: Optional[str] = None):
    """`value` as JSON the page can be sent: every Unknown given a sample
    value (nui_samples), a choice settled on the value that shows, nil fields
    left out — with the dotted paths that are samples and how many values
    are. Past MAX_PAYLOAD_NODES values the rest is left out."""
    sampled: "list[str]" = []
    count = [0]
    budget = [MAX_PAYLOAD_NODES]
    seen: "set[int]" = set()

    def pick(choice: Choice):
        options = [o for o in choice.options if o is not FALSY]
        for o in options:
            if _known(o) and o is not None and o is not False:
                return o
        for o in options:
            if isinstance(o, Unknown):
                return o
        return options[0] if options else False

    def go(v, path: list, index: int, depth: int):
        budget[0] -= 1
        if budget[0] < 0:
            return _ABSENT                       # past MAX_PAYLOAD_NODES the rest is left out
        if isinstance(v, Choice):
            v = pick(v)
        if v is None or isinstance(v, (Func, Sink, _Varargs)):
            return _ABSENT
        if v is FALSY:
            return False
        if isinstance(v, bool) or isinstance(v, str):
            return v
        if isinstance(v, (int, float)):
            return v if not (isinstance(v, float) and (v != v or v in (math.inf, -math.inf))) else _ABSENT
        if isinstance(v, Unknown):
            if v.default is not None and (isinstance(v.default, str) and v.default
                                          or v.default is True or _isnum(v.default) and v.default != 0):
                return v.default
            count[0] += 1
            if len(sampled) < 30:
                label = ".".join(p if not p.isdigit() else "[]" for p in path).replace(".[]", "[]")
                if label and label not in sampled:
                    sampled.append(label)
            return nui_samples.sample(path, usage, v.kind, index, context)
        if depth > 24 or id(v) in seen:
            return _ABSENT
        mark = id(v)
        seen.add(mark)
        try:
            if isinstance(v, dict) and all(str(i) in v for i in range(1, len(v) + 1)):
                # A table filled 1..n (`list[#list + 1] = row`), or an empty
                # one: FiveM's json.encode sends a Lua sequence as an array,
                # and `{}` as [].
                v = [v[str(i)] for i in range(1, len(v) + 1)]
            if isinstance(v, dict):
                out = {}
                for k, x in v.items():
                    r = go(x, path + [k], index, depth + 1)
                    if r is not _ABSENT:
                        out[k] = r
                return out
            if isinstance(v, list):
                out_list = []
                if isinstance(v, Rows) and depth > 1:
                    v = v[:NESTED_ROWS]                  # rows inside a row: two of them
                for i, x in enumerate(v):
                    r = go(x, path + [str(i)], index * NESTED_ROWS + i, depth + 1)
                    if r is not _ABSENT:
                        out_list.append(r)
                return out_list
        finally:
            seen.discard(mark)
        return _ABSENT

    try:
        out = go(value, [], 0, 0)
    except (_Overflow, RecursionError):
        return None, [], 0
    return (None if out is _ABSENT else out), sampled, count[0]


# ─── the whole resource ───────────────────────────────────────────────────────

def analyse(lua_files: list, page_js: str = "", steps: int = MAX_STEPS) -> Program:
    """Runs every handler of the client Lua (security_scan.LuaFile objects
    with their roles), the server's callbacks on demand. The client Program
    holds what was sent (records, screens) and the NUI callbacks' answers."""
    budget = Budget(steps)
    usage = nui_samples.PageUsage(page_js)
    ordered = sorted(enumerate(lua_files), key=lambda x: (x[1].role != "shared", x[0]))
    client = [FileInfo(f, i) for i, f in ordered if f.role in ("client", "shared")]
    server_files = [FileInfo(f, i) for i, f in ordered if f.role in ("server", "shared")]
    server = Program(server_files, budget, usage)
    server.chunks()
    _register_static(server)
    program = Program(client, budget, usage, server=server)
    program.run()
    return program


def _register_static(server: Program) -> None:
    """Server callbacks registered where no top-level code reached them."""
    for f in server.files:
        for name, kind, handler_node in f.server_registrations:
            handler = lua_ast.resolve_func(handler_node, f.functions)
            if handler is not None:
                server.registrations.setdefault(name, (kind, Func(handler, f.scope, f)))
