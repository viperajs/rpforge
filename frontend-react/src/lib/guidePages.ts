/**
 * The public guide pages: plain explanations for server owners, with no
 * generated sample. Pure data like lib/landingPages.ts — pages/Guide.tsx
 * renders it, the build prerenders the same component (prerender.ts), seo.ts
 * reads the head tags from here, and tests/guides.test.mjs holds the copy, the
 * sitemap and vercel.json to it.
 *
 * Every technical claim comes from the official docs or source a page lists
 * under `sources`, or from this repo's own code (the Script Checker's rules in
 * backend/script_checker.py). A claim with no such source stays out. The code
 * snippets are written for the page: a few lines each, never copied output.
 *
 * In any string, `backticks` mark inline code (inlineParts below).
 */

/** Date the guide copy last changed. The sitemap's <lastmod> must match it. */
export const GUIDE_LASTMOD = '2026-11-20';

export type GuideBlock =
  | { kind: 'p'; text: string }
  | { kind: 'list'; items: string[]; ordered?: boolean }
  | { kind: 'code'; label: string; code: string }
  | { kind: 'table'; head: string[]; rows: string[][] };

export interface GuideSection {
  heading: string;
  blocks: GuideBlock[];
}

export interface GuidePage {
  path: string;
  /** Full <title>, unique per page. */
  title: string;
  /** Meta description, unique per page, ≤ 160 characters. */
  description: string;
  eyebrow: string;
  /** The page's one <h1>. */
  h1: string;
  lead: string;
  sections: GuideSection[];
  cta: {
    heading: string;
    body: string;
    label: string;
    to: string;
    secondary: { label: string; to: string };
  };
  /** Where the claims come from: official docs and source only. */
  sources: { label: string; href: string }[];
  /** What the copy was checked against, and when. */
  checked: string;
  /** Other public pages linked at the bottom. */
  related: string[];
}

