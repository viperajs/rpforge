import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import {
  CHECKS_PER_HOUR, CLAUDE_CODE_COMMAND, CLAUDE_CODE_REQUEST, CURSOR_MCP_JSON, EDITOR_LASTMOD, EDITOR_LINK_LABEL,
  EDITOR_PAGE, EDITOR_PATH, EDITOR_SEO, EXTENSION_ID, LIMIT_LINE, MARKETPLACE_URL, MCP_PACKAGE, MCP_SERVER_CONFIG,
  MCP_SERVER_NAME, NPM_URL, OPEN_VSX_URL, VSCODE_URI, cursorInstallLink, editorFaqJsonLd, editorText,
} from '../src/lib/checkerEditor.ts';
import { NAV_LINKS } from '../src/lib/frame.ts';
import { PUBLIC_PATHS } from '../src/lib/routes.ts';
import { CHECKER_PATH, MAX_FILES, MAX_TOTAL_BYTES } from '../src/lib/scriptChecker.ts';

const read = (path) => readFileSync(new URL(path, import.meta.url), 'utf8');
const words = (s) => s.split(/\s+/).filter(Boolean).length;

const PAGE = read('../src/pages/CheckerEditor.tsx');
const CHECKER_PAGE = read('../src/pages/ScriptChecker.tsx');
// The clients the page describes (integrations/), read as they are in the repo.
const MCP_README = read('../../integrations/mcp/README.md');
const VSCODE_README = read('../../integrations/vscode/README.md');
const MCP_PKG = JSON.parse(read('../../integrations/mcp/package.json'));
const VSCODE_PKG = JSON.parse(read('../../integrations/vscode/package.json'));
const SECRETS = read('../../integrations/checker-client/src/secrets.ts');
const COLLECT = read('../../integrations/checker-client/src/collect.ts');
const LIMITS = read('../../integrations/checker-client/src/limits.ts');

const sentText = () => [EDITOR_PAGE.sent.intro, ...EDITOR_PAGE.sent.never, ...EDITOR_PAGE.sent.after].join(' ');
/** A `export const NAME: … = ["a", "b"]` list in a client source file. */
const stringList = (source, name) => {
  const m = new RegExp(`export const ${name}\\b[^=]*=\\s*\\[([^\\]]*)\\]`).exec(source);
  assert.ok(m, `${name} not found`);
  return [...m[1].matchAll(/"([^"]+)"/g)].map((x) => x[1]);
};

test('a public, prerendered page at /fivem-script-checker-editor', () => {
  assert.equal(EDITOR_PATH, '/fivem-script-checker-editor');
  assert.equal(EDITOR_PAGE.path, EDITOR_PATH);
  assert.ok(PUBLIC_PATHS.includes(EDITOR_PATH));
  assert.match(read('../src/App.tsx'), /<Route path="\/fivem-script-checker-editor" element=\{<CheckerEditor \/>\} \/>/);
});

test("the brief's title, a meta description of search-result length, the title as the h1", () => {
  assert.equal(EDITOR_SEO.title, 'FiveM Script Checker in VS Code, Cursor and Claude Code');
  assert.ok(EDITOR_SEO.title.length <= 60, `title is ${EDITOR_SEO.title.length} chars`);
  assert.ok(EDITOR_SEO.description.length >= 110 && EDITOR_SEO.description.length <= 160,
    `description is ${EDITOR_SEO.description.length} chars`);
  assert.equal(EDITOR_PAGE.h1, EDITOR_SEO.title);
  assert.match(read('../src/lib/seo.ts'), /\[EDITOR_PATH\]: \{ \.\.\.EDITOR_SEO, path: EDITOR_PATH \}/);
});

test('400 to 600 words of prose, the copy boxes not counted', () => {
  const n = words(editorText());
  assert.ok(n >= 400 && n <= 600, `${n} words`);
});

