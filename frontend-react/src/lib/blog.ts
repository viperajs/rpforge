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
      { t: 'code', lang: 'lua', text: "RegisterNetEvent('myheist:payout', function()\n    local src = source\n    local player = QBCore.Functions.GetPlayer(src)\n    if not player then return end\n    local amount = math.random(Config.PayoutMin, Config.PayoutMax)\n    player.Functions.AddMoney('cash', amount, 'heist-payout')\nend)" },
      { t: 'p', text: "Note the account name. QBCore has exactly three money types — cash, bank and crypto. There is no black_money; that is an ESX account. Pass a money type QBCore does not know and it credits nothing, silently. That is its own bug, and one I shipped — more on it at the end." },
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
      { t: 'p', text: "It paid out roughly 24x the heist's legitimate maximum. The payout was unbounded and linear in the number of calls." },
      { t: 'p', text: "I am quoting a ratio rather than a figure on purpose. The stub accepts any money account name, and this resource pays into one QBCore does not actually have — so the dollar amount is the stub's, not a live server's. The unbounded-repetition part is real either way, and on the ESX conversion it pays for real." },
      { t: 'p', text: 'The debounce was doing exactly what it was written to do. It was never the thing that limits the total.' },
      { t: 'p', text: 'The fix is a budget granted once and spent down:' },
      { t: 'code', lang: 'lua', text: "-- Stacks each player may still claim this run. The grab debounce only limits\n-- how FAST grabLoot can be called; without this counter a modded client can\n-- keep firing the event and mint dirty money indefinitely.\nlocal grabsLeft = {}" },
      { t: 'p', text: 'Granted when the loot spawns, decremented per grab, run closed out when spent, cleared on playerDropped. The same 200 calls now pay for six stacks and stop.' },
      { t: 'p', text: 'A two-second cooldown on a loot grab feels like a limit. Left alone overnight, it is 1,800 grabs an hour.' },
      { t: 'p', text: 'Ask of every repeatable action: what is the total budget, and where is it enforced? A cooldown answers how fast. You also need an answer to how many.' },
      { t: 'p', text: "And then ask the question I did not: who hands out the budget? I shipped that counter, wrote a test that fired the loot event 200 times, watched it cap correctly, and moved on. Later I looked at the handler that grants the counter — the one that runs when the drill finishes. Its only guard was whether the player is on the crew, which stays true the whole time they still have stacks left. So a client can interleave: finish drill, grab, finish drill again, grab. Every finish-drill resets its own budget." },
      { t: 'p', text: 'Same 200 calls. 23x the legitimate maximum instead of comfortably under it. The counter worked perfectly and guarded nothing, because I had tested the door I had just fixed instead of the room.' },
      { t: 'p', text: 'If a value limits an exploit, the thing that assigns that value is now part of your security boundary. Guard it as one: mine is a flag set when the minigame is passed and consumed on the first line of the drill handler, so that handler is reachable exactly once per breach.' },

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
      { t: 'code', lang: 'bash', text: "# 1. Every server entry point a client can reach.\n#    NOT just net events — ox_lib callbacks and exports are equally callable.\ngrep -rnE \"RegisterNetEvent|RegisterServerEvent|lib\\.callback\\.register|^\\s*exports\\(\" \\\n    --include=\"*.lua\" . | grep -v \"/client\"\n\n# 2. Money and item calls — each should use a server-derived amount\ngrep -rnE \"AddMoney|RemoveMoney|AddItem|addAccountMoney|addInventoryItem\" \\\n    --include=\"*.lua\" . | grep -v \"/client\"\n\n# 3. SQL built by concatenation\ngrep -rn \"MySQL\" --include=\"*.lua\" . | grep \"\\.\\.\"\n\n# 4. Files the manifest declares that don't exist\ngrep -oE \"'[^']+\\.(lua|html|css|js|sql)'\" fxmanifest.lua" },
      { t: 'p', text: "Why command one is written that way: the obvious version greps only for RegisterNetEvent and RegisterServerEvent. I ran that version against one of my own resources — an MDT — and it returned nothing. The resource exposes seven server entry points, all of them lib.callback.register, including the one that marks a warrant served. A checklist that misses an entire class of entry point is worse than no checklist, because it hands you a clean result. If a resource uses ox_lib, lib.callback.register is a net event with a return value, and every rule on this page applies to it identically." },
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
      { t: 'p', text: 'And running it was not enough either. That same heist paid out with AddMoney(black_money) on a QBCore resource, and black_money is an ESX account. On a real qb-core server that call credits nothing: the heist completes, the player is paid zero, and nothing anywhere throws. My static checks had no rule for account names. My runtime harness stubbed AddMoney as "store whatever key you were given", so it happily recorded money a live server would never have paid. Both of my safety nets were shaped like the bug.' },
      { t: 'p', text: 'Which is the actual point of this post: nothing that checks your code without executing it — my tool included — can find a bug like number three, and executing it only catches what your stubs are honest about. Test on a dev server before you go live.' },
    ],
  },
  {
    slug: 'ai-fivem-script-generators-compared',
    title: 'Every AI FiveM script generator in 2026, including mine — and when not to use it',
    description:
      'An honest round-up of the AI tools that write FiveM scripts, written by someone who builds one of them: what each is good at, where the others beat mine, and why comparing price per credit is meaningless.',
    date: '2026-09-16',
    readingMinutes: 8,
    blocks: [
      { t: 'p', text: 'I build RP Forge, which is one of the tools in this list. You should factor that in. I have tried to write the article I wanted to find when I started, which means saying plainly where the others are better, because a comparison that concludes “mine wins” is not a comparison.' },
      { t: 'p', text: 'Where it matters: RPForger’s and SwisserAI’s pricing below comes from their own pages, checked on 16 September 2026. The smaller tools are summarised from their marketing and from third-party round-ups, not from my own testing, and I have flagged which is which. Pricing pages change fast in this category — verify before you buy anything, including from me.' },

      { t: 'h2', text: 'The short version' },
      { t: 'ul', items: [
        'SwisserAI — free tier (250 credits), then $9.99 / $19.99 / $39.99 a month. Best for a free tier and output grounded against real APIs.',
        'RPForger — $9.99 to $39.99 a month, or one-time credit packs from $12 to $149. Credits never expire. Best for steady, high-volume generation.',
        'PixelPilot AI — freemium, free first prompt. Best for trying one thing before committing anything.',
        'MATO — freemium. Best for community sharing around generated scripts.',
        'bldr.chat — paid. Best for chat-style iteration on a single script.',
        'Intelliscripts — per-script quota. Best for one-off scripts with no ongoing commitment.',
        'ChatGPT / Claude / Cursor — around $20 a month. Best at everything except FiveM specifically.',
        'RP Forge (mine) — prepaid credits only, €4.99 / €19.99 / €54.99, no expiry. Best for whole resources, framework conversion, and pushing generations to your server.',
      ]},

      { t: 'h2', text: 'First, the thing nobody selling these will tell you' },
      { t: 'p', text: 'Every one of these tools, mine included, produces code you have to test. Not “should probably test” — have to. Generated FiveM Lua has a characteristic failure mode where it looks completely correct, starts without errors, and then does the wrong thing under load or with a modded client.' },
      { t: 'p', text: 'If you are not willing to run a dev server, none of these tools are for you and you should buy finished scripts instead. That is not a sales pitch against the category, it is the honest entry requirement.' },

      { t: 'h2', text: 'The comparison I am not going to make: price per credit' },
      { t: 'p', text: 'Most of these tools sell credits. It is tempting to divide price by credits and rank them, and I am not going to, because the numbers are not in the same unit.' },
      { t: 'p', text: 'I do not know what one credit buys anywhere except my own tool. On mine, one credit is one complete generation on the Standard tier — typically a nine-file resource with a manifest, config, client, server, SQL and a working NUI. Somewhere else a credit might be one chat message, one file, or one retry. Until you know that, “$0.09 a credit” and “€0.36 a credit” are two different measurements pretending to be comparable.' },
      { t: 'p', text: 'So: check what a credit buys before you compare prices, including mine. Every tool here tells you its price per credit and none of them tell you that clearly. If you want the real number, generate the same script on two tools and compare what you were charged for the same finished result.' },

      { t: 'h2', text: 'Where the general models fail' },
      { t: 'p', text: 'ChatGPT, Claude and Cursor are better at writing code than any FiveM-specific tool here, mine included. They are also the worst choice for FiveM, and the reason is training data.' },
      { t: 'p', text: 'FiveM is a rounding error in a general model’s corpus. So they hallucinate the API surface — the canonical example, which shows up in every comparison of these tools, is ox_lib.notify_player(). It does not exist. It has never existed. The model will write it, explain it, and use it consistently across a file.' },
      { t: 'p', text: 'You can partly fix this with Cursor rules or a custom GPT, and people do. But you are maintaining that rule set yourself, forever, against a moving target.' },
      { t: 'p', text: 'Use them if: you are writing something mostly framework-agnostic, or you are an experienced FiveM dev who will catch the invented calls instantly.' },

      { t: 'h2', text: 'SwisserAI — the one I would recommend over mine in one specific case' },
      { t: 'p', text: 'SwisserAI grounds generation against the real ox_lib, oxmysql, QBCore, Qbox and ESX APIs and runs a linter that catches invented exports. That is a genuinely good approach to the hallucination problem and I would rather say so than pretend otherwise.' },
      { t: 'p', text: 'They also have a free tier — 250 credits, no card, with a small daily refill. I do not. If you want to try one of these tools tonight without paying anything, they are the answer and I am not.' },
      { t: 'p', text: 'Their weakness, per their own comparison, is being limited to stock libraries. If your server runs heavily customised internals, grounding against stock APIs helps less.' },
      { t: 'p', text: 'Use them if: you want a free tier, or your server is close to stock.' },

      { t: 'h2', text: 'RPForger — the closest thing to a direct competitor' },
      { t: 'p', text: 'A 12,000-word FiveM system prompt covering Cfx.re natives, ox_lib exports, QBCore and ESX internals and oxmysql patterns. Same problem, same general approach, and the most similar product in this list.' },
      { t: 'p', text: 'Their billing is more flexible than most write-ups — including an earlier draft of this one — give them credit for: subscriptions from $9.99 to $39.99 a month, and one-time credit packs from $12 to $149, with credits that do not expire. If you generate steadily, the subscription is the cheaper shape; if you do not, the packs exist. I had this wrong and it is worth correcting in public.' },
      { t: 'p', text: 'Two things to know. Their free generation is currently paused — their own words are that free access is temporarily limited due to demand and will return when capacity allows — so as of this writing you cannot try it for nothing either. And their delivery model is download-and-drop: you get files, you put them in resources/ yourself.' },
      { t: 'p', text: 'Use them if: you build constantly, or you want a very large FiveM-specific prompt behind a familiar chat flow.' },

      { t: 'h2', text: 'PixelPilot AI, MATO, bldr.chat, Intelliscripts' },
      { t: 'p', text: 'PixelPilot gives you a free first prompt with a Discord sign-in and no card, which is the lowest-friction way to see what any of these tools produce. MATO adds community sharing around generated scripts. bldr.chat is chat-style, good for iterating on one script, and is described in third-party comparisons as having heavier credit gating. Intelliscripts works on a per-script quota and does generation only, without iteration or debugging.' },
      { t: 'p', text: 'Use PixelPilot if: you want to see output quality before deciding anything.' },

      { t: 'h2', text: 'RP Forge — mine' },
      { t: 'p', text: 'The honest framing is that the pricing model is not what separates me from this list. Three things about the output do, and one thing makes me worse.' },
      { t: 'h3', text: 'It writes whole resources, not snippets' },
      { t: 'p', text: 'fxmanifest, config, client, server, the SQL schema, a full html/css/js NUI, and a README — usually nine files, ready to drop in as a folder. The thing I was trying to avoid when I built it was assembling a resource by hand out of six chat replies.' },
      { t: 'h3', text: 'It converts an entire existing resource between ESX, QBCore and Qbox' },
      { t: 'p', text: 'In one pass, for one charge regardless of how many files it contains. Not file by file: event names, job-grade differences, money and item API calls and the manifest dependencies are all kept consistent across the resource. I have not found another tool in this list that converts a whole resource in one pass — if one does, tell me and I will correct this.' },
      { t: 'h3', text: 'It pushes generations to your server from the browser' },
      { t: 'p', text: 'You pair your FiveM server once, then any generation can be sent to it without a download. The rest of this list is download-and-drop.' },
      { t: 'p', text: 'One honest note on that last part: the final step is manual. You move the folder and run ensure. FiveM’s server sandbox will not let one resource write into another resource’s folder at runtime, so nobody can make that fully one-click — not me, not anyone. Everything before that step is automatic.' },
      { t: 'h3', text: 'And a billing rule I have not seen anyone else make' },
      { t: 'p', text: 'You are not charged for broken output. If a generation comes back truncated, or the manifest declares a file that never got written, the charge does not happen — the completeness check sits in the billing path, not in a support ticket. This is the thing that made me distrust credit-based tools in the first place.' },
      { t: 'p', text: 'I only sell prepaid credits — €4.99 for 10, €19.99 for 50, €54.99 for 150, no expiry, no subscription option. That is a preference, not an advantage; RPForger will sell you non-expiring credits too. If a subscription suits your volume better, mine is the wrong shape for you.' },
      { t: 'p', text: 'The thing that makes it worse than several tools here: there is no free tier. €4.99 for 10 credits is the cheapest way in. If that is the blocker, PixelPilot’s free prompt or SwisserAI’s free tier are better starting points, and I would rather tell you that than have you pay €4.99 and feel misled.' },
      { t: 'p', text: 'Use it if: you want the whole resource instead of a snippet, you need framework conversion, or you are tired of paying for generations you could not use.' },

      { t: 'h2', text: 'How to actually choose' },
      { t: 'ul', items: [
        'Want to spend nothing tonight → PixelPilot’s free prompt or SwisserAI’s free tier. Those are the two working free entry points right now.',
        'Build constantly, every month → RPForger or SwisserAI on a monthly plan. Flat monthly beats per-generation at volume.',
        'Build occasionally → prepaid credits that do not expire. RPForger sells those and so do I; compare what one credit buys before you pick.',
        'Need a whole resource with a working NUI, or framework conversion → RP Forge.',
        'Want generations pushed to your server instead of downloaded → RP Forge.',
        'Server runs close to stock and you want API grounding → SwisserAI.',
        'You are an experienced FiveM dev writing something simple → honestly, just use Claude or ChatGPT and check its work. You will catch the invented calls.',
      ]},
      { t: 'p', text: 'Whatever you pick: test on a dev server first.' },
    ],
  },
];

export const postBySlug = (slug: string): Post | undefined =>
  POSTS.find(p => p.slug === slug);
