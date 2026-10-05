"""Tests for the NUI wiring stage: nui_contract (nui-message-unhandled,
nui-callback-missing, nui-focus-trap), js_scope (nui-undeclared-identifier),
js_ast (page assembly) and the stage's degradation without tree-sitter.

Every case is a small resource written here; the fixture pairs under
tests/fixtures/security/ are exercised by test_security_scan.

Run directly:  python3 tests/test_nui_contract.py
"""
import os
import sys
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), os.pardir))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), os.pardir, "tools"))

import js_ast  # noqa: E402
import security_scan as ss  # noqa: E402
import verify_pipeline  # noqa: E402
from fivem_lint import load_resource  # noqa: E402

FIXTURES = os.path.join(os.path.dirname(__file__), "fixtures", "security")
HAS_TS = js_ast.available()
needs_ts = unittest.skipUnless(HAS_TS, "tree-sitter not installed")

MANIFEST = """fx_version 'cerulean'
game 'gta5'
%s
ui_page 'html/index.html'
client_scripts { 'client.lua' }
files { 'html/index.html', 'html/*.js' }
"""
PAGE = '<!DOCTYPE html><html><body><div id="app"></div>%s</body></html>'
SCRIPT = '<script src="script.js"></script>'

# A Lua side that opens with focus and releases in the posted 'close' callback.
OPEN_LUA = """RegisterCommand('menu', function()
    SetNuiFocus(true, true)
    SendNUIMessage({ %s })
end, false)

RegisterNUICallback('close', function(_, cb)
    SetNuiFocus(false, false)
    cb({})
end)
"""
CLOSE_JS = """
document.addEventListener('keyup', function (e) {
    if (e.key === 'Escape') fetch(`https://${GetParentResourceName()}/close`, { method: 'POST' });
});
"""


def resource(lua: str, js: str = "", html: str = None, extra=(), name_line: str = ""):
    files = [{"name": "fxmanifest.lua", "content": MANIFEST % name_line},
             {"name": "client.lua", "content": lua},
             {"name": "html/index.html", "content": html if html is not None else PAGE % SCRIPT}]
    if js is not None:
        files.append({"name": "html/script.js", "content": js})
    return files + list(extra)


def nui(files, resource_name=None):
    """[(rule, severity, file, line, message)] of the nui stage."""
    result = ss.analyse(files, "Standalone", resource_name)
    return [(f["rule"], f["severity"], f["file"], f["line"], f["message"])
            for f in result["findings"] if f["stage"] == "nui"]


def rules(files, resource_name=None):
    return [(r, sev) for r, sev, *_ in nui(files, resource_name)]


def message_case(lua_fields: str, listener: str, extra_js: str = "") -> list:
    js = "'use strict';\n" + listener + CLOSE_JS + extra_js
    return [x for x in rules(resource(OPEN_LUA % lua_fields, js)) if x[0] == "nui-message-unhandled"]


# ─── A: nui-message-unhandled ────────────────────────────────────────────────

@needs_ts
class MessageTest(unittest.TestCase):
    def test_empty_case_is_high(self):
        listener = """window.addEventListener('message', function (e) {
    switch (e.data.type) { case 'open': break; case 'x': show(); break; }
});
function show() {}"""
        self.assertEqual(message_case("type = 'open'", listener), [("nui-message-unhandled", "high")])

    def test_console_only_or_bare_return_counts_as_empty(self):
        for body in ("console.log('open');", "return;", "{ }"):
            listener = ("window.addEventListener('message', function (e) {\n"
                        f"  if (e.data.type === 'open') {{ {body} }}\n"
                        "  if (e.data.type === 'x') { show(); }\n});\nfunction show() {}")
            self.assertEqual(message_case("type = 'open'", listener), [("nui-message-unhandled", "high")], body)

    def test_missing_branch_with_focus_is_high_without_focus_medium(self):
        listener = """window.addEventListener('message', function (e) {
    if (e.data.action === 'show') { show(); }
});
function show() {}"""
        self.assertEqual(message_case("action = 'open'", listener), [("nui-message-unhandled", "high")])
        lua = "RegisterNetEvent('x:ping', function() SendNUIMessage({ action = 'init' }) end)\n"
        found = rules(resource(lua, "'use strict';\n" + listener))
        self.assertEqual(found, [("nui-message-unhandled", "medium")])

    def test_handled_forms_are_clean(self):
        cases = {
            "fall-through grouping": """window.addEventListener('message', (e) => {
    switch (e.data.type) { case 'open': case 'show': show(); break; }
});""",
            "non-empty default": """window.addEventListener('message', (e) => {
    switch (e.data.type) { case 'x': break; default: show(); }
});""",
            "handler map": """const handlers = { open() { show(); }, close: () => hide() };
window.addEventListener('message', (e) => {
    const fn = handlers[e.data.type];
    if (fn) fn(e.data);
});
function hide() {}""",
            "&& condition": """window.addEventListener('message', (e) => {
    if (e.data.type === 'open' && e.data.panel) show();
});""",
            "includes": """window.addEventListener('message', (e) => {
    if (['open', 'show'].includes(e.data.type)) show();
});""",
            "({ data }) parameter": """window.addEventListener('message', ({ data }) => {
    if (data.type === 'open') show();
});""",
            "destructured keys": """window.addEventListener('message', (e) => {
    const { type, panel } = e.data;
    switch (type) { case 'open': show(panel); break; }
});""",
            "alias with fallback": """window.addEventListener('message', function (ev) {
    var d = ev.data || {};
    if (d.type !== 'open') return;
    show();
});""",
            "delegation of the payload": """function onMsg(msg) {
    switch (msg.type) { case 'open': show(); break; }
}
window.addEventListener('message', (e) => onMsg(e.data));""",
            "delegation of the key": """function route(kind) {
    switch (kind) { case 'open': show(); break; }
}
window.addEventListener('message', (e) => route(e.data.type));""",
            "named listener function": """function listener(event) {
    if (event.data.type === 'open') show();
}
window.addEventListener('message', listener);""",
            "listener on an alias": """const w = window;
w.addEventListener('message', (e) => { if (e.data.type === 'open') show(); });""",
            "jQuery originalEvent": """$(window).on('message', function (e) {
    var d = e.originalEvent.data;
    if (d.type === 'open') show();
});""",
            "window.onmessage": """window.onmessage = function (e) { if (e.data.type === 'open') show(); };""",
        }
        html = PAGE % ('<script src="https://code.jquery.com/jquery-3.7.1.min.js"></script>' + SCRIPT)
        for name, listener in cases.items():
            with self.subTest(name):
                js = "'use strict';\nfunction show() {}\n" + listener + CLOSE_JS
                found = [x for x in rules(resource(OPEN_LUA % "type = 'open'", js, html))
                         if x[0] == "nui-message-unhandled"]
                self.assertEqual(found, [])
                if name == "non-empty default":
                    continue
                # Control: the same form handling another value is understood and reported.
                control = js.replace("'open'", "'other'").replace("open()", "other()")
                found = [x for x in rules(resource(OPEN_LUA % "type = 'open'", control, html))
                         if x[0] == "nui-message-unhandled"]
                self.assertEqual(found, [("nui-message-unhandled", "high")])

    def test_unknown_dispatch_stays_silent(self):
        # Each listener also has a real `type` dispatch that misses 'open'; the
        # control (without the unknown part) is reported, the case is not.
        cases = {
            "key handed to unseen code": "emit(d.type, d);",
            "this[type]()": "this[d.type](d);",
            "payload handed whole to unseen code": "store.dispatch(d);",
            "non-empty default": None,
        }
        for name, unknown in cases.items():
            with self.subTest(name):
                body = "switch (d.type) { case 'x': noop(); break; default: noop(); }" if unknown is None \
                    else "if (d.type === 'x') { noop(); }\n    " + unknown
                listener = ("window.addEventListener('message', function (e) {\n    const d = e.data;\n    "
                            + body + "\n});\nfunction noop() {}\n")
                self.assertEqual(message_case("type = 'open'", listener), [])
                control = ("window.addEventListener('message', function (e) {\n    const d = e.data;\n"
                           "    if (d.type === 'x') { noop(); }\n});\nfunction noop() {}\n")
                self.assertEqual(message_case("type = 'open'", control), [("nui-message-unhandled", "high")])

    def test_unresolved_listener_stays_silent(self):
        listener = ("const app = { onMessage(e) { if (e.data.type === 'x') app.x(); }, x() {} };\n"
                    "window.addEventListener('message', app.onMessage);\n")
        self.assertEqual(message_case("type = 'open'", listener), [])

    def test_key_mismatch_is_high(self):
        listener = """window.addEventListener('message', (e) => {
    switch (e.data.type) { case 'open': show(); break; }
});
function show() {}"""
        found = [x for x in nui(resource(OPEN_LUA % "action = 'open'", "'use strict';\n" + listener + CLOSE_JS))
                 if x[0] == "nui-message-unhandled"]
        self.assertEqual([(r, s) for r, s, *_ in found], [("nui-message-unhandled", "high")])
        self.assertIn("never reads data.action", found[0][4])

    def test_no_listener_is_high_unless_scripts_are_unknown(self):
        js = "'use strict';\nfunction show() {}\n" + CLOSE_JS
        self.assertIn(("nui-message-unhandled", "high"), rules(resource(OPEN_LUA % "type = 'open'", js)))
        vendored = PAGE % ('<script src="app.min.js"></script>' + SCRIPT)
        extra = [{"name": "html/app.min.js", "content": "var App=function(){};"}]
        self.assertNotIn("nui-message-unhandled",
                         [r for r, _ in rules(resource(OPEN_LUA % "type = 'open'", js, vendored, extra))])

    def test_lua_payload_resolution(self):
        listener = """'use strict';
window.addEventListener('message', (e) => {
    switch (e.data.type) { case 'update': render(e.data); break; case 'notify': toast(e.data); break; }
});
function render() {}
function toast() {}
""" + CLOSE_JS
        lua_cases = {
            "local table": "local p = { type = 'open' }\nSendNUIMessage(p)",
            "payload builder": "SendNUIMessage(build())",
            "json.encode form": "SendNuiMessage(json.encode({ type = 'open' }))",
            "wrapper parameter": "send('open')",
            "and/or value": "SendNUIMessage({ type = cond and 'open' or 'update' })",
        }
        prelude = """local cond = true
local function build() return { type = 'open', data = 1 } end
local function send(kind) SendNUIMessage({ type = kind }) end
"""
        for name, body in lua_cases.items():
            with self.subTest(name):
                lua = prelude + f"RegisterCommand('m', function()\n    SetNuiFocus(true, true)\n    {body}\nend)\n" \
                    "RegisterNUICallback('close', function(_, cb) SetNuiFocus(false, false) cb({}) end)\n"
                found = [x for x in nui(resource(lua, listener)) if x[0] == "nui-message-unhandled"]
                self.assertTrue(found, name)
                self.assertTrue(all("'open'" in x[4] for x in found), found)

    def test_wrapper_parameter_values_are_all_checked(self):
        lua = """local function notify(kind, text)
    SendNUIMessage({ action = 'notify', type = kind, text = text })
end
RegisterNetEvent('x:ok', function() notify('success', 'ok') end)
RegisterNetEvent('x:bad', function() notify('error', 'no') end)
"""
        js = """'use strict';
window.addEventListener('message', (e) => {
    const d = e.data;
    switch (d.action) {
        case 'notify':
            switch (d.type) { case 'success': toast('ok'); break; }
            break;
        case 'open': show(); break;
    }
});
function toast() {}
function show() {}
"""
        found = [(r, s, m) for r, s, _f, _l, m in nui(resource(lua, js)) if r == "nui-message-unhandled"]
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0][1], "medium")             # a miss inside a nested dispatch
        self.assertIn("type 'error'", found[0][2])

    def test_nested_dispatch_only_applies_under_its_guard(self):
        # `type` is dispatched only inside the 'notify' branch: an 'open'
        # message's type field is payload there, not a dispatch key.
        lua = OPEN_LUA % "action = 'open', type = 'settings'"
        js = """'use strict';
window.addEventListener('message', (e) => {
    const d = e.data;
    if (d.action === 'notify') {
        if (d.type === 'error') toast();
    } else if (d.action === 'open') {
        show(d.type);
    }
});
function toast() {}
function show() {}
""" + CLOSE_JS
        self.assertEqual([x for x in rules(resource(lua, js)) if x[0] == "nui-message-unhandled"], [])

    def test_two_listeners_on_different_keys(self):
        lua = OPEN_LUA % "action = 'open', type = 'menu'"
        js = """'use strict';
window.addEventListener('message', (e) => { if (e.data.action === 'open') show(); });
window.addEventListener('message', (e) => { if (e.data.type === 'hud') hud(); });
function show() {}
function hud() {}
""" + CLOSE_JS
        self.assertEqual([x for x in rules(resource(lua, js)) if x[0] == "nui-message-unhandled"], [])

    def test_unparsable_client_lua_stays_silent(self):
        # `drawColor?[1]` used to stand in for unparsable Lua here, but it is
        # CfxLua safe indexing (qb-target ships it); '@' is no Lua token.
        lua = OPEN_LUA % "type = 'open'" + "\nlocal x = drawColor@[1]\n"
        js = "'use strict';\nwindow.addEventListener('message', (e) => { switch (e.data.type) { case 'open': break; } });"
        result = ss.analyse(resource(lua, js), "Standalone")
        self.assertEqual([f for f in result["findings"] if f["stage"] == "nui"], [])
        self.assertIn("could not be analysed", result["nui"]["note"])


