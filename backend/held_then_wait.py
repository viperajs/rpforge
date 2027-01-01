"""An item or a balance that is checked, then waited on, then taken without
looking (2027-01-01).

While a handler waits (a query, a Wait, a question to the client) the player
can drop, use or sell what was checked. Taking it afterwards then takes
nothing, and the handler goes on as if it had: generated/rpf_bankheist_esx
checks for thermite, awaits a query and removes the thermite, so a player who
hands it on in time starts the heist for free (FiveM-Forge trial, 2026-12-30).

One finding, item-check-then-wait. It follows one server handler statement by
statement, and reports a removal when all of this holds:
  * an `if` that stops the handler, or that the removal stands in, read the
    same item or account of the calling player;
  * on a way from there to the removal the handler waits, itself or in a
    function of the resource it calls;
  * nothing read the item or the account again in between;
  * the removal stands alone, so nobody asks whether it worked.

It stays quiet about a wait in a branch that returns or in a thread of its
own, an item whose name cannot be compared, another player's item and a name
that was assigned again.

Pure. security_scan hands in what it knows about the handler (Facts).
"""
from __future__ import annotations

from typing import Callable, NamedTuple, Optional

from lua_ast import call_name, dotted, final_name, is_call, walk

RULE = "item-check-then-wait"

# Calls that read what a player holds -> where the item or the account stands
# among the arguments after the player.
_ITEM_READS = {"GetItemByName": 0, "GetItemsByName": 0, "getInventoryItem": 0, "GetItemCount": 0, "GetItem": 0,
               "HasItem": 0, "hasItem": 0, "Search": 1}
_MONEY_READS = {"GetMoney": 0, "getAccount": 0}
_CASH = frozenset({"'cash'", "'money'"})   # QBCore's and ESX's name for it
_REMOVALS = {"remove_item": "item", "remove_money": "money"}
_MAX_DEPTH = 3                              # of locals that hold a local that holds a read


class Facts(NamedTuple):
    """What the caller knows about the handler."""
    origin: "Callable"           # expression -> 'source' when it is the calling player
    sink: "Callable"             # call -> {category, target, item, …} or None
    yields: "Callable"           # call -> whether the handler waits in it


class Found(NamedTuple):
    line: int
    what: str        # as written: Config.ThermiteItem, 'bank'
    kind: str        # item or money
    checked: int     # line
    waited: int      # line


class _Check(NamedTuple):
    line: int
    waited: Optional[int]        # line of the first wait since


def _written(e) -> Optional[str]:
    """How a name, a config value or a literal is compared; None for anything
    that may differ from one line to the next."""
    while e is not None and e.kind == "Paren":
        e = e.expr
    if e is None:
        return None
    return f"'{e.value}'" if e.kind == "String" else dotted(e) if e.kind in ("Name", "Index") else None


