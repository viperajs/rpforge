/** /fivem-script-checker-editor: how to run the free Script Checker from an
 * editor — the VS Code extension (integrations/vscode), the same extension
 * from Open VSX, and the rpforge-mcp server (integrations/mcp) in Claude Code
 * and Cursor. The page's words, links, commands and FAQ; pages/CheckerEditor.tsx
 * renders them and the build prerenders it.
 *
 * Nothing here is invented: the commands and the mcp.json entry are the MCP
 * README's, the "never sent" list is checker-client's secrets.ts and
 * collect.ts, the limits are limits.ts and the web checker's.
 * tests/checkerEditor.test.mjs reads those files and compares. Pure — the
 * test loads this file straight in node. */
import { CHECKER_PATH, MAX_FILES, MAX_TOTAL_BYTES } from './scriptChecker.ts';

export const EDITOR_PATH = '/fivem-script-checker-editor';
export const EDITOR_LASTMOD = '2026-11-20';

/** The brief's title, word for word. */
export const EDITOR_SEO = {
  title: 'FiveM Script Checker in VS Code, Cursor and Claude Code',
  description:
    'Run the free FiveM Script Checker from your editor: a VS Code extension that puts findings in the Problems panel, and an MCP server for Claude Code and Cursor.',
};

// ── Where each client is published ───────────────────────────────────────────
/** integrations/vscode/package.json: publisher.name. */
export const EXTENSION_ID = 'rpforge.rpforge-script-checker';
export const MARKETPLACE_URL = `https://marketplace.visualstudio.com/items?itemName=${EXTENSION_ID}`;
/** Opens the extension's page inside VS Code itself. */
export const VSCODE_URI = `vscode:extension/${EXTENSION_ID}`;
export const OPEN_VSX_URL = `https://open-vsx.org/extension/${EXTENSION_ID.replace('.', '/')}`;
/** integrations/mcp/package.json: name. */
export const MCP_PACKAGE = 'rpforge-mcp';
export const NPM_URL = `https://www.npmjs.com/package/${MCP_PACKAGE}`;

// ── The copy boxes ───────────────────────────────────────────────────────────
/** The name the server is added under, in the command and in mcp.json. */
export const MCP_SERVER_NAME = 'rpforge';
/** What an MCP client runs. */
export const MCP_SERVER_CONFIG = { command: 'npx', args: ['-y', MCP_PACKAGE] };

export const CLAUDE_CODE_COMMAND = `claude mcp add ${MCP_SERVER_NAME} -- npx -y ${MCP_PACKAGE}`;
export const CLAUDE_CODE_REQUEST = 'Check this resource with the rpforge tool';

/** The mcp.json entry, laid out as integrations/mcp/README.md prints it. */
export const CURSOR_MCP_JSON = `{
  "mcpServers": {
    "${MCP_SERVER_NAME}": {
      "command": "${MCP_SERVER_CONFIG.command}",
      "args": [${MCP_SERVER_CONFIG.args.map((a) => `"${a}"`).join(', ')}]
    }
  }
}`;

/** Cursor's MCP install link (https://cursor.com/docs/context/mcp/install-links):
 * cursor://anysphere.cursor-deeplink/mcp/install?name=$NAME&config=$BASE64_ENCODED_CONFIG,
 * the config being the server's own object — the name is not inside it —
 * through JSON.stringify and base64. */
export function cursorInstallLink(): string {
  const config = btoa(JSON.stringify(MCP_SERVER_CONFIG));
  return `cursor://anysphere.cursor-deeplink/mcp/install?name=${MCP_SERVER_NAME}&config=${encodeURIComponent(config)}`;
}

// ── Limits ───────────────────────────────────────────────────────────────────
/** backend/rate_limit.py checker_limiter: checks an hour from one network,
 * counted together with the web page's. */
export const CHECKS_PER_HOUR = 30;
const MAX_MB = MAX_TOTAL_BYTES / 1_000_000;

/** The brief's sentence, word for word. */
export const LIMIT_LINE = 'A clean result means our static rules found nothing. It is not a security guarantee.';

/** The link on the Script Checker's page, under its intro and under every result. */
export const EDITOR_LINK_LABEL = 'Run this check from your editor';

