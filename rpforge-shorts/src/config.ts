/**
 * Everything the two videos say lives in this file: copy, prices, the URL,
 * promo codes, the launch-bonus line and the optional music. Edit it, then
 * re-render (README.md has the commands).
 *
 * Text markup: "\n" starts a new line in a headline, and *asterisks* turn the
 * words between them orange. Headlines shrink to fit the safe area, so longer
 * copy stays inside it; keep each line short for the biggest type.
 */

// ─── Link and promo codes ────────────────────────────────────────────────────

/** Shown big on the last screen of both versions. The brief said
 *  "rpforge.ai", but that domain has no DNS record; the live site (CLAUDE.md,
 *  promo/ kit) is www.rpforge.co. Change it here if that is wrong. */
export const CTA_URL = 'rpforge.co';

/** How the voiceover says CTA_URL: change the two together. */
export const SPOKEN_URL = 'RP Forge dot co';

/** Wordmark next to the logo on the last screen (the site's navbar text). */
export const BRAND_NAME = 'RP Forge';

export const PROMO_CODES = {
  VersionA: 'SHORTS-A',
  VersionB: 'SHORTS-B',
} as const;

export const CTA_COPY = {
  eyebrow: 'Start building',
  codeLabel: 'Use code',
};

// ─── Prices ──────────────────────────────────────────────────────────────────

export const CURRENCY = '€';

/** Credit packs. Prices in euros. */
export const PACKS = [
  {key: 'starter', name: 'Starter', price: 4.99, credits: 10},
  {key: 'builder', name: 'Builder', price: 19.99, credits: 50},
  {key: 'studio', name: 'Studio', price: 54.99, credits: 150},
] as const;

/** The pack both versions put forward. */
export const HIGHLIGHT_PACK: (typeof PACKS)[number]['key'] = 'builder';

/** Shown under each pack price. */
export const ONE_TIME_LABEL = 'one-time';

/** One line, shown with the highlighted pack in both versions. The words
 *  before the first ":" are set in bold. */
export const LAUNCH_BONUS = 'Launch bonus: extra credits on first purchase';

/** Credits per script, by model. */
export const SCRIPT_TIERS = [
  {name: 'Standard', credits: 1},
  {name: 'Advanced', credits: 4},
  {name: 'RPForge 2.0', credits: 8},
] as const;

export const CONVERT_COST = {file: 1, resource: 4};

/** Planning and failed builds cost 0 credits and are shown with this word. */
export const FREE_WORD = 'FREE';

// ─── Version A: "Pain → solution" ────────────────────────────────────────────

export const VERSION_A = {
  hook: {
    eyebrow: 'FiveM · RP servers',
    headline: 'Still writing\nRP scripts\n*by hand?*',
  },
  pain: {
    eyebrow: 'The old way',
    items: [
      {
        text: 'Hours\nof Lua',
        // An analog clock spinning through the hours (no text).
        visual: 'clock',
        detail: [] as string[],
      },
      {
        text: 'Broken\nresources',
        // A server console error.
        visual: 'error',
        detail: [
          '[script:fishing] SCRIPT ERROR:',
          '@fishing/server.lua:42:',
          'attempt to index a nil value',
          "(global 'QBCore')",
        ],
      },
      {
        text: 'Monthly\nsubscriptions',
        // A billing history renewing every month.
        visual: 'renewals',
        detail: ['Jan · Subscription renewed', 'Feb · Subscription renewed', 'Mar · Subscription renewed'],
      },
    ],
  },
  fix: {
    eyebrow: BRAND_NAME,
    /** The caption above the mock app changes with each step. */
    steps: ['Describe\nyour script.', 'See the price\n*before you click.*', 'Get your\n*script.*'],
    frameworks: ['QBCore', 'ESX', 'Qbox'],
    placeholder: 'Describe your script…',
    prompt: 'A fishing job with boat rental and a fish market that pays per catch.',
    sendLabel: 'Generate',
    building: 'Building your resource…',
    resultTitle: 'Fishing job',
    resourceFolder: 'resources/fishing_job',
    files: ['fxmanifest.lua', 'client.lua', 'server.lua', 'config.lua'],
    /** The tab whose code is shown (see SAMPLE_SERVER_LUA below). */
    openFile: 'server.lua',
  },
  offer: {
    eyebrow: 'Pricing',
    headline: 'Buy credits *once.*',
    sub: 'No subscription. Credits never expire.',
  },
};

