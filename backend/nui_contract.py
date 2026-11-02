"""NUI wiring between client Lua and the NUI page.

  nui-message-unhandled  Lua SendNUIMessage({type|action = 'X'}) that the page's
                         window 'message' listener never handles, handles with an
                         empty branch (`case 'open': break;`), dispatches on
                         another key, or that no listener receives at all (NUI
                         messages are posted to the page's window: a listener
                         added to document or any element, or an onmessage on
                         document / <html>, never receives them; the body's
                         onmessage is the window's).
  nui-callback-missing   the page posts to http(s)://<this resource>/<name>
                         (directly, through a URL variable or URL builder, or
                         through a helper such as post(name, data) — a call
                         counts when its callee resolves to the helper) but no
                         client script registers that callback (Lua
                         RegisterNUICallback, or the JS runtime's
                         RegisterNuiCallback(Type)).
  nui-focus-trap         SetNuiFocus(true, ...) with no SetNuiFocus(false, false)
                         reachable from any close path.

Lua through lua_ast, JavaScript through tree-sitter (js_ast). Every check that
meets something it cannot resolve — a computed callback name, a listener it
cannot see into, a payload handed whole to unknown code, a URL it cannot read,
a posting helper used other than by calling it, a script the page runs that it
cannot read, a client file that does not parse — stays silent: findings are
evidence, never guesses.

Dispatch sites carry their guard path: a `switch (d.type)` nested in the
`case 'notify':` branch of `switch (d.action)` only applies to messages that
send action 'notify', and what it misses is reported as medium.

Each Lua file and each script is walked once into an index (enclosing
function, call sites by name, direct facts per function); everything after
that is lookups, so a qb-phone-sized resource stays in milliseconds.

Pure: nothing is executed.
"""

from __future__ import annotations

import re
from typing import Optional

import js_ast
import js_scope
import lua_ast
from js_ast import text as _t
from lua_ast import final_name, is_call, string_value, walk

MESSAGE_RULE = "nui-message-unhandled"
CALLBACK_RULE = "nui-callback-missing"
FOCUS_RULE = "nui-focus-trap"

DISPATCH_KEYS = ("type", "action", "event", "cmd", "method")

_SEND = ("SendNUIMessage", "SendNuiMessage")
_REGISTER_CALLBACK = ("RegisterNUICallback", "RegisterNuiCallback", "RegisterNuiCallbackType",
                      "RegisterRawNuiCallback")
_EVENT_REGISTRATIONS = ("RegisterNetEvent", "AddEventHandler", "RegisterClientEvent")
_STARTUP_EVENTS = {"onResourceStop", "onClientResourceStop", "onResourceStart", "onClientResourceStart"}
# Calls whose function arguments do not escape to code outside the resource:
# run in place (pcall), at startup (threads, whose loop bodies are roots of
# their own) or classified explicitly below.
_NOT_ESCAPING = {"pcall", "xpcall", "CreateThread", "CreateThreadNow", "SetTimeout", "RegisterCommand",
                 "exports", *_EVENT_REGISTRATIONS, *_REGISTER_CALLBACK}
_LOOPS = ("While", "Repeat", "Fornum", "Forin")
_POST_FUNCS = ("fetch", "window.fetch", "$.post", "jQuery.post", "$.get", "jQuery.get", "$.getJSON",
               "jQuery.getJSON", "axios.post", "axios.get", "axios", "navigator.sendBeacon")
_AJAX_FUNCS = ("$.ajax", "jQuery.ajax")
_NOT_DISPATCH_CALLEES = {"String", "Number", "Boolean", "parseInt", "parseFloat", "JSON.stringify"}
# Methods that only compare, test or store a value: `['a', 'b'].includes(d.type)`
# is a dispatch condition (_cond_values), not a key handed to unseen code.
_QUERY_METHODS = {"includes", "indexOf", "lastIndexOf", "has", "startsWith", "endsWith", "test", "match",
                  "localeCompare", "toString", "toLowerCase", "toUpperCase", "trim", "push", "add", "set"}


class Result:
    def __init__(self):
        self.findings: "list[tuple]" = []   # (rule, file, line, message, severity)
        self.notes: "list[str]" = []


# ─── Lua side ────────────────────────────────────────────────────────────────

class _Facts:
    """What one function body does directly (nested functions excluded)."""
    __slots__ = ("releases", "calls", "nested", "returns", "focus")

    def __init__(self):
        self.releases = False
        self.calls: "set[str]" = set()
        self.nested: list = []
        self.returns: list = []
        self.focus = False          # its subtree calls SetNuiFocus with a `true` argument


class _Message:
    __slots__ = ("file", "line", "fields", "dynamic", "with_focus")

    def __init__(self, file, line, fields, dynamic, with_focus):
        self.file, self.line, self.fields, self.dynamic, self.with_focus = file, line, fields, dynamic, with_focus

    def dispatch(self) -> "dict[str, set[str]]":
        return {k: v for k, v in self.fields.items() if k in DISPATCH_KEYS and v}


def _focus_kind(call) -> str:
    """'on' | 'release' | 'toggle' for a SetNuiFocus call."""
    kinds = [a.kind for a in call.args[:2]] + ["Nil"] * (2 - len(call.args[:2]))
    if "True" in kinds:
        return "on"
    if all(k in ("False", "Nil") for k in kinds):
        return "release"
    return "toggle"   # SetNuiFocus(open, open): both ways


class LuaSide:
    """Client Lua facts for the three rules, from one walk per file."""

    def __init__(self, lua_files: list):
        self.files = [f for f in lua_files if f.ast is not None and f.client_side]
        self.funcs: "dict[str, object]" = {}          # module function name -> Function node
        self.members: "dict[str, list]" = {}          # key -> Functions defined as M.key / M:key / { key = fn }
        self.fn_name: "dict[int, str]" = {}
        self.fn_parent: "dict[int, object]" = {}      # id(Function) -> enclosing Function or None
        self.fn_file: "dict[int, object]" = {}        # id(Function) -> LuaFile
        self.facts: "dict[object, _Facts]" = {}       # id(Function) | ('chunk', file) -> facts
        self.calls: "dict[str, list]" = {}            # final name -> [(file, call, enclosing fn)]
        self.bindings: "dict[tuple, list]" = {}       # (scope key, name) -> bound value nodes
        self.sends: list = []                         # (file, call, enclosing fn)
        self.callbacks: "dict[str, tuple]" = {}       # name -> (file, line, Function or None)
        self.dynamic_callbacks = False
        self.dynamic_registrars: "set[int]" = set()   # id(Function) registering a callback under a computed name
        self.focus_on: list = []                      # (file, call)
        self.release_ids: "set[int]" = set()
        self.roots: list = []                         # (label, handler arg: Function / Name / Index)
        self.stop_handlers: list = []                 # Functions run on resource stop / start
        self.thread_fns: list = []
        value_names: list = []                        # Name nodes used as values (not called)
        escaping: list = []                           # (callee final name, [Function / Index nodes], args)
        for f in self.files:
            self._walk(f, value_names, escaping)
        for name, fn in self.funcs.items():
            self.fn_name.setdefault(id(fn), name)
        for n in value_names:
            if n.name in self.funcs:
                self.roots.append((f"function value {n.name}", self.funcs[n.name]))
        for callee, fns, args in escaping:
            # A function literal handed to a local helper stays inside the
            # resource — unless that helper registers NUI callbacks under a
            # computed name (on('close', function ... end)): then every
            # function-valued argument is a NUI callback, resolvable or not.
            if callee in self.funcs:
                if id(self.funcs[callee]) in self.dynamic_registrars:
                    self.roots.extend((f"callback passed to {callee}", a) for a in args
                                      if a.kind in ("Function", "Name", "Index", "Paren"))
                continue
            for fn in fns:
                if fn.kind == "Function":
                    self.roots.append((f"callback passed to {callee}", fn))
                else:   # M.close handed over as a value
                    self.roots.extend((f"callback passed to {callee}", m) for m in self.members.get(fn.key.value, ()))
        self.messages = []
        self.unresolved_messages = 0
        for f, call, fn in self.sends:
            self._message(f, call, fn)

    @staticmethod
    def _scope_key(f, fn):
        return id(fn) if fn is not None else ("chunk", f.name)

    def _walk(self, f, value_names: list, escaping: list) -> None:
        not_values: "set[int]" = set()
        self.facts[("chunk", f.name)] = _Facts()
        stack = [(f.ast, None)]
        while stack:
            n, fn = stack.pop()
            key = self._scope_key(f, fn)
            facts = self.facts[key]
            k = n.kind
            if k == "Function":
                facts.nested.append(n)
                self.fn_parent[id(n)] = fn
                self.fn_file[id(n)] = f
                self.facts[id(n)] = _Facts()
            elif k in ("Call", "Method"):
                self._visit_call(f, n, fn, facts, not_values, escaping)
            elif k == "Return":
                facts.returns.append(n)
            elif k == "Local":
                for name, value in zip(n.names, n.values):
                    self.bindings.setdefault((key, name), []).append(value)
                    if value.kind == "Function":
                        self.funcs.setdefault(name, value)
            elif k == "LocalFunction":
                self.funcs.setdefault(n.name, n.func)
            elif k == "Assign":
                for target, value in zip(n.targets, n.values):
                    if target.kind == "Name":
                        not_values.add(id(target))
                        self.bindings.setdefault((key, target.name), []).append(value)
                        if value.kind == "Function":
                            self.funcs.setdefault(target.name, value)
                    elif value.kind == "Function" and target.kind == "Index" and target.key.kind == "String":
                        self.members.setdefault(target.key.value, []).append(value)
            elif k == "FunctionDecl":
                not_values.add(id(n.target))
                if n.target.kind == "Name":
                    self.funcs.setdefault(n.target.name, n.func)
                elif n.target.kind == "Index":
                    self.members.setdefault(n.target.key.value, []).append(n.func)
            elif k == "Field":
                if n.named and n.key is not None and n.key.kind == "String" and n.value.kind == "Function":
                    self.members.setdefault(n.key.value, []).append(n.value)
            elif k == "CompoundAssign":
                not_values.add(id(n.target))
            elif k == "Name" and id(n) not in not_values:
                value_names.append(n)
            inner = n if k == "Function" else fn
            stack.extend((c, inner) for c in reversed(list(lua_ast.iter_children(n))))

    def _visit_call(self, f, n, fn, facts: _Facts, not_values: "set[int]", escaping: list) -> None:
        name = final_name(n) or ""
        facts.calls.add(name)
        self.calls.setdefault(name, []).append((f, n, fn))
        if n.kind == "Call" and n.func.kind == "Name":
            not_values.add(id(n.func))
        args = list(n.args)
        if name == "SetNuiFocus" and n.kind == "Call":
            kind = _focus_kind(n)
            if kind in ("on", "toggle"):
                self.focus_on.append((f, n))
                scope = fn
                while scope is not None:          # every enclosing function's subtree takes focus
                    self.facts[id(scope)].focus = True
                    scope = self.fn_parent.get(id(scope))
            if kind in ("release", "toggle"):
                facts.releases = True
                self.release_ids.add(id(n))
            return
        if name in _SEND and args:
            self.sends.append((f, n, fn))
            return
        if name in _REGISTER_CALLBACK and args:
            cb = string_value(args[0])
            handler = args[1] if len(args) > 1 else None
            if handler is not None and handler.kind == "Name":
                not_values.add(id(handler))
            if cb is None:
                # RegisterNUICallback(name, fn) in a loop / helper / from Config:
                # the handler is a close path for whatever name it gets. A
                # helper's own parameter is covered by its call sites' arguments.
                self.dynamic_callbacks = True
                if handler is not None and not (handler.kind == "Name" and fn is not None
                                                and handler.name in fn.params):
                    self.roots.append(("computed NUI callback", handler))
                scope = fn
                while scope is not None:
                    self.dynamic_registrars.add(id(scope))
                    scope = self.fn_parent.get(id(scope))
            else:
                self.callbacks.setdefault(cb, (f.name, n.line, handler))
            return
        if name in ("RegisterCommand", "exports", "SetTimeout") and len(args) > 1:
            label = {"RegisterCommand": "command", "exports": "export", "SetTimeout": "timer"}[name]
            if args[1].kind == "Name":
                not_values.add(id(args[1]))
            self.roots.append((f"{label} '{string_value(args[0]) or '?'}'", args[1]))
            return
        if name in _EVENT_REGISTRATIONS and len(args) > 1:
            event = string_value(args[0]) or ""
            if args[1].kind == "Name":
                not_values.add(id(args[1]))
            if event.startswith("__cfx_nui:"):
                cb = event[len("__cfx_nui:"):]
                if self.callbacks.get(cb, (None, None, None))[2] is None:   # RegisterNuiCallbackType first
                    self.callbacks[cb] = (f.name, n.line, args[1])
            elif args[0].kind == "BinOp" and args[0].op == ".." and \
                    (string_value(args[0].left) or "").startswith("__cfx_nui:"):
                self.dynamic_callbacks = True                               # '__cfx_nui:' .. name
                self.roots.append(("computed NUI callback", args[1]))
            elif event in _STARTUP_EVENTS:
                self.stop_handlers.append(args[1])
            else:
                self.roots.append((f"event '{event}'", args[1]))
            return
        if name in ("CreateThread", "CreateThreadNow") and args:
            if args[0].kind == "Name":
                not_values.add(id(args[0]))
            self.thread_fns.append(args[0])
            return
        if name not in _NOT_ESCAPING:
            escaping.append((name, _function_args(args), args))

    def resolve(self, node) -> Optional[object]:
        """The Function a handler argument denotes (literal or module function name)."""
        return lua_ast.resolve_func(node, self.funcs)

    # -- SendNUIMessage payloads
    def _message(self, f, call, fn) -> None:
        arg = call.args[0]
        tables = self._tables(arg, f, fn, 0)
        if tables is None:
            self.unresolved_messages += 1
            return
        with_focus = fn is not None and self.facts[id(fn)].focus
        for table, tf, tfn in tables:
            fields: "dict[str, set[str]]" = {}
            dynamic: "set[str]" = set()
            for field in table.fields:
                if field.named and field.key is not None and field.key.kind == "String":
                    values = self._strings(field.value, tf, tfn, 0)
                    if values is None:
                        dynamic.add(field.key.value)
                    else:
                        fields.setdefault(field.key.value, set()).update(values)
            self.messages.append(_Message(f.name, call.line, fields, dynamic, with_focus))

    def _bound(self, name: str, f, fn) -> "Optional[tuple[list, object]]":
        """Values bound to `name` in the nearest enclosing scope that binds it."""
        scope = fn
        while True:
            values = self.bindings.get((self._scope_key(f, scope), name))
            if values:
                return values, scope
            if scope is None:
                return None
            scope = self.fn_parent.get(id(scope))

    def _call_sites(self, fn):
        name = self.fn_name.get(id(fn))
        return self.calls.get(name, []) if name else None

    def _tables(self, e, f, fn, depth: int) -> "Optional[list]":
        """Table constructors an expression can evaluate to, with the file and
        function they live in; None when any possibility is unknown."""
        if e is None or depth > 3:
            return None
        k = e.kind
        while k == "Paren":
            e = e.expr
            if e is None:
                return None
            k = e.kind
        if k == "Table":
            return [(e, f, fn)]
        if k == "BinOp" and e.op in ("and", "or"):
            out: list = []
            for p in _value_leaves(e):
                sub = self._tables(p, f, fn, depth)
                if sub is None:
                    return None
                out += sub
            return out
        if k == "Call" and lua_ast.call_name(e) == "json.encode" and e.args:
            return self._tables(e.args[0], f, fn, depth)
        if k == "Call" and final_name(e) in self.funcs:
            target = self.funcs[final_name(e)]
            facts = self.facts.get(id(target))
            tf = self.fn_file.get(id(target))
            if facts is None or tf is None:
                return None
            out = []
            for ret in facts.returns:
                if not ret.values:
                    continue
                sub = self._tables(ret.values[0], tf, target, depth + 1)
                if sub is None:
                    return None
                out += sub
            return out or None
        if k == "Name":
            bound = self._bound(e.name, f, fn)
            if bound is not None:
                values, scope = bound
                out = []
                for v in values:
                    if v.kind == "Nil":
                        continue
                    sub = self._tables(v, f, scope, depth + 1)
                    if sub is None:
                        return None
                    out += sub
                return out or None
            if fn is not None and e.name in fn.params:
                idx = fn.params.index(e.name)
                sites = self._call_sites(fn)
                if not sites:
                    return None
                out = []
                for cf, call, cfn in sites:
                    if idx < len(call.args):
                        sub = self._tables(call.args[idx], cf, cfn, depth + 1)
                        if sub is None:
                            return None
                        out += sub
                return out or None
        return None

    def _strings(self, e, f, fn, depth: int) -> "Optional[set[str]]":
        """Literal strings a table field can hold; None when unknown."""
        if e is None or depth > 3:
            return None
        k = e.kind
        if k == "String":
            return {e.value}
        while k == "Paren":
            e = e.expr
            if e is None:
                return None
            k = e.kind
        if k == "String":
            return {e.value}
        if k == "BinOp" and e.op in ("and", "or"):
            out: "set[str]" = set()
            for p in _value_leaves(e):
                sub = self._strings(p, f, fn, depth)
                if sub is None:
                    return None
                out |= sub
            return out
        if k != "Name":
            return None
        if fn is not None and e.name in fn.params:
            idx = fn.params.index(e.name)
            sites = self._call_sites(fn)
            if not sites:
                return None
            out: "set[str]" = set()
            for cf, call, cfn in sites:
                if idx >= len(call.args):
                    continue
                sub = self._strings(call.args[idx], cf, cfn, depth + 1)
                if sub is None:
                    return None
                out |= sub
            return out
        bound = self._bound(e.name, f, fn)
        if bound is None:
            return None
        values, scope = bound
        out = set()
        for v in values:
            sub = self._strings(v, f, scope, depth + 1)
            if sub is None:
                return None
            out |= sub
        return out

    # -- focus reachability
    def reaches_release(self, roots: list) -> "Optional[bool]":
        """Does any root (a handler argument: function literal, module function
        name, or a thread loop) reach a release, through nested functions and
        calls to module functions? None when a root cannot be resolved."""
        seen: "set[int]" = set()
        stack, unresolved = [], False
        for _label, node in roots:
            target = node if node is None or node.kind in _LOOPS else self.resolve(node)
            if target is None:
                unresolved = True
            else:
                stack.append(target)
        while stack:
            node = stack.pop()
            if id(node) in seen:
                continue
            seen.add(id(node))
            if node.kind == "Function":
                facts = self.facts.get(id(node))
                if facts is None:
                    continue
                if facts.releases:
                    return True
                stack.extend(facts.nested)
                for c in facts.calls:
                    stack.extend(self.callees(c))
                continue
            for m in walk(node):     # a thread loop body
                if id(m) in self.release_ids:
                    return True
                if is_call(m):
                    stack.extend(self.callees(final_name(m)))
        return None if unresolved else False

    def callees(self, name: Optional[str]) -> list:
        """Every function a call by this final name may run: the module
        function of that name and any M.name / M:name member (over-approximate:
        reaching more only makes the focus check quieter)."""
        if not name:
            return []
        out = list(self.members.get(name, ()))
        if name in self.funcs:
            out.append(self.funcs[name])
        return out

    def thread_loops(self) -> list:
        out = []
        for arg in self.thread_fns:
            fn = self.resolve(arg)
            if fn is None:
                continue
            out.extend(("thread loop", m) for m in walk(fn.body, skip_functions=True) if m.kind in _LOOPS)
        return out

    def releases_in(self, node) -> bool:
        return node is not None and any(id(m) in self.release_ids for m in walk(node))