# ─── B: nui-callback-missing ─────────────────────────────────────────────────

LISTEN = "window.addEventListener('message', (e) => { if (e.data.type === 'open') document.body.hidden = false; });\n"
REGISTER = "RegisterNUICallback('%s', function(_, cb) SetNuiFocus(false, false) cb({}) end)\n"
BASE_LUA = "RegisterCommand('m', function() SetNuiFocus(true, true) SendNUIMessage({ type = 'open' }) end)\n"


def callback_findings(js: str, lua_callbacks=("close",), name_line: str = "", resource_name=None, lua_extra=""):
    lua = BASE_LUA + "".join(REGISTER % c for c in lua_callbacks) + lua_extra
    return [(f[3], f[4]) for f in nui(resource(lua, "'use strict';\n" + LISTEN + js, name_line=name_line),
                                      resource_name) if f[0] == "nui-callback-missing"]


@needs_ts
class CallbackTest(unittest.TestCase):
    def test_post_forms(self):
        cases = {
            "template literal": "fetch(`https://${GetParentResourceName()}/shut`, { method: 'POST' });",
            "concatenation": "fetch('https://' + GetParentResourceName() + '/shut', { method: 'POST' });",
            "host variable": "const RES = GetParentResourceName();\nfetch(`https://${RES}/shut`);",
            "$.post": "$.post(`https://${GetParentResourceName()}/shut`, JSON.stringify({}));",
            "$.ajax": "$.ajax({ url: 'https://' + GetParentResourceName() + '/shut', type: 'POST' });",
            "helper": "function post(n, d) { return fetch(`https://${GetParentResourceName()}/${n}`, "
                      "{ method: 'POST', body: JSON.stringify(d) }); }\npost('shut', {});",
            "arrow helper": "const post = (n) => fetch('https://' + GetParentResourceName() + '/' + n);\npost('shut');",
            "helper of helper": "function post(n) { return fetch(`https://${GetParentResourceName()}/${n}`); }\n"
                                "function send(name) { return post(name); }\nsend('shut');",
            "method helper": "const api = { post(n) { return fetch(`https://${GetParentResourceName()}/${n}`); } };\n"
                             "api.post('shut');",
        }
        for name, js in cases.items():
            with self.subTest(name):
                found = callback_findings(js)
                self.assertEqual(len(found), 1, found)
                self.assertIn("'shut'", found[0][1])

    def test_registered_callbacks_are_clean(self):
        js = "fetch(`https://${GetParentResourceName()}/close`);\nfetch(`https://${GetParentResourceName()}/raw`);"
        lua = "RegisterNuiCallbackType('raw')\nAddEventHandler('__cfx_nui:raw', function(data, cb) cb({}) end)\n"
        self.assertEqual(callback_findings(js, lua_extra=lua), [])

    def test_case_mismatch_is_named(self):
        found = callback_findings("fetch(`https://${GetParentResourceName()}/close`);", lua_callbacks=("Close",))
        self.assertEqual(len(found), 1)
        self.assertIn("there is 'Close'", found[0][1])

    def test_literal_hosts(self):
        js = "fetch('https://myres/shut');\nfetch('https://qb-clothing/other');"
        found = callback_findings(js, name_line="name 'myres'")
        self.assertEqual([m.split("'")[1] for _l, m in found], ["shut"])
        # The title slug counts as the resource's own name too.
        found = callback_findings(js, resource_name="myres")
        self.assertEqual([m.split("'")[1] for _l, m in found], ["shut"])
        # Another resource's literal host is never checked.
        self.assertEqual(callback_findings("fetch('https://qb-clothing/other');"), [])

    def test_host_we_cannot_attribute_is_not_checked(self):
        self.assertEqual(callback_findings("fetch(`https://${data.res}/shut`);"), [])

    def test_computed_registration_stays_silent(self):
        lua = "for _, n in ipairs({'a', 'b'}) do RegisterNUICallback(n, function(_, cb) cb({}) end) end\n"
        self.assertEqual(callback_findings("fetch(`https://${GetParentResourceName()}/shut`);", lua_extra=lua), [])


# ─── C: nui-focus-trap ───────────────────────────────────────────────────────

POST_CLOSE = "'use strict';\n" + LISTEN + CLOSE_JS


def focus(lua: str, js: str = POST_CLOSE, html=None, extra=()):
    return [x for x in rules(resource(lua, js, html, extra)) if x[0] == "nui-focus-trap"]


class FocusTest(unittest.TestCase):
    OPEN = "RegisterCommand('m', function() SetNuiFocus(true, true) SendNUIMessage({ type = 'open' }) end)\n"

    def test_release_only_at_stop_or_startup_is_high(self):
        stop = self.OPEN + """RegisterNUICallback('close', function(_, cb) cb({}) end)
AddEventHandler('onResourceStop', function() SetNuiFocus(false, false) end)
"""
        startup = self.OPEN + """RegisterNUICallback('close', function(_, cb) cb({}) end)
CreateThread(function()
    SetNuiFocus(false, false)
    while true do Wait(500) end
end)
"""
        for name, lua in (("stop", stop), ("startup", startup)):
            with self.subTest(name):
                found = nui(resource(lua, POST_CLOSE))
                self.assertIn(("nui-focus-trap", "high"), [(r, s) for r, s, *_ in found])
                self.assertIn("resource stop / at startup",
                              [m for r, *_x, m in found if r == "nui-focus-trap"][0])

    @needs_ts
    def test_release_in_a_callback_the_page_never_posts(self):
        lua = self.OPEN + "RegisterNUICallback('closeUI', function(_, cb) SetNuiFocus(false, false) cb({}) end)\n"
        found = [m for r, _s, _f, _l, m in nui(resource(lua, POST_CLOSE)) if r == "nui-focus-trap"]
        self.assertEqual(len(found), 1)
        self.assertIn("RegisterNUICallback('closeUI'), which the page never posts to (it posts 'close')", found[0])

    def test_reachable_releases_are_clean(self):
        cases = {
            "posted callback via a local function": """local function closeUI() SetNuiFocus(false, false) end
RegisterNUICallback('close', function(_, cb) closeUI() cb({}) end)""",
            "command": "RegisterCommand('closemenu', function() SetNuiFocus(false, false) end)",
            "toggle": "local open = false\nRegisterCommand('t', function() open = not open SetNuiFocus(open, open) end)",
            "thread loop": "CreateThread(function() while true do if IsControlJustPressed(0, 177) then "
                           "SetNuiFocus(false, false) end Wait(0) end end)",
            "function passed as a value": "local function closeMenu() SetNuiFocus(false, false) end\n"
                                          "ESX.UI.Menu.RegisterType('list', function() end, closeMenu)",
            "member function": """local Menu = {}
function Menu:Close() SetNuiFocus(false, false) end
RegisterNUICallback('close', function(_, cb) Menu:Close() cb({}) end)""",
            "table-constructor member": """Modeler = { CloseMenu = function(self) SetNuiFocus(false, false) end }
RegisterNUICallback('close', function(_, cb) Modeler:CloseMenu() cb({}) end)""",
            "callback handed to another resource": "lib.addKeybind({ name = 'x', onPressed = function() "
                                                   "SetNuiFocus(false, false) end })",
            "export": "exports('Close', function() SetNuiFocus(false, false) end)",
        }
        for name, extra in cases.items():
            with self.subTest(name):
                self.assertEqual(focus(self.OPEN + extra + "\n"), [])

    @needs_ts
    def test_unknown_page_scripts_mean_every_callback_counts(self):
        lua = self.OPEN + "RegisterNUICallback('hideAll', function(_, cb) SetNuiFocus(false, false) cb({}) end)\n"
        self.assertTrue(focus(lua))       # the page's own script never posts 'hideAll'
        html = PAGE % ('<script src="bundle.js"></script>' + SCRIPT)
        bundle = [{"name": "html/bundle.js", "content": "!function(){" + "var a=1;" * 200 + "}();"}]
        self.assertEqual(focus(lua, html=html, extra=bundle), [])
        dynamic = POST_CLOSE + "\nfunction post(n) { fetch(`https://${GetParentResourceName()}/${n}`); }\n" \
                               "post(window.which);"
        self.assertEqual(focus(lua, js=dynamic), [])

    def test_unresolvable_root_stays_silent(self):
        lua = self.OPEN + "RegisterCommand('closemenu', Handlers.close)\n"
        self.assertEqual(focus(lua), [])

    def test_no_release_anywhere(self):
        found = [m for r, _s, _f, _l, m in nui(resource(self.OPEN, POST_CLOSE)) if r == "nui-focus-trap"]
        self.assertEqual(len(found), 1)
        self.assertIn("no SetNuiFocus(false, false) anywhere", found[0])

    def test_no_ui_page_no_check(self):
        files = [{"name": "fxmanifest.lua", "content": "fx_version 'cerulean'\ngame 'gta5'\nclient_script 'client.lua'"},
                 {"name": "client.lua", "content": self.OPEN}]
        result = ss.analyse(files, "Standalone")
        self.assertEqual([f for f in result["findings"] if f["stage"] == "nui"], [])
        self.assertEqual(result["nui"]["status"], "skipped")


