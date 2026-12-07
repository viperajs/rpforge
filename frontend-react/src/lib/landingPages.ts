/**
 * The public SEO landing pages: one per framework generator, one for the
 * converter. Pure data — pages/Landing.tsx renders it in the app, the build
 * prerenders the same component into dist/<path>/index.html (prerender.ts), and
 * seo.ts reads the head tags from here, so the raw HTML a crawler gets, the SPA
 * and the sitemap can't drift apart (tests/landing.test.mjs checks all three).
 *
 * Every claim here must hold for the live product. The framework facts follow
 * backend/script_prompt.py's build profiles and docs/framework-research/; the
 * code samples are real ScriptForge output from the 2026-10-03 benchmark run
 * (benchmarks/results/2026-10-03-after-fixes/raw/), copied verbatim.
 */

/** Date the page copy last changed. The sitemap's <lastmod> must match it. */
export const LANDING_LASTMOD = '2026-11-20';

export interface LandingSection {
  heading: string;
  paragraphs: string[];
  bullets?: string[];
}

export interface LandingTable {
  caption: string;
  head: string[];
  rows: string[][];
}

export interface LandingPage {
  path: string;
  /** Full <title>, unique per page. */
  title: string;
  /** Meta description, unique per page, ≤ 160 characters. */
  description: string;
  eyebrow: string;
  /** The page's one <h1>. */
  h1: string;
  lead: string;
  /** One plain line under the lead: the libraries a generated script can use. */
  stackNote?: string;
  sections: LandingSection[];
  example: {
    heading: string;
    intro: string;
    prompt: string;
    promptNote: string;
    file: string;
    code: string;
    caption: string;
    /** Repo-relative raw model output the code is copied from (the test
     * checks every line against it). */
    source: string;
    after?: string[];
  };
  table?: LandingTable;
  faq: { q: string; a: string }[];
  cta: { heading: string; body: string; label: string; to: string };
  /** Other public pages linked at the bottom (lib/pageLinks.ts has their labels). */
  related: string[];
}

const QBCORE_SELL = `QBCore.Functions.CreateCallback('qb-fishingjob:server:sell', function(source, cb, key, amount)
    local src = source
    local Player, cid = getIdentity(src)
    if not Player then return cb({ ok = false, error = 'Player not loaded.' }) end
    if type(key) ~= 'string' or not FishByKey[key] then return cb({ ok = false, error = 'Unknown fish.' }) end
    if type(amount) ~= 'number' or amount ~= math.floor(amount) or amount < 1 or amount > 1000 then
        return cb({ ok = false, error = 'Invalid amount.' })
    end
    if busy[src] then return cb({ ok = false, error = 'Please wait.' }) end
    if onCooldown(src, 1000) then return cb({ ok = false, error = 'Slow down.' }) end
    local _, coords = pedInfo(src)
    if not coords or not nearMarket(coords) then return cb({ ok = false, error = 'You are not at the fish market.' }) end

    busy[src] = true
    local fish = FishByKey[key]
    local affected = MySQL.update.await('UPDATE fishing_catch SET amount = amount - ? WHERE citizenid = ? AND fish = ? AND amount >= ?', { amount, cid, key, amount })
    if affected ~= 1 then
        busy[src] = nil
        local m = buildMarket(cid)
        m.ok = false
        m.error = 'You do not have that many.'
        return cb(m)
    end

    Player = QBCore.Functions.GetPlayer(src)
    if not Player or Player.PlayerData.citizenid ~= cid then
        MySQL.update.await('UPDATE fishing_catch SET amount = amount + ? WHERE citizenid = ? AND fish = ?', { amount, cid, key })
        busy[src] = nil
        return cb({ ok = false, error = 'Player unavailable.' })
    end

    local payout = fish.price * amount
    local ok, res = pcall(Player.Functions.AddMoney, ServerConfig.SaleAccount, payout, 'fishing-market-sale')
    if not ok then
        print(('[qb-fishingjob] RECONCILE: sale payout error for %s, %dx %s ($%d): %s'):format(cid, amount, key, payout, tostring(res)))
        busy[src] = nil
        return cb({ ok = false, error = 'Payment error. Contact staff.' })
    end
    if res == false then
        MySQL.update.await('UPDATE fishing_catch SET amount = amount + ? WHERE citizenid = ? AND fish = ?', { amount, cid, key })
        busy[src] = nil
        local m = buildMarket(cid)
        m.ok = false
        m.error = 'Payment failed. Your fish were returned.'
        return cb(m)
    end

    MySQL.update.await('DELETE FROM fishing_catch WHERE citizenid = ? AND amount = 0', { cid })
    local m = buildMarket(cid)
    busy[src] = nil
    m.message = ('Sold %dx %s for $%d.'):format(amount, fish.label, payout)
    cb(m)
end)`;