def _value_leaves(e) -> list:
    """The values an and/or expression can evaluate to (`a and b` -> b,
    `a or b` -> a, b), through parentheses, without recursing per term."""
    out, stack = [], [e]
    while stack:
        x = stack.pop()
        while x is not None and x.kind == "Paren":
            x = x.expr
        if x is None:
            continue
        if x.kind == "BinOp" and x.op in ("and", "or"):
            stack.append(x.right)
            if x.op == "or":
                stack.append(x.left)
            continue
        out.append(x)
    return out


def _function_args(args: list) -> list:
    """Function literals (and M.fn member references) among call arguments,
    also inside table constructors ({ onSelect = function() ... end })."""
    out, stack = [], list(args)
    while stack:
        a = stack.pop()
        if a.kind == "Function" or (a.kind == "Index" and a.key.kind == "String"):
            out.append(a)
        elif a.kind == "Paren":
            stack.append(a.expr)
        elif a.kind == "Table":
            stack.extend(field.value for field in a.fields)
    return out


# ─── JS side ─────────────────────────────────────────────────────────────────

class _Site:
    """One dispatch construct on a payload key, under a guard path:
    ((key, values), ...) of the enclosing dispatch branches."""
    __slots__ = ("key", "guard", "values", "catch_all", "dynamic")

    def __init__(self, key: str, guard: tuple):
        self.key = key
        self.guard = guard
        self.values: "dict[str, list[bool]]" = {}   # value -> [branch is non-empty, ...]
        self.catch_all = False
        self.dynamic = False

    def mark(self, value: str, non_empty: bool) -> None:
        self.values.setdefault(value, []).append(non_empty)


class _Ctx:
    __slots__ = ("event", "aliases", "keyvars", "jq", "depth", "script")

    def __init__(self, event, aliases, keyvars, jq, depth, script):
        self.event, self.aliases, self.keyvars, self.jq, self.depth = event, aliases, keyvars, jq, depth
        self.script = script


_UNKNOWN = object()     # a URL / value the analysis cannot read (never "not a NUI URL")

_LISTEN_METHODS = ("addEventListener", "on", "bind", "one")
_FUNCTION_LITERALS = ("function_expression", "function", "arrow_function")
_HTTP_METHODS = {"get", "post", "put", "patch", "delete", "head", "options"}
# Methods that test the dispatch key without naming the values it can take:
# d.type.startsWith('hud_'), /^open/.test(d.type), handlers.has(d.type) ...
_KEY_TEST_METHODS = {"includes", "indexOf", "lastIndexOf", "has", "get", "startsWith", "endsWith", "test",
                     "match", "matchAll", "search", "localeCompare", "some", "find", "findIndex", "every",
                     "filter"}
_READ_ONLY_CALLS = {"Object.keys", "Object.values", "Object.entries", "Object.hasOwn", "JSON.stringify"}
_NOT_WINDOW_CTORS = {"Worker", "SharedWorker", "WebSocket", "BroadcastChannel", "EventSource", "MessageChannel"}


def _empty_body(stmts: list) -> bool:
    """A branch that does nothing: only break / return; / empty blocks /
    comments / console.* calls."""
    real = [s for s in stmts if s is not None and s.type not in ("comment", "empty_statement", "break_statement")]
    if not real:
        return True
    if len(real) == 1 and real[0].type == "return_statement" and not real[0].named_children:
        return True
    if len(real) == 1 and real[0].type == "statement_block":
        return _empty_body(real[0].named_children)
    return all(s.type == "expression_statement" and _t(s).startswith("console.") for s in real)


def _early_exit(stmts: list) -> bool:
    real = [s for s in stmts if s is not None and s.type not in ("comment", "empty_statement")]
    if len(real) == 1 and real[0].type == "statement_block":
        return _early_exit(real[0].named_children)
    return bool(real) and all(s.type in ("return_statement", "break_statement", "continue_statement")
                              for s in real)


def _ends_in_exit(stmts: list) -> bool:
    """Does the branch end by leaving the function / case (`...; return;`)?"""
    real = [s for s in stmts if s is not None and s.type not in ("comment", "empty_statement")]
    if len(real) == 1 and real[0].type == "statement_block":
        return _ends_in_exit(real[0].named_children)
    return bool(real) and real[-1].type in ("return_statement", "throw_statement", "break_statement",
                                            "continue_statement")


def _branch_stmts(node) -> list:
    if node is None:
        return []
    return node.named_children if node.type == "statement_block" else [node]


def _cooked(n) -> str:
    """A JS string / template literal's text with escapes resolved and every
    ${...} replaced by NUL (its value is unknown)."""
    out = []
    for c in n.children:
        if c.type == "string_fragment":
            out.append(_t(c))
        elif c.type == "escape_sequence":
            esc = _t(c)
            out.append({"\\n": "\n", "\\t": "\t", "\\r": "\r"}.get(esc, esc[1:2]))
        elif c.type == "template_substitution":
            out.append("\0")
    return "".join(out)


