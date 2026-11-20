/**
 * /for-script-sellers: "Check your resource before you list it" — the public
 * page for people who sell FiveM resources, pointing them at the free Script
 * Checker. Pure data: pages/ForScriptSellers.tsx renders it, ROUTE_SEO
 * (lib/seo.ts) takes its head tags from here, the build prerenders it
 * (lib/routes.ts PUBLIC_PATHS), and tests/sellersPage.test.mjs keeps it honest:
 *
 * - the rule groups name every rule of the checker exactly once
 *   (lib/checkerRules.ts, which mirrors backend/script_checker.py's RULES), so
 *   a new rule cannot be left out and none can be made up here;
 * - the sample check report is assembled from the checker's own wording;
 * - the limit line is word for word, and the copy never calls a result
 *   verified, certified, safe or approved, names no store or competitor and
 *   quotes no price.
 *
 * The free checker does not trace client input into money, item or
 * player-action handlers — security_scan's taint rules run only on the
 * scripts ScriptForge generates (verify_pipeline) — so the page says that in
 * "What it does not look at" instead of listing it as a check.
 */
import {
  CHECKER_PATH, MAX_FILES, MAX_ZIP_BYTES, backdoorVerdict, sizeText, summaryText, type CheckResult,
} from './scriptChecker.ts';

export const SELLERS_PATH = '/for-script-sellers';

/** Date the copy last changed. The sitemap's <lastmod> must match it. */
export const SELLERS_LASTMOD = '2026-11-20';

export const SELLERS_SEO = {
  title: 'Check Your FiveM Resource Before You List It | RP Forge',
  description:
    'Run your FiveM resource through the free Script Checker before you sell it: backdoor patterns, framework mistakes and manifest errors, by file and line.',
};

/** Word for word, on the page and at the end of the sample report. */
export const LIMIT_LINE =
  "A clean report means our static rules found nothing. It is not a security guarantee, and we don't run your code.";

export interface RuleItem {
  text: string;
  /** Checker rule ids (lib/checkerRules.ts) this line stands for. */
  rules: string[];
}

export interface RuleGroup {
  id: string;
  title: string;
  /** The buyer's question the group answers. */
  question: string;
  items: RuleItem[];
}

export interface SellerStep {
  title: string;
  text: string;
}

/** A clean result as the checker returns it: the sample report's source. */
export const SAMPLE_RESULT: CheckResult = {
  framework: 'QBCore',
  framework_reason: '',
  errors: 0,
  warnings: 0,
  minor: 0,
  findings: [],
  checked: ['fxmanifest.lua', 'config.lua', 'client/main.lua', 'server/main.lua', 'html/index.html', 'html/app.js'],
  notes: [],
};

export const CLEAN_SUMMARY = summaryText(SAMPLE_RESULT);