class _Walk:
    def __init__(self, facts: Facts):
        self.facts = facts
        self.values: "dict[str, object]" = {}   # local -> the expression it holds
        self.found: "list[Found]" = []

    # ── what is read and taken
    def _key(self, kind: str, e) -> "Optional[tuple[str, str]]":
        text = _written(e)
        return None if text is None else (kind, "'cash'" if kind == "money" and text in _CASH else text)

    def _read(self, n) -> "Optional[tuple[str, str]]":
        """The item or account of the calling player that a node reads."""
        if n.kind == "Index":     # PlayerData.money.cash
            if n.obj.kind == "Index" and n.obj.key.kind == "String" and n.obj.key.value == "money" \
                    and self.facts.origin(n.obj.obj) == "source":
                return self._key("money", n.key)
            return None
        name = final_name(n) if is_call(n) else None
        if name not in _ITEM_READS and name not in _MONEY_READS and name != "getMoney":
            return None
        args = list(n.args)
        if args and self.facts.origin(args[0]) == "source":
            args = args[1:]
        else:
            holder = n.obj if n.kind == "Method" else n.func.obj if n.func.kind == "Index" else None
            if holder is None or self.facts.origin(holder) != "source":
                return None
        if name == "getMoney":
            return "money", "'cash'"
        kind, at = ("item", _ITEM_READS[name]) if name in _ITEM_READS else ("money", _MONEY_READS[name])
        return self._key(kind, args[at]) if at < len(args) else None

    def _reads(self, e, depth: int = 0) -> "set[tuple[str, str]]":
        """What a condition reads, also through the locals it names."""
        keys = set()
        for n in walk(e, skip_functions=True):
            if n.kind == "Name":
                value = self.values.get(n.name)
                if value is not None and depth < _MAX_DEPTH:
                    keys |= self._reads(value, depth + 1)
            elif n.kind in ("Index", "Call", "Method"):
                keys.add(self._read(n))
        keys.discard(None)
        return keys

    def _taken(self, call) -> "Optional[tuple[str, str]]":
        info = self.facts.sink(call)
        kind = _REMOVALS.get(info["category"]) if info else None
        if kind is None or info["target"] is None or self.facts.origin(info["target"]) != "source":
            return None
        if kind == "money" and info["item"] is None:
            return "money", "'cash'"
        return self._key(kind, info["item"])

    # ── the statements
    def _passes(self, e, state: dict) -> None:
        """An expression is worked out: the waits in it, and removals whose
        result is used."""
        for n in walk(e, skip_functions=True):
            if not is_call(n):
                continue
            if self.facts.yields(n):
                for key, check in state.items():
                    if check.waited is None:
                        state[key] = check._replace(waited=n.line)
            else:
                state.pop(self._taken(n), None)

    def _assigned(self, name: str, value, state: dict) -> None:
        if value is None:
            self.values.pop(name, None)
        else:
            self.values[name] = value
        for key in [k for k in state if k[1].split(".", 1)[0] == name]:
            del state[key]

    def block(self, statements: list, state: "dict[tuple[str, str], _Check]") -> bool:
        """Follows the statements, changing `state`; True when none of its
        ways goes on after them."""
        return any(self._statement(s, state) for s in statements)   # any() stops where the block does

    def _branch(self, body: list, state: dict, keys: "set", line: int, paths: "list[dict]") -> bool:
        inside = {**state, **{k: _Check(line, None) for k in keys}}
        ends = self.block(body, inside)
        if not ends:
            paths.append({k: inside[k] for k in state if k in inside})
        return ends

    @staticmethod
    def _joined(state: dict, paths: "list[dict]") -> None:
        """After branches: what is known on every way, waited on if on any."""
        known = {k: max((p[k] for p in paths), key=lambda c: c.waited is not None)
                 for k in state if all(k in p for p in paths)}
        state.clear()
        state.update(known)

    def _statement(self, s, state: dict) -> bool:
        kind = s.kind
        if kind == "CallStat":
            key = self._taken(s.call)
            check = state.pop(key, None) if key else None
            if check and check.waited is not None:
                self.found.append(Found(s.line, key[1], key[0], check.line, check.waited))
            if call_name(s.call) == "assert" and s.call.args:
                self._passes(s.call, state)
                state.update({k: _Check(s.line, None) for k in self._reads(s.call.args[0])})
                return False
            self._passes(s.call, state)
            return call_name(s.call) == "error"
        if kind in ("Local", "Assign", "CompoundAssign"):
            values = [s.value] if kind == "CompoundAssign" else s.values
            for v in values:
                self._passes(v, state)
            names = s.names if kind == "Local" else [
                t.name if t.kind == "Name" else None for t in ([s.target] if kind == "CompoundAssign" else s.targets)]
            for i, name in enumerate(names):
                if name is not None:
                    self._assigned(name, values[i] if kind != "CompoundAssign" and i < len(values) else None, state)
            return False
        if kind == "If":
            paths: "list[dict]" = []
            for cond, body in s.clauses:
                self._passes(cond, state)
                keys = self._reads(cond)
                if self._branch(body, state, keys, cond.line, paths):
                    state.update({k: _Check(cond.line, None) for k in keys})   # past here it was there
            if s.orelse is None or not self.block(s.orelse, state):
                paths.append(dict(state))
            if not paths:
                return True
            self._joined(state, paths)
            return False
        if kind in ("While", "Repeat", "Fornum", "Forin"):
            keys: "set" = set()
            if kind in ("While", "Repeat"):
                self._passes(s.cond, state)
                keys = self._reads(s.cond) if kind == "While" else keys
            else:
                for e in ([s.start, s.stop] if kind == "Fornum" else s.exprs):
                    self._passes(e, state)
                for name in ([s.var] if kind == "Fornum" else s.names):
                    self._assigned(name, None, state)
            paths = [dict(state)]
            self._branch(s.body, state, keys, s.line, paths)
            self._joined(state, paths)
            return False
        if kind == "Do":
            return self.block(s.body, state)
        if kind == "Return":
            for v in s.values:
                self._passes(v, state)
            return True
        if kind == "LocalFunction":
            self._assigned(s.name, None, state)
        return kind in ("Break", "Goto")


def judge(body: list, facts: Facts) -> "list[Found]":
    """The removals of a handler's body that come after a check and a wait."""
    w = _Walk(facts)
    w.block(body, {})
    return w.found


def message(label: str, f: Found) -> str:
    what = f"the player's {f.what} balance" if f.kind == "money" else f"the item {f.what}"
    return (f"{label} checks {what} on line {f.checked}, waits on line {f.waited} and then takes it without asking "
            "whether that worked. The player can spend it or hand it on during the wait, and the handler goes on as "
            "if it had been paid.")