class JsSide:
    """Message dispatch and callback posts of a page's own scripts (and the
    code of its event-handler attributes)."""

    def __init__(self, scripts: "list[js_ast.Script]"):
        self.scripts = scripts
        self._classic = [s for s in scripts if not s.module]
        # Top-level functions (declarations and `const f = () => ...`) by name:
        # of module scripts (what an import names) and globals (classic
        # scripts' top level, window.f = function ...) for code that reads an
        # unbound name. A name bound to two functions resolves to neither.
        modules: "dict[str, list]" = {}
        globals_: "dict[str, list]" = {}
        for s in scripts:
            if s.attribute:
                continue
            into = modules if s.module else globals_
            for name, decls in s.index.decls.items():
                for d in decls:
                    if d[0] is not None:
                        continue
                    if d[1] == "function" or (d[1] == "var" and d[3] is not None and d[3].type in _FUNCTION_LITERALS):
                        into.setdefault(name, []).append((d[3], s))
            for a in s.index.nodes("assignment_expression"):
                left, right = a.child_by_field_name("left"), js_ast.unparen(a.child_by_field_name("right"))
                if left is not None and left.type == "member_expression" and right is not None \
                        and right.type in _FUNCTION_LITERALS and self._is_global_object(
                            left.child_by_field_name("object"), s):
                    globals_.setdefault(_t(left.child_by_field_name("property")), []).append((right, s))
        # Classic scripts' top-level bindings, and the classic scripts writing
        # `name = ...` somewhere, by name (one map instead of a scan per lookup:
        # a page can carry thousands of onclick= attributes).
        self._classic_top: "dict[str, list]" = {}
        self._classic_writers: "dict[str, list]" = {}
        for s in self._classic:
            for name, decls in s.index.decls.items():
                top = [d for d in decls if d[0] is None]
                if top:
                    self._classic_top.setdefault(name, []).append((s, top))
            for name in s.index.writes:
                self._classic_writers.setdefault(name, []).append(s)
        self._module_fn = {name: fns[0] for name, fns in modules.items() if len(fns) == 1}
        self._global_fn = {name: fns[0] for name, fns in globals_.items() if len(fns) == 1}
        self._members_cache: dict = {}
        self.listeners = 0
        self.unresolved_listener = False
        self.wrong_receivers: "list[tuple]" = []   # (file, line, receiver): a 'message' listener off window
        self.sites: "list[_Site]" = []
        self.opaque: "list[tuple]" = []           # guards under which the whole payload goes to unknown code
        self.keys_read: "set[str]" = set()
        self.posts: "dict[str, tuple]" = {}        # name -> (file, line): host is GetParentResourceName()
        self.posts_literal: "dict[str, tuple]" = {}  # name -> (file, line, host): https://<literal host>/<name>
        self.posts_unknown: "set[str]" = set()     # literal names under a host we cannot attribute
        self.dynamic_posts = False
        self.helper_names: "set[str]" = set()     # functions that post a parameter (post(name, ...))
        self._consumed: set = set()                # membership calls read as dispatch conditions
        self._own_hosts = self._own_host_names()
        try:
            self._find_listeners()
        except RecursionError:
            self.unresolved_listener = True
        try:
            self._find_posts()
        except RecursionError:
            self.dynamic_posts = True

    # -- bindings -------------------------------------------------------------
    def _binding(self, ident, script) -> "Optional[tuple]":
        """What an identifier denotes, lexically: ('fn', node, script),
        ('value', node, script), ('param', (fn, index), script); None when it
        is unknown, ambiguous (two bindings / several writes) or a global
        nothing on the page declares."""
        name = _t(ident)
        hit = script.index.lookup(name, ident)
        owner = script
        if hit is None:
            if script.module and not script.attribute:
                return None
            found = self._classic_top.get(name, ())
            if len(found) != 1:
                return None
            owner, decls = found[0]
            scope = None
        else:
            scope, decls = hit
        if len(decls) != 1:
            return None
        _scope, kind, node, value = decls[0]
        writes = owner.index.writes_to(name, scope)
        if scope is None and not owner.module:
            writes += [w for s in self._classic_writers.get(name, ()) if s is not owner
                       for w in s.index.writes_to(name, None)]
        if kind == "function":
            return None if writes else ("fn", node, owner)
        if kind == "var":
            values = ([value] if value is not None else []) + [v for _n, v in writes]
            return ("value", values[0], owner) if len(values) == 1 and values[0] is not None else None
        if kind == "param" and value is not None and not writes:
            return ("param", (scope, value), owner)
        return None

    def _value(self, e, script, depth: int = 0):
        """Follow identifiers to the single value they hold: (node, script)."""
        e = js_ast.unparen(e)
        while e is not None and e.type == "identifier" and depth < 4:
            b = self._binding(e, script)
            if b is None or b[0] != "value":
                break
            e, script = js_ast.unparen(b[1]), b[2]
            depth += 1
        return e, script

    @staticmethod
    def _is_global_object(obj, script) -> bool:
        """window / self / globalThis, unbound in `script`."""
        obj = js_ast.unparen(obj)
        return obj is not None and obj.type == "identifier" and _t(obj) in ("window", "self", "globalThis") \
            and script.index.lookup(_t(obj), obj) is None

    def _resolve_fn(self, n, script, depth: int = 0) -> "Optional[tuple]":
        """(function node, its script) a handler / callee expression denotes:
        a function literal, or a name bound to one — lexically, through
        `const send = post`, through an import (`{ post as send }`), or to
        the one global function of that name."""
        n = js_ast.unparen(n)
        if n is None or depth > 4:
            return None
        if n.type in _FUNCTION_LITERALS or n.type == "method_definition":
            return n, script
        if n.type != "identifier":
            return None
        b = self._binding(n, script)
        if b is not None:
            if b[0] == "fn":
                return b[1], b[2]
            if b[0] == "value":
                v, vs = self._value(b[1], b[2])
                if v is not None and v.type == "identifier":
                    return self._resolve_fn(v, vs, depth + 1)       # const send = post
                return (v, vs) if v is not None and v.type in _FUNCTION_LITERALS else None
            return None
        name = _t(n)
        here = script.index.lookup(name, n)
        if here is not None:
            if any(d[1] != "import" for d in here[1]) or len(here[1]) != 1:
                return None                    # bound here, but not to one function
            original = js_ast.import_original(here[1][0][2], name)
            return self._module_fn.get(original) if original not in (None, "*", "default") else None
        return self._global_fn.get(name)       # a global: a classic script's top level / window.f = ...

    # -- listeners ------------------------------------------------------------
    # Receivers of a 'message' listener. NUI messages are posted to the page's
    # window: a listener there fires; so does an `onmessage` handler set on
    # the body element (HTML: body's onmessage reflects the window's). Nothing
    # else ever sees them — document, <html>, other elements, and any element's
    # addEventListener('message') (an event dispatched at the window does not
    # propagate down).
    _WINDOW, _BODY, _DOCUMENT, _ELEMENT, _NODE, _CHANNEL, _UNKNOWN_RECEIVER = (
        "window", "body", "document", "element", "node", "channel", "unknown")
    _NOT_WINDOW = ("body", "document", "element", "node")   # addEventListener there never fires

    def _receiver(self, obj, script, depth: int = 0) -> str:
        """What a 'message' listener is attached to: 'window'; 'body' (the
        body element); 'document'; 'element' (an element that is not the
        body: <html>, <head>, a created <div>); 'node' (an element that may be
        the body: getElementById('x'), $('#x')); 'channel' (a worker / socket
        / BroadcastChannel: not NUI); 'unknown'."""
        obj = js_ast.unparen(obj)
        if obj is None or depth > 3:
            return "unknown"
        t = obj.type
        if t == "identifier":
            name = _t(obj)
            if script.index.lookup(name, obj) is None:
                if name in ("window", "self", "globalThis"):
                    return "window"
                if name == "document":
                    return "document"
            v, vs = self._value(obj, script)
            if v is not None and v != js_ast.unparen(obj):
                return self._receiver(v, vs, depth + 1)     # const w = window / const b = document.body
            return "unknown"
        if t == "this":
            return "window" if not script.module and script.index.function_of.get(obj) is None else "unknown"
        if t == "member_expression":
            prop = _t(obj.child_by_field_name("property"))
            base = self._receiver(obj.child_by_field_name("object"), script, depth + 1)
            if base == "window":
                return {"window": "window", "self": "window", "globalThis": "window",
                        "document": "document"}.get(prop, "unknown")
            if base == "document":
                return {"body": "body", "documentElement": "element", "head": "element",
                        "activeElement": "node", "scrollingElement": "node"}.get(prop, "unknown")
            if base in ("body", "element", "node") and prop in ("parentElement", "parentNode", "firstElementChild",
                                                                "lastElementChild", "nextElementSibling",
                                                                "previousElementSibling", "offsetParent"):
                return "node"
            return "unknown"
        if t == "call_expression":
            fn = obj.child_by_field_name("function")
            name = _t(fn) if fn is not None else ""
            args = js_ast.arguments(obj)
            first = js_ast.string_value(args[0]) if args else None
            if name in ("$", "jQuery") and args:
                if first is not None:
                    return "body" if first.strip().lower() == "body" else "node"     # $('body') / $('#app')
                return self._receiver(args[0], script, depth + 1)                   # $(window) / $(document)
            method = name.split(".")[-1]
            if method == "querySelector":
                tag = (first or "").strip().lower()
                return "body" if tag == "body" else "element" if tag in ("html", "head") else "node"
            if method in ("getElementById", "closest"):
                return "node"
            if method == "createElement":
                return "node" if (first or "").strip().lower() in ("body", "frameset") else "element"
            return "unknown"
        if t == "subscript_expression":
            # document.getElementsByTagName('body')[0] / document.querySelectorAll('div')[2]
            coll = js_ast.unparen(obj.child_by_field_name("object"))
            if coll is not None and coll.type == "call_expression":
                cname = _t(coll.child_by_field_name("function")).split(".")[-1]
                cargs = js_ast.arguments(coll)
                tag = (js_ast.string_value(cargs[0]) or "").strip().lower() if cargs else ""
                if cname in ("getElementsByTagName", "querySelectorAll") and tag == "body" and \
                        _t(obj.child_by_field_name("index")) == "0":
                    return "body"
                if cname in ("getElementsByTagName", "getElementsByClassName", "querySelectorAll",
                             "getElementsByName"):
                    return "node"
            return "unknown"
        if t == "new_expression":
            ctor = obj.child_by_field_name("constructor")
            return "channel" if ctor is not None and _t(ctor) in _NOT_WINDOW_CTORS else "unknown"
        return "unknown"

    def _event_name(self, arg, script) -> "Optional[str]":
        """The event a listener is registered for: a literal, a constant
        holding one, or — for a helper's parameter — the literals every call
        site passes. None when it cannot be told."""
        v = js_ast.string_value(arg)
        if v is not None:
            return v
        a = js_ast.unparen(arg)
        if a is None or a.type != "identifier":
            return None
        b = self._binding(a, script)
        if b is not None and b[0] == "value":
            v, _vs = self._value(b[1], b[2])
            return js_ast.string_value(v)
        if b is not None and b[0] == "param":
            fn, idx = b[1]
            name = js_ast.function_name(fn)
            values = set()
            sites = [c for s in self.scripts for c in s.index.nodes("call_expression")
                     if name and self._callee_name(c) == name]
            for c in sites:
                cargs = js_ast.arguments(c)
                lit = js_ast.string_value(cargs[idx]) if idx < len(cargs) else None
                if lit is None:
                    return None
                values.add(lit)
            if not sites or "message" in values:
                return None
            return sorted(values)[0]
        return None

    @staticmethod
    def _callee_name(call) -> Optional[str]:
        callee = call.child_by_field_name("function")
        if callee is None:
            return None
        if callee.type == "identifier":
            return _t(callee)
        if callee.type == "member_expression":
            return _t(callee.child_by_field_name("property"))
        return None

    def _find_listeners(self) -> None:
        for s in self.scripts:
            idx = s.index
            for n in idx.nodes("call_expression"):
                fn = n.child_by_field_name("function")
                args = js_ast.arguments(n)
                if fn is None or not args:
                    continue
                if _t(fn) in ("Object.assign", "Object.defineProperty", "Object.defineProperties",
                              "Reflect.defineProperty") and len(args) > 1:
                    self._assigned_handlers(_t(fn), args, s)
                    continue
                if len(args) == 1:
                    # $(window).on({ message: fn }): a listener we do not read
                    if fn.type == "member_expression" and _t(fn.child_by_field_name("property")) in \
                            ("on", "bind", "one") and args[0].type == "object" and \
                            re.search(r"\bmessage\b", _t(args[0])):
                        self.listeners += 1
                        self.unresolved_listener = True
                    continue
                if fn.type == "identifier":
                    if _t(fn) != "addEventListener" or s.index.lookup("addEventListener", fn) is not None:
                        continue
                    method, kind, jq = "addEventListener", "window", False
                elif fn.type == "member_expression":
                    method = _t(fn.child_by_field_name("property"))
                    obj = fn.child_by_field_name("object")
                    if method not in _LISTEN_METHODS:
                        continue
                    jq = method != "addEventListener"
                    target = js_ast.unparen(obj)
                    if jq:
                        # jQuery: $(window).on('message', fn), or a variable holding $(...)
                        v, vs = self._value(target, s)
                        if v is None or v.type != "call_expression" or _t(v.child_by_field_name("function")) \
                                not in ("$", "jQuery"):
                            continue    # some other emitter's .on('message')
                        kind = self._receiver(v, vs)
                    else:
                        kind = self._receiver(obj, s)
                else:
                    continue
                event = self._event_name(args[0], s)
                if event is not None and jq:          # 'message.ns' / 'message resize'
                    event = "message" if "message" in {x.split(".")[0] for x in event.split()} else event
                if event is not None and event != "message":
                    continue
                if kind == "channel":
                    continue                        # a worker's / socket's messages: not NUI
                if kind in self._NOT_WINDOW:
                    if event == "message":          # never fires, whichever element / document it is
                        self.wrong_receivers.append((s.file, s.line(n), _t(fn.child_by_field_name("object"))
                                                     if fn.type == "member_expression" else ""))
                    continue
                if event is None or kind == "unknown":
                    self.listeners += 1             # may be a message listener we cannot see into
                    self.unresolved_listener = True
                    continue
                self._listener(args[1], jq, s)
            for n in idx.nodes("assignment_expression"):
                left = js_ast.unparen(n.child_by_field_name("left"))
                if left is None:
                    continue
                if left.type == "identifier":
                    if _t(left) != "onmessage" or s.index.lookup("onmessage", left) is not None:
                        continue
                    kind = "window"
                elif left.type == "member_expression" and _t(left.child_by_field_name("property")) == "onmessage":
                    kind = self._receiver(left.child_by_field_name("object"), s)
                elif left.type == "subscript_expression" and \
                        js_ast.string_value(left.child_by_field_name("index")) == "onmessage":
                    kind = self._receiver(left.child_by_field_name("object"), s)
                else:
                    continue
                if kind == "channel":
                    continue
                if kind in ("document", "element"):
                    # document.onmessage / document.documentElement.onmessage never fire
                    self.wrong_receivers.append((s.file, s.line(n), _t(left.child_by_field_name("object"))))
                    continue
                if kind in ("node", "unknown"):
                    self.listeners += 1             # may be the body (getElementById('x')) or the window
                    self.unresolved_listener = True
                    continue
                self._listener(n.child_by_field_name("right"), False, s)   # window / body

    def _assigned_handlers(self, how: str, args: list, script) -> None:
        """Object.assign(window, { onmessage: fn }) sets a listener (on the
        window or the body). On those receivers a source we cannot read, a
        computed key, or defineProperty of onmessage may set one: an
        unresolved listener. On a receiver we cannot name, only an explicit
        onmessage key counts (unresolved)."""
        recv = self._receiver(args[0], script)
        if recv not in ("window", "body", "node", "unknown"):
            return
        window_like = recv in ("window", "body")
        if how != "Object.assign":
            key = js_ast.string_value(args[1]) if how != "Object.defineProperties" else None
            sets = re.search(r"\bonmessage\b", _t(args[1])) if how == "Object.defineProperties" else \
                key == "onmessage" or (key is None and window_like)
            if sets and (window_like or key == "onmessage"):
                self.listeners += 1
                self.unresolved_listener = True
            return
        for src in args[1:]:
            src = js_ast.unparen(src)
            if src is None or src.type != "object":
                if window_like:
                    self.listeners += 1         # Object.assign(window, handlers): keys unknown
                    self.unresolved_listener = True
                continue
            for p in src.named_children:
                key, value = None, None
                if p.type == "pair":
                    k = p.child_by_field_name("key")
                    key = _t(k) if k is not None and k.type == "property_identifier" else js_ast.string_value(k)
                    value = p.child_by_field_name("value")
                elif p.type == "method_definition":
                    nm = p.child_by_field_name("name")
                    key = _t(nm) if nm is not None and nm.type == "property_identifier" else None
                    value = p
                elif p.type == "shorthand_property_identifier":
                    key, value = _t(p), p
                elif p.type != "spread_element":
                    continue
                if key == "onmessage" and window_like:
                    self._listener(value, False, script)
                elif key == "onmessage" or (key is None and window_like):
                    self.listeners += 1         # may be onmessage (a computed key, a spread)
                    self.unresolved_listener = True

    def _listener(self, handler, jq: bool, script) -> None:
        self.listeners += 1
        hit = self._resolve_fn(handler, script)
        ps = js_ast.params(hit[0]) if hit is not None else []
        if hit is None or not ps:
            self.unresolved_listener = True
            return
        self._analyse(hit[0], ps[0], set(), jq, 0, (), hit[1])

    # -- dispatch -------------------------------------------------------------
    def _is_data(self, e, ctx: _Ctx) -> bool:
        """Does expression e denote the message payload?"""
        e = js_ast.unparen(e)
        if e is None:
            return False
        if e.type == "identifier" and _t(e) in ctx.aliases:
            return True
        if e.type == "member_expression" and _t(e.child_by_field_name("property")) == "data":
            obj = js_ast.unparen(e.child_by_field_name("object"))
            if obj is None:
                return False
            if ctx.event is not None and _t(obj) == ctx.event:
                return True
            if ctx.jq and obj.type == "member_expression" and _t(obj.child_by_field_name("property")) == \
                    "originalEvent" and _t(obj.child_by_field_name("object")) == ctx.event:
                return True
        if e.type == "binary_expression":   # e.data || {}
            op = e.child_by_field_name("operator")
            if op is not None and _t(op) in ("||", "??") and self._is_data(e.child_by_field_name("left"), ctx):
                return True
        return False

    def _is_event(self, e, ctx: _Ctx) -> bool:
        e = js_ast.unparen(e)
        return e is not None and e.type == "identifier" and ctx.event is not None and _t(e) == ctx.event

    def _key_of(self, e, ctx: _Ctx) -> Optional[str]:
        """'type' for data.type / data['type'] / a destructured `type`."""
        e = js_ast.unparen(e)
        if e is None:
            return None
        if e.type == "identifier" and _t(e) in ctx.keyvars:
            return ctx.keyvars[_t(e)]
        if e.type == "member_expression" and self._is_data(e.child_by_field_name("object"), ctx):
            return _t(e.child_by_field_name("property"))
        if e.type == "subscript_expression" and self._is_data(e.child_by_field_name("object"), ctx):
            return js_ast.string_value(e.child_by_field_name("index"))
        return None

    def _key_in(self, e, ctx: _Ctx) -> Optional[str]:
        """A dispatch key read anywhere inside e (not under typeof)."""
        stack = [e]
        while stack:
            x = stack.pop()
            if x is None:
                continue
            if x.type == "unary_expression" and _t(x.child_by_field_name("operator")) == "typeof":
                continue
            k = self._key_of(x, ctx)
            if k in DISPATCH_KEYS:
                return k
            stack.extend(x.named_children)
        return None

    def _site(self, key: str, guard: tuple) -> _Site:
        site = _Site(key, guard)
        self.sites.append(site)
        return site

    def _analyse(self, fn, event, data_aliases: "set[str]", jq: bool, depth: int, guard: tuple, script) -> None:
        """One handler (or a function the payload / event is delegated to)."""
        event_name = _t(event) if event is not None and event.type == "identifier" else None
        aliases = set(data_aliases)
        if event is not None and event.type == "object_pattern":     # ({ data }) => ...
            for c in event.named_children:
                if c.type == "shorthand_property_identifier_pattern" and _t(c) == "data":
                    aliases.add("data")
        body = fn.child_by_field_name("body")
        if body is None:
            return
        ctx = _Ctx(event_name, aliases, {}, jq, depth, script)
        bindings = [n for n in js_ast.walk(body) if n.type in ("variable_declarator", "assignment_expression")]
        changed = True
        while changed:        # payload aliases and destructured keys, to a fixpoint
            changed = False
            for n in bindings:
                left = n.child_by_field_name("name") or n.child_by_field_name("left")
                right = n.child_by_field_name("value") or n.child_by_field_name("right")
                if left is None or right is None:
                    continue
                if left.type == "identifier" and _t(left) not in aliases and self._is_data(right, ctx):
                    aliases.add(_t(left))
                    changed = True
                elif left.type == "object_pattern" and self._is_data(right, ctx):
                    for c in left.named_children:
                        if c.type == "shorthand_property_identifier_pattern" and _t(c) not in ctx.keyvars:
                            ctx.keyvars[_t(c)] = _t(c)
                            changed = True
                        elif c.type == "pair_pattern":
                            k, v = c.child_by_field_name("key"), c.child_by_field_name("value")
                            if v is not None and v.type == "identifier" and _t(v) not in ctx.keyvars:
                                ctx.keyvars[_t(v)] = _t(k)
                                changed = True
                elif left.type == "identifier" and _t(left) not in ctx.keyvars:
                    key = self._key_of(right, ctx)
                    if key:
                        ctx.keyvars[_t(left)] = key
                        changed = True
        self.keys_read.update(ctx.keyvars.values())
        self._scan(body, None, guard, ctx)

    def _scan_all(self, nodes, parent, guard: tuple, ctx: _Ctx) -> None:
        for c in nodes:
            if c is not None:
                self._scan(c, parent, guard, ctx)

    def _scan(self, n, parent, guard: tuple, ctx: _Ctx) -> None:
        t = n.type
        if t == "switch_statement":
            key = self._key_of(n.child_by_field_name("value"), ctx)
            if key in DISPATCH_KEYS:
                self._switch(n, key, guard, ctx)
                return
        elif t == "if_statement":
            hit = self._cond_values(js_ast.unparen(n.child_by_field_name("condition")), ctx)
            if hit is not None and hit[0] in DISPATCH_KEYS:
                self._if(n, hit, guard, ctx)
                return
        elif t == "subscript_expression":
            key = self._key_of(n.child_by_field_name("index"), ctx)
            if key in DISPATCH_KEYS:
                self._handler_map(n, key, guard, ctx)
        elif t == "call_expression":
            self._call(n, guard, ctx)
        elif t == "member_expression":
            if self._is_data(n.child_by_field_name("object"), ctx):
                self.keys_read.add(_t(n.child_by_field_name("property")))
            elif parent is not None and self._is_data(n, ctx):
                self._maybe_generic(n, parent, guard, ctx)        # event.data itself handed on
        elif t == "identifier" and parent is not None and (_t(n) in ctx.aliases or self._is_event(n, ctx)):
            self._maybe_generic(n, parent, guard, ctx)
        self._scan_all(n.named_children, n, guard, ctx)

    def _maybe_generic(self, n, parent, guard: tuple, ctx: _Ctx) -> None:
        """The whole payload (or event) handed on: state.last = d, {...d},
        [d], new App(d). Call arguments are _call's job."""
        p = parent.type
        if p == "assignment_expression":
            left = parent.child_by_field_name("left")
            if left == n or (left is not None and left.type == "identifier" and _t(left) in ctx.aliases):
                return                                          # a write to it / a new alias
        if p == "arguments" and parent.parent is not None and parent.parent.type == "call_expression":
            return
        if p in ("arguments", "spread_element", "assignment_expression", "pair", "array"):
            self.opaque.append(guard)

    def _switch(self, n, key: str, guard: tuple, ctx: _Ctx) -> None:
        site = self._site(key, guard)
        self._scan(n.child_by_field_name("value"), n, guard, ctx)
        body = n.child_by_field_name("body")
        pending: "list[str]" = []
        for c in (body.named_children if body is not None else []):
            if c.type == "comment":
                continue
            stmts = [s for s in c.children_by_field_name("body") if s.type != "comment"]
            if c.type == "switch_case":
                value = self._literal(c.child_by_field_name("value"), ctx)
                if value is None:
                    site.dynamic = True
                    self._scan_all(stmts, c, guard, ctx)
                    continue
                if not stmts:
                    pending.append(value)        # case 'a': case 'b': ... grouping
                    continue
                labels = pending + [value]
                pending = []
                non_empty = not _empty_body(stmts)
                for v in labels:
                    site.mark(v, non_empty)
                self._scan_all(stmts, c, guard + ((key, frozenset(labels)),), ctx)
            else:   # default
                non_empty = not _empty_body(stmts)
                if non_empty:
                    site.catch_all = True
                for v in pending:
                    site.mark(v, non_empty)
                pending = []
                self._scan_all(stmts, c, guard, ctx)
        for v in pending:                        # trailing labels with no body at all
            site.mark(v, False)

    def _if(self, n, hit: tuple, guard: tuple, ctx: _Ctx) -> None:
        key, values, negated = hit
        cons = n.child_by_field_name("consequence")
        alt = n.child_by_field_name("alternative")
        stmts = _branch_stmts(cons)
        if values is None:
            # The key is tested in a way that names no values (a variable, a
            # prefix, a computed set): any value may take this branch — unless
            # the branch does nothing (`if (!d.type || d.type === 'noop') return;`).
            if alt is not None or not _empty_body(stmts):
                self._site(key, guard).dynamic = True
            self._scan(n.child_by_field_name("condition"), n, guard, ctx)
            self._scan_all([cons, alt], n, guard, ctx)
            return
        site = self._site(key, guard)
        self._scan(n.child_by_field_name("condition"), n, guard, ctx)
        if negated:
            # if (d.type !== 'x') return;  ->  'x' is handled by the rest of the function;
            # a branch that does work for every other value is a catch-all.
            for v in values:
                site.mark(v, True)
            if not _early_exit(stmts):
                site.catch_all = True
            self._scan_all([cons, alt], n, guard, ctx)
            return
        non_empty = not _empty_body(stmts)
        for v in values:
            site.mark(v, non_empty)
        if cons is not None:
            self._scan(cons, n, guard + ((key, frozenset(values)),), ctx)
        if alt is not None:
            inner = [c for c in alt.named_children if c.type != "comment"]
            if inner and inner[0].type != "if_statement":
                rest = inner[0].named_children if inner[0].type == "statement_block" else inner
                if not _empty_body(rest):
                    site.catch_all = True
            self._scan(alt, n, guard, ctx)
        if not site.catch_all and self._falls_to_work(n, key, stmts, guard, ctx):
            site.catch_all = True

    def _dispatches_on(self, st, key: str, ctx: _Ctx) -> bool:
        if st.type == "if_statement":
            hit = self._cond_values(js_ast.unparen(st.child_by_field_name("condition")), ctx)
            return hit is not None and hit[0] == key
        if st.type == "switch_statement":
            return self._key_of(st.child_by_field_name("value"), ctx) == key
        return False

    def _falls_to_work(self, n, key: str, stmts: list, guard: tuple, ctx: _Ctx) -> bool:
        """Do values this if-chain does not name still reach real work in the
        same block? `if (t === 'hide') { ...; return; } show();` handles
        every other value with show(); inside a handled message's branch,
        `if (d.type === 'error') el.className = 'err';` next to the code that
        builds the toast only styles it. Further dispatch on the same key,
        declarations and console calls are not work."""
        parent = n.parent
        if parent is None or parent.type not in ("statement_block", "switch_case", "switch_default", "program"):
            return False                       # an else-if: only the head of a chain counts
        siblings = [c for c in (parent.children_by_field_name("body") if parent.type in ("switch_case",
                    "switch_default") else parent.named_children) if c.type != "comment"]
        if n not in siblings:
            return False
        following = siblings[siblings.index(n) + 1:]
        if _ends_in_exit(stmts):
            candidates = following
        elif guard:
            candidates = [c for c in siblings if c != n]
        else:
            return False
        work = [c for c in candidates if c.type not in ("lexical_declaration", "variable_declaration")
                and not self._dispatches_on(c, key, ctx)]
        return bool(work) and not _empty_body(work)

    def _literal(self, e, ctx: _Ctx) -> Optional[str]:
        """A string literal, or a constant holding one (case OPEN:)."""
        v = js_ast.string_value(e)
        if v is not None or e is None:
            return v
        node, _s = self._value(e, ctx.script)
        return js_ast.string_value(node) if node is not None and node != js_ast.unparen(e) else None

    def _handler_map(self, n, key: str, guard: tuple, ctx: _Ctx) -> None:
        """handlers[data.action](...) over an object literal; this[data.type]() is dynamic."""
        site = self._site(key, guard)
        table = self._object_literal(js_ast.unparen(n.child_by_field_name("object")), ctx)
        if table is None:
            site.dynamic = True
            return
        for k, fnode in table:
            non_empty = True
            body = fnode.child_by_field_name("body") if fnode is not None else None
            if body is not None and body.type == "statement_block":
                non_empty = not _empty_body(body.named_children)
            site.mark(k, non_empty)

    def _members(self, obj, script) -> "Optional[list]":
        """[(key, function node or None)] an object literal defines; None when
        a key is computed or spread in."""
        out = []
        for p in obj.named_children:
            if p.type == "comment":
                continue
            if p.type == "pair":
                k = p.child_by_field_name("key")
                key = _t(k) if k.type == "property_identifier" else js_ast.string_value(k)
                if key is None:
                    return None
                v = p.child_by_field_name("value")
                fn = self._resolve_fn(v, script) if v is not None else None
                out.append((key, fn[0] if fn else None))
            elif p.type == "method_definition":
                name = p.child_by_field_name("name")
                if name is None or name.type == "computed_property_name":
                    return None
                out.append((_t(name), p))
            elif p.type == "shorthand_property_identifier":
                fn = self._resolve_fn(p, script)
                out.append((_t(p), fn[0] if fn else None))
            else:
                return None       # spread_element: keys from elsewhere
        return out

    def _object_literal(self, obj, ctx: _Ctx) -> "Optional[list]":
        """[(key, function node)] of a handler map: an object literal, or a
        variable bound to one together with every handlers.k = fn /
        handlers['k'] = fn / Object.assign(handlers, {...}) on the page.
        None (dynamic) when keys are added under computed names, the object
        is handed to other code, reassigned, or anything is spread in."""
        if obj is None:
            return None
        if obj.type == "object":
            return self._members(obj, ctx.script)
        if obj.type != "identifier":
            return None
        b = self._binding(obj, ctx.script)
        if b is None or b[0] != "value":
            return None
        value, vscript = js_ast.unparen(b[1]), b[2]
        if value is None or value.type != "object":
            return None
        out = self._members(value, vscript)
        if out is None:
            return None
        name = _t(obj)
        decl = (vscript.index.lookup(name, value) or (None, [None]))[1][0]
        for s in self.scripts:
            for ref in s.index.by_type.get("identifier", ()):
                if _t(ref) != name or ref == obj:
                    continue
                hit = s.index.lookup(name, ref)
                if hit is not None and (len(hit[1]) != 1 or hit[1][0] != decl):
                    continue                    # another variable of the same name
                if hit is None and (s.module or decl is None or decl[0] is not None):
                    continue
                parent = s.index.parent.get(ref)
                if parent is None:
                    continue
                if parent.type == "variable_declarator":
                    if parent.child_by_field_name("name") == ref:
                        continue                # the declaration itself
                    return None                 # const h = handlers: an alias that may add keys
                if parent.type == "member_expression" and parent.child_by_field_name("object") == ref:
                    grand = s.index.parent.get(parent)
                    if grand is not None and grand.type == "assignment_expression" and \
                            grand.child_by_field_name("left") == parent:
                        fn = self._resolve_fn(grand.child_by_field_name("right"), s)
                        out.append((_t(parent.child_by_field_name("property")), fn[0] if fn else None))
                    continue                    # handlers.open(...) / handlers.x reads
                if parent.type == "subscript_expression" and parent.child_by_field_name("object") == ref:
                    grand = s.index.parent.get(parent)
                    if grand is not None and grand.type == "assignment_expression" and \
                            grand.child_by_field_name("left") == parent:
                        k = js_ast.string_value(parent.child_by_field_name("index"))
                        if k is None:
                            return None         # handlers[name] = fn
                        fn = self._resolve_fn(grand.child_by_field_name("right"), s)
                        out.append((k, fn[0] if fn else None))
                    continue                    # handlers[d.action] reads
                if parent.type == "arguments":
                    call = parent.parent
                    args = js_ast.arguments(call) if call is not None else []
                    cname = _t(call.child_by_field_name("function")) if call is not None else ""
                    if cname in _READ_ONLY_CALLS or cname.startswith("console."):
                        continue                # Object.keys(handlers) ...
                    if cname == "Object.assign" and args and args[0] == ref:
                        for src in args[1:]:
                            src = js_ast.unparen(src)
                            more = self._members(src, s) if src is not None and src.type == "object" else None
                            if more is None:
                                return None
                            out += more
                        continue
                    return None                 # handed to code that may add handlers
                if parent.type in ("binary_expression", "unary_expression", "parenthesized_expression",
                                   "if_statement", "ternary_expression"):
                    continue
                return None                     # aliased, spread, returned, reassigned ...
            for ref in s.index.by_type.get("shorthand_property_identifier", ()):
                if _t(ref) == name:
                    return None                 # { handlers } handed on
        return out

    def _call(self, n, guard: tuple, ctx: _Ctx) -> None:
        """Delegation: handle(e.data) / handle(e) / handle(d.type) is followed
        into handle (two levels); a key, the payload or the event handed to
        code we cannot see is dynamic dispatch / opaque."""
        callee = n.child_by_field_name("function")
        if callee is None or callee.type == "import":
            return
        name = _t(callee)
        quiet = name.startswith("console.") or name in _NOT_DISPATCH_CALLEES
        query = callee.type == "member_expression" and _t(callee.child_by_field_name("property")) in _QUERY_METHODS
        target = self._resolve_fn(callee, ctx.script) if callee.type == "identifier" else None
        follow = target is not None and ctx.depth < 2
        mapped = self._map_lookup(callee, ctx)     # handlers[d.type](d): the map's own handlers
        ps = js_ast.params(target[0]) if follow else []
        for i, a in enumerate(js_ast.arguments(n)):
            key = self._key_of(a, ctx)
            if key in DISPATCH_KEYS:
                if query:
                    if n not in self._consumed:
                        self._site(key, guard).dynamic = True   # tested where we do not read the values
                elif follow and i < len(ps) and ps[i].type == "identifier":
                    self._analyse_key_param(target[0], _t(ps[i]), key, guard, target[1])
                elif not quiet:
                    self._site(key, guard).dynamic = True
                continue
            payload, event = self._is_data(a, ctx), self._is_event(a, ctx)
            if not (payload or event) or quiet:
                continue
            if follow and i < len(ps) and ps[i].type == "identifier":
                if payload:
                    self._analyse(target[0], None, {_t(ps[i])}, False, ctx.depth + 1, guard, target[1])
                else:
                    self._analyse(target[0], ps[i], set(), ctx.jq, ctx.depth + 1, guard, target[1])
                continue
            if follow and event and i < len(ps) and ps[i].type == "object_pattern":
                self._analyse(target[0], ps[i], set(), ctx.jq, ctx.depth + 1, guard, target[1])
                continue
            if mapped:
                continue
            self.opaque.append(guard)     # the payload / event goes whole to code we cannot see

    def _map_lookup(self, callee, ctx: _Ctx) -> bool:
        """Is the callee a handler looked up by the dispatch key
        (handlers[d.type], or a variable holding it, `|| noop` allowed)?
        Those handlers are the dispatch site's branches, not unknown code."""
        c, _s = self._value(callee, ctx.script)
        for _ in range(3):
            c = js_ast.unparen(c)
            if c is not None and c.type == "binary_expression" and \
                    _t(c.child_by_field_name("operator")) in ("||", "??"):
                c = c.child_by_field_name("left")
                continue
            break
        return c is not None and c.type == "subscript_expression" and \
            self._key_of(c.child_by_field_name("index"), ctx) in DISPATCH_KEYS

    def _analyse_key_param(self, fn, param: str, key: str, guard: tuple, script) -> None:
        """handle(data.type) -> switch (type) / if (type === 'x') inside handle."""
        body = fn.child_by_field_name("body")
        if body is None:
            return
        ctx = _Ctx(None, set(), {param: key}, False, 2, script)
        self._scan(body, None, guard, ctx)

    def _membership(self, call, ctx: _Ctx) -> "Optional[tuple]":
        """(key, values or None) for X.includes(key) / X.has(key) / X.indexOf(key)."""
        if call is None or call.type != "call_expression":
            return None
        fn = call.child_by_field_name("function")
        args = js_ast.arguments(call)
        if fn is None or fn.type != "member_expression" or not args or \
                _t(fn.child_by_field_name("property")) not in ("includes", "has", "indexOf", "lastIndexOf"):
            return None
        key = self._key_of(args[0], ctx)
        if key not in DISPATCH_KEYS:
            return None
        self._consumed.add(call)
        arr, _s = self._value(fn.child_by_field_name("object"), ctx.script)
        if arr is not None and arr.type == "new_expression" and _t(arr.child_by_field_name("constructor")) == "Set":
            cargs = js_ast.arguments(arr)
            arr = js_ast.unparen(cargs[0]) if len(cargs) == 1 else None
        if arr is not None and arr.type == "array":
            values = {js_ast.string_value(e) for e in arr.named_children if e.type != "comment"}
            if None not in values:
                return key, values
        return key, None

    def _cond_values(self, cond, ctx: _Ctx) -> "Optional[tuple]":
        """(key, values, negated) for d.type === 'x' [|| d.type === 'y'] / !==,
        `&&` with such a comparison, membership (['x', 'y'].includes(d.type),
        indexOf(...) !== -1, ~indexOf, a Set's has), against a literal or a
        constant. values is None when the key is tested against something we
        cannot enumerate (a variable, a prefix, a transformed key): that site
        is dynamic. typeof and truthiness tests are not dispatch."""
        cond = js_ast.unparen(cond)
        if cond is None:
            return None
        if cond.type == "binary_expression":
            op = _t(cond.child_by_field_name("operator"))
            left = js_ast.unparen(cond.child_by_field_name("left"))
            right = js_ast.unparen(cond.child_by_field_name("right"))
            if op in ("===", "==", "!==", "!="):
                negated = op in ("!==", "!=")
                for a, b in ((left, right), (right, left)):
                    key = self._key_of(a, ctx)
                    if key and b is not None:
                        value = self._literal(b, ctx)
                        if value is not None:
                            return key, {value}, negated
                        if b.type in ("number", "true", "false", "null", "undefined", "unary_expression") or \
                                (b.type == "identifier" and _t(b) == "undefined"):
                            return None                       # d.type == null: not a dispatch on a value
                        return key, None, negated
            if op in ("===", "==", "!==", "!=", ">", ">=", "<", "<="):
                for a, b, flip in ((left, right, False), (right, left, True)):
                    m = self._membership(a, ctx)
                    if m is None or b is None or b.type not in ("number", "unary_expression"):
                        continue
                    num = _t(b).replace(" ", "")
                    o = {">": "<", "<": ">", ">=": "<=", "<=": ">="}.get(op, op) if flip else op
                    present = (o in ("!==", "!=", ">") and num == "-1") or (o == ">=" and num == "0")
                    absent = (o in ("===", "==") and num == "-1") or (o == "<" and num == "0")
                    if present or absent:
                        return m[0], m[1], absent
                    return m[0], None, False
                for a, b in ((left, right), (right, left)):
                    if a is not None and a.type in ("call_expression", "template_string", "binary_expression") \
                            and b is not None and b.type in ("string", "template_string", "identifier"):
                        key = self._key_in(a, ctx)
                        if key:
                            return key, None, False           # d.type.toLowerCase() === 'open'
            if op == "||":
                lv, rv = self._cond_values(left, ctx), self._cond_values(right, ctx)
                if lv and rv and lv[0] == rv[0] and not lv[2] and not rv[2]:
                    return lv[0], (None if lv[1] is None or rv[1] is None else lv[1] | rv[1]), False
                one = lv if lv and not lv[2] else rv if rv and not rv[2] else None
                if one is not None:
                    return one[0], None, False     # d.type === 'open' || force: other values may enter
            if op == "&&":
                lv, rv = self._cond_values(left, ctx), self._cond_values(right, ctx)
                if lv and rv and lv[0] == rv[0] and lv[2] and rv[2]:
                    return lv[0], (None if lv[1] is None or rv[1] is None else lv[1] | rv[1]), True
                for hit in (lv, rv):
                    if hit and not hit[2]:
                        return hit
        if cond.type == "unary_expression":
            op = _t(cond.child_by_field_name("operator"))
            arg = js_ast.unparen(cond.child_by_field_name("argument"))
            if op == "~":
                m = self._membership(arg, ctx)
                if m is not None:
                    return m[0], m[1], False
            if op == "!" and arg is not None and arg.type in ("call_expression", "binary_expression",
                                                              "unary_expression"):
                inner = self._cond_values(arg, ctx)
                if inner is not None:
                    return inner[0], inner[1], not inner[2]
        if cond.type == "call_expression":
            m = self._membership(cond, ctx)
            if m is not None:
                return m[0], m[1], False
            fn = cond.child_by_field_name("function")
            if fn is not None and fn.type == "member_expression" and \
                    _t(fn.child_by_field_name("property")) in _KEY_TEST_METHODS:
                key = self._key_in(cond, ctx)
                if key:
                    self._consumed.add(cond)
                    return key, None, False                   # d.type.startsWith('hud_'), /^x/.test(d.type)
        return None

    # -- posts ----------------------------------------------------------------
    def _own_host_names(self) -> "set[str]":
        """Variables holding this resource's own name (RES = GetParentResourceName())."""
        out = set()
        for s in self.scripts:
            for n in s.index.nodes("variable_declarator", "assignment_expression"):
                left = n.child_by_field_name("name") or n.child_by_field_name("left")
                right = n.child_by_field_name("value") or n.child_by_field_name("right")
                if left is None or right is None or "GetParentResourceName" not in _t(right):
                    continue
                r = js_ast.unparen(right)
                if r.type == "template_string" or (r.type == "binary_expression"
                                                   and _t(r.child_by_field_name("operator")) == "+"):
                    continue            # a whole URL (`https://${GetParentResourceName()}/x`), not the host
                out.add(_t(left))
        return out

    def _host_kind(self, e) -> str:
        e = js_ast.unparen(e)
        if e is not None and ("GetParentResourceName" in _t(e) or _t(e) in self._own_hosts):
            return "own"
        return "unknown"

    def _parts(self, e, script, depth: int) -> list:
        """[('lit', text) | ('expr', node, script)] of a URL expression, with
        identifiers holding a string / template / concatenation spliced in."""
        e = js_ast.unparen(e)
        if e is None:
            return [("expr", None, script)]
        if e.type == "template_string":
            out = []
            for c in e.children:
                if c.type in ("string_fragment", "escape_sequence"):
                    out.append(("lit", _t(c)))
                elif c.type == "template_substitution":
                    inner = c.named_children[0] if c.named_children else None
                    out += self._parts(inner, script, depth + 1) if depth < 4 else [("expr", inner, script)]
            return out
        if e.type == "binary_expression" and _t(e.child_by_field_name("operator")) == "+":
            stack, flat = [e], []
            while stack:
                x = js_ast.unparen(stack.pop())
                if x is not None and x.type == "binary_expression" and _t(x.child_by_field_name("operator")) == "+":
                    stack.extend([x.child_by_field_name("right"), x.child_by_field_name("left")])
                    continue
                flat.append(x)
            out = []
            for x in flat:
                out += self._parts(x, script, depth + 1) if depth < 4 else [("expr", x, script)]
            return out
        value = js_ast.string_value(e)
        if value is not None:
            return [("lit", value)]
        if e.type in ("identifier", "shorthand_property_identifier") and depth < 4 and _t(e) not in self._own_hosts:
            b = self._binding(e, script)                  # const url = `https://...`; also $.ajax({ url })
            if b is not None and b[0] == "value":
                v = js_ast.unparen(b[1])
                if v is not None and (v.type in ("string", "template_string") or (
                        v.type == "binary_expression" and _t(v.child_by_field_name("operator")) == "+")):
                    return self._parts(v, b[2], depth + 1)
        return [("expr", e, script)]

    def _param_of(self, ident, script, fn) -> Optional[int]:
        """The position of `fn`'s parameter that `ident` reads (never
        reassigned), or None."""
        ident = js_ast.unparen(ident)
        if fn is None or ident is None or ident.type != "identifier":
            return None
        b = self._binding(ident, script)
        return b[1][1] if b is not None and b[0] == "param" and b[1][0] == fn else None

    def _url(self, url, fn, script, depth: int = 0):
        """('name', host, name) | ('param', host, index) | ('urlparam', None,
        index) | ('dynamic', host, None) for a NUI callback URL
        http(s)://<host>/<path> in function `fn` (None: the top level); None
        for a literal that is not one; _UNKNOWN when it cannot be read. host
        is 'own', 'unknown' or '@<literal host>'; index is the position of
        fn's parameter the name (or the whole URL) comes from."""
        u = js_ast.unparen(url)
        if u is None:
            return _UNKNOWN
        idx = self._param_of(u, script, fn)
        if idx is not None:
            return "urlparam", None, idx
        if u.type == "call_expression" and depth < 2:
            built = self._built_url(u, script, depth)     # nuiUrl('close')
            if built is not None:
                return built
        parts = self._parts(u, script, 0)
        text, host, state, tail = "", None, "scheme", []
        for part in parts:
            kind, val = part[0], part[1]
            if state == "scheme":
                if kind == "lit":
                    text += val
                    m = None
                    for scheme in ("https://", "http://"):
                        if text.startswith(scheme) and "/" in text[len(scheme):]:
                            m = scheme
                    if m is not None:
                        literal_host, path = text[len(m):].split("/", 1)
                        host = "@" + literal_host
                        tail.append(("lit", path))
                        state = "path"
                    elif not ("https://".startswith(text) or "http://".startswith(text)
                              or text.startswith(("https://", "http://"))):
                        return None          # './config.json', 'data/x.json': not a callback
                elif text in ("https://", "http://"):
                    host = self._host_kind(val)
                    state = "host"
                else:
                    return _UNKNOWN
            elif state == "host":
                if kind != "lit" or not val.startswith("/"):
                    return _UNKNOWN if kind != "lit" else None
                tail.append(("lit", val[1:]))
                state = "path"
            else:
                tail.append(part)
        if state != "path":
            return _UNKNOWN if text and text.startswith(("https://", "http://")) or not text else None
        tail = [p for p in tail if not (p[0] == "lit" and p[1] == "")]
        if len(tail) == 1 and tail[0][0] == "lit":
            name = tail[0][1].split("?")[0]
            return ("name", host, name) if name and "/" not in name else None
        if len(tail) == 1 and tail[0][0] == "expr":
            idx = self._param_of(tail[0][1], tail[0][2], fn)
            if idx is not None:
                return "param", host, idx
        return "dynamic", host, None

    def _built_url(self, call, script, depth: int):
        """fetch(nuiUrl('close')): a call to a function that returns a URL
        built from its parameter."""
        hit = self._resolve_fn(call.child_by_field_name("function"), script) \
            if (call.child_by_field_name("function") or call).type == "identifier" else None
        if hit is None:
            return None
        fn, fscript = hit
        body = fn.child_by_field_name("body")
        if body is None:
            return None
        if body.type == "statement_block":
            rets = [r for r in fscript.index.nodes("return_statement") if fscript.index.function_of.get(r) == fn]
            if len(rets) != 1 or not rets[0].named_children:
                return _UNKNOWN
            expr = rets[0].named_children[0]
        else:
            expr = body
        inner = self._url(expr, fn, fscript, depth + 1)
        if inner is None or inner is _UNKNOWN:
            return inner
        kind, host, value = inner
        if kind == "name":
            return inner
        if kind == "param":
            arg, _ascript = self._call_arg(call, fn, fscript, value)
            lit = js_ast.string_value(arg) if arg is not None else None
            if lit is not None:
                name = lit.split("?")[0]
                return ("name", host, name) if name and "/" not in name and ":" not in name else None
            return "dynamic", host, None
        return "dynamic", host, None

    @staticmethod
    def _post_url(call):
        """The URL argument of a fetch / $.post / $.get / axios / $.ajax({url})
        call or an XMLHttpRequest's open(method, url)."""
        fn = call.child_by_field_name("function")
        if fn is None:
            return None
        args = js_ast.arguments(call)
        name = _t(fn)
        if name in _POST_FUNCS and args:
            return args[0]
        if name in _AJAX_FUNCS and args:
            if args[0].type != "object":
                return args[0]                  # $.ajax(url, settings)
            for p in args[0].named_children:
                if p.type == "pair" and (js_ast.string_value(p.child_by_field_name("key"))
                                         or _t(p.child_by_field_name("key"))) == "url":
                    return p.child_by_field_name("value")
                if p.type == "shorthand_property_identifier" and _t(p) == "url":
                    return p                    # $.ajax({ url, ... })
            return _UNKNOWN                     # the URL comes from $.ajaxSetup / a spread: unknown
        if fn.type == "member_expression" and _t(fn.child_by_field_name("property")) == "open" and len(args) >= 2 \
                and (js_ast.string_value(args[0]) or "").lower() in _HTTP_METHODS:
            return args[1]
        return None

    @staticmethod
    def _call_arg(call, fn, fscript, idx: int) -> "tuple":
        """(expression, its script) a call passes for parameter `idx` of `fn`:
        the argument, or the parameter's default when the call passes fewer
        (`closeUi(name = 'close')` called as closeUi()); (None, None) when it
        cannot be told (a spread argument, no default)."""
        args = js_ast.arguments(call)
        if any(a.type == "spread_element" for a in args[:idx + 1]):
            return None, None
        if idx < len(args):
            return args[idx], None
        ps = js_ast.params(fn)
        if idx < len(ps) and ps[idx].type == "assignment_pattern":
            return ps[idx].child_by_field_name("right"), fscript
        return None, None

    def _member_fn(self, callee, script):
        """The function `obj.name` denotes: its node; False when obj is
        known and holds no page function of that name (a built-in object, an
        object literal whose `name` is another function); None when unknown."""
        obj = js_ast.unparen(callee.child_by_field_name("object"))
        prop = _t(callee.child_by_field_name("property"))
        if obj is None:
            return None
        if self._is_global_object(obj, script):
            hit = self._global_fn.get(prop)                     # window.post(...)
            return hit[0] if hit else None
        if obj.type != "identifier":
            return None
        here = script.index.lookup(_t(obj), obj)
        if here is not None and len(here[1]) == 1 and here[1][0][1] == "import":
            if js_ast.import_original(here[1][0][2], _t(obj)) == "*":
                hit = self._module_fn.get(prop)                 # import * as nui; nui.post(...)
                return hit[0] if hit else None
            return None
        v, vs = self._value(obj, script)
        if v is None:
            return None
        if v.type == "new_expression":
            ctor = js_ast.unparen(v.child_by_field_name("constructor"))
            if ctor is not None and ctor.type == "identifier" and _t(ctor) in js_scope.BROWSER_GLOBALS \
                    and vs.index.lookup(_t(ctor), ctor) is None and _t(ctor) not in self._global_fn:
                return False                                    # new XMLHttpRequest().send(...)
            return None
        if v.type == "object":
            key = (vs.name, v.start_byte)
            if key not in self._members_cache:
                self._members_cache[key] = self._object_literal(obj, _Ctx(None, set(), {}, False, 0, script))
            members = self._members_cache[key]
            if members is None:
                return None
            hits = [f for k, f in members if k == prop]
            if not hits:
                return False                                    # ws = { send() {} }: no such helper
            return hits[0] if len(hits) == 1 and hits[0] is not None else None
        return None

    def _helper_targets(self, call, script, helpers: dict, names: dict) -> list:
        """[(helper, exact)] a call may run. exact: the callee resolves to
        the helper (lexically, through an import or a known object); a call
        matched by name alone (`this.post(...)`, an unknown receiver) is not
        exact — it can quiet the focus check, never feed the callback check."""
        callee = js_ast.unparen(call.child_by_field_name("function"))
        if callee is None:
            return []
        if callee.type == "identifier":
            name = _t(callee)
            cands = names.get(name, [])
            if not cands:                           # import { post as send }: the original name
                here = script.index.lookup(name, callee)
                if here is None or not any(d[1] == "import" for d in here[1]):
                    return []
                cands = [h for d in here[1] if d[1] == "import"
                         for h in names.get(js_ast.import_original(d[2], name), [])]
            hit = self._resolve_fn(callee, script)
            if hit is not None:
                return [(h, True) for h in helpers.get(hit[0], ())]
            return [(h, False) for h in cands]
        if callee.type == "member_expression":
            cands = names.get(_t(callee.child_by_field_name("property")), [])
            if not cands:
                return []
            target = self._member_fn(callee, script)
            if target is False:
                return []
            if target is not None:
                return [(h, True) for h in helpers.get(target, ())]
            return [(h, False) for h in cands]
        return []

    def _add_helper(self, helpers: dict, fn, script, idx: int, host, mode: str, exact: bool) -> bool:
        """fn posts its parameter idx (a callback name, or the whole URL):
        its call sites are posts. A function with no name to call it by (a
        callback, an IIFE) or exported as default has callers we cannot see."""
        if fn is None or js_ast.function_name(fn) is None or js_ast.is_default_export(fn):
            self.dynamic_posts = True
            return False
        entries = helpers.setdefault(fn, [])
        if any(h.idx == idx and h.mode == mode and h.host == host for h in entries):
            return False
        entries.append(_Helper(fn, script, idx, host, mode, exact))
        return True

    def _helper_call(self, call, script, h: "_Helper", exact: bool, helpers: dict) -> bool:
        """Record what one call of helper h posts; True when it makes the
        calling function a helper itself."""
        exact = exact and h.exact
        arg, ascript = self._call_arg(call, h.fn, h.script, h.idx)
        if arg is None:
            self.dynamic_posts = True
            return False
        ascript = ascript or script
        fn = script.index.function_of.get(call)
        if h.mode == "url":
            hit = self._url(arg, fn if ascript is script else None, ascript)
            if hit is None:
                return False
            if hit is _UNKNOWN:
                self.dynamic_posts = True
                return False
            kind, host, value = hit
            if kind == "name":
                self._record(host, value, script.file, script.line(call), exact)
                return False
            if kind in ("param", "urlparam"):
                return self._add_helper(helpers, fn, script, value, host, "name" if kind == "param" else "url", exact)
            self.dynamic_posts = True
            return False
        literal = js_ast.string_value(arg)
        if literal is not None:
            name = literal.split("?")[0]
            if name and "/" not in name and ":" not in name:
                self._record(h.host, name, script.file, script.line(call), exact)
            return False
        idx = self._param_of(arg, script, fn) if ascript is script else None
        if idx is not None:
            return self._add_helper(helpers, fn, script, idx, h.host, "name", exact)
        self.dynamic_posts = True
        return False

    def _record(self, host: str, name: str, file: str, line: int, exact: bool = True) -> None:
        if not exact:
            self.posts_unknown.add(name)     # may be a post: quiets the focus check only
        elif host == "own":
            self.posts.setdefault(name, (file, line))
        elif host.startswith("@"):
            self.posts_literal.setdefault(name, (file, line, host[1:]))
        else:
            self.posts_unknown.add(name)

    def _find_posts(self) -> None:
        # helper function node -> [_Helper]: post(name, ...) helpers build the
        # URL from a parameter; postUrl(url, ...) helpers take the whole URL.
        helpers: "dict[object, list]" = {}
        calls = [(s, n) for s in self.scripts for n in s.index.nodes("call_expression")]
        post_sites = set()
        for s, c in calls:                              # direct posts, and helpers that post a parameter
            url = self._post_url(c)
            if url is None:
                continue
            post_sites.add(c)
            if url is _UNKNOWN:
                self.dynamic_posts = True
                continue
            fn = s.index.function_of.get(c)
            hit = self._url(url, fn, s)
            if hit is None:
                continue                                # a literal URL that is no NUI callback
            if hit is _UNKNOWN:
                self.dynamic_posts = True
                continue
            kind, host, value = hit
            if kind == "name":
                self._record(host, value, s.file, s.line(c))
            elif kind in ("param", "urlparam"):
                self._add_helper(helpers, fn, s, value, host, "name" if kind == "param" else "url", True)
            else:
                self.dynamic_posts = True
        done: set = set()
        changed = True
        while changed:                                  # helper call sites, helpers of helpers
            changed = False
            names = self._helper_names(helpers)
            for s, c in calls:
                if c in post_sites:
                    continue
                for h, exact in self._helper_targets(c, s, helpers, names):
                    if (c, id(h)) in done:
                        continue
                    done.add((c, id(h)))
                    changed |= self._helper_call(c, s, h, exact, helpers)
        self.helper_names = {js_ast.function_name(fn) for fn in helpers}
        self._helper_refs(helpers)
        self._markup_posts(helpers)

    @staticmethod
    def _helper_names(helpers: dict) -> "dict[str, list]":
        names: "dict[str, list]" = {}
        for fn, entries in helpers.items():
            names.setdefault(js_ast.function_name(fn), []).extend(entries)
        return names

    _BINDING_PARENTS = {"function_declaration", "generator_function_declaration", "function_expression",
                        "generator_function", "class_declaration", "variable_declarator", "import_specifier",
                        "import_clause", "namespace_import", "formal_parameters", "assignment_pattern",
                        "rest_pattern", "array_pattern", "catch_clause", "for_in_statement"}

    def _helper_refs(self, helpers: dict) -> None:
        """A helper used other than by calling it — handed on as a value
        (setTimeout(post, 0, 'close'), ['close'].forEach(post),
        post.bind(null, 'close'), const send = post, window.nuiPost = post),
        reassigned, or exported under another name — is called in ways we
        cannot read: every callback may be posted."""
        if not helpers:
            return
        names: "dict[str, set]" = {}
        for fn, entries in helpers.items():
            names.setdefault(js_ast.function_name(fn), set()).add(fn)
            holder = self._holder_variable(fn)      # const api = { post(n) {...} }
            if holder is not None and self._object_literal(
                    holder, _Ctx(None, set(), {}, False, 0, entries[0].script)) is None:
                self.dynamic_posts = True           # api handed on / destructured / spread: callers unknown
                return
        for s in self.scripts:                          # import { post as send }: `send` is the helper too
            for spec in s.index.nodes("import_specifier"):
                name, alias = spec.child_by_field_name("name"), spec.child_by_field_name("alias")
                if name is not None and alias is not None and _t(name) in names:
                    names.setdefault(_t(alias), set()).update(names[_t(name)])
        for s in self.scripts:
            idx = s.index
            for ref in idx.nodes("identifier", "shorthand_property_identifier"):
                fns = names.get(_t(ref))
                if not fns:
                    continue
                parent = idx.parent.get(ref)
                if ref.type == "identifier" and parent is not None and parent.type in self._BINDING_PARENTS:
                    field = next((f for f in ("name", "left", "parameter", "alias", "value")
                                  if parent.child_by_field_name(f) == ref), None)
                    if parent.type in ("variable_declarator", "assignment_pattern") and field not in ("name", "left"):
                        pass                            # const send = post / (n = post): a value
                    elif parent.type == "for_in_statement" and field != "left":
                        pass
                    else:
                        continue                        # a declaration of the name, not a use
                if not self._called_only(ref, s) and self._may_denote(ref, s, fns):
                    self.dynamic_posts = True
                    return
            for m in idx.nodes("member_expression"):
                fns = names.get(_t(m.child_by_field_name("property")))
                if not fns:
                    continue
                parent = idx.parent.get(m)
                if parent is not None and parent.type == "assignment_expression" and \
                        parent.child_by_field_name("left") == m:
                    continue                            # api.post = function (n) {...}: the definition
                if self._called_only(m, s):
                    continue
                target = self._member_fn(m, s)
                if target is not False and (target is None or target in fns):
                    self.dynamic_posts = True       # const p = api.post / setTimeout(api.post, ...)
                    return

    @staticmethod
    def _holder_variable(fn):
        """The variable name node of `const api = { post(n) {...} }` /
        `{ post: function (n) {...} }` for a helper defined in an object
        literal bound to a variable; None otherwise."""
        obj = fn.parent if fn.type == "method_definition" else \
            fn.parent.parent if fn.parent is not None and fn.parent.type == "pair" else None
        if obj is None or obj.type != "object":
            return None
        p = obj.parent
        while p is not None and p.type == "parenthesized_expression":
            p = p.parent
        if p is not None and p.type == "variable_declarator":
            name = p.child_by_field_name("name")
            return name if name is not None and name.type == "identifier" else None
        return None

    def _may_denote(self, ref, script, fns: set) -> bool:
        """Can identifier `ref` denote one of the helper functions `fns`?"""
        name = _t(ref)
        here = script.index.lookup(name, ref)
        if here is None:
            hit = self._resolve_fn(ref, script)
            return hit is None or hit[0] in fns         # a global: the one of that name, or unknown
        for _scope, kind, node, value in here[1]:
            if kind == "function" and node in fns:
                return True
            if kind == "var" and value is not None and js_ast.unparen(value) in fns:
                return True
            if kind == "import" and self._module_fn.get(js_ast.import_original(node, name), (None,))[0] in fns:
                return True
        return False

    def _called_only(self, ref, script) -> bool:
        """Is this use of a function only a call of it (or a test of it)?"""
        node, p = ref, script.index.parent.get(ref)
        while p is not None and p.type == "parenthesized_expression":
            node, p = p, script.index.parent.get(p)
        if p is None:
            return True
        t = p.type
        if t == "call_expression":
            return p.child_by_field_name("function") == node
        if t == "unary_expression":
            return _t(p.child_by_field_name("operator")) in ("typeof", "!", "void")
        if t == "binary_expression":
            return _t(p.child_by_field_name("operator")) in ("===", "!==", "==", "!=")
        if t in ("if_statement", "while_statement", "do_statement", "expression_statement"):
            return True
        if t == "ternary_expression":
            return p.child_by_field_name("condition") == node
        if t == "export_specifier":                     # export { post } — importers resolve it by name
            alias = p.child_by_field_name("alias")
            return alias is None or _t(alias) == _t(ref)
        return False

    def _markup_posts(self, helpers: dict) -> None:
        """Handler attributes inside JS strings (innerHTML = '<button
        onclick="post(\\'close\\')">'): they run at global scope, so
        `post('close')` is the global function of that name — exact when it
        is a helper, matched by name alone when the global is unknown. Any
        other post from there cannot be read."""
        names = self._helper_names(helpers)
        for s in self.scripts:
            if s.attribute:
                continue
            for n in s.index.nodes("string", "template_string"):
                text = _cooked(n)
                if not js_ast.HANDLER_IN_STRING_RE.search(text):
                    continue
                for m in re.finditer(r"([A-Za-z_$][\w$.]*)\s*\(", text):
                    path = m.group(1).split(".")
                    callee = path[-1]
                    cands = names.get(callee, [])
                    if callee in ("fetch", "post", "ajax", "sendBeacon", "open") and not cands:
                        self.dynamic_posts = True
                        continue
                    if not cands:
                        continue
                    entries, exact = cands, False
                    if len(path) == 1 or (len(path) == 2 and path[0] in ("window", "self", "globalThis")):
                        g = self._global_fn.get(callee)
                        if g is not None:
                            entries, exact = helpers.get(g[0], []), True
                            if not entries:
                                continue                # the global of that name is not a helper
                    arg = re.match(r"\s*([\"'])([^\"'\0]*)\1", text[m.end():])
                    for h in entries:
                        if h.mode == "name" and h.idx == 0 and arg is not None:
                            name = arg.group(2).split("?")[0]
                            if name and "/" not in name and ":" not in name:
                                self._record(h.host, name, s.file, s.line(n), exact and h.exact)
                                continue
                        self.dynamic_posts = True


