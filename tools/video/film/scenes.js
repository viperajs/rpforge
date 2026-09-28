/* Сценарият. Всяка сцена е функция update(t) върху абсолютното време на филма.
 *
 * Разрези (сек.): 0 интро · 6 "Describe/Plan/Build/Ship" · 10 чат+план ·
 * 22 билд · 34 валидация · 40 модели · 46 итерация · 54 конвертор · 64 деплой ·
 * 76 история · 81 EN/BG · 86 цени · 94 финал · 102 край.
 *
 * Фактите на екрана идват от кода, не от въображението: цените на тировете
 * (backend/model_tiers.py), пакетите (backend/pricing.py — редовните цени, не
 * промоционалните, защото промоцията изтича, а видеото остава), текстовете в
 * чата (frontend-react/src/lib/i18n.tsx), съобщенията на companion-а
 * (companion/rpforge_deploy/server.lua). Смениш ли някое от тях — смени и тук,
 * и пусни tools/check_claims.py.
 */
'use strict';

const DURATION = 102;
FILM.duration = DURATION;

// Замерванията на подредбата (къде е бутонът, докъде да превърти) имат смисъл
// само със заредени шрифтове — затова целият сценарий се строи след тях.
function buildFilm() {

const CHAPTERS = [
  ['Describe', 10, 22], ['Build', 22, 34], ['Validate', 34, 40], ['Models', 40, 46],
  ['Iterate', 46, 54], ['Convert', 54, 64], ['Deploy', 64, 76], ['History', 76, 81],
  ['EN / BG', 81, 86], ['Pricing', 86, 94],
];

// Всеки разрез между сцени получава "whoosh".
[6, 10, 34, 40, 46, 54, 64, 76, 81, 86, 94].forEach(c => cue(c - 0.18, 'whoosh', { d: 0.5 }));

function rel(el, root) {
  const a = el.getBoundingClientRect(), b = root.getBoundingClientRect();
  return { x: a.left - b.left, y: a.top - b.top, w: a.width, h: a.height,
           cx: a.left - b.left + a.width / 2, cy: a.top - b.top + a.height / 2 };
}
const blink = t => (Math.floor(t * 2.2) % 2 === 0 ? '<i class="caret"></i>' : '<i class="caret" style="opacity:0"></i>');

/** Трите части на текстовия блок (надзаглавие, заглавие, абзац) влизат една след друга. */
function copyIn(root, t, s, e, { stagger = 0.13, out = true } = {}) {
  const parts = Array.from(root.children);
  const o = out ? 1 - p(t, e - 0.4, 0.4, E.inCubic) : 1;
  parts.forEach((el, i) => {
    const k = p(t, s + i * stagger, 0.7, E.outQuint);
    rise(el, k * o, { y: 34, blur: 8 });
  });
}

/** Прозорец в перспектива: влиза отдолу, после бавно "диша". */
function winCam(el, t, s, { ry0 = -9, ry1 = -3, dur = 10, extra = '' } = {}) {
  const a = p(t, s, 0.95, E.outQuint);
  const ry = lerp(ry0, ry1, p(t, s, dur, E.inOutCubic)) - (1 - a) * 8;
  css(el, {
    opacity: a,
    transform: `perspective(2600px) translate3d(0, ${((1 - a) * 140).toFixed(1)}px, 0) rotateY(${ry.toFixed(3)}deg) rotateX(${(2.2 - (1 - a) * 6).toFixed(3)}deg) ${extra}`,
  });
}

// ══════════════════════════════════════════════════════════════════════════
// ФОН, ИСКРИ, ЗЪРНО, HUD — вървят през целия филм
// ══════════════════════════════════════════════════════════════════════════
(function background() {
  const grid = $('#bg .grid'), g1 = $('#bg .g1'), g2 = $('#bg .g2'), g3 = $('#bg .g3');
  const cv = $('#embers'), ctx = cv.getContext('2d');
  const r = rng(11), EMB = [];
  for (let i = 0; i < 80; i++) {
    EMB.push({ x: r() * W, y: r() * (H + 100), v: 18 + r() * 46, s: 0.8 + r() * 2.2,
               a: 0.25 + r() * 0.55, f: 0.8 + r() * 2.4, ph: r() * 6.28, amp: 10 + r() * 40 });
  }
  always(t => {
    css(grid, { transform: `translate3d(${-((t * 7) % 34).toFixed(2)}px, ${-((t * 4) % 34).toFixed(2)}px, 0)` });
    const place = (el, cx, cy, w, h) => css(el, { transform: `translate3d(${(cx - w / 2).toFixed(1)}px, ${(cy - h / 2).toFixed(1)}px, 0)` });
    place(g1, 560 + 260 * Math.sin(t * 0.11), 260 + 140 * Math.cos(t * 0.09), 1500, 1100);
    place(g2, 1480 + 200 * Math.cos(t * 0.08), 860 + 120 * Math.sin(t * 0.12), 1200, 1000);
    place(g3, 960 + 320 * Math.sin(t * 0.05 + 1), 540 + 170 * Math.cos(t * 0.07), 900, 900);

    ctx.clearRect(0, 0, W, H);
    ctx.globalCompositeOperation = 'lighter';
    for (const e of EMB) {
      const y = H + 50 - ((e.y + e.v * t) % (H + 100));
      const x = e.x + Math.sin(t * 0.6 + e.ph) * e.amp;
      const fl = 0.55 + 0.45 * Math.sin(t * e.f * 2 + e.ph);
      const a = e.a * fl * clamp(y / 300) * 0.8;
      ctx.fillStyle = `rgba(249,115,22,${(a * 0.18).toFixed(3)})`;
      ctx.beginPath(); ctx.arc(x, y, e.s * 4, 0, 6.283); ctx.fill();
      ctx.fillStyle = `rgba(253,186,116,${a.toFixed(3)})`;
      ctx.beginPath(); ctx.arc(x, y, e.s, 0, 6.283); ctx.fill();
    }
    ctx.globalCompositeOperation = 'source-over';
  });
})();

/** Искри от "удар по наковалнята". Всяка частица е аналитична функция на възрастта си. */
const BURSTS = [];
function burst(t, x, y, n, { seed = 1, power = 1, up = 0.75 } = {}) {
  const r = rng(seed), parts = [];
  for (let i = 0; i < n; i++) {
    const down = r() > up;
    const ang = down ? Math.PI * (0.1 + r() * 0.8) : -Math.PI * (0.02 + r() * 0.96);
    const v = (380 + Math.pow(r(), 1.6) * 1500) * power;
    parts.push({ dx: Math.cos(ang) * v, dy: Math.sin(ang) * v, life: 0.45 + r() * 1.25, w: 1 + r() * 2.4 });
  }
  BURSTS.push({ t, x, y, parts });
}
(function sparks() {
  const cv = $('#fx'), ctx = cv.getContext('2d');
  const K = 3.2, G = 1400;
  const pos = (pt, a) => { const d = (1 - Math.exp(-K * a)) / K; return [pt.dx * d, pt.dy * d + 0.5 * G * a * a]; };
  always(t => {
    ctx.clearRect(0, 0, W, H);
    ctx.globalCompositeOperation = 'lighter';
    ctx.lineCap = 'round';
    for (const b of BURSTS) {
      const age0 = t - b.t;
      if (age0 < 0 || age0 > 2) continue;
      for (const pt of b.parts) {
        if (age0 > pt.life) continue;
        const u = age0 / pt.life;
        const [x1, y1] = pos(pt, age0), [x0, y0] = pos(pt, Math.max(0, age0 - 0.03));
        const col = u < 0.18 ? '255,247,237' : u < 0.45 ? '253,186,116' : u < 0.75 ? '249,115,22' : '239,68,68';
        ctx.strokeStyle = `rgba(${col},${(1 - u * u).toFixed(3)})`;
        ctx.lineWidth = pt.w * (1 - u * 0.7);
        ctx.beginPath(); ctx.moveTo(b.x + x0, b.y + y0); ctx.lineTo(b.x + x1, b.y + y1); ctx.stroke();
      }
    }
    ctx.globalCompositeOperation = 'source-over';
  });
})();

(function grainAndGrade() {
  const n = document.createElement('canvas'); n.width = n.height = 256;
  const c = n.getContext('2d'), img = c.createImageData(256, 256), r = rng(5);
  for (let i = 0; i < img.data.length; i += 4) { const v = (r() * 255) | 0; img.data[i] = img.data[i + 1] = img.data[i + 2] = v; img.data[i + 3] = 255; }
  c.putImageData(img, 0, 0);
  const grain = $('#grain');
  grain.style.backgroundImage = `url(${n.toDataURL()})`;
  const flash = $('#flash'), black = $('#black'), world = $('#world');
  always(t => {
    // зърното се сменя 12 пъти в секунда: достатъчно за "филм", без да изяжда битрейта
    const f = Math.floor(t * 12);
    const h1 = ((Math.sin(f * 12.9898) * 43758.5453) % 1 + 1) % 1, h2 = ((Math.sin(f * 78.233) * 12543.123) % 1 + 1) % 1;
    css(grain, { transform: `translate3d(${(h1 * 128) | 0}px, ${(h2 * 128) | 0}px, 0)` });
    // удари: светкавица + разклащане
    let fl = 0, sh = 0;
    for (const [s, a] of [[1.0, 0.9], [94.3, 0.55]]) {
      if (t >= s) { fl = Math.max(fl, a * Math.exp(-(t - s) * 7)); sh = Math.max(sh, 16 * a * Math.exp(-(t - s) * 9)); }
    }
    css(flash, { opacity: fl.toFixed(3) });
    css(world, { transform: sh > 0.2 ? `translate3d(${(sh * Math.sin(t * 97)).toFixed(2)}px, ${(sh * Math.cos(t * 83)).toFixed(2)}px, 0)` : 'none' });
    css(black, { opacity: (1 - p(t, 0, 0.35, E.linear)) + p(t, DURATION - 1.2, 1.1, E.inOutCubic) });
  });
})();

(function hud() {
  const root = $('#hud');
  root.innerHTML = CHAPTERS.map(([n]) => `<div class="ch"><b>${n}</b><i></i></div>`).join('');
  const chs = $$('.ch', root);
  always(t => {
    css(root, { opacity: inOut(t, 9.9, 94.1, 0.6, 0.6) });
    CHAPTERS.forEach(([, s, e], i) => {
      const k = clamp((t - s) / (e - s));
      const bar = chs[i].lastChild, lab = chs[i].firstChild;
      bar.style.setProperty('--k', k.toFixed(4));
      css(lab, { color: t >= s && t < e ? '#fb923c' : t >= e ? '#5b5b66' : '#34343d' });
    });
  });
})();

// ══════════════════════════════════════════════════════════════════════════
// 00 · ИНТРО — удар по наковалнята
// ══════════════════════════════════════════════════════════════════════════
(function intro() {
  const S = $('#s-intro'), core = $('#in-core'), mark = $('#in-mark');
  const letters = $$('#in-word span'), tag = $('#in-tag'), pills = $$('#in-pills .pill');
  const STRIKE = 1.0;
  cue(0.05, 'riser', { d: STRIKE - 0.05 });
  cue(STRIKE, 'impact');
  burst(STRIKE, 960, 350, 260, { seed: 3, power: 1.05 });
  cue(1.55, 'whoosh', { d: 0.7, v: 0.45 });
  pills.forEach((_, i) => cue(3.25 + i * 0.09, 'tick'));
  scene('s-intro', 0, 6.25, t => {
    sceneFade(S, t, -1, 6.25, { fin: 0.01, fout: 0.55, zout: 0.08 });
    // накаляване преди удара
    const heat = p(t, 0.1, STRIKE - 0.1, E.inCubic);
    const flick = 0.85 + 0.15 * Math.sin(t * 43) * Math.sin(t * 17);
    css(core, { opacity: t < STRIKE ? heat * flick : 0, transform: `scale(${(0.15 + heat * 1.4).toFixed(3)})` });
    // знакът: изстиващ метал
    const k = p(t, STRIKE, 0.55, E.outExpo), cool = p(t, STRIKE, 1.6, E.outCubic);
    const bob = Math.sin((t - STRIKE) * 1.4) * 5 * p(t, STRIKE + 0.6, 1);
    css(mark, {
      opacity: t < STRIKE ? 0 : 1,
      transform: `translate3d(0, ${bob.toFixed(2)}px, 0) scale(${lerp(1.28, 1, k).toFixed(4)})`,
      filter: `brightness(${lerp(3.4, 1, cool).toFixed(3)}) saturate(${lerp(0.35, 1, cool).toFixed(3)}) drop-shadow(0 0 ${lerp(70, 26, cool).toFixed(1)}px rgba(249,115,22,${lerp(0.95, 0.45, cool).toFixed(3)}))`,
    });
    letters.forEach((el, i) => {
      const kk = p(t, 1.55 + i * 0.05, 0.75, E.outQuint);
      css(el, { opacity: kk, transform: `translate3d(0, ${((1 - kk) * 70).toFixed(1)}px, 0) rotateX(${((1 - kk) * -50).toFixed(1)}deg)`, filter: kk >= 1 ? 'none' : `blur(${((1 - kk) * 10).toFixed(2)}px)` });
    });
    rise(tag, p(t, 2.55, 0.8, E.outQuint), { y: 22, blur: 8 });
    pills.forEach((el, i) => rise(el, p(t, 3.25 + i * 0.09, 0.6, E.outBackSoft), { y: 18, blur: 4, scale: 0.12 }));
  });
})();

// ══════════════════════════════════════════════════════════════════════════
// 00 · Describe it. Plan it. Build it. Ship it.
// ══════════════════════════════════════════════════════════════════════════
(function kinetic() {
  const S = $('#s-kin'), words = $$('#s-kin .kin'), bg = $('#kin-bg'), steps = $$('#s-kin .kin-steps span');
  const AT = [6.0, 7.0, 8.0, 9.0];
  AT.forEach(a => cue(a, 'hit'));
  scene('s-kin', 5.75, 10.15, t => {
    sceneFade(S, t, 5.75, 10.15, { fin: 0.3, fout: 0.4, zin: 0.02 });
    css(bg, { transform: `translate3d(${(-(t - 5.75) * 300).toFixed(1)}px, 0, 0)` });
    words.forEach((el, i) => {
      const a = AT[i], kin = p(t, a, 0.32, E.outExpo);
      const kout = i < 3 ? p(t, a + 0.8, 0.2, E.inCubic) : 0;
      const on = t >= a - 0.01 && (i === 3 || t < a + 1.0);
      show(el, on);
      if (!on) return;
      const big = el.firstChild, sub = el.lastChild;
      css(big, {
        opacity: kin * (1 - kout),
        transform: `scale(${(lerp(1.35, 1, kin) * lerp(1, 0.9, kout)).toFixed(4)}) translate3d(0, ${(kout * -30).toFixed(1)}px, 0)`,
        filter: kin >= 1 && kout <= 0 ? 'none' : `blur(${((1 - kin) * 18 + kout * 10).toFixed(2)}px)`,
      });
      rise(sub, p(t, a + 0.12, 0.45, E.outQuint) * (1 - kout), { y: 16, blur: 6 });
    });
    steps.forEach((el, i) => css(el, { color: t >= AT[i] ? (t < AT[i] + 1 || i === 3 ? '#fb923c' : '#6b6b76') : '#2e2e36' }));
  });
})();

// ══════════════════════════════════════════════════════════════════════════
// 01–02 · ЧАТ: описание → безплатен план → билд
// ══════════════════════════════════════════════════════════════════════════
const PROMPT = 'Drug lab with 3 cooking stations, an NUI temperature minigame, police alerts when someone starts cooking, and a sell run.';

const PLAN = [
  ['Drug Lab — QBCore\n', 'h'],
  ['Economic resource · 8 files\n\n', 'm'],
  ['• ', 'b'], ['3 cooking stations from Config, each with an ox_target zone\n', 'id'],
  ['• ', 'b'], ['Needs chemicals + a lab_key — checked on the server, not the client\n', 'id'],
  ['• ', 'b'], ['NUI temperature minigame: keep the needle in the green for 45s\n', 'id'],
  ['• ', 'b'], ['Police alert with a flashing blip when a cook starts (on-duty only)\n', 'id'],
  ['• ', 'b'], ['Sell run to an NPC buyer; price per bag set in Config\n', 'id'],
  ['• ', 'b'], ['Distance, item and cooldown checks on every server event\n\n', 'id'],
  ['fxmanifest · config · client · server · html/ · README', 'f'],
].map(([s, c]) => ({ s, c }));

const SRC = {
  'fxmanifest.lua': `fx_version 'cerulean'
game 'gta5'
lua54 'yes'

name 'drug-lab'
description 'Drug lab with an NUI cooking minigame'
version '1.0.0'

shared_scripts { '@ox_lib/init.lua', 'config.lua' }
client_scripts { 'client.lua' }
server_scripts { 'server.lua' }

ui_page 'html/index.html'
files { 'html/index.html', 'html/style.css', 'html/app.js' }

dependencies { 'qb-core', 'ox_lib', 'ox_target' }`,
  'config.lua': `Config = {}

Config.CookTime  = 45          -- seconds on the minigame
Config.SellPrice = 250         -- per bag
Config.PoliceJob = 'police'
Config.KeyItem   = 'lab_key'

Config.Recipe = {
    chemicals   = 2,
    baking_soda = 1,
}

Config.Stations = {
    { coords = vector3(1391.9, 3605.6, 38.9) },
    { coords = vector3(2433.4, 4968.9, 42.3) },
    { coords = vector3(-1100.2, 4893.5, 216.1) },
}`,
  'client.lua': `local QBCore = exports['qb-core']:GetCoreObject()

CreateThread(function()
    for id, station in ipairs(Config.Stations) do
        exports.ox_target:addSphereZone({
            coords = station.coords,
            radius = 1.5,
            options = {{
                label = 'Start cooking',
                icon = 'fa-solid fa-flask',
                onSelect = function()
                    TriggerServerEvent('druglab:server:startCook', id)
                end,
            }},
        })
    end
end)

RegisterNetEvent('druglab:client:cook', function(seconds)
    SetNuiFocus(true, true)
    SendNUIMessage({ action = 'open', seconds = seconds })
end)`,
  'server.lua': `local QBCore = exports['qb-core']:GetCoreObject()
local cooking = {}

local function notify(src, msg)
    TriggerClientEvent('QBCore:Notify', src, msg, 'error')
end

local function alertPolice(coords)
    for _, id in pairs(QBCore.Functions.GetPlayers()) do
        local cop = QBCore.Functions.GetPlayer(id)
        local job = cop and cop.PlayerData.job
        if job and job.name == Config.PoliceJob and job.onduty then
            TriggerClientEvent('druglab:client:alert', id, coords)
        end
    end
end

RegisterNetEvent('druglab:server:startCook', function(stationId)
    local src = source
    local Player = QBCore.Functions.GetPlayer(src)
    local station = Config.Stations[stationId]
    if not Player or not station or cooking[src] then return end

    local ped = GetPlayerPed(src)
    if #(GetEntityCoords(ped) - station.coords) > 3.0 then return end

    if not Player.Functions.GetItemByName(Config.KeyItem) then
        return notify(src, 'You need a lab key')
    end

    for item, amount in pairs(Config.Recipe) do
        local has = Player.Functions.GetItemByName(item)
        if not has or has.amount < amount then
            return notify(src, 'Missing ' .. item)
        end
    end

    for item, amount in pairs(Config.Recipe) do
        Player.Functions.RemoveItem(item, amount)
    end

    cooking[src] = true
    alertPolice(station.coords)
    TriggerClientEvent('druglab:client:cook', src, Config.CookTime)
end)`,
  'html/index.html': `<!DOCTYPE html>
<html>
<head>
  <link rel="stylesheet" href="style.css">
</head>
<body>
  <div id="lab" class="hidden">
    <div class="gauge"><div id="needle"></div></div>
    <div id="timer">45</div>
  </div>
  <script src="app.js"></script>
</body>
</html>`,
  'html/style.css': `body { margin: 0; font-family: sans-serif; }
.hidden { display: none; }
#lab { position: absolute; bottom: 8vh; left: 50%; }
.gauge { width: 420px; height: 18px; border-radius: 9px; }
#needle { width: 4px; height: 26px; background: #f97316; }`,
  'html/app.js': `window.addEventListener('message', (e) => {
  if (e.data.action !== 'open') return;
  document.getElementById('lab').classList.remove('hidden');
  start(e.data.seconds);
});`,
  'README.md': `# drug-lab

QBCore drug lab: three stations and an NUI minigame.

## Install
1. Drop the drug-lab folder into resources/
2. Add "ensure drug-lab" to server.cfg
3. Add the items: chemicals, baking_soda, lab_key`,
};
const TOK = {};
for (const k in SRC) TOK[k] = k.endsWith('.lua') ? luaTokens(SRC[k]) : markupTokens(SRC[k]);

// кога се пише всеки файл [име, начало, продължителност]
const BUILD = [
  ['fxmanifest.lua', 22.35, 0.65], ['config.lua', 23.05, 0.75], ['client.lua', 23.85, 0.9],
  ['server.lua', 24.85, 4.9], ['html/index.html', 29.85, 0.4], ['html/style.css', 30.3, 0.35],
  ['html/app.js', 30.7, 0.3], ['README.md', 31.05, 0.3],
];
const BUILT = 31.45;       // всичко написано и валидирано
const BUILD_CLICK = 22.0;

(function chat() {
  const S = $('#s-chat'), win = $('#cw');
  const vp = $('#cw-vp'), thread = $('#cw-thread'), empty = $('#cw-empty');
  const urow = $('#cw-urow'), bubble = $('#cw-bubble'), prow = $('#cw-prow'), frow = $('#cw-frow');
  const planning = $('#cw-planning'), planned = $('#cw-planned'), plan = $('#cw-plan'), actions = $('#cw-actions'), buildBtn = $('#cw-build');
  const building = $('#cw-building'), built = $('#cw-built'), writing = $('#cw-writing'), files = $('#cw-files');
  const tabsEl = $('#cw-tabs'), fname = $('#cw-fname'), lines = $('#cw-lines'), fcount = $('#cw-fcount');
  const comp = $('#cw-comp'), input = $('#cw-input'), send = $('#cw-send'), hint = $('#cw-hint mark');
  const credits = $('#cw-credits'), minus = $('#cw-minus'), conv = $('#cw-conv');
  const cpA = $('#cp-describe'), cpB = $('#cp-build');
  const pane = CodePane($('#cw-code'), { lineH: 26, lines: 14 });

  tabsEl.innerHTML = BUILD.map(([n]) => `<span class="tab">${n}</span>`).join('');
  const tabs = $$('.tab', tabsEl);

  // замерване на статичната подредба (всичко е подредено с opacity, не с display),
  // затова текстът, който ще се появи, се слага предварително — невидим, но с размер
  text(bubble, PROMPT);
  html(plan, revealHTML(PLAN, 0, true, false));
  const clipW = tabsEl.parentElement.clientWidth;
  const tabRight = tabs.map(el => el.offsetLeft + el.offsetWidth);
  const scrollTo = frow.offsetTop - 14;
  const P = { input: rel(input, win), send: rel(send, win), build: rel(buildBtn, win) };

  const typer = Typer(PROMPT, 11.35, 50, 7);
  const tSend = typer.end + 0.4;
  const planS = Stream(PLAN.map(x => x.s).join(''), tSend + 0.85, 5.0, 3);
  const planEnd = planS.end;
  cue(tSend + 0.15, 'pop');
  cue(planEnd + 0.1, 'success', { v: 0.5 });
  BUILD.forEach(([, s]) => cue(s, 'tick'));
  cue(BUILT, 'success');
  cue(BUILT + 0.25, 'coin');

  const cursor = Cursor(win, [
    [10.9, 980, 790], [11.25, P.input.x + 180, P.input.y + 26],
    [typer.end - 0.1, P.input.x + 190, P.input.y + 30], [tSend - 0.02, P.send.cx, P.send.cy],
    [tSend + 0.9, 760, 560], [20.9, 640, 520], [21.75, P.build.x + 90, P.build.cy],
    [22.6, 950, 640],
  ], [11.2, tSend, BUILD_CLICK]);

  // активен таб във времето (накрая се връщаме на server.lua)
  const EVENTS = BUILD.map(([, s], i) => [s, i]).concat([[BUILT, 3]]);
  const activeAt = t => { let k = -1; for (let i = 0; i < EVENTS.length; i++) if (t >= EVENTS[i][0]) k = i; return k; };
  const tabShift = i => Math.max(0, tabRight[i] - clipW + 30);

  scene('s-chat', 9.75, 34.25, t => {
    sceneFade(S, t, 9.75, 34.25, { fin: 0.01, fout: 0.5 });
    // камера: влизане, приближаване към кода, отдалечаване
    const push = p(t, 24.7, 1.3, E.inOutCubic) * (1 - p(t, BUILT + 0.3, 1.3, E.inOutCubic));
    winCam(win, t, 10.0, { ry0: -9, ry1: -3.5, dur: 14,
      extra: `translate3d(${(-push * 70).toFixed(1)}px, ${(-push * 30).toFixed(1)}px, 0) scale(${(1 + push * 0.1).toFixed(4)})` });
    css(win, { transformOrigin: '62% 72%' });

    copyIn(cpA, t, 10.05, 22.05);
    show(cpA, t < 22.1);
    copyIn(cpB, t, 22.15, 34.25);
    show(cpB, t >= 22.1);

    // ── композер
    const focused = t >= 11.2 && t < tSend;
    comp.classList.toggle('focus', focused);
    if (t < typer.start) html(input, '<span class="ph">Describe your script or ask for a change…</span>' + (focused ? blink(t) : ''));
    else if (t < tSend) {
      const n = typer.count(t);
      html(input, esc(PROMPT.slice(0, n)) + (n < PROMPT.length ? '<i class="caret"></i>' : blink(t)));
    } else html(input, '<span class="ph">Describe your script or ask for a change…</span>');
    const sendPress = t >= tSend - 0.05 && t < tSend + 0.12 ? 0.94 : 1;
    css(send, { transform: `scale(${sendPress})`, boxShadow: t > typer.end && t < tSend + 0.3 ? '0 0 26px rgba(249,115,22,0.6)' : 'none' });
    hint.style.setProperty('--k', p(t, planEnd + 0.2, 0.6, E.outCubic).toFixed(3));
    css(hint, { color: t > planEnd + 0.2 ? '#fdba74' : '' });

    // ── празно състояние → нишка
    const gone = p(t, tSend, 0.4, E.inCubic);
    css(empty, { opacity: 1 - gone, transform: `translate3d(0, ${(-gone * 30).toFixed(1)}px, 0)` });
    const newConv = p(t, tSend + 0.15, 0.4, E.outCubic);
    css(conv, { opacity: newConv, maxHeight: `${(newConv * 44).toFixed(1)}px`, paddingTop: `${(newConv * 9).toFixed(1)}px`, paddingBottom: `${(newConv * 9).toFixed(1)}px` });
    text(bubble, PROMPT);
    const ub = p(t, tSend + 0.05, 0.45, E.outBackSoft);
    css(urow, { opacity: clamp(ub * 1.4), transform: `translate3d(0, ${((1 - ub) * 24).toFixed(1)}px, 0) scale(${lerp(0.94, 1, ub).toFixed(4)})`, transformOrigin: '100% 100%' });

    // ── план
    const pOn = p(t, tSend + 0.35, 0.3);
    css(prow, { opacity: pOn });
    const done = t >= planEnd + 0.05;
    css(planning, { opacity: done ? 1 - p(t, planEnd + 0.05, 0.25) : (0.55 + 0.45 * Math.sin(t * 8)).toFixed(3) });
    css(planned, { opacity: p(t, planEnd + 0.1, 0.35) });
    html(plan, revealHTML(PLAN, planS.count(t), true, t < planEnd));
    const ak = p(t, planEnd + 0.25, 0.6, E.outQuint);
    rise(actions, ak, { y: 16, blur: 4 });
    const bp = t >= BUILD_CLICK - 0.05 && t < BUILD_CLICK + 0.14 ? 0.95 : 1;
    const hover = t > 21.6 && t < BUILD_CLICK + 0.4;
    css(buildBtn, { transform: `scale(${bp})`, boxShadow: hover ? '0 0 0 4px rgba(249,115,22,0.25), 0 8px 34px rgba(249,115,22,0.6)' : '' });

    // ── билд: прозорецът "превърта" надолу към файловете
    const sc = p(t, BUILD_CLICK + 0.2, 0.85, E.inOutCubic);
    css(thread, { transform: `translate3d(0, ${(-sc * scrollTo).toFixed(1)}px, 0)` });
    const fOn = p(t, BUILD_CLICK + 0.2, 0.35);
    css(frow, { opacity: fOn });
    rise(files, p(t, BUILD_CLICK + 0.3, 0.6, E.outQuint), { y: 30, blur: 6 });
    css(building, { opacity: t < BUILT ? 1 : 1 - p(t, BUILT, 0.25) });
    css(built, { opacity: p(t, BUILT + 0.05, 0.35) });

    const ev = activeAt(t);
    const ai = ev >= 0 ? EVENTS[ev][1] : 0;
    tabs.forEach((el, i) => {
      const k = p(t, BUILD[i][1] - 0.05, 0.25, E.outBack);
      css(el, { opacity: clamp(k), transform: `translate3d(0, ${((1 - k) * 10).toFixed(1)}px, 0)` });
      el.classList.toggle('on', i === ai);
    });
    const sh = ev <= 0 ? 0 : lerp(tabShift(EVENTS[ev - 1][1]), tabShift(ai), p(t, EVENTS[ev][0], 0.35, E.inOutCubic));
    css(tabsEl, { transform: `translate3d(${(-sh).toFixed(1)}px, 0, 0)` });

    const [name, s0, d0] = BUILD[ai];
    const fin = t >= BUILT;
    const n = fin ? SRC[name].length : Math.floor(Stream(SRC[name], s0, d0, 17 + ai).count(t));
    pane(SRC[name], TOK[name], n, { caret: !fin && t < s0 + d0 });
    text(fname, name);
    text(lines, lineCount(SRC[name], n) + ' lines');
    text(writing, BUILD.filter(([, s]) => t >= s).map(([nm]) => nm).pop() || 'fxmanifest.lua');
    const count = BUILD.filter(([, s]) => t >= s).length;
    text(fcount, count + (count === 1 ? ' file' : ' files'));

    // ── кредитите падат едва след валидацията
    const ck = p(t, BUILT + 0.25, 0.5, E.outCubic);
    text(credits, String(countTo(46, 42, ck)));
    const mk = inOut(t, BUILT + 0.25, BUILT + 1.6, 0.2, 0.5);
    css(minus, { opacity: mk, transform: `translate3d(0, ${(-p(t, BUILT + 0.25, 1.35) * 16).toFixed(1)}px, 0)` });

    cursor(t);
  });
})();

// ══════════════════════════════════════════════════════════════════════════
// 03 · ВАЛИДАЦИЯ
// ══════════════════════════════════════════════════════════════════════════
(function validate() {
  const S = $('#s-val'), copy = $('#s-val .copy'), card = $('#vc'), rows = $$('#vc .vrow');
  const stamp = $('#vc-stamp'), note = $('#vc-note');
  const CHECK = [34.95, 35.5, 36.05, 36.6], STAMP = 37.25;
  CHECK.forEach(c => cue(c, 'check'));
  cue(STAMP, 'stamp');
  const sp = rel(stamp, $('#stage'));
  burst(STAMP + 0.02, sp.cx, sp.cy, 70, { seed: 9, power: 0.55, up: 0.6 });
  scene('s-val', 33.75, 40.25, t => {
    sceneFade(S, t, 33.75, 40.25);
    copyIn(copy, t, 34.0, 40.25);
    const k = p(t, 34.1, 0.9, E.outQuint);
    css(card, { opacity: k, transform: `perspective(2400px) translate3d(${((1 - k) * 120).toFixed(1)}px, 0, 0) rotateY(${(lerp(-14, -4, k) + p(t, 34, 6) * 2).toFixed(3)}deg)` });
    rows.forEach((el, i) => {
      const on = p(t, 34.3 + i * 0.55, 0.4, E.outCubic);
      rise(el, on, { y: 14, blur: 3 });
      const spin = el.querySelector('.spin'), ok = el.querySelector('.ok');
      const c = p(t, CHECK[i], 0.35, E.outBack);
      css(spin, { opacity: 1 - p(t, CHECK[i], 0.1), transform: `rotate(${(t * 560) % 360}deg)` });
      css(ok, { opacity: clamp(c * 2), transform: `scale(${c.toFixed(4)})` });
      css(el, { color: t >= CHECK[i] ? '#f4f4f5' : '#8b8b96' });
    });
    const s = p(t, STAMP, 0.45, E.outExpo);
    css(stamp, { opacity: s, transform: `scale(${lerp(1.9, 1, s).toFixed(4)}) rotate(${lerp(-8, -3, s).toFixed(2)}deg)`, boxShadow: `0 0 ${(40 * (1 - p(t, STAMP, 1.2))).toFixed(1)}px rgba(74,222,128,0.8)` });
    rise(note, p(t, STAMP + 0.3, 0.6, E.outQuint), { y: 12, blur: 4 });
  });
})();

// ══════════════════════════════════════════════════════════════════════════
// 04 · МОДЕЛИ
// ══════════════════════════════════════════════════════════════════════════
(function models() {
  const S = $('#s-models'), copy = $('#s-models .copy'), cards = $$('#s-models .tier'), ring = $('#md-ring');
  const CR = [1, 4, 8];
  cards.forEach((_, i) => cue(40.45 + i * 0.16, 'pop'));
  scene('s-models', 39.75, 46.25, t => {
    sceneFade(S, t, 39.75, 46.25);
    copyIn(copy, t, 40.0, 46.25);
    cards.forEach((el, i) => {
      const k = p(t, 40.4 + i * 0.16, 0.9, E.outQuint);
      const lift = i === 2 ? p(t, 42.4, 0.8, E.outBackSoft) * 16 : 0;
      const fl = Math.sin(t * 1.3 + i * 1.7) * 4;
      css(el, {
        opacity: k,
        transform: `translate3d(0, ${((1 - k) * 120 - lift + fl).toFixed(1)}px, 0) rotateX(${((1 - k) * 34).toFixed(2)}deg)`,
        filter: k >= 1 ? 'none' : `blur(${((1 - k) * 8).toFixed(2)}px)`,
      });
      text(el.querySelector('.cr b'), String(countTo(0, CR[i], p(t, 40.6 + i * 0.16, 0.8, E.outCubic))));
      const bar = el.querySelector('.bar i'), w = +bar.style.getPropertyValue('--w');
      css(bar, { transform: `scaleX(${(w * p(t, 41.1 + i * 0.18, 1.0, E.outCubic)).toFixed(4)})` });
    });
    const glow = 0.5 + 0.5 * Math.sin(t * 2.4);
    css(ring, { background: `conic-gradient(from ${(t * 140).toFixed(1)}deg, #f97316, #ef4444, #fdba74, #f97316)` });
    css(cards[2], { boxShadow: `0 50px 110px -40px rgba(0,0,0,0.9), 0 0 ${(60 + glow * 50).toFixed(0)}px -10px rgba(249,115,22,${(0.25 + glow * 0.25).toFixed(3)})` });
  });
})();

// ══════════════════════════════════════════════════════════════════════════
// 05 · ИТЕРАЦИЯ
// ══════════════════════════════════════════════════════════════════════════
const ITER_PROMPT = 'Add a 10-minute cooldown per player and make the sell price a range.';
const ITER_PLAN = [
  ['Update to Drug Lab\n', 'h'],
  ['• ', 'b'], ['Per-player cooldown keyed by citizenid — Config.Cooldown = 600\n', 'id'],
  ['• ', 'b'], ['Sell price rolls between Config.SellPrice.min and .max\n', 'id'],
  ['• ', 'b'], ['Everything else stays exactly as it is', 'id'],
].map(([s, c]) => ({ s, c }));
const ITER_SRC = `local QBCore = exports['qb-core']:GetCoreObject()
local cooking = {}
local lastCook = {}

RegisterNetEvent('druglab:server:startCook', function(stationId)
    local src = source
    local Player = QBCore.Functions.GetPlayer(src)
    local station = Config.Stations[stationId]
    if not Player or not station or cooking[src] then return end

    local cid = Player.PlayerData.citizenid
    local last = lastCook[cid]
    if last and os.time() - last < Config.Cooldown then
        return notify(src, 'The lab is still cooling down')
    end
    lastCook[cid] = os.time()`;
const ITER_NEW = [2, 10, 11, 12, 13, 14, 15];

(function iterate() {
  const S = $('#s-iter'), win = $('#iw'), copy = $('#s-iter .copy');
  const thread = $('#iw-thread'), urow = $('#iw-urow'), bubble = $('#iw-bubble'), prow = $('#iw-prow'), frow = $('#iw-frow');
  const planning = $('#iw-planning'), planned = $('#iw-planned'), plan = $('#iw-plan'), actions = $('#iw-actions'), btn = $('#iw-build');
  const comp = $('#iw-comp'), input = $('#iw-input'), send = $('#iw-send'), credits = $('#iw-credits'), minus = $('#iw-minus');
  const codeEl = $('#iw-code');
  const pane = CodePane(codeEl, { lineH: 26, lines: 18 });
  const tok = luaTokens(ITER_SRC);
  const bars = ITER_NEW.map(i => { const d = document.createElement('div'); d.className = 'hl'; d.style.top = `${12 + i * 26}px`; codeEl.appendChild(d); return d; });
  text(bubble, ITER_PROMPT);
  html(plan, revealHTML(ITER_PLAN, 0, true, false));
  const scrollTo = frow.offsetTop - 14;
  const P = { input: rel(input, win), send: rel(send, win), btn: rel(btn, win) };

  const typer = Typer(ITER_PROMPT, 47.0, 52, 21);
  const tSend = typer.end + 0.35;
  const planS = Stream(ITER_PLAN.map(x => x.s).join(''), tSend + 0.6, 1.5, 4);
  const CLICK = Math.max(planS.end + 0.9, 51.3);
  const SHOW = CLICK + 0.2;
  cue(tSend + 0.1, 'pop');
  ITER_NEW.forEach((_, i) => cue(SHOW + 0.45 + i * 0.1, 'tick', { v: 0.5 }));
  cue(SHOW + 0.5, 'coin');
  const cursor = Cursor(win, [
    [46.5, 980, 790], [46.85, P.input.x + 180, P.input.y + 26], [typer.end - 0.1, P.input.x + 200, P.input.y + 30],
    [tSend - 0.02, P.send.cx, P.send.cy], [tSend + 0.8, 760, 560], [CLICK - 0.02, P.btn.x + 100, P.btn.cy], [CLICK + 0.7, 900, 700],
  ], [46.8, tSend, CLICK]);

  scene('s-iter', 45.75, 54.25, t => {
    sceneFade(S, t, 45.75, 54.25, { fin: 0.4 });
    winCam(win, t, 45.75, { ry0: -8, ry1: -4, dur: 8 });
    copyIn(copy, t, 46.0, 54.25);

    const focused = t >= 46.8 && t < tSend;
    comp.classList.toggle('focus', focused);
    if (t < typer.start || t >= tSend) html(input, '<span class="ph">Describe your script or ask for a change…</span>' + (focused ? blink(t) : ''));
    else { const n = typer.count(t); html(input, esc(ITER_PROMPT.slice(0, n)) + (n < ITER_PROMPT.length ? '<i class="caret"></i>' : blink(t))); }
    css(send, { transform: `scale(${t >= tSend - 0.05 && t < tSend + 0.12 ? 0.94 : 1})` });

    text(bubble, ITER_PROMPT);
    const ub = p(t, tSend + 0.05, 0.45, E.outBackSoft);
    css(urow, { opacity: clamp(ub * 1.4), transform: `translate3d(0, ${((1 - ub) * 24).toFixed(1)}px, 0) scale(${lerp(0.94, 1, ub).toFixed(4)})`, transformOrigin: '100% 100%' });
    css(prow, { opacity: p(t, tSend + 0.3, 0.3) });
    const done = t >= planS.end + 0.05;
    css(planning, { opacity: done ? 1 - p(t, planS.end + 0.05, 0.25) : (0.55 + 0.45 * Math.sin(t * 8)).toFixed(3) });
    css(planned, { opacity: p(t, planS.end + 0.1, 0.35) });
    html(plan, revealHTML(ITER_PLAN, planS.count(t), true, t < planS.end));
    rise(actions, p(t, planS.end + 0.2, 0.6, E.outQuint), { y: 16, blur: 4 });
    css(btn, { transform: `scale(${t >= CLICK - 0.05 && t < CLICK + 0.14 ? 0.95 : 1})`,
               boxShadow: t > CLICK - 0.5 && t < CLICK + 0.4 ? '0 0 0 4px rgba(249,115,22,0.25), 0 8px 34px rgba(249,115,22,0.6)' : '' });

    const sc = p(t, SHOW, 0.8, E.inOutCubic);
    css(thread, { transform: `translate3d(0, ${(-sc * scrollTo).toFixed(1)}px, 0)` });
    css(frow, { opacity: p(t, SHOW, 0.35) });
    pane(ITER_SRC, tok, ITER_SRC.length, { caret: false });
    bars.forEach((b, i) => {
      const k = p(t, SHOW + 0.45 + i * 0.1, 0.45, E.outCubic);
      css(b, { opacity: k, transform: `scaleX(${k.toFixed(4)})` });
    });

    const ck = p(t, SHOW + 0.5, 0.5, E.outCubic);
    text(credits, String(countTo(42, 38, ck)));
    css(minus, { opacity: inOut(t, SHOW + 0.5, SHOW + 1.8, 0.2, 0.5), transform: `translate3d(0, ${(-p(t, SHOW + 0.5, 1.3) * 16).toFixed(1)}px, 0)` });
    cursor(t);
  });
})();

// ══════════════════════════════════════════════════════════════════════════
// 06 · КОНВЕРТОР
// ══════════════════════════════════════════════════════════════════════════
const QB_SRC = [
  "local QBCore = exports['qb-core']:GetCoreObject()",
  '',
  "RegisterNetEvent('heist:server:payout', function()",
  '    local src = source',
  '    local Player = QBCore.Functions.GetPlayer(src)',
  '    if not Player then return end',
  '',
  "    local drill = Player.Functions.GetItemByName('drill')",
  '    if not drill then return end',
  "    if Player.PlayerData.job.name == 'police' then return end",
  '',
  "    Player.Functions.AddMoney('cash', Config.Payout)",
  'end)',
];
const ESX_SRC = [
  "local ESX = exports['es_extended']:getSharedObject()",
  '',
  "RegisterNetEvent('heist:server:payout', function()",
  '    local src = source',
  '    local xPlayer = ESX.GetPlayerFromId(src)',
  '    if not xPlayer then return end',
  '',
  "    local drill = xPlayer.getInventoryItem('drill')",
  '    if not drill or drill.count < 1 then return end',
  "    if xPlayer.job.name == 'police' then return end",
  '',
  '    xPlayer.addMoney(Config.Payout)',
  'end)',
];

(function convert() {
  const S = $('#s-conv'), copy = $('#s-conv .copy'), bar = $('#cv-bar'), btn = $('#cv-btn');
  const L = $('#cv-l'), R = $('#cv-r'), links = $('#cv-links'), chips = $$('#cv-chips .chip');
  const panes = $$('#s-conv .pane');
  const changed = QB_SRC.map((l, i) => l !== ESX_SRC[i]);
  const mkLine = (s, i, side) => `<div class="ln"><div class="mk" ${changed[i] ? '' : 'style="display:none"'}></div><span class="t">${revealHTML(luaTokens(s), s.length, false, false)}</span></div>`;
  L.innerHTML = QB_SRC.map((s, i) => mkLine(s, i, 'l')).join('');
  R.innerHTML = ESX_SRC.map((s, i) => mkLine('', i, 'r')).join('');
  const lLines = $$('.ln', L), rLines = $$('.ln', R);
  const Y = i => 50 + 14 + i * 31 + 15.5;
  links.innerHTML = '<defs><linearGradient id="lg1" gradientUnits="userSpaceOnUse" x1="0" y1="0" x2="150" y2="0"><stop offset="0" stop-color="#fb923c"/><stop offset="1" stop-color="#4ade80"/></linearGradient></defs>' +
    QB_SRC.map((_, i) => changed[i] ? `<path d="M0 ${Y(i)} C 60 ${Y(i)}, 90 ${Y(i)}, 150 ${Y(i)}" stroke="url(#lg1)" stroke-width="2" fill="none" stroke-dasharray="150" /><circle r="5" fill="#fff" cy="${Y(i)}"/>` : '').join('');
  const paths = $$('path', links), dots = $$('circle', links);
  const cvIdx = QB_SRC.map((_, i) => i).filter(i => changed[i]);

  const CLICK = 56.3, START = 56.65, STEP = 0.27;
  const at = i => START + i * STEP;
  const cursor = Cursor(S, [[55.6, 1500, 520], [CLICK - 0.02, rel(btn, $('#stage')).cx + 30, rel(btn, $('#stage')).cy], [CLICK + 0.8, 1520, 250]], [CLICK]);
  cvIdx.forEach(i => cue(at(i) + 0.2, 'tick', { v: 0.7 }));
  cue(54.55, 'pop');
  chips.forEach((_, i) => cue(60.4 + i * 0.14, 'pop', { v: 0.6 }));
  cue(at(12) + 0.4, 'success');

  scene('s-conv', 53.75, 64.25, t => {
    sceneFade(S, t, 53.75, 64.25);
    copyIn(copy, t, 54.0, 64.25);
    rise(bar, p(t, 54.35, 0.7, E.outQuint), { y: 26, blur: 6 });
    const bp = t >= CLICK - 0.05 && t < CLICK + 0.14 ? 0.95 : 1;
    const busy = t >= CLICK && t < at(12) + 0.4;
    html(btn, busy ? 'Converting… <span class="c">8 files</span>' : t >= at(12) + 0.4 ? '✓ Converted to ESX' : 'Convert to ESX <span class="c">· 4 credits</span>');
    css(btn, { transform: `scale(${bp})`, background: t >= at(12) + 0.4 ? 'linear-gradient(135deg,#16a34a,#15803d)' : '' });
    panes.forEach((el, i) => {
      const k = p(t, 54.7 + i * 0.18, 0.8, E.outQuint);
      css(el, { opacity: k, transform: `perspective(2000px) translate3d(0, ${((1 - k) * 60).toFixed(1)}px, 0) rotateY(${((i ? -1 : 1) * (1 - k) * 12).toFixed(2)}deg)` });
    });
    QB_SRC.forEach((_, i) => {
      const s = at(i);
      const mkL = lLines[i].firstChild, mkR = rLines[i].firstChild, tR = rLines[i].lastChild;
      if (changed[i]) {
        const k = p(t, s, 0.3, E.outCubic);
        css(mkL, { transform: `scaleX(${k.toFixed(4)})`, opacity: k });
        const m = p(t, s + 0.25, 0.6, E.linear);
        const str = t < s + 0.25 ? '' : m >= 1 ? ESX_SRC[i] : scramble(QB_SRC[i], ESX_SRC[i], m, i);
        html(tR, m >= 1 ? revealHTML(luaTokens(str), str.length, false, false) : `<span style="color:#fdba74">${esc(str)}</span>`);
        css(mkR, { transform: `scaleX(${p(t, s + 0.25, 0.35).toFixed(4)})`, opacity: p(t, s + 0.25, 0.35) });
        const j = cvIdx.indexOf(i), d = p(t, s + 0.05, 0.3, E.inOutCubic);
        css(paths[j], { strokeDashoffset: (150 * (1 - d)).toFixed(1), opacity: 1 - p(t, 61.5, 1) * 0.6 });
        css(dots[j], { transform: `translate(${(d * 150).toFixed(1)}px, 0)`, opacity: d > 0 && d < 1 ? 1 : 0 });
      } else {
        const k = p(t, s + 0.15, 0.4);
        html(tR, revealHTML(luaTokens(ESX_SRC[i]), ESX_SRC[i].length, false, false));
        css(tR, { opacity: k });
      }
    });
    chips.forEach((el, i) => rise(el, p(t, 60.4 + i * 0.14, 0.6, E.outBackSoft), { y: 18, blur: 4, scale: 0.1 }));
    cursor(t);
  });
})();

// ══════════════════════════════════════════════════════════════════════════
// 07 · ДЕПЛОЙ
// ══════════════════════════════════════════════════════════════════════════
(function deploy() {
  const S = $('#s-dep'), copy = $('#s-dep .copy'), web = $('#dw'), term = $('#dt'), body = $('#dt-body');
  const pairBtn = $('#dp-pairbtn'), codeCard = $('#dp-code'), srv = $('#dp-srv'), gen = $('#dp-gen'), dbtn = $('#dp-deploy');
  const st = $('#dp-st'), s0 = $('#dp-s0'), s1 = $('#dp-s1'), s2 = $('#dp-s2'), note = $('#dp-note');
  const PAIR_CLICK = 65.25, DEPLOY_CLICK = 68.95, INSTALL = 69.9, STAGED = 71.1;
  const pairT = Typer('rpforge_pair K7Q-4MX', 66.05, 20, 31);
  const ensT = Typer('ensure drug-lab', 72.75, 18, 41);
  const LINES = [
    [64.55, 'm', '> ensure rpforge_deploy'],
    [64.7, '', '[rpforge_deploy] started. server_id=a41f9c02 poll=10s paired=false'],
    [64.8, 'y', '[rpforge_deploy] not paired yet. Run `rpforge_pair <code>` in the console (code from the RP Forge web UI).'],
    [pairT.start - 0.01, 'type1', ''],
    [67.45, 'g', '[rpforge_deploy] paired successfully. Deploy token cached.'],
    [70.05, '', '[rpforge_deploy] checking for pending deployments...'],
    [70.65, '', '[rpforge_deploy] deployment 12: wrote 8 file(s) to resources/rpforge_deploy/deployed/drug-lab [fxmanifest.lua, config.lua, client.lua, server.lua, html/index.html, html/style.css, html/app.js, README.md]'],
    [STAGED, 'y', '[rpforge_deploy] deployment 12: Files staged at resources/rpforge_deploy/deployed/drug-lab — move that folder to resources/drug-lab/ and run `ensure drug-lab` (or restart the server) to go live.'],
    [72.3, 'm', '# moved deployed/drug-lab → resources/drug-lab'],
    [ensT.start - 0.01, 'type2', ''],
    [74.0, 'g', 'Started resource drug-lab'],
  ];
  LINES.forEach(([s, c]) => { if (!c.startsWith('type')) cue(s, 'tick', { v: 0.35 }); });
  cue(67.45, 'success', { v: 0.6 });
  cue(STAGED, 'pop');
  cue(74.0, 'success');
  const cursor = Cursor(web, [[64.9, 700, 560], [PAIR_CLICK - 0.02, rel(pairBtn, web).cx, rel(pairBtn, web).cy],
    [66.2, 330, 540], [68.3, 420, 560], [DEPLOY_CLICK - 0.02, rel(dbtn, web).cx, rel(dbtn, web).cy], [DEPLOY_CLICK + 0.9, 560, 600]],
    [PAIR_CLICK, DEPLOY_CLICK]);

  scene('s-dep', 63.75, 76.25, t => {
    sceneFade(S, t, 63.75, 76.25);
    copyIn(copy, t, 64.0, 76.25);
    const a = p(t, 64.25, 0.9, E.outQuint), b = p(t, 64.4, 0.9, E.outQuint);
    css(web, { opacity: a, transform: `perspective(2600px) translate3d(${((1 - a) * -90).toFixed(1)}px, 0, 0) rotateY(${lerp(14, 5, a).toFixed(2)}deg)` });
    css(term, { opacity: b, transform: `perspective(2600px) translate3d(${((1 - b) * 90).toFixed(1)}px, 0, 0) rotateY(${lerp(-14, -5, b).toFixed(2)}deg)` });

    css(pairBtn, { transform: `scale(${t >= PAIR_CLICK - 0.05 && t < PAIR_CLICK + 0.14 ? 0.95 : 1})` });
    const ck = p(t, PAIR_CLICK + 0.15, 0.5, E.outBackSoft) * (1 - p(t, 67.7, 0.35, E.inCubic));
    css(codeCard, { opacity: ck, transform: `scale(${lerp(0.94, 1, ck).toFixed(4)})` });
    const sk = p(t, 67.9, 0.55, E.outQuint);
    css(srv, { opacity: sk, transform: `translate3d(0, ${((1 - sk) * 20).toFixed(1)}px, 0)` });
    rise(gen, p(t, 64.8, 0.7, E.outQuint), { y: 20, blur: 4 });
    css(dbtn, { transform: `scale(${t >= DEPLOY_CLICK - 0.05 && t < DEPLOY_CLICK + 0.14 ? 0.95 : 1})`,
                boxShadow: t > 68.5 && t < DEPLOY_CLICK + 0.4 ? '0 0 0 4px rgba(249,115,22,0.25), 0 8px 34px rgba(249,115,22,0.6)' : '' });
    css(st, { opacity: p(t, DEPLOY_CLICK + 0.1, 0.3) });
    css(s0, { opacity: 1 - p(t, INSTALL, 0.25) });
    css(s1, { opacity: p(t, INSTALL, 0.25) * (1 - p(t, STAGED, 0.25)) });
    rise(note, p(t, STAGED + 0.3, 0.6, E.outQuint), { y: 10, blur: 3 });
    css(s2, { opacity: p(t, STAGED, 0.25), boxShadow: `0 0 ${(30 * inOut(t, STAGED, STAGED + 1.6, 0.2, 1.2)).toFixed(1)}px rgba(249,115,22,0.5)` });

    let out = '';
    for (const [s, c, str] of LINES) {
      if (t < s) break;
      if (c === 'type1' || c === 'type2') {
        const ty = c === 'type1' ? pairT : ensT, n = ty.count(t);
        const cur = n < ty.str.length || (c === 'type2' ? t < 74.0 : t < 67.45);
        out += `<div class="l"><span class="p">&gt; </span><span class="c">${esc(ty.str.slice(0, n))}</span>${cur ? blink(t + 0.2) : ''}</div>`;
      } else {
        const k = p(t, s, 0.2);
        out += `<div class="l ${c}" style="opacity:${k.toFixed(3)}">${esc(str)}</div>`;
      }
    }
    html(body, out);
    cursor(t);
  });
})();

// ══════════════════════════════════════════════════════════════════════════
// 08 · ИСТОРИЯ
// ══════════════════════════════════════════════════════════════════════════
(function history() {
  const S = $('#s-hist'), win = $('#hw'), copy = $('#s-hist .copy'), rows = $$('#hw .hrow'), zip = $('#hw-zip'), tree = $('#hw-tree'), dl = $('#hw-dl');
  const TREE = [
    ['<span class="dir">drug-lab/</span>'], ['├─ fxmanifest.lua'], ['├─ config.lua'], ['├─ client.lua'], ['├─ server.lua'],
    ['├─ <span class="dir">html/</span>'], ['│  ├─ index.html'], ['│  ├─ style.css'], ['│  └─ app.js'],
    ['└─ README.md<span class="new">written for you</span>'],
  ];
  tree.innerHTML = TREE.map(([s]) => `<div>${s}</div>`).join('');
  const tl = Array.from(tree.children);
  const CLICK = 77.55;
  const cursor = Cursor(win, [[76.6, 900, 700], [CLICK - 0.02, rel(dl, win).cx, rel(dl, win).cy], [CLICK + 1.0, 1000, 640]], [CLICK]);
  cue(CLICK + 0.15, 'pop');
  cue(CLICK + 0.95, 'success', { v: 0.5 });
  scene('s-hist', 75.75, 81.25, t => {
    sceneFade(S, t, 75.75, 81.25);
    winCam(win, t, 75.75, { ry0: -8, ry1: -4, dur: 5.5 });
    copyIn(copy, t, 76.0, 81.25);
    rows.forEach((el, i) => rise(el, p(t, 76.3 + i * 0.08, 0.6, E.outQuint), { y: 20, blur: 4 }));
    css(dl, { transform: `scale(${t >= CLICK - 0.05 && t < CLICK + 0.14 ? 0.95 : 1})` });
    const z = p(t, CLICK + 0.1, 0.5, E.outBackSoft);
    css(zip, { opacity: clamp(z * 1.5), transform: `translate3d(0, ${((1 - z) * -16).toFixed(1)}px, 0) scale(${lerp(0.9, 1, z).toFixed(4)})` });
    tl.forEach((el, i) => rise(el, p(t, CLICK + 0.25 + i * 0.065, 0.35, E.outCubic), { y: 8, blur: 2 }));
    cursor(t);
  });
})();

// ══════════════════════════════════════════════════════════════════════════
// 09 · EN / BG
// ══════════════════════════════════════════════════════════════════════════
(function language() {
  const S = $('#s-lang'), copy = $('#s-lang .copy'), toggle = $('#lg-toggle'), knob = $('#lg-knob'), en = $('#lg-en'), bgL = $('#lg-bg');
  const title = $('#lg-title'), input = $('#lg-input'), send = $('#lg-send'), arrow = $('#lg-arrow'), code = $('#lg-code');
  const box = $('#s-lang .lang-in'), outBox = $('#s-lang .lang-out');
  const BG = 'Лаборатория за дрога с 3 станции и полицейски сигнал, QBCore.';
  const OUT = `-- Drug lab with 3 stations and a police alert
Config = {}

Config.PoliceAlert = true
Config.PoliceJob   = 'police'

Config.Stations = {
    vector3(1391.9, 3605.6, 38.9),
    vector3(2433.4, 4968.9, 42.3),
    vector3(-1100.2, 4893.5, 216.1),
}`;
  const tok = luaTokens(OUT);
  const FLIP = 81.7;
  const typer = Typer(BG, 82.05, 55, 51);
  const SEND = typer.end + 0.25;
  const outS = Stream(OUT, SEND + 0.4, 1.1, 61);
  cue(FLIP, 'click');
  cue(SEND, 'click');
  cue(outS.end, 'success', { v: 0.5 });
  scene('s-lang', 80.75, 86.25, t => {
    sceneFade(S, t, 80.75, 86.25);
    copyIn(copy, t, 81.0, 86.25);
    rise(toggle, p(t, 81.25, 0.6, E.outQuint), { y: 16, blur: 4 });
    const f = p(t, FLIP, 0.35, E.inOutCubic);
    css(knob, { transform: `translate3d(${(f * 76).toFixed(1)}px, 0, 0)` });
    css(en, { color: f < 0.5 ? '#fff' : '#71717a' });
    css(bgL, { color: f >= 0.5 ? '#fff' : '#71717a' });
    rise(box, p(t, 81.4, 0.7, E.outQuint), { y: 30, blur: 6 });
    const sw = t >= FLIP + 0.15;
    text(title, sw ? 'Какво ще създаваме?' : 'What are we building?');
    const fk = sw ? p(t, FLIP + 0.15, 0.35, E.outCubic) : 1 - p(t, FLIP, 0.15, E.inCubic);
    css(title, { opacity: fk, transform: `translate3d(0, ${((1 - fk) * (sw ? 18 : -18)).toFixed(1)}px, 0)` });
    if (t < typer.start) html(input, `<span class="ph">${sw ? 'Опиши скрипта си или поискай промяна…' : 'Describe your script or ask for a change…'}</span>`);
    else { const n = typer.count(t); html(input, esc(BG.slice(0, n)) + (t < SEND ? '<i class="caret"></i>' : '')); }
    text(send, sw ? '✦ Изпрати' : '✦ Send');
    css(send, { transform: `scale(${t >= SEND - 0.05 && t < SEND + 0.12 ? 0.94 : 1})` });
    const ar = p(t, SEND + 0.1, 0.5, E.outBack);
    css(arrow, { opacity: clamp(ar), transform: `translate3d(${((1 - ar) * -30 + Math.sin(t * 5) * 3 * ar).toFixed(1)}px, 0, 0)` });
    rise(outBox, p(t, SEND + 0.05, 0.6, E.outQuint), { y: 30, blur: 6 });
    html(code, revealHTML(tok, outS.count(t), false, t < outS.end && t > outS.start));
  });
})();

// ══════════════════════════════════════════════════════════════════════════
// 10 · ЦЕНИ
// ══════════════════════════════════════════════════════════════════════════
(function pricing() {
  const S = $('#s-price'), copy = $('#s-price .copy'), packs = $$('#s-price .pack'), perks = $$('#s-price .perks .chip');
  const CR = [10, 50, 150], PR = [4.99, 19.99, 54.99];
  packs.forEach((_, i) => cue(86.4 + i * 0.15, 'pop'));
  perks.forEach((_, i) => cue(88.3 + i * 0.12, 'tick'));
  scene('s-price', 85.75, 94.25, t => {
    sceneFade(S, t, 85.75, 94.25);
    copyIn(copy, t, 86.0, 94.25);
    packs.forEach((el, i) => {
      const k = p(t, 86.35 + i * 0.15, 0.9, E.outQuint);
      const lift = i === 1 ? p(t, 87.6, 0.7, E.outBackSoft) * 18 : 0;
      css(el, { opacity: k, transform: `translate3d(0, ${((1 - k) * 110 - lift + Math.sin(t * 1.2 + i * 2) * 4).toFixed(1)}px, 0) scale(${lerp(0.94, 1, k).toFixed(4)})`, filter: k >= 1 ? 'none' : `blur(${((1 - k) * 8).toFixed(2)}px)` });
      const c = p(t, 86.5 + i * 0.15, 1.0, E.outCubic);
      el.querySelector('.cr').firstChild.nodeValue = String(countTo(0, CR[i], c));
      text(el.querySelector('.pr'), '€' + (PR[i] * c).toFixed(2));
    });
    const glow = 0.5 + 0.5 * Math.sin(t * 2.6);
    css(packs[1], { boxShadow: `0 50px 110px -40px rgba(0,0,0,0.9), 0 0 ${(70 + glow * 50).toFixed(0)}px -16px rgba(249,115,22,${(0.3 + glow * 0.25).toFixed(3)})` });
    perks.forEach((el, i) => rise(el, p(t, 88.3 + i * 0.12, 0.6, E.outBackSoft), { y: 16, blur: 4, scale: 0.1 }));
  });
})();

// ══════════════════════════════════════════════════════════════════════════
// 11 · ФИНАЛ
// ══════════════════════════════════════════════════════════════════════════
(function outro() {
  const S = $('#s-out'), mark = $('#out-mark'), head = $('#out-h'), url = $('#out-url'), sub = $('#out-sub');
  const STRIKE = 94.3;
  cue(93.6, 'riser', { d: STRIKE - 93.6 });
  cue(STRIKE, 'impact');
  cue(95.4, 'pop');
  burst(STRIKE, 960, 225, 180, { seed: 13, power: 0.85 });
  scene('s-out', 93.75, DURATION, t => {
    sceneFade(S, t, 93.75, DURATION + 1, { fin: 0.3 });
    const k = p(t, STRIKE, 0.5, E.outExpo), cool = p(t, STRIKE, 1.5, E.outCubic);
    css(mark, {
      opacity: t < STRIKE ? 0 : 1,
      transform: `translate3d(0, ${(Math.sin((t - STRIKE) * 1.4) * 4).toFixed(2)}px, 0) scale(${lerp(1.3, 1, k).toFixed(4)})`,
      filter: `brightness(${lerp(3.2, 1, cool).toFixed(3)}) saturate(${lerp(0.4, 1, cool).toFixed(3)}) drop-shadow(0 0 ${lerp(60, 22, cool).toFixed(1)}px rgba(249,115,22,${lerp(0.9, 0.45, cool).toFixed(3)}))`,
    });
    rise(head, p(t, 94.7, 0.9, E.outQuint), { y: 40, blur: 12 });
    const u = p(t, 95.4, 0.7, E.outBack);
    const pulse = 0.5 + 0.5 * Math.sin((t - 95.4) * 3);
    css(url, { opacity: clamp(u * 1.4), transform: `translateX(-50%) scale(${lerp(0.8, 1, u).toFixed(4)})` });
    css(url.firstChild, { boxShadow: `0 10px 50px rgba(249,115,22,${(0.3 + pulse * 0.3).toFixed(3)}), 0 0 0 ${(pulse * 8).toFixed(1)}px rgba(249,115,22,${(0.12 * (1 - pulse)).toFixed(3)})` });
    rise(sub, p(t, 95.9, 0.8, E.outQuint), { y: 16, blur: 6 });
  });
})();

}

// ══════════════════════════════════════════════════════════════════════════
// готовност: всички шрифтове и картинки заредени → сценарий → първи кадър
// ══════════════════════════════════════════════════════════════════════════
Promise.all([...document.fonts].map(f => f.load().catch(() => {})))
  .then(() => document.fonts.ready)
  .then(() => Promise.all($$('img').map(i => i.decode().catch(() => {}))))
  .then(() => {
    buildFilm();
    CUES.sort((a, b) => a.t - b.t);
    seek(0);
    FILM.ready = true;
  });