export const GUIDE_PAGES: GuidePage[] = [
  {
    path: '/qbcore-vs-qbox',
    title: 'QBCore vs Qbox: What Changes for Your Scripts | RP Forge',
    description:
      'Qbox runs most QBCore scripts through its qb-core bridge. What still works, what fails, the usual console errors and a checklist before you install one.',
    eyebrow: 'QBCore and Qbox',
    h1: 'QBCore vs Qbox: what changes for your scripts',
    lead:
      'Qbox started as a fork of QBCore, and it still runs most QBCore scripts. The ones that fail usually fail for the same few reasons. Here is what carries over, what does not, and what to check before you put a QBCore script on a Qbox server.',
    sections: [
      {
        heading: 'What Qbox is, next to QBCore',
        blocks: [
          {
            kind: 'p',
            text: "Qbox is a FiveM roleplay framework that began as a QBCore fork in 2022. Its core resource is `qbx_core`, where QBCore's is `qb-core`, and it hands three jobs to the ox resources instead of keeping its own: the inventory, the third-eye target, and menus.",
          },
          {
            kind: 'table',
            head: ['', 'QBCore', 'Qbox'],
            rows: [
              ['Core', '`qb-core`', '`qbx_core`'],
              ['Inventory', '`qb-inventory`', '`ox_inventory`'],
              ['Target', '`qb-target`', '`ox_target`'],
              ['Menus, input, progress bars', '`qb-menu`, `qb-input`, `progressbar`', '`ox_lib`'],
              ['Database library', '`oxmysql`', '`oxmysql`'],
            ],
          },
          {
            kind: 'p',
            text: 'The largest change for code is that Qbox has no core object. A QBCore script fetches one object and calls everything through it. A script written for Qbox calls `qbx_core` exports directly, and uses ox_lib and ox_inventory for the rest.',
          },
        ],
      },
      {
        heading: 'What still works',
        blocks: [
          {
            kind: 'p',
            text: "`qbx_core` answers to the name `qb-core`: its manifest declares `provide 'qb-core'`. A script that lists `qb-core` as a dependency starts normally, and the usual first line of a QBCore script keeps working:",
          },
          {
            kind: 'code',
            label: 'server.lua',
            code: [
              '-- QBCore, and Qbox through its bridge',
              "local QBCore = exports['qb-core']:GetCoreObject()",
              'local Player = QBCore.Functions.GetPlayer(source)',
            ].join('\n'),
          },
          {
            kind: 'p',
            text: 'That object comes from the bridge, a compatibility layer inside `qbx_core`. Its functions call `qbx_core` and ox_inventory underneath. The Qbox docs list what the bridge keeps working:',
          },
          {
            kind: 'list',
            items: [
              'QBCore events such as `QBCore:Client:OnPlayerLoaded` and `QBCore:Client:OnJobUpdate`.',
              'QBCore callbacks.',
              '`Player.Functions.AddItem`, `RemoveItem` and `QBCore.Functions.HasItem`, which go through ox_inventory.',
              '`QBCore.Functions.Notify` and `QBCore.Functions.Progressbar`.',
            ],
          },
          {
            kind: 'p',
            text: 'The bridge is on by default and stays on unless `server.cfg` sets `qbx:enablebridge` to `"false"`. The `server.cfg` in the Qbox docs sets it to `"true"`. Rewriting a script for Qbox is optional, and QBCore calls and Qbox calls can sit side by side in one resource.',
          },
        ],
      },
      {
        heading: 'What does not exist on Qbox',
        blocks: [
          {
            kind: 'p',
            text: 'The bridge answers for `qb-core`. It does not stand in for qb-inventory, qb-target or qb-menu, and `qbx_core` itself has no core object to hand out:',
          },
          {
            kind: 'code',
            label: 'server.lua',
            code: [
              '-- Fails: qbx_core has no GetCoreObject export',
              'local QBCore = exports.qbx_core:GetCoreObject()',
              '',
              "-- Qbox's own way: no core object, only exports",
              'local player = exports.qbx_core:GetPlayer(source)',
            ].join('\n'),
          },
          {
            kind: 'list',
            items: [
              "`exports['qb-inventory']` and `inventory:server:` events: nothing on Qbox provides qb-inventory.",
              "`exports['qb-target']`: ox_target only answers the older `qtarget` exports.",
              "`exports['qb-menu']` and `exports['qb-input']`: they fail unless those two resources are running.",
              "`exports['progressbar']` called directly. `QBCore.Functions.Progressbar` is fine.",
            ],
          },
          {
            kind: 'p',
            text: "Do not copy qb-core or qb-inventory onto a Qbox server to fill the gap. The Qbox docs say to leave them behind, and the item functions in `qbx_core` raise an error while qb-inventory is running.",
          },
        ],
      },
      {
        heading: 'Player data',
        blocks: [
          {
            kind: 'p',
            text: "Through the bridge, `QBCore.Functions.GetPlayer(source)` and `QBCore.Functions.GetPlayerData()` still return the player. Qbox's own calls are `exports.qbx_core:GetPlayer(source)` on the server and `QBX.PlayerData` on the client, which needs `'@qbx_core/modules/playerdata.lua'` in the script's `client_scripts`.",
          },
          { kind: 'p', text: 'Two details differ even for a script that stays on the bridge:' },
          {
            kind: 'list',
            items: [
              'Job and gang grades have number keys. `grades[tostring(level)]` gives nil on Qbox; `grades[level]` works.',
              '`PlayerData.items` is empty. Items live in ox_inventory and have to be read from there.',
            ],
          },
          {
            kind: 'p',
            text: 'A script that reads or writes the database itself needs a careful test: inventories, jobs and vehicles are stored differently on Qbox.',
          },
        ],
      },
      {
        heading: 'Items and inventory: ox_inventory',
        blocks: [
          {
            kind: 'p',
            text: 'ox_inventory is not optional on Qbox: `qbx_core` checks for it when the server starts and shuts down without it. Items are defined in `ox_inventory/data/items.lua`. The old `qbx_core/shared/items.lua` is deprecated, and a script on the bridge sees the ox_inventory items through `QBCore.Shared.Items`.',
          },
          {
            kind: 'p',
            text: "Item data has other field names. ox_inventory uses `count` and `metadata` where QBCore code reads `amount` and `info`, and that is what a usable-item callback receives on Qbox. In Qbox's own style, item calls go straight to ox_inventory, with a carry check first, because `AddItem` alone can exceed the weight limit:",
          },
          {
            kind: 'code',
            label: 'server.lua',
            code: [
              "local item, count = 'bandage', 2",
              'if not exports.ox_inventory:CanCarryItem(source, item, count) then return end',
              'exports.ox_inventory:AddItem(source, item, count)',
            ].join('\n'),
          },
        ],
      },
      {
        heading: 'Callbacks: ox_lib',
        blocks: [
          {
            kind: 'p',
            text: "QBCore callbacks keep working through the bridge. Scripts written for Qbox use ox_lib's instead: `lib.callback.register` on the server, where the handler returns its answer, and `lib.callback.await` on the client.",
          },
          {
            kind: 'code',
            label: 'server.lua and client.lua',
            code: [
              '-- server',
              "lib.callback.register('garage:getVehicles', function(source, garageId)",
              '    return vehicles[garageId]',
              'end)',
              '',
              '-- client: the second argument is a delay, not data',
              "local list = lib.callback.await('garage:getVehicles', false, 'pillbox')",
            ].join('\n'),
          },
          {
            kind: 'p',
            text: "Anything that calls `lib` needs `lua54 'yes'` and `'@ox_lib/init.lua'` in the `shared_scripts` of its `fxmanifest.lua`. Without the import, `lib` is nil and the first call errors.",
          },
        ],
      },
      {
        heading: 'Common errors when a QBCore script runs on Qbox',
        blocks: [
          {
            kind: 'table',
            head: ['What you see', 'Why', 'What to do'],
            rows: [
              [
                '`No such export GetCoreObject in resource qbx_core`',
                'The script asks `qbx_core` for a core object.',
                "Call `exports['qb-core']:GetCoreObject()` instead.",
              ],
              [
                '`Could not find dependency qb-target for resource …`',
                'Its `fxmanifest.lua` lists a QBCore resource that Qbox does not provide.',
                'Switch the script to ox_target or ox_inventory in its config, or get its Qbox version.',
              ],
              [
                "`attempt to call a nil value (field '…')` on a QBCore function",
                'The installed `qbx_core` may be too old to cover that function.',
                'Update `qbx_core` first.',
              ],
              [
                "A call to `exports['qb-inventory']` or `exports['qb-target']` fails",
                'Nothing on Qbox answers to those names.',
                'Use the ox option in the config, or a version written for ox_inventory and ox_target.',
              ],
              [
                'A job check finds no grade',
                'The script looks up `grades[tostring(level)]`; Qbox keys grades by number.',
                'Change it to `grades[level]`.',
              ],
              [
                "An item's `amount` or `info` is nil in a usable-item callback",
                'ox_inventory sends `count` and `metadata`.',
                'Read `count` and `metadata`.',
              ],
            ],
          },
        ],
      },
      {
        heading: 'Checklist before you install a QBCore script on Qbox',
        blocks: [
          {
            kind: 'list',
            ordered: true,
            items: [
              'Open its config. If it has a framework setting, choose `qbx` or `qbox` when offered, otherwise `qb`. Set the inventory to ox_inventory, the target to ox_target, and menus, progress bars and notifications to ox_lib.',
              'Open `fxmanifest.lua` and read the dependencies. `qb-core` is fine. `qb-inventory` or `qb-target` means the script will not start as it is.',
              "Search every file for `qb-inventory`, `inventory:server:`, `qb-target`, `qb-menu`, `qb-input` and `exports['progressbar']`.",
              'Look for a `.fxap` file. It means the code is encrypted and only the config can be changed; with no ox option there, ask the author for a Qbox version.',
              'Note whether it reads or writes the database itself, and test those parts with care.',
              'Add one script at a time on a test server, restart, and read the console before you add the next.',
            ],
          },
        ],
      },
    ],
    cta: {
      heading: 'Check the script before you install it',
      body: 'Paste the files or upload the zip. The Script Checker lists manifest problems, Lua that does not compile, core exports that do not exist — `exports.qbx_core:GetCoreObject()` among them — and `lib` or `MySQL` used without their import. No account, and your code is not kept.',
      label: 'Check your resource with the free Script Checker',
      to: '/fivem-script-checker',
      secondary: { label: 'Or generate a script written for Qbox', to: '/qbox-script-generator' },
    },
    sources: [
      { label: 'Qbox docs: Migrating from QBCore', href: 'https://docs.qbox.re/migrating' },
      { label: 'Qbox docs: Your own scripts (how the bridge works)', href: 'https://docs.qbox.re/migrating/scripts' },
      { label: 'Qbox docs: Converting resources', href: 'https://docs.qbox.re/migrating/converting-resources' },
      { label: 'Qbox docs: FAQ', href: 'https://docs.qbox.re/faq' },
      { label: 'qbx_core source', href: 'https://github.com/Qbox-project/qbx_core' },
      { label: 'QBCore docs: the core object', href: 'https://docs.qbcore.org/qbcore-documentation/qb-core/core-object' },
      { label: 'ox_lib docs: callbacks', href: 'https://coxdocs.dev/ox_lib/Modules/Callback/Lua/Client' },
      { label: 'ox_inventory docs: server functions', href: 'https://coxdocs.dev/ox_inventory/Functions/Server' },
    ],
    checked: 'Checked against the Qbox docs and qbx_core 1.24.1 on 20 November 2026.',
    related: ['/fivem-script-checker', '/qbox-script-generator', '/qbcore-script-generator', '/fivem-framework-converter'],
  },
];