# ─── D: nui-undeclared-identifier ────────────────────────────────────────────

def undeclared(js: str, html: str = None, extra=(), checked: bool = True):
    """(line, message) of nui-undeclared-identifier findings. With `checked`
    the page must really have been analysed (no "not checked" note), so an
    empty result is never a skipped page."""
    result = ss.analyse(resource("-- no lua", js, html, extra), "Standalone")
    if checked:
        assert "not checked" not in result["nui"]["note"].replace("not loaded by any HTML page, not checked", ""), \
            result["nui"]["note"]
    return [(f["line"], f["message"]) for f in result["findings"] if f["rule"] == "nui-undeclared-identifier"]


def undeclared_names(js: str, **kw) -> "list[str]":
    return [m.split("`")[1] for _l, m in undeclared(js, **kw)]


@needs_ts
class ScopeTest(unittest.TestCase):
    def test_scope_cases(self):
        cases = {   # source -> undeclared names reported
            "another function's local": ("'use strict';\nfunction a(d) { var job = d.job; }\n"
                                         "function b() { return job; }", ["job"]),
            "var hoisting": ("function f() { x = 1; var x; return x; }", []),
            "function hoisting": ("go();\nfunction go() { return 1; }", []),
            "let is block scoped": ("'use strict';\nfunction f() { { let t = 1; } return t; }", ["t"]),
            "Annex B function in block (sloppy)": ("function f() { if (1) { function g() {} } return g; }", []),
            "function in block (strict)": ("'use strict';\nfunction f() { if (1) { function g() {} } return g; }",
                                           ["g"]),
            "parameters, defaults, destructuring": ("function f({ a, b: [c] }, d = a, ...rest) "
                                                     "{ return a + c + d + rest.length; }", []),
            "default referencing undeclared": ("function f(a = missing) { return a; }", ["missing"]),
            "catch parameter": ("try { x(); } catch ({ message }) { console.log(message); }\nfunction x() {}", []),
            "for heads": ("for (const k of [1]) { k; }\nfor (var i in {}) { i; }\nfor (let j = 0; j < 1; j++) j;",
                          []),
            "named function expression": ("const f = function self(n) { return n ? self(n - 1) : 0; };", []),
            "arguments": ("function f() { return arguments.length; }", []),
            "class members": ("class A { x = 1; static #p = 2; m() { return this.x + A.#p; } "
                              "static { const y = 1; } }\nnew A();", []),
            "labels": ("outer: for (let i = 0; i < 2; i++) { for (;;) { break outer; } }", []),
            "member and object keys are not references": ("const o = { notAVar: 1 };\no.alsoNot = o.nope;", []),
            "shorthand property reads": ("'use strict';\nconst o = { ghost };", ["ghost"]),
            "typeof never throws": ("if (typeof Foo !== 'undefined') { Foo.bar(); }", []),
            "sloppy write creates a global": ("function f() { counter = 1; }\nfunction g() { return counter; }", []),
            "strict write throws": ("'use strict';\nfunction f() { counter = 1; }", ["counter"]),
            "compound assignment reads first": ("function f() { total += 1; }", ["total"]),
            "window property": ("window.App = {};\nfunction f() { return App; }", []),
            "browser and NUI globals": ("requestAnimationFrame(() => localStorage.getItem('x'));\n"
                                        "structuredClone({});\nGetParentResourceName();", []),
            "one finding per name": ("'use strict';\nfunction f() { return [nope, nope]; }\n"
                                     "function g() { return nope; }", ["nope"]),
        }
        for name, (js, expected) in cases.items():
            with self.subTest(name):
                self.assertEqual(undeclared_names(js), expected)

    def test_message_names_the_owner(self):
        found = undeclared("'use strict';\nfunction render(d) {\n  var job = d.job;\n}\n"
                           "function fillPauseInfo() {\n  return job;\n}")
        self.assertEqual(found[0][0], 6)
        self.assertIn("`job` is not declared in fillPauseInfo() — it is a local of render() (line 3); "
                      "under 'use strict' this throws ReferenceError.", found[0][1])

    def test_page_assembly(self):
        two = PAGE % '<script src="lib.js"></script><script src="script.js"></script>'
        lib = [{"name": "html/lib.js", "content": "function helper() { return 1; }\nconst CONFIG = {};"}]
        self.assertEqual(undeclared_names("helper(); CONFIG.x;", html=two, extra=lib), [])
        ids = '<!DOCTYPE html><html><body><div id="panel"></div>' + SCRIPT + "</body></html>"
        self.assertEqual(undeclared_names("panel.hidden = true;", html=ids), [])
        inline = ('<!DOCTYPE html>\n<html>\n<body>\n<script>\nvar ok = 1;\nmissingThing();\n</script>\n'
                  + SCRIPT + "</body></html>")
        found = undeclared("ok;", html=inline)
        self.assertEqual(found[0][0], 6)                       # the HTML file's own line
        self.assertIn("missingThing", found[0][1])
        nui_scheme = PAGE % '<script src="nui://myres/html/lib.js"></script><script src="script.js"></script>'
        self.assertEqual(undeclared_names("helper();", html=nui_scheme, extra=lib), [])

    def test_modules(self):
        html = PAGE % ('<script type="module" src="mod.js"></script>' + SCRIPT)
        mod = [{"name": "html/mod.js", "content": "import { a as b } from './x.js';\nconst hidden = b;\n"
                                                  "export function f() { return hidden; }"},
               {"name": "html/x.js", "content": "export const a = 1;\n"}]
        self.assertEqual(undeclared_names("hidden;", html=html, extra=mod), ["hidden"])

    def test_libraries(self):
        cdn = PAGE % ('<script src="https://code.jquery.com/jquery-3.7.1.min.js"></script>' + SCRIPT)
        self.assertEqual(undeclared_names("$('#app').hide(); jQuery.noop();", html=cdn), [])
        unknown = PAGE % ('<script src="https://cdn.example.com/widget.js"></script>' + SCRIPT)
        files = resource("-- no lua", "nope();", unknown)
        result = ss.analyse(files, "Standalone")
        self.assertEqual([f for f in result["findings"] if f["rule"] == "nui-undeclared-identifier"], [])
        self.assertIn("whose globals are unknown", result["nui"]["note"])
        vendored = PAGE % ('<script src="helpers.min.js"></script>' + SCRIPT)
        lib = [{"name": "html/helpers.min.js", "content": "function fmt(n){return n}var Q=1;undeclaredInLib();"}]
        self.assertEqual(undeclared_names("fmt(Q);", html=vendored, extra=lib), [])
        umd = PAGE % ('<script src="vue.global.js"></script>' + SCRIPT)
        vue = [{"name": "html/vue.global.js",
                "content": "(function(g,f){typeof exports==='object'?module.exports=f():g.Vue=f()})(this,"
                           "function(){return {}});"}]
        self.assertEqual(undeclared_names("Vue.createApp({});", html=umd, extra=vue), [])
        unknown_umd = PAGE % ('<script src="thing.js"></script>' + SCRIPT)
        thing = [{"name": "html/thing.js", "content": "(function(g,f){if(typeof define==='function'&&define.amd)"
                                                      "define(f);else g.Thing=f()})(this,function(){});"}]
        result = ss.analyse(resource("-- no lua", "Thing.go();", unknown_umd, thing), "Standalone")
        self.assertIn("defines unknown globals", result["nui"]["note"])

    def test_not_nui_code_is_not_checked(self):
        orphan = [{"name": "web/vite.config.js", "content": "export default { plugins: [undeclaredPlugin] };"}]
        found = undeclared("'use strict';", extra=orphan)
        self.assertEqual(found, [])
        result = ss.analyse(resource("-- no lua", "'use strict';", extra=orphan), "Standalone")
        self.assertIn("not loaded by any HTML page, not checked: web/vite.config.js", result["nui"]["note"])
        runtime = [{"name": "client.js", "content": "on('x', () => emitNet('y'));"}]
        files = resource("-- no lua", "'use strict';", extra=runtime)
        files[0]["content"] += "client_script 'client.js'\n"
        self.assertEqual([f for f in nui(files) if f[0] == "nui-undeclared-identifier"], [])

    def test_pages_that_cannot_be_judged_are_skipped(self):
        for name, js, note in (("with", "with (obj) { x; }", "uses with/eval"),
                               ("eval", "eval('x'); nope;", "uses with/eval"),
                               ("syntax", "function (", "does not parse")):
            with self.subTest(name):
                result = ss.analyse(resource("-- no lua", js), "Standalone")
                self.assertEqual([f for f in result["findings"] if f["rule"] == "nui-undeclared-identifier"], [])
                self.assertIn(note, result["nui"]["note"])
        missing = PAGE % '<script src="gone.js"></script><script src="script.js"></script>'
        result = ss.analyse(resource("-- no lua", "nope();", missing), "Standalone")
        self.assertIn("not in the resource", result["nui"]["note"])


