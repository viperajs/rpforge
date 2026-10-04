"""tree-sitter JavaScript for the NUI wiring checks (js_scope, nui_contract).

Two jobs:
  * Parsing. tree-sitter + tree-sitter-javascript are optional dependencies:
    when they are not installed available() is False, the JS-side checks are
    skipped with a note and the Lua-only focus check still runs. Syntax is
    `node --check`'s job (lua_lint); a script that does not parse here is
    simply not analysed.
  * Page assembly. A NUI page runs the <script>s of its HTML in document
    order: local files (src resolved against the page, `nui://<res>/<path>`
    when that file is in the resource) and inline blocks. Classic scripts
    share one global scope; `type="module"` scripts get their own. External
    and missing scripts are recorded, because what they define or do is
    unknown to every check that reads the page.

Each script is parsed at most once per analysis and indexed in one pass
(parent, enclosing function, nodes by type), so the checks never re-walk a
tree to answer "which function is this in".

Pure: tree-sitter parses, nothing is executed.
"""

from __future__ import annotations

import html as html_lib
import os
import re
import threading
from typing import Iterator, Optional

try:  # optional: pinned in requirements.txt, absent in some dev setups
    import tree_sitter_javascript as _tsjs
    from tree_sitter import Language as _Language, Parser as _Parser
    _LANGUAGE = _Language(_tsjs.language())
except Exception:  # pragma: no cover - exercised when tree-sitter is absent
    _LANGUAGE = None

UNAVAILABLE_NOTE = "NUI JavaScript analysis unavailable (tree-sitter not installed)"

FUNCTION_TYPES = frozenset({
    "function_declaration", "generator_function_declaration", "function_expression",
    "function", "generator_function", "arrow_function", "method_definition",
})

_local = threading.local()


def available() -> bool:
    return _LANGUAGE is not None


def parse(src: str):
    """Root node of `src`, or None when tree-sitter is not installed. One
    Parser per thread: verify() runs the static report in worker threads."""
    if not available():
        return None
    parser = getattr(_local, "parser", None)
    if parser is None:
        parser = _local.parser = _Parser(_LANGUAGE)
    # "replace": a lone surrogate (unpaired UTF-16 half) must not raise; it
    # only ever sits inside a string or is a syntax error either way.
    return parser.parse(src.encode("utf-8", "replace")).root_node


# ─── node helpers ────────────────────────────────────────────────────────────

def text(n) -> str:
    return n.text.decode("utf-8", "replace") if n is not None else ""


def string_value(n) -> Optional[str]:
    """Literal value of a JS string or a template literal without ${}."""
    if n is None:
        return None
    if n.type == "string":
        return text(n)[1:-1]
    if n.type == "template_string" and not any(c.type == "template_substitution" for c in n.named_children):
        return text(n)[1:-1]
    return None


def unparen(n):
    while n is not None and n.type == "parenthesized_expression" and n.named_children:
        n = n.named_children[0]
    return n


def walk(n) -> "Iterator":
    """Named nodes of `n`'s subtree, preorder (iterative: minified code nests deep)."""
    stack = [n]
    while stack:
        cur = stack.pop()
        yield cur
        stack.extend(reversed(cur.named_children))


def arguments(call) -> list:
    """The argument nodes of a call_expression (comments dropped)."""
    args = call.child_by_field_name("arguments")
    if args is None:
        return []
    return [a for a in args.named_children if a.type != "comment"]


def params(fn) -> list:
    """Parameter nodes of a function (an arrow's lone `x` included)."""
    p = fn.child_by_field_name("parameters") or fn.child_by_field_name("parameter")
    if p is None:
        return []
    if p.type == "identifier":
        return [p]
    return [c for c in p.named_children if c.type != "comment"]


def param_names(fn) -> "list[str]":
    """Plain parameter names by position ('?' for destructuring patterns)."""
    out = []
    for p in params(fn):
        if p.type == "identifier":
            out.append(text(p))
        elif p.type == "assignment_pattern" and p.child_by_field_name("left") is not None \
                and p.child_by_field_name("left").type == "identifier":
            out.append(text(p.child_by_field_name("left")))
        else:
            out.append("?")
    return out


def function_name(fn) -> Optional[str]:
    """The name a function is known by: its own name, or the variable /
    property / object key it is bound to (`const post = (n) => ...`)."""
    if fn is None:
        return None
    name = fn.child_by_field_name("name")
    if name is not None and name.type in ("identifier", "property_identifier"):
        return text(name)
    parent = fn.parent
    if parent is None:
        return None
    if parent.type == "variable_declarator":
        target = parent.child_by_field_name("name")
        return text(target) if target is not None and target.type == "identifier" else None
    if parent.type == "pair":
        key = parent.child_by_field_name("key")
        return string_value(key) or (text(key) if key is not None and key.type == "property_identifier" else None)
    if parent.type == "assignment_expression":
        left = parent.child_by_field_name("left")
        if left is not None and left.type == "identifier":
            return text(left)
        if left is not None and left.type == "member_expression":
            return text(left.child_by_field_name("property"))
    return None