// ─── Version B: "Price-first / speed" ────────────────────────────────────────

export const VERSION_B = {
  hook: {
    headline: '1 credit =\n1 script.',
    /** The price that slams in. Defaults to the highlighted pack's price per
     *  credit (Builder: €19.99 / 50 = €0.40); replace with a string to
     *  override, e.g. '€0.40.' */
    price: `${perCreditText()}.`,
    note: `per credit with ${highlightPack().name}`,
  },
  list: {
    eyebrow: 'What a credit buys',
    /** A row with 0 credits shows FREE_WORD and gets the big hit. */
    rows: [
      {label: `${SCRIPT_TIERS[0].name} script`, credits: SCRIPT_TIERS[0].credits},
      {label: `${SCRIPT_TIERS[1].name} script`, credits: SCRIPT_TIERS[1].credits},
      {label: `${SCRIPT_TIERS[2].name} script`, credits: SCRIPT_TIERS[2].credits},
      {label: 'Convert a file', credits: CONVERT_COST.file},
      {label: 'Failed build', credits: 0},
    ],
    caption: 'Every button shows its price\n*before you click.*',
  },
  noSubscription: {
    eyebrow: 'Buy credits once',
    lines: ['*No*\nsubscription.', 'Credits\n*never* expire.'],
    /** Key/value lines typed out under the two statements. */
    specs: [
      ['subscription', 'none'],
      ['credits expire', 'never'],
      ['payment', ONE_TIME_LABEL],
    ] as [string, string][],
  },
  builder: {
    perCredit: `${perCreditText()} per credit`,
  },
};

// ─── Optional music ──────────────────────────────────────────────────────────

/** Put an audio file you have the rights to in public/audio/ and set its
 *  path here, e.g. 'audio/track.mp3'. Leave '' for a silent video. */
export const MUSIC = {
  VersionA: {file: '', volume: 0.7},
  VersionB: {file: '', volume: 0.7},
  fadeInSeconds: 0.3,
  fadeOutSeconds: 1.2,
  /** Music volume while the voice speaks, relative to `volume`. */
  underVoice: 0.3,
};

// ─── Voiceover ───────────────────────────────────────────────────────────────

/**
 * The narration, one line per beat. `at` is when the line starts, in seconds
 * from the start of the video, timed to the picture. After changing anything
 * here run `npm run voice`: it regenerates the audio, speeds up a line that
 * would run into the next one, and reports any that still don't fit. A render
 * stops with an error if the audio is older than these lines.
 *
 * Write lines the way they are said: "four ninety-nine", not "€4.99".
 * "RP" is read as the letters R-P.
 */
export const VOICE = {
  /** A Kokoro voice. af_heart is its most natural; also af_bella (US female),
   *  am_michael and am_fenrir (US male), bf_emma and bm_george (British). */
  voice: 'af_heart',
  /** Voice level in the mix. The mono clips land at -3 dB in each stereo
   *  channel; 1.3 makes the video about -14 LUFS with peaks near -2 dBTP. */
  volume: 1.3,
  /** A line squeezed into its slot never gets faster than this. */
  maxSpeed: 1.3,
  VersionA: {
    enabled: true,
    /** 1 = the voice's natural pace. */
    speed: 1.0,
    lines: [
      {at: 0.1, text: 'Still writing RP scripts by hand?'},
      {at: 3.05, text: 'Hours of Lua.'},
      {at: 4.78, text: 'Broken resources.'},
      {at: 6.5, text: 'Monthly subscriptions.'},
      {at: 8.55, text: `Meet ${BRAND_NAME}.`},
      {at: 10.4, text: 'Describe the script you need.'},
      {at: 12.6, text: 'Every button shows its price before you click.'},
      {at: 15.3, text: 'A standard script is one credit.'},
      {at: 17.5, text: "And if a build fails, it's free."},
      {at: 20.15, text: 'Buy credits once. No subscription. Credits never expire.'},
      // Starter's price, said aloud.
      {at: 24.2, text: 'Packs start at four ninety-nine.'},
      {at: 26.7, text: `Go to ${SPOKEN_URL}. Use code ${spokenCode(PROMO_CODES.VersionA)}.`},
    ],
  },
  VersionB: {
    enabled: true,
    speed: 1.1,
    lines: [
      // Ends on VERSION_B.hook.price, said aloud.
      {at: 0.05, text: 'One credit, one script. Forty cents.'},
      {at: 2.3, text: 'Standard: one credit.'},
      {at: 3.85, text: 'Advanced: four.'},
      // The rows land every 1.5 s, too quick for "RP Forge two point oh",
      // so this line starts a beat early and the next one a beat late.
      {at: 5.2, text: 'The two point oh model: eight.'},
      {at: 7.05, text: 'Convert a file: one.'},
      {at: 8.9, text: 'Failed build? Free.'},
      {at: 11.15, text: 'Every button shows its price before you click.'},
      {at: 15.1, text: 'No subscription. Credits never expire.'},
      {at: 17.7, text: 'Buy once, use them whenever you want.'},
      {at: 22.15, text: 'Builder: fifty credits for nineteen ninety-nine.'},
      {at: 24.9, text: "That's forty cents a credit."},
      {at: 26.7, text: `Go to ${SPOKEN_URL}. Use code ${spokenCode(PROMO_CODES.VersionB)}.`},
    ],
  },
};