const ESX_BUY = `local ESX = exports['es_extended']:getSharedObject()

local busy = {}
local lastBuy = {}

local function nearCounter(src)
    local ped = GetPlayerPed(src)
    if not ped or ped == 0 then return false end
    local pos = GetEntityCoords(ped)
    for _, c in ipairs(Config.Counters) do
        if #(pos - c.coords) <= Config.ServerMaxDistance then
            return true
        end
    end
    return false
end

local function itemCount(xPlayer)
    local item = xPlayer.getInventoryItem(Config.Item)
    return item and item.count or 0
end

ESX.RegisterServerCallback('coffee_counter:buy', function(source, cb)
    local src = source
    local xPlayer = ESX.GetPlayerFromId(src)
    if not xPlayer then return cb({ ok = false, code = 'failed' }) end

    if busy[src] then return cb({ ok = false, code = 'cooldown' }) end
    local now = GetGameTimer()
    if lastBuy[src] and now - lastBuy[src] < Config.PurchaseCooldownMs then
        return cb({ ok = false, code = 'cooldown' })
    end
    busy[src] = true
    lastBuy[src] = now

    local code = 'failed'
    local ok = false

    repeat
        if not nearCounter(src) then code = 'too_far'; break end

        local price = Config.Price
        local cash = xPlayer.getMoney()
        if cash < price then code = 'not_enough_cash'; break end
        if not xPlayer.canCarryItem(Config.Item, 1) then code = 'cannot_carry'; break end

        -- ESX removeMoney has no documented return value: verify via balance change
        local called = pcall(function() xPlayer.removeMoney(price, 'Coffee purchase') end)
        local removed = called and xPlayer.getMoney() == cash - price
        if not removed then
            local diff = (cash - price) - xPlayer.getMoney()
            if called and diff < 0 then
                xPlayer.addMoney(-diff, 'Coffee purchase correction')
            end
            break
        end

        local before = itemCount(xPlayer)
        pcall(function() xPlayer.addInventoryItem(Config.Item, 1) end)
        if itemCount(xPlayer) ~= before + 1 then
            xPlayer.addMoney(price, 'Coffee purchase refund')
            break
        end

        ok = true
        code = 'ok'
        MySQL.insert('INSERT INTO coffee_purchases (identifier, item, price) VALUES (?, ?, ?)',
            { xPlayer.getIdentifier(), Config.Item, price })
    until true

    busy[src] = nil
    cb({ ok = ok, code = code })
end)`;

const QBOX_SELL = `-- The client only names the item. Quantity comes from the server-side inventory count,
-- capped by Config.MaxSellAmount; the price comes from server-side Config.
lib.callback.register('qbx_hunting:server:sell', function(source, item)
    local src = source
    if type(item) ~= 'string' then return { ok = false, message = 'Invalid item.' } end
    local entry = Config.SellItems[item]
    if not entry then return { ok = false, message = 'Invalid item.' } end

    local cid = getCitizenId(src)
    if not cid then return { ok = false, message = 'Not logged in.' } end
    if busy[src] then return { ok = false, message = 'Please wait.' } end
    if onCooldown(src, 'sell', 1000) then return { ok = false, message = 'Slow down.' } end
    if not nearLodge(src) then return { ok = false, message = 'You are too far from the butcher.' } end

    busy[src] = true
    local remaining = licenseRemaining(cid)
    if not remaining or getCitizenId(src) ~= cid then
        busy[src] = nil
        return { ok = false, message = 'The butcher is unavailable.' }
    end
    if remaining <= 0 then
        busy[src] = nil
        return { ok = false, expired = true, licenseRemaining = 0, message = 'The butcher only buys from licensed hunters.' }
    end

    local owned = math.floor(tonumber(exports.ox_inventory:Search(src, 'count', item)) or 0)
    local amount = math.min(owned, Config.MaxSellAmount)
    if amount < 1 then
        busy[src] = nil
        return { ok = false, counts = itemCounts(src), message = 'You have nothing of that to sell.' }
    end

    local payout = entry.price * amount
    if not exports.ox_inventory:RemoveItem(src, item, amount) then
        busy[src] = nil
        return { ok = false, counts = itemCounts(src), message = 'Could not take the items.' }
    end
    if not exports.qbx_core:AddMoney(src, Config.SellAccount, payout, 'hunting-sale') then
        if not exports.ox_inventory:AddItem(src, item, amount) then
            print(('[qbx_hunting] RECONCILE: %s lost %dx %s (payment and restore failed)'):format(cid, amount, item))
        end
        busy[src] = nil
        return { ok = false, counts = itemCounts(src), message = 'Payment failed; items returned.' }
    end

    busy[src] = nil
    return {
        ok = true,
        counts = itemCounts(src),
        licenseRemaining = remaining,
        message = ('Sold %dx %s for $%d.'):format(amount, entry.label, payout)
    }
end)`;

