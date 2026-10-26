/**
 * The edit. Every cut and every slam is keyed to a word of the voice-over:
 * data/vo.js (from audio.py) carries the real word timings; without it the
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
  const FALLBACK = [
    ['Running', .28, .62], ['a', .62, .7], ['FiveM', .7, 1.12], ['server?', 1.12, 1.55],
    ['Describe', 1.85, 2.3], ['the', 2.3, 2.4], ['script', 2.4, 2.72], ['you', 2.72, 2.84], ['need.', 2.84, 3.12],
    ['RPForge', 3.4, 3.95], ['writes', 3.95, 4.22], ['it', 4.22, 4.3], ['for', 4.3, 4.42], ['QBCore,', 4.45, 5.0],
    ['ESX,', 5.1, 5.6], ['Qbox,', 5.7, 6.1], ['or', 6.15, 6.25], ['Standalone,', 6.25, 6.95],
    ['checks', 7.15, 7.5], ['it,', 7.5, 7.65], ['and', 7.85, 7.95], ['gives', 7.95, 8.2], ['you', 8.2, 8.3], ['a', 8.3, 8.36],
    ['ready', 8.36, 8.66], ['resource.', 8.66, 9.3], ['Convert', 9.65, 10.05], ['frameworks', 10.05, 10.6], ['in', 10.6, 10.7],
    ['one', 10.7, 10.95], ['click.', 10.95, 11.35], ['No', 11.75, 11.92], ['subscription', 11.92, 12.55], ['needed,', 12.55, 12.95],
    ['just', 13.1, 13.32], ['credits.', 13.32, 13.8], ['RPForge.', 14.05, 14.6],
  ].map(([w, s, e]) => ({ w, s, e }));

  const CUES = [['running', /^running/], ['fivem', /^five/], ['server', /^server/], ['describe', /^describe/], ['script', /^script/],
    ['need', /^need/], ['rpforge', /^r/], ['writes', /^writes/], ['qbcore', /^q/], ['esx', /^e/], ['qbox', /^q/], ['standalone', /^standalone/],
    ['checks', /^checks/], ['gives', /^gives/], ['ready', /^ready/], ['resource', /^resource/], ['convert', /^convert/],
    ['frameworks', /^frameworks/], ['one', /^one/], ['click', /^click/], ['no', /^no$/], ['subscription', /^subscription/],
    ['needed', /^needed/], ['just', /^just/], ['credits', /^credits/], ['rpforge2', /^r/]];

  const VOD = window.VO || null;
  const WORDS = VOD ? VOD.words : FALLBACK;
  const Q = {};
  { let i = 0; const norm = w => w.toLowerCase().replace(/[^a-z0-9-]/g, '');
    for (const [k, re] of CUES) { while (i < WORDS.length && !re.test(norm(WORDS[i].w))) i++;
      if (i >= WORDS.length) throw new Error('cue not found in the voice-over: ' + k);
      Q[k] = WORDS[i].s; Q[k + '_end'] = WORDS[i].e; i++; }
    Q.end = WORDS[WORDS.length - 1].e; }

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

  // ---------------------------------------------------------------- speech → mouth
  function speech(t) {
    let env;
    if (VOD) { const r = VOD.envRate, i = t * r, a = Math.floor(i);
      const at = k => VOD.env[clamp(k, 0, VOD.env.length - 1)] || 0;
      // 50 ms look-around keeps the LEDs from flickering frame to frame.
      env = 0; for (let k = -2; k <= 2; k++) env += lerp(at(a + k), at(a + k + 1), i - a) * (3 - Math.abs(k)); env /= 9;
    } else {
      env = 0; for (const w of FALLBACK) if (t >= w.s && t < w.e) {
        const syl = Math.max(1, (w.w.toLowerCase().match(/[aeiouy]+/g) || []).length);
        env = .25 + .75 * Math.abs(Math.sin(Math.PI * syl * (t - w.s) / (w.e - w.s)));
      }
    }
    let ch = '';
    const chars = VOD ? VOD.chars : null;
    if (chars) { for (const c of chars) if (t >= c.s && t < c.e) { ch = c.c.toLowerCase(); break; } }
    else for (const w of FALLBACK) if (t >= w.s && t < w.e) ch = w.w[Math.floor((t - w.s) / (w.e - w.s) * w.w.length)].toLowerCase();
    let open = clamp((env - .06) * 1.5), wide = .35, round = 0;
    if ('eiy'.includes(ch)) wide = 1; else if ('ouw'.includes(ch)) { round = 1; wide = 0; } else if ('a'.includes(ch)) wide = .6;
    if ('mbp'.includes(ch) && ch) open *= .15;
    return { open, wide, round, env };
  }

  // ---------------------------------------------------------------- assets
  let MARK, PARTS = [];
  function init({ mark }) {
    MARK = mark;
    // Split the logo into its three pieces (anvil, bracket, chevron) by
    // flood-filling the alpha mask, so the end card can assemble it.
    const cv = canvas(mark.width, mark.height), c = cv.getContext('2d', { willReadFrequently: true });
    c.drawImage(mark, 0, 0); const img = c.getImageData(0, 0, cv.width, cv.height), A = img.data;
    const w = cv.width, h = cv.height, lab = new Int32Array(w * h); let n = 0; const boxes = [];
    for (let p = 0; p < w * h; p++) {
      if (lab[p] || A[p * 4 + 3] < 24) continue;
      n++; const st = [p]; lab[p] = n; const b = [w, h, 0, 0, 0];
      while (st.length) { const q = st.pop(), x = q % w, y = (q - x) / w; b[4]++;
        if (x < b[0]) b[0] = x; if (y < b[1]) b[1] = y; if (x > b[2]) b[2] = x; if (y > b[3]) b[3] = y;
        for (const r of [q - 1, q + 1, q - w, q + w]) if (r >= 0 && r < w * h && !lab[r] && A[r * 4 + 3] >= 24 && Math.abs((r % w) - x) <= 1) { lab[r] = n; st.push(r); } }
      boxes[n] = b;
    }
    const big = boxes.map((b, i) => [i, b]).filter(([, b]) => b && b[4] > 2000).sort((a, b) => a[1][0] - b[1][0]);
    PARTS = big.map(([id, b]) => {
      const pc = canvas(b[2] - b[0] + 3, b[3] - b[1] + 3), px = pc.getContext('2d');
      const out = px.createImageData(pc.width, pc.height);
      for (let y = b[1]; y <= b[3]; y++) for (let x = b[0]; x <= b[2]; x++) {
        const p = y * w + x;
        // Antialiased edge pixels below the threshold join their nearest piece.
        let own = lab[p] === id;
        if (!own && !lab[p]) for (const r of [p - 1, p + 1, p - w, p + w]) if (lab[r] === id) own = true;
        if (own) { const o = ((y - b[1]) * pc.width + (x - b[0])) * 4; for (let k = 0; k < 4; k++) out.data[o + k] = A[p * 4 + k]; }
      }
      px.putImageData(out, 0, 0);
      return { img: pc, x: b[0], y: b[1] };
    });
    buildCode();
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
  const COL = { kw: '#ff8a3d', str: '#5ee6a8', fn: '#7cc0ff', num: '#ffc857', com: '#5b6170', id: '#e8e8f0', p: '#8b8b9a' };
  const KW = /^(local|function|if|then|end|return|not|and|or|nil|true|false)$/;
  function tokenize(line) {
    const out = []; const re = /(--.*$)|('(?:[^'\\]|\\.)*')|([A-Za-z_][A-Za-z0-9_]*)(\s*\()?|(\d+(?:\.\d+)?)|(\s+)|(.)/g; let m;
    while ((m = re.exec(line))) {
      if (m[1]) out.push([m[1], COL.com]); else if (m[2]) out.push([m[2], COL.str]);
      else if (m[3]) { out.push([m[3], KW.test(m[3]) ? COL.kw : m[4] ? COL.fn : COL.id]); if (m[4]) out.push([m[4], COL.p]); }
      else if (m[5]) out.push([m[5], COL.num]); else if (m[6]) out.push([m[6], COL.p]); else out.push([m[7], COL.p]);
    }
    return out;
  }
  let CODE_TOK, CODE_LEN;
  function buildCode() { CODE_TOK = CODE.map(tokenize); CODE_LEN = CODE.reduce((s, l) => s + l.length + 1, 0); }

  // Draws tokenised lines; `shown` = characters revealed so far (stream),
  // `fresh` = how many of the newest glow hot.
  function drawCode(c, lines, x, y, { size = 22, lh = 35, shown = 1e9, now = 0, gutter = true, ticks = null, alpha = 1 } = {}) {
    c.save(); c.font = font(400, size, 'mono'); c.textBaseline = 'alphabetic';
    const cw = c.measureText('M').width;
    let n = 0, caret = null;
    lines.forEach((toks, li) => {
      const ly = y + li * lh;
      if (gutter) { c.globalAlpha = .35 * alpha; c.fillStyle = '#8b8b9a'; c.textAlign = 'right'; c.fillText(String(li + 1), x - 26, ly); c.textAlign = 'left';
        if (ticks && ticks[li] > 0) { const p = ticks[li]; c.globalAlpha = alpha * p; c.strokeStyle = '#34d399'; c.lineWidth = 3; c.lineCap = 'round';
          c.beginPath(); c.moveTo(x - 76, ly - 8); c.lineTo(x - 70, ly - 2); c.lineTo(x - 58, ly - 15); c.stroke(); } }
      let cx = x;
      for (const [s, col] of toks) for (let i = 0; i < s.length; i++) {
        if (n >= shown) break;
        const age = shown - n;              // 0 = newest character
        c.globalAlpha = alpha; c.fillStyle = col;
        if (age < 26) { const k = 1 - age / 26; c.fillStyle = `rgb(${mix3(hex(col), [255, 230, 200], k * .85).map(Math.round)})`; }
        c.fillText(s[i], cx, ly); cx += cw; n++;
      }
      if (n < shown) { n++; caret = [cx, ly]; } else if (!caret) caret = [cx, ly];
    });
    if (caret && shown < 1e8) { c.globalAlpha = alpha * (now % .5 < .3 ? 1 : .25); c.fillStyle = '#ffb072'; c.fillRect(caret[0] + 2, caret[1] - size * .85, 3, size * 1.05); }
    c.restore();
    return cw;
  }
  const hex = h => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16));

  // ---------------------------------------------------------------- UI pieces
  function panel(c, x, y, w, h, { r = 22, a = 1, edge = .9, glow = 0 } = {}) {
    c.save(); c.globalAlpha *= a;
    rrect(c, x, y, w, h, r);
    const g = c.createLinearGradient(0, y, 0, y + h); g.addColorStop(0, 'rgba(22,22,32,.94)'); g.addColorStop(1, 'rgba(11,11,17,.94)');
    c.fillStyle = g; c.fill();
    c.lineWidth = 1.5; c.strokeStyle = 'rgba(255,255,255,.09)'; c.stroke();
    // Top edge catches the brand light.
    const e = c.createLinearGradient(x, 0, x + w, 0);
    e.addColorStop(0, 'rgba(249,115,22,0)'); e.addColorStop(.5, `rgba(255,140,60,${.75 * edge})`); e.addColorStop(1, 'rgba(249,115,22,0)');
    c.strokeStyle = e; c.lineWidth = 2; c.beginPath(); c.moveTo(x + r, y + .5); c.lineTo(x + w - r, y + .5); c.stroke();
    if (glow > 0) { c.globalAlpha *= glow; c.strokeStyle = '#ff8a3d'; c.lineWidth = 3; rrect(c, x, y, w, h, r); c.stroke(); }
    c.restore();
  }
  function chip(c, x, y, label, { col = '#f97316', f = font(700, 22, 'ui'), h = 44, a = 1, dot = true, fill = null } = {}) {
    c.save(); c.globalAlpha *= a; c.font = f;
    const tw = c.measureText(label).width, w = tw + (dot ? 56 : 36);
    rrect(c, x, y, w, h, h / 2); c.fillStyle = fill || `rgba(${hex(col)},.13)`; c.fill();
    c.strokeStyle = `rgba(${hex(col)},.55)`; c.lineWidth = 1.5; c.stroke();
    if (dot) { c.fillStyle = col; c.beginPath(); c.arc(x + 24, y + h / 2, 6, 0, TAU); c.fill(); }
    c.fillStyle = '#f0f0f5'; c.textBaseline = 'middle'; c.fillText(label, x + (dot ? 40 : 18), y + h / 2 + 1);
    c.restore(); return w;
  }
  // Forge sparks: deterministic bursts of short glowing streaks with gravity.
  function sparks(c, t, t0, x, y, { n = 40, sp = 900, ang = -Math.PI / 2, spread = Math.PI, life = .7, g = 1600, seed = 1, col = [255, 170, 80], len = .035, size = 2.6 } = {}) {
    const dt = t - t0; if (dt < 0 || dt > life * 1.6) return;
    c.save(); c.globalCompositeOperation = 'lighter'; c.lineCap = 'round';
    for (let i = 0; i < n; i++) {
      const r = hash(seed * 31.7 + i * 7.13), r2 = hash(seed * 13.1 + i * 3.71), r3 = hash(seed * 5.3 + i * 11.9);
      const L = life * (.45 + .55 * r3); if (dt > L) continue;
      const a = ang + (r - .5) * spread, v = sp * (.35 + .65 * r2);
      const px = (u) => [x + Math.cos(a) * v * u, y + Math.sin(a) * v * u + .5 * g * u * u];
      const [x1, y1] = px(dt), [x0, y0] = px(Math.max(0, dt - len));
      const k = 1 - dt / L;
      c.strokeStyle = `rgba(${col[0]},${Math.round(col[1] + 60 * k)},${Math.round(col[2] + 80 * k * k)},${Math.min(1, k * 1.4)})`;
      c.lineWidth = size * (.5 + k); c.beginPath(); c.moveTo(x0, y0); c.lineTo(x1, y1); c.stroke();
    }
    c.restore();
  }
  function ring(c, t, t0, x, y, { r0 = 20, r1 = 260, dur = .5, col = '255,140,60', w = 6 } = {}) {
    const p = prog(t, t0, t0 + dur); if (p <= 0 || p >= 1) return;
    c.save(); c.globalCompositeOperation = 'lighter'; c.strokeStyle = `rgba(${col},${(1 - p) ** 1.5})`;
    c.lineWidth = w * (1 - p) + 1; c.beginPath(); c.arc(x, y, lerp(r0, r1, E.outExpo(p)), 0, TAU); c.stroke(); c.restore();
  }
  function cursor(c, x, y, press = 0, a = 1) {
    c.save(); c.globalAlpha *= a; c.translate(x, y); c.scale(1 - press * .12, 1 - press * .12);
    c.beginPath(); c.moveTo(0, 0); c.lineTo(0, 38); c.lineTo(10, 29); c.lineTo(17, 44); c.lineTo(24, 41); c.lineTo(17, 26); c.lineTo(30, 26); c.closePath();
    c.fillStyle = '#fff'; c.fill(); c.lineWidth = 2.5; c.strokeStyle = '#0a0a0f'; c.stroke(); c.restore();
  }
  function check(c, x, y, s, p, col = '#34d399', w = 10) {
    if (p <= 0) return;
    c.save(); c.strokeStyle = col; c.lineWidth = w; c.lineCap = 'round'; c.lineJoin = 'round';
    const pts = [[-.42, .02], [-.12, .32], [.46, -.3]]; const segL = [Math.hypot(.3, .3), Math.hypot(.58, .62)], tot = segL[0] + segL[1];
    let rem = p * tot; c.beginPath(); c.moveTo(x + pts[0][0] * s, y + pts[0][1] * s);
    for (let i = 0; i < 2 && rem > 0; i++) { const k = Math.min(1, rem / segL[i]); rem -= segL[i];
      c.lineTo(x + lerp(pts[i][0], pts[i + 1][0], k) * s, y + lerp(pts[i][1], pts[i + 1][1], k) * s); }
    c.stroke(); c.restore();
  }
  function fileIcon(c, x, y, w, h, name, col, a = 1) {
    c.save(); c.globalAlpha *= a;
    panel(c, x, y, w, h, { r: 16, edge: .4 });
    // Dog-eared page glyph.
    const gx = x + 28, gy = y + 26, gw = 40, gh = 50;
    c.fillStyle = `rgba(${hex(col)},.18)`; c.strokeStyle = col; c.lineWidth = 2.5;
    c.beginPath(); c.moveTo(gx, gy); c.lineTo(gx + gw - 13, gy); c.lineTo(gx + gw, gy + 13); c.lineTo(gx + gw, gy + gh); c.lineTo(gx, gy + gh); c.closePath(); c.fill(); c.stroke();
    c.beginPath(); c.moveTo(gx + gw - 13, gy); c.lineTo(gx + gw - 13, gy + 13); c.lineTo(gx + gw, gy + 13); c.stroke();
    for (let i = 0; i < 3; i++) { c.fillStyle = `rgba(${hex(col)},.7)`; c.fillRect(gx + 8, gy + 24 + i * 8, (i === 2 ? 14 : 24), 3); }
    text(c, name, x + 28, y + h - 30, { f: font(500, 21, 'mono'), fill: '#e8e8f0' });
    c.restore();
  }

  // ---------------------------------------------------------------- camera / shake
  const IMPACTS = [];
  function impact(t0, a, d = .35) { IMPACTS.push({ t0, a, d }); }
  function shake(t) {
    let x = 0, y = 0;
    for (const im of IMPACTS) { const dt = t - im.t0; if (dt < 0 || dt > im.d * 3) continue;
      const k = im.a * Math.exp(-dt / im.d * 3); x += k * noise(t * 38, im.t0 * 10); y += k * noise(t * 41, im.t0 * 10 + 5); }
    return [x, y];
  }

  // ---------------------------------------------------------------- shots
  const COLS = { qbcore: '#34d399', esx: '#60a5fa', qbox: '#fbbf24', standalone: '#a78bfa' };
  const FW = [
    { k: 'qbcore', name: 'QBCore', api: "exports['qb-core']:GetCoreObject()" },
    { k: 'esx', name: 'ESX', api: "exports['es_extended']:getSharedObject()" },
    { k: 'qbox', name: 'Qbox', api: 'exports.qbx_core:GetPlayer(source)' },
    { k: 'standalone', name: 'Standalone', api: '-- no framework required' },
  ];
  const PROMPT = 'Mechanic job with a tow truck, repair menu and payouts';

  // Whip pan between two shots: both move together, fastest at the cut, so
  // with the motion blur it reads as one camera move rather than two slides.
  const whip = (t, tc, dur = .46) => E.inOutExpo(prog(t, tc - dur / 2, tc + dur / 2));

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
  const flicker = (t, a, b) => { if (t < a) return 0; if (t > b) return 1; const k = hash(Math.floor(t * 40)); return k < .45 ? .1 : k < .7 ? .6 : 1; };
  const BLINKS = [1.6, 4.9, 8.1, 11.2, 13.9];
  const blinkAt = t => { for (const b of BLINKS) { const d = t - b; if (d > 0 && d < .16) return Math.sin(d / .16 * Math.PI); } return 0; };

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
    c.save(); c.translate(btn[0], btn[1]); c.scale(1 - press * .14, 1 - press * .14);
    const g = c.createLinearGradient(-36, -36, 36, 36); g.addColorStop(0, '#ffa04d'); g.addColorStop(1, '#ea580c');
    c.fillStyle = g; c.beginPath(); c.arc(0, 0, 38, 0, TAU); c.fill();
    c.strokeStyle = '#fff'; c.lineWidth = 5; c.lineCap = 'round'; c.lineJoin = 'round';
    c.beginPath(); c.moveTo(-13, 0); c.lineTo(13, 0); c.moveTo(3, -11); c.lineTo(14, 0); c.lineTo(3, 11); c.stroke();
    c.restore();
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

  // END — the token becomes the logo; wordmark, site, X handle.
  function shotEnd(c, t) {
    if (t < T.end - .02) return;
    { const g = c.createRadialGradient(W / 2, 540, 80, W / 2, 540, 900);
      g.addColorStop(0, `rgba(5,5,10,${.8 * tw(t, T.end - .02, T.end + .4)})`); g.addColorStop(1, 'rgba(5,5,10,0)');
      c.fillStyle = g; c.fillRect(0, 0, W, H); }
    const pose = tokenPose(t);
    const disc = 1 - tw(t, T.end + .2, T.end + .42, E.inCubic);
    const hit = Q.rpforge2 + .04;
    // The disc fades, the mark grows into the lockup.
    const grow = tw(t, T.end + .22, hit + .05, E.outExpo);
    if (disc > 0) drawToken(c, t, pose, disc);
    if (grow > 0 && PARTS.length) {
      const mw = lerp(pose.r * 1.18, 520, grow), sc = mw / MARK.width;
      const cx = W / 2, cy = lerp(420, 380, grow);
      // The three pieces drift apart, then slam together on the word.
      const slam = E.spring(prog(t, hit - .2, hit + .35), 11, 7);
      const sepX = [-90, 40, 120], sepY = [10, -20, 10];
      PARTS.forEach((pt, i) => {
        const k = 1 - slam;
        const x = cx - mw / 2 + pt.x * sc + sepX[i] * k * grow, y = cy - (MARK.height * sc) / 2 + pt.y * sc + sepY[i] * k * grow;
        c.drawImage(pt.img, x, y, pt.img.width * sc, pt.img.height * sc);
      });
      ring(c, t, hit, cx, cy, { r0: 160, r1: 760, dur: .8, w: 10 });
      sparks(c, t, hit, cx, cy + 60, { n: 70, sp: 1500, spread: TAU, life: .9, g: 1100, seed: 41 });
    }
    // Wordmark.
    const wm = tw(t, hit - .02, hit + .45, E.outExpo);
    if (wm > 0) {
      c.save(); c.globalAlpha = wm; c.font = font(900, 132); c.letterSpacing = '-3px'; c.textBaseline = 'alphabetic';
      const a = c.measureText('RP').width, b = c.measureText('Forge').width, x0 = W / 2 - (a + b) / 2, y0 = 700 + (1 - wm) * 30;
      c.fillStyle = '#f4f4f8'; c.fillText('RP', x0, y0);
      const g = c.createLinearGradient(x0 + a, 0, x0 + a + b, 0); g.addColorStop(0, '#ff8a3d'); g.addColorStop(1, '#fb923c');
      c.fillStyle = g; c.fillText('Forge', x0 + a, y0);
      // Specular glint across the wordmark.
      const gl = prog(t, hit + .45, hit + 1.05);
      if (gl > 0 && gl < 1) { c.save(); c.globalCompositeOperation = 'source-atop'; const gx = lerp(x0 - 200, x0 + a + b + 200, gl);
        const gg = c.createLinearGradient(gx - 80, 0, gx + 80, 0); gg.addColorStop(0, 'rgba(255,255,255,0)'); gg.addColorStop(.5, 'rgba(255,255,255,.75)'); gg.addColorStop(1, 'rgba(255,255,255,0)');
        c.fillStyle = gg; c.fillRect(x0 - 50, y0 - 130, a + b + 100, 160); c.restore(); }
      c.restore();
    }
    const sub = tw(t, hit + .18, hit + .6, E.outExpo);
    if (sub > 0) {
      c.save(); c.globalAlpha = sub; c.font = font(600, 36, 'ui'); c.letterSpacing = '1px'; c.textBaseline = 'middle';
      const s1 = 'rpforge.co', s2 = '@RPForge1';
      const w1 = c.measureText(s1).width, w2 = c.measureText(s2).width, gap = 70, xg = 46;
      const tot = w1 + gap + xg + 14 + w2; let x = W / 2 - tot / 2; const y = 790 + (1 - sub) * 18;
      c.fillStyle = '#e8e8f0'; c.fillText(s1, x, y); x += w1 + gap / 2;
      c.fillStyle = 'rgba(255,255,255,.25)'; c.beginPath(); c.arc(x, y, 4, 0, TAU); c.fill(); x += gap / 2;
      // X glyph in a rounded tile.
      rrect(c, x, y - 23, xg, xg, 12); c.fillStyle = 'rgba(255,255,255,.08)'; c.fill(); c.strokeStyle = 'rgba(255,255,255,.18)'; c.lineWidth = 1.5; c.stroke();
      c.strokeStyle = '#f0f0f5'; c.lineWidth = 4; c.lineCap = 'round';
      c.beginPath(); c.moveTo(x + 14, y - 11); c.lineTo(x + 32, y + 11); c.moveTo(x + 32, y - 11); c.lineTo(x + 14, y + 11); c.stroke();
      x += xg + 14; c.fillStyle = '#e8e8f0'; c.fillText(s2, x, y);
      c.restore();
    }
    const tag = tw(t, hit + .3, hit + .75, E.outExpo);
    if (tag > 0) text(c, 'AI SCRIPT GENERATOR FOR FIVEM', W / 2, 872 + (1 - tag) * 12, { f: font(700, 20), fill: 'rgba(255,170,110,.8)', track: 9, align: 'center', alpha: tag });
  }

  // The narrator after the opener: a round picture-in-picture with a voice ring.
  function bubble(c, t, sp) {
    const inP = tw(t, T.compose + .02, T.compose + .45, E.outBack);
    const out = tw(t, T.end - .12, T.end + .1, E.inBack || E.inCubic);
    if (inP <= 0 || out >= 1) return;
    const R = 112, X = 170, Y = 920, s = inP * (1 - out);
    c.save(); c.translate(X, Y); c.scale(s, s);
    // Voice ring.
    c.save(); c.globalCompositeOperation = 'lighter';
    for (let i = 0; i < 64; i++) {
      const a = i / 64 * TAU - Math.PI / 2, k = sp.env * (.4 + .6 * Math.abs(Math.sin(i * 1.7 + t * 9)));
      c.strokeStyle = `rgba(255,140,60,${.25 + .6 * k})`; c.lineWidth = 3.4; c.lineCap = 'round';
      c.beginPath(); c.moveTo(Math.cos(a) * (R + 12), Math.sin(a) * (R + 12)); c.lineTo(Math.cos(a) * (R + 14 + 26 * k), Math.sin(a) * (R + 14 + 26 * k)); c.stroke();
    }
    c.restore();
    c.beginPath(); c.arc(0, 0, R, 0, TAU); c.fillStyle = '#0b0b14'; c.fill();
    c.save(); c.beginPath(); c.arc(0, 0, R, 0, TAU); c.clip();
    const g = c.createRadialGradient(40, 60, 10, 0, 0, R); g.addColorStop(0, '#3a1b2a'); g.addColorStop(1, '#0b0b14'); c.fillStyle = g; c.fillRect(-R, -R, 2 * R, 2 * R);
    Character.draw(c, { x: 0, y: 26, scale: .33, time: t, ...sp, smile: .5, blink: blinkAt(t), turn: .2, look: [.8, -.3], tilt: .02 * fbm(t * .6, 2), rim: 1, ledGlow: 1 });
    c.restore();
    c.lineWidth = 3; c.strokeStyle = 'rgba(255,140,60,.85)'; c.beginPath(); c.arc(0, 0, R, 0, TAU); c.stroke();
    c.restore();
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
    const [sx, sy] = shake(t);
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
    bubble(c, t, sp);
    City.bokeh(c, t, lerp(.7, .35, cam.focus), cam.x);
    c.restore();
    // Opening: bars part like an eye opening, behind a hot anamorphic line.
    const o = tw(t, .02, .5, E.outExpo);
    if (o < 1) {
      const gap = H / 2 * o;
      c.fillStyle = '#000'; c.fillRect(0, 0, W, H / 2 - gap); c.fillRect(0, H / 2 + gap, W, H / 2 - gap);
      const ln = 1 - tw(t, .05, .45);
      c.save(); c.globalCompositeOperation = 'lighter';
      const g = c.createLinearGradient(0, 0, W, 0); g.addColorStop(0, 'rgba(255,120,40,0)'); g.addColorStop(.5, `rgba(255,220,190,${ln})`); g.addColorStop(1, 'rgba(255,120,40,0)');
      c.fillStyle = g; c.fillRect(0, H / 2 - gap - 2, W * tw(t, 0, .18, E.outExpo) * 1.2, 4); c.fillRect(W - W * tw(t, 0, .18, E.outExpo) * 1.2, H / 2 + gap - 2, W * 1.2, 4);
      c.restore();
    }
  }

  // Motion-blur sub-frames: more where things move fast.
  const BLUR = [];
  function samples(t) { let k = 2; for (const [a, b, n] of BLUR) if (t >= a && t <= b) k = Math.max(k, n); return k; }

  function post(t) {
    let flash = 0, ca = .0012, glitch = 0, bloom = .85;
    let expo = 1;
    for (const im of IMPACTS) { const dt = t - im.t0; if (dt >= 0 && dt < .5) { const k = Math.exp(-dt * 14);
      expo += im.a * .03 * k; flash += im.a * .0012 * k; ca += im.a * .0004 * Math.exp(-dt * 10); } }
    for (const [a, b] of [[T.compose - .1, T.compose + .1], [T.conv - .08, T.conv + .08], [T.cred - .08, T.cred + .08]]) {
      const p = prog(t, a, b); if (p > 0 && p < 1) glitch = Math.max(glitch, Math.sin(p * Math.PI) * .8); }
    return { threshold: .74, bloom: bloom + (expo - 1) * .6, streak: .38, ca, grain: .022, vignette: .5, time: t,
      flash, exposure: expo, glitch, sat: 1.06, tint: [1, 1, 1] };
  }

  // A key click wherever the typed prompt gains a character (every other one
  // past the first few — at this speed every key would blur into a buzz).
  function keys() { const out = []; let last = 0;
    for (let t = Q.describe; t < Q.need + .2; t += .001) { const n = typed(t); if (n > last) { if (n < 6 || n % 2 === 0) out.push({ t, k: 'key', n }); last = n; } }
    return out; }

  // Events for the soundtrack, on the same clock as the picture.
  function sfx() {
    const ev = [
      { t: 0, k: 'open' }, { t: Q.fivem - .02, k: 'slam' }, { t: Q.server - .04, k: 'swipe' },
      { t: T.compose - .2, k: 'whoosh' }, { t: T.code - .42, k: 'click' },
      { t: T.code - .3, k: 'riser', d: .3 },
      ...keys(), { t: T.code, k: 'zoom-hit' }, { t: T.code + .35, k: 'stream', d: T.check - T.code - .5 },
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
  impact(Q.fivem, 10); impact(T.code, 6); FW.forEach(fw => impact(Q[fw.k] + .02, 4));
  impact(T.check + .32, 6); impact(RS(1.08), 12, .3); impact(Q.click + .02, 5); impact(Q.just, 6); impact(Q.rpforge2 + .04, 12, .4);
  BLUR.push([T.compose - .25, T.compose + .25, 12], [T.code - .32, T.code + .2, 12], [Q.fivem - .05, Q.fivem + .15, 6],
    [T.res - .02, T.res + .45, 10], [RS(.88), RS(1.3), 6], [T.conv - .25, T.conv + .25, 12], [T.cred - .25, T.cred + .25, 12], [T.cred + .25, T.cred + .7, 6],
    [T.end - .05, T.end + .45, 6], [Q.rpforge2 - .2, Q.rpforge2 + .3, 5], ...FW.map(fw => [Q[fw.k] - .08, Q[fw.k] + .2, 4]));

  return { init, draw, samples, post, sfx, Q, T };
})();
window.SFX_EVENTS = Shots.sfx();