def pattern_names(p) -> "list[str]":
    """Binding names in a declaration or parameter pattern."""
    if p is None:
        return []
    t = p.type
    if t in ("identifier", "shorthand_property_identifier_pattern"):
        return [text(p)]
    if t in ("assignment_pattern", "object_assignment_pattern"):
        return pattern_names(p.child_by_field_name("left"))
    if t == "pair_pattern":
        return pattern_names(p.child_by_field_name("value"))
    if t in ("rest_pattern", "object_pattern", "array_pattern", "formal_parameters"):
        return [n for c in p.named_children for n in pattern_names(c)]
    return []


def import_original(stmt, local: str) -> Optional[str]:
    """The exported name an import statement binds to `local`: 'post' for
    `{ post as send }`, 'default' for a default import, '*' for a namespace
    import; None when the statement does not bind it."""
    for clause in stmt.named_children:
        if clause.type != "import_clause":
            continue
        for c in clause.named_children:
            if c.type == "identifier" and text(c) == local:
                return "default"
            if c.type == "namespace_import" and any(x.type == "identifier" and text(x) == local
                                                    for x in c.named_children):
                return "*"
            if c.type == "named_imports":
                for spec in c.named_children:
                    if spec.type != "import_specifier":
                        continue
                    name, alias = spec.child_by_field_name("name"), spec.child_by_field_name("alias")
                    if name is not None and text(alias if alias is not None else name) == local:
                        return string_value(name) if name.type == "string" else text(name)
    return None


def is_default_export(n) -> bool:
    """`export default <n>` / `export default function n() {}`."""
    p = n.parent
    return p is not None and p.type == "export_statement" and any(c.type == "default" for c in p.children)


class Index:
    """One preorder pass over a tree: parent and enclosing function of every
    named node, and the nodes of each type. Nodes hash by identity in the
    tree, so they key the maps directly.

    It also records every binding (declarations, parameters, imports, catch
    and loop heads) by name with the function scope it lives in, and plain
    `name = value` writes, so lookup() can resolve an identifier lexically.
    Block scopes are folded into their function: two same-named bindings in
    one function are reported as ambiguous, never guessed between."""

    def __init__(self, root):
        self.root = root
        self.parent: dict = {}
        self.function_of: dict = {}     # node -> innermost enclosing function node (None at top level)
        self.by_type: "dict[str, list]" = {}
        self.functions: "dict[str, object]" = {}   # name -> first function bound to it
        self.decls: "dict[str, list[tuple]]" = {}  # name -> [(scope, kind, node, value)]
        self.writes: "dict[str, list[tuple]]" = {}  # name -> [(assignment node, value)]
        stack = [(root, None, None)]
        while stack:
            node, parent, fn = stack.pop()
            self.parent[node] = parent
            self.function_of[node] = fn
            self.by_type.setdefault(node.type, []).append(node)
            inner = node if node.type in FUNCTION_TYPES else fn
            for child in reversed(node.named_children):
                stack.append((child, node, inner))
        for t in ("function_declaration", "generator_function_declaration", "method_definition"):
            for fn in self.by_type.get(t, ()):
                name = fn.child_by_field_name("name")
                if name is not None:
                    self.functions.setdefault(text(name), fn)
        for decl in self.by_type.get("variable_declarator", ()):
            name, value = decl.child_by_field_name("name"), decl.child_by_field_name("value")
            if name is not None and name.type == "identifier" and value is not None \
                    and value.type in ("function_expression", "function", "arrow_function"):
                self.functions.setdefault(text(name), value)
        self._bindings()

    def _decl(self, name: str, scope, kind: str, node, value) -> None:
        self.decls.setdefault(name, []).append((scope, kind, node, value))

    def _bindings(self) -> None:
        fo = self.function_of
        for d in self.by_type.get("variable_declarator", ()):
            name = d.child_by_field_name("name")
            if name is None:
                continue
            if name.type == "identifier":
                self._decl(text(name), fo.get(d), "var", d, d.child_by_field_name("value"))
            else:
                for n in pattern_names(name):
                    self._decl(n, fo.get(d), "pattern", d, None)
        for t in ("function_declaration", "generator_function_declaration", "class_declaration"):
            for n in self.by_type.get(t, ()):
                name = n.child_by_field_name("name")
                if name is not None:
                    self._decl(text(name), fo.get(n), "function" if t != "class_declaration" else "class", n, n)
        for t in FUNCTION_TYPES:
            for fn in self.by_type.get(t, ()):
                for i, p in enumerate(params(fn)):
                    left = p.child_by_field_name("left") if p.type == "assignment_pattern" else None
                    plain = p.type == "identifier" or (left is not None and left.type == "identifier")
                    for n in pattern_names(p):
                        self._decl(n, fn, "param", p, i if plain else None)   # `n` or `n = 'close'`: position i
                name = fn.child_by_field_name("name")
                if t in ("function_expression", "function", "generator_function") and name is not None:
                    self._decl(text(name), fn, "function", fn, fn)    # visible inside itself only
        for c in self.by_type.get("catch_clause", ()):
            for n in pattern_names(c.child_by_field_name("parameter")):
                self._decl(n, fo.get(c), "catch", c, None)
        for f in self.by_type.get("for_in_statement", ()):
            if f.child_by_field_name("kind") is not None:
                for n in pattern_names(f.child_by_field_name("left")):
                    self._decl(n, fo.get(f), "loop", f, None)
        for imp in self.by_type.get("import_statement", ()):
            for clause in imp.named_children:
                if clause.type != "import_clause":
                    continue
                for c in walk(clause):
                    if c.type == "identifier" and c.parent is not None and (
                            c.parent.type in ("import_clause", "namespace_import")
                            or (c.parent.type == "import_specifier"
                                and c == (c.parent.child_by_field_name("alias") or c.parent.child_by_field_name("name")))):
                        self._decl(text(c), None, "import", imp, None)
        for a in self.by_type.get("assignment_expression", ()):
            left = a.child_by_field_name("left")
            if left is not None and left.type == "identifier":
                self.writes.setdefault(text(left), []).append((a, a.child_by_field_name("right")))

    def scope_chain(self, at) -> list:
        """The function scopes enclosing `at`, innermost first, ending with
        None (the script's top level)."""
        out, scope = [], self.function_of.get(at)
        while scope is not None:
            out.append(scope)
            scope = self.function_of.get(scope)
        out.append(None)
        return out

    def lookup(self, name: str, at) -> "Optional[tuple]":
        """(scope, [bindings]) of the nearest scope around `at` that binds
        `name`; None when nothing in this script binds it (a global)."""
        decls = self.decls.get(name)
        if not decls:
            return None
        for scope in self.scope_chain(at):
            here = [d for d in decls if d[0] == scope]
            if here:
                return scope, here
        return None

    def writes_to(self, name: str, scope) -> list:
        """Plain `name = value` writes that resolve to the binding of `name`
        in `scope` (None: the top level / an implicit global)."""
        out = []
        for node, value in self.writes.get(name, ()):
            hit = self.lookup(name, node)
            if (hit[0] if hit is not None else None) == scope:
                out.append((node, value))
        return out

    def nodes(self, *types: str) -> list:
        out: list = []
        for t in types:
            out.extend(self.by_type.get(t, ()))
        return out


