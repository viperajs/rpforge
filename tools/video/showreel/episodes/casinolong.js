/**
 * The casino showcase, long cut (16:9, 43 s), on the owner's own footage
 * (footage/clips.js): LuckyBet running in game on their QBCore server, and the
 * ScriptForge chat and Design mode it was built in. The voice says only what
 * the footage shows — see README.md.
 *
 *   OPEN     "This is Lucky Bet:"                                  narrator; the LuckyBet mark
 *   SERVER   "a full casino running on a real Five M server."      the game; the HUD's server name
 *   BUILT    "And RP Forge built it. You describe it, … them."     the chat's files card: request, QBCore, 9 files, checks
 *   DESIGN   "Then Design mode: open the UI, … change it."         Design mode: the app, Edit's outlines and box
 *   PHONE    "In the game, it opens right from the phone."         the QBCore phone → LuckyBet
 *   BANK     "Move money in from your bank, and you're playing."   two deposits; the HUD's bank −$2,000
 *   GAMES    "Dice. Mines. Plinko. Blackjack. Roulette. Hi-Lo. The wheel."   one result per word
 *   BALANCE  "Every win and every loss lands in your balance."     a Wheel win beside a Mines loss
 *   YOURS    "Your server, your casino, in-game cash only."        the game again
 *   END      "What will you build? Built with RP Forge."           narrator; the mark lifts off his hoodie
 */
