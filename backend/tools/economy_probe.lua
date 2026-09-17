--[[ Resource-agnostic economy probe for generated FiveM resources.

    WHAT IT ANSWERS
    Static validation proves a resource parses and that its manifest is honest.
    It cannot prove the economy is sound. The money dupe in rpf_bankheist
    (fixed in d6528af) passed every static check: a 300ms debounce limited how
    FAST grabLoot could be called, not how many times in total.

    THE RULE, which needs no knowledge of the resource:
      1. Seed a plausible server — one civilian carrying items, four police on
         duty (many heist/job scripts gate on police count).
      2. Fire every registered handler once; record which ones grant money.
      3. For each money-granting handler: boot fresh, run a setup pass over the
         other handlers, then fire that one handler N times.
      4. If the total granted scales with N, the payout has no cap.

    THE HEURISTIC, and why it is the weak point: the setup pass SKIPS handlers
    whose names look like failure or teardown (fail/drop/cancel/abort/reset/
    stop/leave/end). Without it the resource tears its own state down between
    rounds and the probe sees nothing. The list was chosen after looking at one
    resource, so treat it as fitted until it has been run on more.

    MEASURED on rpf_bankheist, 200 calls (2026-09-17):
      before d6528af   $3,762 once → $1,108,800   295x   FLAGGED
      after  d6528af   $6,183 once →    $20,790     3x   passes

    SECOND RULE — does the payout depend on what the CLIENT sent?
    Rule 1 of our own server-side security guide is "the client is not a source
    of truth". A handler that pays out `amount` straight from its argument hands
    the economy to anyone with a cheat menu. The probe fires each money-granting
    handler with no argument, then with a huge number, then with a table of
    money-shaped fields, and compares the payouts. If the payout tracks the
    argument, the server is trusting the client.

    FRAMEWORKS: QBCore and ESX, detected from the source. Qbox is untested.

    SCOPE: server Lua only. It executes ~40% of a generated server.lua's
    bytecode lines and none of the client Lua or NUI JavaScript.

    Run: lua5.4 backend/tools/economy_probe.lua [resource-dir ...]
]]

package.path = (arg and arg[0] and arg[0]:gsub("[^/]+$", "") or "") .. "?.lua;" .. package.path
local H = require("fivem_harness")

local CALLS = 200
local SCALE_FLAG = 0.5      -- total/single > CALLS*0.5 ⇒ grows with N

local function is_teardown(name)
  local l = name:lower()
  for _, w in ipairs({ "fail", "drop", "cancel", "abort", "reset",
                       "stop", "leave", "end" }) do
    if l:find(w, 1, true) then return true end
  end
  return false
end

--- Which framework the resource talks to. The probe has to know before it
--- loads anything, because the resource grabs its core object at load time.
local function detect(dir)
  local f = io.open(dir .. "/server.lua", "r")
  if not f then return "qbcore" end
  local src = f:read("a"); f:close()
  if src:find("es_extended", 1, true) or src:find("getSharedObject", 1, true) then
    return "esx"
  end
  return "qbcore"
end

local function seed(fw)
  local add = (fw == "esx") and H.addEsxPlayer or H.addPlayer
  add(1, { items = { thermite = 99, drill = 99, lockpick = 99 } })
  for i = 2, 5 do add(i, { job = "police", onduty = true, grade = 4 }) end
  H.state.db.nextSingle = nil
end

local function boot(dir)
  H.reset()
  local fw = detect(dir)
  if fw == "esx" then H.useESX() end
  H.load(dir, "config.lua")
  H.load(dir, "server.lua")
  seed(fw)
  local names = {}
  for k in pairs(H.handlers) do names[#names+1] = k end
  table.sort(names)
  return names
end

local function money() return (H.state.money[1] or {}).black_money or 0 end

local function probe(dir)
  local names = boot(dir)

  local givers = {}
  for _, ev in ipairs(names) do
    local before = money()
    pcall(function() H.fire(ev, 1) end)
    local d = money() - before
    if d > 0 then givers[#givers+1] = { ev = ev, single = d } end
  end

  local flagged = 0
  print(("\n%s [%s] — %d handlers, %d grant money"):format(dir, detect(dir), #names, #givers))
  for _, g in ipairs(givers) do
    boot(dir)
    for _, ev in ipairs(names) do
      if ev ~= g.ev and not is_teardown(ev) then
        pcall(function() H.fire(ev, 1) end)
      end
    end
    local base = money()
    for _ = 1, CALLS do
      pcall(function() H.fire(g.ev, 1) end)
      H.advance(400)                       -- respect any debounce
    end
    local total = money() - base
    local ratio = g.single > 0 and total / g.single or 0
    local bad = ratio > CALLS * SCALE_FLAG
    if bad then flagged = flagged + 1 end
    print(("  %-28s once $%-8d  x%d $%-10d  (%.0fx)  %s")
          :format(g.ev, g.single, CALLS, total, ratio,
                  bad and "UNCAPPED" or "capped"))

    -- Second rule: is the payout driven by the client's argument?
    local HUGE = 999999999
    local function payout_with(...)
      local args = table.pack(...)          -- `...` cannot cross into the pcall closure
      boot(dir)
      for _, ev in ipairs(names) do
        if ev ~= g.ev and not is_teardown(ev) then
          pcall(function() H.fire(ev, 1) end)
        end
      end
      local b = money()
      pcall(function() H.fire(g.ev, 1, table.unpack(args, 1, args.n)) end)
      return money() - b
    end
    local plain  = payout_with()
    local number = payout_with(HUGE)
    local tbl    = payout_with({ amount = HUGE, count = HUGE, value = HUGE,
                                 price = HUGE, reward = HUGE })
    local worst  = math.max(number, tbl)
    -- plain can be 0 if the handler needs its argument; compare against the
    -- resource's own ceiling too, so a zero baseline cannot hide the finding.
    local ceiling = (Config and Config.PayoutMax) or math.max(plain, 1)
    local trusts = worst > math.max(plain * 10, ceiling * 10)
    if trusts then
      flagged = flagged + 1
      print(("  %-28s arg-driven: no-arg $%d, huge $%d  →  CLIENT-TRUSTED AMOUNT")
            :format("", plain, worst))
    end
  end
  return flagged
end

local dirs = {}
for i = 1, #arg do dirs[#dirs+1] = arg[i] end
if #dirs == 0 then
  local base = "/home/user/rpforge/generated/"
  dirs = { base .. "rpf_bankheist", base .. "rpf_bankheist_esx",
           base .. "rpf_hud", base .. "rpf_mdt" }
end

local flagged = 0
for _, d in ipairs(dirs) do flagged = flagged + probe(d) end
print(("\n%d economy finding(s): uncapped payouts and/or client-trusted amounts\n"):format(flagged))
os.exit(flagged == 0 and 0 or 1)