# ─── page assembly ───────────────────────────────────────────────────────────

class _Lib:
    """A library a page may load from a CDN or vendor -> the globals it
    defines (measured: window's own properties after loading it in Chromium).

    `files` is matched (whole name, case-insensitive) against the file name
    of any URL or vendored path; `pkg_files` only inside one of `packages` —
    the npm/cdnjs package of a CDN URL, or a directory of a vendored path —
    because those names alone say nothing (alpinejs/dist/cdn.min.js). A URL
    naming only the package (cdn.jsdelivr.net/npm/vue@3) is its `main` file.
    Any other file of a known package (a plugin such as gsap's Draggable.js,
    unless listed itself) is unknown, never mapped to the package's globals."""
    __slots__ = ("packages", "files", "pkg_files", "globals", "main")

    def __init__(self, packages, files, globals_, pkg_files=None, main=True):
        self.packages = frozenset(packages)
        self.files = re.compile(files, re.I) if files else None
        self.pkg_files = re.compile(pkg_files, re.I) if pkg_files else None
        self.globals = frozenset(globals_)
        self.main = main


_GSAP_CORE = {"gsap", "gsapVersions", "CSSPlugin", "TweenLite", "TweenMax", "TimelineLite", "TimelineMax",
              "AttrPlugin", "EndArrayPlugin", "RoundPropsPlugin", "ModifiersPlugin", "SnapPlugin", "Linear",
              "Power0", "Power1", "Power2", "Power3", "Power4", "Quad", "Cubic", "Quart", "Quint", "Strong",
              "Elastic", "Bounce", "Expo", "Circ", "Sine", "Back", "SteppedEase"}
_GSAP_PLUGINS = ("Draggable", "Flip", "ScrollTrigger", "ScrollToPlugin", "TextPlugin", "MotionPathPlugin",
                 "Observer", "CustomEase")
_FONT_AWESOME = {"FontAwesome", "FontAwesomeConfig", "___FONT_AWESOME___"}