// ─── Code shown on screen ────────────────────────────────────────────────────

/** Scrolls behind Version A's hook, typed fast. */
export const SAMPLE_HOOK_LUA = `local QBCore = exports['qb-core']:GetCoreObject()
local onDuty, rented = false, nil

local function notify(msg, kind)
  QBCore.Functions.Notify(msg, kind or 'primary')
end

RegisterNetEvent('fishing:client:rentBoat', function()
  if rented then return notify('Return your boat first', 'error') end
  local model = joaat(Config.Boat)
  RequestModel(model)
  while not HasModelLoaded(model) do Wait(0) end
  local c = Config.Dock
  rented = CreateVehicle(model, c.x, c.y, c.z, c.w, true, false)
  SetVehicleNumberPlateText(rented, 'FISH' .. math.random(100, 999))
  TaskWarpPedIntoVehicle(PlayerPedId(), rented, -1)
  TriggerEvent('vehiclekeys:client:SetOwner', GetVehicleNumberPlateText(rented))
  SetModelAsNoLongerNeeded(model)
end)

CreateThread(function()
  while true do
    local sleep = 1000
    local pos = GetEntityCoords(PlayerPedId())
    for _, spot in ipairs(Config.Spots) do
      if #(pos - spot.coords) < 20.0 then
        sleep = 0
        DrawMarker(1, spot.coords.x, spot.coords.y, spot.coords.z - 1.0,
          0, 0, 0, 0, 0, 0, 2.0, 2.0, 0.5, 249, 115, 22, 120)
      end
    end
    Wait(sleep)
  end
end)

RegisterNetEvent('fishing:client:cast', function()
  local ped = PlayerPedId()
  if IsPedInAnyVehicle(ped, false) then return end
  TaskStartScenarioInPlace(ped, 'WORLD_HUMAN_STAND_FISHING', 0, true)
  QBCore.Functions.Progressbar('fishing', 'Fishing...', 8000, false, true, {
    disableMovement = true, disableCombat = true,
  }, {}, {}, {}, function()
    ClearPedTasks(ped)
    TriggerServerEvent('fishing:server:catch')
  end)
end)`;

/** The generated file shown in Version A's mock app. */
export const SAMPLE_SERVER_LUA = `local QBCore = exports['qb-core']:GetCoreObject()

RegisterNetEvent('fishing:server:sell', function()
  local src = source
  local Player = QBCore.Functions.GetPlayer(src)
  if not Player then return end
  local pos = GetEntityCoords(GetPlayerPed(src))
  if #(pos - Config.Market) > 5.0 then return end
  local fish = Player.Functions.GetItemByName('fish')
  if not fish or fish.amount < 1 then return end
  local pay = fish.amount * Config.FishPrice
  if Player.Functions.RemoveItem('fish', fish.amount) then
    Player.Functions.AddMoney('cash', pay, 'fish-market')
  end
end)`;

// ─── Derived values (no need to edit) ────────────────────────────────────────

function highlightPack() {
  return PACKS.find((p) => p.key === HIGHLIGHT_PACK) ?? PACKS[1];
}

function perCreditText() {
  const p = highlightPack();
  return `${CURRENCY}${(p.price / p.credits).toFixed(2)}`;
}

/** "SHORTS-A" → "shorts A", so the voice reads the code, not "shorts uh". */
function spokenCode(code: string) {
  return code
    .split(/[-_\s]+/)
    .map((part) => (part.length === 1 ? part.toUpperCase() : part.toLowerCase()))
    .join(' ');
}