class _Helper:
    """A function that posts its parameter `idx`: a callback name (mode
    'name', under `host`) or a whole URL (mode 'url')."""
    __slots__ = ("fn", "script", "idx", "host", "mode", "exact")

    def __init__(self, fn, script, idx: int, host, mode: str, exact: bool):
        self.fn, self.script, self.idx, self.host, self.mode, self.exact = fn, script, idx, host, mode, exact


# ─── the checks ──────────────────────────────────────────────────────────────

def _satisfies(guard: tuple, fields: "dict[str, set[str]]", dynamic: "set[str]") -> "Optional[bool]":
    """Does a message reach a site with this guard path? True / False, or None
    when a guard key's value is computed in Lua (cannot tell)."""
    maybe = False
    for key, values in guard:
        sent = fields.get(key)
        if sent:
            if not (sent & values):
                return False
        elif key in dynamic:
            maybe = True
        else:
            return False
    return None if maybe else True


def _check_messages(lua: LuaSide, js: JsSide, result: Result) -> None:
    jkeys = {s.key for s in js.sites}
    if not jkeys or () in js.opaque:
        return
    reported: "set[tuple]" = set()
    for m in lua.messages:
        sent = m.dispatch()
        if not sent:
            continue
        if not (set(sent) & jkeys):
            # Lua dispatches on keys the page never dispatches on nor reads.
            if not (set(sent) & js.keys_read) and not (m.dynamic & jkeys):
                k = sorted(sent)[0]
                if ("mismatch", k) not in reported:
                    reported.add(("mismatch", k))
                    result.findings.append((
                        MESSAGE_RULE, m.file, m.line,
                        f"SendNUIMessage uses `{k} = '{sorted(sent[k])[0]}'` but the page dispatches on "
                        f"data.{sorted(jkeys)[0]} and never reads data.{k}.", "high"))
            continue
        problems: list = []
        handled_keys: "set[str]" = set()    # top-level keys whose every sent value has a real branch
        for key, values in sorted(sent.items()):
            reach = [(s, _satisfies(s.guard, m.fields, m.dynamic)) for s in js.sites if s.key == key]
            applicable = [s for s, ok in reach if ok is not False]
            if not applicable or any(ok is None for _s, ok in reach):
                continue
            if any(s.dynamic or s.catch_all for s in applicable):
                continue
            if any(_satisfies(g, m.fields, m.dynamic) is not False and key not in {gk for gk, _ in g}
                   for g in js.opaque):
                continue   # the payload goes whole to code we cannot see in this context
            nested = all(s.guard for s in applicable)
            missing = []
            for v in sorted(values):
                flags = [f for s in applicable for f in s.values.get(v, [])]
                if not (flags and any(flags)):
                    missing.append((key, v, bool(flags), nested))
            if not missing and not nested:
                handled_keys.add(key)
            problems += missing
        for key, v, empty, nested in problems:
            if not nested and handled_keys - {key}:
                continue   # another top-level dispatch key already handles this message
            if (key, v) in reported:
                continue
            reported.add((key, v))
            if empty:
                msg = (f"SendNUIMessage sends {key} '{v}', but the page's handler for it is empty "
                       f"(e.g. `case '{v}': break;`) — the message does nothing.")
                sev = "medium" if nested else "high"
            else:
                msg = f"SendNUIMessage sends {key} '{v}', but the page's message listener has no branch for it"
                if nested:
                    msg += " (in the nested dispatch that handles this message)."
                    sev = "medium"
                elif m.with_focus:
                    msg += " — and this path takes NUI focus, so the player gets a cursor and no panel."
                    sev = "high"
                else:
                    msg += "."
                    sev = "medium"
            result.findings.append((MESSAGE_RULE, m.file, m.line, msg, sev))