LIBRARIES = [
    # jquery.js, jquery-3.6.0.min.js, jquery.3.6.0.min.js, jquery_3.6.0.js, jquery-latest.min.js,
    # jquery.min.3.6.js — never a plugin (jquery.inputmask.min.js) or jquery-ui.
    _Lib({"jquery"}, r"jquery(?:[-._]?(?:\d+(?:\.\d+)*(?:-?(?:alpha|beta|rc)\.?\d*)?|latest))?(?:\.slim)?(?:\.min)?"
                     r"(?:[-._]\d+(?:\.\d+)*)?\.js", {"$", "jQuery"}),
    _Lib({"jquery-ui", "jqueryui", "jquery-ui-dist"}, r"jquery-ui(?:\.min)?\.js", set()),   # extends jQuery
    _Lib({"jquery-color"}, r"jquery\.color(?:\.plus-names)?(?:-\d[\w.]*?)?(?:\.min)?\.js", set()),   # jQuery.Color
    _Lib({"vue"}, r"vue(?:\.runtime)?(?:\.global)?(?:\.prod)?(?:\.min)?\.js", {"Vue"}),
    _Lib({"petite-vue"}, r"petite-vue(?:\.iife)?(?:\.min)?\.js", {"PetiteVue"}),
    _Lib({"axios"}, r"axios(?:\.min)?\.js", {"axios"}),
    _Lib({"lodash", "lodash.js"}, r"lodash(?:\.core)?(?:\.min)?\.js", {"_"}),
    _Lib({"underscore", "underscore.js"}, r"underscore(?:-umd)?(?:[-.]min)?\.js", {"_"}),
    _Lib({"moment", "moment.js"}, r"moment(?:-with-locales)?(?:\.min)?\.js", {"moment"}),
    _Lib({"chart.js"}, r"chart(?:\.umd|\.bundle)?(?:\.min)?\.js", {"Chart"}),
    _Lib({"chartjs-plugin-datalabels"}, r"chartjs-plugin-datalabels(?:\.min)?\.js", {"ChartDataLabels"}),
    _Lib({"gsap"}, r"gsap(?:\.min)?\.js", _GSAP_CORE),
    _Lib({"gsap"}, r"tweenmax(?:\.min)?\.js", _GSAP_CORE, main=False),
    *[_Lib({"gsap"}, None, {name}, pkg_files=rf"{name}(?:\.min)?\.js", main=False) for name in _GSAP_PLUGINS],
    _Lib({"howler"}, r"howler(?:\.core)?(?:\.min)?\.js", {"Howl", "Howler", "HowlerGlobal", "Sound"}),
    _Lib({"animejs"}, r"anime(?:\.min)?\.js", {"anime"}),
    _Lib({"progressbar.js"}, r"progressbar(?:\.min)?\.js", {"ProgressBar"}),
    _Lib({"react"}, r"react(?:\.development|\.production)?(?:\.min)?\.js", {"React"}),
    _Lib({"react-dom"}, r"react-dom(?:\.development|\.production)?(?:\.min)?\.js", {"ReactDOM"}),
    _Lib({"preact"}, r"preact(?:\.umd)?(?:\.min)?\.js", {"preact"}),
    _Lib({"alpinejs"}, r"alpine(?:js)?(?:\.min)?\.js", {"Alpine"}, pkg_files=r"cdn(?:\.min)?\.js"),
    _Lib({"@popperjs/core", "popper.js"}, r"popper(?:\.min)?\.js", {"Popper"}),
    _Lib({"bootstrap"}, r"bootstrap(?:\.bundle)?(?:\.min)?\.js", {"bootstrap", "uidEvent"}),
    _Lib({"quasar"}, r"quasar(?:\.umd)?(?:\.prod)?(?:\.min)?\.js", {"Quasar"}),
    _Lib({"vuetify"}, r"vuetify(?:\.min)?\.js", {"Vuetify"}),
    _Lib({"@floating-ui/core"}, r"floating-ui\.core(?:\.umd)?(?:\.min)?\.js", {"FloatingUICore"}),
    _Lib({"@floating-ui/dom"}, r"floating-ui\.dom(?:\.umd)?(?:\.min)?\.js", {"FloatingUIDOM"}),
    _Lib({"floating-vue"}, r"floating-vue(?:\.umd)?(?:\.min)?\.js", {"FloatingVue"}),
    _Lib({"dompurify"}, r"purify(?:\.min)?\.js", {"DOMPurify"}),
    _Lib({"sweetalert2"}, r"(?:sweetalert2|swal2)(?:\.all)?(?:\.min)?\.js",
         {"Swal", "swal", "Sweetalert2", "SweetAlert", "sweetAlert"}),
    _Lib({"sweetalert"}, r"sweetalert(?:\.min)?\.js", {"swal", "sweetAlert", "setImmediate", "clearImmediate"}),
    _Lib({"clipboard", "clipboard.js"}, r"clipboard(?:\.min)?\.js", {"ClipboardJS"}),
    _Lib({"emojionearea"}, r"emojionearea(?:\.min)?\.js", set()),        # a jQuery plugin
    _Lib({"mustache", "mustache.js"}, r"mustache(?:\.min)?\.js", {"Mustache"}),
    _Lib({"@fortawesome/fontawesome-free", "font-awesome", "fontawesome"}, None, _FONT_AWESOME,
         pkg_files=r"(?:all|fontawesome|solid|regular|brands|v4-shims)(?:\.min)?\.js"),
]
# Hosts whose every script is one library (the URL has no package or file).
_HOST_GLOBALS = {
    "cdn.tailwindcss.com": {"tailwind"},          # Tailwind Play CDN
    "kit.fontawesome.com": set(_FONT_AWESOME),
    "use.fontawesome.com": set(_FONT_AWESOME),
    "fonts.googleapis.com": set(),
}
_CDN_PACKAGE_RES = (
    re.compile(r"^(?:[a-z]+:)?//cdn\.jsdelivr\.net/npm/((?:@[^/@]+/)?[^/@]+)", re.I),
    re.compile(r"^(?:[a-z]+:)?//(?:unpkg\.com|npm\.unpkg\.com)/((?:@[^/@]+/)?[^/@]+)", re.I),
    re.compile(r"^(?:[a-z]+:)?//cdnjs\.cloudflare\.com/ajax/libs/([^/]+)/", re.I),
)


