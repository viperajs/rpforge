// Съдържанието на блога. Data-driven, по модела на lib/legal.ts + pages/Legal.tsx.
//
// ЗАЩО БЛОКОВЕ, А НЕ MARKDOWN: приложението няма markdown рендерер и добавянето
// на зависимост заради две статии не си струва. Блоковете покриват това, което
// статиите реално ползват, и се рендерират с ~30 реда в Blog.tsx.

export type Block =
  | { t: 'h2'; text: string }
  | { t: 'h3'; text: string }
  | { t: 'p'; text: string }
  | { t: 'code'; text: string; lang?: string }
  | { t: 'ul'; items: string[] }
  | { t: 'quote'; text: string };

export interface Post {
  slug: string;
  title: string;
  description: string;
  date: string;          // ISO, ползва се и за sitemap lastmod
  readingMinutes: number;
  blocks: Block[];
}

export const POSTS: Post[] = [
  {
    slug: 'fivem-script-security-checklist',
    title: 'Five ways your FiveM script can be exploited, and how to close each one',
    description:
      'Server-side mistakes that do not throw errors: client-trusted values, job checks that only run on the client, debounces that limit speed but not total, distance checks, and SQL built by concatenation.',
    date: '2026-09-16',
    readingMinutes: 7,
    blocks: [
      { t: 'p', text: 'Every one of these is something I have found in real FiveM resources — generated ones, purchased ones, and ones written by people who knew what they were doing and had a bad afternoon. None of them throw an error. That is what makes them dangerous: your script starts cleanly, works when you test it, and fails only when someone with a modded client decides to look.' },
      { t: 'p', text: 'If you run a server, this is the list to check before a resource goes live.' },

      { t: 'h2', text: '1. The client is not a source of truth. Ever.' },
      { t: 'p', text: 'This is the one that matters most, and everything else on this list is a special case of it.' },
      { t: 'p', text: 'Anything a client sends you — a NUI callback, a net event, a value in a payload — was written by a program running on someone else’s computer. They can change it. Cheat menus for FiveM ship with event triggers built in; firing an arbitrary event with arbitrary arguments is a two-click operation.' },
      { t: 'p', text: 'The broken version:' },
      { t: 'code', lang: 'lua', text: "RegisterNetEvent('myheist:payout', function(amount)\n    local player = QBCore.Functions.GetPlayer(source)\n    player.Functions.AddMoney('cash', amount)   -- amount came from the client\nend)" },
      { t: 'p', text: 'A player sends amount = 999999999. Your economy is finished.' },
      { t: 'p', text: 'The fix is that the server decides the amount, and the client’s opinion is not consulted:' },
      { t: 'code', lang: 'lua', text: "RegisterNetEvent('myheist:payout', function()\n    local src = source\n    local player = QBCore.Functions.GetPlayer(src)\n    if not player then return end\n    local amount = math.random(Config.PayoutMin, Config.PayoutMax)\n    player.Functions.AddMoney('black_money', amount)\nend)" },
      { t: 'p', text: 'Check every RegisterNetEvent in your resource. For each parameter, ask: if a player set this to any value they liked, what happens? If the answer is anything worse than nothing, the server has to derive it instead.' },

      { t: 'h2', text: '2. Job and rank checks that only happen on the client' },
      { t: 'p', text: 'A police MDT, a mechanic menu, a job-gated shop — anything with a permission boundary. The mistake is checking the job where the UI is:' },
      { t: 'code', lang: 'lua', text: "-- client.lua\nif PlayerData.job.name == 'police' then\n    TriggerServerEvent('mdt:markWarrantServed', warrantId)\nend" },
      { t: 'p', text: 'That if is a UI convenience, nothing more. It stops the menu appearing. It does not stop anyone triggering mdt:markWarrantServed directly.' },
      { t: 'p', text: 'I have seen a generated MDT where a civilian could mark a warrant as served, and a HUD where the client could push arbitrary values into the settings table. In both cases the client-side check looked completely correct.' },
      { t: 'p', text: 'The server has to check again:' },
      { t: 'code', lang: 'lua', text: "-- server.lua\nRegisterNetEvent('mdt:markWarrantServed', function(warrantId)\n    local src = source\n    local player = QBCore.Functions.GetPlayer(src)\n    if not player then return end\n    local job = player.PlayerData.job\n    if job.name ~= 'police' or not job.onduty then return end\n    if job.grade.level < Config.MinGradeToServe then return end\n    -- only now touch the database\nend)" },
      { t: 'p', text: 'Note onduty. An off-duty officer is usually not meant to have powers, and it is the field people forget.' },

      { t: 'h2', text: '3. Rate limits that are not limits' },
      { t: 'p', text: 'A debounce stops an action happening quickly. It does not stop it happening often. Those are different problems and people routinely solve only the first.' },
      { t: 'p', text: 'I know this one because my own generator got it wrong, and I only found out by running the code rather than reading it.' },
      { t: 'p', text: 'The generated heist put a 300ms debounce on its loot-grab event. Reading it, it looks fine. So I loaded the resource on a FiveM runtime stub and fired the grab event 200 times, respecting the debounce the whole way.' },
      { t: 'p', text: 'It paid out $978,400 of dirty money. The legitimate maximum for that heist was $40,000. The payout was unbounded and linear in the number of calls.' },
      { t: 'p', text: 'The debounce was doing exactly what it was written to do. It was never the thing that limits the total.' },
      { t: 'p', text: 'The fix is a budget granted once and spent down:' },
      { t: 'code', lang: 'lua', text: "-- Stacks each player may still claim this run. The grab debounce only limits\n-- how FAST grabLoot can be called; without this counter a modded client can\n-- keep firing the event and mint dirty money indefinitely.\nlocal grabsLeft = {}" },
      { t: 'p', text: 'Granted when the loot spawns, decremented per grab, run closed out when spent, cleared on playerDropped. The same 200 calls now pay for six stacks and stop.' },
      { t: 'p', text: 'A two-second cooldown on a loot grab feels like a limit. Left alone overnight, it is 1,800 grabs an hour.' },

      { t: 'h2', text: '4. Trusting distance, or not checking it at all' },
      { t: 'p', text: 'If an action is supposed to happen at a vault door, the server should confirm the player is near the vault door. Otherwise someone triggers the event from across the map, or from inside a locked interior they never entered.' },
      { t: 'code', lang: 'lua', text: "local pcoords = GetEntityCoords(GetPlayerPed(src))\nif #(pcoords - Config.VaultDoor) > Config.InteractDist + 3.0 then return end" },
      { t: 'p', text: 'The + 3.0 matters. Be slightly generous — client and server positions drift by a metre or two under normal latency, and a check that is too tight produces mystery bug reports from honest players. Generous enough to survive lag, tight enough that across the map fails.' },

      { t: 'h2', text: '5. String concatenation into SQL' },
      { t: 'p', text: 'Less common than it used to be, still fatal when it appears:' },
      { t: 'code', lang: 'lua', text: "MySQL.query('SELECT * FROM players WHERE citizenid = \"' .. cid .. '\"')" },
      { t: 'p', text: 'If cid reaches that line from anything a client controls, you have SQL injection against your own player database.' },
      { t: 'p', text: 'Use parameters. Every MySQL wrapper in the FiveM ecosystem supports them:' },
      { t: 'code', lang: 'lua', text: "MySQL.query('SELECT * FROM players WHERE citizenid = ?', { cid })" },
      { t: 'p', text: 'There is no situation where the concatenated version is worth writing.' },

      { t: 'h2', text: 'A five-minute audit you can run on any resource' },
      { t: 'p', text: 'Before anything goes on your live server, from the resource folder:' },
      { t: 'code', lang: 'bash', text: "# 1. Every net event the server exposes — check each one's parameters\ngrep -rn \"RegisterNetEvent\\|RegisterServerEvent\" server*.lua server/\n\n# 2. Money and item calls — each should use a server-derived amount\ngrep -rn \"AddMoney\\|RemoveMoney\\|AddItem\\|addAccountMoney\" server*.lua server/\n\n# 3. SQL built by concatenation\ngrep -rn \"MySQL\" server*.lua server/ | grep \"\\.\\.\"\n\n# 4. Files the manifest declares that don't exist\ngrep -oE \"'[^']+\\.(lua|html|css|js|sql)'\" fxmanifest.lua" },
      { t: 'p', text: 'That last one catches a quieter failure: fxmanifest.lua listing a file that was never created. FXServer does not always complain loudly — the resource starts, the missing file silently does not load, and the bug surfaces somewhere unrelated.' },
      { t: 'p', text: 'Two more worth knowing:' },
      { t: 'ul', items: [
        "fx_version 'cerulean' and game 'gta5' — not 'gtav', which breaks on stable builds.",
        'Bare SetTimeout in a per-player loop. Fine with one player on a dev server. At 60 players that is 60 timers and your tick rate suffers. This one only ever shows up in production.',
      ]},

      { t: 'h2', text: 'If you want the short version' },
      { t: 'p', text: 'Write this above your monitor:' },
      { t: 'quote', text: 'The client asks. The server decides.' },
      { t: 'p', text: 'Every item on this list is that sentence applied somewhere specific.' },

      { t: 'h2', text: 'Disclosure' },
      { t: 'p', text: 'I build RP Forge, which generates complete FiveM resources and statically validates them before returning one. The heist code above is real output from it — and as you read, the money-dupe was real too. Static validation proved that code parsed and that its manifest was honest. It could not prove the economy was sound. Only running it did that.' },
      { t: 'p', text: 'Which is the actual point of this post: nothing that checks your code without executing it — my tool included — can find a bug like number three. Test on a dev server before you go live.' },
    ],
  },
];

export const postBySlug = (slug: string): Post | undefined =>
  POSTS.find(p => p.slug === slug);
