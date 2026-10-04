"""Undeclared identifiers in NUI JavaScript (rule nui-undeclared-identifier).

A classic <script> runs in one global scope shared by every classic script of
its page (files in document order plus inline blocks). A bare identifier that
resolves to no binding in its scope chain, no global declared by the page's
scripts, no implicit sloppy-mode global, no element id (a window named
property) and no browser or FiveM NUI global throws ReferenceError when it is
evaluated: reads always, writes too in strict code. `typeof x` never throws.
The typical generated bug: a function reads a variable that is a local of
another function, and the handler dies half-way (the HUD's fillPauseInfo()
read render()'s `job`).

What counts as declared:
  * scopes: var/function hoisting (Annex B function-in-block hoisting in
    sloppy code), let/const/class per block, parameters with defaults and
    destructuring, catch parameters, for-in/of heads, named function
    expressions, `arguments`, class fields/static blocks, imports;
  * page globals: top-level declarations of every classic script; window.x /
    window['x'] / globalThis.x / self.x assignments (also through an alias:
    `var root = window`, `(function (root) { root.x = 1 })(window)`),
    Object.assign / Object.defineProperty on window — from classic scripts
    and modules alike; this.x = where `this` is (or may be) the window: the
    top level, a sloppy IIFE or plain function, f.call(window), an arrow
    inside one; implicit globals (sloppy writes); element ids (the markup's,
    and those any page script may create: el.id = 'x', setAttribute('id',
    'x'), markup in strings) and the names of form/img/embed/object/iframe
    elements; names feature-tested with typeof anywhere on the page;
  * data/browser_globals.json (tools/dump_browser_globals.js), FiveM's NUI
    globals, and the globals of mapped CDN or vendored libraries.

Skipped, with a note, when the answer would be a guess: a page that loads an
external script we cannot map, a vendored bundle with unknown globals (one that
installs them through a UMD / CommonJS / AMD wrapper, as jQuery 3 does), a local
script that is not in the resource, code the page runs that the scanner cannot
read (a text/babel script, a bare module import, a script created at runtime),
`with` or direct eval, globals written under a computed name (window[k] = ...),
or a script that does not parse or nests too deeply to analyse.

One finding per undeclared name and page, at its first read, listing every
function that reads it: one scoping mistake is one finding, however many
functions repeat it. JS files the manifest runs as client/server scripts (FiveM's
own JS runtime) and JS no page loads are not NUI code and are not checked.

Pure: tree-sitter parses, nothing executes.
"""

from __future__ import annotations

import json
import os
from typing import Optional

import js_ast
from js_ast import text as _text

RULE = "nui-undeclared-identifier"

_DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "browser_globals.json")
with open(_DATA, encoding="utf-8") as _fh:
    BROWSER_GLOBALS = frozenset(json.load(_fh)["names"])

# Injected by FiveM's NUI runtime (not in a stock Chromium).
FIVEM_NUI_GLOBALS = frozenset({"GetParentResourceName", "invokeNative", "nuiHandoverData"})

_SCOPE_DECLS = ("lexical_declaration", "function_declaration", "generator_function_declaration",
                "class_declaration")
_LEAVES = frozenset({"property_identifier", "private_property_identifier", "statement_identifier",
                     "string", "number", "regex", "this", "super", "true", "false", "null",
                     "undefined", "meta_property", "hash_bang_line", "string_fragment"})


# What `this` is in a function scope: the window for certain (the top level of
# a classic script, a sloppy IIFE, f.call(window)), possibly the window (a
# sloppy function called we do not know how), or never the window (methods,
# classes, strict functions, modules).
THIS_WINDOW, THIS_MAYBE, THIS_OTHER = "window", "maybe", "other"