def library_globals(url_or_name: str) -> "Optional[set[str]]":
    """Globals of a known library, or None when the script is not one."""
    u = (url_or_name or "").split("?")[0].split("#")[0].strip()
    host = re.match(r"^(?:[a-z][\w+.-]*:)?//([^/]+)", u, re.I)
    if host and host.group(1).lower() in _HOST_GLOBALS:
        return set(_HOST_GLOBALS[host.group(1).lower()])
    pkg = next((m.group(1).lower() for rx in _CDN_PACKAGE_RES for m in [rx.match(u)] if m), None)
    path = u[host.end():] if host else u
    segs = [x.lower() for x in path.split("/") if x]
    file = segs[-1] if segs and segs[-1].endswith(".js") else None
    if pkg is not None and any(pkg in lib.packages for lib in LIBRARIES):
        libs = [lib for lib in LIBRARIES if pkg in lib.packages]
        if file is None:
            hits = [lib for lib in libs if lib.main]
        else:
            hits = [lib for lib in libs if (lib.files and lib.files.fullmatch(file))
                    or (lib.pkg_files and lib.pkg_files.fullmatch(file))]
        return set().union(*(lib.globals for lib in hits)) if hits else None
    if file is None:
        return None
    dirs = set(segs[:-1])
    if pkg is not None:
        dirs.add(pkg)
    hits = [lib for lib in LIBRARIES if (lib.files and lib.files.fullmatch(file))
            or (lib.pkg_files and lib.packages & dirs and lib.pkg_files.fullmatch(file))]
    return set().union(*(lib.globals for lib in hits)) if hits else None


# Comments and <script> elements, in document order: a comment's text is not
# markup and a commented-out <script> never runs.
_TOKEN_RE = re.compile(r"<!--.*?(?:-->|\Z)|<script\b((?:[^>\"']|\"[^\"]*\"|'[^']*')*)>(.*?)</script\s*>",
                       re.I | re.S)
_TAG_RE = re.compile(r"<([a-zA-Z][\w:.-]*)((?:[^>\"']|\"[^\"]*\"|'[^']*')*)>", re.S)
_ATTR_RE = re.compile(r"""([^\s"'<>/=]+)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'=<>`]+)))?""")
# Element ids a script may create at runtime (window named properties):
# markup in its strings (`<div id="x">`, `<div id=x>`), `el.id = 'x'`,
# setAttribute('id', 'x') / jQuery .attr('id', 'x'). An unquoted value only
# counts where it ends a tag (`id=x>`): `id = name` in code is a variable.
_SCRIPT_ID_RE = re.compile(r"""(?<![\w-])id\s*=\s*(?:\\?['"]([A-Za-z_$][\w$]*)\\?['"]|([A-Za-z_$][\w$]*)(?=\s*/?>))""")
_SET_ID_RE = re.compile(r"""\b(?:setAttribute|attr|prop)\s*\(\s*['"]id['"]\s*,\s*['"`]([A-Za-z_$][\w$]*)['"`]\s*\)""")
_IDENT_RE = re.compile(r"[A-Za-z_$][\w$]*\Z")
# Elements whose name="" is a window named property (HTML: named access on Window).
_NAMED_TAGS = {"form", "img", "embed", "object", "iframe"}
# Event-handler content attributes (real JS) and framework event bindings
# (Vue @x / v-on:x, Alpine x-on:x): their code can post callbacks.
_HANDLER_ATTR_RE = re.compile(r"on[a-z]+|@[\w.:-]+|v-on:[\w.:-]+|x-on:[\w.:-]+", re.I)
# Other framework directives whose value is code the framework runs (Alpine
# x-data / x-init / x-effect, Vue / petite-vue v-scope / v-effect / v-if,
# :attr bindings): not read by any check, so what they post or listen for is
# unknown. Directives whose value is a name, a selector or CSS classes are not code.
_DIRECTIVE_ATTR_RE = re.compile(r"(?:x|v)-[\w.:-]+|:[\w.:-]+", re.I)
_NOT_CODE_DIRECTIVES = re.compile(r"(?:x-(?:ref|cloak|ignore|teleport|transition[\w.:-]*)"
                                  r"|v-(?:cloak|pre|once|slot[\w.:-]*))\Z", re.I)
# A handler attribute inside a JS string's text (innerHTML = '<button onclick="...">').
HANDLER_IN_STRING_RE = re.compile(r"""(?:\bon[a-z]+|@[a-z][\w.:-]*|\bv-on:[\w.:-]+|\bx-on:[\w.:-]+)\s*=\s*["'`]""",
                                  re.I)