def _check_callbacks(lua: LuaSide, js: JsSide, own_names: "set[str]", result: Result,
                     js_callbacks: "set[str]" = frozenset()) -> None:
    if lua.dynamic_callbacks:
        return
    registered = set(lua.callbacks) | set(js_callbacks)
    posts = dict(js.posts)
    for name, (file, line, host) in js.posts_literal.items():
        if host in own_names:
            posts.setdefault(name, (file, line))
    for name, (file, line) in sorted(posts.items()):
        if name in registered:
            continue
        near = next((c for c in sorted(registered) if c.lower() == name.lower()), None)
        result.findings.append((
            CALLBACK_RULE, file, line,
            f"The page posts to the NUI callback '{name}' but no client script registers "
            f"RegisterNUICallback('{name}', ...)"
            + (f" (there is '{near}' — names are case-sensitive)" if near else "") + ".", "high"))


def _check_focus(lua: LuaSide, posted: "Optional[set[str]]", result: Result) -> None:
    """posted: callback names the page posts to; None when any may be."""
    if not lua.focus_on:
        return
    roots = list(lua.roots) + lua.thread_loops()
    for name, (_file, _line, handler) in lua.callbacks.items():
        if handler is not None and (posted is None or name in posted):
            roots.append((f"NUI callback '{name}'", handler))
    if lua.reaches_release(roots) is not False:
        return
    f, call = lua.focus_on[0]
    where = []
    stranded = [name for name, (_f, _l, h) in lua.callbacks.items() if lua.releases_in(lua.resolve(h))]
    if stranded:
        listed = ", ".join(repr(p) for p in sorted(posted or ())[:4])
        where.append(f"only in RegisterNUICallback('{stranded[0]}'), which the page never posts to"
                     + (f" (it posts {listed})" if listed else ""))
    if any(lua.releases_in(lua.resolve(h)) for h in lua.stop_handlers) or \
            any(lua.releases_in(lua.resolve(t)) for t in lua.thread_fns):
        where.append("on resource stop / at startup")
    detail = ("; ".join(where) if where else
              "no SetNuiFocus(false, false) anywhere" if not lua.release_ids else
              "only in code no close path reaches")
    result.findings.append((
        FOCUS_RULE, f.name, call.line,
        f"SetNuiFocus(true, ...) takes the cursor/keyboard, but no close path releases it ({detail}) "
        "— the player is stuck with a cursor and must quit the game.", "high"))


