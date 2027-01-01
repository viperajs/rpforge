"""Which ESX removals come after a balance check that stops the purchase.

ESX's removeMoney / removeAccountMoney / removeInventoryItem prove nothing by
their result (money goes below zero), so the only guard is a check of the
balance or item count before them. `esx_removals(lua)` answers, for the line
of every such call, whether there is one:

    local cash = getCash(xPlayer)              -- a local, or a local helper
    if cash < price then return cb(false) end  -- that stops a player who is short
    xPlayer.removeMoney(price)                 -- same account, no wait in between

It follows the code path by path (`if`, loops, `break`, a flag set in the
refusal, local helpers and the functions the handler calls), over lua_ast.

A removal is NOT guarded when nothing compares the balance, when a player who
is short goes on anyway, when the check reads another account, item or player,
or when the handler waits after the balance was read: a second request spends
the same money meanwhile. Where the code does not say (an account name out of
an unknown function), the check counts: refusing a correct build costs more
than missing a wrong one, and security_scan looks at the purchase too.

Pure string analysis, no I/O. Used by script_validator.
"""
from __future__ import annotations

from typing import Optional

import lua_ast
from lua_ast import Node, call_name, final_name, is_call

_REMOVALS = {"removeMoney", "removeAccountMoney", "removeInventoryItem"}
_COMPARISONS = {"<", "<=", ">", ">="}
_ARITHMETIC = {"+", "-", "*", "/", "//", "%"}
# A call of one of these waits; so does every `….await(` and MySQL.Sync.*.
_WAITS = {"Wait", "Citizen.Wait", "Citizen.Await", "lib.waitFor", "PerformHttpRequestAwait"}
_OXMYSQL = ("exports.oxmysql:", "exports.ghmattimysql:", "exports.mysql-async:")
# A function given to one of these (or to a MySQL call) runs later, not here.
_LATER = {"SetTimeout", "Citizen.SetTimeout", "CreateThread", "Citizen.CreateThread", "PerformHttpRequest",
          "AddEventHandler", "RegisterNetEvent", "RegisterServerEvent", "RegisterCommand", "lib.callback",
          "ESX.RegisterServerCallback", "ESX.RegisterUsableItem", "ESX.RegisterCommand", "lib.callback.register",
          "ESX.TriggerClientCallback", "ESX.SetTimeout", "lib.timer", "SetInterval"}
_SAME_VALUE = {"tonumber", "tostring", "floor", "ceil", "abs", "min", "max", "Round", "round"}
_MAX_DEPTH = 4          # helpers that call helpers
_MAX_STEPS = 200_000    # nodes looked at; more is no hand-written file

# What a check proves: (kind, who, what, weak). `who` and `what` are the
# player and the account or item as text; `weak` is a comparison with 0 or 1,
# which says that there is some money, not that there is enough.
Fact = "tuple[str, str, str, bool]"
_UNKNOWN = "?"


class _TooLarge(Exception):
    pass


class _Env:
    """What is known at one point of one path."""

    def __init__(self):
        self.text: "dict[str, str]" = {}                # local -> what it stands for
        self.held: "dict[str, frozenset]" = {}          # local -> the balances it holds (empty: out of date)
        self.tests: "dict[str, tuple]" = {}             # local -> (facts if it is true, facts if it is false)
        self.proven: "dict[tuple, str]" = {}            # fact -> how the player who is short was stopped

    def copy(self) -> "_Env":
        other = _Env()
        other.text, other.held = dict(self.text), dict(self.held)
        other.tests, other.proven = dict(self.tests), dict(self.proven)
        return other

    def waited(self) -> None:
        """Every balance read so far may have changed."""
        self.held = {name: frozenset() for name in self.held}
        self.tests, self.proven = {}, {}

    def prove(self, facts, how: str = "return") -> None:
        for fact in facts:
            self.proven.setdefault(fact, how)


def _strip(e: Optional[Node]) -> Optional[Node]:
    while e is not None and e.kind == "Paren":
        e = e.expr
    return e


def _small_number(e: Node) -> bool:
    try:
        return e.kind == "Number" and float(str(e.value)) <= 1
    except ValueError:
        return False


def _truth(e: Optional[Node]) -> Optional[bool]:
    """Whether a literal is true in an `if`; None when `e` is no literal."""
    if e is None or e.kind in ("Nil", "False"):
        return False
    return True if e.kind in ("True", "String", "Number", "Table") else None