# ─── review regressions: forms the analysis must read or stay silent on ──────
# Each case is a working UI (checked in a browser by the review) that an
# earlier version reported as broken, or a broken one it missed; every clean
# case has a control that is still reported, so "clean" never means "skipped".

RELEASE_IN_CLOSE = FocusTest.OPEN + REGISTER % "close"


def focus_msgs(lua: str, js: str, html=None, extra=()):
    return [m for r, _s, _f, _l, m in nui(resource(lua, js, html, extra)) if r == "nui-focus-trap"]


@needs_ts
class PostFormsTest(unittest.TestCase):
    """fp-post-url-forms / focus-trap-indirect-post-url: a post whose URL is a
    variable, a builder's result, a helper's URL parameter, an XHR or http://
    is a post; a URL that cannot be read makes every callback count."""

    CASES = {
        "URL in a const inside the helper": """function post(name, data) {
    const url = `https://${GetParentResourceName()}/${name}`;
    return fetch(url, { method: 'POST', body: JSON.stringify(data || {}) });
}
document.addEventListener('keyup', (e) => { if (e.key === 'Escape') post('%s'); });""",
        "helper taking the whole URL": """function nuiFetch(url, data) { return fetch(url, { method: 'POST', body: '{}' }); }
document.addEventListener('keyup', (e) => {
    if (e.key === 'Escape') nuiFetch(`https://${GetParentResourceName()}/%s`);
});""",
        "URL builder": """const RES = GetParentResourceName();
function nuiUrl(n) { return `https://${RES}/${n}`; }
function closeUI() { fetch(nuiUrl('%s'), { method: 'POST', body: '{}' }); }
document.onkeyup = (e) => { if (e.key === 'Escape') closeUI(); };""",
        "base-URL template": """const base = `https://${GetParentResourceName()}`;
document.onkeyup = (e) => { if (e.key === 'Escape') fetch(`${base}/%s`, { method: 'POST' }); };""",
        "base-URL concatenation": """const base = 'https://' + GetParentResourceName();
document.onkeyup = (e) => { if (e.key === 'Escape') fetch(base + '/%s', { method: 'POST' }); };""",
        "XMLHttpRequest": """function closeUI() {
    const xhr = new XMLHttpRequest();
    xhr.open('POST', `https://${GetParentResourceName()}/%s`, true);
    xhr.send('{}');
}
document.onkeyup = (e) => { if (e.key === 'Escape') closeUI(); };""",
        "http:// with $.post": """var resource = GetParentResourceName();
function closeUI() { var u = 'http://' + resource + '/%s'; $.post(u, '{}'); }
document.onkeyup = function (e) { if (e.which == 27) closeUI(); };""",
        "http:// template": """document.onkeyup = (e) => {
    if (e.key === 'Escape') fetch(`http://${GetParentResourceName()}/%s`, { method: 'POST' });
};""",
        "$.ajax(url, settings)": """function closeUI() { $.ajax(`https://${GetParentResourceName()}/%s`, { type: 'POST' }); }
document.onkeyup = (e) => { if (e.key === 'Escape') closeUI(); };""",
        "$.ajax({ url }) shorthand": """function closeUI() {
    const url = 'https://' + GetParentResourceName() + '/%s';
    $.ajax({ url, type: 'POST', data: '{}' });
}
document.onkeyup = (e) => { if (e.key === 'Escape') closeUI(); };""",
    }
    JQ = PAGE % ('<script src="nui://game/ui/jquery.js"></script>' + SCRIPT)

    def test_url_forms_are_posts(self):
        for name, js in self.CASES.items():
            with self.subTest(name):
                self.assertEqual(focus_msgs(RELEASE_IN_CLOSE, LISTEN + js % "close", self.JQ), [])
                # Control: the same form posting another name is read, so the stranded close is reported.
                found = focus_msgs(RELEASE_IN_CLOSE, LISTEN + js % "other", self.JQ)
                self.assertEqual(len(found), 1, found)
                self.assertIn("(it posts 'other')", found[0])

    def test_url_forms_feed_the_callback_check(self):
        lua = BASE_LUA + REGISTER % "close"
        for name, js in self.CASES.items():
            with self.subTest(name):
                found = [(f[3], f[4]) for f in nui(resource(lua, LISTEN + js % "closeMenu", self.JQ))
                         if f[0] == "nui-callback-missing"]
                self.assertEqual(len(found), 1, found)
                self.assertIn("'closeMenu'", found[0][1])

    def test_unreadable_url_means_every_callback_counts(self):
        for js in ("fetch(window.target, { method: 'POST' });", "fetch(makeUrl(), { method: 'POST' });",
                   "function go(u) { fetch(u); }\ngo(window.target);",
                   # The URL comes from $.ajaxSetup: $.ajax({ type }) posts to it.
                   "$.ajaxSetup({ url: `https://${GetParentResourceName()}/close` });\n$.ajax({ type: 'POST' });"):
            with self.subTest(js):
                self.assertEqual(focus_msgs(RELEASE_IN_CLOSE, LISTEN + js), [])
        # A literal that is no callback URL is not a post: the stranded close is still reported.
        self.assertTrue(focus_msgs(RELEASE_IN_CLOSE, LISTEN + "fetch('config.json').then((r) => r.json());"))


@needs_ts
class UnseenCodeTest(unittest.TestCase):
    """focus-trap-orphan-scripts / fp-focus-posted-set-incomplete /
    fp-html-regex-comments-unquoted: posts from markup handlers, imported
    modules, unquoted <script src>, loaders and unread JS."""

    POST_JS = ("function post(name, data) {\n    return fetch(`https://${GetParentResourceName()}/${name}`, "
               "{ method: 'POST', body: JSON.stringify(data || {}) });\n}\n")

    def test_unquoted_src_and_type(self):
        js = LISTEN + CLOSE_JS
        for tag in ('<script src=script.js></script>', '<script defer src=script.js type=text/javascript></script>',
                    '<script type="text/ecmascript" src="script.js"></script>'):
            with self.subTest(tag):
                self.assertEqual(focus_msgs(RELEASE_IN_CLOSE, js, PAGE % tag), [])
        self.assertTrue(focus_msgs(RELEASE_IN_CLOSE, LISTEN + CLOSE_JS.replace("/close", "/other"),
                                   PAGE % '<script src=script.js></script>'))

    def test_imported_modules_are_read(self):
        html = PAGE % '<script type="module" src="main.js"></script>'
        main = ("import { closeUi } from './ui.js';\n" + LISTEN +
                "document.addEventListener('keydown', (ev) => { if (ev.key === 'Escape') closeUi(); });\n")
        for name in ("close", "other"):
            ui = [{"name": "html/main.js", "content": main},
                  {"name": "html/ui.js", "content": "export function closeUi() { fetch(`https://${"
                                                    f"GetParentResourceName()}}/{name}`, {{ method: 'POST' }}); }}\n"}]
            with self.subTest(name):
                found = focus_msgs(RELEASE_IN_CLOSE, None, html, ui)
                self.assertEqual(bool(found), name == "other", found)
        inline = PAGE % ("<script type=\"module\">import { closeUi } from './ui.js'; "
                         "document.onkeyup = () => closeUi();</script>")
        ui = [{"name": "html/ui.js", "content": "export function closeUi() { fetch(`https://${"
                                               "GetParentResourceName()}/close`); }\n"}]
        self.assertEqual(focus_msgs(RELEASE_IN_CLOSE, None, inline, ui), [])

    def test_handler_attributes_post(self):
        btn = PAGE % ('<button class="x" onclick="post(\'%s\')">&times;</button>' + SCRIPT)
        vue = PAGE % ('<button @click="post(&quot;%s&quot;)">Close</button>' + SCRIPT)
        for name, html in (("onclick", btn), ("vue @click", vue)):
            with self.subTest(name):
                self.assertEqual(focus_msgs(RELEASE_IN_CLOSE, LISTEN + self.POST_JS, html % "close"), [])
                found = [f for f in nui(resource(BASE_LUA + REGISTER % "close", LISTEN + self.POST_JS,
                                                 html % "shut")) if f[0] == "nui-callback-missing"]
                self.assertEqual(len(found), 1)
                self.assertEqual(found[0][2], "html/index.html")
                self.assertIn("'shut'", found[0][4])
        markup = self.POST_JS + LISTEN + ("document.getElementById('app').innerHTML = "
                                          "'<button onclick=\"post(\\'close\\')\">x</button>';\n")
        self.assertEqual(focus_msgs(RELEASE_IN_CLOSE, markup), [])
        computed = self.POST_JS + LISTEN + ("const items = ['a'];\nitems.forEach((it, i) => { "
                                            "document.body.innerHTML += `<b onclick=\"post('${it}')\">x</b>`; });\n")
        self.assertEqual(focus_msgs(RELEASE_IN_CLOSE, computed), [])

    def test_code_the_scanner_cannot_read(self):
        loader = PAGE % ('<script>var s = document.createElement("script"); s.src = "script.js"; '
                         'document.head.appendChild(s);</script>')
        self.assertEqual(focus_msgs(RELEASE_IN_CLOSE, LISTEN + CLOSE_JS, loader), [])
        babel = PAGE % ('<script type="text/babel">ReactDOM.render(<App/>, root);</script>' + SCRIPT)
        self.assertEqual(focus_msgs(RELEASE_IN_CLOSE, LISTEN + CLOSE_JS.replace("/close", "/other"), babel), [])
        orphan = [{"name": "html/extra.js", "content": "fetch(`https://${GetParentResourceName()}/close`);"}]
        self.assertEqual(focus_msgs(RELEASE_IN_CLOSE, LISTEN + CLOSE_JS.replace("/close", "/other"), None,
                                    orphan), [])
        # Nothing releases focus at all: still reported, however much is unknown.
        self.assertTrue(focus_msgs(FocusTest.OPEN, LISTEN + CLOSE_JS, loader))

    def test_commented_out_script_never_runs(self):
        html = ('<!DOCTYPE html><html><body><div id="app"></div>\n'
                '<!-- <script>DebugPanel.init({ verbose: true });</script> -->\n' + SCRIPT + '</body></html>')
        self.assertEqual(undeclared_names("app.hidden = true;", html=html), [])
        control = html.replace("<!-- <script>", "<script>").replace("</script> -->", "</script>")
        self.assertEqual(undeclared_names("app.hidden = true;", html=control), ["DebugPanel"])