def _no_listener(lua: LuaSide, pages: "js_ast.Pages", result: Result, wrong: "list[tuple]" = ()) -> None:
    """No window 'message' listener on a page whose every script is read
    (our own, parsed code or a mapped library — none of which listens for
    NUI messages). A listener on document / an element (`wrong`) never fires:
    SendNUIMessage is delivered with postMessage to the page's window."""
    sends = [m for m in lua.messages if m.dispatch()]
    if not sends or lua.unresolved_messages or pages.ui_page is None or pages.orphans:
        return
    if not _scripts_known(pages) or any(s.parse_error for p in pages.pages for s in p.own):
        return
    m = sends[0]
    if wrong:
        file, line, receiver = wrong[0]
        msg = (f"Client Lua sends NUI messages, but the page listens for 'message' on {receiver or 'document'} "
               f"({file} line {line}) — NUI messages are posted to the page's window, so that listener never "
               "fires. Listen on window.")
    else:
        msg = "Client Lua sends NUI messages but no page script listens for window 'message' events."
    result.findings.append((MESSAGE_RULE, m.file, m.line, msg, "high"))


class _ClientJs:
    """Client scripts written for FiveM's JS runtime (client_script 'x.js'):
    NUI callbacks they register (RegisterNuiCallback('x', fn),
    RegisterNuiCallbackType('x') + on('__cfx_nui:x', fn)) and whether they
    call SetNuiFocus — a release there cannot be traced from Lua."""

    _REGISTER = ("RegisterNuiCallback", "RegisterNUICallback", "RegisterNuiCallbackType", "RegisterRawNuiCallback")

    def __init__(self, files: "list[dict]", manifest):
        self.files = [f.get("name") or "" for f in files if (f.get("name") or "").lower().endswith(".js")
                      and manifest is not None and manifest.role_of(f.get("name") or "") in ("client", "shared")]
        self.callbacks: "set[str]" = set()
        self.dynamic = False
        self.focus: Optional[str] = None
        contents = {f.get("name") or "": f.get("content") or "" for f in files}
        for name in self.files:
            src = contents.get(name, "")
            if self.focus is None and re.search(r"\bSetNuiFocus\s*\(", src):
                self.focus = name
            root = js_ast.parse(src) if js_ast.available() else None
            if root is None or root.has_error:
                self.dynamic = True            # callbacks it registers are unknown
                continue
            for c in js_ast.walk(root):
                if c.type != "call_expression":
                    continue
                fn = c.child_by_field_name("function")
                args = js_ast.arguments(c)
                if fn is None or not args:
                    continue
                callee = _t(fn).split(".")[-1]
                value = js_ast.string_value(args[0])
                if callee in self._REGISTER:
                    if value is None:
                        self.dynamic = True
                    else:
                        self.callbacks.add(value)
                elif callee in ("on", "AddEventHandler"):
                    if value is not None and value.startswith("__cfx_nui:"):
                        self.callbacks.add(value[len("__cfx_nui:"):])
                    elif value is None and "__cfx_nui:" in _t(args[0]):
                        self.dynamic = True