test('one line on what it does: the same free checks, on the right line in your editor', () => {
  assert.match(EDITOR_PAGE.lead, /^The same free checks as the Script Checker/);
  assert.match(EDITOR_PAGE.lead, /on the right line in your editor\.$/);
  assert.equal(EDITOR_PAGE.lead.split(/[.!?]\s/).length, 1, 'one sentence');
});

test('the links name the published extension and package', () => {
  assert.equal(EXTENSION_ID, `${VSCODE_PKG.publisher}.${VSCODE_PKG.name}`);
  assert.equal(MCP_PACKAGE, MCP_PKG.name);
  assert.equal(MARKETPLACE_URL, 'https://marketplace.visualstudio.com/items?itemName=rpforge.rpforge-script-checker');
  assert.equal(VSCODE_URI, 'vscode:extension/rpforge.rpforge-script-checker');
  assert.equal(OPEN_VSX_URL, 'https://open-vsx.org/extension/rpforge/rpforge-script-checker');
  assert.equal(NPM_URL, 'https://www.npmjs.com/package/rpforge-mcp');
  for (const name of ['MARKETPLACE_URL', 'VSCODE_URI', 'OPEN_VSX_URL', 'NPM_URL']) {
    assert.match(PAGE, new RegExp(`href=\\{${name}\\}`), `${name} is linked on the page`);
  }
});

test("VS Code: three steps that end in the extension's own command", () => {
  const { steps } = EDITOR_PAGE.vscode;
  assert.equal(steps.length, 3);
  assert.match(steps[0], /^Open a resource folder/);
  assert.match(steps[1], /Cmd\+Shift\+P/);
  assert.match(steps[1], /Ctrl\+Shift\+P/);
  const command = VSCODE_PKG.contributes.commands.find((c) => c.command === 'rpforge.checkResource');
  assert.equal(`${command.category}: ${command.title}`, 'RPForge: Check this resource');
  assert.ok(steps[2].includes(`"${command.category}: ${command.title}"`), steps[2]);
  // What the page says happens next is what the extension's README says.
  assert.match(VSCODE_README, /\*\*Problems\*\* panel, on the file and line/);
  assert.match(VSCODE_README, /The first time, the extension asks before anything is sent\./);
  assert.match(EDITOR_PAGE.vscode.after, /Problems panel/);
  assert.match(EDITOR_PAGE.vscode.after, /asks before anything is sent/);
  // No screenshot placeholder: the page shows a picture only when there is a real one.
  assert.doesNotMatch(PAGE + JSON.stringify(EDITOR_PAGE), /placeholder|Screenshot:/i);
});

test("Claude Code: the MCP README's command and the brief's example request, in copy boxes", () => {
  assert.equal(CLAUDE_CODE_COMMAND, 'claude mcp add rpforge -- npx -y rpforge-mcp');
  assert.ok(MCP_README.includes(CLAUDE_CODE_COMMAND));
  assert.equal(CLAUDE_CODE_REQUEST, 'Check this resource with the rpforge tool');
  assert.match(PAGE, /<CopyBox label="Terminal" text=\{CLAUDE_CODE_COMMAND\} \/>/);
  assert.match(PAGE, /<CopyBox label="Example request" text=\{CLAUDE_CODE_REQUEST\} \/>/);
  assert.match(MCP_README, /Needs Node\.js 18 or newer\./);
  assert.match(EDITOR_PAGE.claudeCode.intro, /Node\.js 18 or newer/);
});

test("Cursor: the mcp.json entry is the MCP README's, character for character", () => {
  assert.ok(MCP_README.includes(CURSOR_MCP_JSON), 'the snippet is in integrations/mcp/README.md');
  assert.deepEqual(JSON.parse(CURSOR_MCP_JSON), { mcpServers: { [MCP_SERVER_NAME]: MCP_SERVER_CONFIG } });
  assert.match(PAGE, /<CopyBox label="mcp\.json" text=\{CURSOR_MCP_JSON\} \/>/);
  assert.match(MCP_README, /`\.cursor\/mcp\.json` in a project or `~\/\.cursor\/mcp\.json` for all of them/);
  assert.match(EDITOR_PAGE.cursorMcp.intro, /\.cursor\/mcp\.json in a project/);
  assert.match(EDITOR_PAGE.cursorMcp.intro, /~\/\.cursor\/mcp\.json/);
});

