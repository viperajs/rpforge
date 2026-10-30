/**
 * Episode 4, a showcase of a script built with RPForge: LuckyBet, the owner's
 * in-game dice casino (luckybet.js — the Dice screen from their Design mode
 * recording, and nothing the recording doesn't show; the other games are
 * only the tab names it has).
 *
 *   OPEN   "This is Lucky Bet,"                                narrator; the LuckyBet mark slams in
 *   HERO   "an in-game casino app for your Five M server."     the phone in pieces; its layers land, it turns to face us
 *   PLAY   "Choose over or under, set your bet, and roll."     Roll over / under, 2× ($200), Bet: 73.41, +$196
 *   STATS  "Target, payout and win chance, always on screen."  the three stat cards come out one per word, then go back
 *   FAKE   "Fake money only."                                  the DEMO · FAKE MONEY badge, stamped
 *   END    "Built with RP Forge."                              the phone becomes the logo, BUILT WITH over it
 */
const Shots = (() => {
  // ---------------------------------------------------------------- timing
  const FALLBACK = fallbackWords([
    ['This', .26, .41], ['is', .46, .56], ['Lucky', .64, .91], ['Bet,', .98, 1.28], ['an', 1.39, 1.44], ['in-game', 1.49, 1.89],
    ['casino', 1.94, 2.44], ['app', 2.51, 2.69], ['for', 2.73, 2.83], ['your', 2.86, 2.96], ['Five', 3.04, 3.33], ['M', 3.36, 3.51],
    ['server.', 3.58, 4.24], ['Choose', 4.41, 4.68], ['over', 4.74, 4.99], ['or', 5.04, 5.16], ['under,', 5.24, 5.56], ['set', 5.68, 5.86],
    ['your', 5.88, 5.99], ['bet,', 6.04, 6.24], ['and', 6.36, 6.43], ['roll.', 6.51, 7.24], ['Target,', 7.41, 7.83], ['payout', 7.93, 8.38],
    ['and', 8.44, 8.51], ['win', 8.56, 8.73], ['chance,', 8.81, 9.21], ['always', 9.31, 9.69], ['on', 9.74, 9.89], ['screen.', 9.96, 10.66],
    ['Fake', 10.84, 11.04], ['money', 11.09, 11.29], ['only.', 11.34, 11.96], ['Built', 12.16, 12.44], ['with', 12.49, 12.62],
    ['RP', 12.69, 13.12], ['Forge.', 13.19, 13.7],
  ]);
  const CUES = [['this', /^this/], ['is', /^is$/], ['lucky', /^lucky/], ['bet', /^bet/], ['an', /^an$/], ['ingame', /^in-?game/], ['casino', /^casino/],
    ['app', /^app/], ['five', /^five/], ['server', /^server/], ['choose', /^choose/], ['over', /^over/], ['or', /^or$/], ['under', /^under/],
    ['set', /^set/], ['bet2', /^bet/], ['and', /^and$/], ['roll', /^roll/], ['target', /^target/], ['payout', /^payout/], ['win', /^win/],
    ['always', /^always/], ['on', /^on$/], ['screen', /^screen/], ['fake', /^fake/], ['money', /^money/], ['only', /^only/],
    ['built', /^built/], ['rpforge', /^r/]];
  const VOD = window.VO || null;
  const Q = cueTimes(VOD ? VOD.words : FALLBACK, CUES);
  const speech = makeSpeech(VOD, FALLBACK);

  // The Bet press and the roll landing; shot boundaries just before each
  // shot's word, never before the shot before it has landed.
  const BET_AT = Q.roll - .1, LAND = BET_AT + .5;
  const T = {
    hero: Math.max(Q.an - .2, Q.bet_end + .08), play: Math.max(Q.choose - .25, Q.server - .05),
    stats: Math.max(Q.target - .3, LAND + .3), fake: Math.max(Q.fake - .25, Q.screen + .25), end: Math.max(Q.built - .3, Q.only + .3),
  };
  const HIT = Q.rpforge + .04;

  let MARK, PARTS = [];
  function init({ mark }) { MARK = mark; PARTS = splitLogo(mark); }

  const { PH } = LuckyBet;
  const GREEN_TXT = '#34d399';

  // ---------------------------------------------------------------- the phone's pose
  // {cx, cy}: its centre on screen, s: scale, th/ky: turned and tilted back
  // (rotate, then squash — an orthographic view from above), face on at 0/1.
  const blend = (a, b, k) => ({ cx: lerp(a.cx, b.cx, k), cy: lerp(a.cy, b.cy, k), s: lerp(a.s, b.s, k), th: lerp(a.th, b.th, k), ky: lerp(a.ky, b.ky, k) });
  function pose(t) {
    const hero = { cx: 740 + 1700 * (1 - whip(t, T.hero)), cy: 610, s: .9, th: -.62 + .1 * prog(t, T.hero - .3, Q.server), ky: .56 };
    // Face on: pushed in on the controls, back out for the roll.
    const z1 = tw(t, Q.over - .25, Q.over + .25, E.inOutCubic), z2 = tw(t, Q.and - .25, Q.roll + .1, E.inOutCubic);
    const s = 1.12 + .24 * z1 - .2 * z2, fy = 390 + 60 * z1 - 60 * z2;
    let p = blend(hero, { cx: 710, cy: 545 + (390 - fy) * s, s, th: 0, ky: 1 }, tw(t, Q.server - .15, T.play + .25, E.inOutCubic));
    p = blend(p, { cx: 520, cy: 545, s: 1, th: 0, ky: 1 }, tw(t, T.stats - .05, T.stats + .45, E.inOutCubic));
    return blend(p, { cx: W / 2, cy: 380, s: .3, th: 0, ky: 1 }, tw(t, T.end - .02, T.end + .32, E.inOutQuint));
  }
  // Where a phone-local point lands on screen (face on).
  const rectOf = p => ({ x: p.cx - PH.w * p.s / 2, y: p.cy - PH.h * p.s / 2, s: p.s });
  const at = (r, px, py) => [r.x + px * r.s, r.y + py * r.s];

  // In pieces: four layers lifted off the screen (the header highest), landing top to bottom.
  const LAYER = { header: 4, tabs: 4, result: 3, slider: 3, stats: 2, toggle: 2, bet: 1, footer: 1 };
  const GAP = 62;
  const landAt = L => lerp(T.hero + .3, Q.five - .1, (4 - L) / 3);
  const lift = (t, L) => GAP * L * (1 - tw(t, landAt(L), landAt(L) + .4, E.outBack));

  // ---------------------------------------------------------------- the phone's state over time
  const CARD_FLY = .42, BADGE_FLY = .4;
  const cardOut = i => [Q.target, Q.payout, Q.win][i] - .14;
  const cardBack = i => Q.always - .05 + i * .06;
  const BADGE_OUT = Q.fake - .14, BADGE_BACK = T.end - .12;
  function phoneState(t) {
    const st = {};
    // Roll over 50.00 at 1.98×: $200 comes back $396, +$196.
    st.press = tw(t, BET_AT - .05, BET_AT) * (1 - tw(t, BET_AT + .03, BET_AT + .18));
    const spin = prog(t, BET_AT + .04, LAND);
    st.roll = spin <= 0 ? 50 : spin >= 1 ? 73.41 : 100 * hash(Math.floor(t * 30) * 1.37);
    st.won = spin >= 1 ? 1 - tw(t, LAND, LAND + 1.2) * .5 : 0;
    st.bal = 10000 + 196 * tw(t, LAND + .02, LAND + .35, E.outCubic);
    st.payFlash = tw(t, LAND, LAND + .05) * (1 - tw(t, LAND + .4, LAND + .9));
    const k2 = Q.bet2 - .05;
    st.amount = t >= k2 ? 200 : 100;
    st.keys = [0, tw(t, k2 - .05, k2) * (1 - tw(t, k2 + .05, k2 + .3)), 0];
    st.statHide = [0, 1, 2].map(i => t > cardOut(i) && t < cardBack(i) + CARD_FLY);
    st.noBadge = t > BADGE_OUT && t < BADGE_BACK + BADGE_FLY;
    return st;
  }

  // ---------------------------------------------------------------- the phone
  function thePhone(c, t, p) {
    if (t < T.hero - .3 || t > T.end + .45) return;
    const st = phoneState(t);
    const lifted = [1, 2, 3, 4].some(L => lift(t, L) > .01);
    if (lifted) {
      st.shift = k => { const w = -lift(t, LAYER[k]) / p.ky; return [w * Math.sin(p.th) / p.s, w * Math.cos(p.th) / p.s]; };
      st.plate = k => clamp(lift(t, LAYER[k]) / GAP * 1.4);
    }
    const tilt = clamp((1 - p.ky) / .44);
    c.save(); c.globalAlpha *= 1 - tw(t, T.end + .28, T.end + .45);
    // A green underglow so the phone sits off the city.
    { c.save(); c.globalCompositeOperation = 'lighter'; const g = c.createRadialGradient(p.cx, p.cy, 40, p.cx, p.cy, 560 * Math.max(p.s, .5));
      g.addColorStop(0, 'rgba(30,196,108,.13)'); g.addColorStop(1, 'rgba(30,196,108,0)'); c.fillStyle = g; c.fillRect(p.cx - 700, p.cy - 700, 1400, 1400); c.restore(); }
    c.translate(p.cx, p.cy);
    const w = PH.w * p.s, h = PH.h * p.s;
    if (tilt > 0) {
      c.scale(1, p.ky); c.rotate(p.th);
      // The phone's edge: the frame stacked downwards.
      const depth = 26 * tilt;
      for (let i = 10; i >= 1; i--) { const d = depth * i / 10, k = d / p.ky;
        c.save(); c.translate(k * Math.sin(p.th), k * Math.cos(p.th)); rrect(c, -w / 2, -h / 2, w, h, 54 * p.s);
        c.fillStyle = `rgb(${18 + i},${22 + i},${28 + i})`; c.fill(); c.restore(); }
    }
    LuckyBet.draw(c, -w / 2, -h / 2, p.s, st);
    c.restore();
    // A sheen across the glass as it turns to face us.
    const sw = prog(t, Q.server + .05, Q.server + .75);
    if (sw > 0 && sw < 1) { const r = rectOf(p); c.save(); rrect(c, r.x + 8 * r.s, r.y + 8 * r.s, (PH.w - 16) * r.s, (PH.h - 16) * r.s, 47 * r.s); c.clip();
      c.globalCompositeOperation = 'lighter'; const sx = lerp(r.x - 300, r.x + w + 300, E.inOutCubic(sw));
      const g = c.createLinearGradient(sx - 120, r.y, sx + 120, r.y + 160); g.addColorStop(0, 'rgba(255,255,255,0)'); g.addColorStop(.5, 'rgba(220,255,236,.22)'); g.addColorStop(1, 'rgba(255,255,255,0)');
      c.fillStyle = g; c.fillRect(r.x, r.y, w, h); c.restore(); }
  }

  // Roll over / Roll under: a box that names both, the selection left alone.
  function toggleHi(c, t, r) {
    const a = tw(t, Q.over - .12, Q.over + .05) * (1 - tw(t, Q.set - .15, Q.set + .05));
    if (a <= 0) return;
    const side = tw(t, Q.under - .14, Q.under + .08, E.inOutCubic);
    const [x, y] = at(r, lerp(18 + 177 + 1, 18 + 3, side), 404);
    c.save(); c.globalAlpha *= a; rrect(c, x, y, 172 * r.s, 36 * r.s, 10 * r.s);
    c.fillStyle = 'rgba(52,211,153,.1)'; c.fill(); c.strokeStyle = GREEN_TXT; c.lineWidth = 3; c.stroke(); c.restore();
  }
  // The win: a ring on the result, +$196 rising off the balance.
  function payout(c, t, r) {
    ring(c, t, LAND, ...at(r, 195, 221), { r0: 40, r1: 260, dur: .5, col: '52,211,153', w: 5 });
    sparks(c, t, LAND, ...at(r, 195, 200), { n: 26, sp: 700, spread: TAU, life: .55, g: 600, seed: 17, col: [40, 200, 120], size: 2.2 });
    const p = prog(t, LAND + .02, LAND + 1.0);
    if (p <= 0 || p >= 1) return;
    const [x, y] = at(r, PH.w + 22, 100);
    text(c, '+$196', x, y - 40 * E.outCubic(p), { f: font(900, 54), fill: GREEN_TXT, alpha: tw(t, LAND, LAND + .08) * (1 - tw(t, LAND + .7, LAND + 1.0)) });
  }
  function pointer(c, t, r) {
    const B = LuckyBet.boxes({});
    const centre = id => { const [bx, by, bw, bh] = B[id]; return at(r, bx + bw / 2, by + bh / 2); };
    const key2 = at(r, 18 + 220 + 46 + 20, 682 + 41), over = at(r, 18 + 354 * .75, 422), under = at(r, 18 + 354 * .25, 422);
    const pts = [
      [Q.over - .3, over.map((v, i) => v + (i ? 160 : 220))], [Q.over - .02, over], [Q.under - .02, under],
      [Q.set + .08, key2], [Q.bet2 - .05, key2], [Q.and - .02, centre('bet')], [BET_AT, centre('bet')],
      [T.stats + .15, centre('bet').map((v, i) => v + (i ? 240 : 300))],
    ];
    if (t < pts[0][0] - .2 || t > T.stats + .2) return;
    let p = pts[0][1];
    for (let i = 0; i < pts.length - 1; i++) { const [ta, pa] = pts[i], [tb, pb] = pts[i + 1];
      if (t >= ta && t <= tb) { const u = E.inOutCubic(prog(t, ta, tb)); p = [lerp(pa[0], pb[0], u), lerp(pa[1], pb[1], u)]; break; }
      if (t > tb) p = pb; }
    const clicks = [Q.bet2 - .05, BET_AT];
    let press = 0; for (const ck of clicks) press = Math.max(press, tw(t, ck - .05, ck) * (1 - tw(t, ck + .03, ck + .18)));
    cursor(c, p[0], p[1], press, tw(t, pts[0][0] - .2, pts[0][0] + .1) * (1 - tw(t, T.stats - .1, T.stats + .2)));
    for (const ck of clicks) ring(c, t, ck, p[0], p[1], { r0: 8, r1: 60, dur: .35, col: '255,255,255', w: 3 });
  }

  // Target, payout, win chance: each card comes out on its word, at 2.4×,
  // and all three go back on "always on screen".
  const BIG = 2.4, ROW = { x: 852, y: 470, gap: 57 };
  function cards(c, t, r) {
    for (let i = 0; i < 3; i++) {
      const a = cardOut(i), b = cardBack(i);
      if (t < a || t > b + CARD_FLY) continue;
      const go = tw(t, a, a + CARD_FLY, E.inOutCubic), back = tw(t, b, b + CARD_FLY, E.inOutCubic);
      const u = go * (1 - back), arc = Math.sin(Math.PI * (back > 0 ? back : go));
      const [px, py] = at(r, 18 + i * 120, 334), bx = ROW.x + i * (114 * BIG + ROW.gap), by = ROW.y;
      const sc = lerp(r.s, BIG, u);
      c.save(); c.translate(lerp(px, bx, u), lerp(py, by, u) - 80 * arc); c.rotate(.07 * arc * (back > 0 ? -1 : 1)); c.scale(sc, sc);
      rrect(c, -7, -7, 128, 72, 16); c.fillStyle = `rgba(13,22,28,${.94 * u})`; c.fill();
      c.strokeStyle = `rgba(52,211,153,${.6 * u})`; c.lineWidth = 2 / sc * 1.6; c.stroke();
      LuckyBet.statCard(c, i, 0, 0);
      c.restore();
      ring(c, t, a + CARD_FLY - .04, bx + 57 * BIG, by + 29 * BIG, { r0: 60, r1: 220, dur: .45, col: '52,211,153', w: 4 });
    }
    // Back in place: the row lights up once.
    const k = tw(t, cardBack(2) + CARD_FLY - .06, cardBack(2) + CARD_FLY + .06) * (1 - tw(t, Q.screen + .5, Q.screen + .9));
    if (k > 0) { const [x, y] = at(r, 12, 328); c.save(); c.globalAlpha *= k; c.strokeStyle = GREEN_TXT; c.lineWidth = 3;
      rrect(c, x, y, 366 * r.s, 70 * r.s, 14 * r.s); c.stroke(); c.restore(); }
  }
  // DEMO · FAKE MONEY: the badge comes out of the header and stamps down on "money".
  const BADGE_BIG = 4.2;
  function badgeShot(c, t, r) {
    if (t < BADGE_OUT || t > BADGE_BACK + BADGE_FLY) return;
    const go = prog(t, BADGE_OUT, Q.money), back = tw(t, BADGE_BACK, BADGE_BACK + BADGE_FLY, E.inOutCubic);
    const u = E.inOutCubic(go) * (1 - back);
    const sc = lerp(r.s, BADGE_BIG, E.outBack(go, 2.2) * (1 - back));
    const [px, py] = at(r, 74, 86), cx = 1290, cy = 500;
    const x = lerp(px + 68 * r.s, cx, u), y = lerp(py + 10 * r.s, cy, u) - 120 * Math.sin(Math.PI * (back > 0 ? back : go));
    { c.save(); c.globalCompositeOperation = 'lighter'; const g = c.createRadialGradient(x, y, 20, x, y, 520 * u);
      g.addColorStop(0, `rgba(245,158,11,${.07 * u})`); g.addColorStop(1, 'rgba(245,158,11,0)'); c.fillStyle = g; c.fillRect(x - 600, y - 600, 1200, 1200); c.restore(); }
    c.save(); c.translate(x, y); c.rotate(-.05 * u); c.scale(sc, sc);
    LuckyBet.badge(c, -68, -10, 0, `rgb(${mix3([245, 158, 11], [176, 104, 4], u).map(Math.round)})`);
    // A glint after the stamp.
    const gl = prog(t, Q.money + .12, Q.money + .7);
    if (gl > 0 && gl < 1) { c.save(); rrect(c, -68, -10, 136, 20, 6); c.clip(); c.globalCompositeOperation = 'lighter';
      const gx = lerp(-110, 110, gl), g = c.createLinearGradient(gx - 18, 0, gx + 18, 0);
      g.addColorStop(0, 'rgba(255,255,255,0)'); g.addColorStop(.5, 'rgba(255,248,230,.32)'); g.addColorStop(1, 'rgba(255,255,255,0)');
      c.fillStyle = g; c.fillRect(-68, -10, 136, 20); c.restore(); }
    c.restore();
    ring(c, t, Q.money, cx, cy, { r0: 120, r1: 520, dur: .55, col: '245,158,11', w: 7 });
  }

  // ---------------------------------------------------------------- the LuckyBet mark (opener → HERO's title)
  const KX = 1170;
  function lockup(c, t) {
    const a = tw(t, Q.lucky - .12, Q.lucky + .1), out = tw(t, T.play - .15, T.play + .15);
    if (a <= 0 || out >= 1) return;
    const w = whip(t, T.hero), x = lerp(980, KX, w), y = lerp(440, 240, w), g = lerp(1, .52, w);
    c.save(); c.globalAlpha *= a * (1 - out); c.translate(x, y); c.scale(g, g);
    const pop = lerp(1.6, 1, E.spring(prog(t, Q.lucky - .12, Q.lucky + .4), 10, 6.5));
    c.save(); c.translate(57, 57); c.scale(2.6 * pop, 2.6 * pop); c.translate(-22, -22); LuckyBet.logo(c, 0, 0, `rgb(${LuckyBet.GREEN})`); c.restore();
    const f = font(800, 112), lw = riseText(c, 'Lucky', 146, 98, t, Q.lucky - .06, { f, fill: '#f4f4f8', track: -2 });
    riseText(c, 'Bet', 146 + lw, 98, t, Q.bet - .06, { f, fill: '#f4f4f8', track: -2 });
    c.restore();
    sparks(c, t, Q.lucky - .08, x + 57 * g, y + 57 * g, { n: 34, sp: 900, spread: TAU, life: .55, g: 700, seed: 23, col: [40, 200, 120], size: 2.4 });
  }

  // ---------------------------------------------------------------- shots
  function shotOpen(c, t, sp) {
    const out = whip(t, T.hero);
    if (out >= 1) return;
    c.save(); c.translate(-1700 * out, 0);
    const up = tw(t, .05, .75, E.outExpo), b = fbm(t * .7, 3);
    Character.draw(c, { x: 520, y: 560 + (1 - up) * 520 + b * 4, scale: .84, time: t, ...sp, smile: .6,
      blink: blinkAt(t), turn: .35 + .1 * fbm(t * .4, 8), tilt: -.03 + .02 * b, look: [.9, -.05],
      rim: flicker(t, .2, .55), ledGlow: flicker(t, .35, .6), brow: tw(t, Q.lucky - .1, Q.lucky + .05) * (1 - tw(t, Q.bet_end, Q.bet_end + .3)), bodyDx: b * 3 });
    { const g = c.createRadialGradient(1440, 560, 60, 1440, 560, 760);
      g.addColorStop(0, `rgba(5,5,10,${.8 * tw(t, .1, .6)})`); g.addColorStop(1, 'rgba(5,5,10,0)');
      c.fillStyle = g; c.fillRect(560, 0, W, H); }
    wordLine(c, [{ s: 'THIS', t: Q.this - .05 }, { s: 'IS', t: Q.is - .05 }], 984, 400, t, { f: font(900, 60), track: -1, align: 'left' });
    c.restore();
  }
  // Kinetic type on the right, over the city.
  function shotWords(c, t) {
    if (t < T.hero || t > T.end + .2) return;
    c.save(); c.globalAlpha = 1 - tw(t, T.end - .1, T.end + .2);
    const block = (a, b, lines, x = KX) => {
      const fade = tw(t, a - .05, a + .15) * (1 - tw(t, b - .15, b));
      if (fade <= 0) return;
      c.save(); c.globalAlpha *= fade; c.translate((1 - fade) * 30, 0);
      lines.forEach(([words, y, size]) => wordLine(c, words, x, y, t, { f: font(900, size), track: -1, align: 'left' }));
      c.restore();
    };
    block(T.hero, T.play, [[[{ s: 'IN-GAME', t: Q.ingame - .06 }], 440, 76],
      [[{ s: 'CASINO', t: Q.casino - .06, fill: GREEN_TXT }, { s: 'APP.', t: Q.app - .06 }], 524, 76],
      [[{ s: 'FOR', t: Q.app_end }, { s: 'YOUR', t: Q.app_end + .1 }, { s: 'FIVEM', t: Q.five - .06 }, { s: 'SERVER.', t: Q.server - .06 }], 590, 40]]);
    block(T.play, T.stats, [[[{ s: 'OVER', t: Q.over - .06 }, { s: 'OR', t: Q.or - .06 }, { s: 'UNDER.', t: Q.under - .06, fill: GREEN_TXT }], 400, 66],
      [[{ s: 'SET', t: Q.set - .06 }, { s: 'YOUR', t: Q.set + .1 }, { s: 'BET.', t: Q.bet2 - .06, fill: GREEN_TXT }], 484, 66]]);
    if (t > Q.roll - .1 && t < T.stats) {
      const p = prog(t, Q.roll - .1, Q.roll + .35), s = lerp(1.35, 1, E.spring(p, 9, 6)), f = 1 - tw(t, T.stats - .15, T.stats);
      c.save(); c.translate(KX, 640); c.scale(s, s); c.globalAlpha *= clamp(p * 5) * f; c.font = font(900, 132); c.letterSpacing = '-3px';
      const g = c.createLinearGradient(0, -110, 380, 0); g.addColorStop(0, '#f4f4f8'); g.addColorStop(1, '#6ee7b7'); c.fillStyle = g; c.fillText('ROLL.', 0, 0); c.restore();
    }
    block(Q.always, BADGE_OUT + .2, [[[{ s: 'ALWAYS', t: Q.always + .02 }, { s: 'ON', t: Q.on - .06 }, { s: 'SCREEN.', t: Q.screen - .06, fill: GREEN_TXT }], 580, 84]], ROW.x);
    c.restore();
  }
  function shotEnd(c, t) {
    if (t < T.end - .02) return;
    endCard(c, t, { start: T.end, hit: HIT, from: { x: W / 2, y: 380, w: PH.w * .3 }, mark: MARK, parts: PARTS, kicker: { s: 'BUILT WITH', at: Q.built - .05 } });
    ring(c, t, T.end + .3, W / 2, 380, { r0: 60, r1: 320, dur: .5, w: 6 });
  }

  // ---------------------------------------------------------------- frame
  function camera(t) {
    const z = lerp(1.0, 1.1, tw(t, 0, T.hero, E.outCubic)) + .04 * tw(t, T.end, 15, E.outCubic);
    const x = t * 22 + 380 * whip(t, T.hero) - 200 * tw(t, T.end - .2, T.end + .4, E.inOutCubic);
    const focus = clamp(tw(t, T.hero - .1, T.hero + .3) - tw(t, T.end + .1, T.end + .6) * .3);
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
    shotWords(c, t);
    lockup(c, t);
    const p = pose(t), r = rectOf(p);
    thePhone(c, t, p);
    if (t > T.play && t < T.end) { toggleHi(c, t, r); payout(c, t, r); cards(c, t, r); }
    badgeShot(c, t, r);
    pointer(c, t, r);
    shotEnd(c, t);
    bubble(c, t, sp, T.hero + .02, T.end - .12);
    City.bokeh(c, t, lerp(.7, .35, cam.focus), cam.x);
    c.restore();
    eyeOpen(c, t);
  }

  const IM = makeImpacts();
  function sfx() {
    return [
      { t: 0, k: 'open' }, { t: Q.this - .05, k: 'swipe' }, { t: Q.lucky - .1, k: 'pop' }, { t: Q.bet - .04, k: 'slam-soft' },
      { t: T.hero - .2, k: 'whoosh' }, ...[1, 2, 3, 4].map(L => ({ t: landAt(L) + .3, k: 'badge' })), { t: Q.server - .1, k: 'whoosh-soft' },
      { t: Q.over - .08, k: 'key', n: 1 }, { t: Q.under - .1, k: 'key', n: 2 },
      { t: Q.bet2 - .05, k: 'click' }, { t: Q.bet2 - .03, k: 'key', n: 3 },
      { t: BET_AT, k: 'click' }, { t: BET_AT + .05, k: 'decode' }, { t: LAND, k: 'coin' },
      ...[0, 1, 2].map(i => ({ t: cardOut(i) + CARD_FLY - .04, k: 'pop' })), { t: Q.always - .05, k: 'swipe' }, { t: cardBack(2) + CARD_FLY - .04, k: 'slam-soft' },
      { t: BADGE_OUT, k: 'whoosh-soft' }, { t: Q.money, k: 'stamp' },
      { t: T.end - .05, k: 'riser', d: Q.rpforge - T.end }, { t: HIT, k: 'logo-hit' },
    ];
  }
  IM.add(Q.lucky, 4); IM.add(Q.bet, 5); [1, 2, 3, 4].forEach(L => IM.add(landAt(L) + .3, 1.5)); IM.add(LAND, 5);
  IM.add(cardBack(2) + CARD_FLY, 3); IM.add(Q.money, 7); IM.add(HIT, 12, .4);
  const samples = makeSamples([[T.hero - .25, T.hero + .3, 12], [T.hero + .3, Q.five + .4, 4], [Q.server - .15, T.play + .25, 6],
    [Q.over - .25, Q.over + .25, 4], [Q.and - .25, Q.roll + .1, 4], [cardOut(0), cardOut(2) + CARD_FLY, 6], [cardBack(0), cardBack(2) + CARD_FLY, 6],
    [BADGE_OUT, Q.money + .1, 8], [BADGE_BACK, BADGE_BACK + BADGE_FLY, 6], [T.end - .05, T.end + .45, 6], [HIT - .24, HIT + .26, 5]]);
  const post = makePost(IM, [T.hero]);
  const music = { drums: T.play, hit: HIT, pulse: T.hero - .3 };

  return { init, draw, samples, post, sfx, music, Q, T };
})();
window.SFX_EVENTS = Shots.sfx();