export const GUIDE_BY_PATH: Record<string, GuidePage> = Object.fromEntries(
  GUIDE_PAGES.map((p) => [p.path, p]),
);

/** Short link labels (footer, related links). */
export const GUIDE_LINK_LABELS: Record<string, string> = {
  '/qbcore-vs-qbox': 'QBCore vs Qbox',
};

export interface InlinePart {
  code: boolean;
  text: string;
}

/** A copy string split at its backticks: the odd parts are inline code. */
export function inlineParts(text: string): InlinePart[] {
  return text
    .split('`')
    .map((part, i) => ({ code: i % 2 === 1, text: part }))
    .filter((part) => part.text !== '');
}

/** The string as a reader sees it, without the backticks. */
export function plainText(text: string): string {
  return text.split('`').join('');
}

function blockText(block: GuideBlock): string[] {
  switch (block.kind) {
    case 'p': return [block.text];
    case 'list': return block.items;
    case 'table': return [...block.head, ...block.rows.flat()];
    case 'code': return [];
  }
}

/** Every word a reader sees on the page — code snippets and the source list
 * excluded — as plain text. The test's word count. */
export function guideText(p: GuidePage): string {
  return [
    p.h1, p.lead,
    ...p.sections.flatMap((s) => [s.heading, ...s.blocks.flatMap(blockText)]),
    p.cta.heading, p.cta.body,
  ].map(plainText).join(' ');
}

/** The page's code snippets, in order. */
export function guideSnippets(p: GuidePage): string[] {
  return p.sections.flatMap((s) => s.blocks.flatMap((b) => (b.kind === 'code' ? [b.code] : [])));
}

/** schema.org Article for the guide: the same headline and description the
 * page shows, published by the site's Organization (lib/structuredData.ts). */
export function guideJsonLd(p: GuidePage, origin: string): object {
  return {
    '@context': 'https://schema.org',
    '@type': 'Article',
    headline: p.h1,
    description: p.description,
    inLanguage: 'en',
    dateModified: GUIDE_LASTMOD,
    mainEntityOfPage: `${origin}${p.path}`,
    author: { '@id': `${origin}/#organization` },
    publisher: { '@id': `${origin}/#organization` },
  };
}