class Scope:
    __slots__ = ("parent", "names", "is_function", "strict", "label", "owner", "this_kind")

    def __init__(self, parent: "Optional[Scope]", is_function: bool, strict: bool, label: str = "",
                 owner: Optional[str] = None, this_kind: str = THIS_OTHER):
        self.parent = parent
        self.is_function = is_function
        self.strict = strict
        self.label = label                 # where a reference is reported ("render()", "<top level>")
        self.owner = owner or label        # whose local a binding is ("an anonymous function (line 7)")
        self.this_kind = this_kind         # function scopes only (see THIS_*)
        self.names: "set[str]" = set()

    def fn_scope(self) -> "Scope":
        s = self
        while not s.is_function:
            s = s.parent
        return s

    def resolves(self, name: str) -> bool:
        s = self
        while s is not None:
            if name in s.names:
                return True
            s = s.parent
        return False


def _has_use_strict(body) -> bool:
    for ch in body.named_children:
        if ch.type == "comment":
            continue
        if ch.type == "expression_statement" and ch.named_children and ch.named_children[0].type == "string":
            if _text(ch.named_children[0])[1:-1] == "use strict":
                return True
            continue
        return False
    return False


def _pattern_names(p) -> "list[str]":
    """Binding names in a declaration or parameter pattern."""
    if p is None:
        return []
    t = p.type
    if t in ("identifier", "shorthand_property_identifier_pattern"):
        return [_text(p)]
    if t in ("assignment_pattern", "object_assignment_pattern"):
        return _pattern_names(p.child_by_field_name("left"))
    if t == "pair_pattern":
        return _pattern_names(p.child_by_field_name("value"))
    if t in ("rest_pattern", "object_pattern", "array_pattern", "formal_parameters"):
        return [n for c in p.named_children for n in _pattern_names(c)]
    return []


def _pattern_defaults(p) -> list:
    """Expressions evaluated inside a pattern (defaults, computed keys): references."""
    out: list = []
    if p is None:
        return out
    if p.type in ("assignment_pattern", "object_assignment_pattern"):
        out.append(p.child_by_field_name("right"))
        out += _pattern_defaults(p.child_by_field_name("left"))
    elif p.type == "pair_pattern":
        key = p.child_by_field_name("key")
        if key is not None and key.type == "computed_property_name":
            out.append(key)
        out += _pattern_defaults(p.child_by_field_name("value"))
    elif p.type in ("object_pattern", "array_pattern", "formal_parameters", "rest_pattern"):
        for c in p.named_children:
            out += _pattern_defaults(c)
    return out