def findings(files: "list[dict]", lua_files: list, manifest=None, resource_name: Optional[str] = None,
             pages: "Optional[js_ast.Pages]" = None) -> Result:
    """Rules nui-message-unhandled, nui-callback-missing and nui-focus-trap.
    `lua_files` are security_scan.LuaFile objects (ast, role, name)."""
    result = Result()
    if manifest is None or not manifest.has_ui_page:
        return result
    broken = [f.name for f in lua_files if f.ast is None and f.client_side]
    if broken:
        result.notes.append(f"NUI wiring not checked: {broken[0]} could not be analysed")
        return result
    lua = LuaSide(lua_files)
    client_js = _ClientJs(files, manifest)
    if client_js.dynamic:
        lua.dynamic_callbacks = True
    posted: "Optional[set[str]]" = None
    if js_ast.available():
        pages = pages if pages is not None else js_ast.Pages(files, manifest)
        own = [s for p in pages.pages for s in p.own]
        own = list({id(s): s for s in own}.values())
        handlers = [h for p in pages.pages for h in p.handlers]
        readable = [h for h in handlers if not h.parse_error]
        directives = _Directives(pages)
        if any(s.parse_error for s in own):
            result.notes.append("NUI wiring: a page script does not parse, message and callback checks skipped")
        elif own or readable:
            js = JsSide(own + readable)
            if any("message" in (h.attribute or "").lower() for h in handlers) or directives.listens:
                js.listeners += 1                # <body onmessage=...> / Alpine @message.window=... /
                js.unresolved_listener = True    # x-init="window.addEventListener('message', ...)"
            if directives.calls & (_POST_CALLEES | js.helper_names):
                js.dynamic_posts = True          # x-data="{ close() { fetch(...) } }": a post we do not read
            if len(readable) < len(handlers):
                js.dynamic_posts = True          # an event-handler attribute we cannot parse:
                js.unresolved_listener = True    # what it posts or listens for is unknown
            if js.listeners and not js.unresolved_listener:
                _check_messages(lua, js, result)
            elif not js.listeners and len(readable) == len(handlers):
                _no_listener(lua, pages, result, js.wrong_receivers)
            own_names = {n for n in (getattr(manifest, "name", None), resource_name) if n}
            _check_callbacks(lua, js, own_names, result, client_js.callbacks)
            if not js.dynamic_posts and pages.ui_page is not None and _scripts_known(pages):
                posted = set(js.posts) | set(js.posts_literal) | js.posts_unknown
        elif pages.ui_page is not None and _scripts_known(pages) and not handlers:
            if not directives.calls & _POST_CALLEES:
                posted = set()
            if not directives.listens:
                _no_listener(lua, pages, result)
    if client_js.focus:
        result.notes.append(f"NUI focus not checked: {client_js.focus} (FiveM JS runtime) calls SetNuiFocus")
    else:
        _check_focus(lua, posted, result)
    return result