class ComputedCallbackTest(unittest.TestCase):
    """focus-trap-nonliteral-callback-names / fp-focus-computed-callback-name."""

    def test_computed_registrations_are_close_paths(self):
        cases = {
            "loop over names": """for _, name in ipairs({ 'close', 'exit' }) do
    RegisterNUICallback(name, function(_, cb) %s cb('ok') end)
end""",
            "named handler in a loop": """local function closeUi(_, cb) %s cb({}) end
for _, name in ipairs({ 'close', 'escape' }) do RegisterNUICallback(name, closeUi) end""",
            "name from Config": "RegisterNUICallback(Config.CloseCallback, function(_, cb) %s cb({}) end)",
            "helper with a literal name": """local function on(name, fn) RegisterNUICallback(name, fn) end
on('close', function(_, cb) %s cb('ok') end)""",
            "handlers table": """local handlers = { close = function(_, cb) %s cb('ok') end }
for name, fn in pairs(handlers) do RegisterNUICallback(name, fn) end""",
            "wrapper calling fn": """local function nuiCb(name, fn)
    RegisterNUICallback(name, function(data, cb) fn(data) cb('ok') end)
end
nuiCb('close', function() %s end)""",
        }
        for name, lua in cases.items():
            with self.subTest(name):
                self.assertEqual(focus(FocusTest.OPEN + lua % "SetNuiFocus(false, false)" + "\n"), [])
                if name == "handlers table":
                    continue     # `fn` is a loop variable: which function it is cannot be told — silent
                # Control: the same registration that releases nothing is still a trap.
                self.assertTrue(focus(FocusTest.OPEN + lua % "SendNUIMessage({ type = 'close' })" + "\n"))


@needs_ts
class ClientJsTest(unittest.TestCase):
    """callback-missing-js-client / fp-callback-registered-in-client-js."""

    def files(self, client_js: str, page_js: str, lua: str = FocusTest.OPEN):
        files = resource(lua, LISTEN + page_js)
        files[0]["content"] = files[0]["content"].replace("client_scripts { 'client.lua' }",
                                                          "client_scripts { 'client.lua', 'client.js' }")
        return files + [{"name": "client.js", "content": client_js}]

    def test_js_runtime_registrations_count(self):
        page = "fetch(`https://${GetParentResourceName()}/saveLayout`, { method: 'POST' });\n"
        for name, cjs in {
            "RegisterNuiCallbackType + on": "RegisterNuiCallbackType('saveLayout');\n"
                                            "on('__cfx_nui:saveLayout', (data, cb) => cb({ ok: true }));",
            "RegisterNuiCallback": "RegisterNuiCallback('saveLayout', (data, cb) => cb({ ok: true }));",
        }.items():
            with self.subTest(name):
                self.assertEqual([r for r, _s in rules(self.files(cjs, page)) if r == "nui-callback-missing"], [])
        other = self.files("RegisterNuiCallback('other', (d, cb) => cb({}));", page)
        self.assertIn("nui-callback-missing", [r for r, _s in rules(other)])
        computed = self.files("for (const n of ['saveLayout']) RegisterNuiCallback(n, (d, cb) => cb({}));", page)
        self.assertEqual([r for r, _s in rules(computed) if r == "nui-callback-missing"], [])

    def test_js_side_focus_release_is_not_judged(self):
        cjs = "RegisterNuiCallback('close', (d, cb) => { SetNuiFocus(false, false); cb({}); });"
        files = self.files(cjs, CLOSE_JS)
        result = ss.analyse(files, "Standalone")
        self.assertEqual([f for f in result["findings"] if f["stage"] == "nui"], [])
        self.assertIn("calls SetNuiFocus", result["nui"]["note"])


@needs_ts
class DispatchFormsTest(unittest.TestCase):
    """message-early-return-default, message-dispatch-forms,
    fp-message-handler-map-incremental, fp-message-event-data-to-unknown,
    nested-type-styling-medium, fp-listener-name-collision."""

    def found(self, lua_fields: str, js: str, extra_lua: str = ""):
        lua = OPEN_LUA % lua_fields + extra_lua
        return [(s, m) for r, s, _f, _l, m in nui(resource(lua, "'use strict';\n" + js + CLOSE_JS))
                if r == "nui-message-unhandled"]

    def test_early_return_then_default(self):
        listener = """const app = document.body;
window.addEventListener('message', (e) => {
    if (e.data.type === 'hide') { app.style.display = 'none'; return; }
    %s
});"""
        self.assertEqual(self.found("type = 'show', text = 'hi'",
                                    listener % "app.style.display = 'block'; app.textContent = e.data.text;"), [])
        self.assertEqual(self.found("type = 'show'", listener % "if (e.data.type === 'ping') { return; }\n"
                                                                "    app.style.display = 'block';"), [])
        for rest in ("if (e.data.type === 'ping') { app.title = 'p'; return; }",   # only more dispatch
                     "console.log('unknown', e.data);"):                           # no real work
            with self.subTest(rest):
                self.assertEqual([s for s, _m in self.found("type = 'show'", listener % rest)], ["high"])
        no_exit = listener.replace("return; }", "}") % "app.style.display = 'block';"
        self.assertEqual([s for s, _m in self.found("type = 'show'", no_exit)], ["high"])

    def test_handler_maps_filled_later(self):
        cases = {
            "member assignment": "const handlers = {};\nhandlers.%s = () => { document.body.hidden = false; };",
            "string key": "const handlers = {};\nhandlers['%s'] = () => { document.body.hidden = false; };",
            "Object.assign": "const handlers = {};\nObject.assign(handlers, { %s() { document.body.hidden = false; } });",
        }
        listener = """
window.addEventListener('message', (event) => {
    const handler = handlers[event.data.action];
    if (handler) handler(event.data);
});"""
        for name, decl in cases.items():
            with self.subTest(name):
                self.assertEqual(self.found("action = 'open'", decl % "open" + listener), [])
                self.assertEqual([s for s, _m in self.found("action = 'open'", decl % "other" + listener)], ["high"])
        for name, decl in {"spread": "const base = { open() {} };\nconst handlers = { ...base, close() {} };",
                           "computed key": "const handlers = {};\nfor (const k of ['open']) handlers[k] = () => {};",
                           "handed to other code": "const handlers = {};\nregister(handlers);"}.items():
            with self.subTest(name):
                self.assertEqual(self.found("action = 'open'", decl + listener), [])

    def test_membership_forms(self):
        cases = {
            "indexOf !== -1": "if (['%s', 'show'].indexOf(d.action) !== -1) { open(); }",
            "indexOf >= 0": "if (['%s'].indexOf(d.action) >= 0) { open(); }",
            "~indexOf": "if (~['%s'].indexOf(d.action)) { open(); }",
            "includes on a constant": "if (OPENERS.includes(d.action)) { open(); }",
            "Set.has": "if (new Set(['%s']).has(d.action)) { open(); }",
            "constant compared": "if (d.action === OPEN) { open(); }",
        }
        for name, cond in cases.items():
            with self.subTest(name):
                for value, expected in (("open", []), ("other", ["high"])):
                    js = (f"const OPENERS = ['{value}'];\nconst OPEN = '{value}';\nfunction open() {{}}\n"
                          "window.addEventListener('message', (e) => { const d = e.data;\n    "
                          + cond.replace("%s", value) + "\n    if (d.action === 'hide') { open(); }\n});")
                    self.assertEqual([s for s, _m in self.found("action = 'open'", js)], expected, value)
        for cond in ("if (d.action.startsWith('op')) { open(); }", "if (/^op/.test(d.action)) { open(); }",
                     "if (d.action === window.current) { open(); }",
                     "if (d.action.toLowerCase() === 'open') { open(); }",
                     "const isOpen = ['open'].includes(d.action);\n    if (isOpen) { open(); }"):
            with self.subTest(cond):
                js = ("function open() {}\nwindow.addEventListener('message', (e) => { const d = e.data;\n    "
                      + cond + "\n    if (d.action === 'hide') { open(); }\n});")
                self.assertEqual(self.found("action = 'open'", js), [])
        guard = ("function open() {}\nwindow.addEventListener('message', (e) => { const d = e.data;\n"
                 "    if (!d || typeof d.action !== 'string') return;\n    if (d.action === 'hide') { open(); }\n});")
        self.assertEqual([s for s, _m in self.found("action = 'open'", guard)], ["high"])

    def test_event_and_payload_handed_on(self):
        menu = """const Menu = { handle(msg) { switch (msg.type) { case 'open': document.body.hidden = false; break; } } };
window.addEventListener('message', (event) => {
    if (event.data.type === 'notify') return;
    Menu.handle(event.data);
});"""
        self.assertEqual(self.found("type = 'open'", menu), [])
        two = """window.addEventListener('message', (e) => { switch (e.data.action) { case 'open': show(); break; } });
function show() {}
function handleStatus(ev) { if (ev.data.type === '%s') { document.title = ev.data.value; } }
window.addEventListener('message', (e) => handleStatus(e));"""
        status = "RegisterNetEvent('hud:update', function(v) SendNUIMessage({ type = 'status', value = v }) end)\n"
        self.assertEqual(self.found("action = 'open'", two % "status", status), [])
        self.assertEqual([s for s, _m in self.found("action = 'open'", two % "other", status)], ["medium"])
        single = """function onMsg(ev) { switch (ev.data.action) { case '%s': document.body.hidden = false; break; } }
window.addEventListener('message', (e) => onMsg(e));"""
        self.assertEqual(self.found("action = 'open'", single % "open"), [])
        self.assertEqual([s for s, _m in self.found("action = 'open'", single % "other")], ["high"])

    def test_nested_styling_if_is_not_a_dispatch(self):
        lua = """RegisterNetEvent('hud:notify', function(msg) SendNUIMessage({ action = 'notify', type = 'success', text = msg }) end)
RegisterNetEvent('hud:fail', function(msg) SendNUIMessage({ action = 'notify', type = 'error', text = msg }) end)
"""
        cases = {
            "styling next to shared work": """case 'notify':
            var el = document.createElement('div');
            if (d.type === 'error') { el.className = 'err'; }
            el.textContent = d.text; document.body.appendChild(el);
            break;""",
            "icon picking": """case 'notify': {
            let icon = 'fa-check';
            if (d.type === 'error') icon = 'fa-xmark';
            if (d.type === 'warning') icon = 'fa-triangle-exclamation';
            toast(icon, d.text);
            break;
        }""",
        }
        for name, case in cases.items():
            with self.subTest(name):
                js = ("'use strict';\nfunction toast() {}\nwindow.addEventListener('message', (e) => { const d = e.data;\n"
                      "    switch (d.action) {\n        " + case + "\n    }\n});\n")
                self.assertEqual([r for r, *_x in nui(resource(lua, js)) if r == "nui-message-unhandled"], [])
        only_decl = ("'use strict';\nwindow.addEventListener('message', (e) => { const d = e.data;\n"
                     "    switch (d.action) {\n        case 'notify':\n            if (d.type === 'error') "
                     "{ document.title = d.text; }\n            const x = 1;\n            break;\n    }\n});\n")
        found = [(s, m) for r, s, _f, _l, m in nui(resource(lua, only_decl)) if r == "nui-message-unhandled"]
        self.assertEqual([s for s, _m in found], ["medium"])
        self.assertIn("type 'success'", found[0][1])

    def test_listener_names_resolve_lexically(self):
        hud = """(function () {
    function onMessage(e) { if (e.data.action === 'hud') { document.title = 'hud'; } }
    window.addEventListener('message', onMessage);
})();
"""
        menu = """(function () {
    function onMessage(e) { if (e.data.action === '%s') { document.body.hidden = false; } }
    window.addEventListener('message', onMessage);
})();
"""
        html = PAGE % '<script src="hud.js"></script><script src="script.js"></script>'
        for value, expected in (("openMenu", []), ("other", ["high"])):
            with self.subTest(value):
                files = resource(OPEN_LUA % "action = 'openMenu'", menu % value + CLOSE_JS, html,
                                 [{"name": "html/hud.js", "content": hud}])
                self.assertEqual([s for r, s, *_x in nui(files) if r == "nui-message-unhandled"], expected)