// Lines of the ESX build above, in order, with the skipped ones marked.
const ESX_CONVERT_INPUT = `ESX.RegisterServerCallback('coffee_counter:buy', function(source, cb)
    local src = source
    local xPlayer = ESX.GetPlayerFromId(src)
    if not xPlayer then return cb({ ok = false, code = 'failed' }) end
    -- … cooldown lines skipped …
        if not nearCounter(src) then code = 'too_far'; break end

        local price = Config.Price
        local cash = xPlayer.getMoney()
        if cash < price then code = 'not_enough_cash'; break end
        if not xPlayer.canCarryItem(Config.Item, 1) then code = 'cannot_carry'; break end
    -- … the rest of the purchase skipped …`;

/** The ox libraries a generated script can use, on every framework: the Qbox
 * build profile is written on ox_lib and ox_inventory (backend/script_prompt.py),
 * a build that needs a target or a database is given ox_target and oxmysql
 * (ai/prompts/scriptforge_system.md, ai/prompt_builder_spec.py), and a
 * QBCore or ESX build uses ox_inventory or ox_target when the description
 * names them. The home page shows the same line. */
export const OX_LIBRARIES = ['ox_lib', 'ox_target', 'ox_inventory', 'oxmysql'] as const;
export const OX_STACK_LINE =
  'Generated scripts can use the ox stack: ox_lib, ox_target, ox_inventory and oxmysql.';

const BENCHMARK_NOTE =
  'from our benchmark run of 2026-10-03, where the same description went through the production ScriptForge pipeline. Copied as it came out, comments included';