// https://cursor.com/docs/context/mcp/install-links:
// cursor://anysphere.cursor-deeplink/mcp/install?name=$NAME&config=$BASE64_ENCODED_CONFIG,
// the config = base64(JSON.stringify(<the server's own object>)).
test("Add to Cursor: the install link in Cursor's documented format, carrying the same server", () => {
  const link = cursorInstallLink();
  const m = /^cursor:\/\/anysphere\.cursor-deeplink\/mcp\/install\?name=([a-z]+)&config=([A-Za-z0-9+/=%]+)$/.exec(link);
  assert.ok(m, link);
  assert.equal(m[1], MCP_SERVER_NAME);
  const config = JSON.parse(Buffer.from(decodeURIComponent(m[2]), 'base64').toString('utf8'));
  assert.deepEqual(config, MCP_SERVER_CONFIG);
  assert.deepEqual(config, JSON.parse(CURSOR_MCP_JSON).mcpServers[MCP_SERVER_NAME]);
  // Nothing a browser would read differently inside a query string.
  assert.doesNotMatch(m[2], /[+/ ]/);
  assert.match(PAGE, /href=\{cursorInstallLink\(\)\}/);
});

test('copy buttons on every code box', () => {
  const box = read('../src/components/CopyBox.tsx');
  assert.match(box, /copyToClipboard\(text\)/);
  assert.match(box, /<button type="button"/);
  assert.equal(PAGE.match(/<CopyBox /g).length, 3);
  assert.doesNotMatch(PAGE, /<pre\b/, 'no code box without its copy button');
});