// ── The page ─────────────────────────────────────────────────────────────────
export const EDITOR_PAGE = {
  path: EDITOR_PATH,
  eyebrow: 'Free tool',
  h1: EDITOR_SEO.title,
  lead: 'The same free checks as the Script Checker on this site, with every result on the right line in your editor.',

  vscode: {
    heading: 'VS Code',
    intro: 'Install the RPForge Script Checker extension from the VS Code Marketplace, or open it straight in the editor.',
    marketplaceLabel: 'Get it on the Marketplace',
    openLabel: 'Open in VS Code',
    steps: [
      'Open a resource folder: the one that holds fxmanifest.lua.',
      'Press Cmd+Shift+P on a Mac, Ctrl+Shift+P on Windows and Linux.',
      'Run "RPForge: Check this resource".',
    ],
    after:
      'The findings land in the Problems panel, each on its file and line, with the rule id as a link to what the rule means. The first time, the extension asks before anything is sent.',
  },

  openVsx: {
    heading: 'Cursor and VSCodium',
    text: 'Editors that install from Open VSX get the same extension there, and it works the same way.',
    label: 'Get it on Open VSX',
  },

  claudeCode: {
    heading: 'Claude Code',
    intro: `${MCP_PACKAGE} is a small MCP server that gives the assistant the checker as a tool. It needs Node.js 18 or newer. Add it with one command:`,
    ask: 'Then ask for a check in your own words, for example:',
    after:
      'The answer starts with the counts, then lists each finding by file and line with a hint on how to fix it, then says what was not sent.',
    npmLabel: `${MCP_PACKAGE} on npm`,
  },

  cursorMcp: {
    heading: 'Cursor (MCP)',
    intro: 'Add the server to .cursor/mcp.json in a project, or to ~/.cursor/mcp.json for every project:',
    installLabel: 'Add to Cursor',
    installNote: 'Or let Cursor write the entry for you:',
    after: 'Any other MCP client takes the same entry.',
  },

  sent: {
    heading: 'What is sent',
    intro:
      "Only the resource's code files: fxmanifest.lua and its .lua, .js, .ts, .html, .json and .sql files, with their paths inside the resource folder and the folder's own name. Never sent:",
    never: [
      'server.cfg, in any folder',
      '.env and .env.* files',
      '*.key and *.pem files',
      'any file that names sv_licenseKey or rcon_password anywhere but in a GetConvar read, or holds a cfxk_ license key',
      'the node_modules, .git and stream folders, and images, sounds and every other file type',
    ],
    after: [
      'The answer says what was left out and why. The checker reads the files and answers: the code is never run, and it is not stored. Neither client collects usage data.',
      'Files are sent as they are written. A webhook URL in config.lua goes with the file, so take it out first if it should not leave your machine.',
    ],
  },

  limits: {
    heading: 'Limits',
    items: [
      `The same ${CHECKS_PER_HOUR} checks an hour as the web page, counted together with it for one network. Past that, the answer says how long to wait.`,
      `One resource per check, up to ${MAX_FILES} files and ${MAX_MB} MB of code. The limits are checked before anything is sent.`,
    ],
  },

  faq: [
    {
      q: 'Do I need an account?',
      a: 'No. The extension and the MCP server use the free checker as it is: no account and no key.',
    },
    {
      q: 'Is my code executed or kept?',
      a: 'No. The files are read as text by fixed rules, the same ones as on the web page. Nothing is executed, and the files are not stored once the answer is sent.',
    },
    {
      q: 'Does it work in Cursor and VSCodium?',
      a: 'Yes. The extension is published on Open VSX, where both editors install from, and the MCP server works in Cursor and any other MCP client.',
    },
    {
      q: 'Why did my check stop with a wait time?',
      a: `The free checker takes ${CHECKS_PER_HOUR} checks an hour from one network, and checks from the web page count toward the same number. Checking on every save is off by default for that reason.`,
    },
  ],

  related: [
    { to: CHECKER_PATH, label: 'Script Checker on the web' },
    { to: `${CHECKER_PATH}#checker-rules`, label: 'Every rule it checks' },
  ],
};

/** Every word a reader sees on the page, the copy boxes excluded — the
 * test's word count and its banned-word scan. */
export function editorText(): string {
  const p = EDITOR_PAGE;
  return [
    p.h1, p.lead,
    p.vscode.heading, p.vscode.intro, p.vscode.marketplaceLabel, p.vscode.openLabel, ...p.vscode.steps, p.vscode.after,
    p.openVsx.heading, p.openVsx.text, p.openVsx.label,
    p.claudeCode.heading, p.claudeCode.intro, p.claudeCode.ask, p.claudeCode.after, p.claudeCode.npmLabel,
    p.cursorMcp.heading, p.cursorMcp.intro, p.cursorMcp.installNote, p.cursorMcp.installLabel, p.cursorMcp.after,
    p.sent.heading, p.sent.intro, ...p.sent.never, ...p.sent.after,
    p.limits.heading, ...p.limits.items, LIMIT_LINE,
    ...p.faq.flatMap((f) => [f.q, f.a]),
    ...p.related.map((r) => r.label),
  ].join(' ');
}

/** schema.org FAQPage for the page's FAQ — the same questions and answers the
 * page shows (the Script Checker's page does the same). */
export function editorFaqJsonLd(): object {
  return {
    '@context': 'https://schema.org',
    '@type': 'FAQPage',
    mainEntity: EDITOR_PAGE.faq.map((f) => ({
      '@type': 'Question',
      name: f.q,
      acceptedAnswer: { '@type': 'Answer', text: f.a },
    })),
  };
}