class FileAnalysis:
    """Scopes and identifier references of one script."""

    def __init__(self, script: "js_ast.Script"):
        self.script = script
        self.module = script.module
        self.dynamic = False                     # with / direct eval: scopes cannot be known
        self.dynamic_globals = False             # window[k] = / Object.assign(window, x): unknown globals
        self.too_deep = False                    # nests deeper than the walk can follow
        self.refs: "list[tuple]" = []            # (name, scope, node, is_write, label)
        self.global_decls: "set[str]" = set()    # top-level var/function/let/const/class (classic)
        self.window_props: "set[str]" = set()    # window.x = / window['x'] = / Object.assign(window, {x})
        self._window_names: "set[str]" = {"window", "globalThis", "self"}   # plus aliases of window
        self.typeof_names: "set[str]" = set()    # names feature-tested with typeof
        self.locals: "dict[str, tuple[str, int]]" = {}   # name -> first (function label, line) declaring it
        self.parse_error = script.parse_error
        if self.parse_error:
            return
        root = script.root
        try:
            top = Scope(None, True, script.module or _has_use_strict(root), "<top level>",
                        this_kind=THIS_OTHER if script.module else THIS_WINDOW)
            self._declare_hoisted(root, top)
            self._visit_children(root, top, top.label)
        except RecursionError:
            self.parse_error = True
            self.too_deep = True
            return
        if not script.module:
            self.global_decls = set(top.names)

    # declarations -----------------------------------------------------------
    def _bind(self, scope: Scope, names, node) -> None:
        for name in names:
            scope.names.add(name)
            if scope.parent is not None or scope.label != "<top level>":
                self.locals.setdefault(name, (scope.fn_scope().owner, self.script.line(node)))

    def _declare_hoisted(self, body, scope: Scope) -> None:
        for st in body.named_children:
            self._declare_stmt(st, scope)

    def _declare_stmt(self, st, scope: Scope) -> None:
        t = st.type
        if t == "export_statement":
            decl = st.child_by_field_name("declaration")
            if decl is not None:
                self._declare_stmt(decl, scope)
            return
        if t == "variable_declaration":
            for d in st.named_children:
                if d.type == "variable_declarator":
                    self._bind(scope.fn_scope(), _pattern_names(d.child_by_field_name("name")), d)
        elif t == "lexical_declaration":
            for d in st.named_children:
                if d.type == "variable_declarator":
                    self._bind(scope, _pattern_names(d.child_by_field_name("name")), d)
        elif t in ("function_declaration", "generator_function_declaration"):
            n = st.child_by_field_name("name")
            if n is not None:
                self._bind(scope, [_text(n)], st)
                if not scope.fn_scope().strict and scope is not scope.fn_scope():
                    scope.fn_scope().names.add(_text(n))   # Annex B
        elif t == "class_declaration":
            n = st.child_by_field_name("name")
            if n is not None:
                self._bind(scope, [_text(n)], st)
        elif t == "import_statement":
            for n in st.named_children:
                if n.type != "import_clause":
                    continue
                for c in n.named_children:
                    if c.type == "identifier":
                        scope.names.add(_text(c))
                    elif c.type == "namespace_import":
                        scope.names.update(_text(x) for x in c.named_children if x.type == "identifier")
                    elif c.type == "named_imports":
                        for spec in c.named_children:
                            alias = spec.child_by_field_name("alias") or spec.child_by_field_name("name")
                            if alias is not None:
                                scope.names.add(_text(alias))
        # var declarations nested in blocks / loops / ifs hoist to the function scope
        if t not in js_ast.FUNCTION_TYPES and t not in ("class_declaration", "class"):
            for c in st.named_children:
                if c.type == "variable_declaration":
                    self._declare_stmt(c, scope)        # binds in the function scope, also from a bare block
                elif c.type == "statement_block" or c.type.endswith("_statement") or c.type in (
                        "else_clause", "switch_body", "switch_case", "switch_default", "catch_clause",
                        "finally_clause"):
                    self._hoist_vars(c, scope.fn_scope())

    def _hoist_vars(self, node, fscope: Scope) -> None:
        stack = [node]
        while stack:
            n = stack.pop()
            if n.type in js_ast.FUNCTION_TYPES or n.type in ("class_declaration", "class"):
                continue
            if n.type == "variable_declaration":
                for d in n.named_children:
                    if d.type == "variable_declarator":
                        self._bind(fscope, _pattern_names(d.child_by_field_name("name")), d)
            stack.extend(n.named_children)

    # references -------------------------------------------------------------
    def _ref(self, node, scope: Scope, write: bool, label: str) -> None:
        self.refs.append((_text(node), scope, node, write, label))

    def _visit_children(self, node, scope: Scope, label: str) -> None:
        for c in node.named_children:
            self._visit(c, scope, label)

    def _function(self, fn, scope: Scope, label: str) -> None:
        own = js_ast.function_name(fn)
        body = fn.child_by_field_name("body")
        strict = scope.strict or (body is not None and body.type == "statement_block" and _has_use_strict(body))
        fs = Scope(scope, True, strict, f"{own}()" if own else label,
                   None if own else f"an anonymous function (line {self.script.line(fn)})",
                   this_kind=self._this_kind(fn, scope, strict))
        name_node = fn.child_by_field_name("name")
        if fn.type in ("function_expression", "function", "generator_function") and name_node is not None:
            fs.names.add(_text(name_node))   # a named function expression binds its own name
        if fn.type != "arrow_function":
            fs.names.add("arguments")
        p = fn.child_by_field_name("parameters") or fn.child_by_field_name("parameter")
        if p is not None:
            self._bind(fs, _pattern_names(p), p)
            for d in _pattern_defaults(p):
                self._visit(d, fs, fs.label)
        if fn.type == "method_definition" and name_node is not None and name_node.type == "computed_property_name":
            self._visit(name_node, scope, label)
        if body is None:
            return
        if body.type == "statement_block":
            self._declare_hoisted(body, fs)
            self._visit_children(body, fs, fs.label)
        else:  # concise arrow body
            self._visit(body, fs, fs.label)

    def _this_kind(self, fn, scope: Scope, strict: bool) -> str:
        """THIS_* for a function, from how it is defined and invoked: an
        arrow takes its outer function's `this`; f.call/.apply/.bind(window)
        and a sloppy IIFE run with window; a sloppy function called some other
        way may (`this.x = 1` there may create a global)."""
        if fn.type == "arrow_function":
            return scope.fn_scope().this_kind
        if fn.type == "method_definition":
            return THIS_OTHER
        node, p = fn, fn.parent
        while p is not None and p.type == "parenthesized_expression":
            node, p = p, p.parent
        if p is not None and p.type == "member_expression" and p.child_by_field_name("object") == node \
                and _text(p.child_by_field_name("property")) in ("call", "apply", "bind"):
            call = p.parent
            if call is None or call.type != "call_expression" or call.child_by_field_name("function") != p:
                return THIS_MAYBE
            args = js_ast.arguments(call)
            first = js_ast.unparen(args[0]) if args else None
            if first is None or first.type in ("null", "undefined") or \
                    (first.type == "identifier" and _text(first) == "undefined"):
                return THIS_OTHER if strict else THIS_WINDOW
            if self._is_window(first, scope):
                return THIS_WINDOW
            if first.type in ("object", "array", "string", "number", "template_string", "new_expression",
                              "true", "false", "arrow_function", "function_expression", "function", "class"):
                return THIS_OTHER
            return THIS_MAYBE
        if strict:
            return THIS_OTHER
        if p is not None and p.type == "call_expression" and p.child_by_field_name("function") == node:
            return THIS_WINDOW          # (function () { this.x = 1 })() in sloppy code
        if p is not None and p.type in ("pair", "new_expression", "class_body", "field_definition"):
            return THIS_OTHER           # an object's method / a constructor
        return THIS_MAYBE

    def _class(self, n, scope: Scope, label: str) -> None:
        cs = Scope(scope, False, True, label)
        name = n.child_by_field_name("name")
        if name is not None:
            cs.names.add(_text(name))
        for c in n.named_children:
            if c.type == "class_heritage":
                self._visit_children(c, scope, label)
            elif c.type == "class_body":
                for m in c.named_children:
                    if m.type == "method_definition":
                        self._function(m, cs, label)
                    elif m.type == "field_definition":
                        prop = m.child_by_field_name("property")
                        if prop is not None and prop.type == "computed_property_name":
                            self._visit(prop, cs, label)
                        value = m.child_by_field_name("value")
                        if value is not None:
                            fs = Scope(cs, True, True, label, this_kind=THIS_OTHER)
                            fs.names.add("arguments")
                            self._visit(value, fs, label)
                    elif m.type == "class_static_block":
                        body = m.child_by_field_name("body")
                        fs = Scope(cs, True, True, label, this_kind=THIS_OTHER)
                        if body is not None:
                            self._declare_hoisted(body, fs)
                            self._visit_children(body, fs, label)

    def _visit(self, n, scope: Scope, label: str) -> None:
        t = n.type
        if t == "comment":
            return
        if t == "with_statement":
            self.dynamic = True
        if t in ("identifier", "shorthand_property_identifier"):   # { a } in an object literal reads a
            self._ref(n, scope, False, label)
            return
        if t in js_ast.FUNCTION_TYPES:
            self._function(n, scope, label)
            return
        if t in ("class_declaration", "class"):
            self._class(n, scope, label)
            return
        if t == "statement_block":
            bs = Scope(scope, False, scope.strict)
            for st in n.named_children:
                if st.type in _SCOPE_DECLS:
                    self._declare_stmt(st, bs)
            self._visit_children(n, bs, label)
            return
        if t in ("for_statement", "for_in_statement"):
            ls = Scope(scope, False, scope.strict)
            for c in n.named_children:
                if c.type == "lexical_declaration":
                    self._declare_stmt(c, ls)
            if t == "for_statement":
                self._visit_children(n, ls, label)
                return
            kind = n.child_by_field_name("kind")
            left = n.child_by_field_name("left")
            k = _text(kind) if kind is not None else None
            if k in ("let", "const"):
                self._bind(ls, _pattern_names(left), n)
                for d in _pattern_defaults(left):
                    self._visit(d, ls, label)
            elif k == "var":
                self._bind(scope.fn_scope(), _pattern_names(left), n)
            else:
                self._visit_assign_target(left, ls, label)
            for f in ("right", "body"):
                c = n.child_by_field_name(f)
                if c is not None:
                    self._visit(c, ls, label)
            return
        if t == "catch_clause":
            cs = Scope(scope, False, scope.strict)
            p = n.child_by_field_name("parameter")
            if p is not None:
                self._bind(cs, _pattern_names(p), p)
                for d in _pattern_defaults(p):
                    self._visit(d, cs, label)
            body = n.child_by_field_name("body")
            if body is not None:
                self._visit(body, cs, label)
            return
        if t == "switch_body":
            ss = Scope(scope, False, scope.strict)
            for case in n.named_children:
                for st in case.named_children:
                    if st.type in ("lexical_declaration", "function_declaration", "class_declaration"):
                        self._declare_stmt(st, ss)
            self._visit_children(n, ss, label)
            return
        if t == "variable_declarator":
            for d in _pattern_defaults(n.child_by_field_name("name")):
                self._visit(d, scope, label)
            v = n.child_by_field_name("value")
            name = n.child_by_field_name("name")
            if v is not None and name is not None and name.type == "identifier" and self._is_window(v, scope):
                self._window_names.add(_text(name))       # var root = window
            if v is not None:
                self._visit(v, scope, label)
            return
        if t == "member_expression":
            self._visit(n.child_by_field_name("object"), scope, label)
            return
        if t == "pair":
            key = n.child_by_field_name("key")
            if key is not None and key.type == "computed_property_name":
                self._visit(key, scope, label)
            v = n.child_by_field_name("value")
            if v is not None:
                self._visit(v, scope, label)
            return
        if t == "labeled_statement":
            body = n.child_by_field_name("body")
            if body is not None:
                self._visit(body, scope, label)
            return
        if t in ("break_statement", "continue_statement", "import_statement"):
            return
        if t == "assignment_expression":
            left = n.child_by_field_name("left")
            self._visit_assign_target(left, scope, label)
            self._visit(n.child_by_field_name("right"), scope, label)
            self._window_write(left, scope)
            return
        if t == "augmented_assignment_expression":
            left = n.child_by_field_name("left")
            if left is not None and left.type == "identifier":
                self._ref(left, scope, False, label)    # x += 1 reads x first
            else:
                self._visit(left, scope, label)
            self._visit(n.child_by_field_name("right"), scope, label)
            return
        if t == "unary_expression":
            op, arg = n.child_by_field_name("operator"), n.child_by_field_name("argument")
            if op is not None and _text(op) == "typeof" and arg is not None and arg.type == "identifier":
                self.typeof_names.add(_text(arg))
                return   # typeof on an undeclared name never throws
            self._visit_children(n, scope, label)
            return
        if t == "call_expression":
            fn = n.child_by_field_name("function")
            if fn is not None and fn.type == "identifier" and _text(fn) == "eval":
                self.dynamic = True
            self._window_call(n, fn, scope)
            self._visit_children(n, scope, label)
            return
        if t == "export_statement":
            decl = n.child_by_field_name("declaration")
            if decl is not None:
                self._visit(decl, scope, label)
                return
            for c in n.named_children:
                if c.type == "export_clause":
                    for spec in c.named_children:
                        nm = spec.child_by_field_name("name")
                        if nm is not None and nm.type == "identifier":
                            self._ref(nm, scope, False, label)
                elif c.type != "string":
                    self._visit(c, scope, label)
            return
        if t == "template_string":
            for c in n.named_children:
                if c.type == "template_substitution":
                    self._visit_children(c, scope, label)
            return
        if t in _LEAVES:
            return
        self._visit_children(n, scope, label)

    # globals written onto window -------------------------------------------
    def _is_window(self, e, scope: Scope) -> bool:
        """window / globalThis / self / an alias of them; `this` where it is
        (or may be) the window — the top level of a classic script, a sloppy
        IIFE, f.call(window), an arrow inside one (see _this_kind);
        `typeof window !== 'undefined' ? window : this`."""
        e = js_ast.unparen(e)
        if e is None:
            return False
        if e.type == "identifier":
            return _text(e) in self._window_names
        if e.type == "this":
            return scope.fn_scope().this_kind in (THIS_WINDOW, THIS_MAYBE)
        if e.type == "ternary_expression":
            return any(self._is_window(e.child_by_field_name(f), scope) for f in ("consequence", "alternative"))
        if e.type == "binary_expression" and _text(e.child_by_field_name("operator")) in ("||", "??"):
            return any(self._is_window(e.child_by_field_name(f), scope) for f in ("left", "right"))
        return False

    def _window_write(self, left, scope: Scope) -> None:
        """window.x = / window['x'] = (also through aliases, and this.x =
        where `this` may be the window) declare x; a computed key makes the
        page's globals unknown."""
        if left is None or left.type not in ("member_expression", "subscript_expression"):
            return
        o = js_ast.unparen(left.child_by_field_name("object"))
        if o is None:
            return
        if o.type == "this":
            if not self._is_window(o, scope):
                return
        elif o.type != "identifier" or _text(o) not in self._window_names:
            return
        if left.type == "member_expression":
            p = left.child_by_field_name("property")
            if p is not None:
                self.window_props.add(_text(p))
            return
        key = js_ast.string_value(left.child_by_field_name("index"))
        if key is None:
            self.dynamic_globals = True
        else:
            self.window_props.add(key)

    def _object_keys(self, obj) -> "Optional[set[str]]":
        """Keys an object literal defines; None when any is computed or spread."""
        obj = js_ast.unparen(obj)
        if obj is None or obj.type != "object":
            return None
        out: "set[str]" = set()
        for p in obj.named_children:
            if p.type == "comment":
                continue
            if p.type in ("pair", "method_definition"):
                k = p.child_by_field_name("key") or p.child_by_field_name("name")
                key = _text(k) if k is not None and k.type == "property_identifier" else js_ast.string_value(k)
                if key is None:
                    return None
                out.add(key)
            elif p.type == "shorthand_property_identifier":
                out.add(_text(p))
            else:
                return None     # spread_element, computed key ...
        return out

    def _window_call(self, n, fn, scope: Scope) -> None:
        """Object.assign(window, {...}), Object.defineProperty(window, 'x', ...),
        and IIFEs handed window: (function (root) { root.x = ... })(window)."""
        args = js_ast.arguments(n)
        callee = js_ast.unparen(fn)
        if callee is None:
            return
        name = _text(callee)
        if name in ("Object.assign", "Object.defineProperty", "Object.defineProperties", "Reflect.defineProperty") \
                and args and self._is_window(args[0], scope):
            if name in ("Object.defineProperty", "Reflect.defineProperty"):
                key = js_ast.string_value(args[1]) if len(args) > 1 else None
                if key is None:
                    self.dynamic_globals = True
                else:
                    self.window_props.add(key)
                return
            for src in args[1:]:
                keys = self._object_keys(src)
                if keys is None:
                    self.dynamic_globals = True
                else:
                    self.window_props |= keys
            return
        if callee.type in ("function_expression", "function", "arrow_function"):
            names = js_ast.param_names(callee)
            for i, a in enumerate(args):
                if i < len(names) and names[i] != "?" and self._is_window(a, scope):
                    self._window_names.add(names[i])

    def _visit_assign_target(self, left, scope: Scope, label: str) -> None:
        """Assignment / for-in targets: identifiers are writes; member
        expressions and default values are ordinary reads."""
        if left is None:
            return
        t = left.type
        if t in ("identifier", "shorthand_property_identifier_pattern"):
            self._ref(left, scope, True, label)
        elif t in ("object_pattern", "array_pattern", "rest_pattern"):
            for c in left.named_children:
                self._visit_assign_target(c, scope, label)
        elif t == "pair_pattern":
            key = left.child_by_field_name("key")
            if key is not None and key.type == "computed_property_name":
                self._visit(key, scope, label)
            self._visit_assign_target(left.child_by_field_name("value"), scope, label)
        elif t in ("assignment_pattern", "object_assignment_pattern"):
            self._visit_assign_target(left.child_by_field_name("left"), scope, label)
            self._visit(left.child_by_field_name("right"), scope, label)
        elif t == "parenthesized_expression":
            for c in left.named_children:
                self._visit_assign_target(c, scope, label)
        else:
            self._visit(left, scope, label)

    def implicit_globals(self) -> "set[str]":
        """Names a sloppy-mode write creates on window."""
        return {name for name, scope, _node, write, _label in self.refs
                if write and not scope.strict and not scope.resolves(name)}