test("what is sent: the client's own lists, nothing added and nothing left out", () => {
  const text = sentText();
  // The file types collect.ts reads — exactly those, and the manifest.
  const extensions = stringList(COLLECT, 'CHECKED_EXTENSIONS');
  assert.deepEqual(extensions, ['.lua', '.js', '.ts', '.html', '.json', '.sql']);
  const named = [...EDITOR_PAGE.sent.intro.matchAll(/(?<![\w.])\.(?:lua|js|ts|html|json|sql|css|cfg|md)\b/g)].map((x) => x[0]);
  assert.deepEqual([...new Set(named)].sort(), [...extensions].sort());
  assert.match(EDITOR_PAGE.sent.intro, /fxmanifest\.lua/);
  // Never sent, by name (secrets.ts secretByName).
  for (const [inSource, onPage] of [
    ['"server.cfg"', 'server.cfg'], ['".env"', '.env'], ['".env."', '.env.*'], ['".key"', '*.key'], ['".pem"', '*.pem'],
  ]) {
    assert.ok(SECRETS.includes(inSource), `secrets.ts still has ${inSource}`);
    assert.ok(text.includes(onPage), `the page names ${onPage}`);
  }
  // Never sent, by content (secrets.ts MENTION, READ_BEFORE, LICENSE_KEY):
  // a file that names either convar anywhere but in a GetConvar read, or
  // holds a license key. "Sets" was the old, narrower rule.
  const convars = /const MENTION = \/([^/]+)\/gi;/.exec(SECRETS)[1].split('|');
  assert.deepEqual(convars, ['sv_licenseKey', 'rcon_password']);
  for (const s of convars) assert.ok(text.includes(s), s);
  assert.match(SECRETS, /const READ_BEFORE = \/\\bGetConvar/);
  assert.match(SECRETS, /const LICENSE_KEY = \/\\bcfxk_/);
  assert.match(text, /names sv_licenseKey or rcon_password anywhere but in a GetConvar read, or holds a cfxk_ license key/);
  assert.doesNotMatch(text, /\bsets sv_licenseKey/);
  // Folders that are not even read (collect.ts SKIPPED_FOLDERS): exactly
  // these. A dist folder is read — a manifest can run a built script from it.
  const folders = stringList(COLLECT, 'SKIPPED_FOLDERS');
  assert.deepEqual(folders, ['node_modules', '.git', 'stream']);
  for (const f of folders) assert.ok(EDITOR_PAGE.sent.never.at(-1).includes(f), f);
  assert.doesNotMatch(text, /\bdist\b/);
  // The folder's name goes with the paths (api.ts folderPrefix); what was
  // left out is said, not promised file by file (the MCP answer names ten of a kind).
  assert.match(read('../../integrations/checker-client/src/api.ts'), /function folderPrefix\(/);
  assert.match(EDITOR_PAGE.sent.intro, /and the folder's own name/);
  assert.doesNotMatch(text, /Every file left out is listed/);
  // Read, never run, not stored — both READMEs say so.
  assert.match(MCP_README, /the code is read, never run, and it is not stored/);
  assert.match(VSCODE_README, /nothing is executed or stored/);
  assert.match(text, /the code is never run, and it is not stored/);
});

test("limits: the web checker's own, and the server's 30 an hour", () => {
  const limit = /checker_limiter = RateLimiter\(_int_env\("RL_CHECKER_MAX", (\d+)\), _int_env\("RL_CHECKER_WINDOW", (\d+)\)/
    .exec(read('../../backend/rate_limit.py'));
  assert.ok(limit, 'backend/rate_limit.py checker_limiter');
  assert.equal(CHECKS_PER_HOUR, Number(limit[1]));
  assert.equal(Number(limit[2]), 3600, 'the window is an hour');
  assert.equal(CHECKS_PER_HOUR, 30);
  // The API route counts on the web page's limiter.
  assert.match(read('../../backend/main.py'), /@app\.post\("\/api\/v1\/check"[\s\S]{0,400}Depends\(limit_checker\)/);
  // 50 files / 2 MB: the client's limits are the web checker's.
  assert.equal(Number(/maxFiles: ([\d_]+)/.exec(LIMITS)[1].replaceAll('_', '')), MAX_FILES);
  assert.equal(Number(/maxTotalBytes: ([\d_]+)/.exec(LIMITS)[1].replaceAll('_', '')), MAX_TOTAL_BYTES);
  assert.equal(MAX_FILES, 50);
  assert.equal(MAX_TOTAL_BYTES, 2_000_000);
  const text = EDITOR_PAGE.limits.items.join(' ');
  assert.match(text, /The same 30 checks an hour as the web page/);
  assert.match(text, /up to 50 files and 2 MB of code/);
});

test('the limit line, word for word, on the page', () => {
  assert.equal(LIMIT_LINE, 'A clean result means our static rules found nothing. It is not a security guarantee.');
  assert.match(PAGE, /\{LIMIT_LINE\}/);
});

test('three or four questions, the same ones as FAQPage JSON-LD in the prerender', () => {
  assert.ok(EDITOR_PAGE.faq.length >= 3 && EDITOR_PAGE.faq.length <= 4);
  const ld = editorFaqJsonLd();
  assert.equal(ld['@type'], 'FAQPage');
  assert.deepEqual(ld.mainEntity.map((q) => [q.name, q.acceptedAnswer.text]), EDITOR_PAGE.faq.map((f) => [f.q, f.a]));
  assert.match(read('../src/prerender.tsx'), /path === EDITOR_PATH \? editorFaqJsonLd\(\)/);
});

test('never an AI checker, safe, verified or guaranteed; no vendors, competitors or prices', () => {
  const text = editorText() + JSON.stringify(EDITOR_SEO) + PAGE + read('../src/components/CopyBox.tsx');
  const banned = [
    /\bAI checker\b/i, /\bAI\b/, /\bsafe(ly|ty)?\b/i, /\bverif(y|ied|ication)\b/i, /\bguaranteed\b/i, /\bcertifi/i, /\b100%/,
    /we (don't |do not |never )?run your code/i,
    /\b(anthropic|openai|gpt|gemini|copilot|vercel|onrender|render\.com|cloudflare|discord|tebex)\b/i,
    /[€$£]\s?\d/, /\bcredits?\b/i, /\bpric(e|es|ing)\b/i, /\bcheap/i,
    /\btrained\b/i, /own (ai )?model/i,
  ];
  for (const re of banned) assert.doesNotMatch(text, re, `matches ${re}`);
});

test('the Script Checker links to it under the intro and under every result, counted as "editor"', () => {
  assert.equal(EDITOR_LINK_LABEL, 'Run this check from your editor');
  assert.match(CHECKER_PAGE, /<Link to=\{EDITOR_PATH\} className="link" onClick=\{\(\) => recordCta\('editor'\)\}>\{EDITOR_LINK_LABEL\} →<\/Link>/);
  const uses = [...CHECKER_PAGE.matchAll(/<EditorLink /g)].map((m) => m.index);
  assert.equal(uses.length, 2);
  // The first sits in the page's head, right after the intro (the tool is beside them); the second inside the result section.
  const intro = CHECKER_PAGE.indexOf('code is checked in memory and not kept.');
  const header = CHECKER_PAGE.indexOf('</DocHead>');
  const result = CHECKER_PAGE.indexOf('{result && (');
  const how = CHECKER_PAGE.indexOf('id="checker-how"');
  assert.ok(intro > 0 && intro < uses[0] && uses[0] < header, 'under the intro');
  assert.ok(result < uses[1] && uses[1] < how, 'under the result');
  // The counter's allowlist, in the browser and on the server.
  const type = /export type CtaTarget = ([^;]+);/.exec(read('../src/lib/scriptChecker.ts'))[1];
  const targets = [...type.matchAll(/'([a-z]+)'/g)].map((m) => m[1]);
  assert.ok(targets.includes('editor'));
  const literal = /class CheckerCtaRequest\(BaseModel\):\s+target: Literal\[([^\]]+)\]/.exec(read('../../backend/main.py'))[1];
  assert.deepEqual([...literal.matchAll(/"([a-z]+)"/g)].map((m) => m[1]), targets);
  const counted = /_CTA_TARGETS = \(([^)]+)\)/.exec(read('../../backend/checker_stats.py'))[1];
  assert.deepEqual([...counted.matchAll(/"([a-z]+)"/g)].map((m) => m[1]), targets);
});

test('the page links back to the web checker and its rule list', () => {
  assert.deepEqual(EDITOR_PAGE.related.map((r) => r.to), [CHECKER_PATH, `${CHECKER_PATH}#checker-rules`]);
  assert.match(CHECKER_PAGE, /<h2 id="checker-rules"/);
  // A link to a section lands on it instead of the top of the page.
  assert.match(CHECKER_PAGE, /document\.getElementById\(window\.location\.hash\.slice\(1\)\)/);
});

test('in the sitemap with its lastmod and in the footer, never in the navbar', () => {
  const entry = /<loc>https:\/\/www\.rpforge\.co\/fivem-script-checker-editor<\/loc>\s*<lastmod>([^<]+)<\/lastmod>/.exec(read('../public/sitemap.xml'));
  assert.ok(entry, 'in the sitemap');
  assert.equal(entry[1], EDITOR_LASTMOD);
  const footer = read('../src/components/Footer.tsx');
  const product = footer.slice(footer.indexOf("title: 'Product'"), footer.indexOf("title: 'Generators'"));
  assert.match(product, /\{ to: EDITOR_PATH, label: 'Script checker in your editor' \}/);
  assert.ok(!NAV_LINKS.some((l) => l.to === EDITOR_PATH), 'no navbar change');
  assert.deepEqual(NAV_LINKS.map((l) => l.label), ['Home', 'ScriptForge', 'Convert', 'Fix', 'Script Checker', 'Handling', 'Pricing']);
});
