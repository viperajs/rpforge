/**
 * Episode 3, Design mode. The window is the product's own (from the owner's
 * screen recording): the Design mode panel with the design's description and
 * its instructions, a Use page / Edit switch, Undo, New design, and the
 * design on a phone on a grid canvas. The words on screen and in the voice
 * are the panel's own: use the page like in the game; switch to Edit, click
 * something and say what to change in the box next to it, Enter sends it;
 * every change is a new version — Undo is free.
 *
 *   OPEN      "Want your UI just right?"            narrator; a grey, unfinished phone app
 *   DESIGN    "Open Design mode, describe the app," the window; the description types; the app builds
 *   USE       "and use it like in the game."        Use page: a tap takes a car out
 *   EDIT      "Click anything, say what to change,"  Edit: click a button, "make the buttons orange"
 *   MORPH     "and watch it update."                the buttons turn orange; checks pass; v2
 *   VERSIONS  "Every change is a new version,"      a search bar is asked for and lands: v3
 *   UNDO      "and Undo is free."                   Undo: back to v2, v3 kept in the strip
 *   END       "RP Forge."                           the phone becomes the logo
 *
 * The example app is a garage app, not the recording's casino: gambling
 * imagery is restricted in ads on most platforms, even with fake money.
 */
const Shots = (() => {
  // ---------------------------------------------------------------- timing
  const FALLBACK = fallbackWords([
    ['Want', .28, .46], ['your', .46, .6], ['UI', .6, .95], ['just', .95, 1.18], ['right?', 1.18, 1.55],
    ['Open', 1.85, 2.1], ['Design', 2.1, 2.45], ['mode,', 2.45, 2.85], ['describe', 2.95, 3.4], ['the', 3.4, 3.5], ['app,', 3.5, 3.9],
    ['and', 4.0, 4.1], ['use', 4.1, 4.3], ['it', 4.3, 4.38], ['like', 4.38, 4.58], ['in', 4.58, 4.66], ['the', 4.66, 4.76], ['game.', 4.76, 5.2],
    ['Click', 5.5, 5.8], ['anything,', 5.8, 6.3], ['say', 6.4, 6.6], ['what', 6.6, 6.75], ['to', 6.75, 6.85], ['change,', 6.85, 7.3],
    ['and', 7.35, 7.45], ['watch', 7.45, 7.7], ['it', 7.7, 7.8], ['update.', 7.8, 8.4],
    ['Every', 8.75, 9.05], ['change', 9.05, 9.4], ['is', 9.4, 9.5], ['a', 9.5, 9.56], ['new', 9.56, 9.8], ['version,', 9.8, 10.35],
    ['and', 10.45, 10.55], ['Undo', 10.55, 10.95], ['is', 10.95, 11.05], ['free.', 11.05, 11.6], ['RP', 12.1, 12.4], ['Forge.', 12.4, 12.9],
  ]);
  const CUES = [['want', /^want/], ['ui', /^(ui|u)$/], ['right', /^right/], ['open', /^open/], ['design', /^design/], ['describe', /^describe/],
    ['app', /^app/], ['use', /^use/], ['game', /^game/], ['click', /^click/], ['anything', /^anything/], ['say', /^say/], ['change', /^change/],
    ['watch', /^watch/], ['update', /^update/], ['every', /^every/], ['change2', /^change/], ['version', /^version/], ['undo', /^undo/],
    ['free', /^free/], ['rpforge2', /^r/]];
  const VOD = window.VO || null;
  const Q = cueTimes(VOD ? VOD.words : FALLBACK, CUES);
  const speech = makeSpeech(VOD, FALLBACK);

  // Shot boundaries: just before each shot's word, never before the shot
  // before it has landed.
  const T = {
    design: Math.max(Q.open - .25, Q.right_end + .1), use: Q.use - .2, edit: Q.click - .25, morph: Q.watch - .05,
    versions: Q.every - .2, undo: Q.undo - .15, end: Q.rpforge2 - .3,
  };

  let MARK, PARTS = [];
  function init({ mark }) { MARK = mark; PARTS = splitLogo(mark); }

  // ---------------------------------------------------------------- the phone app
  // A garage app on a 390×780 base. st: build(k) 0..1 per element, accent
  // 0 (blue) → 1 (orange), search 0..1 (the v3 search bar), out 0..1 (the
  // pickup taken out), grey 0..1 (the unfinished draft of the opener),
  // outline: [id, p] the Edit selection, hover: id.
  const PH = { w: 390, h: 780 };
  const CARS = [['Sports coupe', 'RPF 042', '#f87171'], ['Pickup truck', 'TRK 551', '#60a5fa'], ['Muscle car', 'MSC 808', '#fbbf24']];
  const BLUE = [59, 130, 246], ORANGE = [249, 115, 22];
  function boxes(st) {
    const so = 52 * (st.search || 0);
    const b = { header: [18, 54, 354, 58], search: [18, 120, 354, 40], tabs: [18, 124 + so, 354, 40], footer: [18, 712, 354, 40] };
    CARS.forEach((_, i) => { b['card' + i] = [18, 178 + so + i * 132, 354, 120]; b['btn' + i] = [254, 178 + so + i * 132 + 68, 104, 38]; });
    return b;
  }
  function carIcon(c, x, y, col, kind) {
    c.save(); c.translate(x, y); c.fillStyle = col;
    c.beginPath();
    if (kind === 1) { c.moveTo(-30, 10); c.lineTo(-30, -2); c.lineTo(-8, -2); c.lineTo(-4, -16); c.lineTo(12, -16); c.lineTo(16, -2); c.lineTo(30, -2); c.lineTo(30, 10); }
    else { c.moveTo(-32, 10); c.lineTo(-32, 0); c.quadraticCurveTo(-26, -4, -16, -6); c.lineTo(-8, -15); c.quadraticCurveTo(4, -18, 14, -14);
      c.lineTo(24, -5); c.quadraticCurveTo(32, -3, 32, 4); c.lineTo(32, 10); }
    c.closePath(); c.fill();
    c.fillStyle = '#0b1118';
    for (const wx of [-18, 18]) { c.beginPath(); c.arc(wx, 10, 7.5, 0, TAU); c.fill(); }
    c.fillStyle = 'rgba(255,255,255,.75)'; for (const wx of [-18, 18]) { c.beginPath(); c.arc(wx, 10, 3, 0, TAU); c.fill(); }
    c.restore();
  }
  function drawPhone(c, x, y, s, st = {}) {
    const P = k => clamp(st.build ? st.build(k) : 1);
    const grey = st.grey || 0, acc = mix3(BLUE, ORANGE, clamp(st.accent || 0)).map(Math.round);
    const accent = grey > .5 ? 'rgb(90,96,110)' : `rgb(${acc})`;
    const B = boxes(st);
    c.save(); c.translate(x, y); c.scale(s, s);
    // Frame.
    rrect(c, 0, 0, PH.w, PH.h, 54); c.fillStyle = '#05070a'; c.fill();
    c.lineWidth = 3; c.strokeStyle = 'rgba(255,255,255,.14)'; c.stroke();
    rrect(c, 8, 8, PH.w - 16, PH.h - 16, 47); const sg = c.createLinearGradient(0, 0, 0, PH.h); sg.addColorStop(0, grey > .5 ? '#15171c' : '#0f1720'); sg.addColorStop(1, '#0a0f15');
    c.fillStyle = sg; c.fill();
    c.save(); rrect(c, 8, 8, PH.w - 16, PH.h - 16, 47); c.clip();
    rrect(c, 140, 18, 110, 28, 14); c.fillStyle = '#000'; c.fill();
    text(c, '23:06', 40, 38, { f: font(700, 15, 'ui'), fill: '#e8e8f0' });
    c.fillStyle = '#e8e8f0'; for (let i = 0; i < 4; i++) c.fillRect(318 + i * 5, 36 - i * 3, 3, 4 + i * 3); rrect(c, 342, 27, 24, 12, 3); c.fill();
    const pop = (k, fn) => { const p = P(k); if (p <= 0) return; const [bx, by, bw, bh] = B[k] || [0, 0, PH.w, PH.h];
      c.save(); c.globalAlpha *= clamp(p * 2); const sc = lerp(.92, 1, E.outBack(p)); c.translate(bx + bw / 2, by + bh / 2); c.scale(sc, sc); c.translate(-bx - bw / 2, -by - bh / 2); fn(bx, by, bw, bh); c.restore(); };
    // Header.
    pop('header', (bx, by) => {
      rrect(c, bx + 4, by + 6, 46, 46, 13); const g = c.createLinearGradient(bx, by, bx + 46, by + 46);
      g.addColorStop(0, grey > .5 ? '#5a606e' : `rgb(${acc})`); g.addColorStop(1, grey > .5 ? '#3a3f4a' : `rgb(${mix3(acc, [20, 20, 30], .45).map(Math.round)})`); c.fillStyle = g; c.fill();
      carIcon(c, bx + 27, by + 30, '#fff', 0);
      text(c, 'Garage', bx + 64, by + 30, { f: font(800, 24), fill: grey > .5 ? '#b0b4bd' : '#f4f4f8' });
      text(c, '3 vehicles · nearest 240 m', bx + 64, by + 50, { f: font(500, 13, 'ui'), fill: 'rgba(255,255,255,.5)' });
      c.strokeStyle = 'rgba(255,255,255,.5)'; c.lineWidth = 2.5; c.lineCap = 'round'; c.beginPath(); c.moveTo(bx + 330, by + 20); c.lineTo(bx + 344, by + 34); c.moveTo(bx + 344, by + 20); c.lineTo(bx + 330, by + 34); c.stroke();
    });
    // Search bar (v3).
    const se = clamp(st.search || 0);
    if (se > 0) { const [bx, by, bw, bh] = B.search; c.save(); c.globalAlpha *= se; c.beginPath(); c.rect(bx - 4, by - 4, bw + 8, (bh + 8) * se); c.clip();
      rrect(c, bx, by, bw, bh, 12); c.fillStyle = 'rgba(255,255,255,.06)'; c.fill(); c.strokeStyle = `rgba(${acc},.45)`; c.lineWidth = 1.5; c.stroke();
      c.strokeStyle = 'rgba(255,255,255,.5)'; c.lineWidth = 2.5; c.beginPath(); c.arc(bx + 22, by + 19, 7, 0, TAU); c.moveTo(bx + 27, by + 24); c.lineTo(bx + 32, by + 29); c.stroke();
      text(c, 'Search plates…', bx + 42, by + 26, { f: font(500, 15, 'ui'), fill: 'rgba(255,255,255,.4)' }); c.restore(); }
    // Tabs.
    pop('tabs', (bx, by) => {
      let tx = bx; ['Cars', 'Bikes', 'Boats'].forEach((l, i) => { c.font = font(700, 15, 'ui'); const w = c.measureText(l).width + 34;
        rrect(c, tx, by + 4, w, 32, 16); c.fillStyle = i === 0 ? accent : 'rgba(255,255,255,.06)'; c.fill();
        text(c, l, tx + 17, by + 25, { f: font(700, 15, 'ui'), fill: i === 0 ? '#fff' : 'rgba(255,255,255,.6)' }); tx += w + 8; });
    });
    // Cards.
    CARS.forEach(([name, plate, col], i) => pop('card' + i, (bx, by, bw, bh) => {
      rrect(c, bx, by, bw, bh, 18); c.fillStyle = 'rgba(255,255,255,.045)'; c.fill(); c.strokeStyle = 'rgba(255,255,255,.08)'; c.lineWidth = 1.5; c.stroke();
      rrect(c, bx + 14, by + 16, 84, 60, 14); c.fillStyle = grey > .5 ? 'rgba(120,125,135,.15)' : `rgba(${hex(col)},.14)`; c.fill();
      carIcon(c, bx + 56, by + 50, grey > .5 ? '#6b7280' : col, i === 1 ? 1 : 0);
      text(c, name, bx + 112, by + 38, { f: font(700, 18, 'ui'), fill: grey > .5 ? '#9ca3af' : '#f0f0f5' });
      rrect(c, bx + 112, by + 50, 82, 24, 6); c.fillStyle = '#f5f1e0'; c.fill();
      text(c, plate, bx + 153, by + 68, { f: font(700, 14, 'mono'), fill: '#1b2230', align: 'center' });
      const out = i === 1 ? clamp(st.out || 0) : 0;
      const pillCol = out > .5 ? [251, 191, 36] : [52, 211, 153];
      rrect(c, bx + 112, by + 84, 74, 22, 11); c.fillStyle = `rgba(${pillCol},.16)`; c.fill();
      c.fillStyle = `rgb(${pillCol})`; c.beginPath(); c.arc(bx + 124, by + 95, 4, 0, TAU); c.fill();
      text(c, out > .5 ? 'Out' : 'Stored', bx + 133, by + 100, { f: font(700, 13, 'ui'), fill: `rgb(${pillCol})` });
      // The action button.
      const [kx, ky, kw, kh] = B['btn' + i];
      const sweep = st.sweep ? st.sweep(i) : 0;
      rrect(c, kx, ky, kw, kh, 12); c.fillStyle = out > .5 ? 'rgba(255,255,255,.08)' : accent; c.fill();
      if (sweep > 0 && sweep < 1) { c.save(); rrect(c, kx, ky, kw, kh, 12); c.clip(); c.globalCompositeOperation = 'lighter';
        const sx = lerp(kx - 40, kx + kw + 40, sweep), g = c.createLinearGradient(sx - 30, 0, sx + 30, 0);
        g.addColorStop(0, 'rgba(255,255,255,0)'); g.addColorStop(.5, 'rgba(255,230,200,.8)'); g.addColorStop(1, 'rgba(255,255,255,0)');
        c.fillStyle = g; c.fillRect(kx, ky, kw, kh); c.restore(); }
      text(c, out > .5 ? 'On its way' : 'Take out', kx + kw / 2, ky + 25, { f: font(700, 15, 'ui'), fill: out > .5 ? 'rgba(255,255,255,.6)' : '#fff', align: 'center' });
    }));
    pop('footer', (bx, by) => {
      c.fillStyle = 'rgba(255,255,255,.06)'; c.fillRect(bx, by - 6, 354, 1.5);
      text(c, 'Tap a vehicle to see where it is', bx + 177, by + 24, { f: font(500, 14, 'ui'), fill: 'rgba(255,255,255,.4)', align: 'center' });
    });
    c.fillStyle = 'rgba(255,255,255,.35)'; rrect(c, 140, PH.h - 26, 110, 5, 3); c.fill();
    c.restore();
    // Edit-mode hover and selection outlines (dashed, like a design tool).
    if (st.hover && B[st.hover]) { const [bx, by, bw, bh] = B[st.hover]; c.save(); c.setLineDash([6, 5]); c.strokeStyle = 'rgba(167,139,250,.9)'; c.lineWidth = 2 / s * .9; rrect(c, bx - 4, by - 4, bw + 8, bh + 8, 10); c.stroke(); c.restore(); }
    if (st.outline) { const [id, p] = st.outline; const [bx, by, bw, bh] = B[id]; if (p > 0) { c.save(); c.globalAlpha *= p; c.strokeStyle = '#a78bfa'; c.lineWidth = 3 / s;
      const g = lerp(18, 5, E.outExpo(p)); rrect(c, bx - g, by - g, bw + 2 * g, bh + 2 * g, 12); c.stroke();
      c.fillStyle = '#a78bfa'; for (const [hx, hy] of [[bx - g, by - g], [bx + bw + g, by - g], [bx - g, by + bh + g], [bx + bw + g, by + bh + g]]) c.fillRect(hx - 5, hy - 5, 10, 10);
      c.restore(); } }
    c.restore();
  }
  // Where a phone-local point lands on screen.
  const at = (r, px, py) => [r.x + px * r.s, r.y + py * r.s];

  // ---------------------------------------------------------------- the Design mode window
  const WIN = { x: 90, y: 120, w: 1250, h: 880 }, SIDE = 330, BAR = 64;
  const CANVAS = { x: WIN.x + SIDE, y: WIN.y + BAR, w: WIN.w - SIDE, h: WIN.h - BAR };
  const R_WIN = { x: CANVAS.x + CANVAS.w / 2 - PH.w * .86 / 2, y: CANVAS.y + 30, s: .86 };
  const R_OPEN = { x: 1490, y: 250, s: .8 };
  const DESC = 'A garage app for my server’s phone: my cars, where they are, take one out.';
  function described(t) { return Math.floor(DESC.length * clamp(prog(t, Q.describe - .05, Q.app_end + .1))); }
  function designBuild(t) {
    const order = ['header', 'tabs', 'card0', 'card1', 'card2', 'footer'];
    return k => { const i = order.indexOf(k); if (i < 0) return 1; const a = Q.app_end - .1, b = T.use + .1; const ti = lerp(a, b, i / order.length); return tw(t, ti, ti + .28); };
  }
  function phoneRect(t) {
    const into = tw(t, T.design - .23, T.design + .3, E.inOutQuint);
    return { x: lerp(R_OPEN.x, R_WIN.x, into), y: lerp(R_OPEN.y, R_WIN.y, into), s: lerp(R_OPEN.s, R_WIN.s, into) };
  }
  function toolbar(c, t, mode) {
    const x0 = CANVAS.x + 18, y0 = WIN.y + 12;
    // Use page | Edit segmented switch.
    rrect(c, x0, y0, 232, 40, 11); c.fillStyle = 'rgba(255,255,255,.04)'; c.fill(); c.strokeStyle = 'rgba(255,255,255,.1)'; c.lineWidth = 1.5; c.stroke();
    const k = mode;    // 0 = Use page, 1 = Edit
    rrect(c, x0 + 4 + k * 118, y0 + 4, 110, 32, 8); c.fillStyle = k > .5 ? 'rgba(167,139,250,.22)' : 'rgba(255,255,255,.1)'; c.fill();
    c.strokeStyle = '#e8e8f0'; c.fillStyle = '#e8e8f0'; c.lineWidth = 2;
    c.beginPath(); c.moveTo(x0 + 18, y0 + 13); c.lineTo(x0 + 18, y0 + 28); c.lineTo(x0 + 22, y0 + 24); c.lineTo(x0 + 26, y0 + 30); c.lineTo(x0 + 28, y0 + 29); c.lineTo(x0 + 25, y0 + 23); c.lineTo(x0 + 30, y0 + 23); c.closePath(); c.fill();
    text(c, 'Use page', x0 + 36, y0 + 26, { f: font(600, 16, 'ui'), fill: k < .5 ? '#fff' : 'rgba(255,255,255,.55)' });
    c.save(); c.translate(x0 + 138, y0 + 21); c.rotate(-.8); rrect(c, -8, -2.5, 15, 5, 1.5); c.fill(); c.restore();
    text(c, 'Edit', x0 + 154, y0 + 26, { f: font(600, 16, 'ui'), fill: k > .5 ? '#fff' : 'rgba(255,255,255,.55)' });
    // Undo, New design.
    const ux = x0 + 246;
    rrect(c, ux, y0, 92, 40, 11); c.fillStyle = 'rgba(255,255,255,.04)'; c.fill(); c.strokeStyle = 'rgba(255,255,255,.1)'; c.stroke();
    c.strokeStyle = 'rgba(255,255,255,.7)'; c.lineWidth = 2; c.beginPath(); c.arc(ux + 24, y0 + 22, 6, -Math.PI * .9, Math.PI * .55); c.stroke();
    c.beginPath(); c.moveTo(ux + 16, y0 + 13); c.lineTo(ux + 17, y0 + 20); c.lineTo(ux + 24, y0 + 18); c.stroke();
    text(c, 'Undo', ux + 38, y0 + 26, { f: font(600, 16, 'ui'), fill: 'rgba(255,255,255,.7)' });
    const nx = ux + 106;
    rrect(c, nx, y0, 150, 40, 11); c.fillStyle = 'rgba(255,255,255,.04)'; c.fill(); c.strokeStyle = 'rgba(255,255,255,.1)'; c.stroke();
    sparkle(c, nx + 22, y0 + 20, 7, 'rgba(255,255,255,.7)');
    text(c, 'New design', nx + 38, y0 + 26, { f: font(600, 16, 'ui'), fill: 'rgba(255,255,255,.7)' });
    // Close.
    const cx = WIN.x + WIN.w - 110;
    rrect(c, cx, y0, 92, 40, 11); c.fillStyle = 'rgba(255,255,255,.04)'; c.fill(); c.strokeStyle = 'rgba(255,255,255,.1)'; c.stroke();
    c.strokeStyle = 'rgba(255,255,255,.7)'; c.lineWidth = 2; c.beginPath(); c.moveTo(cx + 18, y0 + 15); c.lineTo(cx + 28, y0 + 25); c.moveTo(cx + 28, y0 + 15); c.lineTo(cx + 18, y0 + 25); c.stroke();
    text(c, 'Close', cx + 38, y0 + 26, { f: font(600, 16, 'ui'), fill: 'rgba(255,255,255,.7)' });
    return { undo: [ux + 46, y0 + 20], edit: [x0 + 176, y0 + 20] };
  }
  function sparkle(c, x, y, r, col) {
    c.save(); c.fillStyle = col; c.beginPath();
    for (let i = 0; i < 8; i++) { const a = i / 8 * TAU - Math.PI / 2, rr = i % 2 ? r * .32 : r; c.lineTo(x + Math.cos(a) * rr, y + Math.sin(a) * rr); }
    c.closePath(); c.fill(); c.restore();
  }
  function windowFrame(c, t, sp) {
    // Body and grid canvas.
    rrect(c, WIN.x, WIN.y, WIN.w, WIN.h, 18); c.fillStyle = 'rgba(10,10,15,.97)'; c.fill(); c.strokeStyle = 'rgba(255,255,255,.1)'; c.lineWidth = 1.5; c.stroke();
    c.save(); rrect(c, WIN.x, WIN.y, WIN.w, WIN.h, 18); c.clip();
    c.fillStyle = '#07080c'; c.fillRect(CANVAS.x, CANVAS.y, CANVAS.w, CANVAS.h);
    c.strokeStyle = 'rgba(255,255,255,.035)'; c.lineWidth = 1; c.beginPath();
    for (let gx = CANVAS.x; gx < CANVAS.x + CANVAS.w; gx += 34) { c.moveTo(gx + .5, CANVAS.y); c.lineTo(gx + .5, CANVAS.y + CANVAS.h); }
    for (let gy = CANVAS.y; gy < CANVAS.y + CANVAS.h; gy += 34) { c.moveTo(CANVAS.x, gy + .5); c.lineTo(CANVAS.x + CANVAS.w, gy + .5); }
    c.stroke();
    c.fillStyle = 'rgba(255,255,255,.08)'; c.fillRect(WIN.x + SIDE, WIN.y, 1.5, WIN.h); c.fillRect(CANVAS.x, CANVAS.y, CANVAS.w, 1.5);
    // Side panel.
    sparkle(c, WIN.x + 34, WIN.y + 36, 10, '#f0f0f5');
    text(c, 'Design mode', WIN.x + 54, WIN.y + 44, { f: font(800, 22), fill: '#f0f0f5' });
    const n = described(t);
    c.save(); c.font = font(500, 15, 'ui');
    const shown = DESC.slice(0, n), lines = wrap(c, shown, SIDE - 56);
    lines.forEach((ln, i) => text(c, ln, WIN.x + 28, WIN.y + 76 + i * 22, { f: font(500, 15, 'ui'), fill: 'rgba(240,240,245,.6)' }));
    if (n > 0 && n < DESC.length && t % .5 < .3) { const last = lines[lines.length - 1] || ''; c.fillStyle = '#ff8a3d'; c.fillRect(WIN.x + 30 + c.measureText(last).width, WIN.y + 61 + (lines.length - 1) * 22, 2.5, 19); }
    c.restore();
    const by = WIN.y + 168;
    c.save(); c.setLineDash([5, 5]); c.strokeStyle = 'rgba(255,255,255,.14)'; c.lineWidth = 1.5; rrect(c, WIN.x + 22, by, SIDE - 44, 196, 14); c.stroke(); c.restore();
    ['Use the page like in the game. To', 'change something, switch to Edit', '(top left, or S), click it and say', 'what to change in the box next to', 'it. Enter sends it.'].forEach((ln, i) =>
      text(c, ln, WIN.x + 40, by + 34 + i * 26, { f: font(500, 16, 'ui'), fill: 'rgba(240,240,245,.82)' }));
    text(c, 'Every change is a new version —', WIN.x + 40, by + 34 + 5 * 26 + 10, { f: font(500, 15, 'ui'), fill: 'rgba(240,240,245,.45)' });
    text(c, 'Undo is free.', WIN.x + 40, by + 34 + 6 * 26 + 10, { f: font(500, 15, 'ui'), fill: 'rgba(240,240,245,.45)' });
    c.restore();
  }
  function wrap(c, s, w) { const out = []; let line = '';
    for (const word of s.split(' ')) { const tryL = line ? line + ' ' + word : word; if (c.measureText(tryL).width > w && line) { out.push(line); line = word; } else line = tryL; }
    if (line) out.push(line); return out; }

  // ---------------------------------------------------------------- the phone's state over time
  const EDIT1 = 'make the buttons orange', EDIT2 = 'add a search bar';
  function phoneState(t) {
    const st = {};
    st.grey = 1 - tw(t, T.design - .1, T.design + .2);
    // In the window, the design builds; in the opener it is the grey draft.
    if (t > T.design - .05) st.build = designBuild(t);
    st.out = tw(t, Q.game - .25, Q.game - .05);
    st.accent = tw(t, T.morph + .08, T.morph + .45, E.inOutCubic);
    st.sweep = i => prog(t, T.morph + .1 + i * .07, T.morph + .5 + i * .07);
    st.search = tw(t, T.versions + .95, T.versions + 1.25, E.outBack) * (1 - tw(t, T.undo + .15, T.undo + .45, E.inOutCubic));
    if (mode(t) > .5) {
      const sel1 = tw(t, Q.anything - .05, Q.anything + .25), sel2 = tw(t, T.versions + .2, T.versions + .45);
      if (t < T.morph + .5) st.outline = ['btn0', sel1];
      else if (t > T.versions + .15 && t < T.versions + 1.2) st.outline = ['header', sel2];
      if (t > T.edit && t < Q.anything - .05) st.hover = 'card0';
    }
    return st;
  }
  // 0 = Use page, 1 = Edit.
  const mode = t => tw(t, T.edit, T.edit + .15) * (1 - tw(t, T.undo - .05, T.undo + .1));

  // ---------------------------------------------------------------- shots
  function shotOpen(c, t, sp) {
    const out = whip(t, T.design);
    if (out >= 1) return;
    c.save(); c.translate(-1700 * out, 0);
    const up = tw(t, .05, .75, E.outExpo), b = fbm(t * .7, 3);
    Character.draw(c, { x: 520, y: 560 + (1 - up) * 520 + b * 4, scale: .84, time: t, ...sp, smile: .5,
      blink: blinkAt(t), turn: .35 + .1 * fbm(t * .4, 8), tilt: -.03 + .02 * b, look: [.9, -.05],
      rim: flicker(t, .2, .55), ledGlow: flicker(t, .35, .6), brow: tw(t, Q.right - .1, Q.right + .05) * (1 - tw(t, Q.right + .4, Q.right + .7)), bodyDx: b * 3 });
    { const g = c.createRadialGradient(1440, 560, 60, 1440, 560, 760);
      g.addColorStop(0, `rgba(5,5,10,${.8 * tw(t, .1, .6)})`); g.addColorStop(1, 'rgba(5,5,10,0)');
      c.fillStyle = g; c.fillRect(560, 0, W, H); }
    wordLine(c, [{ s: 'WANT', t: Q.want - .05 }, { s: 'YOUR', t: Q.want + .12 }, { s: 'UI', t: Q.ui - .05, fill: '#ff8a3d' }],
      980, 470, t, { f: font(900, 70), track: -1, align: 'left' });
    wordLine(c, [{ s: 'JUST', t: Q.right - .3 }, { s: 'RIGHT?', t: Q.right - .06 }], 980, 556, t, { f: font(900, 70), track: -1, align: 'left' });
    c.restore();
  }
  function shotWindow(c, t, sp) {
    const inP = whip(t, T.design);
    const out = tw(t, T.end - .05, T.end + .3, E.inCubic);
    if (inP <= 0 || out >= 1) return;
    c.save(); c.translate(1700 * (1 - inP), 0); c.globalAlpha = 1 - out;
    windowFrame(c, t, sp);
    const tb = toolbar(c, t, mode(t));
    // S key when Edit switches on.
    const kp = tw(t, T.edit - .1, T.edit + .1, E.outBack) * (1 - tw(t, T.edit + .45, T.edit + .65));
    if (kp > 0) { c.save(); c.globalAlpha *= clamp(kp); c.translate(tb.edit[0] + 10, tb.edit[1] + 64); c.scale(kp, kp);
      rrect(c, -30, -30, 60, 60, 12); c.fillStyle = '#1c1c26'; c.fill(); c.strokeStyle = 'rgba(255,255,255,.2)'; c.lineWidth = 2; c.stroke();
      text(c, 'S', 0, 12, { f: font(800, 30), fill: '#f4f4f8', align: 'center' }); c.restore(); }
    // Versions strip.
    versions(c, t);
    c.restore();
    return tb;
  }
  // The edit box next to the selected element.
  function editBox(c, t, r, target, s, t0, t1, sentAt) {
    const pin = tw(t, t0, t0 + .25, E.outBack) * (1 - tw(t, sentAt + .35, sentAt + .55));
    if (pin <= 0) return;
    const B = boxes(phoneState(t)), [bx, by, bw, bh] = B[target];
    const [ex, ey] = at(r, bx + bw + 10, by + bh / 2);
    const n = Math.floor(s.length * clamp(prog(t, t0 + .1, t1)));
    c.save(); c.globalAlpha *= clamp(pin); c.translate(ex + 26, ey); c.scale(lerp(.8, 1, pin), lerp(.8, 1, pin));
    c.font = font(600, 19, 'ui'); const w = Math.max(300, c.measureText(s).width + 96);
    c.fillStyle = '#a78bfa'; c.beginPath(); c.moveTo(-10, 0); c.lineTo(0, -9); c.lineTo(0, 9); c.closePath(); c.fill();
    rrect(c, 0, -28, w, 56, 14); c.fillStyle = '#16141f'; c.fill(); c.strokeStyle = '#a78bfa'; c.lineWidth = 2; c.stroke();
    text(c, s.slice(0, n), 18, 7, { f: font(600, 19, 'ui'), fill: '#f4f4f8' });
    if (n < s.length && t % .5 < .3) { c.fillStyle = '#c4b5fd'; c.fillRect(20 + c.measureText(s.slice(0, n)).width, -12, 2.5, 24); }
    // Enter key, pressed when sent.
    const press = tw(t, sentAt - .04, sentAt) * (1 - tw(t, sentAt + .05, sentAt + .2));
    rrect(c, w - 58, -18 + press * 3, 44, 36, 9); c.fillStyle = press > .3 ? '#a78bfa' : 'rgba(255,255,255,.08)'; c.fill();
    c.strokeStyle = '#f4f4f8'; c.lineWidth = 2.2; c.lineCap = 'round'; c.lineJoin = 'round';
    c.beginPath(); c.moveTo(w - 26, -8 + press * 3); c.lineTo(w - 26, 4 + press * 3); c.lineTo(w - 46, 4 + press * 3); c.moveTo(w - 41, -1 + press * 3); c.lineTo(w - 46, 4 + press * 3); c.lineTo(w - 41, 9 + press * 3); c.stroke();
    c.restore();
  }
  // v1 · v2 · v3 thumbnails under the phone.
  function versions(c, t) {
    const show = tw(t, T.morph + .35, T.morph + .7, E.outExpo);
    if (show <= 0) return;
    const n = 1 + (t > T.morph + .45 ? 1 : 0) + (t > T.versions + 1.0 ? 1 : 0);
    const current = t > T.undo + .2 ? 2 : n;     // after Undo, back to v2 (v3 stays in the list)
    const sx = CANVAS.x + 30, sy = CANVAS.y + CANVAS.h - 150;
    c.save(); c.globalAlpha *= show;
    text(c, 'VERSIONS', sx, sy - 14, { f: font(800, 14, 'ui'), fill: 'rgba(240,240,245,.45)', track: 3 });
    for (let i = 0; i < n; i++) {
      const born = i === 0 ? 0 : i === 1 ? T.morph + .45 : T.versions + 1.0;
      const q = i === 0 ? 1 : tw(t, born, born + .35, E.outBack);
      const x = sx + i * 92, cur = i + 1 === current;
      c.save(); c.globalAlpha *= clamp(q); c.translate(x + 38, sy + 62); c.scale(lerp(.5, 1, clamp(q)), lerp(.5, 1, clamp(q))); c.translate(-38, -62);
      rrect(c, 0, 0, 76, 124, 12); c.fillStyle = cur ? 'rgba(167,139,250,.18)' : 'rgba(255,255,255,.04)'; c.fill();
      c.strokeStyle = cur ? '#a78bfa' : 'rgba(255,255,255,.12)'; c.lineWidth = cur ? 2.5 : 1.5; c.stroke();
      drawPhone(c, 14, 8, .124, { accent: i >= 1 ? 1 : 0, search: i === 2 ? 1 : 0 });
      text(c, 'v' + (i + 1), 38, 118, { f: font(800, 13, 'ui'), fill: cur ? '#ede9fe' : 'rgba(255,255,255,.5)', align: 'center' });
      c.restore();
      if (i > 0) ring(c, t, born, x + 38, sy + 62, { r0: 20, r1: 90, dur: .4, col: '167,139,250', w: 3 });
    }
    c.restore();
  }

  // The phone, on top of whichever shot holds it, with its cursor.
  function thePhone(c, t) {
    if (t > T.end + .45) return;
    let r = phoneRect(t);
    // The whip carries the phone with the window (from the opener's right side).
    const endGo = tw(t, T.end - .02, T.end + .32, E.inOutQuint);
    if (endGo > 0) r = { x: lerp(r.x, W / 2 - PH.w * .3 / 2, endGo), y: lerp(r.y, 380 - PH.h * .3 / 2, endGo), s: lerp(r.s, .3, endGo) };
    const st = phoneState(t);
    const a = (t < T.design - .1 ? tw(t, Q.want - .1, Q.ui + .2) : 1) * (1 - tw(t, T.end + .28, T.end + .45));
    if (a <= 0) return;
    c.save(); c.globalAlpha *= a;
    drawPhone(c, r.x, r.y, r.s, st);
    // The draft's question marks.
    const qm = tw(t, Q.right - .1, Q.right + .2) * (1 - tw(t, T.design - .2, T.design));
    if (qm > 0) for (let i = 0; i < 3; i++) { const [qx, qy] = at(r, [80, 300, 190][i], [230, 360, 520][i]);
      text(c, '?', qx, qy - qm * 20 + Math.sin(t * 6 + i) * 4, { f: font(900, 54), fill: `rgba(255,138,61,${qm * .9})`, align: 'center' }); }
    c.restore();
    pointer(c, t, r);
  }
  function pointer(c, t, r) {
    const B0 = boxes(phoneState(t));
    const centre = id => { const [bx, by, bw, bh] = B0[id]; return at(r, bx + bw / 2, by + bh / 2); };
    // Waypoints: [time, [x, y], press]
    const tbUndo = [CANVAS.x + 18 + 246 + 46, WIN.y + 32];
    const pts = [
      [T.use, centre('card1').map((v, i) => v + (i ? 160 : 260))], [Q.game - .3, centre('btn1')],
      [T.edit + .05, centre('card0')], [Q.anything - .12, centre('btn0')],
      [T.versions + .05, centre('btn0').map((v, i) => v + (i ? -40 : 30))], [T.versions + .22, centre('header')],
      [T.undo - .25, tbUndo], [T.undo + .02, tbUndo], [T.end - .05, tbUndo.map((v, i) => v + (i ? 300 : 120))],
    ];
    if (t < pts[0][0] - .2 || t > T.end) return;
    let p = pts[0][1];
    for (let i = 0; i < pts.length - 1; i++) { const [ta, pa] = pts[i], [tb, pb] = pts[i + 1];
      if (t >= ta && t <= tb) { const u = E.inOutCubic(prog(t, ta, tb)); p = [lerp(pa[0], pb[0], u), lerp(pa[1], pb[1], u)]; break; }
      if (t > tb) p = pb; }
    const clicks = [Q.game - .25, Q.anything - .08, T.versions + .24, T.undo + .04];
    let press = 0; for (const ck of clicks) press = Math.max(press, tw(t, ck - .05, ck) * (1 - tw(t, ck + .03, ck + .18)));
    const a = tw(t, pts[0][0] - .2, pts[0][0] + .1) * (1 - tw(t, T.undo + .3, T.undo + .55));
    cursor(c, p[0], p[1], press, a);
    for (const ck of clicks) ring(c, t, ck, p[0], p[1], { r0: 8, r1: 60, dur: .35, col: '255,255,255', w: 3 });
  }

  // Kinetic type on the right, over the city.
  const KX = 1380;
  function shotWords(c, t) {
    const out = tw(t, T.end - .1, T.end + .2);
    if (t < T.design || out >= 1) return;
    c.save(); c.globalAlpha = 1 - out;
    const block = (a, b, lines) => {
      const fade = tw(t, a - .05, a + .15) * (1 - tw(t, b - .15, b));
      if (fade <= 0) return;
      c.save(); c.globalAlpha *= fade; c.translate((1 - fade) * 30, 0);
      lines.forEach(([words, y, size], i) => wordLine(c, words, KX, y, t, { f: font(900, size), track: -1, align: 'left' }));
      c.restore();
    };
    block(T.design, T.use, [[[{ s: 'DESCRIBE', t: Q.describe - .06 }, { s: 'IT.', t: Q.app - .06, fill: '#ff8a3d' }], 470, 64]]);
    block(T.use, T.edit, [[[{ s: 'USE', t: Q.use - .06 }, { s: 'IT', t: Q.use + .1 }, { s: 'LIKE', t: Q.use + .25 }], 440, 60],
      [[{ s: 'IN', t: Q.use + .35 }, { s: 'THE', t: Q.use + .45 }, { s: 'GAME.', t: Q.game - .06, fill: '#ff8a3d' }], 518, 60]]);
    block(T.edit, T.versions, [[[{ s: 'CLICK', t: Q.click - .06 }, { s: 'ANYTHING.', t: Q.anything - .06 }], 400, 52],
      [[{ s: 'SAY', t: Q.say - .06 }, { s: 'WHAT', t: Q.say + .1 }, { s: 'TO', t: Q.say + .2 }], 478, 52],
      [[{ s: 'CHANGE.', t: Q.change - .06, fill: '#ff8a3d' }], 556, 52]]);
    block(T.versions, T.undo, [[[{ s: 'EVERY', t: Q.every - .06 }, { s: 'CHANGE,', t: Q.change2 - .06 }], 440, 58],
      [[{ s: 'A', t: Q.version - .3 }, { s: 'NEW', t: Q.version - .2 }, { s: 'VERSION.', t: Q.version - .06, fill: '#a78bfa' }], 520, 56]]);
    if (t > Q.undo - .1) {
      const p = prog(t, Q.undo - .1, Q.undo + .35), s = lerp(1.3, 1, E.spring(p, 9, 6));
      c.save(); c.translate(KX, 470); c.scale(s, s); c.globalAlpha *= clamp(p * 5); c.font = font(900, 84); c.letterSpacing = '-2px';
      c.fillStyle = '#f4f4f8'; c.fillText('UNDO', 0, 0); c.restore();
      const q = prog(t, Q.free - .08, Q.free + .35), s2 = lerp(1.5, 1, E.spring(q, 10, 6.5));
      if (q > 0) { c.save(); c.translate(KX, 570); c.scale(s2, s2); c.globalAlpha *= clamp(q * 5); c.font = font(900, 84); c.letterSpacing = '-2px';
        const g = c.createLinearGradient(0, -80, 360, 0); g.addColorStop(0, '#6ee7b7'); g.addColorStop(1, '#34d399'); c.fillStyle = g; c.fillText('IS FREE.', 0, 0); c.restore(); }
    }
    c.restore();
  }
  // Status chips by the edit: sending → checks passed.
  function editStatus(c, t, r, sentAt, label) {
    const a = tw(t, sentAt, sentAt + .2) * (1 - tw(t, sentAt + 1.0, sentAt + 1.25));
    if (a <= 0) return;
    const done = t > sentAt + .3;
    const [x, y] = at(r, PH.w + 30, 120);
    c.save(); c.globalAlpha *= a;
    chip(c, x, y, done ? label : 'Applying…', { col: done ? '#34d399' : '#a78bfa', f: font(700, 19, 'ui'), h: 42 });
    c.restore();
    if (done) sparks(c, t, sentAt + .3, x + 20, y + 21, { n: 16, sp: 500, spread: TAU, life: .4, g: 300, seed: 71, col: [110, 231, 183], size: 2 });
  }

  function shotEnd(c, t) {
    if (t < T.end - .02) return;
    endCard(c, t, { start: T.end, hit: Q.rpforge2 + .04, from: { x: W / 2, y: 380, w: PH.w * .3 }, mark: MARK, parts: PARTS });
    ring(c, t, T.end + .3, W / 2, 380, { r0: 60, r1: 320, dur: .5, w: 6 });
  }

  // ---------------------------------------------------------------- frame
  function camera(t) {
    const z = lerp(1.0, 1.1, tw(t, 0, T.design, E.outCubic)) + .04 * tw(t, T.end, 15, E.outCubic);
    const x = t * 22 + 380 * whip(t, T.design) - 200 * tw(t, T.end - .2, T.end + .4, E.inOutCubic);
    const focus = clamp(tw(t, T.design - .1, T.design + .3) - tw(t, T.end + .1, T.end + .6) * .3);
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
    shotWindow(c, t, sp);
    shotWords(c, t);
    thePhone(c, t);
    const r = phoneRect(t);
    editBox(c, t, r, 'btn0', EDIT1, Q.anything + .1, Q.change_end - .05, T.morph);
    editBox(c, t, r, 'header', EDIT2, T.versions + .3, T.versions + .8, T.versions + .9);
    editStatus(c, t, r, T.morph, 'Checks passed · v2');
    editStatus(c, t, r, T.versions + .9, 'Checks passed · v3');
    // Undo: a rewind streak across the phone.
    const rw = prog(t, T.undo + .05, T.undo + .45);
    if (rw > 0 && rw < 1) { c.save(); c.globalCompositeOperation = 'lighter'; const yy = r.y + PH.h * r.s * (1 - E.inOutCubic(rw));
      const g = c.createLinearGradient(0, yy, 0, yy + 90); g.addColorStop(0, 'rgba(167,139,250,.5)'); g.addColorStop(1, 'rgba(167,139,250,0)');
      c.fillStyle = g; c.fillRect(r.x, yy, PH.w * r.s, 90); c.restore(); }
    shotEnd(c, t);
    bubble(c, t, sp, T.design + .02, T.end - .12);
    City.bokeh(c, t, lerp(.7, .35, cam.focus), cam.x);
    c.restore();
    eyeOpen(c, t);
  }

  const IM = makeImpacts();
  function sfx() {
    return [
      { t: 0, k: 'open' }, { t: Q.ui - .1, k: 'swipe' }, { t: Q.right - .05, k: 'pop' },
      { t: T.design - .2, k: 'whoosh' }, ...keyClicks(described, Q.describe - .05, Q.app_end + .15),
      ...['header', 'tabs', 'card0', 'card1', 'card2', 'footer'].map((k, i) => ({ t: lerp(Q.app_end - .1, T.use + .1, i / 6) + .05, k: 'badge' })),
      { t: Q.game - .25, k: 'click' }, { t: Q.game - .2, k: 'pop' },
      { t: T.edit, k: 'key', n: 1 }, { t: Q.anything - .08, k: 'click' },
      ...keyClicks(t => Math.floor(EDIT1.length * clamp(prog(t, Q.anything + .2, Q.change_end - .05))), Q.anything + .2, Q.change_end),
      { t: T.morph, k: 'click' }, { t: T.morph + .1, k: 'zap' }, { t: T.morph + .35, k: 'success-soft' },
      { t: T.versions + .24, k: 'click' }, ...keyClicks(t => Math.floor(EDIT2.length * clamp(prog(t, T.versions + .4, T.versions + .8))), T.versions + .4, T.versions + .85),
      { t: T.versions + .9, k: 'click' }, { t: T.versions + 1.0, k: 'pop' },
      { t: T.undo + .04, k: 'click' }, { t: T.undo + .05, k: 'rewind' }, { t: Q.free - .08, k: 'stamp' },
      { t: T.end - .05, k: 'riser', d: Q.rpforge2 - T.end }, { t: Q.rpforge2 + .04, k: 'logo-hit' },
    ];
  }
  IM.add(Q.right, 5); IM.add(T.morph + .3, 5); IM.add(Q.free, 7); IM.add(Q.rpforge2 + .04, 12, .4);
  const samples = makeSamples([[T.design - .25, T.design + .3, 12], [T.morph, T.morph + .5, 4], [T.undo, T.undo + .45, 6],
    [Q.free - .1, Q.free + .2, 6], [T.end - .05, T.end + .45, 6], [Q.rpforge2 - .2, Q.rpforge2 + .3, 5]]);
  const post = makePost(IM, [T.design]);
  const music = { drums: T.use, hit: Q.rpforge2 + .04, pulse: Q.open - .3 };

  return { init, draw, samples, post, sfx, music, Q, T };
})();
window.SFX_EVENTS = Shots.sfx();