const Shots = (() => {
  // ---------------------------------------------------------------- timing
  const FALLBACK = fallbackWords([
    ['This', .26, .41], ['is', .46, .56], ['Lucky', .64, .91], ['Bet:', .96, 1.49], ['a', 1.64, 1.69], ['full', 1.76, 1.94], ['casino', 1.99, 2.56],
    ['running', 2.63, 2.88], ['on', 2.91, 3.01], ['a', 3.06, 3.11], ['real', 3.19, 3.48], ['Five', 3.58, 3.91], ['M', 3.96, 4.11], ['server.', 4.21, 4.83],
    ['And', 5.14, 5.21], ['RP', 5.29, 5.69], ['Forge', 5.79, 6.14], ['built', 6.21, 6.46], ['it.', 6.51, 6.94], ['You', 7.09, 7.17], ['describe', 7.21, 7.76],
    ['it,', 7.82, 8.04], ['and', 8.14, 8.24], ['RP', 8.31, 8.74], ['Forge', 8.84, 9.27], ['writes', 9.31, 9.56], ['the', 9.62, 9.66], ['whole', 9.74, 9.99],
    ['resource', 10.04, 10.54], ['for', 10.59, 10.69], ['QB', 10.77, 11.14], ['Core,', 11.21, 11.77], ['nine', 11.91, 12.24], ['files,', 12.31, 12.89],
    ['checked', 13.02, 13.37], ['before', 13.41, 13.66], ['you', 13.71, 13.79], ['get', 13.84, 14.04], ['them.', 14.09, 14.74], ['Then', 14.94, 15.12],
    ['Design', 15.16, 15.64], ['mode:', 15.69, 16.39], ['open', 16.57, 16.89], ['the', 16.94, 16.99], ['UI,', 17.07, 17.64], ['play', 17.75, 18.0],
    ['it,', 18.05, 18.12], ['and', 18.21, 18.29], ['click', 18.36, 18.57], ['anything', 18.61, 18.96], ['to', 19.02, 19.09], ['change', 19.14, 19.49],
    ['it.', 19.54, 19.64], ['In', 19.93, 20.03], ['the', 20.03, 20.08], ['game,', 20.13, 20.43], ['it', 20.52, 20.62], ['opens', 20.67, 21.04],
    ['right', 21.12, 21.34], ['from', 21.39, 21.54], ['the', 21.54, 21.62], ['phone.', 21.69, 22.42], ['Move', 22.57, 22.77], ['money', 22.82, 23.02],
    ['in', 23.07, 23.17], ['from', 23.22, 23.32], ['your', 23.34, 23.44], ['bank,', 23.52, 23.79], ['and', 23.87, 23.95], ["you're", 23.97, 24.07],
    ['playing.', 24.15, 24.6], ['Dice.', 24.79, 25.49], ['Mines.', 25.69, 26.19], ['Plinko.', 26.4, 26.97], ['Blackjack.', 27.1, 27.75],
    ['Roulette.', 28.0, 28.48], ['Hi-Lo.', 28.6, 29.2], ['The', 29.28, 29.35], ['wheel.', 29.45, 30.03], ['Every', 30.27, 30.55], ['win', 30.62, 30.9],
    ['and', 30.95, 31.02], ['every', 31.1, 31.35], ['loss', 31.42, 31.75], ['lands', 31.82, 32.12], ['in', 32.15, 32.2], ['your', 32.22, 32.32],
    ['balance.', 32.37, 33.15], ['Your', 33.3, 33.45], ['server,', 33.57, 33.97], ['your', 34.06, 34.18], ['casino,', 34.23, 34.88],
    ['in-game', 34.96, 35.38], ['cash', 35.46, 35.81], ['only.', 35.86, 36.53], ['What', 36.71, 36.83], ['will', 36.86, 36.96], ['you', 37.01, 37.08],
    ['build?', 37.16, 37.71], ['Built', 37.88, 38.16], ['with', 38.21, 38.33], ['RP', 38.41, 38.83], ['Forge.', 38.93, 39.48],
  ]);
  const CUES = [['this', /^this/], ['is', /^is$/], ['lucky', /^lucky/], ['bet', /^bet/], ['full', /^full/], ['real', /^real/], ['server', /^server/],
    ['and', /^and$/], ['rp', /^rp$/], ['built', /^built/], ['describe', /^describe/], ['writes', /^writes/], ['qb', /^qb$/], ['nine', /^nine/],
    ['checked', /^checked/], ['then', /^then/], ['design', /^design/], ['open', /^open$/], ['play', /^play$/], ['click', /^click/], ['change', /^change/],
    ['in', /^in$/], ['opens', /^opens/], ['phone', /^phone/], ['move', /^move/], ['bank', /^bank/], ['dice', /^dice/], ['mines', /^mines/],
    ['plinko', /^plinko/], ['blackjack', /^blackjack/], ['roulette', /^roulette/], ['hilo', /^hi-?lo/], ['wheel', /^wheel/], ['every', /^every/],
    ['win', /^win$/], ['loss', /^loss/], ['balance', /^balance/], ['your', /^your$/], ['your2', /^your$/], ['ingame', /^in-?game/], ['only', /^only/],
    ['what', /^what/], ['build', /^build$/], ['built2', /^built/], ['rp2', /^rp$/]];
  const VOD = window.VO || null;
  const Q = cueTimes(VOD ? VOD.words : FALLBACK, CUES);
  const speech = makeSpeech(VOD, FALLBACK);
  const T = {
    server: Math.max(Q.full - .3, Q.bet_end + .05), built: Math.max(Q.and - .15, Q.server_end + .05), design: Q.then - .2, phone: Q.in - .15,
    bank: Q.move - .15, games: Q.dice - .24, balance: Q.every - .2, yours: Q.your - .2, end: Q.what - .2,
  };
  const HIT = Q.rp2 + .04;
  const duration = 43;

  let MARK, PARTS = [];
  function init({ mark }) { MARK = mark; PARTS = splitLogo(mark); }
  const GREEN = '#34d399', RED = '#f87171', AMBER = '#fbbf24';

  // ---------------------------------------------------------------- pieces
  // Whip in at a, out at b (the shots slide past each other with motion blur).
  const slide = (t, a, b) => { const i = a <= 0 ? 1 : whip(t, a), o = whip(t, b); return i <= 0 || o >= 1 ? null : 1700 * (1 - i) - 1700 * o; };
  const phone = Footage.phone, hi = Footage.box;
  const pulse = (t, a, b) => tw(t, a - .08, a + .12) * (1 - tw(t, b - .15, b));
  // Footage filling the frame, pushed in from 1 to z around source point (fx, fy).
  function bleed(c, id, u, z, fx = 960, fy = 540, dim = .12) {
    const s = z, x = W / 2 - fx * s + (fx - 960) * 1, y = H / 2 - fy * s + (fy - 540) * 1;
    Footage.draw(c, id, u, x, y, 1920 * s, 1080 * s);
    if (dim > 0) { c.fillStyle = `rgba(4,4,10,${dim})`; c.fillRect(0, 0, W, H); }
    return { x, y, s };
  }
  // A lower-third gradient for type over footage.
  function shade(c, a, side = 'left') {
    const g = side === 'left' ? c.createLinearGradient(0, 0, 1150, 0) : c.createLinearGradient(0, H, 0, H - 520);
    g.addColorStop(0, `rgba(4,4,10,${.82 * a})`); g.addColorStop(1, 'rgba(4,4,10,0)'); c.fillStyle = g; c.fillRect(0, 0, W, H);
  }
  const lines = (c, t, x, specs, o = {}) => specs.forEach(([words, y, size, extra]) =>
    wordLine(c, words, x, y, t, { f: font(900, size), track: -1, align: 'left', ...o, ...(extra || {}) }));
  function tag(c, t, at, x, y, label, col = GREEN) {
    const a = tw(t, at - .05, at + .2, E.outBack);
    if (a <= 0) return;
    c.save(); c.translate(x, y); c.scale(clamp(a, 0, 1.2), clamp(a, 0, 1.2)); chip(c, 0, -26, label, { col, f: font(800, 24, 'ui'), h: 52 }); c.restore();
  }

  // ---------------------------------------------------------------- OPEN
  function lockup(c, t, x, y) {
    const a = tw(t, Q.lucky - .12, Q.lucky + .1);
    if (a <= 0) return;
    c.save(); c.globalAlpha *= a; c.translate(x, y);
    const pop = lerp(1.6, 1, E.spring(prog(t, Q.lucky - .12, Q.lucky + .4), 10, 6.5));
    c.save(); c.translate(57, 57); c.scale(2.6 * pop, 2.6 * pop); c.translate(-22, -22); LuckyBet.logo(c, 0, 0, `rgb(${LuckyBet.GREEN})`); c.restore();
    const f = font(800, 112), lw = riseText(c, 'Lucky', 146, 98, t, Q.lucky - .06, { f, fill: '#f4f4f8', track: -2 });
    riseText(c, 'Bet', 146 + lw, 98, t, Q.bet - .06, { f, fill: '#f4f4f8', track: -2 });
    c.restore();
    sparks(c, t, Q.lucky - .08, x + 57, y + 57, { n: 34, sp: 900, spread: TAU, life: .55, g: 700, seed: 23, col: [40, 200, 120], size: 2.4 });
  }
  function narrator(c, t, sp, x, y, s, up) {
    const b = fbm(t * .7, 3);
    Character.draw(c, { x, y: y + (1 - up) * 560 + b * 4, scale: s, time: t, ...sp, smile: .6, blink: blinkAt(t), turn: .35 + .1 * fbm(t * .4, 8),
      tilt: -.03 + .02 * b, look: [.9, -.05], rim: flicker(t, .2, .55), ledGlow: flicker(t, .35, .6), bodyDx: b * 3 });
  }
  function darkRight(c, a) {
    const g = c.createRadialGradient(1440, 560, 60, 1440, 560, 760);
    g.addColorStop(0, `rgba(5,5,10,${.8 * a})`); g.addColorStop(1, 'rgba(5,5,10,0)'); c.fillStyle = g; c.fillRect(560, 0, W, H);
  }
  function shotOpen(c, t, sp) {
    const dx = slide(t, 0, T.server); if (dx === null) return;
    c.save(); c.translate(dx, 0);
    narrator(c, t, sp, 520, 560, .84, tw(t, .05, .75, E.outExpo));
    darkRight(c, tw(t, .1, .6));
    wordLine(c, [{ s: 'THIS', t: Q.this - .05 }, { s: 'IS', t: Q.is - .05 }], 984, 400, t, { f: font(900, 60), track: -1, align: 'left' });
    lockup(c, t, 980, 440);
    c.restore();
  }

  // ---------------------------------------------------------------- SERVER: the game
  function shotServer(c, t) {
    const dx = slide(t, T.server, T.built); if (dx === null) return;
    c.save(); c.translate(dx, 0);
    const u = .2 + (t - T.server) * .9, f = bleed(c, 'g_wide', u, lerp(1.0, 1.07, prog(t, T.server, T.built)), 760, 540);
    shade(c, 1, 'bottom');
    hi(c, f, [56, 95, 357, 72], pulse(t, Q.real, T.built), GREEN, 4);
    tag(c, t, T.server + .25, 330, 810, 'REAL GAMEPLAY · QBCORE SERVER');
    lines(c, t, 330, [[[{ s: 'A', t: Q.full - .2 }, { s: 'FULL', t: Q.full - .06 }, { s: 'CASINO', t: Q.full + .2, fill: GREEN }], 900, 76],
      [[{ s: 'ON', t: Q.real - .3 }, { s: 'A', t: Q.real - .2 }, { s: 'REAL', t: Q.real - .06 }, { s: 'FIVEM', t: Q.server - .4 }, { s: 'SERVER.', t: Q.server - .06 }], 980, 56]]);
    c.restore();
  }

  // ---------------------------------------------------------------- BUILT: the files card
  // Parts of the chat's files card (its own px).
  const CARD = { title: [16, 22, 476, 32], badge: [498, 24, 84, 26], files: [16, 52, 230, 22], checks: [12, 142, 756, 32],
    tabs: [12, 194, 756, 28], verif: [12, 455, 756, 290], open: [18, 822, 236, 42] };
  function cardPose(t) {
    const K = [[T.built, .92, 390, 495, 1400, 545], [Q.describe - .3, .92, 390, 495, 1400, 545], [Q.describe + .2, 1.5, 300, 80, 1200, 300],
      [Q.nine - .15, 1.5, 300, 80, 1200, 300], [Q.checked - .2, 1.2, 390, 470, 1330, 470], [Q.checked + 1.0, 1.2, 390, 470, 1330, 470], [Q.then - .75, .92, 390, 495, 1400, 545]];
    let p = K[0];
    for (let i = 0; i < K.length - 1; i++) { const a = K[i], b = K[i + 1];
      if (t >= a[0]) { const k = E.inOutCubic(prog(t, a[0], b[0])); p = a.map((v, j) => j ? lerp(v, b[j], k) : v); } }
    const [, s, fx, fy, sx, sy] = p;
    return { x: sx - fx * s, y: sy - fy * s, s };
  }
  // README until "nine files", the tabs (fxmanifest, config, server) through
  // them, the README's verification table on "checked", then the click on Open Design mode.
  const cardU = t => t < Q.nine - .3 ? lerp(0, 1.85, prog(t, T.built, Q.nine - .3))
    : t < Q.checked - .1 ? lerp(1.85, 3.25, prog(t, Q.nine - .3, Q.checked - .1)) : lerp(3.25, 3.95, prog(t, Q.checked - .1, T.design));
  function shotBuilt(c, t) {
    const dx = slide(t, T.built, T.design); if (dx === null) return;
    c.save(); c.translate(dx, 0);
    const f = cardPose(t), u = cardU(t);
    rrect(c, f.x - 10, f.y - 10, 780 * f.s + 20, 990 * f.s + 20, 22); c.fillStyle = 'rgba(0,0,0,.5)'; c.fill();
    c.save(); rrect(c, f.x, f.y, 780 * f.s, 990 * f.s, 16); c.clip(); Footage.draw(c, 'd_card', u, f.x, f.y, 780 * f.s, 990 * f.s); c.restore();
    panelEdge(c, f.x, f.y, 780 * f.s, 990 * f.s);
    hi(c, f, CARD.title, pulse(t, Q.describe, Q.qb));
    hi(c, f, CARD.badge, pulse(t, Q.qb, Q.nine + .6));
    hi(c, f, CARD.files, pulse(t, Q.nine, Q.checked));
    hi(c, f, CARD.tabs, pulse(t, Q.nine + .15, Q.checked));
    hi(c, f, CARD.checks, pulse(t, Q.checked, Q.then - .8));
    hi(c, f, CARD.verif, pulse(t, Q.checked + .3, Q.then - .8));
    hi(c, f, CARD.open, pulse(t, Q.then - .7, T.design + .3), '#ff8a3d');
    // Type on the left.
    c.save(); shade(c, .9);
    const blk = (a, b, specs) => { const k = tw(t, a - .05, a + .15) * (1 - tw(t, b - .15, b)); if (k <= 0) return;
      c.save(); c.globalAlpha *= k; c.translate((1 - k) * 30, 0); lines(c, t, 110, specs); c.restore(); };
    blk(T.built, Q.describe - .15, [[[{ s: 'BUILT', t: Q.rp - .06 }, { s: 'BY', t: Q.rp + .1 }], 470, 84], [[{ s: 'RPFORGE.', t: Q.built - .06, fill: '#ff8a3d' }], 566, 96]]);
    blk(Q.describe - .15, Q.nine - .2, [[[{ s: 'YOU', t: Q.describe - .2 }, { s: 'DESCRIBE', t: Q.describe - .06 }, { s: 'IT.', t: Q.describe + .3 }], 440, 72],
      [[{ s: 'IT', t: Q.writes - .1 }, { s: 'WRITES', t: Q.writes - .02 }, { s: 'THE', t: Q.writes + .3 }], 522, 72],
      [[{ s: 'WHOLE', t: Q.writes + .4 }, { s: 'RESOURCE.', t: Q.writes + .7, fill: GREEN }], 604, 72]]);
    blk(Q.nine - .2, T.design, [[[{ s: 'QBCORE', t: Q.nine - .3 }, { s: '·', t: Q.nine - .15 }, { s: '9', t: Q.nine - .06 }, { s: 'FILES.', t: Q.nine + .3 }], 470, 72],
      [[{ s: 'CHECKED', t: Q.checked - .06, fill: GREEN }, { s: 'FIRST.', t: Q.checked + .4 }], 556, 72]]);
    c.restore();
    c.restore();
  }
  function panelEdge(c, x, y, w, h) {
    c.save(); c.lineWidth = 1.5; c.strokeStyle = 'rgba(255,255,255,.12)'; rrect(c, x, y, w, h, 16); c.stroke();
    const e = c.createLinearGradient(x, 0, x + w, 0); e.addColorStop(0, 'rgba(255,140,60,0)'); e.addColorStop(.5, 'rgba(255,140,60,.8)'); e.addColorStop(1, 'rgba(255,140,60,0)');
    c.strokeStyle = e; c.lineWidth = 2; c.beginPath(); c.moveTo(x + 16, y + .5); c.lineTo(x + w - 16, y + .5); c.stroke(); c.restore();
  }

  // ---------------------------------------------------------------- DESIGN
  // Design mode's phone: Open → the app (lobby, wallet, HiLo), then Edit's outlines and box.
  function designClip(t) {
    const e0 = Q.click - .3;
    if (t < e0) { const k = prog(t, T.design, e0); return ['d_phone', k < .45 ? lerp(.1, 2.6, k / .45) : lerp(2.6, 7.6, (k - .45) / .55)]; }
    return ['d_edit', lerp(.2, 2.9, prog(t, e0, T.phone))];
  }
  function shotDesign(c, t) {
    const dx = slide(t, T.design, T.phone); if (dx === null) return;
    c.save(); c.translate(dx, 0);
    const [id, u] = designClip(t);
    const f = phone(c, id, u, 1330, 548, .84, 'design');
    // Edit's box says what an edit costs; the episodes show no prices.
    if (id === 'd_edit') { c.fillStyle = 'rgb(17,24,33)'; c.fillRect(f.x + 108 * f.s, f.y + 182 * f.s, 190 * f.s, 22 * f.s); }
    tag(c, t, T.design + .2, 1330 - 120, 50, 'DESIGN MODE', '#ff8a3d');
    shade(c, .9);
    lines(c, t, 110, [[[{ s: 'DESIGN', t: Q.design - .06 }, { s: 'MODE.', t: Q.design + .25, fill: '#ff8a3d' }], 420, 84],
      [[{ s: 'OPEN', t: Q.open - .06 }, { s: 'IT.', t: Q.open + .2 }, { s: 'PLAY', t: Q.play - .06 }, { s: 'IT.', t: Q.play + .15 }], 516, 64],
      [[{ s: 'CLICK', t: Q.click - .06 }, { s: 'ANYTHING.', t: Q.click + .2, fill: GREEN }], 600, 64],
      [[{ s: 'CHANGE', t: Q.change - .06 }, { s: 'IT.', t: Q.change + .2 }], 684, 64]]);
    c.restore();
  }

  // ---------------------------------------------------------------- PHONE: the game, from the phone
  function shotPhone(c, t) {
    const dx = slide(t, T.phone, T.bank); if (dx === null) return;
    c.save(); c.translate(dx, 0);
    const u = .3 + (t - T.phone) * 1.25, z = lerp(1, 1.32, tw(t, T.phone + 1.0, T.bank, E.inOutCubic));
    bleed(c, 'g_open', u, z, 1650, 560);
    shade(c, 1, 'bottom');
    lines(c, t, 330, [[[{ s: 'IN', t: Q.in - .06 }, { s: 'THE', t: Q.in + .05 }, { s: 'GAME,', t: Q.in + .15 }], 900, 76],
      [[{ s: 'IT', t: Q.opens - .15 }, { s: 'OPENS', t: Q.opens - .06 }, { s: 'FROM', t: Q.opens + .5 }, { s: 'THE', t: Q.opens + .7 }, { s: 'PHONE.', t: Q.phone - .06, fill: GREEN }], 980, 56]]);
    c.restore();
  }

  // ---------------------------------------------------------------- BANK: deposits, the HUD's bank
  function shotBank(c, t) {
    const dx = slide(t, T.bank, T.games); if (dx === null) return;
    c.save(); c.translate(dx, 0);
    const f = phone(c, 'p_wallet', 1.2 + (t - T.bank) * 1.5, 700, 540, .98);
    hi(c, f, [40, 132, 400, 42], pulse(t, Q.move, T.games), GREEN, 3);    // Deposited $1,000
    // The HUD card, as the game shows it.
    const hu = 1.2 + (t - T.bank), hs = 1.35, hx = 1170, hy = 330;
    const a = tw(t, T.bank + .1, T.bank + .4, E.outBack);
    c.save(); c.globalAlpha *= clamp(a); c.translate(hx + 357 * hs / 2, hy + 202 * hs / 2); c.scale(lerp(.85, 1, clamp(a)), lerp(.85, 1, clamp(a))); c.translate(-hx - 357 * hs / 2, -hy - 202 * hs / 2);
    rrect(c, hx - 8, hy - 8, 357 * hs + 16, 202 * hs + 16, 16); c.fillStyle = 'rgba(0,0,0,.55)'; c.fill();
    c.save(); rrect(c, hx, hy, 357 * hs, 202 * hs, 12); c.clip(); Footage.draw(c, 'hud', hu, hx, hy, 357 * hs, 202 * hs); c.restore();
    hi(c, { x: hx, y: hy, s: hs }, [12, 140, 336, 48], pulse(t, Q.bank - .15, T.games), RED, 2);
    c.restore();
    tag(c, t, T.bank + .3, hx, hy - 50, 'THE GAME’S OWN HUD', '#7cc0ff');
    lines(c, t, hx, [[[{ s: 'MOVE', t: Q.move - .06 }, { s: 'MONEY', t: Q.move + .2 }, { s: 'IN', t: Q.move + .45 }], 720, 64],
      [[{ s: 'FROM', t: Q.bank - .3 }, { s: 'YOUR', t: Q.bank - .18 }, { s: 'BANK.', t: Q.bank - .06, fill: GREEN }], 800, 64]]);
    c.restore();
  }

  // ---------------------------------------------------------------- GAMES: one result per word
  const GAMES = [['DICE', 'p_dice', 5.6, 2.4, 'dice'], ['MINES', 'p_mines', 4.5, 2.0, 'mines'], ['PLINKO', 'p_plinko', 2.4, 2.5, 'plinko'],
    ['BLACKJACK', 'p_blackjack', 3.4, 3.0, 'blackjack'], ['ROULETTE', 'p_roulette', 4.6, 2.2, 'roulette'], ['HI-LO', 'p_hilo', 4.6, 3.0, 'hilo'],
    ['WHEEL', 'p_wheel', 5.0, 3.0, 'wheel']];
  const gStart = i => (i ? Q[GAMES[i][4]] - .12 : T.games), gEnd = i => (i < GAMES.length - 1 ? gStart(i + 1) : T.balance);
  const gameAt = t => { for (let i = GAMES.length - 1; i >= 0; i--) if (t >= gStart(i)) return i; return 0; };
  const gameU = (i, t) => GAMES[i][2] - (gEnd(i) - t) * GAMES[i][3];
  function shotGames(c, t) {
    const dx = slide(t, T.games, T.balance); if (dx === null) return;
    c.save(); c.translate(dx, 0);
    const i = gameAt(t), [name, id] = GAMES[i];
    // Each cut: the new phone drops in, a flash.
    const k = tw(t, gStart(i), gStart(i) + .16, E.outCubic);
    phone(c, id, gameU(i, t), 700, 540 + (i ? (1 - k) * -60 : 0), .98);
    if (i) { const fl = 1 - tw(t, gStart(i), gStart(i) + .12); if (fl > 0) { c.save(); c.globalCompositeOperation = 'lighter'; c.fillStyle = `rgba(255,255,255,${.18 * fl})`; c.fillRect(0, 0, W, H); c.restore(); } }
    // The name, and the seven in a column.
    const p = prog(t, gStart(i) - .02, gStart(i) + .3), s = lerp(1.25, 1, E.spring(p, 10, 6.5));
    c.save(); c.translate(1080, 560); c.scale(s, s); c.globalAlpha *= clamp(p * 5); c.font = font(900, 132); c.letterSpacing = '-3px';
    const g = c.createLinearGradient(0, -110, 520, 0); g.addColorStop(0, '#f4f4f8'); g.addColorStop(1, '#6ee7b7'); c.fillStyle = g; c.fillText(name, 0, 0); c.restore();
    text(c, `${String(i + 1).padStart(2, '0')} / 07`, 1086, 420, { f: font(700, 26, 'mono'), fill: 'rgba(240,240,245,.55)', track: 4 });
    let x = 1086; for (let j = 0; j < GAMES.length; j++) { const on = j === i, done = j < i;
      c.font = font(800, 22, 'ui'); const w = c.measureText(GAMES[j][0]).width;
      text(c, GAMES[j][0], x, 680, { f: font(800, 22, 'ui'), fill: on ? GREEN : done ? 'rgba(240,240,245,.55)' : 'rgba(240,240,245,.22)', track: 1 });
      if (on) { c.fillStyle = GREEN; c.fillRect(x, 692, w, 3); }
      x += w + 22; }
    c.restore();
  }

  // ---------------------------------------------------------------- BALANCE: a win beside a loss
  function shotBalance(c, t) {
    const dx = slide(t, T.balance, T.yours); if (dx === null) return;
    c.save(); c.translate(dx, 0);
    const a = tw(t, T.balance, T.balance + .35, E.outCubic);
    const L = phone(c, 'p_mineloss', 1.6 + (t - T.balance) * .6, lerp(700, 640, a), 590, .8);
    const R = phone(c, 'p_wheel', 4.0 + (t - T.balance) * .45, lerp(700, 1280, a), 590, .8);
    const pill = [269, 68, 121, 54];
    hi(c, R, pill, pulse(t, Q.win, T.yours), GREEN, 4); hi(c, L, pill, pulse(t, Q.loss, T.yours), RED, 4);
    wordLine(c, [{ s: 'EVERY', t: Q.every - .06 }, { s: 'WIN', t: Q.win - .06, fill: GREEN }], 1280, 110, t, { f: font(900, 64), track: -1, align: 'center' });
    wordLine(c, [{ s: 'EVERY', t: Q.loss - .3 }, { s: 'LOSS', t: Q.loss - .06, fill: RED }], 640, 110, t, { f: font(900, 64), track: -1, align: 'center' });
    const b = tw(t, Q.balance - .3, Q.balance, E.outBack);
    if (b > 0) { c.save(); c.globalAlpha *= clamp(b); const w = chip(c, -9999, -9999, 'LANDS IN YOUR BALANCE', { f: font(800, 30, 'ui'), h: 64 });
      c.translate(960, 1010); c.scale(clamp(b, 0, 1.2), clamp(b, 0, 1.2)); chip(c, -w / 2, -32, 'LANDS IN YOUR BALANCE', { col: GREEN, f: font(800, 30, 'ui'), h: 64 }); c.restore(); }
    c.restore();
  }

  // ---------------------------------------------------------------- YOURS
  function shotYours(c, t) {
    const dx = slide(t, T.yours, T.end); if (dx === null) return;
    c.save(); c.translate(dx, 0);
    bleed(c, 'g_wide', 1.2 + (t - T.yours) * 1.0, lerp(1.04, 1.12, prog(t, T.yours, T.end)), 1100, 560);
    shade(c, 1, 'bottom');
    lines(c, t, 330, [[[{ s: 'YOUR', t: Q.your - .06 }, { s: 'SERVER.', t: Q.your + .2 }, { s: 'YOUR', t: Q.your2 - .06 }, { s: 'CASINO.', t: Q.your2 + .15, fill: GREEN }], 930, 76]]);
    const k = tw(t, Q.ingame - .08, Q.ingame + .25, E.outBack);
    if (k > 0) { c.save(); c.translate(334, 1000); c.scale(clamp(k, 0, 1.2), clamp(k, 0, 1.2)); chip(c, 0, -28, 'IN-GAME CASH ONLY', { col: AMBER, f: font(800, 26, 'ui'), h: 56 }); c.restore(); }
    c.restore();
  }

  // ---------------------------------------------------------------- END
  const NX = 520, NY = 560, NS = .84;
  const chest = () => ({ x: NX + 260 * NS, y: NY + 450 * NS, w: 120 * NS });
  function shotEnd(c, t, sp) {
    if (t < T.end - .25) return;
    const inP = whip(t, T.end), gone = tw(t, Q.built2 - .3, Q.built2 + .1);
    c.save(); c.translate(-1700 * (1 - inP), 0);
    if (gone < 1) { c.save(); c.globalAlpha *= 1 - gone; narrator(c, t, sp, NX, NY, NS, 1); darkRight(c, 1);
      wordLine(c, [{ s: 'WHAT', t: Q.what - .06 }, { s: 'WILL', t: Q.what + .1 }, { s: 'YOU', t: Q.what + .25 }], 980, 470, t, { f: font(900, 76), track: -1, align: 'left' });
      wordLine(c, [{ s: 'BUILD?', t: Q.build - .06, fill: '#ff8a3d' }], 980, 566, t, { f: font(900, 96), track: -2, align: 'left' }); c.restore(); }
    c.restore();
    const ch = chest();
    endCard(c, t, { start: Q.built2 - .3, hit: HIT, from: { x: ch.x, y: ch.y, w: ch.w }, mark: MARK, parts: PARTS, kicker: { s: 'BUILT WITH', at: Q.built2 - .05 } });
  }

  // ---------------------------------------------------------------- frame
  const FULL = [[T.server, T.built], [T.phone, T.bank], [T.yours, T.end]];
  const onFootage = t => FULL.some(([a, b]) => t > a + .25 && t < b - .25);
  function camera(t) {
    const z = lerp(1.0, 1.1, tw(t, 0, T.server, E.outCubic)) + .04 * tw(t, T.end, duration, E.outCubic);
    const x = t * 22 + 380 * whip(t, T.server) - 200 * tw(t, T.end - .2, T.end + .4, E.inOutCubic);
    const focus = clamp(tw(t, T.server - .1, T.server + .3) - tw(t, T.end - .1, T.end + .3) * .6);
    return { zoom: z, x, y: 0, focus, dim: .42 * focus };
  }
  // The clip frames a frame at t needs.
  function uses(t) {
    const L = [];
    if (t > T.server - .3 && t < T.built + .3) L.push(['g_wide', .2 + (t - T.server) * .9]);
    if (t > T.built - .3 && t < T.design + .3) L.push(['d_card', cardU(t)]);
    if (t > T.design - .3 && t < T.phone + .3) L.push(designClip(t));
    if (t > T.phone - .3 && t < T.bank + .3) L.push(['g_open', .3 + (t - T.phone) * 1.25]);
    if (t > T.bank - .3 && t < T.games + .3) L.push(['p_wallet', 1.2 + (t - T.bank) * 1.5], ['hud', 1.2 + (t - T.bank)]);
    if (t > T.games - .3 && t < T.balance + .3) { const i = gameAt(t); L.push([GAMES[i][1], gameU(i, t)]); }
    if (t > T.balance - .3 && t < T.yours + .3) L.push(['p_mineloss', 1.6 + (t - T.balance) * .6], ['p_wheel', 4.0 + (t - T.balance) * .45]);
    if (t > T.yours - .3 && t < T.end + .3) L.push(['g_wide', 1.2 + (t - T.yours) * 1.0]);
    return L;
  }
  const prepare = t => Footage.need([...uses(t - 1 / 240), ...uses(t + 1 / 240)]);
  function draw(c, t) {
    const sp = speech(t);
    const [sx, sy] = IM.shake(t);
    c.save(); c.translate(sx, sy);
    const cam = camera(t);
    City.draw(c, t, cam);
    City.rain(c, t, lerp(.9, .35, cam.focus), cam.x);
    shotOpen(c, t, sp); shotServer(c, t); shotBuilt(c, t); shotDesign(c, t); shotPhone(c, t); shotBank(c, t);
    shotGames(c, t); shotBalance(c, t); shotYours(c, t); shotEnd(c, t, sp);
    bubble(c, t, sp, T.server + .05, T.end - .12);
    if (!onFootage(t)) City.bokeh(c, t, lerp(.7, .35, cam.focus), cam.x);
    c.restore();
    eyeOpen(c, t);
  }

  const IM = makeImpacts();
  function sfx() {
    const cuts = [T.server, T.built, T.design, T.phone, T.bank, T.games, T.balance, T.yours, T.end];
    return [
      { t: 0, k: 'open' }, { t: Q.this - .05, k: 'swipe' }, { t: Q.lucky - .1, k: 'pop' }, { t: Q.bet - .04, k: 'slam-soft' },
      ...cuts.map(c => ({ t: c - .2, k: 'whoosh' })),
      { t: Q.real, k: 'badge' }, { t: Q.describe, k: 'badge' }, { t: Q.qb, k: 'badge' }, { t: Q.nine, k: 'badge' }, { t: Q.checked, k: 'success-soft' },
      { t: Q.then - .7, k: 'click' }, { t: Q.click, k: 'click' }, { t: Q.design, k: 'badge' },
      { t: Q.move, k: 'key', n: 1 }, { t: Q.bank - .1, k: 'stamp' },
      ...GAMES.map((g, i) => ({ t: gStart(i), k: i ? 'zap' : 'pop' })), { t: gEnd(0) - .25, k: 'coin' }, { t: gEnd(1) - .3, k: 'coin' }, { t: gEnd(5) - .25, k: 'coin' }, { t: gEnd(6) - .25, k: 'coin' },
      { t: Q.win, k: 'coin' }, { t: Q.loss, k: 'slash' }, { t: Q.balance - .2, k: 'success-soft' }, { t: Q.ingame - .05, k: 'stamp' },
      { t: Q.built2 - .35, k: 'riser', d: HIT - Q.built2 + .35 }, { t: HIT, k: 'logo-hit' },
    ];
  }
  IM.add(Q.bet, 5); IM.add(Q.bank - .1, 4); GAMES.forEach((g, i) => IM.add(gStart(i), i ? 2.5 : 3)); IM.add(Q.ingame, 5); IM.add(HIT, 12, .4);
  const cuts = [T.server, T.built, T.design, T.phone, T.bank, T.games, T.balance, T.yours, T.end];
  const samples = makeSamples([...cuts.map(c => [c - .25, c + .3, 10]), ...GAMES.map((g, i) => [gStart(i) - .02, gStart(i) + .18, 5]),
    [Q.built2 - .3, HIT + .3, 6]]);
  const basePost = makePost(IM, cuts);
  // Footage carries its own highlights: a higher bloom threshold keeps the
  // game's sky and the app's bright green buttons from glowing over the frame.
  const onPanels = t => t > T.server + .25 && t < T.end - .25;
  const post = t => { const p = basePost(t);
    if (onFootage(t)) { p.threshold = .9; p.bloom *= .6; p.streak *= .5; } else if (onPanels(t)) { p.threshold = .88; p.bloom *= .7; p.streak *= .6; }
    return p; };
  const music = { drums: T.server, hit: HIT, pulse: T.server - 1.2, bars: Math.max(6, Math.round((HIT - T.server) / 1.84)) };

  return { init, draw, prepare, samples, post, sfx, music, Q, T, duration };
})();
window.SFX_EVENTS = Shots.sfx();