@needs_ts
class ListenerFormsTest(unittest.TestCase):
    """listener-forms-not-recognised, fp-no-listener-nonliteral-event,
    fn-document-message-listener."""

    def no_listener(self, js: str, html: str = None) -> list:
        lua = "RegisterCommand('menu', function() SendNUIMessage({ action = 'open' }) end)\n"
        return [(s, m) for r, s, _f, _l, m in nui(resource(lua, js, html)) if r == "nui-message-unhandled"]

    def test_window_listener_forms(self):
        body = "function (e) { if (e.data.action === 'open') document.body.hidden = false; }"
        jq = PAGE % ('<script src="nui://game/ui/jquery.js"></script>' + SCRIPT)
        for js in (f"self.onmessage = {body};", f"globalThis.onmessage = {body};", f"window['onmessage'] = {body};",
                   f"const NUI_EVENT = 'message';\nwindow.addEventListener(NUI_EVENT, {body});",
                   f"const w = window;\nw.onmessage = {body};"):
            with self.subTest(js):
                self.assertEqual(self.no_listener(js), [])
        inline = PAGE % ('<script type="text/ecmascript">window.addEventListener("message", ' + body + ');</script>')
        self.assertEqual(self.no_listener(None, inline), [])
        for js in ("$(window).bind('message', function (e) { if (e.originalEvent.data.action === 'open') "
                   "$('body').show(); });",
                   "$(window).on('message.hud', function (e) { if (e.originalEvent.data.action === 'open') "
                   "$('body').show(); });"):
            with self.subTest(js):
                self.assertEqual(self.no_listener(js, jq), [])
        self.assertEqual(self.no_listener(f"function on(t, fn) {{ window.addEventListener(t, fn); }}\n"
                                          f"on(window.EVT, {body});"), [])
        # <body onmessage=...> is the window's onmessage; Alpine listens with @message.window.
        for attrs in ('<body onmessage="handle(event)">', '<div x-data @message.window="handle($event)">'):
            with self.subTest(attrs):
                html = PAGE.replace("<body>", attrs) % SCRIPT
                self.assertEqual(self.no_listener("function handle(e) { document.title = e.data.action; }", html), [])
        self.assertEqual([s for s, _m in self.no_listener("function handle(e) { document.title = e.data.action; }")],
                         ["high"])

    def test_document_listener_never_receives_nui_messages(self):
        listener = ("%s.addEventListener('message', function (event) {\n"
                    "    if (event.data.action === 'open') document.getElementById('app').hidden = false;\n});\n")
        for receiver in ("document", "document.body", "document.getElementById('app')"):
            with self.subTest(receiver):
                found = self.no_listener(listener % receiver)
                self.assertEqual([s for s, _m in found], ["high"])
                self.assertIn("NUI messages are posted to the page's window", found[0][1])
        self.assertEqual(self.no_listener(listener % "document" + listener % "window"), [])
        self.assertEqual(self.no_listener("document.onmessage = function (e) {};\n" + listener % "window"), [])
        found = self.no_listener("document.onmessage = function (e) { document.title = e.data.action; };")
        self.assertEqual([s for s, _m in found], ["high"])


@needs_ts
class ScopeFormsTest(unittest.TestCase):
    """undeclared-identifier-scope-gaps, fp-window-global-forms,
    undeclared-identifier-finding-storm, fp-library-regex-overmatch,
    fp-html-regex-comments-unquoted (ids), fn-unknown-cdn-skips-page."""

    def test_declared_forms(self):
        cases = {
            "var in a bare block": "{ var x = 1; }\nconsole.log(x);",
            "var in a bare block in a function": "function f() { { var y = 2; } return y; }\nf();",
            "window['x'] =": "window['cfg'] = { a: 1 };\nfunction g() { return cfg.a; }",
            "Object.assign(window, ...)": "Object.assign(window, { helper: 1 });\nconsole.log(helper);",
            "Object.defineProperty(window, ...)": "Object.defineProperty(window, 'flag', { value: 1 });\nflag;",
            "IIFE handed window": "(function (root) { 'use strict'; root.Utils = { pct: (a, b) => a / b }; })(window);\n"
                                  "Utils.pct(50, 200);",
            "UMD-style this": "(function (g) { g.Lib = {}; })(typeof window !== 'undefined' ? window : this);\nLib;",
            "alias of window": "var root = window;\nroot.Store = {};\nStore;",
        }
        for name, js in cases.items():
            with self.subTest(name):
                self.assertEqual(undeclared_names(js), [])
        self.assertEqual(undeclared_names("'use strict';\nfunction f() { undeclaredVar = 1; }"), ["undeclaredVar"])

    def test_module_window_globals(self):
        html = PAGE % ('<script type="module">window.App = { init() {} };\nwindow.state = { open: false };\n'
                       'function t() { return state.open; }\nt();</script>' + SCRIPT)
        self.assertEqual(undeclared_names("document.addEventListener('click', () => App.init());", html=html), [])

    def test_named_elements(self):
        for html in ('<div id=panel></div>' + SCRIPT, '<form name="panel"></form>' + SCRIPT,
                     "<img name='panel'>" + SCRIPT):
            with self.subTest(html):
                self.assertEqual(undeclared_names("panel.hidden = true;", html=PAGE % html), [])
        self.assertEqual(undeclared_names("panel.hidden = true;", html=PAGE % ('<div name="panel"></div>' + SCRIPT)),
                         ["panel"])

    def test_computed_global_names_skip_the_page(self):
        result = ss.analyse(resource("-- no lua", "const k = 'cfg';\nwindow[k] = 1;\nfunction g() { return cfg; }"),
                            "Standalone")
        self.assertEqual([f for f in result["findings"] if f["rule"] == "nui-undeclared-identifier"], [])
        self.assertIn("defines globals under computed names", result["nui"]["note"])

    def test_one_finding_per_name_and_page(self):
        js = "'use strict';\n" + "\n".join(f"function f{i}() {{ return Config.v{i}; }}" for i in range(14))
        found = undeclared(js)
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0][0], 2)
        self.assertIn("`Config` is not declared in f0(), f1(), f2(), f3() and 10 more", found[0][1])
        anon = ("'use strict';\ndocument.addEventListener('DOMContentLoaded', () => {\n  const settings = {};\n});\n"
                "function setHealth() { return settings.hp; }")
        self.assertIn("it is a local of an anonymous function (line 2)", undeclared(anon)[0][1])

    def test_library_files_are_matched_exactly(self):
        libs = {
            "https://cdnjs.cloudflare.com/ajax/libs/gsap/3.12.5/Draggable.min.js": {"Draggable"},
            "https://cdn.jsdelivr.net/npm/gsap@3.12.5/dist/Flip.min.js": {"Flip"},
            "https://unpkg.com/preact@10.19.3/dist/preact.min.js": {"preact"},
            "https://unpkg.com/petite-vue@0.4.1/dist/petite-vue.iife.js": {"PetiteVue"},
            "https://cdn.jsdelivr.net/npm/chartjs-plugin-datalabels@2.2.0": {"ChartDataLabels"},
            "https://unpkg.com/react@18/umd/react.production.min.js": {"React"},
            "https://cdn.jsdelivr.net/npm/vue@3": {"Vue"},
            "https://cdn.tailwindcss.com": {"tailwind"},
            "html/js/jquery-3.6.0.min.js": {"$", "jQuery"},
        }
        for url, expected in libs.items():
            with self.subTest(url):
                self.assertEqual(js_ast.library_globals(url), expected)
        for url in ("https://cdn.jsdelivr.net/npm/gsap@3.12.5/dist/EasePack.min.js",   # a plugin not listed
                    "html/jquery.inputmask.min.js", "https://cdn.example.com/widget.js"):
            with self.subTest(url):
                self.assertIsNone(js_ast.library_globals(url))
        self.assertIn("Power2", js_ast.library_globals("https://cdn.jsdelivr.net/npm/gsap@3/dist/gsap.min.js"))
        page = PAGE % ('<script src="https://unpkg.com/preact@10.19.3/dist/preact.min.js"></script>'
                       '<script src="https://cdnjs.cloudflare.com/ajax/libs/gsap/3.12.5/Draggable.min.js"></script>'
                       + SCRIPT)
        self.assertEqual(undeclared_names("const { h } = preact;\nDraggable.create('#app');", html=page), [])
        tailwind = PAGE % ('<script src="https://cdn.tailwindcss.com"></script>' + SCRIPT)
        self.assertEqual(undeclared_names("tailwind.config = {};\nfunction r(d) { const job = d.job; return job; }\n"
                                          "function footer() { return job.grade; }", html=tailwind), ["job"])


# ─── second review round: forms the first fixes still misread ────────────────
# Runtime facts behind these cases were checked in the Chromium NUI harness
# (body.onmessage fires, document/<html>.onmessage and any element's
# addEventListener('message') never do; the helper and `this` forms run).

