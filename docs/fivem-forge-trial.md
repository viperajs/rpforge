# FiveM-Forge trial

2026-12-30. Research only: nothing in the app, the site or production was changed, and no model was called.

## Answer

**Yes. FiveM-Forge is good enough to test RPForge builds, as a tool we run ourselves:** on benchmark runs, before a prompt change ships, and when a customer reports a broken script.

- It found real bugs in our own output that `verify_pipeline` on `main` does not report.
- Of the 25 errors `check` gave, 24 are real and 1 is a false alarm. Every `boot` error is real.
- A run takes 4.3 s (`check`) or 2.7 s (`boot`) at the median, under 160 MB, with no network and no licence key.

Two limits come with that yes:

1. **`boot --players 2` alone is not enough.** It found nothing that our pipeline had missed. Nobody triggers events in it: 270 of the 281 registered events, callbacks and commands in the 25 complete resources never ran. The new bugs came from `check`, from `boot --login`, and from specs run with `test`.
2. **It is not ready to be a step in the paid build.** See "Before it could run in production".

## What was run

| | |
|---|---|
| Tool | [SenjuWoo/FiveM-Forge](https://github.com/SenjuWoo/FiveM-Forge) 0.18.0, MIT, pinned at `ecc3dfaa8291fb18ea1d4345511562d2d4591cfd` (2026-12-29) |
| Resources | 29: the 4 in `generated/` and all 25 answers in `benchmarks/results/*/raw` (2026-10-03 = "before", 2026-10-03-after-fixes = "after"), unpacked with our own `parse_script_output`, without the README |
| Commands | `check --full` and `boot --players 2 --full` on every resource |
| Extra | `boot --players 2 --login --full` (each player gets a character), the tool's own hostile tests (`surface --spec`, then `test`), and a few small specs written for this trial to prove or refute a finding |
| Compared with | `verify_pipeline.verify` on `main` (`289f99a0`), and on `feature/native-check`, which is not merged yet. Also `script_validator`, the static check that runs before it |
| Machine | Apple M4, Docker Desktop, 10 CPUs and 7.7 GB for Docker |

### Isolation

The image was built with network access, because setup downloads and compiles FiveM's Lua and fetches ox_lib, ESX, QBCore and Qbox at the tool's own pins. After that, every run used a new container with:

```
--network none --memory 1g --memory-swap 1g --cpus 1 --pids-limit 128
--read-only --tmpfs /tmp:rw,noexec,nosuid,size=128m
--cap-drop ALL --security-opt no-new-privileges --user 10001:10001
--mount type=bind,src=<the one resource>,dst=/work/<name>,readonly
```

There was also a 90 s limit inside the container and a 120 s kill from outside. Checked from inside: name resolution fails, writes to the resource and to the tool are refused, there are no capabilities, and the environment holds no secrets.

One workaround was needed. `boot` writes a table of natives on its first run and fails on a read-only disk (`Read-only file system: '/opt/forge/.forge/data'`), so the image does one boot of the tool's own template at build time.

## Results per resource

Errors / warnings / notes for `check`, number of errors for `boot`. Time is the command inside the container, memory is the container's peak. Two containers ran at a time.

| Resource | `check` | time, memory | `boot` | time, memory | `boot --login` | time, memory |
|---|---|---|---|---|---|---|
| after, esx-coffee-shop, claude-raw first | 0 / 0 / 1 | 4.1 s, 137 MB | 0 | 2.7 s, 80 MB | 0 | 2.2 s, 80 MB |
| after, esx-coffee-shop, 2.0 final | 0 / 0 / 1 | 4.1 s, 137 MB | 0 | 2.9 s, 92 MB | 0 | 2.4 s, 92 MB |
| after, esx-coffee-shop, 2.0 first | 0 / 0 / 1 | 4.1 s, 136 MB | 0 | 2.6 s, 92 MB | 0 | 2.5 s, 92 MB |
| after, esx-coffee-shop, Standard final | 0 / 0 / 0 | 4.1 s, 136 MB | 0 | 2.6 s, 94 MB | 0 | 3.5 s, 92 MB |
| after, esx-coffee-shop, Standard first | 0 / 0 / 0 | 4.3 s, 136 MB | 0 | 3.0 s, 92 MB | 0 | 3.2 s, 92 MB |
| after, qb-fishing-job, claude-raw first | 0 / 0 / 1 | 3.5 s, 118 MB | 0 | 3.1 s, 108 MB | 0 | 3.3 s, 111 MB |
| after, qb-fishing-job, 2.0 final | 1 / 0 / 1 | 8.6 s, 119 MB | 0 | 3.3 s, 109 MB | 0 | 5.1 s, 112 MB |
| after, qb-fishing-job, 2.0 first | 1 / 0 / 1 | 7.9 s, 118 MB | 0 | 3.4 s, 108 MB | 0 | 5.1 s, 112 MB |
| after, qb-fishing-job, Standard first | 5 / 0 / 0 | 4.8 s, 116 MB | 3 | 2.4 s, 86 MB | 3 | 3.2 s, 87 MB |
| after, qbx-hunting, claude-raw first | 0 / 1 / 2 | 5.6 s, 154 MB | 0 | 2.7 s, 95 MB | 0 | 3.8 s, 96 MB |
| after, qbx-hunting, 2.0 final | 0 / 0 / 1 | 3.9 s, 150 MB | 0 | 2.3 s, 94 MB | 0 | 4.0 s, 95 MB |
| after, qbx-hunting, 2.0 first | 0 / 0 / 1 | 4.2 s, 150 MB | 0 | 2.5 s, 93 MB | 0 | 3.3 s, 94 MB |
| after, qbx-hunting, Standard first | 4 / 0 / 1 | 4.6 s, 149 MB | 2 | 3.0 s, 94 MB | 2 | 2.3 s, 93 MB |
| before, esx-coffee-shop, claude-raw first | 0 / 0 / 1 | 4.5 s, 137 MB | 0 | 2.9 s, 93 MB | 0 | 2.4 s, 93 MB |
| before, esx-coffee-shop, 2.0 final | 0 / 0 / 0 | 4.6 s, 137 MB | 0 | 2.5 s, 92 MB | 0 | 3.1 s, 92 MB |
| before, esx-coffee-shop, 2.0 first | 0 / 0 / 0 | 4.7 s, 136 MB | 0 | 2.5 s, 92 MB | 0 | 3.0 s, 92 MB |
| before, esx-coffee-shop, Standard final | 0 / 0 / 0 | 4.4 s, 136 MB | 0 | 4.5 s, 94 MB | 0 | 2.8 s, 94 MB |
| before, esx-coffee-shop, Standard first | 0 / 0 / 0 | 4.5 s, 136 MB | 0 | 4.4 s, 92 MB | 0 | 2.9 s, 93 MB |
| before, qb-fishing-job, claude-raw first | 0 / 0 / 1 | 5.0 s, 118 MB | 0 | 2.3 s, 110 MB | 0 | 3.3 s, 112 MB |
| before, qb-fishing-job, 2.0 final | 0 / 0 / 1 | 4.8 s, 118 MB | 0 | 2.5 s, 108 MB | 0 | 3.0 s, 112 MB |
| before, qb-fishing-job, 2.0 first | 0 / 0 / 1 | 3.8 s, 118 MB | 0 | 3.6 s, 108 MB | 0 | 2.0 s, 112 MB |
| before, qb-fishing-job, Standard first | 5 / 0 / 1 | 3.4 s, 116 MB | 3 | 3.2 s, 86 MB | 3 | 1.7 s, 88 MB |
| before, qbx-hunting, claude-raw first | 1 / 0 / 2 | 4.5 s, 154 MB | 0 | 2.0 s, 94 MB | 0 | 2.9 s, 95 MB |
| before, qbx-hunting, 2.0 first | 0 / 0 / 1 | 4.3 s, 151 MB | 0 | 2.0 s, 94 MB | 0 | 3.0 s, 95 MB |
| before, qbx-hunting, Standard first | 5 / 0 / 0 | 4.7 s, 148 MB | 3 | 3.1 s, 79 MB | 3 | 2.0 s, 80 MB |
| `rpf_bankheist` | 1 / 2 / 3 | 4.0 s, 117 MB | 0 | 3.5 s, 92 MB | 0 | 2.1 s, 95 MB |
| `rpf_bankheist_esx` | 2 / 2 / 5 | 3.9 s, 134 MB | 0 | 2.1 s, 76 MB | 0 | 1.6 s, 76 MB |
| `rpf_hud` | 0 / 0 / 2 | 3.4 s, 116 MB | 0 | 2.1 s, 94 MB | 2 | 1.7 s, 96 MB |
| `rpf_mdt` | 0 / 0 / 2 | 2.8 s, 117 MB | 0 | 3.5 s, 88 MB | 0 | 2.4 s, 92 MB |

`standard.first` for the fishing and hunting tasks are the four answers that were cut off at the output limit. They were never delivered.

Both passes over all 29 resources gave the same errors, findings and exit codes, so the results are repeatable.

## Every error, read against the code

| Where | Error | Verdict | `verify_pipeline` on `main` |
|---|---|---|---|
| 4 cut-off answers | `check`: 19 (4 × `SYNTAX`, 15 × `MANIFEST-FILE`). `boot`: 11, the same causes | **Real.** The file stops in the middle and the files after it were never written | Found |
| `rpf_bankheist` client.lua:9, `rpf_bankheist_esx` client.lua:8 | `UNKNOWN-GLOBAL` `SetTextProminent` | **Real.** There is no such native. The prompt at the vault throws as soon as a player is close, so the heist cannot be started | **Missed.** Found on `feature/native-check` |
| after, qb-fishing, 2.0 first (client/main.lua:68) and final (:75) | `UNKNOWN-GLOBAL` `NetworkDoesNetIdExist` | **Real.** The native is `NetworkDoesNetworkIdExist`. After renting a boat the player gets no keys and is not put in it | **Missed.** Found on `feature/native-check` |
| `rpf_bankheist_esx` server.lua:115 | `RACE`: the thermite is checked, a database query waits, then it is taken | **Real, proved.** With the wrong column name below corrected, two requests at once started two heists for one thermite | **Missed** |
| before, hunting, claude-raw, install/ox_inventory_items.lua:3 | `SYNTAX` | **False alarm.** It is a snippet to paste into ox_inventory and the manifest never loads it. | Rated low, which is right |
| `rpf_hud` client.lua:23 | `boot --login`: "event QBCore:Client:OnPlayerLoaded was not safe for net" (once per player) | **Real, proved.** qb-core sends this event from the server, and `AddEventHandler` alone does not accept it. The saved HUD settings are never requested when a player joins: 0 requests, 1 after changing the line to `RegisterNetEvent` | **Missed** |

**Missing dependency: none.** The tool's own copies of ox_lib, oxmysql, ox_inventory, ox_target, ESX, QBCore and Qbox covered every resource, and it picked the right framework each time.

### Warnings and notes

| Rule | Times | Verdict |
|---|---|---|
| `SHOP-ANYWHERE` (after, hunting, claude-raw, server/main.lua:73) | 1 | **Real, small.** ox_inventory checks the distance only for a shop with coordinates, so a client can buy from this one anywhere. Our pipeline missed it |
| `CLEANUP` (both heists: loot props, police blip) | 4 | Fair. Neither script has an `onResourceStop` handler. The effect shows only in the game |
| `LOAD-TIMEOUT` (both heists) | 2 | Fair, small |
| `PERF-NUI-BACKDROP` | 4 | Fair, small |
| `MANIFEST-STALE` (`lua54` does nothing any more) | 21 | Harmless noise |
| `SCRIPT-UNUSED` (install snippet) | 2 | False alarm |
| `FW-OLD`, `OLD-WAY` (`rpf_bankheist_esx` server.lua:9) | 2 | False alarm. The old event is only the fallback when the export fails |

### The tool's own hostile tests

`surface --spec` writes tests that send nonsense, far-away and repeated calls. It wrote none for three of the cut-off answers. On the rest: 98 tests passed and 25 failed.

- The two heists, `rpf_hud` and one cut-off answer fail every test, for the reasons above. One broken line hides everything behind it.
- 3 failures are **false alarms**: `sellFish` (before and after, claude-raw) and `sell` (hunting, claude-raw, after). Calling them with no argument means "sell everything" by design. The server checks the distance and takes the items first.
- 1 failure is **real but small**: `QBCore:Server:OnPlayerUnload` in fishing, claude-raw, after (server/main.lua:349). The report is about a NaN argument. Reading the line shows more: the event takes the player id from the client, so anyone can delete another player's rented boat. `verify_pipeline` missed it, `script_validator` reports it.
- No RPForge benchmark build that was complete failed one of these tests.

## Real bugs `verify_pipeline` missed

In RPForge's own output:

1. `SetTextProminent` in both heists: the heist cannot be started.
2. `NetworkDoesNetIdExist` in the 2.0 fishing job.
3. `rpf_bankheist_esx`: one thermite can start several heists, once bug 5 is fixed.
4. `rpf_hud`: saved settings are not loaded when a player joins a QBCore server.
5. `rpf_bankheist_esx`: **the heist can never start on ESX.** The converter renamed the column to `identifier` in server.lua (lines 101 and 162) and left `citizenid` in sql/install.sql. The query fails with "Unknown column 'identifier'". `check` and `boot` did not report this either. It appeared only when a spec sent the event against the simulated database. `generated/TEST_REPORT.md` lists the unchanged SQL file as a pass.

In raw Claude's answers: the shop without a location, and the boat event above (which `script_validator` does report).

`feature/native-check` already catches 1 and 2. Nothing we have catches 3, 4 and 5, `script_validator` included.

One more, which our pipeline only hints at (medium, `reward-no-distance-or-cooldown`) and FiveM-Forge's rules do not mention: in the heist, `ps_heist:drillComplete` can be sent again and refills the loot each time. With the column name corrected, a spec took $237,685 from one heist, where the configured maximum is $40,000.

## Where our own checks were wrong

FiveM-Forge was also useful as a referee. It reported no money error in the ten ESX coffee shops, and our checks report several. The simulator agrees with FiveM-Forge.

**`verify_pipeline`.** Its only two high findings on complete resources are **false alarms**: `purchase-without-balance-check` in both ESX coffee shops by raw Claude. Both compare the price with `getCash(xPlayer)`, a local helper that returns the balance, and our rule does not follow it. In the simulator a player with $0 gets no coffee, and one with $50 pays $5 and gets one. The October benchmark reports are not affected, because the rule is newer than they are. The next benchmark or `--rescore` would count it against raw Claude wrongly.

**`script_validator`.** It refuses 7 of the 10 ESX coffee shops (5 by RPForge, 2 by raw Claude) with "grants money/items after a Remove call without checking the removal's return value". All 7 check the balance first and take the money with no wait in between, and the 5 by RPForge read the balance again afterwards. Ten purchases sent at once with money for one gave one coffee and $0 left, and none without money, in all 7. This false alarm costs money: it triggers the correction retry, and a build that still has it after the retry is refused. One of the 7 is an answer that was delivered in October (before, 2.0 final).

## Time and memory

| Command | Seconds, median (min to max) | With container start, median | Peak memory (min to max) | Sum for all 29 |
|---|---|---|---|---|
| `check --full` | 4.3 (2.8 to 8.6) | 4.9 | 116 to 154 MB | 2.5 min |
| `boot --players 2` | 2.7 (2.0 to 4.5) | 3.3 | 76 to 110 MB | 1.6 min |
| `boot --players 2 --login` | 2.9 (1.6 to 5.1) | 3.3 | 76 to 112 MB | 1.6 min |
| `surface --spec` and `test` (four at a time) | 17.6 (7.8 to 58.4) | not measured | 108 to 240 MB | not measured |

Setting up once: about 2.5 minutes, and an image of about 800 MB on disk.

## Limits of this trial

- The sample is small and old: three benchmark tasks from October and four older resources. No build from today's prompts and models is in it.
- Nothing here ran in the game. The tool simulates players and the database. It cannot judge maps, animations, physics or how a page looks, and it does not run JavaScript.
- "Passed" means "nothing found". Bug 5 passed both `check` and `boot`.
- The tool is young (0.18.0, dated the day before this trial). Its own QUALITY.md gives the verdict "usable-with-gaps".

## Before it could run in production

- **Isolation.** `boot` and `test` execute Lua written by a model. They need a container without network or secrets. They must not run inside the web backend's own process or instance.
- **Licences.** The tool is MIT, but its setup fetches FiveM's scheduler (Rockstar Creator Platform licence) and citizenfx/lua (no licence stated), according to its THIRD-PARTY.md. Read these before hosting it as part of a paid service.
- **Useful specs.** `boot` proves little without events. We would need specs per build, or the generated hostile tests with the "sell everything" false alarm handled.

## Suggested next steps

None of these are part of this PR.

1. Merge `feature/native-check`: it covers bugs 1 and 2.
2. Add three rules to `verify_pipeline`: a query that names a column the resource's own `CREATE TABLE` does not have, a framework event sent by the server but handled with `AddEventHandler` only, and an item checked before a wait and taken after it.
3. Fix the two false alarms on ESX purchases: `purchase-without-balance-check` and the validator's "Remove call" rule. The second one saves retries on paid builds.
4. Run `check`, `boot --login` and the hostile tests on the next benchmark, beside our own score.
5. Repair or regenerate `generated/rpf_bankheist`, `rpf_bankheist_esx` and `rpf_hud`.

## Repeating it

This trial used two Dockerfiles, one on top of the other. Below they are merged into one, and the merged file itself was not built.

```dockerfile
FROM python:3.13-slim-bookworm
RUN apt-get update && apt-get install -y --no-install-recommends g++ nodejs ca-certificates
COPY FiveM-Forge /opt/forge
WORKDIR /opt/forge
ENV PYTHONPATH=/opt/forge/src PYTHONDONTWRITEBYTECODE=1
RUN python -m fivemforge setup sim && python -m fivemforge setup libs esx qbcore qbox
# boot writes its table of natives once; do it here so the container can be read-only
RUN cd /tmp && python -m fivemforge new shop warm --set framework=qbcore && (python -m fivemforge boot warm --players 2; rm -rf warm)
RUN useradd -u 10001 -M runner && chmod -R a+rX /opt/forge
USER 10001
```

Then `python -m fivemforge check /work/<name> --full` and `python -m fivemforge boot /work/<name> --players 2 --login --full`, with the `docker run` limits above and `-e HOME=/tmp`.
