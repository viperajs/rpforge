---
tags: [content, article, seo, security]
summary: Educational guide on FiveM server-side security. Draft.
updated: 2026-09-14
---

# Educational guide — draft for rpforge.co/blog

**The angle and why it's this one.** The store blogs (fivem-store, YBN Limax,
your-script) all publish near-duplicate "FiveM Lua Scripting Tutorial for
Beginners" posts. Competing head-on on beginner-Lua is a crowded query full of
people who will never buy anything.

This guide targets the same audience one step later — someone who has written or
bought a script and is about to put it on a live server — where the content is
thin, the intent is far higher, and we have genuine authority, because catching
these exact patterns is what our validator does.

It sells nothing until the last three lines. That's deliberate.

**Status:** draft. Every code example is real — from `generated/rpf_bankheist/`
and `backend/script_validator.py`.

**Note on section 3:** it describes a genuine money-duplication exploit in our
own generated output, found by executing the resource on a FiveM runtime stub
(commit `d6528af`). Publishing this is deliberate. A post about exploits that
quietly implies our generator never produces one would be the exact dishonesty
the playbook says we win by avoiding — and "here's the bug my own tool shipped,
here's how I found it" is a far stronger credibility signal than a clean
example. Do not soften it before publishing.

---

## Title options

1. **Five ways your FiveM script can be exploited, and how to close each one**
2. Your script works on your dev server. Here's why it breaks on a live one.
3. The server-side checklist I run on every FiveM resource before it goes live

Option 1 targets the query. Option 2 is the better hook if posted to a forum.

---

## Draft

### Five ways your FiveM script can be exploited, and how to close each one

Every one of these is something I've found in real FiveM resources — generated
ones, purchased ones, and ones written by people who knew what they were doing
and had a bad afternoon. None of them throw an error. That's what makes them
dangerous: your script starts cleanly, works when you test it, and fails only
when someone with a modded client decides to look.

If you run a server, this is the list to check before a resource goes live.

---

#### 1. The client is not a source of truth. Ever.

This is the one that matters most, and everything else on this list is a special
case of it.

Anything a client sends you — a NUI callback, a net event, a value in a payload
— was written by a program running on someone else's computer. They can change
it. Cheat menus for FiveM ship with event triggers built in; firing an arbitrary
event with arbitrary arguments is a two-click operation.

The broken version:

```lua
RegisterNetEvent('myheist:payout', function(amount)
    local player = QBCore.Functions.GetPlayer(source)
    player.Functions.AddMoney('cash', amount)   -- amount came from the client
end)
```

A player sends `amount = 999999999`. Your economy is finished.

The fix is that the server decides the amount, and the client's opinion is not
consulted:

```lua
RegisterNetEvent('myheist:payout', function()
    local src = source
    local player = QBCore.Functions.GetPlayer(src)
    if not player then return end
    local amount = math.random(Config.PayoutMin, Config.PayoutMax)
    player.Functions.AddMoney('black_money', amount)
end)
```

**Check every `RegisterNetEvent` in your resource.** For each parameter, ask: if
a player set this to any value they liked, what happens? If the answer is
anything worse than nothing, the server has to derive it instead.

---

#### 2. Job and rank checks that only happen on the client

A police MDT, a mechanic menu, a job-gated shop — anything with a permission
boundary. The mistake is checking the job where the UI is:

```lua
-- client.lua
if PlayerData.job.name == 'police' then
    TriggerServerEvent('mdt:markWarrantServed', warrantId)
end
```

That `if` is a UI convenience, nothing more. It stops the menu appearing. It
does not stop anyone triggering `mdt:markWarrantServed` directly.

I have seen a generated MDT where a civilian could mark a warrant as served, and
a HUD where the client could push arbitrary values into the settings table. In
both cases the client-side check looked completely correct.

The server has to check again:

```lua
-- server.lua
RegisterNetEvent('mdt:markWarrantServed', function(warrantId)
    local src = source
    local player = QBCore.Functions.GetPlayer(src)
    if not player then return end
    local job = player.PlayerData.job
    if job.name ~= 'police' or not job.onduty then return end
    if job.grade.level < Config.MinGradeToServe then return end
    -- only now touch the database
end)
```

Note `onduty`. An off-duty officer is usually not meant to have powers, and it's
the field people forget.

---

#### 3. Rate limits that aren't limits

A debounce stops an action happening *quickly*. It does not stop it happening
*often*. Those are different problems and people routinely solve only the first.

I know this one because my own generator got it wrong, and I only found out by
running the code rather than reading it.

The generated heist put a 300ms debounce on its loot-grab event. Reading it, it
looks fine. So I loaded the resource on a FiveM runtime stub and fired
`ps_heist:grabLoot` 200 times, respecting the debounce the whole way.