JQ = PAGE % ('<script src="nui://game/ui/jquery.js"></script>' + SCRIPT)
_FILLER = "".join(f"var f{i}=function(e){{return e+{i}}};" for i in range(400))
# jQuery 3's shape: an outer IIFE handed window, the globals set through the
# factory's parameter (C.$ = E), define.amd past the first 5000 characters.
JQUERY3 = ('/*! jQuery v3.6.0 | (c) OpenJS Foundation */\n!function(e,t){"use strict";"object"==typeof module&&'
           '"object"==typeof module.exports?module.exports=e.document?t(e,!0):function(e){return t(e)}:t(e)}'
           '("undefined"!=typeof window?window:this,function(C,e){"use strict";var E=function(e,t){return new '
           'E.fn.init(e,t)};' + _FILLER + '"function"==typeof define&&define.amd&&define("jquery",[],function()'
           '{return E});"undefined"==typeof e&&(C.jQuery=C.$=E),E});\n')


@needs_ts
class VendoredJqueryTest(unittest.TestCase):
    """recheck P1: a vendored jQuery 3 under any common file name is jQuery;
    under a name we cannot map, its factory-installed globals are unknown and
    the page is skipped, never reported."""

    JS = "$(function () { $('#app').show(); });\nfunction f() { return job.grade; }\n"

    def page(self, path: str) -> str:
        return PAGE % (f'<script src="{path}"></script>' + SCRIPT)

    def test_common_jquery_file_names_are_jquery(self):
        for name in ("jquery.3.6.0.min.js", "jquery_3.6.0.min.js", "jquery-latest.min.js", "jquery.min.3.6.js",
                     "jquery-3.6.0.min.js", "jquery.js", "jquery-3.7.1.slim.min.js", "jquery3.6.0.min.js"):
            with self.subTest(name):
                self.assertEqual(js_ast.library_globals("html/js/" + name), {"$", "jQuery"})
                found = undeclared_names(self.JS, html=self.page("js/" + name),
                                         extra=[{"name": "html/js/" + name, "content": JQUERY3}])
                self.assertEqual(found, ["job"])          # `$` known, the real bug still reported
        self.assertEqual(js_ast.library_globals("https://code.jquery.com/jquery-latest.min.js"), {"$", "jQuery"})
        for name in ("jquery.inputmask.min.js", "jquery.color.plugin.js", "jquery-1.2.plugin.js"):
            with self.subTest(name):
                self.assertIsNone(js_ast.library_globals("html/js/" + name))
        self.assertEqual(js_ast.library_globals("html/js/jquery-ui.min.js"), set())

    def test_unmapped_module_wrapper_skips_the_page(self):
        result = ss.analyse(resource("-- no lua", self.JS, self.page("js/vendor.min.js"),
                                     [{"name": "html/js/vendor.min.js", "content": JQUERY3}]), "Standalone")
        self.assertEqual([f for f in result["findings"] if f["rule"] == "nui-undeclared-identifier"], [])
        self.assertIn("bundled library html/js/vendor.min.js defines unknown globals", result["nui"]["note"])
        # A plain (non-wrapper) bundle is still read: its top-level names are known.
        plain = "var Helpers = {};" + "x" * 1200 + ";\n"
        self.assertEqual(undeclared_names("Helpers;\nfunction f() { return job; }", html=self.page("js/h.min.js"),
                                          extra=[{"name": "html/js/h.min.js", "content": plain}]), ["job"])


@needs_ts
class BodyListenerTest(unittest.TestCase):
    """recheck P3 + info 4: body's onmessage is the window's; document,
    <html> and any addEventListener off window never fire."""

    def messages(self, js: str, html: str = None, lua: str = None) -> list:
        lua = lua or "RegisterCommand('menu', function() SendNUIMessage({ action = 'open' }) end)\n"
        return [(s, m) for r, s, _f, _l, m in nui(resource(lua, js, html)) if r == "nui-message-unhandled"]

    def test_body_onmessage_is_the_window_listener(self):
        handler = "function onMsg(e) { if (e.data.action === 'open') document.getElementById('app').hidden = false; }\n"
        for form in ("document.body.onmessage = onMsg;", "document.querySelector('body').onmessage = onMsg;",
                     "const b = document.body;\nb.onmessage = onMsg;",
                     "document.getElementsByTagName('body')[0].onmessage = onMsg;",
                     "window.document.body.onmessage = onMsg;",
                     "Object.assign(window, { onmessage: onMsg });", "Object.assign(document.body, { onmessage: onMsg });",
                     "Object.assign(window, { onmessage(e) { onMsg(e); } });"):
            with self.subTest(form):
                self.assertEqual(self.messages(handler + form), [])
        # The body handler is the listener that is read: its empty branch is reported.
        empty = "document.body.onmessage = function (e) { switch (e.data.action) { case 'open': break; } };"
        found = self.messages(empty)
        self.assertEqual([s for s, _m in found], ["high"])
        self.assertIn("handler for it is empty", found[0][1])

    def test_receivers_that_never_fire(self):
        handler = "function (e) { if (e.data.action === 'open') document.getElementById('app').hidden = false; }"
        for form in (f"document.documentElement.onmessage = {handler};", f"document.querySelector('html').onmessage "
                     f"= {handler};", f"document.onmessage = {handler};",
                     f"document.body.addEventListener('message', {handler});"):
            with self.subTest(form):
                found = self.messages(form)
                self.assertEqual([s for s, _m in found], ["high"])
                self.assertIn("so that listener never fires", found[0][1])
        # jQuery listeners off window (jQuery is a mapped library: the page is still judged).
        for form in (f"$('body').on('message', {handler});", f"$(document).on('message', {handler});"):
            with self.subTest(form):
                found = self.messages(form, JQ)
                self.assertEqual([s for s, _m in found], ["high"])
                self.assertIn("never fires", found[0][1])
        self.assertEqual(self.messages(f"$(window).on('message', {handler});", JQ), [])

    def test_receivers_we_cannot_name_stay_silent(self):
        handler = "function (e) { if (e.data.action === 'open') document.title = 'x'; }"
        for form in (f"document.getElementById('root').onmessage = {handler};",     # <body id="root"> works
                     f"$('#root')[0].onmessage = {handler};", f"window.top.onmessage = {handler};",
                     f"Object.assign(window, handlers);\nconst handlers = {{}};",
                     f"Object.defineProperty(window, 'onmessage', {{ value: {handler} }});"):
            with self.subTest(form):
                self.assertEqual(self.messages(form), [])
        # A worker's / socket's messages are not NUI: no listener, and no wrong receiver named.
        found = self.messages(f"const w = new Worker('w.js');\nw.onmessage = {handler};")
        self.assertEqual([m for _s, m in found], ["Client Lua sends NUI messages but no page script listens for "
                                                  "window 'message' events."])


@needs_ts
class HelperCallFormsTest(unittest.TestCase):
    """recheck P4 / P5: a helper's call sites are found by what the callee
    resolves to; a helper used other than by calling it makes every callback
    count; a call matched by name alone can only quiet the focus check."""

    HELPER = "function post(n, d) { return fetch(`https://${GetParentResourceName()}/${n}`, " \
             "{ method: 'POST', body: JSON.stringify(d || {}) }); }\n"
    ESC = "document.onkeyup = (e) => { if (e.key === 'Escape') %s; };\n"

    def test_helper_forms_we_cannot_follow_quiet_the_focus_check(self):
        cases = {
            "default parameter": "function closeUi(name = 'close') { return fetch(`https://${GetParentResourceName()}/"
                                 "${name}`); }\n" + self.ESC % "closeUi()",
            ".bind": self.HELPER + "const closeIt = post.bind(null, 'close');\n" + self.ESC % "closeIt()",
            "setTimeout argument": self.HELPER + self.ESC % "setTimeout(post, 0, 'close')",
            ".call": self.HELPER + self.ESC % "post.call(null, 'close')",
            "alias": self.HELPER + "const send = post;\n" + self.ESC % "send('close')",
            "window property": self.HELPER + "window.nuiPost = post;\n" + self.ESC % "window.nuiPost('close')",
            "forEach callback": self.HELPER + self.ESC % "['close'].forEach(post)",
            "object holding the helper handed on": "const api = { post(n) { return fetch(`https://${"
                                                   "GetParentResourceName()}/${n}`); } };\nconst { post: s } = api;\n"
                                                   + self.ESC % "s('close')",
        }
        for name, js in cases.items():
            with self.subTest(name):
                self.assertEqual(focus_msgs(RELEASE_IN_CLOSE, LISTEN + js), [])
        # Control: the same helper called directly with another name is read exactly.
        found = focus_msgs(RELEASE_IN_CLOSE, LISTEN + self.HELPER + self.ESC % "post('other')")
        self.assertEqual(len(found), 1)
        self.assertIn("(it posts 'other')", found[0])

    def test_reassigned_parameter_is_not_the_posted_name(self):
        # post('Close') posts 'close': the literal at the call site is not what the URL holds.
        js = "function post(n) { n = n.toLowerCase(); return fetch(`https://${GetParentResourceName()}/${n}`); }\n" \
             + self.ESC % "post('Close')"
        self.assertEqual(callback_findings(js), [])
        self.assertEqual(focus_msgs(RELEASE_IN_CLOSE, LISTEN + js), [])

    def test_window_function_called_from_markup(self):
        helper = "window.post = function (n) { return fetch(`https://${GetParentResourceName()}/${n}`); };\n"
        html = PAGE % ("<button onclick=\"post('close')\">x</button>" + SCRIPT)
        self.assertEqual(focus_msgs(RELEASE_IN_CLOSE, helper + LISTEN, html), [])
        found = callback_findings(helper + "document.body.innerHTML = '<button onclick=\"post(\\'typo\\')\">x</button>';\n")
        self.assertEqual([m.split("'")[1] for _l, m in found], ["typo"])

    def test_default_parameter_is_the_posted_name(self):
        js = "function closeUi(name = 'closeMenu') { return fetch(`https://${GetParentResourceName()}/${name}`); }\n" \
             + self.ESC % "closeUi()"
        found = callback_findings(js)
        self.assertEqual(len(found), 1, found)
        self.assertIn("'closeMenu'", found[0][1])

    def test_imported_alias_is_the_helper(self):
        html = PAGE % '<script type="module" src="main.js"></script>'
        main = "import { post as send } from './nui.js';\n" + LISTEN
        for call, reported in (("send('close')", False), ("send('other')", True)):
            with self.subTest(call):
                found = focus_msgs(RELEASE_IN_CLOSE, None, html, [
                    {"name": "html/nui.js", "content": "export " + self.HELPER},
                    {"name": "html/main.js", "content": main + self.ESC % call}])
                self.assertEqual(len(found), int(reported), found)
                if reported:
                    self.assertIn("(it posts 'other')", found[0])

    def test_calls_resolve_by_scope_and_receiver(self):
        cases = {
            "an object's own method of the same name": "function send(n) { return fetch(`https://${"
                                                       "GetParentResourceName()}/${n}`); }\nconst ws = { send() {} };\n"
                                                       "ws.send('ping');\n",
            "a built-in's method": "function send(n) { return fetch(`https://${GetParentResourceName()}/${n}`); }\n"
                                   "const xhr = new XMLHttpRequest();\nxhr.send('ping');\n",
            "another function of the same name": "(function () { function post(n) { return fetch(`https://${"
                                                 "GetParentResourceName()}/${n}`); } })();\n"
                                                 "(function () { function post(n) { console.log(n); } post('x'); })();\n",
            "matched by name alone": "class Api { post(n) { return fetch(`https://${GetParentResourceName()}/${n}`); }"
                                     " close() { this.post('nope'); } }\n",
        }
        for name, js in cases.items():
            with self.subTest(name):
                self.assertEqual(callback_findings(js), [])
        # Controls: resolved calls are exact.
        for js in (cases["an object's own method of the same name"] + "send('typo');\n",
                   "const api = { post(n) { return fetch(`https://${GetParentResourceName()}/${n}`); } };\n"
                   "api.post('typo');\n",
                   "(function () { function post(n) { return fetch(`https://${GetParentResourceName()}/${n}`); }\n"
                   "  post('typo'); })();\n(function () { function post(n) { console.log(n); } post('x'); })();\n"):
            with self.subTest(js):
                self.assertEqual([m.split("'")[1] for _l, m in callback_findings(js)], ["typo"])
        # A name-only match still counts as a possible post for the focus check.
        js = "class Api { post(n) { return fetch(`https://${GetParentResourceName()}/${n}`); } close() " \
             "{ this.post('close'); } }\n"
        self.assertEqual(focus_msgs(RELEASE_IN_CLOSE, LISTEN + js), [])


