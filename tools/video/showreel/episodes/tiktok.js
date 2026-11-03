/**
 * The short again for TikTok (9:16, 25 s), which took the first one down for
 * its casino content. The same owner's footage told as a build story: what
 * RPForge built, how it was built, that it runs in game. No casino, bet or
 * win in the words or on screen, no payouts, no table games played; the
 * currency said out loud and a "no real money" label from the first frame.
 * Everything sits inside TikTok's safe area (its tabs on top, its buttons on
 * the right, the caption at the bottom), and it starts on the game, not black.
 *
 *   HOOK    "This phone app runs on a real Five M server,"            the game, the app on its phone
 *   BUILT   "and RP Forge built it. You describe it, … them."         the chat's files card: request, 9 files, the checks
 *   DESIGN  "Then open Design mode, click anything, and change it."    Design mode: the app, Edit's outlines and box
 *   GAME    "In the game, it opens right from the phone."             the QBCore phone → the app
 *   CASH    "In-game currency only, no real money."                   the game again
 *   END     "What will you build? Built with RP Forge."               the mark lifts off his hoodie
 */
setFormat(1080, 1920);
const Shots = (() => {
  // ---------------------------------------------------------------- timing
  const FALLBACK = fallbackWords([
    ['This', .26, .43], ['phone', .51, .79], ['app', .86, 1.06], ['runs', 1.14, 1.44], ['on', 1.46, 1.56], ['a', 1.58, 1.64], ['real', 1.71, 1.99],
    ['Five', 2.06, 2.38], ['M', 2.44, 2.58], ['server,', 2.66, 2.98], ['and', 3.1, 3.17], ['RP', 3.25, 3.65], ['Forge', 3.73, 4.08], ['built', 4.12, 4.38],
    ['it.', 4.42, 4.83], ['You', 4.97, 5.05], ['describe', 5.1, 5.6], ['it,', 5.65, 5.78], ['RP', 5.88, 6.28], ['Forge', 6.35, 6.7], ['writes', 6.75, 7.0],
    ['the', 7.05, 7.1], ['whole', 7.15, 7.4], ['resource:', 7.45, 8.3], ['nine', 8.45, 8.75], ['files,', 8.82, 9.32], ['checked', 9.45, 9.77],
    ['before', 9.82, 10.04], ['you', 10.1, 10.17], ['get', 10.22, 10.42], ['them.', 10.47, 10.99], ['Then', 11.21, 11.39], ['open', 11.46, 11.81],
    ['Design', 11.87, 12.31], ['mode,', 12.37, 12.69], ['click', 12.81, 13.02], ['anything,', 13.06, 13.49], ['and', 13.54, 13.62], ['change', 13.69, 14.12],
    ['it.', 14.16, 14.56], ['In', 14.71, 14.81], ['the', 14.81, 14.87], ['game,', 14.91, 15.24], ['it', 15.31, 15.37], ['opens', 15.41, 15.79],
    ['right', 15.87, 16.09], ['from', 16.14, 16.29], ['the', 16.29, 16.36], ['phone.', 16.46, 17.16], ['In-game', 17.34, 17.77], ['currency', 17.84, 18.34],
    ['only,', 18.41, 18.82], ['no', 18.89, 19.07], ['real', 19.14, 19.41], ['money.', 19.46, 20.02], ['What', 20.16, 20.27], ['will', 20.29, 20.36],
    ['you', 20.41, 20.49], ['build?', 20.57, 21.11], ['Built', 21.29, 21.54], ['with', 21.59, 21.71], ['RP', 21.79, 22.19], ['Forge.', 22.27, 22.76],
  ]);
  const CUES = [['this', /^this/], ['phone', /^phone/], ['app', /^app/], ['runs', /^runs/], ['real', /^real/], ['server', /^server/], ['and', /^and$/],
    ['rp', /^rp$/], ['built', /^built/], ['it', /^it$/], ['you', /^you$/], ['describe', /^describe/], ['writes', /^writes/], ['resource', /^resource/],
    ['nine', /^nine/], ['checked', /^checked/], ['then', /^then/], ['open', /^open$/], ['design', /^design/], ['click', /^click/], ['change', /^change/],
    ['in', /^in$/], ['opens', /^opens/], ['phone2', /^phone/], ['ingame', /^in-?game/], ['currency', /^currency/], ['no', /^no$/], ['real2', /^real$/], ['money', /^money/],
    ['what', /^what/], ['build', /^build$/], ['built2', /^built/], ['rp3', /^rp$/]];
  const VOD = window.VO || null;
  const Q = cueTimes(VOD ? VOD.words : FALLBACK, CUES);
  const speech = makeSpeech(VOD, FALLBACK);
  const T = { built: Q.and - .12, design: Q.then - .15, game: Q.in - .12, cash: Q.ingame - .15, end: Q.what - .12 };
  const HIT = Q.rp3 + .04;
  const duration = 25;

  let MARK, PARTS = [];
  function init({ mark }) { MARK = mark; PARTS = splitLogo(mark); }
  const GREEN = '#34d399', AMBER = '#fbbf24', ORANGE = '#ff8a3d';
  const phone = Footage.phone, hi = Footage.box;
  const pulse = (t, a, b) => tw(t, a - .08, a + .12) * (1 - tw(t, b - .15, b));
  const slide = (t, a, b) => { const i = a <= 0 ? 1 : whip(t, a), o = whip(t, b); return i <= 0 || o >= 1 ? null : 2200 * (1 - i) - 2200 * o; };
  // TikTok's tabs cover the top ~140 px: the label sits under them, the captions under it.
  const CAP1 = 335, CAP2 = 445, CAP3 = 545, MID = 1070;
  const cap = (c, t, y, words, size = 88) => wordLine(c, words, W / 2, y, t, { f: font(900, size), track: -1, align: 'center' });
  function topShade(c, a = 1) { const g = c.createLinearGradient(0, 0, 0, 700); g.addColorStop(0, `rgba(4,4,10,${.88 * a})`); g.addColorStop(1, 'rgba(4,4,10,0)'); c.fillStyle = g; c.fillRect(0, 0, W, 700); }
  function gameBehind(c, id, u, fx = 1100, dim = .55) {
    const s = H / 1080; Footage.draw(c, id, u, W / 2 - fx * s, 0, 1920 * s, H);
    c.fillStyle = `rgba(4,4,10,${dim})`; c.fillRect(0, 0, W, H);
  }
  // On every frame from the first: what this is and that no real money is involved.
  function label(c) {
    const s = 'GTA V ROLEPLAY · IN-GAME CURRENCY · NO REAL MONEY', f = font(800, 24, 'ui');
    c.save(); c.font = f; c.letterSpacing = '1px'; const w = c.measureText(s).width + 48; c.restore();
    chip(c, W / 2 - w / 2, 176, s, { col: AMBER, f, h: 48, dot: false, fill: 'rgba(10,10,16,.82)' });
  }

  // ---------------------------------------------------------------- HOOK: the game
  function shotHook(c, t) {
    const dx = slide(t, 0, T.built); if (dx === null) return;
    c.save(); c.translate(0, dx);
    gameBehind(c, 'g_wide', .3 + t * .9, 1060, .5);
    const k = tw(t, .05, .6, E.outExpo);
    phone(c, 'p_lobbyend', .5 + t * .8, W / 2, MID + 40 + (1 - k) * 300, 1.2);
    topShade(c);
    cap(c, t, CAP1, [{ s: 'THIS', t: Q.this - .05 }, { s: 'PHONE', t: Q.phone - .05, fill: GREEN }, { s: 'APP', t: Q.app - .05, fill: GREEN }]);
    cap(c, t, CAP2, [{ s: 'RUNS', t: Q.runs - .05 }, { s: 'ON', t: Q.real - .25 }, { s: 'A', t: Q.real - .15 }, { s: 'REAL', t: Q.real - .05 }, { s: 'FIVEM', t: Q.server - .35 }, { s: 'SERVER', t: Q.server - .05 }], 64);
    c.restore();
  }

  // ---------------------------------------------------------------- BUILT: the files card
  const CARD = { title: [16, 22, 476, 32], badge: [498, 24, 84, 26], files: [16, 52, 230, 22], tabs: [12, 194, 756, 28], verif: [12, 455, 756, 290] };
  // README until "nine files", the tabs (fxmanifest, config, server) through them, the README's verification table on "checked".
  const cardU = t => t < Q.nine - .3 ? lerp(0, 1.85, prog(t, T.built, Q.nine - .3))
    : t < Q.checked - .1 ? lerp(1.85, 3.25, prog(t, Q.nine - .3, Q.checked - .1)) : lerp(3.25, 3.9, prog(t, Q.checked - .1, T.design));
  function shotBuilt(c, t) {
    const dx = slide(t, T.built, T.design); if (dx === null) return;
    c.save(); c.translate(0, dx);
    const s = lerp(1.2, 1.26, prog(t, T.built, T.design)), f = { x: W / 2 - 390 * s, y: MID + 60 - 495 * s, s };
    rrect(c, f.x - 10, f.y - 10, 780 * s + 20, 990 * s + 20, 22); c.fillStyle = 'rgba(0,0,0,.5)'; c.fill();
    c.save(); rrect(c, f.x, f.y, 780 * s, 990 * s, 16); c.clip(); Footage.draw(c, 'd_card', cardU(t), f.x, f.y, 780 * s, 990 * s); c.restore();
    c.strokeStyle = 'rgba(255,255,255,.14)'; c.lineWidth = 2; rrect(c, f.x, f.y, 780 * s, 990 * s, 16); c.stroke();
    hi(c, f, CARD.title, pulse(t, Q.describe, Q.nine - .2)); hi(c, f, CARD.badge, pulse(t, Q.writes, Q.nine - .2));
    hi(c, f, CARD.files, pulse(t, Q.nine, Q.checked)); hi(c, f, CARD.tabs, pulse(t, Q.nine + .1, Q.checked));
    hi(c, f, CARD.verif, pulse(t, Q.checked, T.design));
    topShade(c);
    const blk = (a, b, fn) => { const k = tw(t, a - .05, a + .12) * (1 - tw(t, b - .12, b)); if (k <= 0) return; c.save(); c.globalAlpha *= k; fn(); c.restore(); };
    blk(T.built, Q.you - .1, () => { cap(c, t, CAP1, [{ s: 'RPFORGE', t: Q.rp - .05, fill: ORANGE }], 104); cap(c, t, CAP2, [{ s: 'BUILT', t: Q.built - .05 }, { s: 'IT.', t: Q.it - .05 }]); });
    blk(Q.you - .1, Q.nine - .15, () => { cap(c, t, CAP1, [{ s: 'YOU', t: Q.you - .05 }, { s: 'DESCRIBE', t: Q.describe - .05 }, { s: 'IT.', t: Q.describe + .4 }]);
      cap(c, t, CAP2, [{ s: 'IT', t: Q.writes - .15 }, { s: 'WRITES', t: Q.writes - .05 }, { s: 'THE', t: Q.writes + .25 }, { s: 'CODE.', t: Q.resource - .05, fill: GREEN }], 72); });
    blk(Q.nine - .15, T.design + .2, () => { cap(c, t, CAP1, [{ s: '9', t: Q.nine - .05 }, { s: 'FILES.', t: Q.nine + .3 }]);
      cap(c, t, CAP2, [{ s: 'CHECKED', t: Q.checked - .05, fill: GREEN }, { s: 'FIRST.', t: Q.checked + .3 }]); });
    c.restore();
  }

  // ---------------------------------------------------------------- DESIGN
  function designClip(t) {
    const e0 = Q.click - .3;
    return t < e0 ? ['d_phone', lerp(.3, 2.6, prog(t, T.design, e0))] : ['d_edit', lerp(.2, 2.9, prog(t, e0, T.game))];
  }
  function shotDesign(c, t) {
    const dx = slide(t, T.design, T.game); if (dx === null) return;
    c.save(); c.translate(0, dx);
    const [id, u] = designClip(t), f = phone(c, id, u, W / 2, MID + 60, 1.08, 'design');
    // Edit's box says what an edit costs; the episodes show no prices.
    if (id === 'd_edit') { c.fillStyle = 'rgb(17,24,33)'; c.fillRect(f.x + 108 * f.s, f.y + 182 * f.s, 190 * f.s, 22 * f.s); }
    topShade(c);
    cap(c, t, CAP1, [{ s: 'OPEN', t: Q.open - .05 }, { s: 'DESIGN', t: Q.design - .05, fill: ORANGE }, { s: 'MODE.', t: Q.design + .25, fill: ORANGE }]);
    cap(c, t, CAP2, [{ s: 'CLICK', t: Q.click - .05 }, { s: 'ANYTHING.', t: Q.click + .25 }], 72);
    cap(c, t, CAP3, [{ s: 'CHANGE', t: Q.change - .05, fill: GREEN }, { s: 'IT.', t: Q.change + .3, fill: GREEN }], 72);
    c.restore();
  }

  // ---------------------------------------------------------------- GAME: the QBCore phone → the app
  function shotGame(c, t) {
    const dx = slide(t, T.game, T.cash); if (dx === null) return;
    c.save(); c.translate(0, dx);
    const u = .3 + (t - T.game) * 1.6, z = lerp(1, 1.06, prog(t, T.game, T.cash)), s = H / 1080 * z;
    Footage.draw(c, 'g_open', u, W / 2 - 1650 * s, H / 2 - 540 * s, 1920 * s, 1080 * s);
    c.fillStyle = 'rgba(4,4,10,.15)'; c.fillRect(0, 0, W, H);
    topShade(c);
    cap(c, t, CAP1, [{ s: 'IN', t: Q.in - .05 }, { s: 'THE', t: Q.in + .05 }, { s: 'GAME,', t: Q.in + .15 }]);
    cap(c, t, CAP2, [{ s: 'IT', t: Q.opens - .15 }, { s: 'OPENS', t: Q.opens - .05 }, { s: 'FROM', t: Q.phone2 - .3 }, { s: 'THE', t: Q.phone2 - .15 }, { s: 'PHONE.', t: Q.phone2 - .05, fill: GREEN }], 72);
    c.restore();
  }

  // ---------------------------------------------------------------- CASH: the currency, said
  function shotCash(c, t) {
    const dx = slide(t, T.cash, T.end); if (dx === null) return;
    c.save(); c.translate(0, dx);
    gameBehind(c, 'g_wide', 2.4 + (t - T.cash), 1060, .5);
    phone(c, 'p_lobbyend', .8 + (t - T.cash) * .7, W / 2, MID + 60, 1.12);
    topShade(c);
    cap(c, t, CAP1, [{ s: 'IN-GAME', t: Q.ingame - .05 }, { s: 'CURRENCY', t: Q.currency - .05, fill: AMBER }], 84);
    cap(c, t, CAP2, [{ s: 'NO', t: Q.no - .05 }, { s: 'REAL', t: Q.real2 - .05 }, { s: 'MONEY.', t: Q.money - .05, fill: AMBER }], 84);
    c.restore();
  }

  // ---------------------------------------------------------------- END: the narrator
  const NX = W / 2 - 40, NY = 1180, NS = 1.2;
  const chest = () => ({ x: NX + 260 * NS, y: NY + 450 * NS, w: 120 * NS });
  function shotEnd(c, t, sp) {
    if (t < T.end - .25) return;
    const inP = whip(t, T.end), gone = tw(t, Q.built2 - .3, Q.built2 + .1);
    c.save(); c.translate(0, 2200 * (1 - inP));
    if (gone < 1) { c.save(); c.globalAlpha *= 1 - gone; const b = fbm(t * .7, 3);
      Character.draw(c, { x: NX, y: NY + b * 5, scale: NS, time: t, ...sp, smile: .6, blink: blinkAt(t), turn: .15 + .1 * fbm(t * .4, 8),
        tilt: -.02 + .02 * b, look: [.2, .1], rim: 1, ledGlow: 1, bodyDx: b * 3 });
      topShade(c, .6);
      cap(c, t, CAP1, [{ s: 'WHAT', t: Q.what - .05 }, { s: 'WILL', t: Q.what + .1 }, { s: 'YOU', t: Q.what + .22 }], 92);
      cap(c, t, CAP2 + 20, [{ s: 'BUILD?', t: Q.build - .05, fill: ORANGE }], 120);
      c.restore(); }
    c.restore();
    const DY = (H - 1080) / 2, ch = chest();
    endCard(c, t, { start: Q.built2 - .3, hit: HIT, from: { x: ch.x, y: ch.y - DY, w: ch.w }, mark: MARK, parts: PARTS, dy: DY, kicker: { s: 'BUILT WITH', at: Q.built2 - .05 } });
  }

  // ---------------------------------------------------------------- frame
  const cuts = [T.built, T.design, T.game, T.cash, T.end];
  const FULL = [[0, T.built], [T.game, T.cash]];
  const onFootage = t => FULL.some(([a, b]) => t > a + .1 && t < b - .2);
  function camera(t) {
    return { zoom: 1.05 + .04 * tw(t, T.end, duration, E.outCubic), x: t * 22, y: 0, focus: clamp(1 - tw(t, Q.built2 - .3, Q.built2 + .3) * .6), dim: .3 };
  }
  function inCity(c, fn) { c.save(); c.translate(W / 2, H / 2); c.scale(H / 1080, H / 1080); c.translate(-960, -540); fn(); c.restore(); }
  function uses(t) {
    const L = [];
    if (t < T.built + .3) L.push(['g_wide', .3 + t * .9], ['p_lobbyend', .5 + t * .8]);
    if (t > T.built - .3 && t < T.design + .3) L.push(['d_card', cardU(t)]);
    if (t > T.design - .3 && t < T.game + .3) L.push(designClip(t));
    if (t > T.game - .3 && t < T.cash + .3) L.push(['g_open', .3 + (t - T.game) * 1.6]);
    if (t > T.cash - .3 && t < T.end + .3) L.push(['g_wide', 2.4 + (t - T.cash)], ['p_lobbyend', .8 + (t - T.cash) * .7]);
    return L;
  }
  const prepare = times => Footage.need(times.flatMap(uses));
  function draw(c, t) {
    const sp = speech(t);
    const [sx, sy] = IM.shake(t);
    c.save(); c.translate(sx, sy);
    const cam = camera(t);
    inCity(c, () => { City.draw(c, t, cam); City.rain(c, t, .6, cam.x); });
    shotHook(c, t); shotBuilt(c, t); shotDesign(c, t); shotGame(c, t); shotCash(c, t); shotEnd(c, t, sp);
    // Above TikTok's caption block, left of its buttons.
    bubble(c, t, sp, .35, T.end - .12, { x: 150, y: 1500 });
    if (t > T.end) inCity(c, () => City.bokeh(c, t, .5, cam.x));
    label(c);
    c.restore();
    // No opening wipe: a short is judged on its first frame.
  }

  const IM = makeImpacts();
  function sfx() {
    return [
      { t: 0, k: 'open' }, { t: Q.phone - .05, k: 'pop' }, ...cuts.map(c => ({ t: c - .2, k: 'whoosh' })),
      { t: Q.rp - .05, k: 'slam-soft' }, { t: Q.describe, k: 'badge' }, { t: Q.nine, k: 'badge' }, { t: Q.checked, k: 'success-soft' },
      { t: Q.design, k: 'badge' }, { t: Q.click, k: 'click' }, { t: Q.change, k: 'zap' }, { t: Q.phone2 - .05, k: 'pop' },
      { t: Q.money - .05, k: 'stamp' }, { t: Q.built2 - .35, k: 'riser', d: HIT - Q.built2 + .35 }, { t: HIT, k: 'logo-hit' },
    ];
  }
  IM.add(Q.rp, 4); IM.add(Q.checked, 3); IM.add(Q.money, 4); IM.add(HIT, 12, .4);
  const samples = makeSamples([...cuts.map(c => [c - .25, c + .3, 10]), [Q.built2 - .3, HIT + .3, 6]]);
  const basePost = makePost(IM, cuts);
  const post = t => { const p = basePost(t);
    if (onFootage(t)) { p.threshold = .9; p.bloom *= .6; p.streak *= .5; } else if (t < T.end) { p.threshold = .88; p.bloom *= .7; p.streak *= .6; }
    return p; };
  const music = { drums: .55, hit: HIT, pulse: 0, bars: Math.max(6, Math.round((HIT - .55) / 1.84)) };

  return { init, draw, prepare, samples, post, sfx, music, Q, T, duration };
})();
window.SFX_EVENTS = Shots.sfx();
