/** The free Script Checker's rules as the page explains them — the plain-text
 * list under the tool that is the page's crawlable content. The ids and
 * severities are backend/script_checker.py's RULES (its CatalogTest and
 * tests/scriptChecker.test.mjs keep the two lists identical); the text here
 * is the visitor's version: what the rule looks for and why it matters. */
export interface CheckerRule {
  id: string;
  /** Errors stop the resource or part of it; warnings are worth a look; notes
   * are shown collapsed and not counted — official resources have them too. */
  severity: 'error' | 'warning' | 'note';
  title: string;
  text: string;
}

export const CHECKER_RULES: CheckerRule[] = [
  {
    id: 'manifest-fx-version-missing',
    severity: 'error',
    title: 'fxmanifest.lua without fx_version',
    text: "Every manifest starts with fx_version 'cerulean' (or an older version name). Without it FXServer does not load the resource at all.",
  },
  {
    id: 'manifest-game-missing',
    severity: 'error',
    title: 'fxmanifest.lua without game',
    text: "A manifest also has to say which game it is for. FiveM resources use game 'gta5'.",
  },
  {
    id: 'manifest-game-invalid',
    severity: 'error',
    title: "game 'gtav' and other wrong game names",
    text: "The game is 'gta5', 'rdr3' or 'common'. 'gtav' is a common typo that stops the resource from loading, and the checker points at the line.",
  },
  {
    id: 'manifest-file-missing',
    severity: 'error',
    title: 'A file the manifest names is not in the zip',
    text: 'Every client_script, server_script, shared_script, file and ui_page entry is matched against the files in your zip. A plain path that is not there is an error; a pattern that matches nothing is the warning below. Paste mode skips this check, since a paste is rarely the whole resource.',
  },
  {
    id: 'manifest-pattern-matches-nothing',
    severity: 'warning',
    title: 'A manifest pattern that matches no file',
    text: 'A pattern such as client/*.lua that matches nothing in the zip. FXServer loads nothing for it and says nothing, so a typo in a folder name goes unnoticed. Zip mode only.',
  },
  {
    id: 'manifest-ui-asset-not-listed',
    severity: 'error',
    title: 'NUI files not listed in files { }',
    text: 'The game only serves what files { } lists. The ui_page itself and every local script, stylesheet and image the page references have to be there, or the page loads blank.',
  },
  {
    id: 'manifest-hidden-script',
    severity: 'error',
    title: 'A script entry hidden in fxmanifest.lua',
    text: 'An entry that sits 80 or more spaces to the right of the rest of its line, or a script whose file or folder name starts with a dot. Neither shows up in an editor or a file browser, and FXServer loads both. The checker gives the line and the path, so you can open the file and decide.',
  },
  {
    id: 'backdoor-remote-code',
    severity: 'error',
    title: 'Code downloaded at runtime and run',
    text: 'Lua that compiles the response of PerformHttpRequest with load or loadstring, and JavaScript that passes what https.get, http.request or fetch brought back to eval or new Function. Whoever controls the address controls the server, which is how backdoors in leaked and tampered resources work. A request whose response is read as data (json.decode, a version number) is not reported.',
  },
  {
    id: 'backdoor-hidden-loader',
    severity: 'error',
    title: 'load, eval or a web address hidden in encoded text',
    text: 'The names a loader needs (load, loadstring, PerformHttpRequest, eval, Function, require) or a web address written as escape codes, built with string.char, split into pieces, or stored encoded (XOR, base64, hex, reversed) and decoded when the script starts. The checker decodes the name and says which one it is. Text it cannot decode is not reported.',
  },
  {
    id: 'lua-syntax-error',
    severity: 'error',
    title: 'Lua that does not compile',
    text: "Each .lua file is compiled with the real Lua 5.4 compiler, FiveM's CfxLua additions (backtick hashes, +=, ?.) included. One syntax error stops the whole resource, and you get the file and line.",
  },
  {
    id: 'lua-restricted-library',
    severity: 'error',
    title: 'io.* in a client script',
    text: "The game client has no io library, so io.open or io.read in a client script (or a shared one, which the client runs too) errors at that line. The server has a restricted io and is not reported. Matched on real code only: a comment, a string or your own local named io never counts.",
  },
  {
    id: 'lua-package-library',
    severity: 'warning',
    title: 'package.* used',
    text: "FXServer builds from before the built-in module loader have no package library. Code that reaches package.path or package.loaded needs a recent build or a loader of its own (ox_lib brings one), so it is worth a note in the README.",
  },
  {
    id: 'lua-duplicate-framework-local',
    severity: 'note',
    title: 'local QBCore or local ESX declared twice',
    text: 'Two top-level declarations of the framework object in one file: the second shadows the first and hides mistakes in how it was obtained.',
  },
  {
    id: 'nui-input-without-focus',
    severity: 'error',
    title: 'A text field with no SetNuiFocus(true, true)',
    text: 'If the HTML has an input or textarea but no client script ever calls SetNuiFocus(true, true), the field cannot be typed into: keys go to the game. Skipped when no client script was included.',
  },
  {
    id: 'save-resource-file-other-resource',
    severity: 'error',
    title: 'SaveResourceFile into another resource',
    text: "The sandbox lets a resource write only inside its own folder unless server.cfg grants add_filesystem_permission for that exact resource. Judged against the zip's folder name or the manifest's name directive.",
  },
  {
    id: 'filesystem-permission-at-runtime',
    severity: 'error',
    title: 'add_filesystem_permission from a script',
    text: 'ExecuteCommand with add_filesystem_permission does nothing at runtime: that command only works in server.cfg before the server has finished starting.',
  },
  {
    id: 'framework-mixed',
    severity: 'warning',
    title: 'ESX and QBCore calls in one resource',
    text: 'ESX. or es_extended together with QBCore., qb-core or qbx_core in the same resource, unless the code picks a framework at runtime (Config.Framework or GetResourceState). QBCore with Qbox is not reported.',
  },
  {
    id: 'framework-wrong-export',
    severity: 'error',
    title: 'A core export that does not exist',
    text: "exports['es_extended']:GetCoreObject(), exports['qb-core']:getSharedObject() and similar mix-ups error the moment the script starts.",
  },
  {
    id: 'native-unknown',
    severity: 'error',
    title: 'A call to a native that does not exist',
    text: 'SetTextProminent(true) reads like a native and is none, so the line errors in game. Every direct call to a CamelCase name is looked up in the list of GTA V and FiveM natives, their older names and the functions of your own resource, and the closest real native is suggested. A name you test first, or one that another resource or a missing file may define, is not reported.',
  },
  {
    id: 'native-wrong-side',
    severity: 'error',
    title: 'A client native in a server script, or the reverse',
    text: 'PlayerPedId and DrawMarker exist only on the client, DropPlayer only on the server. The side comes from client_scripts and server_scripts in fxmanifest.lua. Files both sides load are not judged, and neither are RedM resources.',
  },
  {
    id: 'manifest-missing-import',
    severity: 'error',
    title: 'lib or MySQL without their import',
    text: "ox_lib's lib needs '@ox_lib/init.lua' in shared_scripts and oxmysql's MySQL needs '@oxmysql/lib/MySQL.lua' in server_scripts. Without them the first call is a nil error.",
  },
  {
    id: 'manifest-undeclared-dependency',
    severity: 'note',
    title: 'An export of a resource not in dependencies',
    text: 'exports of a resource that is neither in dependencies nor checked with GetResourceState: the server may start yours first, before that export exists. Most official resources leave optional integrations undeclared, so this is a note, not a warning.',
  },
];