# Calls that post (fetch, $.post, axios, xhr.open ...), by their last name.
_POST_CALLEES = {"fetch", "post", "get", "getJSON", "ajax", "axios", "sendBeacon", "open"}
# Code that may listen for NUI messages: the 'message' event name, onmessage,
# or addEventListener with an event name that is not a literal.
_LISTENS_RE = re.compile(r"onmessage|['\"`]message\b|addEventListener\s*\(\s*(?!['\"`])")


class _Directives:
    """Framework directive code of the pages (Alpine x-data / x-init, Vue
    v-scope / v-effect / :bindings) — run by the framework, read by no check:
    what it calls and whether it may listen for NUI messages."""

    def __init__(self, pages: "js_ast.Pages"):
        codes = [code for p in pages.pages for _attr, code in p.directives]
        self.listens = any(_LISTENS_RE.search(c) for c in codes)
        self.calls = {m.group(1).split(".")[-1] for c in codes
                      for m in re.finditer(r"([A-Za-z_$][\w$.]*)\s*\(", c)}


def _scripts_known(pages: "js_ast.Pages") -> bool:
    """Every script of every page is our own, readable code or a known
    library, and every JS file of the resource is one of them (or a runtime
    script) — so the callbacks the page posts to are all in view."""
    if pages.orphans:
        return False
    for p in pages.pages:
        if p.missing or p.unknown or any(js_ast.library_globals(u) is None for u in p.external):
            return False
        if any(s.vendored and js_ast.library_globals(s.name) is None for s in p.scripts):
            return False
    return True


def contract(files: "list[dict]", lua_files: list, manifest=None,
             pages: "Optional[js_ast.Pages]" = None) -> Optional[dict]:
    """What the client Lua and the NUI page agree on — the UI Preview's
    redesign keeps it (2026-10-26):

      sent       {key: [values]}: the literal dispatch values every
                 SendNUIMessage sends (type/action/...)
      callbacks  [names] registered with RegisterNUICallback (or the JS
                 runtime's), None when one is computed
      posted     [names] the page posts to, None when the analysis can't
                 see every post
      handled    {key: [values]} the page's message listener has a
                 non-empty branch for, None when it can't be read

    None when the resource has no ui_page. Unreadable parts are None, never
    a guess — a check that meets None stays silent, like the rules above."""
    if manifest is None or not manifest.has_ui_page:
        return None
    lua = LuaSide(lua_files)
    client_js = _ClientJs(files, manifest)
    sent: "dict[str, set[str]]" = {}
    for m in lua.messages:
        for key, values in m.dispatch().items():
            sent.setdefault(key, set()).update(values)
    callbacks = None if (lua.dynamic_callbacks or client_js.dynamic) else set(lua.callbacks) | client_js.callbacks
    posted: "Optional[set[str]]" = None
    handled: "Optional[dict[str, set[str]]]" = None
    if js_ast.available():
        pages = pages if pages is not None else js_ast.Pages(files, manifest)
        own = list({id(s): s for p in pages.pages for s in p.own}.values())
        handlers = [h for p in pages.pages for h in p.handlers]
        readable = [h for h in handlers if not h.parse_error]
        directives = _Directives(pages)
        if (own or readable) and not any(s.parse_error for s in own):
            js = JsSide(own + readable)
            unread = len(readable) < len(handlers) or bool(directives.calls & (_POST_CALLEES | js.helper_names))
            if not unread and not js.dynamic_posts and pages.ui_page is not None and _scripts_known(pages):
                posted = set(js.posts) | set(js.posts_literal) | js.posts_unknown
            listens = js.listeners and not js.unresolved_listener and not directives.listens
            if listens and len(readable) == len(handlers) and not js.opaque \
                    and not any(s.dynamic or s.catch_all for s in js.sites):
                handled = {}
                for s in js.sites:
                    for value, flags in s.values.items():
                        if any(flags):
                            handled.setdefault(s.key, set()).add(value)

    def listed(d):
        return None if d is None else {k: sorted(v) for k, v in sorted(d.items())}

    return {
        "sent": listed(sent),
        "callbacks": None if callbacks is None else sorted(callbacks),
        "posted": None if posted is None else sorted(posted),
        "handled": listed(handled),
    }