It paid out **$978,400** of dirty money. The legitimate maximum for that heist
was $40,000. The payout was unbounded and linear in the number of calls.

The debounce was doing exactly what it was written to do. It was never the thing
that limits the total.

The fix is a budget granted once and spent down:

```lua
-- Stacks each player may still claim this run. The grab debounce only limits
-- how FAST grabLoot can be called; without this counter a modded client can
-- keep firing the event and mint dirty money indefinitely.
local grabsLeft = {}
```

Granted when the loot spawns, decremented per grab, run closed out when spent,
cleared on `playerDropped`. The same 200 calls now pay for six stacks and stop.

A two-second cooldown on a loot grab feels like a limit. Left alone overnight,
it's 1,800 grabs an hour.

**Ask of every repeatable action: what is the total budget, and where is it
enforced?** A cooldown answers "how fast". You also need an answer to "how many".

---

#### 4. Trusting distance, or not checking it at all

If an action is supposed to happen at a vault door, the server should confirm
the player is near the vault door. Otherwise someone triggers the event from
across the map, or from inside a locked interior they never entered.

```lua
local pcoords = GetEntityCoords(GetPlayerPed(src))
if #(pcoords - Config.VaultDoor) > Config.InteractDist + 3.0 then return end
```

The `+ 3.0` matters. Be slightly generous — client and server positions drift by
a metre or two under normal latency, and a check that's too tight produces
mystery bug reports from honest players. Generous enough to survive lag, tight
enough that "across the map" fails.

---

#### 5. String concatenation into SQL

Less common than it used to be, still fatal when it appears:

```lua
MySQL.query('SELECT * FROM players WHERE citizenid = "' .. cid .. '"')
```

If `cid` reaches that line from anything a client controls, you have SQL
injection against your own player database.

Use parameters. Every MySQL wrapper in the FiveM ecosystem supports them:

```lua
MySQL.query('SELECT * FROM players WHERE citizenid = ?', { cid })
```

There is no situation where the concatenated version is worth writing.

---

### A five-minute audit you can run on any resource

Before anything goes on your live server, from the resource folder:

```bash
# 1. Every net event the server exposes — check each one's parameters
grep -rn "RegisterNetEvent\|RegisterServerEvent" server*.lua server/

# 2. Money and item calls — each should use a server-derived amount
grep -rn "AddMoney\|RemoveMoney\|AddItem\|addAccountMoney" server*.lua server/

# 3. SQL built by concatenation
grep -rn "MySQL" server*.lua server/ | grep "\.\."

# 4. Files the manifest declares that don't exist
grep -oE "'[^']+\.(lua|html|css|js|sql)'" fxmanifest.lua
```

That last one catches a quieter failure: `fxmanifest.lua` listing a file that was
never created. FXServer doesn't always complain loudly — the resource starts, the
missing file silently doesn't load, and the bug surfaces somewhere unrelated.

Two more worth knowing:

- **`fx_version 'cerulean'` and `game 'gta5'`.** Not `'gtav'` — that breaks on
  stable builds.
- **Bare `SetTimeout` in a per-player loop.** Fine with one player on a dev
  server. At 60 players that's 60 timers and your tick rate suffers. This one
  only ever shows up in production.

---

### If you want the short version

Write this above your monitor:

> The client asks. The server decides.

Every item on this list is that sentence applied somewhere specific.

---

*I build [RP Forge](https://www.rpforge.co), which generates complete FiveM
resources and statically validates them before returning one. The heist code
above is real output from it — and as you read, the money-dupe was real too.
Static validation proved that code parsed and that its manifest was honest. It
could not prove the economy was sound. Only running it did that.*

*Which is the actual point of this post: nothing that checks your code without
executing it — my tool included — can find a bug like #3. Test on a dev server
before you go live.*

*Whatever you use to write scripts, mine included: test on a dev server first.*

---

## Publishing notes

- **Where:** `rpforge.co/blog/fivem-script-security-checklist`. Blocked on the
  blog route (BACKLOG #4).
- **SEO:** "fivem script security", "fivem server side validation", "fivem
  script exploit", "fivem registernetevent security". Lower volume than
  "fivem scripting tutorial", far higher intent, and almost no competition —
  the store blogs don't touch this.
- **This is the strongest forum post we have.** It's pure value with a
  three-line disclosure at the end, which is exactly what Cfx.re's
  Development category tolerates. Consider it a replacement for R1, or a
  follow-up once R1 lands.
- **It's also the best possible reply** when someone posts asking "is this
  script safe to use?" — links naturally, helps genuinely.
- Cross-link with the comparison article once both are live.