export const SELLERS_PAGE = {
  path: SELLERS_PATH,
  eyebrow: 'For script sellers',
  h1: 'Check your resource before you list it',
  lead:
    "A release that breaks a buyer's server comes back as a refund request and a bad review. Run yours through the free Script Checker first: it lists what it finds by file and line. No account, and your files are not kept.",

  problem: {
    heading: 'Why check before you list',
    paragraphs: [
      'Buyers and the forums are tired of releases that do not start, half work on the framework they were sold for, or open a hole in the server. A broken script costs a refund; an exploitable one costs the reputation your next release depends on.',
      'Written by hand or with an AI assistant, your own code is where mistakes hide best: a file missing from the zip, a call from the wrong framework, one line that does not compile.',
    ],
  },

  checks: {
    heading: 'What the checker looks at',
    intro: "Every rule is a fixed check, with no AI. In a buyer's terms:",
    groups: [
      {
        id: 'backdoors',
        title: 'Backdoor patterns',
        question: "Could this hand someone else the buyer's server?",
        items: [
          { text: 'Code downloaded at runtime and then run', rules: ['backdoor-remote-code'] },
          { text: 'load, eval or a web address hidden in encoded text', rules: ['backdoor-hidden-loader'] },
          { text: 'A script entry hidden in fxmanifest.lua, or named like a hidden file', rules: ['manifest-hidden-script'] },
        ],
      },
      {
        id: 'framework',
        title: 'Framework mistakes',
        question: 'Does it work on the framework it is sold for?',
        items: [
          { text: 'ESX and QBCore calls mixed with no bridge between them', rules: ['framework-mixed'] },
          { text: 'A core export that does not exist', rules: ['framework-wrong-export'] },
          { text: 'A library used without its import in the manifest', rules: ['manifest-missing-import'] },
          { text: 'Minor notes: an undeclared dependency, the framework object declared twice', rules: ['manifest-undeclared-dependency', 'lua-duplicate-framework-local'] },
        ],
      },
      {
        id: 'start',
        title: 'Will it start',
        question: 'Does it load, with every file it needs?',
        items: [
          { text: "No fx_version or game, or game 'gtav'", rules: ['manifest-fx-version-missing', 'manifest-game-missing', 'manifest-game-invalid'] },
          { text: 'A manifest file or pattern that matches nothing in the zip', rules: ['manifest-file-missing', 'manifest-pattern-matches-nothing'] },
          { text: 'Lua that does not compile, io in a client script, package use', rules: ['lua-syntax-error', 'lua-restricted-library', 'lua-package-library'] },
          { text: 'NUI files missing from files { }, text fields that cannot be typed into', rules: ['manifest-ui-asset-not-listed', 'nui-input-without-focus'] },
          { text: 'Writes into another resource, add_filesystem_permission at runtime', rules: ['save-resource-file-other-resource', 'filesystem-permission-at-runtime'] },
        ],
      },
    ] as RuleGroup[],
  },

  notChecked: {
    heading: 'What it does not look at',
    paragraphs: [
      'The free checker does not trace what a client sends your server. A handler that pays out an amount the client chose, gives items without payment, or lets anyone teleport, cuff or kick another player is a real exploit these rules do not look for.',
    ],
  },

  steps: {
    heading: 'Three steps before you list',
    items: [
      {
        title: 'Zip the release',
        text: `Zip the resource folder exactly as buyers will download it, built UI files included: every manifest entry is matched against the zip. Up to ${sizeText(MAX_ZIP_BYTES)} and ${MAX_FILES} files.`,
      },
      {
        title: 'Run the check and fix what it lists',
        text: `Upload it to the Script Checker. Errors break the resource or a part of it, warnings are worth a look, notes are not counted. Fix and re-run until it reads "${CLEAN_SUMMARY}"`,
      },
      {
        title: 'Test what it cannot see',
        text: 'Start it on a test server with the framework you sell it for, then fire the events that pay money, give items or act on another player with values your UI never sends: a negative amount, a player across the map.',
      },
    ] as SellerStep[],
  },

  report: {
    heading: 'Optional: add a check report to your release post',
    paragraphs: [
      'Paste the result into your release post as a check report: the framework, the summary, the Backdoor check line and the date, quoted as they read, with the last line kept.',
    ],
    caption: 'A sample check report',
  },

  cta: {
    heading: 'Check your resource now',
    body: 'Free, no account, and nothing you upload is kept.',
    label: 'Open the Script Checker',
    to: CHECKER_PATH,
  },

  generator: {
    text: 'Writing the next one? Every script ScriptForge generates goes through the same manifest, compile and framework checks, plus security rules that trace client input into money, item and player-action handlers. The report comes with the files.',
    label: 'Generate a script',
    to: '/scriptforge',
  },
};

/** The sample check report: the lines a clean result shows, as a seller would
 * paste them. Built from the checker's own wording (summaryText,
 * backdoorVerdict), so it cannot drift from what the result really says. */
export function reportExample(): string[] {
  const backdoors = backdoorVerdict(SAMPLE_RESULT);
  return [
    'Check report: RP Forge Script Checker, [date]',
    `www.rpforge.co${CHECKER_PATH}`,
    `Framework: ${SAMPLE_RESULT.framework}`,
    `Result: ${CLEAN_SUMMARY}`,
    `Backdoor check: ${backdoors.title} (${backdoors.scanned} Lua and JavaScript files scanned)`,
    LIMIT_LINE,
  ];
}

/** The page's prose — every word a reader sees except the sample report
 * (reportExample) and the button labels: the test's word count. */
export function sellersText(): string {
  const p = SELLERS_PAGE;
  return [
    p.eyebrow, p.h1, p.lead,
    p.problem.heading, ...p.problem.paragraphs,
    p.checks.heading, p.checks.intro,
    ...p.checks.groups.flatMap((g) => [g.title, g.question, ...g.items.map((i) => i.text)]),
    p.notChecked.heading, ...p.notChecked.paragraphs,
    p.steps.heading, ...p.steps.items.flatMap((s) => [s.title, s.text]),
    p.report.heading, ...p.report.paragraphs, p.report.caption,
    LIMIT_LINE,
    p.cta.heading, p.cta.body,
    p.generator.text,
  ].join(' ');
}
