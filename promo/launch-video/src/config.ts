/**
 * Every word, number and URL that appears on screen. Edit here — the scenes
 * only lay these out. Prices and credit costs mirror backend/pricing.py and
 * backend/model_tiers.py; change them there first, then here.
 *
 * Long strings are laid out at a fixed size, so after editing one, scrub the
 * scene in `npm run studio` to check it still fits.
 */
export const COPY = {
  url: 'rpforge.co',

  brand: {
    // The lockup on the end card: "RP" in white, "Forge" in orange.
    wordmarkLead: 'RP',
    wordmarkTail: 'Forge',
    // Small monospace label above the hook.
    eyebrow: 'RP Forge AI',
  },

  // Beat 1 — reads "1 credit = 1 script."
  hook: {
    lead: '1 credit',
    tail: '1 script.',
  },

  // Beat 2 — the mock ScriptForge composer.
  ui: {
    eyebrow: 'ScriptForge',
    frameworks: ['QBCore', 'ESX', 'Qbox'],
    selectedFramework: 'QBCore',
    placeholder: 'Describe the script you want…',
    prompt: 'A fishing job for QBCore: catch fish, sell them at the market.',
    button: 'Generate',
    // The price tag that lands on the button before the click.
    price: '1 credit',
    callout: 'Price shown before you click',
    generating: 'Generating',
    done: 'Done',
    fileName: 'server.lua',
    // The file that streams in after the click (QBCore server side).
    code: [
      "local QBCore = exports['qb-core']:GetCoreObject()",
      '',
      "RegisterNetEvent('fishing:sell', function()",
      '  local Player = QBCore.Functions.GetPlayer(source)',
      '  if not Player then return end',
      '',
      "  local fish = Player.Functions.GetItemByName('fish')",
      '  if not fish then return end',
      '',
      '  local n = fish.amount',
      "  if Player.Functions.RemoveItem('fish', n) then",
      "    Player.Functions.AddMoney('cash', n * Config.Price)",
      '  end',
      'end)',
    ],
  },

  // Beat 3 — what a credit buys.
  pricing: {
    eyebrow: 'Pricing',
    title: 'What a credit buys',
    rows: [
      {label: 'Standard', credits: 1},
      {label: 'Advanced', credits: 4},
      {label: 'RPForge 2.0', credits: 8},
      {label: 'Convert a file', credits: 1},
      // credits: 0 shows `free` instead of a number.
      {label: 'Failed build', credits: 0},
    ],
    free: 'FREE',
  },

  // Beat 4 — two lines, then they settle under the pack on the end card.
  promise: ['No subscription.', 'Credits never expire.'],

  // Beat 5 — the end card.
  pack: {
    name: 'Builder',
    price: '€19.99',
    credits: 50, // also the number of credit tokens drawn on the card
    unit: 'credits',
  },
} as const;