# <script type> values that run as JavaScript (WHATWG "JavaScript MIME type
# essence match"; a value with parameters such as ";charset=" does not run).
_JS_TYPES = frozenset({
    "", "module", "application/ecmascript", "application/javascript", "application/x-ecmascript",
    "application/x-javascript", "text/ecmascript", "text/javascript", "text/javascript1.0",
    "text/javascript1.1", "text/javascript1.2", "text/javascript1.3", "text/javascript1.4",
    "text/javascript1.5", "text/jscript", "text/livescript", "text/x-ecmascript", "text/x-javascript",
})
# Script types that hold markup templates (scanned for handler attributes)
# or data; any other type (text/babel, text/jsx ...) may be run by a library.
_TEMPLATE_TYPES = frozenset({"text/template", "text/x-template", "x-template", "text/html", "text/x-handlebars",
                             "text/x-handlebars-template", "text/x-jquery-tmpl", "text/ng-template",
                             "text/x-kendo-template", "text/x-mustache", "text/x-underscore-template"})
_DATA_TYPES = frozenset({"application/json", "application/ld+json", "importmap", "speculationrules", "text/plain",
                         "text/markdown", "text/css", "x-shader/x-vertex", "x-shader/x-fragment",
                         "application/x-shader", "text/x-glsl"})
_UMD_RE = re.compile(r"define\.amd|typeof\s+exports\s*===?\s*['\"]object['\"]"
                     r"|['\"]object['\"]\s*===?\s*typeof\s+exports")
# A CommonJS / AMD-aware wrapper anywhere in a file (jQuery 3 tests
# `typeof module` in its header and calls define.amd at its very end): the
# globals it installs go through a factory's parameters, never read here.
_MODULE_WRAPPER_RE = re.compile(r"define\.amd|typeof\s+(?:exports|module|define)\b|\bmodule\.exports\b"
                                r"|\bexports\s*\.\s*[A-Za-z_$]")
_HTML_EXT = (".html", ".htm")
_DATA_IMPORT_EXT = (".json", ".css", ".wasm")


def parse_attrs(attrs: str) -> "dict[str, str]":
    """Attributes of a start tag (quoted, unquoted or bare), names lowercased;
    the first occurrence of a name wins, as in HTML."""
    out: "dict[str, str]" = {}
    for m in _ATTR_RE.finditer(attrs or ""):
        name = m.group(1).lower()
        if name not in out:
            value = next((g for g in m.group(2, 3, 4) if g is not None), "")
            out[name] = value
    return out


def _blank(text_: str) -> str:
    """Same length and line breaks, no content."""
    return re.sub(r"[^\n]", " ", text_)


def _normalise(src: str) -> str:
    return src.replace("\r\n", "\n").replace("\r", "\n")


def is_umd(src: str) -> bool:
    return bool(_UMD_RE.search(src[:5000]))


def wraps_module(src: str) -> bool:
    """A UMD / CommonJS / AMD wrapper anywhere in the file: what it defines
    on window cannot be read from its top-level declarations."""
    return bool(_MODULE_WRAPPER_RE.search(src))


def script_ids(src: str) -> "set[str]":
    """Element ids a script's source may create (see _SCRIPT_ID_RE)."""
    out = {a or b for a, b in _SCRIPT_ID_RE.findall(src)}
    out.update(_SET_ID_RE.findall(src))
    return out


def is_vendored(name: str, src: str) -> bool:
    """A third-party library or build output rather than hand-written NUI
    code: *.min.js, a UMD bundle, or any line over 1000 characters."""
    if name.lower().endswith(".min.js") or is_umd(src):
        return True
    return any(len(line) > 1000 for line in src.splitlines())


class Script:
    """One script a page runs. `file` is where findings point (the HTML file
    for inline blocks and attributes) and `line0` the line its first source
    line is on."""

    def __init__(self, name: str, file: str, source: str, module: bool, line0: int, inline: bool,
                 attribute: Optional[str] = None):
        self.name = name
        self.file = file
        self.source = _normalise(source)
        self.module = module
        self.line0 = line0
        self.inline = inline
        self.attribute = attribute       # the event-handler attribute this code comes from (onclick, @click)
        self.vendored = not inline and is_vendored(name, self.source)
        self._root = None
        self._index: Optional[Index] = None
        self._parsed = False

    @property
    def root(self):
        if not self._parsed:
            self._parsed = True
            self._root = parse(self.source)
        return self._root

    @property
    def parse_error(self) -> bool:
        return self.root is None or self.root.has_error

    @property
    def index(self) -> Index:
        if self._index is None:
            self._index = Index(self.root)
        return self._index

    def line(self, node) -> int:
        return node.start_point[0] + self.line0

    def imports(self) -> "list[str]":
        """Literal module specifiers: import / export ... from / import('x')."""
        if self.parse_error:
            return []
        out = []
        for n in self.index.nodes("import_statement", "export_statement"):
            src = string_value(n.child_by_field_name("source"))
            if src is not None:
                out.append(src)
        for c in self.index.nodes("call_expression"):
            fn = c.child_by_field_name("function")
            args = arguments(c)
            if fn is not None and fn.type == "import" and args and string_value(args[0]) is not None:
                out.append(string_value(args[0]))
        return out

    def loads_code(self) -> Optional[str]:
        """How this script runs code the scanner cannot see — a <script> it
        creates, $.getScript, document.write('<script'), import(<computed>) —
        or None."""
        if self.parse_error:
            return None
        for c in self.index.nodes("call_expression"):
            fn = c.child_by_field_name("function")
            if fn is None:
                continue
            args = arguments(c)
            name = text(fn)
            if fn.type == "import":
                if not args or string_value(args[0]) is None:
                    return "import() of a computed module"
            elif name.endswith("createElement") and args and (string_value(args[0]) or "").lower() == "script":
                return "createElement('script')"
            elif name.split(".")[-1] == "getScript":
                return "getScript()"
            elif name in ("document.write", "document.writeln") and any("<script" in text(a).lower() for a in args):
                return "document.write('<script ...>')"
        return None