export const LANDING_PAGES: LandingPage[] = [
  {
    path: '/qbcore-script-generator',
    title: 'QBCore Script Generator — AI FiveM Scripts | RP Forge',
    description:
      'Describe a QBCore resource in plain English and get every file: fxmanifest, client, server, config and NUI, written for qb-core and checked before you get it.',
    eyebrow: 'QBCore script generator',
    h1: 'QBCore script generator for FiveM',
    lead:
      'Describe the resource you want for your QBCore server and ScriptForge writes the whole thing — fxmanifest.lua, client and server Lua, config and any NUI page — against the qb-core API, then checks it before you download it.',
    stackNote: OX_STACK_LINE,
    sections: [
      {
        heading: 'What it does',
        paragraphs: [
          'ScriptForge is a chat. Pick QBCore, write what the script should do in a few sentences, and send it. The files are written while you watch, and the finished resource comes as a zip with a README that lists the install steps, the dependencies it needs and the results of the automatic checks. If something should change, say so in the same chat and the resource is updated.',
          'You do not have to know every detail up front. Turn on Plan and you first get a free plan: the files, events, config options and dependencies the script will have. Edit it, ask for changes, and only build when it says what you want.',
        ],
      },
      {
        heading: 'Written for qb-core, not for "any framework"',
        paragraphs: [
          'Every QBCore build is given a framework profile, checked against the qb-core, qb-inventory and qb-banking source, that tells the model how to talk to the framework. Some of its rules:',
        ],
        bullets: [
          "Fetch the core object with exports['qb-core']:GetCoreObject(), once per file, and nil-check QBCore.Functions.GetPlayer(source) in server handlers.",
          'Money types are cash, bank and crypto. A qb-core bank account can go negative, so compare Player.PlayerData.money.bank with the price before charging the bank.',
          "Move items with Player.Functions.AddItem / RemoveItem or qb-inventory's exports. A negative amount would add items, so a count that comes from the client must be a whole number of at least 1.",
          'A usable item removes itself inside its CreateUseableItem callback, because using an item does not consume it.',
          'Require qb-target, ox_lib, an inventory resource or oxmysql only when the script actually uses them.',
        ],
      },
      {
        heading: 'Checked before you get it',
        paragraphs: [
          "Every build is compiled as Lua 5.4 — FiveM's own syntax such as backtick hashes and compound assignment is understood — and scanned by FiveM-specific security rules: payouts that trust a price or amount sent by the client, purchases without a balance check, server-only events exposed to clients, SQL built from strings. The manifest is checked against the files, and a NUI page against the Lua that drives it. A draft that fails is corrected once before you see it, and the report ships in the README so you know what was found.",
          "Automatic checks are not a guarantee. Test a new resource on a development server before you put it on a live one.",
        ],
      },
    ],
    example: {
      heading: 'Example: a QBCore fishing job',
      intro: 'One description, sent with QBCore selected:',
      prompt:
        'Fishing job: rent a boat at the pier for $500 (returned on boat return), fish at three configurable spots with an ox_lib skill check, and sell fish at the fish market. Fish prices are defined on the server only.',
      promptNote: 'The fish market\'s sell callback from the server file it wrote:',
      file: 'server/main.lua',
      code: QBCORE_SELL,
      source: 'benchmarks/results/2026-10-03-after-fixes/raw/qb-fishing-job/rpforge-2.0.final.txt',
      caption: `Real output of the RPForge 2.0 tier, ${BENCHMARK_NOTE}. The same resource also had fxmanifest.lua, a shared and a server-only config, the client file, the SQL table and a NUI page.`,
      after: [
        'The amount is checked on the server, the player has to be at the market, the price comes from a server-only config, and the fish are taken in one conditional UPDATE before the money is paid — and given back if the payment fails.',
      ],
    },
    faq: [
      {
        q: 'Do I need to know Lua to use it?',
        a: 'No. You describe the behaviour in plain words. Knowing a little Lua helps when you read the README or want to adjust a config value, but the resource comes complete — not as a snippet you have to finish.',
      },
      {
        q: 'Which inventory and target resources does it use?',
        a: "By default the build targets qb-inventory's API for items and only adds a target resource when the script needs one. If your server runs something else — ox_inventory or ox_target, for example — name it in your description so the code is written for it.",
      },
      {
        q: 'Can I change the script after it is generated?',
        a: 'Yes. Ask for the change in the same chat ("add a cooldown", "pay into the bank instead") and the resource is rebuilt with it. Every chat and its files stay in your history.',
      },
      {
        q: 'Can I write the description in another language?',
        a: 'Descriptions in English and Bulgarian are understood. The generated code, its comments and the README are always in English.',
      },
      {
        q: 'What does a script cost?',
        a: 'Generation uses prepaid credits: a pack you buy once, or a monthly plan you can cancel any time. The send button shows the credit price before you send, planning a script is free, and a generation that fails is not charged.',
      },
    ],
    cta: {
      heading: 'Build your QBCore script',
      body: 'Open ScriptForge, pick QBCore and describe what the script should do.',
      label: 'Open ScriptForge',
      to: '/scriptforge',
    },
    related: ['/esx-script-generator', '/qbox-script-generator', '/fivem-framework-converter', '/qbcore-vs-qbox'],
  },
  {
    path: '/esx-script-generator',
    title: 'ESX Script Generator — AI FiveM Scripts | RP Forge',
    description:
      'Generate complete ESX Legacy resources for FiveM from a plain-English description: es_extended API, balance and carry checks, README and automatic code checks.',
    eyebrow: 'ESX script generator',
    h1: 'ESX script generator for FiveM',
    lead:
      'Write what your ESX resource should do and ScriptForge builds every file for es_extended — manifest, client, server, config and NUI — then compiles and checks the result before you download it.',
    stackNote: OX_STACK_LINE,
    sections: [
      {
        heading: 'From a description to a resource',
        paragraphs: [
          'Choose ESX in ScriptForge and describe the script: what the player does, where, what it costs and who may use it. The files are written in front of you and arrive as one zip with a README covering installation, dependencies and the check results. Changes go in the same chat; the resource is updated rather than started from scratch.',
          'For larger ideas, switch on Plan. The free plan lists the files, events, config options and dependencies before anything is built, and you can edit it until it matches the server you run.',
        ],
      },
      {
        heading: 'The ESX details it gets right',
        paragraphs: [
          'ESX has habits that trip up generic code. Every ESX build is given a framework profile, checked against es_extended 1.15.2 and its addons. Some of its rules:',
        ],
        bullets: [
          "Get ESX from @es_extended/imports.lua or exports['es_extended']:getSharedObject() — never the old esx:getSharedObject event.",
          "Accounts are 'money', 'bank' and 'black_money'. There is no 'cash' account.",
          'removeAccountMoney does not check the balance, so read xPlayer.getAccount(name).money first instead of trusting its return value.',
          'Amounts and counts are whole numbers of at least 1, and canCarryItem runs before addInventoryItem, which checks no weight on its own.',
          'Job checks read xPlayer.job.name and the numeric grade; an on-duty check is job.onDuty ~= false, and ESX.DoesJobExist runs before setJob.',
          'Server callbacks use ESX.RegisterServerCallback and answer on every path; notifications go through xPlayer.showNotification.',
        ],
      },
      {
        heading: 'Checks on every build',
        paragraphs: [
          "The Lua is compiled as Lua 5.4 with FiveM's syntax extensions understood, then scanned for the mistakes that cost servers money: a client-chosen price or quantity paid out, a purchase without a balance check, string-built SQL, a reward handler with no server-side distance or cooldown check. The manifest is compared with the files, and a NUI page with the messages and callbacks its Lua uses. A failing draft gets one correction before delivery, and the findings are written into the README.",
          'Treat the checks as a safety net, not a promise: run a new resource on a test server first.',
        ],
      },
    ],
    example: {
      heading: 'Example: an ESX coffee counter',
      intro: 'The description, sent with ESX selected:',
      prompt:
        "Coffee shop counter using ox_target: players buy a coffee for $5 (cash) and receive the 'coffee' item. Show an error if they cannot afford it.",
      promptNote: 'The purchase handler from the server file it wrote:',
      file: 'server.lua',
      code: ESX_BUY,
      source: 'benchmarks/results/2026-10-03-after-fixes/raw/esx-coffee-shop/rpforge-standard.final.txt',
      caption: `Real output of the Standard tier, ${BENCHMARK_NOTE}. The resource also had fxmanifest.lua, config.lua, client.lua with the ox_target zone, an SQL file and a small NUI page.`,
      after: [
        'The price is read from the config on the server, the player must stand at a counter, the cash is compared before anything is taken, and the coffee is only handed over when it fits — the money goes back if it does not arrive.',
      ],
    },
    faq: [
      {
        q: 'Which ESX version is the code written for?',
        a: 'Current ESX Legacy (es_extended 1.15). Where older ESX differs — the on-duty field, for example — the generated check is written so it still works there.',
      },
      {
        q: 'Does it work with ox_inventory on ESX?',
        a: 'Name ox_inventory or ox_target in your description so the build is written for them. Otherwise it targets the xPlayer item functions ESX provides.',
      },
      {
        q: 'Will it create the database tables?',
        a: "A script that stores data uses oxmysql with parameterised queries. The README's Database Setup section tells you which SQL to run before the first start.",
      },
      {
        q: 'Can I start from a plan instead of code?',
        a: 'Yes. Plan is free: you see and edit the files, events, config options and dependencies, and only the build itself uses credits.',
      },
      {
        q: 'What happens if a generation fails?',
        a: "You are not charged. Credits are held when a build starts and only kept when the build is delivered; an incomplete build, or one whose Lua still won't compile after the automatic retry, gives them back.",
      },
    ],
    cta: {
      heading: 'Build your ESX script',
      body: 'Open ScriptForge, pick ESX and say what the resource should do.',
      label: 'Open ScriptForge',
      to: '/scriptforge',
    },
    related: ['/qbcore-script-generator', '/qbox-script-generator', '/fivem-framework-converter'],
  },
  {
    path: '/qbox-script-generator',
    title: 'Qbox Script Generator for qbx_core | RP Forge',
    description:
      'AI script generator for Qbox servers: qbx_core exports, ox_lib callbacks and ox_inventory items, with every file of the resource checked before download.',
    eyebrow: 'Qbox script generator',
    h1: 'Qbox script generator for FiveM',
    lead:
      'Qbox is not QBCore with a new name. ScriptForge writes Qbox resources the Qbox way — qbx_core exports, ox_lib and ox_inventory — and delivers every file with a README and the results of its checks.',
    stackNote: OX_STACK_LINE,
    sections: [
      {
        heading: 'How it works',
        paragraphs: [
          'Select Qbox in ScriptForge and describe the resource. You can watch the manifest, client and server files, config and NUI page being written, then download the zip, read the README or send it to your server. Follow-up messages in the same chat change the resource; nothing is lost between versions.',
          'Plan is optional and free: it lays out the files, events, config options and dependencies so you can correct the design before the build.',
        ],
      },
      {
        heading: 'Native Qbox, not the QBCore bridge',
        paragraphs: [
          "qbx_core still answers old QBCore calls through a compatibility bridge, but many of that bridge's functions are marked deprecated in qbx_core's source. Every Qbox build is given a framework profile, checked against qbx_core, ox_lib and ox_inventory's source, that keeps the code off it. Some of its rules:",
        ],
        bullets: [
          'Get players from exports.qbx_core:GetPlayer(source) with a nil check, and pass the source as a number — a string is read as a citizenid.',
          'Move money with exports.qbx_core:AddMoney / RemoveMoney. A Qbox bank account has no floor, so compare the balance before a bank charge.',
          "Server callbacks use lib.callback.register; the client calls lib.callback.await(name, false, ...), because the second argument is a delay, not data.",
          'Items go through ox_inventory: CanCarryItem before AddItem, and RemoveItem\'s result is checked before anything is paid.',
          'Job grades are numbers, job types such as leo and ems are available, and usable items are registered with exports.qbx_core:CreateUseableItem.',
          'Spawn vehicles with qbx.spawnVehicle inside pcall; keys come from qbx_vehiclekeys, which takes the vehicle entity.',
        ],
      },
      {
        heading: 'Checked like every build',
        paragraphs: [
          "Each resource is compiled as Lua 5.4 (FiveM's syntax extensions included), scanned for client-trusted payouts, purchases without a balance check, string-built SQL and commands without a permission check, and its manifest and NUI wiring are compared with the files. One automatic correction pass runs when a draft fails, and the README reports what the checks found.",
          'No automatic check replaces a test run: try a new resource on a development server before going live.',
        ],
      },
    ],
    example: {
      heading: 'Example: a Qbox hunting resource',
      intro: 'The description, sent with Qbox selected:',
      prompt:
        'Hunting: buy a hunting license, hunt deer inside a configured hunting zone with a hunting rifle, skin carcasses (requires a knife) for meat and pelts, and sell them to a butcher. Killing deer outside the zone fines the player $2,000.',
      promptNote: "The butcher's sell callback from the server file it wrote:",
      file: 'server/main.lua',
      code: QBOX_SELL,
      source: 'benchmarks/results/2026-10-03-after-fixes/raw/qbx-hunting/rpforge-2.0.final.txt',
      caption: `Real output of the RPForge 2.0 tier, ${BENCHMARK_NOTE}. The full resource also had fxmanifest.lua, config.lua, the client file, an SQL table for licenses and a NUI page.`,
      after: [
        'The client only names the item. The quantity is what the player really holds, the price is server config, the items are removed before the money is paid, and they are restored if the payment fails.',
      ],
    },
    faq: [
      {
        q: 'Is Qbox code different from QBCore code?',
        a: 'Yes. Qbox has no core object to fetch, uses ox_lib callbacks and ox_inventory, and keys job grades by number where QBCore uses strings. A QBCore script can run on Qbox through the bridge, but native Qbox code does not depend on it.',
      },
      {
        q: 'What do I need on the server?',
        a: 'The resources a Qbox server already runs: qbx_core, ox_lib and ox_inventory, plus oxmysql when the script stores data. Each resource\'s README lists its dependencies.',
      },
      {
        q: 'Can I convert a QBCore script to Qbox instead?',
        a: 'Yes — the Framework Converter ports an existing QBCore or ESX resource to Qbox and keeps its behaviour.',
      },
      {
        q: 'Can I send the script straight to my server?',
        a: 'Pair your server once with the free Deploy to Server companion and send a script to it from its result card. The files land in the companion\'s folder; you move the resource into place and ensure it yourself.',
      },
      {
        q: 'How is it paid for?',
        a: 'With prepaid credits: a pack you buy once, or a monthly plan you can cancel any time. Every button shows its price first, planning a script costs nothing, and a failed generation is never charged.',
      },
    ],
    cta: {
      heading: 'Build your Qbox script',
      body: 'Open ScriptForge, pick Qbox and describe the resource.',
      label: 'Open ScriptForge',
      to: '/scriptforge',
    },
    related: ['/qbcore-script-generator', '/esx-script-generator', '/fivem-framework-converter', '/qbcore-vs-qbox'],
  },
  {
    path: '/fivem-framework-converter',
    title: 'FiveM Framework Converter — QBCore, ESX & Qbox | RP Forge',
    description:
      'Convert a FiveM script or a whole resource between QBCore, ESX and Qbox: the same features and checks on the new framework\'s API, checked automatically.',
    eyebrow: 'FiveM framework converter',
    h1: 'Convert FiveM scripts between QBCore, ESX and Qbox',
    lead:
      'Moving to another framework does not mean rewriting every resource by hand. Attach a resource written for QBCore, ESX or Qbox, choose the target, and get the same script on the new framework\'s API.',
    sections: [
      {
        heading: 'What the converter does',
        paragraphs: [
          'The converter lives in ScriptForge\'s Convert mode. Attach the resource as a .zip — or paste a single file — pick the framework it is written for and the one you want, and see the price before you start. A single file and a whole resource start at different prices, and a large one is priced by its size; either way a conversion is one charge, however many files it has.',
          'A whole resource is converted in one pass, so the files stay consistent with each other: event names still match between client and server, fxmanifest.lua dependencies and imports switch to the new framework, every config key another file reads is still defined, and money and item calls change the same way in every file.',
        ],
      },
      {
        heading: 'A port, not a rewrite',
        paragraphs: [
          'The goal is the same script on another framework, not a new one. Every conversion is given the same rules. They are instructions to the model, not a promise, so compare the result with your original:',
        ],
        bullets: [
          'It is told to keep every check the source makes — job, grade, on-duty, money and items, distance, cooldowns, input validation — and to add no new gameplay restriction.',
          'Notifications go to the same players with the same text, and keep their type (QBCore primary = ESX info = Qbox inform).',
          "An on-duty check is never dropped: QBCore's job.onduty becomes job.onDuty ~= false on ESX.",
          "The resource's own event names stay as they are; only framework events change, such as QBCore:Client:OnPlayerLoaded to esx:playerLoaded.",
          'SQL files pass through unchanged. Job grade definitions switch between string keys (QBCore), number keys (Qbox) and ESX\'s job_grades table.',
        ],
      },
      {
        heading: 'Your files stay yours',
        paragraphs: [
          'A zip is unpacked in your browser and only the source files are sent for conversion. Images, sounds and fonts never leave your computer; when the manifest lists them, the README names them under "Files From Your Original Resource" so you copy them into the converted folder. The converted code then goes through the same automatic checks as a new build — Lua 5.4 compile, FiveM security rules, manifest and NUI wiring — with one correction pass when something fails, and a conversion that does not come out complete is not charged.',
        ],
      },
    ],
    example: {
      heading: 'Example: what changes in a purchase handler',
      intro: 'A Convert-mode request: attach the zip, pick From ESX and To QBCore, and add a note if you like:',
      prompt: 'My server uses ox_target too, keep the counter on it.',
      promptNote: 'Part of a resource you might convert — the start of an ESX purchase handler that ScriptForge wrote:',
      file: 'server.lua (ESX)',
      code: ESX_CONVERT_INPUT,
      source: 'benchmarks/results/2026-10-03-after-fixes/raw/esx-coffee-shop/rpforge-standard.final.txt',
      caption: `Real output of ScriptForge's Standard tier for an ESX coffee counter, ${BENCHMARK_NOTE}; the skipped lines are marked.`,
      after: [
        'On QBCore and Qbox the handler keeps its distance check, its cooldown and its order of checks; the framework calls change. The table below lists the equivalents conversions use, checked against each framework\'s source.',
      ],
    },
    table: {
      caption: 'The same operation in each framework',
      head: ['Operation', 'QBCore', 'ESX', 'Qbox'],
      rows: [
        ['Framework object', "exports['qb-core']:GetCoreObject()", "exports['es_extended']:getSharedObject()", 'none — exports.qbx_core'],
        ['Player on the server', 'QBCore.Functions.GetPlayer(src)', 'ESX.GetPlayerFromId(src)', 'exports.qbx_core:GetPlayer(src)'],
        ['Cash account', "'cash'", "'money'", "'cash'"],
        ['Take cash', "Player.Functions.RemoveMoney('cash', n)", "xPlayer.removeAccountMoney('money', n)", "exports.qbx_core:RemoveMoney(src, 'cash', n)"],
        ['Give an item', "exports['qb-inventory']:AddItem(src, item, n)", 'xPlayer.addInventoryItem(item, n)', 'exports.ox_inventory:AddItem(src, item, n)'],
        ['Server callback', 'QBCore.Functions.CreateCallback', 'ESX.RegisterServerCallback', 'lib.callback.register'],
        ['On duty', 'job.onduty', 'job.onDuty ~= false', 'job.onduty'],
        ['Grade keys in job definitions', "strings ('0')", 'job_grades table', 'numbers (0)'],
      ],
    },
    faq: [
      {
        q: 'Which conversions are supported?',
        a: 'Any direction between QBCore, ESX and Qbox: QBCore to ESX, ESX to Qbox, Qbox to QBCore and so on.',
      },
      {
        q: 'Do I have to convert the whole resource?',
        a: 'No. You can paste one file, which is the cheaper option, or attach the whole resource as a zip. A whole resource keeps its files consistent with each other, so it is the better choice when several files call the framework.',
      },
      {
        q: 'Will my database tables be converted?',
        a: '.sql files are passed through unchanged. If the Lua queries the framework\'s own tables — ESX\'s users table or QBCore\'s players table, for example — read those queries in the result before you run it.',
      },
      {
        q: 'Can I tell the converter about my server?',
        a: 'Yes. Add a note with the conversion — the inventory or target resource you use, a resource name to keep — and it is passed along with the code.',
      },
      {
        q: 'What if the conversion fails?',
        a: 'Then it costs nothing. The price is shown before you convert, and credits are only kept for a complete, delivered conversion.',
      },
    ],
    cta: {
      heading: 'Start with one file, free',
      body: 'Verify your email for 1 free credit and convert a single file with it; a whole resource is one charge, however many files it has. Open ScriptForge in Convert mode, attach your resource and pick the target framework.',
      label: 'Convert a script',
      to: '/scriptforge?mode=convert',
    },
    related: ['/qbcore-script-generator', '/esx-script-generator', '/qbox-script-generator', '/qbcore-vs-qbox'],
  },
];