def _vendored_globals(script: "js_ast.Script") -> Optional[set]:
    """Globals a vendored script defines: a known library by file name, else
    the top-level declarations of a plain (non-UMD) file such as a large
    hand-written helper. None when they cannot be known."""
    known = js_ast.library_globals(script.name)
    if known is not None:
        return known
    if script.module or js_ast.is_umd(script.source) or js_ast.wraps_module(script.source):
        return None     # installs its globals through a factory (jQuery 3: C.$ = ...)
    va = FileAnalysis(script)
    if va.parse_error:
        return None
    return va.global_decls | va.window_props | va.implicit_globals()


def _message(name: str, labels: "list[str]", write: bool, strict: bool, where: Optional[tuple]) -> str:
    """labels: every place (function label) that reads the name, first first."""
    def place(label: str) -> str:
        return "the top level" if label == "<top level>" else label
    if len(labels) == 1:
        where_text = "at the top level" if labels[0] == "<top level>" else f"in {labels[0]}"
    else:
        shown = [place(lb) for lb in labels[:4]]
        more = f" and {len(labels) - 4} more" if len(labels) > 4 else ""
        where_text = "in " + ", ".join(shown) + more
    elsewhere = ""
    if where and where[0] not in labels:
        owner = "the top level" if where[0] == "<top level>" else where[0]
        elsewhere = f" — it is a local of {owner} (line {where[1]})"
    if write:
        return (f"`{name}` is assigned {where_text} but never declared{elsewhere}; under 'use strict' "
                "this throws ReferenceError.")
    tail = "under 'use strict' this throws ReferenceError." if strict else "reading it throws ReferenceError."
    return f"`{name}` is not declared {where_text}{elsewhere}; {tail}"


