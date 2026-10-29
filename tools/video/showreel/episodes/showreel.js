/**
 * Episode 1, the showreel. Every cut and every slam is keyed to a word of the
 * voice-over: data/showreel/vo.js (from audio.py) carries the real word timings; without it the
 * estimates in FALLBACK stand in, so the piece can be previewed before any
 * audio exists.
 *
 *   OPEN      "Running a FiveM server?"         city, narrator, kinetic type
 *   COMPOSE   "Describe the script you need."   the prompt is typed and sent
 *   CODE      "RPForge writes it for …"         server.lua streams; framework badges
 *   CHECK     "checks it,"                      scan beam, VALIDATED
 *   RESOURCE  "… a ready resource."             files → folder → server
 *   CONVERT   "Convert frameworks in one click." ESX lines decode into QBCore
 *   CREDITS   "No subscription needed, just credits."
 *   END       "RPForge."                        the token flips into the logo
 */
const Shots = (() => {
  // ---------------------------------------------------------------- timing
  const FALLBACK = fallbackWords([
    ['Running', .28, .62], ['a', .62, .7], ['FiveM', .7, 1.12], ['server?', 1.12, 1.55],
    ['Describe', 1.85, 2.3], ['the', 2.3, 2.4], ['script', 2.4, 2.72], ['you', 2.72, 2.84], ['need.', 2.84, 3.12],
    ['RPForge', 3.4, 3.95], ['writes', 3.95, 4.22], ['it', 4.22, 4.3], ['for', 4.3, 4.42], ['QBCore,', 4.45, 5.0],
    ['ESX,', 5.1, 5.6], ['Qbox,', 5.7, 6.1], ['or', 6.15, 6.25], ['Standalone,', 6.25, 6.95],
    ['checks', 7.15, 7.5], ['it,', 7.5, 7.65], ['and', 7.85, 7.95], ['gives', 7.95, 8.2], ['you', 8.2, 8.3], ['a', 8.3, 8.36],
    ['ready', 8.36, 8.66], ['resource.', 8.66, 9.3], ['Convert', 9.65, 10.05], ['frameworks', 10.05, 10.6], ['in', 10.6, 10.7],
    ['one', 10.7, 10.95], ['click.', 10.95, 11.35], ['No', 11.75, 11.92], ['subscription', 11.92, 12.55], ['needed,', 12.55, 12.95],
    ['just', 13.1, 13.32], ['credits.', 13.32, 13.8], ['RPForge.', 14.05, 14.6],
  ]);

  const CUES = [['running', /^running/], ['fivem', /^five/], ['server', /^server/], ['describe', /^describe/], ['script', /^script/],
    ['need', /^need/], ['rpforge', /^r/], ['writes', /^writes/], ['qbcore', /^q/], ['esx', /^e/], ['qbox', /^q/], ['standalone', /^standalone/],
    ['checks', /^checks/], ['gives', /^gives/], ['ready', /^ready/], ['resource', /^resource/], ['convert', /^convert/],
    ['frameworks', /^frameworks/], ['one', /^one/], ['click', /^click/], ['no', /^no$/], ['subscription', /^subscription/],
    ['needed', /^needed/], ['just', /^just/], ['credits', /^credits/], ['rpforge2', /^r/]];

  const VOD = window.VO || null;
  const Q = cueTimes(VOD ? VOD.words : FALLBACK, CUES);
  const speech = makeSpeech(VOD, FALLBACK);

  // Shot boundaries. A cut sits just before its word, but never before the
  // previous shot has landed: a quick take must not swallow "SERVER?" or the
  // decode, so those cuts wait for their shot's minimum.
  const T = {
    compose: Math.max(Q.describe - .24, Q.server + .3), code: Q.rpforge - .14, check: Q.checks - .1, res: Q.gives - .06,
    conv: Q.convert - .2, cred: Math.max(Q.no - .2, Q.click + .62), end: Q.rpforge2 - .3,
  };

  // The RESOURCE sequence (files → folder → server) is 1.5 s long at its own
  // pace; a quicker read leaves it less, so it runs faster rather than being cut.
  const RK = clamp((T.conv - .22 - T.res) / 1.5, .7, 1);
  const RS = x => T.res + x * RK;

  // ---------------------------------------------------------------- assets
  let MARK, PARTS = [];
  function init({ mark }) {
    MARK = mark; PARTS = splitLogo(mark);
    CODE_TOK = CODE.map(l => tokenize(l)); CODE_LEN = codeLength(CODE);
  }

  // ---------------------------------------------------------------- code
  const CODE = [
    "local QBCore = exports['qb-core']:GetCoreObject()",
    '',
    "RegisterNetEvent('mechanic:server:repairDone', function(netId)",
    '    local src = source',
    '    local Player = QBCore.Functions.GetPlayer(src)',
    "    if not Player or Player.PlayerData.job.name ~= 'mechanic' then return end",
    '',
    '    local vehicle = NetworkGetEntityFromNetworkId(netId)',
    '    local ped = GetPlayerPed(src)',
    '    if #(GetEntityCoords(ped) - GetEntityCoords(vehicle)) > 6.0 then return end',
    '',
    "    Player.Functions.AddMoney('bank', Config.RepairPay, 'mechanic-repair')",
    "    TriggerClientEvent('QBCore:Notify', src, 'Repair paid', 'success')",
    'end)',
  ];
  const ESX_LINES = [
    'local xPlayer = ESX.GetPlayerFromId(src)',
    "if xPlayer.job.name ~= 'mechanic' then return end",
    "xPlayer.addAccountMoney('bank', Config.RepairPay)",
  ];
  const QB_LINES = [
    'local Player = QBCore.Functions.GetPlayer(src)',
    "if Player.PlayerData.job.name ~= 'mechanic' then return end",
    "Player.Functions.AddMoney('bank', Config.RepairPay)",
  ];
  let CODE_TOK, CODE_LEN;

  const IM = makeImpacts();

  // ---------------------------------------------------------------- shots
  const COLS = { qbcore: '#34d399', esx: '#60a5fa', qbox: '#fbbf24', standalone: '#a78bfa' };
  const FW = [
    { k: 'qbcore', name: 'QBCore', api: "exports['qb-core']:GetCoreObject()" },
    { k: 'esx', name: 'ESX', api: "exports['es_extended']:getSharedObject()" },
    { k: 'qbox', name: 'Qbox', api: 'exports.qbx_core:GetPlayer(source)' },
    { k: 'standalone', name: 'Standalone', api: '-- no framework required' },
  ];
  const PROMPT = 'Mechanic job with a tow truck, repair menu and payouts';

  // OPEN — the city, the narrator, "RUNNING A / FIVEM / SERVER?"
  function shotOpen(c, t, sp) {
    const out = whip(t, T.compose);
    if (out >= 1) return;
    c.save(); c.translate(-1700 * out, 0);
    // Narrator rises in.
    const up = tw(t, .05, .75, E.outExpo);
    const b = fbm(t * .7, 3);
    Character.draw(c, { x: 600, y: 560 + (1 - up) * 520 + b * 4, scale: .84, time: t, ...sp, smile: .5,
      blink: blinkAt(t), turn: .25 + .1 * fbm(t * .4, 8), tilt: -.03 + .02 * b, look: [.6, -.1],
      rim: flicker(t, .2, .55), ledGlow: flicker(t, .35, .6), brow: tw(t, Q.server - .05, Q.server + .1) * (1 - tw(t, Q.server + .4, Q.server + .7)), bodyDx: b * 3 });
    // Kinetic type, on a soft scrim so the signs behind never cut through it.
    const X = 1060;
    { const g = c.createRadialGradient(1400, 560, 60, 1400, 560, 720);
      g.addColorStop(0, `rgba(5,5,10,${.78 * tw(t, .1, .6)})`); g.addColorStop(1, 'rgba(5,5,10,0)');
      c.fillStyle = g; c.fillRect(600, 0, W, H); }
    riseText(c, 'RUNNING A', X + 6, 395, t, Q.running - .04, { f: font(800, 46), track: 14, fill: 'rgba(240,240,245,.86)' });
    if (t > Q.fivem - .05) {
      const p = prog(t, Q.fivem - .05, Q.fivem + .45);
      const s = lerp(1.35, 1, E.spring(p, 9, 6));
      c.save(); c.translate(X, 600); c.scale(s, s);
      c.font = font(900, 236); c.letterSpacing = '-6px';
      const g = c.createLinearGradient(0, -200, 700, 0); g.addColorStop(0, '#ffb066'); g.addColorStop(.45, '#f97316'); g.addColorStop(1, '#ef4444');
      c.globalAlpha = clamp(p * 6); c.fillStyle = g; c.fillText('FIVEM', 0, 0); c.restore();
    }
    if (t > Q.server - .05) {
      const p = tw(t, Q.server - .05, Q.server + .38, E.outExpo);
      c.save(); c.font = font(900, 150); c.letterSpacing = '-3px';
      const wdt = c.measureText('SERVER?').width;
      c.beginPath(); c.rect(X - 10, 620, (wdt + 40) * p, 200); c.clip();
      c.fillStyle = '#e6e6ee'; c.fillText('SERVER?', X + 4, 770);
      c.restore();
      // Hot leading edge of the wipe.
      if (p < 1) { c.save(); c.globalCompositeOperation = 'lighter'; c.fillStyle = `rgba(255,190,130,${1 - p})`; c.fillRect(X - 10 + (wdt + 40) * p - 4, 640, 6, 150); c.restore(); }
    }
    // Underline draws on.
    const ul = tw(t, Q.server + .1, Q.server + .6, E.outQuint);
    c.fillStyle = '#f97316'; c.fillRect(X + 8, 815, 560 * ul, 6);
    c.restore();
  }
  // COMPOSE — "Describe the script you need."
  function shotCompose(c, t) {
    const inP = whip(t, T.compose);
    const zoom = tw(t, T.code - .3, T.code + .02, E.inExpo);
    if (inP <= 0 || zoom >= 1) return;
    const PX = 340, PY = 470, PW = 1240, PH = 236;
    const btn = [PX + PW - 70, PY + PH - 62];
    c.save();
    c.translate(1700 * (1 - inP), 0);
    // Zoom-through into the send button.
    if (zoom > 0) { const s = 1 + 60 * zoom ** 2; c.translate(btn[0], btn[1]); c.scale(s, s); c.translate(-btn[0], -btn[1]); }
    // Heading, word by word on the voice.
    const words = [['Describe', Q.describe], ['the', Q.describe + .22], ['script', Q.script], ['you', Q.script + .2], ['need.', Q.need]];
    c.save(); c.font = font(800, 68); c.letterSpacing = '-1px';
    let hx = PX;
    for (const [w, ws] of words) {
      const p = tw(t, ws - .06, ws + .3, E.outExpo);
      c.globalAlpha = p; c.fillStyle = w === 'script' ? '#ff8a3d' : '#f4f4f8';
      c.fillText(w, hx, 400 + (1 - p) * 30); hx += c.measureText(w + ' ').width;
    }
    c.restore();
    panel(c, PX, PY, PW, PH, { r: 26, glow: .25 + .25 * Math.sin(t * 6) * tw(t, Q.describe, Q.describe + .2) * (1 - tw(t, Q.need, Q.need + .2)) });
    // Typed prompt.
    const n = typed(t), t0 = Q.describe + .12, t1 = Q.need + .1;
    c.save(); c.font = font(500, 40, 'ui');
    if (n === 0) { c.fillStyle = 'rgba(240,240,245,.32)'; c.fillText('Describe your script…', PX + 44, PY + 82); }
    const sofar = PROMPT.slice(0, n);
    c.fillStyle = '#f4f4f8'; c.fillText(sofar, PX + 44, PY + 82);
    const cx = PX + 44 + c.measureText(sofar).width + 4;
    if ((t * 2.2) % 1 < .6 || (t > t0 && t < t1)) { c.fillStyle = '#ff8a3d'; c.fillRect(cx, PY + 48, 3.5, 46); }
    c.restore();
    // Controls row: framework, model, plan — the real composer's.
    let x = PX + 36; const y = PY + PH - 84;
    x += chip(c, x, y, 'QBCore', { col: COLS.qbcore }) + 14;
    x += chip(c, x, y, 'RPForge 2.0', { col: '#f97316' }) + 14;
    chip(c, x, y, 'Generate', { col: '#a1a1aa', dot: false });
    // Send button + the click.
    const clickT = T.code - .42;
    const press = tw(t, clickT - .05, clickT, E.outCubic) * (1 - tw(t, clickT + .02, clickT + .2));
    sendButton(c, btn[0], btn[1], 38, press);
    ring(c, t, clickT, btn[0], btn[1], { r0: 40, r1: 190, dur: .45 });
    sparks(c, t, clickT, btn[0], btn[1], { n: 46, sp: 1100, spread: Math.PI * 2, life: .55, g: 900, seed: 4 });
    // Pointer glides in and clicks.
    const mv = tw(t, Q.need - .05, clickT - .06, E.inOutCubic);
    cursor(c, lerp(1820, btn[0] + 6, mv), lerp(1080, btn[1] + 8, mv), press, tw(t, Q.need - .1, Q.need + .05));
    c.restore();
  }

  function typed(t) { const t0 = Q.describe + .12, t1 = Q.need + .1;
    return Math.floor(PROMPT.length * clamp(E.inOutCubic(prog(t, t0, t1)) * .4 + prog(t, t0, t1) * .6)); }

  // CODE + CHECK — the code streams; badges; then the scan and VALIDATED.
  const CP = { x: 150, y: 150, w: 1010, h: 780 };
  function codePanelState(t) {
    const inP = tw(t, T.code - .06, T.code + .5, E.outExpo);
    // RESOURCE: the panel collapses into the server.lua card.
    const col = tw(t, T.res, T.res + .34, E.inOutQuint);
    return { inP, col };
  }
  function shotCode(c, t) {
    const { inP, col } = codePanelState(t);
    if (inP <= 0 || t > T.res + .36) return;
    const scale = lerp(1.5, 1, inP);
    c.save();
    // Collapse target: the server.lua card in the RESOURCE row.
    const tgt = cardSlot(3);
    const cx = lerp(CP.x + CP.w / 2, tgt.x + tgt.w / 2, col), cy = lerp(CP.y + CP.h / 2, tgt.y + tgt.h / 2, col);
    const sx = lerp(1, tgt.w / CP.w, col), sy = sx;   // uniform: squashed code looks broken
    c.translate(cx, cy); c.scale(scale * sx, scale * sy); c.translate(-CP.w / 2 - CP.x, -CP.h / 2 - CP.y);
    c.globalAlpha = clamp(inP * 1.5) * (1 - clamp((col - .45) / .4));
    panel(c, CP.x, CP.y, CP.w, CP.h, { r: 24, edge: 1 });
    // Tabs.
    const tabs = ['fxmanifest.lua', 'config.lua', 'client.lua', 'server.lua', 'README.md'];
    let tx = CP.x + 22;
    c.save(); c.font = font(500, 19, 'mono');
    tabs.forEach((name, i) => {
      const p = tw(t, T.code + .15 + i * .09, T.code + .45 + i * .09, E.outBack);
      const w = c.measureText(name).width + 40;
      if (p > 0) {
        c.save(); c.globalAlpha *= clamp(p); c.translate(0, (1 - p) * -14);
        rrect(c, tx, CP.y + 16, w, 40, 10); c.fillStyle = i === 3 ? 'rgba(249,115,22,.16)' : 'rgba(255,255,255,.04)'; c.fill();
        if (i === 3) { c.strokeStyle = 'rgba(249,115,22,.6)'; c.lineWidth = 1.5; c.stroke(); }
        c.fillStyle = i === 3 ? '#ffd2b0' : '#9a9aab'; c.textBaseline = 'middle'; c.fillText(name, tx + 20, CP.y + 37);
        c.restore();
      }
      tx += w + 8;
    });
    c.restore();
    c.fillStyle = 'rgba(255,255,255,.06)'; c.fillRect(CP.x, CP.y + 72, CP.w, 1.5);
    // Stream.
    const s0 = T.code + .35, s1 = T.check - .15;
    const shown = Math.floor(CODE_LEN * clamp(prog(t, s0, s1) * 1.0));
    // Scan beam (CHECK).
    const scan = prog(t, T.check + .02, T.check + .5);
    const ticks = CODE.map((_, i) => tw(t, T.check + .02 + (i / CODE.length) * .48, T.check + .1 + (i / CODE.length) * .48));
    drawCode(c, CODE_TOK, CP.x + 92, CP.y + 130, { shown: t < s1 ? shown : 1e9, now: t, ticks, size: 19.5, lh: 42 });
    if (scan > 0 && scan < 1) {
      const by = CP.y + 90 + scan * (CP.h - 110);
      c.save(); c.globalCompositeOperation = 'lighter';
      const g = c.createLinearGradient(0, by - 90, 0, by + 4); g.addColorStop(0, 'rgba(52,211,153,0)'); g.addColorStop(1, 'rgba(52,211,153,.28)');
      c.fillStyle = g; c.fillRect(CP.x + 4, by - 90, CP.w - 8, 94);
      c.fillStyle = 'rgba(160,255,210,.95)'; c.fillRect(CP.x + 4, by, CP.w - 8, 3); c.restore();
    }
    // Status line.
    const writing = t < s1, done = t > T.check + .5;
    c.save(); c.font = font(600, 19, 'ui'); c.textBaseline = 'middle'; c.textAlign = 'right';
    const lbl = writing ? 'Streaming server.lua' + '.'.repeat(1 + Math.floor(t * 6) % 3) : done ? 'All checks passed' : 'Checking…';
    const dotc = writing ? '#ff8a3d' : done ? '#34d399' : '#fbbf24';
    c.fillStyle = '#c9c9d4'; c.fillText(lbl, CP.x + CP.w - 30, CP.y + CP.h - 34);
    const lw = c.measureText(writing ? 'Streaming server.lua...' : lbl).width;
    c.fillStyle = dotc; c.globalAlpha = writing ? .5 + .5 * Math.sin(t * 14) : 1;
    c.beginPath(); c.arc(CP.x + CP.w - 46 - lw, CP.y + CP.h - 34, 6, 0, TAU); c.fill();
    c.restore();
    c.restore();
  }

  function shotBadges(c, t) {
    const out = tw(t, T.check - .08, T.check + .2, E.inCubic);
    if (t < Q.rpforge || out >= 1) return;
    const X = 1240;
    c.save(); c.translate(out * 700, 0); c.globalAlpha = 1 - out;
    riseText(c, 'WRITES IT FOR', X + 4, 262, t, Q.writes - .05, { f: font(800, 34), track: 10, fill: 'rgba(240,240,245,.8)' });
    FW.forEach((fw, i) => {
      const t0 = Q[fw.k] - .07, p = prog(t, t0, t0 + .55);
      if (p <= 0) return;
      const y = 300 + i * 152, w = 560, h = 128;
      const e = E.outExpo(p), sp = E.spring(p, 10, 6.5);
      c.save(); c.translate(X + (1 - e) * 220, y + h / 2); c.scale(lerp(.82, 1, sp), lerp(.82, 1, sp)); c.translate(0, -h / 2);
      c.globalAlpha *= clamp(p * 4);
      panel(c, 0, 0, w, h, { r: 20, edge: .3 });
      const col = COLS[fw.k];
      rrect(c, 0, 0, 10, h, 5); c.fillStyle = col; c.fill();
      // Flash on landing.
      const fl = 1 - tw(t, t0, t0 + .35);
      if (fl > 0) { c.save(); c.globalCompositeOperation = 'lighter'; rrect(c, 0, 0, w, h, 20); c.fillStyle = `rgba(${hex(col)},${.35 * fl})`; c.fill(); c.restore(); }
      text(c, fw.name, 40, 64, { f: font(900, 54), fill: '#f4f4f8', track: -1 });
      text(c, fw.api, 42, 101, { f: font(400, 20, 'mono'), fill: col, alpha: .9 });
      c.restore();
      sparks(c, t, t0 + .06, X + 8, y + h / 2, { n: 18, sp: 700, ang: Math.PI, spread: 1.6, life: .45, g: 700, seed: 10 + i, col: hex(col) });
    });
    c.restore();
  }

  function shotValidated(c, t) {
    const inT = T.check + .3;
    const out = tw(t, T.res + .02, T.res + .3, E.inCubic);
    if (t < inT - .05 || out >= 1) return;
    const X = 1470, Y = 380;
    c.save(); c.globalAlpha = 1 - out; c.translate(out * 500, 0);
    const p = prog(t, inT, inT + .5);
    const s = lerp(.6, 1, E.spring(p, 10, 6));
    c.save(); c.translate(X, Y); c.scale(s, s);
    c.fillStyle = `rgba(52,211,153,${.12 * clamp(p * 3)})`; c.beginPath(); c.arc(0, 0, 112, 0, TAU); c.fill();
    c.strokeStyle = '#34d399'; c.lineWidth = 9; c.lineCap = 'round';
    c.beginPath(); c.arc(0, 0, 112, -Math.PI / 2, -Math.PI / 2 + TAU * tw(t, inT, inT + .3, E.outCubic)); c.stroke();
    check(c, 0, 4, 120, tw(t, inT + .12, inT + .36, E.outCubic), '#7dffc4', 13);
    c.restore();
    ring(c, t, inT + .3, X, Y, { r0: 110, r1: 330, dur: .55, col: '52,211,153', w: 8 });
    riseText(c, 'VALIDATED', X, Y + 205, t, inT + .14, { f: font(900, 76), track: 4, align: 'center', fill: '#f4f4f8', stagger: .02 });
    const items = ['Lua compiles', 'Security scan', 'Manifest', 'NUI wiring'];
    items.forEach((it, i) => {
      const q = tw(t, inT + .26 + i * .05, inT + .5 + i * .05, E.outExpo);
      if (q <= 0) return;
      const ix = X - 250 + (i % 2) * 260, iy = Y + 262 + Math.floor(i / 2) * 62;
      c.save(); c.globalAlpha *= q; c.translate(0, (1 - q) * 20);
      chip(c, ix, iy, it, { col: '#34d399', f: font(600, 21, 'ui'), h: 46 });
      c.restore();
    });
    c.restore();
  }

  // RESOURCE — the files settle into a folder that drops into a server.
  const CARD = { w: 230, h: 150 };
  function cardSlot(i) { const gap = 26, tot = 5 * CARD.w + 4 * gap; return { x: (W - tot) / 2 + i * (CARD.w + gap), y: 420, w: CARD.w, h: CARD.h }; }
  const FILES = [['fxmanifest.lua', '#a78bfa'], ['config.lua', '#fbbf24'], ['client.lua', '#60a5fa'], ['server.lua', '#ff8a3d'], ['README.md', '#34d399']];
  function shotResource(c, t) {
    const a = T.res, out = whip(t, T.conv);
    if (t < RS(.1) || out >= 1) return;
    const fold = RS(.62), drop = RS(.9), touch = RS(1.08), inside = RS(1.3);
    c.save(); c.translate(0, -1100 * out);
    wordLine(c, [{ s: 'READY', t: Q.ready - .06 }, { s: 'RESOURCE', t: Q.resource - .06, fill: '#ff8a3d' }], W / 2, 250, t,
      { f: font(900, 112), track: -2 });
    // The server rises in under the folder, then swallows it through its slot.
    const srvIn = tw(t, RS(.58), RS(.9), E.outExpo);
    const SY = lerp(1300, 965, srvIn), slotY = SY - 115;
    drawServer(c, W / 2, SY, t, inside);
    const fx = W / 2;
    const fall = tw(t, drop, touch, E.inCubic), sink = tw(t, touch, inside, E.outCubic);
    const fy = t < drop ? 690 : t < touch ? lerp(690, slotY - 115, fall) : lerp(slotY - 115, slotY + 150, sink);
    const folderIn = tw(t, RS(.38), RS(.62), E.outBack);
    c.save(); c.beginPath(); c.rect(0, -2000, W, slotY + 2000); c.clip();
    if (folderIn > 0) drawFolder(c, fx, fy, folderIn, 'back', t);
    FILES.forEach(([name, col], i) => {
      const sl = cardSlot(i);
      const inQ = i === 3 ? 1 : tw(t, RS(.06) + i * .04, RS(.4) + i * .04, E.outExpo);
      const from = [[-300, 200], [300, -400], [-400, -300], [0, 0], [400, 300]][i];
      const into = tw(t, RS(.48) + i * .03, fold - .02, E.inCubic);
      if (t > fold + .1) return;
      // server.lua is the code panel itself, shrinking into this slot: it fades in under it.
      const fade = i === 3 ? tw(t, RS(.14), RS(.34)) : clamp(inQ * 2);
      if (fade <= 0) return;
      let x = sl.x + from[0] * (1 - inQ), y = sl.y + from[1] * (1 - inQ);
      const sc = lerp(1, .42, into);
      x = lerp(x, fx - CARD.w * sc / 2 + (i - 2) * 26 * (1 - into * .4), into); y = lerp(y, fy - 150 + Math.abs(i - 2) * 6, into);
      c.save(); c.translate(x, y); c.scale(sc, sc); c.rotate((1 - inQ) * (i - 2) * .2);
      fileIcon(c, 0, 0, CARD.w, CARD.h, name, col, fade);
      c.restore();
    });
    if (folderIn > 0) drawFolder(c, fx, fy, folderIn, 'front', t);
    c.restore();
    // Contact: sparks off the slot's lips.
    sparks(c, t, touch, W / 2 - 205, slotY, { n: 26, sp: 800, ang: -Math.PI * .75, spread: .9, life: .55, seed: 21 });
    sparks(c, t, touch, W / 2 + 205, slotY, { n: 26, sp: 800, ang: -Math.PI * .25, spread: .9, life: .55, seed: 22 });
    ring(c, t, inside - .05, W / 2, slotY, { r0: 60, r1: 520, dur: .6, w: 5 });
    // Labels either side of the server.
    const lab = tw(t, inside - .05, inside + .3, E.outExpo);
    if (lab > 0) {
      c.save(); c.globalAlpha *= lab;
      chip(c, W / 2 + 410, SY - 60 + (1 - lab) * 20, 'Deploy to Server', { col: '#34d399', f: font(700, 24, 'ui'), h: 50 });
      chip(c, W / 2 - 410 - 160, SY - 60 + (1 - lab) * 20, '+ README', { col: '#a1a1aa', f: font(700, 24, 'ui'), h: 50, dot: false });
      c.restore();
    }
    c.restore();
  }
  function drawFolder(c, x, y, p, part, t) {
    const w = 340, h = 230;
    c.save(); c.translate(x, y); c.scale(p, p);
    if (part === 'back') {
      c.beginPath(); c.moveTo(-w / 2, -h / 2 + 30); c.lineTo(-w / 2, -h / 2 - 8); c.arcTo(-w / 2, -h / 2 - 22, -w / 2 + 14, -h / 2 - 22, 14);
      c.lineTo(-w / 2 + 110, -h / 2 - 22); c.lineTo(-w / 2 + 140, -h / 2 + 2); c.lineTo(w / 2 - 14, -h / 2 + 2); c.arcTo(w / 2, -h / 2 + 2, w / 2, -h / 2 + 16, 14);
      c.lineTo(w / 2, h / 2 - 14); c.arcTo(w / 2, h / 2, w / 2 - 14, h / 2, 14); c.lineTo(-w / 2 + 14, h / 2); c.arcTo(-w / 2, h / 2, -w / 2, h / 2 - 14, 14); c.closePath();
      const g = c.createLinearGradient(0, -h / 2, 0, h / 2); g.addColorStop(0, '#c2410c'); g.addColorStop(1, '#7c2d12');
      c.fillStyle = g; c.fill();
    } else {
      const lid = tw(t, RS(.5), RS(.66), E.outCubic);
      c.save(); c.transform(1, 0, -.18 * (1 - lid), 1, 0, 0);
      rrect(c, -w / 2, -h / 2 + 40 + (1 - lid) * 36, w, h - 40 - (1 - lid) * 36, 16);
      const g = c.createLinearGradient(0, -h / 2, 0, h / 2); g.addColorStop(0, '#ffa04d'); g.addColorStop(1, '#ea580c');
      c.fillStyle = g; c.fill();
      c.strokeStyle = 'rgba(255,220,180,.7)'; c.lineWidth = 2; c.beginPath(); c.moveTo(-w / 2 + 16, -h / 2 + 41 + (1 - lid) * 36); c.lineTo(w / 2 - 16, -h / 2 + 41 + (1 - lid) * 36); c.stroke();
      text(c, 'mechanic_job/', 0, h / 2 - 36, { f: font(600, 26, 'mono'), fill: '#2a0e02', align: 'center' });
      c.restore();
    }
    c.restore();
  }
  function drawServer(c, x, y, t, land) {
    const w = 760, h = 230;
    c.save(); c.translate(x, y);
    // Body.
    rrect(c, -w / 2, -h / 2, w, h, 18);
    const g = c.createLinearGradient(0, -h / 2, 0, h / 2); g.addColorStop(0, '#22222e'); g.addColorStop(1, '#0c0c12');
    c.fillStyle = g; c.fill(); c.strokeStyle = 'rgba(255,255,255,.12)'; c.lineWidth = 2; c.stroke();
    // Intake slot on top.
    const hot = t > land ? Math.exp(-(t - land) * 2.2) : 0;
    rrect(c, -200, -h / 2 - 6, 400, 18, 9); c.fillStyle = '#050508'; c.fill();
    c.save(); c.globalCompositeOperation = 'lighter'; rrect(c, -196, -h / 2 - 3, 392, 10, 5);
    c.fillStyle = `rgba(255,140,60,${.25 + .75 * hot})`; c.fill(); c.restore();
    // Vents.
    c.fillStyle = 'rgba(255,255,255,.05)'; for (let i = 0; i < 18; i++) c.fillRect(-w / 2 + 40 + i * 22, -20, 10, 70);
    // LED row: dark → green chase after the landing.
    for (let i = 0; i < 8; i++) {
      const on = t > land + i * .04;
      c.fillStyle = on ? (i % 3 === 2 ? '#ffb02e' : '#34d399') : '#1f2a24';
      c.beginPath(); c.arc(w / 2 - 230 + i * 26, -36, 6, 0, TAU); c.fill();
    }
    text(c, 'FIVEM SERVER', w / 2 - 230 - 8, 40, { f: font(800, 22), fill: 'rgba(240,240,245,.55)', track: 6 });
    // The companion stages the files in its deployed/ folder; the owner moves them and runs ensure.
    const typed = 'deployed/' + 'mechanic_job'.slice(0, Math.floor(12 * prog(t, land + .05, land + .4)));
    text(c, typed, w / 2 - 230 - 8, 74, { f: font(400, 20, 'mono'), fill: 'rgba(255,170,110,.85)' });
    if (t > land + .42) check(c, w / 2 - 230 + 268, 68, 26, tw(t, land + .42, land + .6), '#34d399', 4);
    c.restore();
  }

  // CONVERT — "Convert frameworks in one click."
  function shotConvert(c, t) {
    const inP = whip(t, T.conv);
    const out = whip(t, T.cred);
    if (inP <= 0 || out >= 1) return;
    c.save(); c.translate(0, 1100 * (1 - inP)); c.translate(-1700 * out, 0);
    wordLine(c, [{ s: 'CONVERT', t: Q.convert - .06 }, { s: 'FRAMEWORKS', t: Q.frameworks - .06 }], W / 2, 220, t, { f: font(900, 100), track: -2 });
    wordLine(c, [{ s: 'IN', t: Q.one - .14, fill: '#ff8a3d' }, { s: 'ONE', t: Q.one - .06, fill: '#ff8a3d' }, { s: 'CLICK', t: Q.click - .06, fill: '#ff8a3d' }],
      W / 2, 305, t, { f: font(800, 50), track: 12 });
    const P = [{ x: 110, chip: 'ESX', col: COLS.esx }, { x: 1030, chip: 'QBCore', col: COLS.qbcore }];
    const PY = 400, PW = 780, PH = 300;
    const clickT = Q.click + .02, dec0 = clickT + .08;
    P.forEach((pp, i) => {
      const q = tw(t, T.conv + .1 + i * .18, T.conv + .5 + i * .18, E.outExpo);
      if (q <= 0) return;
      c.save(); c.globalAlpha *= q; c.translate((1 - q) * (i ? 120 : -120), 0);
      const done = i === 1 && t > dec0 + .36;
      panel(c, pp.x, PY, PW, PH, { r: 22, edge: i ? .3 + (done ? .7 : 0) : .3, glow: done ? .45 * Math.exp(-(t - dec0 - .36) * 3) + .15 : 0 });
      chip(c, pp.x + 28, PY + 26, pp.chip, { col: pp.col, f: font(800, 22), h: 44 });
      const lines = i === 0 ? ESX_LINES : QB_LINES;
      c.save(); c.font = font(400, 19, 'mono');
      lines.forEach((ln, li) => {
        let s = ln;
        if (i === 1) { const p = prog(t, dec0 + li * .06, dec0 + .26 + li * .06); s = p <= 0 ? '' : scramble(ln, p, li * 7); }
        const toks = tokenize(s); let x = pp.x + 34; const y = PY + 132 + li * 52;
        for (const [tk, col] of toks) { c.fillStyle = col; c.fillText(tk, x, y); x += c.measureText(tk).width; }
      });
      c.restore();
      if (done) check(c, pp.x + PW - 54, PY + 48, 44, tw(t, dec0 + .36, dec0 + .56), '#34d399', 6);
      c.restore();
    });
    // The button between the panels, the pointer, the click.
    const bx = 960, by = PY + PH / 2;
    const bq = tw(t, T.conv + .3, T.conv + .6, E.outBack);
    const press = tw(t, clickT - .06, clickT, E.outCubic) * (1 - tw(t, clickT + .03, clickT + .2));
    if (bq > 0) {
      c.save(); c.translate(bx, by); c.scale(bq * (1 - press * .15), bq * (1 - press * .15));
      const g = c.createLinearGradient(-50, -50, 50, 50); g.addColorStop(0, '#ffa04d'); g.addColorStop(1, '#ea580c');
      c.fillStyle = g; c.beginPath(); c.arc(0, 0, 54, 0, TAU); c.fill();
      c.strokeStyle = '#fff'; c.lineWidth = 7; c.lineCap = 'round'; c.lineJoin = 'round';
      c.beginPath(); c.moveTo(-18, 0); c.lineTo(18, 0); c.moveTo(4, -15); c.lineTo(19, 0); c.lineTo(4, 15); c.stroke();
      c.restore();
    }
    ring(c, t, clickT, bx, by, { r0: 56, r1: 240, dur: .5 });
    // Beam from left to right panel.
    const beam = prog(t, clickT, clickT + .4);
    if (beam > 0 && beam < 1) {
      c.save(); c.globalCompositeOperation = 'lighter';
      const x0 = 890, x1 = 1030, bx2 = lerp(x0 - 300, x1 + 500, E.outCubic(beam));
      const g = c.createLinearGradient(bx2 - 260, 0, bx2, 0); g.addColorStop(0, 'rgba(255,140,60,0)'); g.addColorStop(1, `rgba(255,190,120,${1 - beam})`);
      c.fillStyle = g; c.fillRect(bx2 - 260, by - 3, 260, 6); c.restore();
    }
    const mv = tw(t, Q.frameworks, clickT - .07, E.inOutCubic);
    cursor(c, lerp(1500, bx + 10, mv), lerp(1000, by + 14, mv), press, tw(t, Q.frameworks - .1, Q.frameworks + .1) * (1 - tw(t, clickT + .4, clickT + .6)));
    const tag = tw(t, clickT, clickT + .25, E.outBack) * (1 - tw(t, clickT + .55, clickT + .75));
    if (tag > 0) { c.save(); c.globalAlpha = clamp(tag); text(c, '1 CLICK', bx, by - 84 - tag * 14, { f: font(900, 26), fill: '#ffd2b0', track: 4, align: 'center' }); c.restore(); }
    c.restore();
  }

  // CREDITS — the token, "No subscription needed. / JUST CREDITS."
  const TOK = { x: 520, y: 540, r: 200 };
  function tokenPose(t) {
    // CREDITS: spins in. END: flies to centre, faces camera, sheds its disc.
    const inP = prog(t, T.cred + .02, T.cred + .7);
    const ang = lerp(Math.PI * 2.5, 0, E.outCubic(inP)) + .18 * Math.sin(t * 2.4) * tw(t, T.cred + .7, T.cred + 1);
    const go = tw(t, T.end - .02, T.end + .32, E.inOutQuint);
    return { x: lerp(TOK.x, W / 2, go), y: lerp(TOK.y, 420, go), r: TOK.r * lerp(clamp(inP * 3), 1, go), ang: lerp(ang, 0, go), go, inP };
  }
  function drawToken(c, t, pose, disc = 1) {
    const sx = Math.cos(pose.ang); const face = sx >= 0;
    c.save(); c.translate(pose.x, pose.y); c.scale(Math.max(.04, Math.abs(sx)), 1);
    const r = pose.r;
    if (disc > 0) {
      c.globalAlpha = disc;
      // Edge (thickness) then face.
      c.fillStyle = '#7c2d12'; c.beginPath(); c.arc(8 * Math.sign(sx || 1), 0, r, 0, TAU); c.fill();
      const g = c.createLinearGradient(-r, -r, r, r); g.addColorStop(0, face ? '#2a2a36' : '#3a1606'); g.addColorStop(1, face ? '#0e0e14' : '#1a0a03');
      c.fillStyle = g; c.beginPath(); c.arc(0, 0, r, 0, TAU); c.fill();
      c.lineWidth = r * .07; const rg = c.createLinearGradient(-r, -r, r, r); rg.addColorStop(0, '#ffb066'); rg.addColorStop(.5, '#f97316'); rg.addColorStop(1, '#b8410c');
      c.strokeStyle = rg; c.beginPath(); c.arc(0, 0, r * .93, 0, TAU); c.stroke();
      c.lineWidth = 2; c.strokeStyle = 'rgba(255,190,130,.4)'; c.beginPath(); c.arc(0, 0, r * .8, 0, TAU); c.stroke();
      // Reeded rim marks.
      c.strokeStyle = 'rgba(255,170,100,.35)'; c.lineWidth = 3;
      for (let i = 0; i < 48; i++) { const a = i / 48 * TAU; c.beginPath(); c.moveTo(Math.cos(a) * r * .84, Math.sin(a) * r * .84); c.lineTo(Math.cos(a) * r * .88, Math.sin(a) * r * .88); c.stroke(); }
      c.globalAlpha = 1;
    }
    if (face && MARK) { const mw = r * 1.18, mh = mw * MARK.height / MARK.width; c.drawImage(MARK, -mw / 2, -mh / 2, mw, mh); }
    // Specular sweep.
    if (disc > 0) {
      c.save(); c.beginPath(); c.arc(0, 0, r, 0, TAU); c.clip(); c.globalCompositeOperation = 'lighter';
      const sw = ((t * .6) % 1.6) - .3; const g = c.createLinearGradient(-r + sw * 2 * r - 60, -r, -r + sw * 2 * r + 60, r);
      g.addColorStop(0, 'rgba(255,255,255,0)'); g.addColorStop(.5, `rgba(255,230,200,${.22 * disc})`); g.addColorStop(1, 'rgba(255,255,255,0)');
      c.fillStyle = g; c.fillRect(-r, -r, 2 * r, 2 * r); c.restore();
    }
    c.restore();
  }
  function shotCredits(c, t) {
    const inW = whip(t, T.cred);
    if (inW <= 0 || t > T.end + .4) return;
    const out = tw(t, T.end - .05, T.end + .2, E.inCubic);
    c.save(); c.translate(1700 * (1 - inW), 0);
    // Little tokens drifting behind.
    for (let i = 0; i < 7; i++) {
      const q = tw(t, T.cred + .1 + i * .05, T.cred + .6 + i * .05, E.outExpo) * (1 - out);
      if (q <= 0) continue;
      const a = i / 7 * TAU + t * .5, rr = 330 + 40 * Math.sin(i * 3.3);
      drawToken(c, t, { x: TOK.x + Math.cos(a) * rr * q, y: TOK.y + Math.sin(a) * rr * .55 * q, r: 34 + 10 * hash(i), ang: t * 2 + i }, .9 * q);
    }
    const pose = tokenPose(t);
    if (t < T.end + .02) { drawToken(c, t, pose, 1); sparks(c, t, T.cred + .4, TOK.x, TOK.y, { n: 40, sp: 900, spread: TAU, life: .6, g: 600, seed: 31 }); }
    // Type.
    c.restore(); c.save(); c.translate(1700 * (1 - inW) - out * 300, 0); c.globalAlpha = 1 - out;
    riseText(c, 'No subscription needed.', 880, 470, t, Q.no - .06, { f: font(800, 64), track: -1, fill: 'rgba(244,244,248,.92)', stagger: .012 });
    if (t > Q.just - .06) {
      const p = prog(t, Q.just - .06, Q.just + .4);
      const s = lerp(1.25, 1, E.spring(p, 9, 6));
      c.save(); c.translate(880, 630); c.scale(s, s); c.globalAlpha *= clamp(p * 5);
      c.font = font(900, 128); c.letterSpacing = '-3px';
      const g = c.createLinearGradient(0, -130, 760, 0); g.addColorStop(0, '#ffb066'); g.addColorStop(.5, '#f97316'); g.addColorStop(1, '#ef4444');
      c.fillStyle = g; c.fillText('JUST CREDITS.', 0, 0); c.restore();
    }
    c.restore();
  }

  // END — the token sheds its disc and its mark grows into the lockup.
  function shotEnd(c, t) {
    if (t < T.end - .02) return;
    const pose = tokenPose(t);
    const disc = 1 - tw(t, T.end + .2, T.end + .42, E.inCubic);
    endCard(c, t, { start: T.end, hit: Q.rpforge2 + .04, from: { x: pose.x, y: pose.y, w: pose.r * 1.18 }, mark: MARK, parts: PARTS,
      under: () => { if (disc > 0) drawToken(c, t, pose, disc); } });
  }

  // ---------------------------------------------------------------- frame
  function camera(t) {
    // A slow push through the opener, then a gentle drift; defocus behind UI.
    const z = lerp(1.0, 1.1, tw(t, 0, T.compose, E.outCubic)) + .04 * tw(t, T.end, 15, E.outCubic);
    const x = t * 22 + 380 * whip(t, T.compose) + 320 * whip(t, T.cred) - 200 * tw(t, T.end - .2, T.end + .4, E.inOutCubic);
    const y = 120 * tw(t, RS(.9), RS(1.3), E.inOutCubic) * (1 - tw(t, T.conv + .2, T.conv + 1.4, E.inOutCubic));
    const focus = clamp(tw(t, T.compose - .1, T.compose + .3) - tw(t, T.end + .1, T.end + .6) * .3);
    const dim = .42 * focus;
    return { zoom: z, x, y, focus, dim };
  }

  function draw(c, t) {
    const sp = speech(t);
    const [sx, sy] = IM.shake(t);
    c.save(); c.translate(sx, sy);
    const cam = camera(t);
    City.draw(c, t, cam);
    City.rain(c, t, lerp(.9, .35, cam.focus), cam.x);
    shotOpen(c, t, sp);
    shotCompose(c, t);
    shotCode(c, t);
    shotBadges(c, t);
    shotValidated(c, t);
    shotResource(c, t);
    shotConvert(c, t);
    shotCredits(c, t);
    shotEnd(c, t);
    // The send button's orange fills the frame at the cut, then drains away.
    const punch = tw(t, T.code - .08, T.code, E.inCubic) * (1 - tw(t, T.code, T.code + .2, E.outCubic));
    if (punch > 0) { const g = c.createRadialGradient(1510, 644, 0, 1510, 644, 1700);
      g.addColorStop(0, `rgba(255,190,120,${punch})`); g.addColorStop(.35, `rgba(249,115,22,${punch})`); g.addColorStop(1, `rgba(124,45,18,${punch})`);
      c.fillStyle = g; c.fillRect(-50, -50, W + 100, H + 100); }
    bubble(c, t, sp, T.compose + .02, T.end - .12);
    City.bokeh(c, t, lerp(.7, .35, cam.focus), cam.x);
    c.restore();
    eyeOpen(c, t);
  }

  // Events for the soundtrack, on the same clock as the picture.
  function sfx() {
    const ev = [
      { t: 0, k: 'open' }, { t: Q.fivem - .02, k: 'slam' }, { t: Q.server - .04, k: 'swipe' },
      { t: T.compose - .2, k: 'whoosh' }, { t: T.code - .42, k: 'click' },
      { t: T.code - .3, k: 'riser', d: .3 },
      ...keyClicks(typed, Q.describe, Q.need + .2), { t: T.code, k: 'zoom-hit' }, { t: T.code + .35, k: 'stream', d: T.check - T.code - .5 },
      ...FW.map(fw => ({ t: Q[fw.k] - .06, k: 'badge' })),
      { t: T.check + .02, k: 'scan' }, { t: T.check + .3, k: 'success' },
      { t: T.res + .05, k: 'whoosh-soft' }, { t: RS(.55), k: 'folder' }, { t: RS(1.08), k: 'thud' }, { t: RS(1.3), k: 'success-soft' },
      { t: T.conv - .04, k: 'whoosh' }, { t: Q.click + .02, k: 'click' }, { t: Q.click + .1, k: 'decode' },
      { t: T.cred - .12, k: 'whoosh' }, { t: T.cred + .1, k: 'coin' }, { t: Q.just - .06, k: 'slam-soft' },
      { t: T.end - .05, k: 'riser', d: Q.rpforge2 - T.end }, { t: Q.rpforge2 + .04, k: 'logo-hit' },
    ];
    return ev;
  }

  // Register impacts / blur windows once the timeline is known.
  IM.add(Q.fivem, 10); IM.add(T.code, 6); FW.forEach(fw => IM.add(Q[fw.k] + .02, 4));
  IM.add(T.check + .32, 6); IM.add(RS(1.08), 12, .3); IM.add(Q.click + .02, 5); IM.add(Q.just, 6); IM.add(Q.rpforge2 + .04, 12, .4);
  const samples = makeSamples([[T.compose - .25, T.compose + .25, 12], [T.code - .32, T.code + .2, 12], [Q.fivem - .05, Q.fivem + .15, 6],
    [T.res - .02, T.res + .45, 10], [RS(.88), RS(1.3), 6], [T.conv - .25, T.conv + .25, 12], [T.cred - .25, T.cred + .25, 12], [T.cred + .25, T.cred + .7, 6],
    [T.end - .05, T.end + .45, 6], [Q.rpforge2 - .2, Q.rpforge2 + .3, 5], ...FW.map(fw => [Q[fw.k] - .08, Q[fw.k] + .2, 4])]);
  const post = makePost(IM, [T.compose, T.conv, T.cred]);
  // What the score needs: where the drums come in and where the logo lands.
  const music = { drums: T.code, hit: Q.rpforge2 + .04, pulse: Q.describe - .3 };

  return { init, draw, samples, post, sfx, music, Q, T };
})();
window.SFX_EVENTS = Shots.sfx();