class Page:
    def __init__(self, name: str):
        self.name = name
        self.scripts: "list[Script]" = []
        self.external: "list[str]" = []   # http(s)://, //host, nui://game/... — not in the resource
        self.missing: "list[str]" = []    # local src that is not in the resource
        self.unknown: "list[str]" = []    # code the page runs that no check can read (see Pages)
        self.handlers: "list[Script]" = []   # event-handler attribute code (onclick=, @click=, x-on:)
        self.directives: "list[tuple[str, str]]" = []   # (attribute, code) of x-data= / v-scope= / :x= ...

    @property
    def own(self) -> "list[Script]":
        """Hand-written scripts: what the checks read."""
        return [s for s in self.scripts if not s.vendored]

    @property
    def fully_known(self) -> bool:
        """Every script the page runs is one of its own readable scripts."""
        return not self.external and not self.missing and not self.unknown \
            and not any(s.vendored for s in self.scripts) and not any(s.parse_error for s in self.scripts)


class Pages:
    """All HTML pages of a resource with their scripts, the manifest's
    ui_page among them, and the JS no page loads.

    A page runs, in document order, its <script> elements whose type is a
    JavaScript type (quoted or unquoted attributes; <!-- comments --> are not
    markup), and the modules they import (relative imports are followed and
    become the page's scripts). Recorded as `unknown`, so that no check
    assumes it has seen everything: a script type a library may run
    (text/babel ...), a bare module specifier, and scripts a page creates at
    runtime (createElement('script'), $.getScript, import(<computed>)).
    Event-handler attributes (onclick=, Vue @click=, Alpine x-on:) are kept
    as `handlers`: code that can post callbacks. Other framework directives
    whose value is code (Alpine x-data / x-init, Vue v-scope / v-effect,
    :bindings) are kept as `directives`: code no check reads."""

    MAX_MODULES = 200

    def __init__(self, files: "list[dict]", manifest=None):
        by_name = {f.get("name") or "": f.get("content") or "" for f in files}
        lower = {n.lower(): n for n in by_name}
        self.runtime_js = {n for n in by_name if n.lower().endswith(".js")
                           and manifest is not None and manifest.role_of(n)}
        self.ids: "set[str]" = set()
        self.pages: "list[Page]" = []
        self._by_name = by_name
        self._lower = lower
        self._cache: "dict[tuple, Script]" = {}
        covered: "set[str]" = set()
        for h in [n for n in by_name if n.lower().endswith(_HTML_EXT)]:
            self.pages.append(self._page(h, _normalise(by_name[h]), covered))
        self.orphans = sorted(n for n in by_name if n.lower().endswith(".js")
                              and n not in covered and n not in self.runtime_js)
        ui = getattr(manifest, "ui_page", None) if manifest is not None else None
        ui_name = lower.get(ui.lstrip("./").lower()) if ui else None
        self.ui_page = next((p for p in self.pages if p.name == ui_name), None)

    def _script(self, path: str, module: bool) -> Script:
        key = (path, module)
        if key not in self._cache:
            self._cache[key] = Script(path, path, self._by_name[path], module, 1, False)
            self.ids.update(script_ids(self._cache[key].source))
        return self._cache[key]

    def _page(self, h: str, html: str, covered: "set[str]") -> Page:
        page = Page(h)
        base = os.path.dirname(h)
        pieces, last = [], 0          # the markup: comments and <script> elements blanked
        templates: "list[tuple[str, int]]" = []
        for m in _TOKEN_RE.finditer(html):
            pieces += [html[last:m.start()], _blank(m.group(0))]
            last = m.end()
            if m.group(0).startswith("<!--"):
                continue
            attrs, body = parse_attrs(m.group(1)), m.group(2)
            self.ids.update(script_ids(body))
            typ = attrs.get("type")
            if typ is None and attrs.get("language"):
                typ = "text/" + attrs["language"]
            typ = (typ if typ is not None else "text/javascript").strip().lower()
            if typ not in _JS_TYPES:
                if typ in _TEMPLATE_TYPES:
                    templates.append((body, html.count("\n", 0, m.start(2))))
                elif typ not in _DATA_TYPES:
                    page.unknown.append(f'<script type="{typ}">')
                continue
            module = typ == "module"
            if "nomodule" in attrs and not module:
                if attrs.get("src"):
                    ref = self._resolve(attrs["src"].strip(), base, self._lower)
                    if ref is not None:
                        covered.add(ref)   # never runs in a browser with modules (CEF does)
                continue
            if "src" not in attrs:
                if body.strip():
                    line0 = html.count("\n", 0, m.start(2)) + 1
                    page.scripts.append(Script(f"{h} (inline script)", h, body, module, line0, True))
                continue
            url = attrs["src"].strip()
            if not url:
                continue      # src="" fires an error event; nothing runs
            path = self._resolve(url, base, self._lower)
            if path is None:
                (page.external if url.startswith("nui://") or re.match(r"^(?:[a-z]+:)?//", url, re.I)
                 else page.missing).append(url)
                continue
            if path.lower().endswith(_HTML_EXT):
                page.unknown.append(url)
                continue
            page.scripts.append(self._script(path, module))
            covered.add(path)
        markup = "".join(pieces) + html[last:]
        self._follow_imports(page, h, covered)
        for s in page.scripts:
            if not s.vendored:
                how = s.loads_code()
                if how:
                    page.unknown.append(f"{s.name}: {how}")
        self._markup(page, h, markup, 0)
        for body, offset in templates:
            self._markup(page, h, body, offset)
        return page

    def _markup(self, page: Page, h: str, markup: str, line_offset: int) -> None:
        """Element ids / names (window named properties) and event-handler
        attributes of a page's markup."""
        for t in _TAG_RE.finditer(markup):
            tag, attrs = t.group(1).lower(), parse_attrs(t.group(2))
            for key in ("id",) + (("name",) if tag in _NAMED_TAGS else ()):
                value = attrs.get(key)
                if value and _IDENT_RE.match(value):
                    self.ids.add(value)
            for name, value in attrs.items():
                if not _HANDLER_ATTR_RE.fullmatch(name) and _DIRECTIVE_ATTR_RE.fullmatch(name) and value.strip() \
                        and not _NOT_CODE_DIRECTIVES.match(name):
                    page.directives.append((name, html_lib.unescape(value)))
                    continue
                if not _HANDLER_ATTR_RE.fullmatch(name) or not value.strip():
                    continue
                code = html_lib.unescape(value)
                line0 = line_offset + markup.count("\n", 0, t.start()) + 1
                arg = "event" if name.startswith("on") else "$event"
                page.handlers.append(Script(f"{h} ({name} attribute, line {line0})", h,
                                            f"(function ({arg}) {{{code}\n}})", False, line0, True,
                                            attribute=name))

    def _follow_imports(self, page: Page, h: str, covered: "set[str]") -> None:
        """Modules a page's scripts import (static imports of modules, import('./x.js')
        of any script), transitively."""
        queue = [s for s in page.scripts if not s.vendored]
        on_page = {id(s) for s in page.scripts}
        steps = 0
        while queue and steps < self.MAX_MODULES:
            steps += 1
            s = queue.pop(0)
            base = os.path.dirname(h if s.inline else s.file)
            for spec in s.imports():
                spec = spec.strip()
                is_url = spec.startswith("nui://") or re.match(r"^(?:[a-z]+:)?//", spec, re.I)
                if not (is_url or spec.startswith(("./", "../", "/"))):
                    page.unknown.append(f"import '{spec}'")      # bare specifier: import map / bundler
                    continue
                if spec.split("?")[0].lower().endswith(_DATA_IMPORT_EXT):
                    continue
                path = self._resolve(spec, base, self._lower)
                if path is None:
                    (page.external if is_url else page.missing).append(spec)
                    continue
                mod = self._script(path, True)
                covered.add(path)
                if id(mod) not in on_page:
                    on_page.add(id(mod))
                    page.scripts.append(mod)
                    if not mod.vendored:
                        queue.append(mod)
        if queue:
            page.unknown.append("module graph too large")

    @staticmethod
    def _resolve(url: str, base: str, lower: "dict[str, str]") -> Optional[str]:
        """The resource file a script src names, or None (external / missing)."""
        url = url.split("?")[0].split("#")[0]
        if url.startswith("nui://"):
            rest = url[len("nui://"):].split("/", 1)
            if rest[0] == "game" or len(rest) < 2:
                return None    # FiveM's own files (nui://game/ui/jquery.js)
            return lower.get(rest[1].lower())
        if re.match(r"^(?:[a-z]+:)?//", url, re.I):
            return None
        if url.startswith("/"):
            ref = url.lstrip("/")
        else:
            ref = os.path.normpath(os.path.join(base, url)).replace(os.sep, "/")
        return lower.get(ref.lower())

    def scripts(self) -> "list[Script]":
        """Every distinct script of every page."""
        seen, out = set(), []
        for p in self.pages:
            for s in p.scripts:
                if id(s) not in seen:
                    seen.add(id(s))
                    out.append(s)
        return out