@needs_ts
class WindowThisAndIdsTest(unittest.TestCase):
    """recheck P6 / P7: globals written through `this` where it is the
    window, and element ids an external script creates."""

    def test_this_as_window(self):
        for js in ("(function () { this.Helpers = { show() {} }; }).call(this);\nHelpers.show();",
                   "(() => { this.Util = { a: 1 }; })();\nfunction f() { return Util.a; }\nf();",
                   "(function () { this.Cfg = {}; })();\nCfg;",
                   "(function () { 'use strict'; this.Lib = {}; }).call(window);\nLib;",
                   "function init() { this.State = {}; }\ninit();\nState;"):
            with self.subTest(js):
                self.assertEqual(undeclared_names(js), [])
        # Controls: `this` that is never the window declares nothing.
        for js in ("'use strict';\nfunction init() { this.State = {}; }\nfunction f() { return State; }",
                   "class A { open() { this.Panel = {}; } }\nfunction f() { return Panel; }",
                   "const o = { open() { this.Menu = {}; } };\nfunction f() { return Menu; }"):
            with self.subTest(js):
                self.assertEqual(len(undeclared_names(js)), 1)

    def test_ids_created_by_external_scripts(self):
        for js in ("const d = document.createElement('div'); d.id = 'panel'; document.body.appendChild(d);\n"
                   "function show() { panel.hidden = false; }\nshow();",
                   "document.body.insertAdjacentHTML('beforeend', '<div id=\"tooltip\"></div>');\n"
                   "function move(x) { tooltip.style.left = x + 'px'; }\nmove(3);",
                   "const d = document.createElement('div');\nd.setAttribute('id', 'toast');\ntoast;",
                   "$('<div>').attr('id', 'menu').appendTo('body');\nmenu;"):
            with self.subTest(js):
                self.assertEqual(undeclared_names(js, html=JQ if "$(" in js else None), [])
        # Controls: a computed id, or `id = name` in code, is not an element id.
        self.assertEqual(undeclared_names("const d = document.createElement('div'); d.id = 'panel-' + 1;\n"
                                          "function show() { panel.hidden = false; }"), ["panel"])
        self.assertEqual(undeclared_names("function f(o) { let id = job\n return id; }"), ["job"])


@needs_ts
class DirectiveCodeTest(unittest.TestCase):
    """Found while verifying the second round: framework directive code
    (Alpine x-data / x-init, petite-vue v-scope / v-effect) runs but is read
    by no check — what it posts or listens for must quiet the focus and
    no-listener checks, and only then."""

    ALPINE = '<script defer src="https://cdn.jsdelivr.net/npm/alpinejs@3.13.3/dist/cdn.min.js"></script>'
    LUA = "RegisterCommand('m', function() SetNuiFocus(true, true) SendNUIMessage({ type = 'open' }) end)\n" + \
        REGISTER % "close"

    def stage(self, body: str, js: str = None) -> list:
        html = PAGE.replace('<div id="app"></div>', body) % ((SCRIPT if js is not None else "") + self.ALPINE)
        return [(r, s) for r, s, *_x in nui(resource(self.LUA, js, html))]

    def test_directive_posts_and_listeners_quiet_the_checks(self):
        body = ('<div x-data="{ open: false, close() { fetch(`https://${GetParentResourceName()}/close`); '
                'this.open = false } }" x-init="window.addEventListener(\'message\', (e) => { '
                'if (e.data.type === \'open\') open = true })" @keyup.escape.window="close()" x-show="open">x</div>')
        self.assertEqual(self.stage(body), [])
        petite = ('<div v-scope="{ open: false, close() { fetch(`https://${GetParentResourceName()}/close`) } }" '
                  'v-effect="window.onmessage = (e) => { if (e.data.type === \'open\') open = true }" '
                  '@keyup.escape="close()">x</div>')
        self.assertEqual(self.stage(petite), [])
        # A helper called from directive code: its argument is not read either.
        helper = "function post(n) { return fetch(`https://${GetParentResourceName()}/${n}`); }\n" + LISTEN
        self.assertEqual(self.stage('<div x-data="{ close() { post(\'close\') } }">x</div>', helper), [])

    def test_directives_without_posts_or_listeners_change_nothing(self):
        # x-text="message" reads a field: no listener there, so "no listener" is still reported.
        self.assertEqual(self.stage('<div x-data="{ message: \'\' }" x-text="message">x</div>'),
                         [("nui-focus-trap", "high"), ("nui-message-unhandled", "high")])
        js = LISTEN + "document.onkeyup = (e) => { if (e.key === 'Escape') " \
                      "fetch(`https://${GetParentResourceName()}/other`); };\n"
        found = [m for r, _s, _f, _l, m in nui(resource(self.LUA, js, PAGE.replace(
            '<div id="app"></div>', '<div x-data="{ open: false }" x-show="open"></div>') % (SCRIPT + self.ALPINE)))
                 if r == "nui-focus-trap"]
        self.assertEqual(len(found), 1, found)
        self.assertIn("(it posts 'other')", found[0])


# ─── stage wiring, degradation, speed ────────────────────────────────────────

class StageTest(unittest.TestCase):
    def test_without_tree_sitter_the_stage_skips_and_focus_still_runs(self):
        with mock.patch.object(js_ast, "available", return_value=False):
            report = verify_pipeline.static_report(
                load_resource(os.path.join(FIXTURES, "nui-message-unhandled", "vulnerable")), "Standalone", [], "x")
            stage = [s for s in report["stages"] if s["id"] == "nui"][0]
            self.assertEqual(stage["status"], "skipped")
            self.assertIn("tree-sitter not installed", stage["note"])
            self.assertEqual([f for f in report["findings"] if f["stage"] == "nui"], [])

            trap = verify_pipeline.static_report(
                load_resource(os.path.join(FIXTURES, "nui-focus-trap", "vulnerable")), "Standalone", [], "x")
            stage = [s for s in trap["stages"] if s["id"] == "nui"][0]
            self.assertEqual(stage["status"], "failed")
            self.assertIn("nui-focus-trap", [f["rule"] for f in trap["findings"]])
            safe = verify_pipeline.static_report(
                load_resource(os.path.join(FIXTURES, "nui-focus-trap", "safe")), "Standalone", [], "x")
            self.assertEqual([f for f in safe["findings"] if f["stage"] == "nui"], [])

    @needs_ts
    def test_stage_label_and_order(self):
        report = verify_pipeline.static_report(
            load_resource(os.path.join(FIXTURES, "nui-undeclared-identifier", "vulnerable")), "Standalone", [], "x")
        ids = [s["id"] for s in report["stages"]]
        self.assertEqual(ids, ["validation", "lint", "security", "nui", "manifest"])
        stage = report["stages"][3]
        self.assertEqual((stage["label"], stage["status"]), ("NUI wiring", "failed"))

    @needs_ts
    def test_large_page_is_fast(self):
        # ~200k characters of NUI JS and a matching Lua side (qb-phone sized).
        fns = "\n".join(f"function view{i}(d) {{ var el = document.getElementById('v{i}'); "
                        f"if (d.type === 'v{i}') {{ el.textContent = String(d.value || ''); }} "
                        f"return [1, 2, 3].map(function (x) {{ return x * {i}; }}); }}" for i in range(1200))
        listener = "window.addEventListener('message', function (e) {\n  switch (e.data.type) {\n" + \
                   "\n".join(f"    case 'v{i}': view{i}(e.data); break;" for i in range(1200)) + "\n  }\n});\n"
        js = "'use strict';\n" + fns + "\n" + listener + CLOSE_JS
        lua = OPEN_LUA % "type = 'v1'" + "\n".join(
            f"RegisterNetEvent('e{i}', function(v) SendNUIMessage({{ type = 'v{i}', value = v }}) end)"
            for i in range(1200))
        files = resource(lua, js)
        self.assertGreater(len(js), 150_000)
        start = time.perf_counter()
        result = ss._nui_wiring(files, [ss.LuaFile("client.lua", lua, "client")], ss.Manifest(files[0]["content"]),
                                None)
        elapsed = time.perf_counter() - start
        self.assertEqual(result["findings"], [])
        self.assertLess(elapsed, 2.0)


if __name__ == "__main__":
    unittest.main()
