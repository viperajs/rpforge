/**
 * Episode 2, Screenshot → script. One object carries the story: a shop UI
 * (made up for this piece — ZEPHYRMART is the example brand the product's own
 * screenshot rule uses) is captured, pasted into the composer, read region by
 * region, planned, and rebuilt as "Corner Store" — the layout, structure and
 * colours kept, the logo, brand name and watermark not, exactly as
 * ai_generator.SCREENSHOT_RULE asks of the build.
 *
 *   OPEN     "Found a UI you like?"               city, narrator, the UI captured
 *   PASTE    "Paste a screenshot."                Ctrl+V, it lands in the composer
 *   READ     "RP Forge reads the layout,"         region boxes snap onto it
 *   PLAN     "plans it with you for free,"        the plan streams; FREE stamp
 *   BUILD    "then builds it as your own NUI,"    app.js streams; the UI assembles
 *   WIRE     "wired up and checked."              buttons wired to the Lua callbacks
 *   RULES    "No logos copied, no extra credits." the logo struck out; +0 credits
 *   END      "RP Forge."                          the screenshot becomes the logo
 */
const Shots = (() => {
  // ---------------------------------------------------------------- timing
  const FALLBACK = fallbackWords([
    ['Found', .28, .55], ['a', .55, .62], ['UI', .62, .98], ['you', .98, 1.12], ['like?', 1.12, 1.5],
    ['Paste', 1.85, 2.2], ['a', 2.2, 2.27], ['screenshot.', 2.27, 2.95],
    ['RP', 3.25, 3.5], ['Forge', 3.5, 3.85], ['reads', 3.9, 4.2], ['the', 4.2, 4.3], ['layout,', 4.3, 4.85],
    ['plans', 5.0, 5.35], ['it', 5.35, 5.43], ['with', 5.43, 5.56], ['you', 5.56, 5.68], ['for', 5.68, 5.8], ['free,', 5.8, 6.25],
    ['then', 6.45, 6.6], ['builds', 6.6, 6.95], ['it', 6.95, 7.03], ['as', 7.03, 7.12], ['your', 7.12, 7.3], ['own', 7.3, 7.55],
    ['N.U.I.,', 7.6, 8.3], ['wired', 8.45, 8.75], ['up', 8.75, 8.9], ['and', 8.9, 9.0], ['checked.', 9.0, 9.55],
    ['No', 9.95, 10.1], ['logos', 10.1, 10.55], ['copied,', 10.55, 11.0], ['no', 11.15, 11.3], ['extra', 11.3, 11.65],
    ['credits.', 11.65, 12.25], ['RP', 12.7, 13.0], ['Forge.', 13.0, 13.5],
  ]);
  const CUES = [['found', /^found/], ['ui', /^(ui|u)$/], ['like', /^like/], ['paste', /^paste/], ['screenshot', /^screenshot/],
    ['rpforge', /^r/], ['reads', /^reads/], ['layout', /^layout/], ['plans', /^plans/], ['free', /^free/], ['then', /^then/],
    ['builds', /^builds/], ['own', /^own/], ['nui', /^n/], ['wired', /^wired/], ['checked', /^checked/], ['no', /^no$/],
    ['logos', /^logos/], ['copied', /^copied/], ['no2', /^no$/], ['extra', /^extra/], ['credits', /^credits/], ['rpforge2', /^r/]];
  const VOD = window.VO || null;
  const Q = cueTimes(VOD ? VOD.words : FALLBACK, CUES);
  const speech = makeSpeech(VOD, FALLBACK);

  // Shot boundaries: just before each shot's word, never before the shot
  // before it has landed.
  const T = {
    paste: Math.max(Q.paste - .25, Q.like_end + .1), read: Q.rpforge - .12, plan: Q.plans - .18,
    build: Q.then - .05, wire: Q.wired - .15, rules: Math.max(Q.no - .2, Q.checked + .35), end: Q.rpforge2 - .3,
  };

  let MARK, PARTS = [];
  const JS = [
    "const shop = document.getElementById('shop');",
    "window.addEventListener('message', (e) => {",
    "  if (e.data.action === 'open') render(e.data.items);",
    "  if (e.data.action === 'close') shop.hidden = true;",
    '});',
    'function post(name, data) {',
    "  return fetch('https://' + GetParentResourceName() + '/' + name, {",
    "    method: 'POST', body: JSON.stringify(data || {}),",
    '  });',
    '}',
    "document.getElementById('checkout').onclick = () => post('checkout', cart);",
    "document.getElementById('close').onclick = () => post('close');",
  ];
  const LUA = [
    "RegisterNUICallback('checkout', function(cart, cb)",
    "    TriggerServerEvent('shop:server:checkout', cart)",
    "    cb('ok')",
    'end)',
    '',
    "RegisterNUICallback('close', function(_, cb)",
    '    SetNuiFocus(false, false)',
    "    cb('ok')",
    'end)',
  ];
  let JS_TOK, LUA_TOK, JS_LEN;
  function init({ mark }) {
    MARK = mark; PARTS = splitLogo(mark);
    JS_TOK = JS.map(l => tokenize(l, 'js')); LUA_TOK = LUA.map(l => tokenize(l)); JS_LEN = codeLength(JS);
  }

  // ---------------------------------------------------------------- the shop UI
  // Drawn at (x, y) top-left, scale s, on a 1000×640 base. `brand` is what
  // the header says; `part(k)` (0..1) builds it region by region.
  const SHOP = { w: 1000, h: 640 };
  const VIOLET = '#8b5cf6', LILAC = '#a78bfa', CYAN = '#22d3ee';
  const ITEMS = [['Water', 'bottle', '#38bdf8'], ['Sandwich', 'sandwich', '#fbbf24'], ['Phone', 'phone', '#a78bfa'],
    ['Bandage', 'bandage', '#fb7185'], ['Radio', 'radio', '#34d399'], ['Flashlight', 'torch', '#facc15']];
  const REGIONS = {
    header: [0, 0, 1000, 96], logo: [18, 14, 340, 68], close: [902, 22, 56, 56], tabs: [18, 104, 600, 56],
    grid: [18, 164, 680, 456], cart: [702, 164, 280, 456], checkout: [728, 544, 228, 50],
  };
  function icon(c, kind, x, y, col) {
    c.save(); c.translate(x, y); c.fillStyle = col; c.strokeStyle = col; c.lineWidth = 4; c.lineJoin = 'round';
    if (kind === 'bottle') { rrect(c, -14, -20, 28, 50, 9); c.fill(); c.fillRect(-7, -32, 14, 12); c.fillStyle = 'rgba(255,255,255,.35)'; c.fillRect(-9, -8, 5, 26); }
    else if (kind === 'sandwich') { c.beginPath(); c.moveTo(-30, 18); c.lineTo(0, -26); c.lineTo(30, 18); c.closePath(); c.fill();
      c.fillStyle = '#34d399'; c.fillRect(-26, 8, 52, 6); c.fillStyle = '#fb7185'; c.fillRect(-24, 14, 48, 5); }
    else if (kind === 'phone') { rrect(c, -18, -30, 36, 60, 8); c.fill(); c.fillStyle = '#120c22'; rrect(c, -13, -23, 26, 42, 4); c.fill();
      c.fillStyle = col; c.beginPath(); c.arc(0, 25, 3, 0, TAU); c.fill(); }
    else if (kind === 'bandage') { c.rotate(-.6); rrect(c, -32, -12, 64, 24, 12); c.fill(); c.fillStyle = 'rgba(255,255,255,.55)'; rrect(c, -11, -10, 22, 20, 4); c.fill();
      c.fillStyle = col; for (const [dx, dy] of [[-4, -4], [4, -4], [-4, 4], [4, 4]]) { c.beginPath(); c.arc(dx, dy, 1.8, 0, TAU); c.fill(); } }
    else if (kind === 'radio') { rrect(c, -28, -16, 56, 38, 7); c.fill(); c.fillRect(14, -34, 4, 20);
      c.fillStyle = '#120c22'; c.beginPath(); c.arc(-10, 3, 9, 0, TAU); c.fill(); c.fillRect(6, -6, 14, 4); c.fillRect(6, 2, 14, 4); c.fillRect(6, 10, 14, 4); }
    else if (kind === 'torch') { c.beginPath(); c.moveTo(-30, -14); c.lineTo(-6, -8); c.lineTo(-6, 8); c.lineTo(-30, 14); c.closePath(); c.fill();
      rrect(c, -6, -8, 40, 16, 5); c.fill(); c.globalAlpha = .35; c.beginPath(); c.moveTo(-30, -14); c.lineTo(-60, -30); c.lineTo(-60, 30); c.lineTo(-30, 14); c.closePath(); c.fill(); }
    c.restore();
  }
  function logoGlyph(c, x, y, sz, brand) {
    c.save(); c.translate(x, y);
    const g = c.createLinearGradient(0, 0, sz, sz); g.addColorStop(0, VIOLET); g.addColorStop(1, CYAN);
    rrect(c, 0, 0, sz, sz, sz * .26); c.fillStyle = g; c.fill();
    c.fillStyle = '#fff';
    if (brand === 'ZEPHYRMART') {   // a lightning bolt
      c.beginPath(); c.moveTo(sz * .56, sz * .14); c.lineTo(sz * .26, sz * .56); c.lineTo(sz * .48, sz * .56); c.lineTo(sz * .4, sz * .88);
      c.lineTo(sz * .76, sz * .42); c.lineTo(sz * .53, sz * .42); c.closePath(); c.fill();
    } else {                        // a neutral storefront: awning and door
      c.fillRect(sz * .2, sz * .46, sz * .6, sz * .34); c.fillStyle = 'rgba(20,10,40,.85)'; c.fillRect(sz * .43, sz * .56, sz * .14, sz * .24);
      c.fillStyle = '#fff'; for (let i = 0; i < 4; i++) { c.beginPath(); c.arc(sz * (.27 + i * .155), sz * .4, sz * .078, 0, Math.PI); c.fill(); }
      c.fillRect(sz * .19, sz * .26, sz * .62, sz * .14);
    }
    c.restore();
  }
  function drawShop(c, x, y, s, { brand = 'ZEPHYRMART', watermark = true, part = () => 1, a = 1, hover = -1, t = 0 } = {}) {
    c.save(); c.globalAlpha *= a; c.translate(x, y); c.scale(s, s);
    const P = k => clamp(part(k));
    const pop = (k, fn) => { const p = P(k); if (p <= 0) return; c.save(); c.globalAlpha *= clamp(p * 2);
      const [rx, ry, rw, rh] = REGIONS[k] || [0, 0, SHOP.w, SHOP.h]; const sc = lerp(.9, 1, E.outBack(p));
      c.translate(rx + rw / 2, ry + rh / 2); c.scale(sc, sc); c.translate(-rx - rw / 2, -ry - rh / 2); fn(); c.restore(); };
    // Frame.
    pop('frame', () => {
      rrect(c, 0, 0, SHOP.w, SHOP.h, 22);
      const g = c.createLinearGradient(0, 0, 0, SHOP.h); g.addColorStop(0, '#171030'); g.addColorStop(1, '#0b0816');
      c.fillStyle = g; c.fill(); c.strokeStyle = 'rgba(167,139,250,.35)'; c.lineWidth = 2; c.stroke();
    });
    pop('header', () => {
      c.fillStyle = 'rgba(139,92,246,.10)'; c.save(); rrect(c, 0, 0, SHOP.w, 96, 22); c.clip(); c.fillRect(0, 0, SHOP.w, 96); c.restore();
      c.fillStyle = 'rgba(167,139,250,.25)'; c.fillRect(0, 96, SHOP.w, 1.5);
      logoGlyph(c, 28, 22, 52, brand);
      text(c, brand, 96, 62, { f: font(900, 32), fill: '#f2edff', track: 3 });
      rrect(c, 560, 28, 300, 40, 20); c.fillStyle = 'rgba(255,255,255,.06)'; c.fill(); c.strokeStyle = 'rgba(255,255,255,.1)'; c.lineWidth = 1.5; c.stroke();
      c.strokeStyle = 'rgba(255,255,255,.45)'; c.lineWidth = 2.5; c.beginPath(); c.arc(582, 46, 7, 0, TAU); c.moveTo(587, 51); c.lineTo(593, 57); c.stroke();
      text(c, 'Search items…', 602, 55, { f: font(500, 18, 'ui'), fill: 'rgba(255,255,255,.4)' });
      c.beginPath(); c.arc(930, 50, 22, 0, TAU); c.fillStyle = hover === 1 ? 'rgba(251,113,133,.35)' : 'rgba(255,255,255,.07)'; c.fill();
      c.strokeStyle = '#fff'; c.lineWidth = 3; c.lineCap = 'round'; c.beginPath(); c.moveTo(922, 42); c.lineTo(938, 58); c.moveTo(938, 42); c.lineTo(922, 58); c.stroke();
    });
    pop('tabs', () => {
      let tx = 28;
      ['Food', 'Drinks', 'Tools', 'Medical'].forEach((l, i) => {
        c.font = font(600, 19, 'ui'); const w = c.measureText(l).width + 40;
        rrect(c, tx, 112, w, 40, 20);
        if (i === 0) { const g = c.createLinearGradient(tx, 0, tx + w, 0); g.addColorStop(0, VIOLET); g.addColorStop(1, '#6d28d9'); c.fillStyle = g; }
        else c.fillStyle = 'rgba(255,255,255,.05)';
        c.fill(); text(c, l, tx + 20, 139, { f: font(600, 19, 'ui'), fill: i === 0 ? '#fff' : 'rgba(255,255,255,.6)' });
        tx += w + 12;
      });
    });
    ITEMS.forEach(([name, kind, col], i) => {
      const cx = 28 + (i % 3) * 228, cy = 172 + Math.floor(i / 3) * 228;
      const p = P('card' + i); if (p <= 0) return;
      c.save(); c.globalAlpha *= clamp(p * 2); const sc = lerp(.6, 1, E.outBack(p)); c.translate(cx + 102, cy + 106); c.scale(sc, sc); c.translate(-cx - 102, -cy - 106);
      rrect(c, cx, cy, 204, 212, 16); c.fillStyle = 'rgba(255,255,255,.045)'; c.fill(); c.strokeStyle = 'rgba(167,139,250,.22)'; c.lineWidth = 1.5; c.stroke();
      const g = c.createRadialGradient(cx + 102, cy + 70, 4, cx + 102, cy + 70, 56); g.addColorStop(0, `rgba(${hex(col)},.28)`); g.addColorStop(1, `rgba(${hex(col)},0)`);
      c.fillStyle = g; c.fillRect(cx, cy, 204, 140);
      icon(c, kind, cx + 102, cy + 72, col);
      text(c, name, cx + 102, cy + 150, { f: font(600, 20, 'ui'), fill: '#efeaff', align: 'center' });
      rrect(c, cx + 24, cy + 166, 156, 32, 16); c.fillStyle = 'rgba(139,92,246,.85)'; c.fill();
      text(c, 'Add to cart', cx + 102, cy + 188, { f: font(700, 15, 'ui'), fill: '#fff', align: 'center' });
      c.restore();
    });
    pop('cart', () => {
      rrect(c, 712, 172, 260, 440, 16); c.fillStyle = 'rgba(255,255,255,.035)'; c.fill(); c.strokeStyle = 'rgba(167,139,250,.22)'; c.lineWidth = 1.5; c.stroke();
      text(c, 'Cart', 734, 210, { f: font(800, 24), fill: '#f2edff' });
      [['Water', 'x2', '#38bdf8'], ['Sandwich', 'x1', '#fbbf24'], ['Bandage', 'x3', '#fb7185']].forEach(([n, q, col], i) => {
        const ry = 248 + i * 58; rrect(c, 730, ry, 224, 46, 12); c.fillStyle = 'rgba(255,255,255,.04)'; c.fill();
        c.fillStyle = col; c.beginPath(); c.arc(752, ry + 23, 8, 0, TAU); c.fill();
        text(c, n, 770, ry + 30, { f: font(600, 18, 'ui'), fill: '#e9e4ff' }); text(c, q, 940, ry + 30, { f: font(700, 18, 'ui'), fill: LILAC, align: 'right' });
      });
      c.fillStyle = 'rgba(255,255,255,.08)'; c.fillRect(732, 432, 220, 1.5);
      text(c, '6 items', 734, 470, { f: font(500, 18, 'ui'), fill: 'rgba(255,255,255,.55)' });
    });
    pop('checkout', () => {
      const [bx, by, bw, bh] = REGIONS.checkout;
      rrect(c, bx, by, bw, bh, 14); const g = c.createLinearGradient(bx, 0, bx + bw, 0); g.addColorStop(0, CYAN); g.addColorStop(1, VIOLET);
      c.fillStyle = g; c.fill(); if (hover === 0) { c.strokeStyle = '#fff'; c.lineWidth = 3; c.stroke(); }
      text(c, 'Checkout', bx + bw / 2, by + 33, { f: font(800, 21, 'ui'), fill: '#0b0816', align: 'center' });
    });
    if (watermark) text(c, '© zephyr scripts', 986, 630, { f: font(500, 15, 'ui'), fill: 'rgba(255,255,255,.32)', align: 'right' });
    c.restore();
  }
  const ALL = () => 1;
  // Where a shop-local point lands on screen for a shop drawn at (x, y, s).
  const at = (r, px, py) => [r.x + px * r.s, r.y + py * r.s];

  // The screenshot's rectangle over time: floating in the opener, flown into
  // the composer, opened up for the read, parked on the left for the plan.
  const R_OPEN = { x: 1000, y: 330, s: .8 }, R_THUMB = { x: 376, y: 502, s: .176 }, R_READ = { x: 385, y: 232, s: 1.15 }, R_PLAN = { x: 90, y: 380, s: .6 };
  function shotRect(t) {
    const lerpR = (a, b, p) => ({ x: lerp(a.x, b.x, p), y: lerp(a.y, b.y, p), s: lerp(a.s, b.s, p) });
    const toThumb = tw(t, T.paste - .1, Q.screenshot + .05, E.inOutQuint);
    const toRead = tw(t, T.read, T.read + .45, E.inOutQuint);
    const toPlan = tw(t, T.plan - .05, T.plan + .4, E.inOutQuint);
    let r = lerpR(R_OPEN, R_THUMB, toThumb);
    if (toRead > 0) r = lerpR(R_THUMB, R_READ, toRead);
    if (toPlan > 0) r = lerpR(R_READ, R_PLAN, toPlan);
    return r;
  }

  const IM = makeImpacts();

  // ---------------------------------------------------------------- shots
  // OPEN — the narrator; the UI materialises beside him and is captured.
  function shotOpen(c, t, sp) {
    const out = whip(t, T.paste);
    if (out >= 1) return;
    c.save(); c.translate(-1700 * out, 0);
    const up = tw(t, .05, .75, E.outExpo), b = fbm(t * .7, 3);
    Character.draw(c, { x: 520, y: 560 + (1 - up) * 520 + b * 4, scale: .84, time: t, ...sp, smile: .5,
      blink: blinkAt(t), turn: .35 + .1 * fbm(t * .4, 8), tilt: -.03 + .02 * b, look: [.9, -.05],
      rim: flicker(t, .2, .55), ledGlow: flicker(t, .35, .6), brow: tw(t, Q.like - .1, Q.like + .05) * (1 - tw(t, Q.like + .4, Q.like + .7)), bodyDx: b * 3 });
    { const g = c.createRadialGradient(1410, 560, 60, 1410, 560, 760);
      g.addColorStop(0, `rgba(5,5,10,${.8 * tw(t, .1, .6)})`); g.addColorStop(1, 'rgba(5,5,10,0)');
      c.fillStyle = g; c.fillRect(560, 0, W, H); }
    wordLine(c, [{ s: 'FOUND', t: Q.found - .05 }, { s: 'A', t: Q.found + .12 }, { s: 'UI', t: Q.ui - .05, fill: '#ff8a3d' },
      { s: 'YOU', t: Q.like - .3 }, { s: 'LIKE?', t: Q.like - .06 }], 1000, 250, t, { f: font(900, 70), track: -1, align: 'left' });
    c.restore();
  }
  // The screenshot itself (above the shots, so it can fly between them).
  function theScreenshot(c, t) {
    const show = tw(t, Q.ui - .12, Q.ui + .35);
    if (show <= 0 || t > T.build + .3) return;
    const r = shotRect(t);
    const outBuild = tw(t, T.build - .1, T.build + .25, E.inCubic);
    const a = (1 - outBuild);
    if (a <= 0) return;
    c.save();
    // Hologram reveal: a scan line wipes it in.
    const reveal = E.outCubic(show);
    c.beginPath(); c.rect(r.x - 20, r.y - 20, SHOP.w * r.s + 40, (SHOP.h * r.s + 40) * reveal); c.clip();
    // Drop shadow + frame for a captured screenshot.
    const cap = tw(t, Q.like - .02, Q.like + .1);
    if (cap > 0) { c.save(); c.globalAlpha = a * cap * lerp(1, .3, tw(t, Q.like + .4, Q.like + .9)); rrect(c, r.x - 10 * r.s / .8, r.y - 10 * r.s / .8, SHOP.w * r.s + 20 * r.s / .8, SHOP.h * r.s + 20 * r.s / .8, 18 * r.s / .8 + 2);
      c.fillStyle = 'rgba(240,240,245,.9)'; c.fill(); c.restore(); }
    drawShop(c, r.x, r.y, r.s, { a, t });
    if (reveal < 1) { c.save(); c.globalCompositeOperation = 'lighter'; c.fillStyle = 'rgba(167,139,250,.9)'; c.fillRect(r.x - 20, r.y + (SHOP.h * r.s + 40) * reveal - 23, SHOP.w * r.s + 40, 3); c.restore(); }
    c.restore();
    // Capture: a white flash in the frame, corner brackets snap in.
    const fl = tw(t, Q.like - .04, Q.like) * (1 - tw(t, Q.like, Q.like + .28));
    if (fl > 0) { c.save(); c.globalCompositeOperation = 'lighter'; c.fillStyle = `rgba(255,255,255,${.85 * fl})`; c.fillRect(r.x, r.y, SHOP.w * r.s, SHOP.h * r.s); c.restore(); }
    const br = tw(t, Q.like - .02, Q.like + .3, E.outExpo) * (1 - tw(t, T.paste - .2, T.paste));
    if (br > 0) {
      c.save(); c.strokeStyle = `rgba(255,255,255,${br})`; c.lineWidth = 5; c.lineCap = 'round';
      const pad = lerp(60, 16, br), x0 = r.x - pad, y0 = r.y - pad, x1 = r.x + SHOP.w * r.s + pad, y1 = r.y + SHOP.h * r.s + pad, L = 46;
      for (const [x, y, dx, dy] of [[x0, y0, 1, 1], [x1, y0, -1, 1], [x0, y1, 1, -1], [x1, y1, -1, -1]]) {
        c.beginPath(); c.moveTo(x, y + dy * L); c.lineTo(x, y); c.lineTo(x + dx * L, y); c.stroke(); }
      c.restore();
    }
  }

  // PASTE — Ctrl+V, the screenshot lands in the composer.
  const PX = 340, PY = 470, PW = 1240, PH = 236;
  const PROMPT = 'Rebuild this shop menu for ESX';
  function typed(t) { const t0 = Q.screenshot + .15, t1 = T.read - .25;
    return Math.floor(PROMPT.length * clamp(prog(t, t0, t1))); }
  function shotPaste(c, t) {
    const inP = whip(t, T.paste);
    const out = tw(t, T.read, T.read + .35, E.inCubic);
    if (inP <= 0 || out >= 1) return;
    c.save(); c.translate(1700 * (1 - inP), out * 260); c.globalAlpha = 1 - out;
    // Heading.
    wordLine(c, [{ s: 'Paste', t: Q.paste - .06 }, { s: 'a', t: Q.paste + .14 }, { s: 'screenshot.', t: Q.screenshot - .06, fill: '#ff8a3d' }],
      PX, 400, t, { f: font(800, 68), track: -1, align: 'left', gap: .1 });
    panel(c, PX, PY, PW, PH, { r: 26, glow: .35 * tw(t, Q.screenshot, Q.screenshot + .1) * (1 - tw(t, Q.screenshot + .3, Q.screenshot + .8)) });
    // The thumbnail's slot and caption (the screenshot itself is drawn on top by theScreenshot).
    const landed = tw(t, Q.screenshot, Q.screenshot + .2);
    c.save(); c.globalAlpha *= landed;
    text(c, 'shop.png', R_THUMB.x + 190, R_THUMB.y + 40, { f: font(600, 20, 'ui'), fill: '#e8e8f0' });
    text(c, '1.2 MB', R_THUMB.x + 190, R_THUMB.y + 68, { f: font(500, 18, 'ui'), fill: 'rgba(240,240,245,.5)' });
    c.restore();
    // Typed request.
    const n = typed(t);
    c.save(); c.font = font(500, 34, 'ui');
    const tx = R_THUMB.x + 330, ty = R_THUMB.y + 62, sofar = PROMPT.slice(0, n);
    if (n === 0 && landed > .5) { c.fillStyle = 'rgba(240,240,245,.32)'; c.fillText('Describe your script…', tx, ty); }
    c.fillStyle = '#f4f4f8'; c.fillText(sofar, tx, ty);
    if (landed > .5 && (t * 2.2) % 1 < .6) { c.fillStyle = '#ff8a3d'; c.fillRect(tx + c.measureText(sofar).width + 4, ty - 32, 3.5, 40); }
    c.restore();
    let x = PX + 36; const y = PY + PH - 72;
    x += chip(c, x, y, 'ESX', { col: '#60a5fa' }) + 14;
    x += chip(c, x, y, 'Plan', { col: '#34d399' }) + 14;
    chip(c, x, y, 'Generate', { col: '#a1a1aa', dot: false });
    sendButton(c, PX + PW - 70, PY + PH - 50, 34, 0);
    // Ctrl + V.
    const kc = tw(t, Q.paste - .15, Q.paste + .1, E.outBack) * (1 - tw(t, Q.screenshot + .2, Q.screenshot + .45));
    if (kc > 0) {
      const press = tw(t, Q.paste - .02, Q.paste + .04) * (1 - tw(t, Q.paste + .12, Q.paste + .22));
      [['Ctrl', 1240, 130], ['V', 1400, 84]].forEach(([l, kx, kw], i) => {
        c.save(); c.globalAlpha *= clamp(kc); c.translate(kx + kw / 2, 330 + (i ? press * 8 : press * 4)); c.scale(kc, kc);
        rrect(c, -kw / 2, -40, kw, 80, 14); c.fillStyle = '#1c1c26'; c.fill(); c.strokeStyle = 'rgba(255,255,255,.18)'; c.lineWidth = 2; c.stroke();
        rrect(c, -kw / 2, 32, kw, 10, 6); c.fillStyle = 'rgba(0,0,0,.5)'; c.fill();
        text(c, l, 0, 12, { f: font(800, 32), fill: '#f4f4f8', align: 'center' });
        c.restore();
      });
      c.save(); c.globalAlpha *= clamp(kc); text(c, '+', 1388, 342, { f: font(800, 34), fill: 'rgba(255,255,255,.5)', align: 'center' }); c.restore();
    }
    c.restore();
    ring(c, t, Q.screenshot, R_THUMB.x + 88, R_THUMB.y + 56, { r0: 40, r1: 220, dur: .5 });
  }

  // READ — region boxes snap onto the layout.
  const BOXES = [['header', 'header', 0], ['tabs', 'tabs', 1], ['grid', 'item grid · 3×2', 2], ['cart', 'cart', 3], ['close', 'close', 4]];
  const LABEL_Y = { close: 250, header: 330, tabs: 410, cart: 600, grid: 790 };
  function boxT(i) { return lerp(Q.reads - .05, Q.layout + .25, i / (BOXES.length - 1)); }
  function shotRead(c, t) {
    const inP = tw(t, T.read + .1, T.read + .5);
    const out = tw(t, T.plan + .2, T.plan + .5);
    if (inP <= 0 || out >= 1) return;
    c.save(); c.globalAlpha = 1 - out;
    wordLine(c, [{ s: 'READS', t: Q.reads - .06 }, { s: 'THE', t: Q.reads + .14 }, { s: 'LAYOUT', t: Q.layout - .06, fill: '#ff8a3d' }],
      W / 2, 160, t, { f: font(900, 80), track: -1 });
    c.restore();
    const r = shotRect(t);
    // Scan sweep down the screenshot.
    const sc = prog(t, Q.reads - .1, Q.layout + .4);
    if (sc > 0 && sc < 1) {
      const sy = r.y + sc * SHOP.h * r.s, sw = SHOP.w * r.s;
      c.save(); c.globalCompositeOperation = 'lighter';
      const g = c.createLinearGradient(0, sy - 80, 0, sy); g.addColorStop(0, 'rgba(255,140,60,0)'); g.addColorStop(1, 'rgba(255,140,60,.22)');
      c.fillStyle = g; c.fillRect(r.x, sy - 80, sw, 80); c.fillStyle = 'rgba(255,200,150,.9)'; c.fillRect(r.x, sy - 2, sw, 3); c.restore();
    }
    drawBoxes(c, t, r, (1 - out));
  }
  function drawBoxes(c, t, r, a) {
    BOXES.forEach(([k, label, i]) => {
      const p = tw(t, boxT(i), boxT(i) + .35, E.outExpo); if (p <= 0) return;
      const [bx, by, bw, bh] = REGIONS[k];
      const grow = lerp(40, 0, p);
      const x0 = r.x + bx * r.s - grow, y0 = r.y + by * r.s - grow, x1 = r.x + (bx + bw) * r.s + grow, y1 = r.y + (by + bh) * r.s + grow;
      c.save(); c.globalAlpha = a * clamp(p * 1.5);
      c.strokeStyle = '#ff8a3d'; c.lineWidth = 3; c.lineCap = 'round';
      const L = Math.min(28, (x1 - x0) / 3, (y1 - y0) / 3);
      for (const [x, y, dx, dy] of [[x0, y0, 1, 1], [x1, y0, -1, 1], [x0, y1, 1, -1], [x1, y1, -1, -1]]) {
        c.beginPath(); c.moveTo(x, y + dy * L); c.lineTo(x, y); c.lineTo(x + dx * L, y); c.stroke(); }
      c.fillStyle = 'rgba(255,138,61,.06)'; c.fillRect(x0, y0, x1 - x0, y1 - y0);
      if (r.s > .9 && LABEL_Y[k]) {   // labels in a column to the right, each on a leader line
        const ly = LABEL_Y[k], lx = r.x + SHOP.w * r.s + 40, ax = Math.min(x1, r.x + (bx + bw) * r.s), ay = (y0 + y1) / 2;
        const lp = tw(t, boxT(i) + .1, boxT(i) + .4, E.outCubic);
        c.strokeStyle = 'rgba(255,138,61,.7)'; c.lineWidth = 2; c.beginPath(); c.moveTo(ax, ay);
        const ex = lerp(ax, lx - 10, lp), ey = lerp(ay, ly, lp); c.lineTo(lerp(ax, lx - 30, lp), ey === ly ? ly : ey); c.lineTo(ex, ey); c.stroke();
        c.fillStyle = '#ff8a3d'; c.beginPath(); c.arc(ax, ay, 4, 0, TAU); c.fill();
        if (lp > .6) { c.font = font(700, 19, 'ui'); const lw = c.measureText(label).width + 22;
          c.globalAlpha *= clamp((lp - .6) * 2.5); rrect(c, lx, ly - 15, lw, 30, 7); c.fillStyle = '#ff8a3d'; c.fill();
          text(c, label, lx + 11, ly + 6, { f: font(700, 19, 'ui'), fill: '#1a0a02' }); }
      }
      c.restore();
    });
  }

  // PLAN — the plan streams beside the screenshot; FREE stamps onto it.
  const PLAN = [
    ['h', 'Look & feel'],
    ['b', '• Dark violet panel, rounded item cards, cyan checkout'],
    ['b', '• Header with search, category tabs, 3×2 item grid'],
    ['b', '• Cart on the right, close button top right'],
    ['b', '• Shop name: Corner Store — no names from the screenshot'],
    ['h', 'Files'],
    ['m', 'fxmanifest.lua · client.lua · server.lua'],
    ['m', 'html/index.html · html/style.css · html/app.js'],
  ];
  const PLAN_LEN = PLAN.reduce((s, [, l]) => s + l.length, 0);
  const CARDP = { x: 770, y: 180, w: 1060, h: 760 };
  function shotPlan(c, t) {
    const inP = tw(t, T.plan, T.plan + .45, E.outExpo);
    const out = tw(t, T.build - .12, T.build + .2, E.inCubic);
    if (inP <= 0 || out >= 1) return;
    // The screenshot stays as the reference, its boxes dimmed.
    drawBoxes(c, t, shotRect(t), .45 * (1 - out));
    c.save(); c.globalAlpha = 1 - out;
    const k = CARDP;
    c.translate((1 - inP) * 260 + out * 120, 0); c.translate(k.x + k.w / 2, k.y + k.h / 2); const sc = lerp(1, .9, out); c.scale(sc, sc); c.translate(-k.x - k.w / 2, -k.y - k.h / 2);
    panel(c, k.x, k.y, k.w, k.h, { r: 26 });
    text(c, 'Plan', k.x + 40, k.y + 66, { f: font(800, 40), fill: '#f4f4f8' });
    chip(c, k.x + 150, k.y + 34, 'Free', { col: '#34d399' });
    chip(c, k.x + 270, k.y + 34, 'from shop.png', { col: '#a78bfa' });
    text(c, 'Shop menu · ESX', k.x + 40, k.y + 128, { f: font(600, 28, 'ui'), fill: 'rgba(240,240,245,.85)' });
    // Stream.
    const shown = Math.floor(PLAN_LEN * clamp(prog(t, T.plan + .25, T.build - .45)));
    let n = 0, y = k.y + 190;
    for (const [kind, line] of PLAN) {
      const take = clamp(shown - n, 0, line.length); n += line.length;
      const f = kind === 'h' ? font(800, 26) : kind === 'm' ? font(400, 20, 'mono') : font(500, 23, 'ui');
      const col = kind === 'h' ? '#ff8a3d' : kind === 'm' ? '#c9c9d4' : '#e8e8f0';
      if (kind === 'h' && y > k.y + 200) y += 14;
      if (take > 0) text(c, line.slice(0, take), k.x + 40, y, { f, fill: col });
      if (take > 0 && take < line.length && t % .5 < .3) { c.font = f; c.fillStyle = '#ff8a3d'; c.fillRect(k.x + 44 + c.measureText(line.slice(0, take)).width, y - 22, 3, 26); }
      y += kind === 'h' ? 44 : 42;
    }
    // Buttons; the pointer heads for Generate.
    const by = k.y + k.h - 92;
    rrect(c, k.x + 40, by, 150, 56, 14); c.strokeStyle = 'rgba(255,255,255,.25)'; c.lineWidth = 2; c.stroke();
    text(c, 'Edit', k.x + 115, by + 37, { f: font(700, 22, 'ui'), fill: '#f4f4f8', align: 'center' });
    const clickT = T.build - .22, press = tw(t, clickT - .05, clickT) * (1 - tw(t, clickT + .02, clickT + .15));
    c.save(); c.translate(k.x + 320, by + 28); c.scale(1 - press * .08, 1 - press * .08);
    rrect(c, -110, -28, 220, 56, 14); const g = c.createLinearGradient(-110, 0, 110, 0); g.addColorStop(0, '#ffa04d'); g.addColorStop(1, '#ea580c'); c.fillStyle = g; c.fill();
    text(c, 'Generate', 0, 9, { f: font(800, 22, 'ui'), fill: '#fff', align: 'center' });
    c.restore();
    ring(c, t, clickT, k.x + 320, by + 28, { r0: 60, r1: 220, dur: .45 });
    const mv = tw(t, Q.free + .1, clickT - .05, E.inOutCubic);
    cursor(c, lerp(k.x + k.w - 60, k.x + 330, mv), lerp(k.y + k.h + 40, by + 34, mv), press, tw(t, Q.free, Q.free + .15));
    c.restore();
    // FREE stamp.
    const sp = prog(t, Q.free - .08, Q.free + .4);
    if (sp > 0 && out < 1) {
      const s = lerp(1.8, 1, E.spring(sp, 10, 6.5));
      c.save(); c.globalAlpha = clamp(sp * 6) * (1 - out); c.translate(k.x + k.w - 190, k.y + 120); c.rotate(-.14); c.scale(s, s);
      rrect(c, -130, -52, 260, 104, 18); c.lineWidth = 8; c.strokeStyle = '#34d399'; c.stroke();
      c.fillStyle = 'rgba(52,211,153,.12)'; c.fill();
      text(c, 'FREE', 0, 26, { f: font(900, 76), fill: '#34d399', align: 'center', track: 4 });
      c.restore();
      ring(c, t, Q.free + .02, k.x + k.w - 190, k.y + 120, { r0: 80, r1: 300, dur: .5, col: '52,211,153' });
    }
  }

  // BUILD + WIRE — app.js streams on the left while the UI assembles on the
  // right; then the code turns to client.lua and wires appear.
  const CODEP = { x: 80, y: 220, w: 800, h: 610 };
  const R_UI = { x: 920, y: 270, s: .9 };
  function uiPart(t) {
    const a = T.build + .25, b = T.wire - .1;
    const order = ['frame', 'header', 'tabs', 'card0', 'card1', 'card2', 'card3', 'card4', 'card5', 'cart', 'checkout'];
    return k => { const i = order.indexOf(k); if (i < 0) return 1; const ti = lerp(a, b, i / order.length); return tw(t, ti, ti + .3); };
  }
  function shotBuild(c, t) {
    const inP = tw(t, T.build, T.build + .45, E.outExpo);
    const out = whip(t, T.rules);
    if (inP <= 0 || out >= 1) return;
    c.save(); c.translate(-1700 * out, 0);
    const wireP = tw(t, T.wire - .1, T.wire + .2);
    // Heading: YOUR OWN NUI → WIRED UP & CHECKED.
    c.save(); c.globalAlpha = 1 - wireP;
    wordLine(c, [{ s: 'YOUR', t: Q.own - .22 }, { s: 'OWN', t: Q.own - .06 }, { s: 'NUI', t: Q.nui - .06, fill: '#ff8a3d' }],
      W / 2, 150, t, { f: font(900, 80), track: -1 });
    c.restore();
    c.save(); c.globalAlpha = wireP;
    wordLine(c, [{ s: 'WIRED', t: Q.wired - .06 }, { s: 'UP', t: Q.wired + .2 }, { s: '&', t: Q.checked - .2 }, { s: 'CHECKED', t: Q.checked - .06, fill: '#34d399' }],
      W / 2, 150, t, { f: font(900, 80), track: -1 });
    c.restore();
    // Code panel.
    const k = CODEP, sc = lerp(1.2, 1, inP);
    c.save(); c.globalAlpha = clamp(inP * 1.5); c.translate(k.x + k.w / 2, k.y + k.h / 2); c.scale(sc, sc); c.translate(-k.x - k.w / 2, -k.y - k.h / 2);
    panel(c, k.x, k.y, k.w, k.h, { r: 24 });
    const tabs = ['client.lua', 'server.lua', 'html/index.html', 'html/app.js'];
    let tx = k.x + 22; c.save(); c.font = font(500, 18, 'mono');
    tabs.forEach((name, i) => {
      const active = wireP > .5 ? i === 0 : i === 3;
      const w = c.measureText(name).width + 36;
      rrect(c, tx, k.y + 16, w, 38, 10); c.fillStyle = active ? 'rgba(249,115,22,.16)' : 'rgba(255,255,255,.04)'; c.fill();
      if (active) { c.strokeStyle = 'rgba(249,115,22,.6)'; c.lineWidth = 1.5; c.stroke(); }
      c.fillStyle = active ? '#ffd2b0' : '#9a9aab'; c.textBaseline = 'middle'; c.fillText(name, tx + 18, k.y + 36);
      tx += w + 8;
    });
    c.restore();
    c.fillStyle = 'rgba(255,255,255,.06)'; c.fillRect(k.x, k.y + 70, k.w, 1.5);
    const s0 = T.build + .3, s1 = T.wire - .2;
    if (wireP < 1) {
      const shown = Math.floor(JS_LEN * clamp(prog(t, s0, s1)));
      drawCode(c, JS_TOK, k.x + 66, k.y + 122, { shown: t < s1 ? shown : 1e9, now: t, size: 15.5, lh: 40, alpha: 1 - wireP });
    }
    if (wireP > 0) {
      const hot = LUA.map((_, i) => i === 0 ? wire(t, 0).arrive : i === 5 ? wire(t, 1).arrive : 0);
      const ticks = LUA.map((_, i) => i === 0 ? tw(t, wire(t, 0).at, wire(t, 0).at + .2) : i === 5 ? tw(t, wire(t, 1).at, wire(t, 1).at + .2) : 0);
      drawCode(c, LUA_TOK, k.x + 92, k.y + 132, { size: 19, lh: 46, alpha: wireP, hot, ticks });
    }
    c.restore();
    // Checks, under the UI they were run on.
    ['NUI wiring', 'Lua compiles', 'Security scan'].forEach((l, i) => {
      const q = tw(t, Q.checked - .1 + i * .08, Q.checked + .2 + i * .08, E.outBack); if (q <= 0) return;
      c.save(); c.globalAlpha *= clamp(q); c.translate(0, (1 - q) * 16);
      chip(c, R_UI.x + 10 + [0, 210, 440][i], R_UI.y + SHOP.h * R_UI.s + 26, l, { col: '#34d399', f: font(600, 21, 'ui'), h: 46 });
      c.restore();
    });
    // The UI assembling.
    const part = uiPart(t);
    const hover = wire(t, 0).p > 0 && wire(t, 0).p < 1 ? 0 : wire(t, 1).p > 0 && wire(t, 1).p < 1 ? 1 : -1;
    drawShop(c, R_UI.x, R_UI.y, R_UI.s, { brand: 'CORNER STORE', watermark: false, part, hover, t });
    // Construction sparks as each card lands.
    for (let i = 0; i < 6; i++) { const ti = lerp(T.build + .25, T.wire - .1, (3 + i) / 11) + .1;
      const [px, py] = at(R_UI, 28 + (i % 3) * 228 + 102, 172 + Math.floor(i / 3) * 228 + 106);
      sparks(c, t, ti, px, py, { n: 10, sp: 500, spread: TAU, life: .35, g: 400, seed: 60 + i, size: 2 }); }
    // Wires: UI button → its Lua callback.
    for (let i = 0; i < 2; i++) drawWire(c, t, i);
    c.restore();
  }
  // Wire i: 0 = Checkout → RegisterNUICallback('checkout'), 1 = close → ('close').
  function wire(t, i) {
    const t0 = i === 0 ? Q.wired - .05 : Q.wired + .3, dur = .45;
    return { p: prog(t, t0, t0 + dur), at: t0 + dur, arrive: tw(t, t0 + dur - .05, t0 + dur + .15) * (1 - tw(t, T.rules - .3, T.rules)) };
  }
  function drawWire(c, t, i) {
    const w = wire(t, i); if (w.p <= 0) return;
    const [rx, ry] = i === 0 ? at(R_UI, REGIONS.checkout[0] + 10, REGIONS.checkout[1] + 25) : at(R_UI, 930, 50);
    const ly = CODEP.y + 132 + (i === 0 ? 0 : 5) * 46 - 7, lx = CODEP.x + 92 + (i === 0 ? 31 : 28) * 11.5;
    const B = u => { const v = 1 - u;   // cubic bezier
      return [v ** 3 * rx + 3 * v * v * u * (rx - 220) + 3 * v * u * u * (lx + 260) + u ** 3 * lx,
              v ** 3 * ry + 3 * v * v * u * ry + 3 * v * u * u * ly + u ** 3 * ly]; };
    const p = E.inOutCubic(w.p);
    c.save(); c.globalCompositeOperation = 'lighter'; c.lineCap = 'round';
    for (const [lw, col] of [[10, 'rgba(255,138,61,.18)'], [3.5, 'rgba(255,190,130,.95)']]) {
      c.strokeStyle = col; c.lineWidth = lw; c.beginPath();
      for (let k = 0; k <= 40; k++) { const [x, y] = B(p * k / 40); k ? c.lineTo(x, y) : c.moveTo(x, y); }
      c.stroke();
    }
    const [hx, hy] = B(p); c.fillStyle = '#fff'; c.beginPath(); c.arc(hx, hy, 6, 0, TAU); c.fill();
    c.fillStyle = 'rgba(255,190,130,.9)'; c.beginPath(); c.arc(rx, ry, 7, 0, TAU); c.fill();
    c.restore();
    if (w.p >= 1) ring(c, t, w.at, lx, ly, { r0: 10, r1: 90, dur: .4, col: '52,211,153', w: 4 });
  }

  // RULES — the logo struck out, the neutral name kept; +0 credits.
  const HDR = { x: 120, y1: 330, y2: 610, s: .8 };
  function header(c, x, y, s, brand) {
    c.save(); c.beginPath(); c.rect(x, y, SHOP.w * s, 96 * s); c.clip();
    drawShop(c, x, y, s, { brand, watermark: false, part: k => (k === 'frame' || k === 'header') ? 1 : 0 });
    c.restore();
    c.save(); c.strokeStyle = 'rgba(167,139,250,.35)'; c.lineWidth = 2; rrect(c, x, y, SHOP.w * s, 96 * s, 14); c.stroke(); c.restore();
  }
  const THUMB = { x: 1000, y: 700, s: .2 };
  function shotRules(c, t) {
    const inW = whip(t, T.rules);
    const out = tw(t, T.end - .05, T.end + .25, E.inCubic);
    if (inW <= 0 || out >= 1) return;
    c.save(); c.translate(1700 * (1 - inW), 0); c.globalAlpha = 1 - out;
    chip(c, HDR.x, HDR.y1 - 64, 'screenshot', { col: '#a1a1aa', dot: false, f: font(700, 20, 'ui'), h: 40 });
    header(c, HDR.x, HDR.y1, HDR.s, 'ZEPHYRMART');
    // The strike: a hot line slashes across the logo and the name.
    const st = tw(t, Q.logos - .05, Q.logos + .25, E.outCubic);
    if (st > 0) {
      const [x0, y0] = [HDR.x + 10, HDR.y1 + 62], [x1, y1] = [HDR.x + 380 * HDR.s, HDR.y1 + 14];
      c.save(); c.globalCompositeOperation = 'lighter'; c.lineCap = 'round';
      for (const [lw, col] of [[16, 'rgba(255,80,60,.25)'], [6, 'rgba(255,110,80,1)']]) {
        c.strokeStyle = col; c.lineWidth = lw; c.beginPath(); c.moveTo(x0, y0); c.lineTo(lerp(x0, x1, st), lerp(y0, y1, st)); c.stroke(); }
      c.restore();
      const q = tw(t, Q.logos + .1, Q.logos + .4, E.outBack);
      if (q > 0) { c.save(); c.globalAlpha *= clamp(q); chip(c, HDR.x + 170, HDR.y1 - 64, 'logo & name not copied', { col: '#fb7185', f: font(700, 20, 'ui'), h: 40 }); c.restore(); }
    }
    const kept = tw(t, Q.copied - .1, Q.copied + .25, E.outExpo);
    c.save(); c.globalAlpha *= clamp(kept * 2); c.translate(0, (1 - kept) * 30);
    chip(c, HDR.x, HDR.y2 - 64, 'your build', { col: '#34d399', dot: false, f: font(700, 20, 'ui'), h: 40 });
    header(c, HDR.x, HDR.y2, HDR.s, 'CORNER STORE');
    check(c, HDR.x + 186, HDR.y2 - 44, 30, tw(t, Q.copied, Q.copied + .25), '#34d399', 5);
    c.restore();
    // Type.
    riseText(c, 'No logos copied.', THUMB.x, 470, t, Q.no - .06, { f: font(800, 64), track: -1, fill: 'rgba(244,244,248,.92)', stagger: .014 });
    if (t > Q.no2 - .06) {
      const p = prog(t, Q.no2 - .06, Q.no2 + .4), s = lerp(1.25, 1, E.spring(p, 9, 6));
      c.save(); c.translate(THUMB.x, 600); c.scale(s, s); c.globalAlpha *= clamp(p * 5);
      c.font = font(900, 84); c.letterSpacing = '-2px';
      const g = c.createLinearGradient(0, -80, 800, 0); g.addColorStop(0, '#ffb066'); g.addColorStop(.5, '#f97316'); g.addColorStop(1, '#ef4444');
      c.fillStyle = g; c.fillText('No extra credits.', 0, 0); c.restore();
    }
    c.restore();
    // The screenshot thumbnail with its +0 tag — it flies on into the end card.
    thumb(c, t);
  }
  function thumbPose(t) {
    const go = tw(t, T.end - .02, T.end + .32, E.inOutQuint);
    const inW = whip(t, T.rules);
    return { x: lerp(THUMB.x + 1700 * (1 - inW) + 100, W / 2, go), y: lerp(THUMB.y + 64, 380, go), s: lerp(THUMB.s, .12, go), go };
  }
  function thumb(c, t) {
    const q = tw(t, Q.credits - .1, Q.credits + .25, E.outBack);
    if (q <= 0 || t > T.end + .3) return;
    const p = thumbPose(t), fade = 1 - tw(t, T.end + .1, T.end + .3);
    c.save(); c.globalAlpha = clamp(q) * fade; c.translate(p.x, p.y); c.scale(lerp(.6, 1, clamp(q)), lerp(.6, 1, clamp(q)));
    const w = SHOP.w * p.s, h = SHOP.h * p.s;
    drawShop(c, -w / 2, -h / 2, p.s, { t });
    if (p.go < .3) chip(c, w / 2 + 16, -22, '+0 credits', { col: '#34d399', f: font(800, 22, 'ui'), h: 44, a: 1 - p.go * 3 });
    c.restore();
  }

  function shotEnd(c, t) {
    if (t < T.end - .02) return;
    const p = thumbPose(t);
    endCard(c, t, { start: T.end, hit: Q.rpforge2 + .04, from: { x: p.x, y: p.y, w: SHOP.w * p.s * .6 }, mark: MARK, parts: PARTS });
  }

  // ---------------------------------------------------------------- frame
  function camera(t) {
    const z = lerp(1.0, 1.1, tw(t, 0, T.paste, E.outCubic)) + .04 * tw(t, T.end, 15, E.outCubic);
    const x = t * 22 + 380 * whip(t, T.paste) + 320 * whip(t, T.rules) - 200 * tw(t, T.end - .2, T.end + .4, E.inOutCubic);
    const focus = clamp(tw(t, T.paste - .1, T.paste + .3) - tw(t, T.end + .1, T.end + .6) * .3);
    return { zoom: z, x, y: 0, focus, dim: .42 * focus };
  }
  function draw(c, t) {
    const sp = speech(t);
    const [sx, sy] = IM.shake(t);
    c.save(); c.translate(sx, sy);
    const cam = camera(t);
    City.draw(c, t, cam);
    City.rain(c, t, lerp(.9, .35, cam.focus), cam.x);
    shotOpen(c, t, sp);
    shotPaste(c, t);
    theScreenshot(c, t);
    shotRead(c, t);
    shotPlan(c, t);
    shotBuild(c, t);
    shotRules(c, t);
    shotEnd(c, t);
    bubble(c, t, sp, T.paste + .02, T.end - .12);
    City.bokeh(c, t, lerp(.7, .35, cam.focus), cam.x);
    c.restore();
    eyeOpen(c, t);
  }

  // Events for the soundtrack, on the same clock as the picture.
  function sfx() {
    return [
      { t: 0, k: 'open' }, { t: Q.ui - .12, k: 'swipe' }, { t: Q.like - .02, k: 'shutter' },
      { t: T.paste - .2, k: 'whoosh' }, { t: Q.paste - .02, k: 'click' }, { t: Q.screenshot - .02, k: 'pop' },
      ...keyClicks(typed, Q.screenshot, T.read),
      { t: T.read, k: 'whoosh-soft' }, { t: Q.reads - .1, k: 'scan', d: Q.layout + .5 - Q.reads },
      ...BOXES.map(([, , i]) => ({ t: boxT(i), k: 'badge' })),
      { t: T.plan + .25, k: 'stream', d: T.build - .7 - T.plan }, { t: Q.free - .06, k: 'stamp' },
      { t: T.build - .22, k: 'click' }, { t: T.build, k: 'zoom-hit' }, { t: T.build + .3, k: 'stream', d: T.wire - T.build - .5 },
      ...[0, 1].map(i => ({ t: wire(0, i).at - .45, k: 'zap' })), { t: Q.checked - .05, k: 'success' },
      { t: T.rules - .2, k: 'whoosh' }, { t: Q.logos - .05, k: 'slash' }, { t: Q.no2 - .06, k: 'slam-soft' }, { t: Q.credits - .1, k: 'coin' },
      { t: T.end - .05, k: 'riser', d: Q.rpforge2 - T.end }, { t: Q.rpforge2 + .04, k: 'logo-hit' },
    ];
  }

  IM.add(Q.like, 7); IM.add(Q.screenshot, 4); IM.add(Q.free, 8); IM.add(T.build, 5); IM.add(Q.logos, 6); IM.add(Q.no2, 6); IM.add(Q.rpforge2 + .04, 12, .4);
  const samples = makeSamples([[T.paste - .25, T.paste + .25, 12], [T.paste - .1, Q.screenshot + .1, 6], [T.read, T.read + .5, 8],
    [T.plan - .05, T.plan + .45, 8], [Q.free - .1, Q.free + .2, 6], [T.build - .12, T.build + .45, 8], [T.rules - .25, T.rules + .25, 12],
    [T.end - .05, T.end + .45, 6], [Q.rpforge2 - .2, Q.rpforge2 + .3, 5]]);
  const post = makePost(IM, [T.paste, T.rules]);
  const music = { drums: T.read, hit: Q.rpforge2 + .04, pulse: Q.paste - .3 };

  return { init, draw, samples, post, sfx, music, Q, T };
})();
window.SFX_EVENTS = Shots.sfx();