def _receiver(call: Node) -> Optional[Node]:
    """The player of `xPlayer.getMoney()` / `xPlayer:getMoney()`."""
    if call.kind == "Method":
        return call.obj
    func = _strip(call.func)
    return func.obj if func.kind == "Index" else None


def _from_exports(call: Node) -> bool:
    """`exports['Renewed-Banking']:removeAccountMoney(…)`: another resource's
    function of that name, which reports whether it took anything."""
    e = _receiver(call)
    while e is not None and e.kind in ("Index", "Paren"):
        e = e.obj if e.kind == "Index" else e.expr
    return e is not None and e.kind == "Name" and e.name == "exports"


def _other(a: str, b: str) -> bool:
    """Two texts that name different players for sure: looked up by different
    ids, or two parameters of one function."""
    if _UNKNOWN in a or _UNKNOWN in b or a == b:
        return False
    if a.startswith("<") and b.startswith("<"):
        return a.rsplit("@", 1)[1] == b.rsplit("@", 1)[1]
    return "(" in a and a.split("(", 1)[0] == b.split("(", 1)[0] and "GetPlayerFrom" in a


class _Pass:
    def __init__(self, ast: Node):
        self.functions = lua_ast.module_functions(ast)
        self.verdicts: "dict[int, bool]" = {}           # line of a removal -> guarded on every path
        self.results: "dict[int, tuple]" = {}           # id(call) -> (balances, facts if true, facts if false)
        self.wrapped: "dict[int, tuple]" = {}           # id(pcall) -> the same, of what it called
        self.entered: "set[int]" = set()                # functions read where they are called
        self.callbacks: "set[int]" = set()              # ... and those handed to someone else by name
        self.stack: "list[int]" = []
        self.returns: "list[list]" = []
        self.steps = 0
        self.run(ast, _Env())
        # What is left was not called from a handler: first what nobody calls
        # (it calls the others), then functions that only call each other.
        named = {id(fn): fn for fn in self.functions.values()}
        called = {id(self.functions[n.func.name]) for n in lua_ast.walk(ast)
                  if n.kind == "Call" and n.func.kind == "Name" and n.func.name in self.functions}
        for key in [k for k in named if k not in called] + [k for k in named if k in called]:
            if key not in self.entered or key in self.callbacks:
                self.function(named[key], _Env(), [])

    # ── expressions ──────────────────────────────────────────────────────────

    def text(self, e: Optional[Node], env: _Env) -> str:
        e = _strip(e)
        if e is None:
            return _UNKNOWN
        if e.kind == "Name":
            return env.text.get(e.name, e.name)
        if e.kind == "String":
            return repr(e.value)
        if e.kind == "Number":
            return str(e.value)
        if e.kind == "Index":
            return f"{self.text(e.obj, env)}.{self.text(e.key, env)}"
        if is_call(e):
            if final_name(e) in _SAME_VALUE and e.args:
                return self.text(e.args[0], env)
            args = ", ".join(self.text(a, env) for a in e.args)
            head = f"{self.text(e.obj, env)}:{e.name}" if e.kind == "Method" else self.text(e.func, env)
            return f"{head}({args})"
        return _UNKNOWN

    def balances(self, e: Optional[Node], env: _Env) -> frozenset:
        """The player's own balances and item counts `e` is made of."""
        e = _strip(e)
        if e is None:
            return frozenset()
        if e.kind == "Name":
            return env.held.get(e.name, frozenset())
        if e.kind == "BinOp" and e.op in _ARITHMETIC | {"and", "or"}:
            return self.balances(e.left, env) | self.balances(e.right, env)
        if e.kind == "Index" and e.key.kind == "String" and e.key.value in ("money", "count", "amount"):
            obj = _strip(e.obj)
            inner = self.balances(obj, env)
            if inner or (obj.kind == "Name" and obj.name in env.held):
                return inner
            # Somebody's `.money` or `.count`: whose, the code does not say.
            kind = "money" if e.key.value == "money" else "item"
            return frozenset({(kind, _UNKNOWN, _UNKNOWN)})
        if is_call(e):
            name = final_name(e)
            if id(e) in self.results:
                return self.results[id(e)][0]
            if name in _SAME_VALUE:
                return frozenset().union(*(self.balances(a, env) for a in e.args))
            who = self.text(_receiver(e), env)
            if name == "getMoney":
                return frozenset({("money", who, "'money'")})
            if name in ("getAccount", "getInventoryItem") and e.args:
                kind = "money" if name == "getAccount" else "item"
                return frozenset({(kind, who, self.text(e.args[0], env))})
        return frozenset()

    def facts(self, e: Optional[Node], truth: bool, env: _Env) -> frozenset:
        """What `e` being true (or false) says about the player's balances.
        Of `a and b` / `a or b` either half counts: `if price > 0 and cash <
        price then return end` is a check."""
        e = _strip(e)
        if e is None:
            return frozenset()
        if e.kind == "UnOp" and e.op == "not":
            return self.facts(e.operand, not truth, env)
        if e.kind == "Name":
            return env.tests[e.name][0 if truth else 1] if e.name in env.tests else frozenset()
        if e.kind == "BinOp" and e.op in ("and", "or"):
            return self.facts(e.left, truth, env) | self.facts(e.right, truth, env)
        if e.kind == "BinOp" and e.op in ("==", "~="):
            for side, literal in ((e.left, e.right), (e.right, e.left)):
                if literal.kind in ("True", "False", "Nil"):
                    return self.facts(side, (truth == (e.op == "==")) == (literal.kind == "True"), env)
        if e.kind == "BinOp" and e.op in _COMPARISONS:
            larger, smaller = (e.right, e.left) if (e.op in ("<", "<=")) == truth else (e.left, e.right)
            weak = _small_number(_strip(smaller)) and _strip(larger).kind != "BinOp"
            return frozenset((*held, weak) for held in self.balances(larger, env))
        if is_call(e) and id(e) in self.results:
            return self.results[id(e)][1 if truth else 2]
        return frozenset()

    def visit(self, e: Optional[Node], env: _Env) -> None:
        """Everything that happens while `e` is evaluated, in source order."""
        stack = [e] if e is not None else []
        while stack:
            n = stack.pop()
            self.steps += 1
            if self.steps > _MAX_STEPS:
                raise _TooLarge
            if n.kind == "Function":        # not an argument of a call: it runs some other time
                later = env.copy()
                later.waited()
                self.function(n, later, [])
                continue
            if is_call(n):
                self.call(n, env)
                functions = [a for a in n.args if a.kind == "Function"]
                stack.extend(reversed([c for c in lua_ast.iter_children(n) if c not in functions]))
            else:
                stack.extend(reversed(list(lua_ast.iter_children(n))))

    def call(self, n: Node, env: _Env) -> None:
        name, last = call_name(n) or "", final_name(n) or ""
        database = name.startswith(("MySQL.",) + _OXMYSQL)
        protected = last in ("pcall", "xpcall") and bool(n.args)
        for arg in n.args:
            if arg.kind == "Function":
                inner = env.copy()
                if database or name in _LATER:
                    inner.waited()
                result = self.function(arg, inner, [], waits_into=env if protected else None)
                if protected and arg is n.args[0]:
                    self.wrapped[id(n)] = result
            elif arg.kind == "Name" and arg.name in self.functions and not protected:
                self.callbacks.add(id(self.functions[arg.name]))
        if last in _REMOVALS and not _from_exports(n):
            self.removal(n, last, env)
        if protected:                                   # pcall(f, a, b) calls f(a, b)
            result = self.local_call(n.args[0], n.args[1 if last == "pcall" else 2:], env)
            if result:
                self.wrapped[id(n)] = result
        elif n.kind == "Call":
            self.results.pop(id(n), None)
            result = self.local_call(n.func, n.args, env)
            if result:
                self.results[id(n)] = result
        if name in _WAITS or name.endswith(".await") or name.startswith("MySQL.Sync.") or (
                database and last.endswith(("_async", "Sync"))):
            env.waited()
        if last == "assert" and n.args:
            env.prove(self.facts(n.args[0], True, env))

    def local_call(self, func: Node, args: "list[Node]", env: _Env) -> Optional[tuple]:
        """Read a function of this file where it is called, with what it is
        called with."""
        fn = self.functions.get(func.name) if func.kind == "Name" else None
        if fn is None or id(fn) in self.stack or len(self.stack) >= _MAX_DEPTH:
            return None
        self.entered.add(id(fn))
        return self.function(fn, env.copy(), args, caller=env, waits_into=env)

    def removal(self, n: Node, name: str, env: _Env) -> None:
        who = self.text(_receiver(n), env)
        kind = "item" if name == "removeInventoryItem" else "money"
        what = "'money'" if name == "removeMoney" else self.text(n.args[0], env) if n.args else _UNKNOWN
        amount = n.args[0 if name == "removeMoney" else 1] if len(n.args) > (name != "removeMoney") else None
        guarded = any(
            fact_kind == kind and not _other(fact_who, who)
            and not (fact_what != what and fact_what[0] in "'\"" and what[0] in "'\"")
            # more than nothing is enough for one piece, or to take all of it
            and not (weak and kind == "money" and not self.balances(amount, env))
            for fact_kind, fact_who, fact_what, weak in env.proven)
        self.verdicts[n.line] = self.verdicts.get(n.line, True) and guarded

    def function(self, fn: Node, env: _Env, args: "list[Node]", caller: Optional[_Env] = None,
                 waits_into: Optional[_Env] = None) -> tuple:
        """Read a function's body, with `caller` as a call from there. Returns
        the balances it returns and what its result being true or false says;
        when it waits, so does `waits_into`."""
        for i, param in enumerate(fn.params):
            arg = args[i] if i < len(args) else None
            known = caller is not None and arg is not None
            env.text[param] = self.text(arg, caller) if known else f"<{param}@{id(fn)}>"
            env.held.pop(param, None)
            env.tests.pop(param, None)
            if known and self.balances(arg, caller):
                env.held[param] = self.balances(arg, caller)
        marker = "\0"                                   # still there at the end: nothing waited
        env.held[marker] = frozenset({("", "", "")})
        self.stack.append(id(fn))
        self.returns.append([])
        ended = self.run(fn.body, env)
        returns = self.returns.pop()
        self.stack.pop()
        if ended != "return":
            returns.append((None, env))
        balances, by_truth = frozenset(), {True: None, False: None}
        for value, at in returns:
            balances |= self.balances(value, at)
            for truth in (True, False):
                if _truth(value) is (not truth):
                    continue
                facts = frozenset(at.proven) | self.facts(value, truth, at)
                by_truth[truth] = facts if by_truth[truth] is None else by_truth[truth] & facts
        if waits_into is not None and not all(at.held.get(marker) for _, at in returns):
            waits_into.waited()
        return balances, by_truth[True] or frozenset(), by_truth[False] or frozenset()

    # ── statements ───────────────────────────────────────────────────────────

    def run(self, body, env: _Env) -> Optional[str]:
        """Read a block. Returns how it ends when nothing after it runs:
        'return', or 'break' when only the rest of the loop is skipped."""
        for n in lua_ast.iter_children(body) if isinstance(body, Node) else body:
            ended = self.statement(n, env)
            if ended:
                return ended
        return None

    def statement(self, n: Node, env: _Env) -> Optional[str]:
        k = n.kind
        if k == "If":
            return self.branch(n, env)
        if k in ("While", "Repeat", "Fornum", "Forin"):
            return self.loop(n, env)
        if k == "Do":
            return self.run(n.body, env)
        if k in ("LocalFunction", "FunctionDecl"):
            if k == "FunctionDecl" and n.target.kind != "Name":
                self.function(n.func, _Env(), [])
            return None                                 # a named one is read where it is called
        if k in ("Local", "Assign"):
            self.assign(n, env)
        elif k == "Return":
            for value in n.values:
                self.visit(value, env)
            if self.returns:
                self.returns[-1].append((_strip(n.values[0]) if n.values else None, env.copy()))
            return "return"
        elif k in ("Break", "Goto"):
            return "break"
        else:
            for child in lua_ast.iter_children(n):
                self.visit(child, env)
            if k == "CallStat" and final_name(n.call) == "error":
                return "return"
        return None

    def assign(self, n: Node, env: _Env) -> None:
        for value in n.values:
            if value.kind != "Function" or n.kind == "Assign" and n.targets[0].kind != "Name":
                self.visit(value, env)
        names = n.names if n.kind == "Local" else [t.name if t.kind == "Name" else None for t in n.targets]
        values: "list[Optional[Node]]" = list(n.values)
        result = None                                   # of a function of this file called through pcall
        if len(values) == 1 and is_call(values[0]) and final_name(values[0]) == "pcall" and values[0].args:
            # local ok, cash = pcall(xPlayer.getMoney): `ok` only says that it raised no error
            call = values[0]
            result = self.wrapped.get(id(call))
            values = [None, Node("Call", call.line, func=call.args[0], args=call.args[1:])]
        for i, name in enumerate(names):
            if name is None:
                continue
            value = values[i] if i < len(values) else None
            known = result if i == 1 and result else (
                self.balances(value, env), self.facts(value, True, env), self.facts(value, False, env))
            env.text[name] = self.text(value, env)
            env.held.pop(name, None)
            env.tests.pop(name, None)
            if known[0]:
                env.held[name] = known[0]
            if known[1] or known[2]:
                env.tests[name] = known[1:]

    def branch(self, n: Node, env: _Env) -> Optional[str]:
        so_far: frozenset = frozenset()                 # what every condition above being false says
        paths, flags = [], []                           # (env at the end, how it ended, facts at its start)
        for cond, body in n.clauses:
            self.visit(cond, env)
            true, false = self.facts(cond, True, env), self.facts(cond, False, env)
            inside = env.copy()
            inside.prove(so_far | true)
            flags.append((body, so_far | true, false))
            paths.append((inside, self.run(body, inside), so_far | true))
            so_far |= false
        outside = env.copy()
        outside.prove(so_far)
        paths.append((outside, self.run(n.orelse or [], outside), so_far))
        going_on = [p for p in paths if p[1] is None]
        if not going_on:
            self.flags(flags, env)
            return "return" if all(p[1] == "return" for p in paths) else "break"
        how = "break" if any(p[1] == "break" for p in paths) else "return"
        before = env.proven
        # On every path that goes on, or checked by a refusal inside one of them
        # (cash checked in one branch, the bank in the other).
        env.proven = {f: before.get(f, how) for f in going_on[0][0].proven
                      if all(f in p[0].proven for p in going_on)}
        for after, _, at_start in going_on:
            for fact, stopped in after.proven.items():
                if fact not in before and fact not in at_start:
                    env.proven.setdefault(fact, stopped)
        self.merge(env, [p[0] for p in going_on])
        self.flags(flags, env)
        return None

    def merge(self, env: _Env, paths: "list[_Env]") -> None:
        names = set().union(*(p.text for p in paths))
        env.text = {x: paths[0].text.get(x, x) if len({p.text.get(x, x) for p in paths}) == 1 else _UNKNOWN
                    for x in names}
        held: "dict[str, frozenset]" = {}
        tests: "dict[str, tuple]" = {}
        for p in paths:
            for name, value in p.held.items():
                # "\0" marks that nothing waited, and holds only if no path did
                held[name] = value if name not in held else \
                    held[name] & value if name == "\0" else held[name] | value
            for name, (true, false) in p.tests.items():
                old = tests.get(name, (frozenset(), frozenset()))
                tests[name] = (old[0] | true, old[1] | false)
        env.held, env.tests = held, tests

    def flags(self, clauses: list, env: _Env) -> None:
        """`if cash < price then ok = false end`: `ok` now stands for the check."""
        for body, entered, skipped in clauses:
            if not entered and not skipped:
                continue
            for n in lua_ast.walk(body, skip_functions=True):
                if n.kind != "Assign" or n.targets[0].kind != "Name":
                    continue
                truth = _truth(n.values[0])
                if truth is None:
                    continue
                name = n.targets[0].name
                old = env.tests.get(name, (frozenset(), frozenset()))
                when = {truth: entered, not truth: skipped}
                env.tests[name] = (old[0] | when[True], old[1] | when[False])

    def loop(self, n: Node, env: _Env) -> Optional[str]:
        inside = env
        if n.kind == "While":
            self.visit(n.cond, env)
            inside = env.copy()
            inside.prove(self.facts(n.cond, True, env), "break")
        elif n.kind in ("Fornum", "Forin"):
            for e in n.exprs if n.kind == "Forin" else (n.start, n.stop, n.step):
                self.visit(e, env)
            inside = env.copy()
            for name in n.names if n.kind == "Forin" else [n.var]:
                inside.text[name] = _UNKNOWN
                inside.held.pop(name, None)
                inside.tests.pop(name, None)
        else:
            inside = env.copy()
        before = dict(env.proven)
        ended = self.run(n.body, inside)
        if n.kind == "Repeat":
            if ended is None:
                self.visit(n.cond, inside)
            if ended == "return":
                return "return"
        if ended == "return":
            return None                                 # only a loop that ran no time goes on
        # A `break` leaves the loop, not the purchase after it.
        env.proven = {f: how for f, how in inside.proven.items() if f in before or how == "return"}
        env.text = {x: t if env.text.get(x, t) == t else _UNKNOWN for x, t in inside.text.items()}
        env.held, env.tests = inside.held, inside.tests
        return None


def esx_removals(content: str) -> "Optional[dict[int, bool]]":
    """{line of an ESX removal: whether a balance check guards it}, or None
    when the file cannot be read (a syntax error, or too much of it)."""
    try:
        return _Pass(lua_ast.parse(content)).verdicts
    except (lua_ast.LuaSyntaxError, _TooLarge, RecursionError):
        return None