class Result:
    def __init__(self):
        self.findings: "list[tuple]" = []   # (rule, file, line, message, severity)
        self.notes: "list[str]" = []
        self.ran = False


def findings(files: "list[dict]", manifest=None, pages: "Optional[js_ast.Pages]" = None) -> Result:
    """Rule nui-undeclared-identifier over every HTML page of the resource."""
    result = Result()
    if not js_ast.available():
        result.notes.append(js_ast.UNAVAILABLE_NOTE)
        return result
    pages = pages if pages is not None else js_ast.Pages(files, manifest)
    result.ran = True
    if pages.orphans:
        result.notes.append("not loaded by any HTML page, not checked: " + ", ".join(pages.orphans[:3])
                            + (" …" if len(pages.orphans) > 3 else ""))
    for page in pages.pages:
        if page.scripts:
            _check_page(page, pages.ids, result)
    return result


def _check_page(page: "js_ast.Page", ids: "set[str]", result: Result) -> None:
    if page.missing:
        result.notes.append(f"{page.name}: not checked (loads {page.missing[0]}, which is not in the resource)")
        return
    if page.unknown:
        result.notes.append(f"{page.name}: not checked (runs {page.unknown[0]}, which the scanner cannot read)")
        return
    extra: "set[str]" = set()
    for url in page.external:
        g = js_ast.library_globals(url)
        if g is None:
            result.notes.append(f"{page.name}: not checked (loads {url}, whose globals are unknown)")
            return
        extra |= g
    own = []
    for script in page.scripts:
        if script.vendored:
            g = _vendored_globals(script)
            if g is None:
                result.notes.append(f"{page.name}: not checked (bundled library {script.name} defines "
                                    "unknown globals)")
                return
            extra |= g
        else:
            own.append(script)
    analyses = [FileAnalysis(s) for s in own]
    deep = [a.script.name for a in analyses if a.too_deep]
    if deep:
        result.notes.append(f"{page.name}: not checked (nests too deeply to analyse: {deep[0]})")
        return
    bad = [a.script.name for a in analyses if a.parse_error]
    if bad:
        result.notes.append(f"{page.name}: not checked (does not parse: {bad[0]})")
        return
    dynamic = [a.script.name for a in analyses if a.dynamic]
    if dynamic:
        result.notes.append(f"{page.name}: not checked (uses with/eval: {dynamic[0]})")
        return
    computed = [a.script.name for a in analyses if a.dynamic_globals]
    if computed:
        result.notes.append(f"{page.name}: not checked ({computed[0]} defines globals under computed names)")
        return
    shared: "set[str]" = set()
    guarded: "set[str]" = set()
    implicit: "set[str]" = set()
    for a in analyses:
        shared |= a.window_props            # window.x = ... is a global from a module too
        if not a.module:
            shared |= a.global_decls
        guarded |= a.typeof_names
    for a in analyses:
        implicit |= {n for n in a.implicit_globals() if n not in shared}
    known = BROWSER_GLOBALS | FIVEM_NUI_GLOBALS | ids | shared | implicit | extra | guarded
    # One finding per name and page: at the first read, naming every function that reads it.
    first: "dict[str, tuple]" = {}
    labels: "dict[str, list[str]]" = {}
    for a in analyses:
        for name, scope, node, write, label in a.refs:
            if scope.resolves(name) or name in known:
                continue
            if write and not scope.strict:
                continue   # a sloppy write creates the global (counted in `implicit`)
            if name not in first:
                first[name] = (a, node, write, scope.strict, label)
                labels[name] = []
            if label not in labels[name]:
                labels[name].append(label)
    for name, (a, node, write, strict, _label) in first.items():
        where = next((x.locals[name] for x in analyses if name in x.locals), None)
        result.findings.append((RULE, a.script.file, a.script.line(node),
                                _message(name, labels[name], write, strict, where), "high"))