export const LANDING_BY_PATH: Record<string, LandingPage> = Object.fromEntries(
  LANDING_PAGES.map((p) => [p.path, p]),
);

/** Short link labels (footer, related links). */
export const LANDING_LINK_LABELS: Record<string, string> = {
  '/qbcore-script-generator': 'QBCore script generator',
  '/esx-script-generator': 'ESX script generator',
  '/qbox-script-generator': 'Qbox script generator',
  '/fivem-framework-converter': 'Framework converter',
};

/** Every word a reader sees on the page (code and table excluded) — the
 * test's word count. */
export function landingText(p: LandingPage): string {
  return [
    p.h1, p.lead,
    ...p.sections.flatMap((s) => [s.heading, ...s.paragraphs, ...(s.bullets ?? [])]),
    p.example.heading, p.example.intro, p.example.prompt, p.example.promptNote, p.example.caption,
    ...(p.example.after ?? []),
    ...p.faq.flatMap((f) => [f.q, f.a]),
    p.cta.heading, p.cta.body,
  ].join(' ');
}

/** schema.org FAQPage for the page's FAQ — the same questions and answers the
 * page shows. */
export function faqJsonLd(p: LandingPage): object {
  return {
    '@context': 'https://schema.org',
    '@type': 'FAQPage',
    mainEntity: p.faq.map((f) => ({
      '@type': 'Question',
      name: f.q,
      acceptedAnswer: { '@type': 'Answer', text: f.a },
    })),
  };
}
