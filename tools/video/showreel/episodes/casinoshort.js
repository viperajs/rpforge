/**
 * The casino showcase, short (9:16, 24 s) for TikTok, Reels and Shorts, on
 * the owner's own footage (footage/clips.js) — the long cut's story at the
 * pace of a short: captions on top, the phone big, the narrator in his
 * bubble until he takes the frame for the last line. The voice says only
 * what the footage shows — see README.md.
 *
 *   HOOK   "This casino runs on a real Five M server,"   the game behind, the casino on its phone
 *   BUILT  "and RP Forge built it."                      the chat's files card: request, QBCore, the checks
 *   PHONE  "It opens from the phone."                    the QBCore phone → LuckyBet
 *   BANK   "Move money in from your bank, then play."    two deposits; the HUD's bank −$2,000
 *   GAMES  "Dice. Mines. Plinko. Blackjack. Roulette. Hi-Lo. The wheel."   one result per word
 *   CASH   "In-game cash only."                          the game again
 *   YOU    "You describe it, RP Forge writes it."        the narrator, full frame
 *   END    "What will you build? Built with RP Forge."   the mark lifts off his hoodie
 */
setFormat(1080, 1920);
const Shots = (() => {
  // ---------------------------------------------------------------- timing
  const FALLBACK = fallbackWords([
    ['This', .26, .41], ['casino', .46, .94], ['runs', 1.01, 1.31], ['on', 1.33, 1.44], ['a', 1.46, 1.51], ['real', 1.58, 1.86], ['Five', 1.94, 2.26],
    ['M', 2.31, 2.48], ['server,', 2.56, 2.88], ['and', 2.96, 3.04], ['RP', 3.12, 3.52], ['Forge', 3.59, 3.94], ['built', 3.99, 4.24], ['it.', 4.29, 4.57],
    ['It', 4.82, 4.87], ['opens', 4.92, 5.26], ['from', 5.32, 5.46], ['the', 5.46, 5.51], ['phone.', 5.59, 6.34], ['Move', 6.51, 6.74], ['money', 6.79, 6.96],
    ['in', 7.01, 7.12], ['from', 7.17, 7.26], ['your', 7.29, 7.37], ['bank,', 7.42, 7.67], ['then', 7.75, 7.89], ['play.', 7.95, 8.24], ['Dice.', 8.47, 9.17],
    ['Mines.', 9.32, 9.79], ['Plinko.', 10.01, 10.61], ['Blackjack.', 10.73, 11.34], ['Roulette.', 11.59, 12.09], ['Hi-Lo.', 12.21, 12.74], ['The', 12.81, 12.89],
    ['wheel.', 12.96, 13.54], ['In-game', 13.81, 14.23], ['cash', 14.31, 14.61], ['only.', 14.66, 15.21], ['You', 15.34, 15.41], ['describe', 15.46, 16.01],
    ['it,', 16.06, 16.14], ['RP', 16.24, 16.64], ['Forge', 16.71, 17.07], ['writes', 17.11, 17.39], ['it.', 17.44, 17.79], ['What', 17.91, 18.02],
    ['will', 18.04, 18.11], ['you', 18.16, 18.24], ['build?', 18.32, 18.74], ['Built', 18.91, 19.18], ['with', 19.23, 19.36], ['RP', 19.43, 19.83],
    ['Forge.', 19.91, 20.39],
  ]);
  const CUES = [['this', /^this/], ['casino', /^casino/], ['runs', /^runs/], ['real', /^real/], ['server', /^server/], ['and', /^and$/], ['rp', /^rp$/],
    ['built', /^built/], ['it', /^it$/], ['opens', /^opens/], ['phone', /^phone/], ['move', /^move/], ['bank', /^bank/], ['play', /^play$/],
    ['dice', /^dice/], ['mines', /^mines/], ['plinko', /^plinko/], ['blackjack', /^blackjack/], ['roulette', /^roulette/], ['hilo', /^hi-?lo/],
    ['wheel', /^wheel/], ['ingame', /^in-?game/], ['cash', /^cash/], ['only', /^only/], ['you', /^you$/], ['describe', /^describe/], ['rp2', /^rp$/],
    ['writes', /^writes/], ['what', /^what/], ['build', /^build$/], ['built2', /^built/], ['rp3', /^rp$/]];
  const VOD = window.VO || null;
  const Q = cueTimes(VOD ? VOD.words : FALLBACK, CUES);
  const speech = makeSpeech(VOD, FALLBACK);
  const T = { built: Q.and - .12, phone: Q.it - .12, bank: Q.move - .12, games: Q.dice - .2, cash: Q.ingame - .15, you: Q.you - .12, end: Q.what - .12 };
  const HIT = Q.rp3 + .04;
  const duration = 24;

  let MARK, PARTS = [];
  function init({ mark }) { MARK = mark; PARTS = splitLogo(mark); }
  const GREEN = '#34d399', RED = '#f87171', AMBER = '#fbbf24', ORANGE = '#ff8a3d';
  const phone = Footage.phone, hi = Footage.box;
  const pulse = (t, a, b) => tw(t, a - .08, a + .12) * (1 - tw(t, b - .15, b));
  // Whip up into the next shot (a short scrolls).
  const slide = (t, a, b) => { const i = a <= 0 ? 1 : whip(t, a), o = whip(t, b); return i <= 0 || o >= 1 ? null : 2200 * (1 - i) - 2200 * o; };
  // Captions: a line of words, centred, each rising on its word.
  const cap = (c, t, y, words, size = 92) => wordLine(c, words, W / 2, y, t, { f: font(900, size), track: -1, align: 'center' });
  function topShade(c, a = 1) { const g = c.createLinearGradient(0, 0, 0, 640); g.addColorStop(0, `rgba(4,4,10,${.85 * a})`); g.addColorStop(1, 'rgba(4,4,10,0)'); c.fillStyle = g; c.fillRect(0, 0, W, 640); }
  function tag(c, t, at, x, y, label, col = GREEN, size = 30) {
    const a = tw(t, at - .05, at + .2, E.outBack); if (a <= 0) return;
    c.save(); c.font = font(800, size, 'ui'); const w = c.measureText(label).width + 56;
    c.translate(x, y); c.scale(clamp(a, 0, 1.2), clamp(a, 0, 1.2)); chip(c, -w / 2, -size, label, { col, f: font(800, size, 'ui'), h: size * 2 }); c.restore();
  }
  // The game behind everything, scaled to cover the frame, darkened.
  function gameBehind(c, id, u, fx = 1100, dim = .55) {
    const s = H / 1080; Footage.draw(c, id, u, W / 2 - fx * s, 0, 1920 * s, H);
    c.fillStyle = `rgba(4,4,10,${dim})`; c.fillRect(0, 0, W, H);
  }

  // ---------------------------------------------------------------- HOOK
  function shotHook(c, t) {
    const dx = slide(t, 0, T.built); if (dx === null) return;
    c.save(); c.translate(0, dx);
    gameBehind(c, 'g_wide', .3 + t * .9, 1060, .5);
    const k = tw(t, .05, .6, E.outExpo);
    phone(c, 'p_lobbyend', .5 + t * .8, W / 2, 1120 + (1 - k) * 300, 1.36);
    topShade(c);
    tag(c, t, .2, W / 2, 448, 'REAL GAMEPLAY · QBCORE', GREEN, 26);
    cap(c, t, 230, [{ s: 'THIS', t: Q.this - .05 }, { s: 'CASINO', t: Q.casino - .05, fill: GREEN }, { s: 'RUNS', t: Q.runs - .05 }]);
    cap(c, t, 340, [{ s: 'ON', t: Q.real - .25 }, { s: 'A', t: Q.real - .15 }, { s: 'REAL', t: Q.real - .05 }, { s: 'FIVEM', t: Q.server - .35 }, { s: 'SERVER', t: Q.server - .05 }], 76);
    c.restore();
  }

  // ---------------------------------------------------------------- BUILT
  const CARD = { title: [16, 22, 476, 32], badge: [498, 24, 84, 26], verif: [12, 455, 756, 290] };
  const cardU = t => lerp(1.9, 3.4, prog(t, T.built, T.phone));
  function shotBuilt(c, t) {
    const dx = slide(t, T.built, T.phone); if (dx === null) return;
    c.save(); c.translate(0, dx);
    const s = lerp(1.2, 1.26, prog(t, T.built, T.phone)), f = { x: W / 2 - 390 * s, y: 1150 - 495 * s, s };
    rrect(c, f.x - 10, f.y - 10, 780 * s + 20, 990 * s + 20, 22); c.fillStyle = 'rgba(0,0,0,.5)'; c.fill();
    c.save(); rrect(c, f.x, f.y, 780 * s, 990 * s, 16); c.clip(); Footage.draw(c, 'd_card', cardU(t), f.x, f.y, 780 * s, 990 * s); c.restore();
    c.strokeStyle = 'rgba(255,255,255,.14)'; c.lineWidth = 2; rrect(c, f.x, f.y, 780 * s, 990 * s, 16); c.stroke();
    hi(c, f, CARD.title, pulse(t, Q.rp - .1, T.phone)); hi(c, f, CARD.badge, pulse(t, Q.rp + .2, T.phone));
    hi(c, f, CARD.verif, pulse(t, Q.built, T.phone));
    topShade(c);
    cap(c, t, 270, [{ s: 'RPFORGE', t: Q.rp - .05, fill: ORANGE }], 110);
    cap(c, t, 385, [{ s: 'BUILT', t: Q.built - .05 }, { s: 'IT.', t: Q.it - .05 }], 92);
    c.restore();
  }

  // ---------------------------------------------------------------- PHONE
  function shotPhone(c, t) {
    const dx = slide(t, T.phone, T.bank); if (dx === null) return;
    c.save(); c.translate(0, dx);
    // The 9:16 slice of the game round the phone, a slow push.
    const u = .3 + (t - T.phone) * 1.95, z = lerp(1, 1.08, prog(t, T.phone, T.bank)), s = H / 1080 * z;
    Footage.draw(c, 'g_open', u, W / 2 - 1650 * s, H / 2 - 540 * s, 1920 * s, 1080 * s);
    c.fillStyle = 'rgba(4,4,10,.15)'; c.fillRect(0, 0, W, H);
    topShade(c);
    cap(c, t, 250, [{ s: 'IT', t: Q.opens - .15 }, { s: 'OPENS', t: Q.opens - .05 }, { s: 'FROM', t: Q.phone - .3 }], 92);
    cap(c, t, 360, [{ s: 'THE', t: Q.phone - .15 }, { s: 'PHONE', t: Q.phone - .05, fill: GREEN }], 92);
    c.restore();
  }

  // ---------------------------------------------------------------- BANK
  function shotBank(c, t) {
    const dx = slide(t, T.bank, T.games); if (dx === null) return;
    c.save(); c.translate(0, dx);
    const f = phone(c, 'p_wallet', 1.2 + (t - T.bank) * 1.5, W / 2, 1290, 1.12);
    hi(c, f, [40, 132, 400, 42], pulse(t, Q.move, T.games), GREEN, 3);
    const hs = 1.9, hx = W / 2 - 357 * hs / 2, hy = 470, a = clamp(tw(t, T.bank + .1, T.bank + .4, E.outBack));
    c.save(); c.globalAlpha *= a;
    rrect(c, hx - 8, hy - 8, 357 * hs + 16, 202 * hs + 16, 18); c.fillStyle = 'rgba(0,0,0,.6)'; c.fill();
    c.save(); rrect(c, hx, hy, 357 * hs, 202 * hs, 14); c.clip(); Footage.draw(c, 'hud', 1.2 + (t - T.bank), hx, hy, 357 * hs, 202 * hs); c.restore();
    hi(c, { x: hx, y: hy, s: hs }, [12, 140, 336, 48], pulse(t, Q.bank - .15, T.games), RED, 2);
    c.restore();
    topShade(c, .8);
    cap(c, t, 200, [{ s: 'MOVE', t: Q.move - .05 }, { s: 'MONEY', t: Q.move + .2 }, { s: 'IN', t: Q.move + .45 }], 84);
    cap(c, t, 300, [{ s: 'FROM', t: Q.bank - .3 }, { s: 'YOUR', t: Q.bank - .18 }, { s: 'BANK', t: Q.bank - .05, fill: GREEN }], 84);
    c.restore();
  }

  // ---------------------------------------------------------------- GAMES
  const GAMES = [['DICE', 'p_dice', 5.6, 2.4, 'dice'], ['MINES', 'p_mines', 4.5, 2.0, 'mines'], ['PLINKO', 'p_plinko', 2.4, 2.5, 'plinko'],
    ['BLACKJACK', 'p_blackjack', 3.4, 3.0, 'blackjack'], ['ROULETTE', 'p_roulette', 4.6, 2.2, 'roulette'], ['HI-LO', 'p_hilo', 4.6, 3.0, 'hilo'],
    ['WHEEL', 'p_wheel', 5.0, 3.0, 'wheel']];
  const gStart = i => (i ? Q[GAMES[i][4]] - .12 : T.games), gEnd = i => (i < GAMES.length - 1 ? gStart(i + 1) : T.cash);
  const gameAt = t => { for (let i = GAMES.length - 1; i >= 0; i--) if (t >= gStart(i)) return i; return 0; };
  const gameU = (i, t) => GAMES[i][2] - (gEnd(i) - t) * GAMES[i][3];
  function shotGames(c, t) {
    const dx = slide(t, T.games, T.cash); if (dx === null) return;
    c.save(); c.translate(0, dx);
    const i = gameAt(t), [name, id] = GAMES[i], k = tw(t, gStart(i), gStart(i) + .16, E.outCubic);
    phone(c, id, gameU(i, t), W / 2, 1140 + (i ? (1 - k) * 80 : 0), 1.36);
    if (i) { const fl = 1 - tw(t, gStart(i), gStart(i) + .12); if (fl > 0) { c.save(); c.globalCompositeOperation = 'lighter'; c.fillStyle = `rgba(255,255,255,${.18 * fl})`; c.fillRect(0, 0, W, H); c.restore(); } }
    topShade(c);
    const p = prog(t, gStart(i) - .02, gStart(i) + .3), s = lerp(1.3, 1, E.spring(p, 10, 6.5));
    c.save(); c.translate(W / 2, 330); c.scale(s, s); c.globalAlpha *= clamp(p * 5); c.font = font(900, name.length > 7 ? 130 : 150); c.letterSpacing = '-3px'; c.textAlign = 'center';
    const g = c.createLinearGradient(-300, -120, 300, 0); g.addColorStop(0, '#f4f4f8'); g.addColorStop(1, '#6ee7b7'); c.fillStyle = g; c.fillText(name, 0, 0); c.restore();
    text(c, `${String(i + 1).padStart(2, '0')} / 07`, W / 2, 160, { f: font(700, 30, 'mono'), fill: 'rgba(240,240,245,.6)', track: 6, align: 'center' });
    // Progress dots.
    for (let j = 0; j < 7; j++) { c.fillStyle = j === i ? GREEN : j < i ? 'rgba(240,240,245,.55)' : 'rgba(240,240,245,.18)';
      rrect(c, W / 2 - 7 * 26 + j * 52, 410, j === i ? 40 : 14, 8, 4); c.fill(); }
    c.restore();
  }

  // ---------------------------------------------------------------- CASH
  function shotCash(c, t) {
    const dx = slide(t, T.cash, T.you); if (dx === null) return;
    c.save(); c.translate(0, dx);
    gameBehind(c, 'g_wide', 2.4 + (t - T.cash), 1060, .45);
    phone(c, 'p_lobbyend', 3.0 + (t - T.cash) * .8, W / 2, 1200, 1.2);
    topShade(c);
    cap(c, t, 260, [{ s: 'IN-GAME', t: Q.ingame - .05 }, { s: 'CASH', t: Q.cash - .05, fill: AMBER }], 100);
    cap(c, t, 380, [{ s: 'ONLY', t: Q.only - .05 }], 100);
    c.restore();
  }

  // ---------------------------------------------------------------- YOU + END: the narrator
  const NX = W / 2 - 40, NY = 1180, NS = 1.25;
  const chest = () => ({ x: NX + 260 * NS, y: NY + 450 * NS, w: 120 * NS });
  function narrator(c, t, sp) {
    const b = fbm(t * .7, 3);
    Character.draw(c, { x: NX, y: NY + b * 5, scale: NS, time: t, ...sp, smile: .6, blink: blinkAt(t), turn: .15 + .1 * fbm(t * .4, 8),
      tilt: -.02 + .02 * b, look: [.2, .1], rim: 1, ledGlow: 1, bodyDx: b * 3 });
  }
  function shotYou(c, t, sp) {
    if (t < T.you - .25) return;
    const inP = whip(t, T.you), gone = tw(t, Q.built2 - .3, Q.built2 + .1);
    c.save(); c.translate(0, 2200 * (1 - inP));
    if (gone < 1) { c.save(); c.globalAlpha *= 1 - gone; narrator(c, t, sp); topShade(c, .6);
      if (t < T.end + .1) { const a = 1 - tw(t, T.end - .1, T.end + .1); c.save(); c.globalAlpha *= a;
        cap(c, t, 260, [{ s: 'YOU', t: Q.you - .05 }, { s: 'DESCRIBE', t: Q.describe - .05 }, { s: 'IT.', t: Q.describe + .4 }], 84);
        cap(c, t, 370, [{ s: 'RPFORGE', t: Q.rp2 - .05, fill: ORANGE }, { s: 'WRITES', t: Q.writes - .05 }, { s: 'IT.', t: Q.writes + .3 }], 84); c.restore(); }
      if (t > T.end - .1) {
        cap(c, t, 260, [{ s: 'WHAT', t: Q.what - .05 }, { s: 'WILL', t: Q.what + .1 }, { s: 'YOU', t: Q.what + .22 }], 92);
        cap(c, t, 390, [{ s: 'BUILD?', t: Q.build - .05, fill: ORANGE }], 120);
      }
      c.restore(); }
    c.restore();
    const DY = (H - 1080) / 2, ch = chest();
    endCard(c, t, { start: Q.built2 - .3, hit: HIT, from: { x: ch.x, y: ch.y - DY, w: ch.w }, mark: MARK, parts: PARTS, dy: DY, kicker: { s: 'BUILT WITH', at: Q.built2 - .05 } });
  }

  // ---------------------------------------------------------------- frame
  const cuts = [T.built, T.phone, T.bank, T.games, T.cash, T.you];
  const FULL = [[0, T.built], [T.phone, T.bank]];
  const onFootage = t => FULL.some(([a, b]) => t > a + .1 && t < b - .2);
  function camera(t) {
    return { zoom: 1.05 + .04 * tw(t, T.you, duration, E.outCubic), x: t * 22, y: 0, focus: clamp(1 - tw(t, Q.built2 - .3, Q.built2 + .3) * .6), dim: .3 };
  }
  // The city lives in 1920×1080: scaled to cover the 9:16 frame.
  function inCity(c, fn) { c.save(); c.translate(W / 2, H / 2); c.scale(H / 1080, H / 1080); c.translate(-960, -540); fn(); c.restore(); }
  function uses(t) {
    const L = [];
    if (t < T.built + .3) L.push(['g_wide', .3 + t * .9], ['p_lobbyend', .5 + t * .8]);
    if (t > T.built - .3 && t < T.phone + .3) L.push(['d_card', cardU(t)]);
    if (t > T.phone - .3 && t < T.bank + .3) L.push(['g_open', .3 + (t - T.phone) * 1.95]);
    if (t > T.bank - .3 && t < T.games + .3) L.push(['p_wallet', 1.2 + (t - T.bank) * 1.5], ['hud', 1.2 + (t - T.bank)]);
    if (t > T.games - .3 && t < T.cash + .3) { const i = gameAt(t); L.push([GAMES[i][1], gameU(i, t)]); }
    if (t > T.cash - .3 && t < T.you + .3) L.push(['g_wide', 2.4 + (t - T.cash)], ['p_lobbyend', 3.0 + (t - T.cash) * .8]);
    return L;
  }
  const prepare = t => Footage.need([...uses(t - 1 / 240), ...uses(t + 1 / 240)]);
  function draw(c, t) {
    const sp = speech(t);
    const [sx, sy] = IM.shake(t);
    c.save(); c.translate(sx, sy);
    const cam = camera(t);
    inCity(c, () => { City.draw(c, t, cam); City.rain(c, t, .6, cam.x); });
    shotHook(c, t); shotBuilt(c, t); shotPhone(c, t); shotBank(c, t); shotGames(c, t); shotCash(c, t); shotYou(c, t, sp);
    bubble(c, t, sp, .35, T.you - .12, { x: 160, y: 1795 });
    if (t > T.you) inCity(c, () => City.bokeh(c, t, .5, cam.x));
    c.restore();
    eyeOpen(c, t);
  }

  const IM = makeImpacts();
  function sfx() {
    return [
      { t: 0, k: 'open' }, { t: Q.casino - .05, k: 'pop' }, ...cuts.map(c => ({ t: c - .2, k: 'whoosh' })),
      { t: Q.rp - .05, k: 'slam-soft' }, { t: Q.built, k: 'success-soft' }, { t: Q.phone - .05, k: 'pop' },
      { t: Q.move, k: 'key', n: 1 }, { t: Q.bank - .1, k: 'stamp' },
      ...GAMES.map((g, i) => ({ t: gStart(i), k: i ? 'zap' : 'pop' })), { t: gEnd(0) - .25, k: 'coin' }, { t: gEnd(1) - .3, k: 'coin' }, { t: gEnd(5) - .25, k: 'coin' }, { t: gEnd(6) - .25, k: 'coin' },
      { t: Q.ingame - .05, k: 'stamp' }, { t: Q.rp2 - .05, k: 'slam-soft' },
      { t: Q.built2 - .35, k: 'riser', d: HIT - Q.built2 + .35 }, { t: HIT, k: 'logo-hit' },
    ];
  }
  IM.add(Q.rp, 4); IM.add(Q.bank - .1, 4); GAMES.forEach((g, i) => IM.add(gStart(i), i ? 2.5 : 3)); IM.add(Q.ingame, 5); IM.add(HIT, 12, .4);
  const samples = makeSamples([...cuts.map(c => [c - .25, c + .3, 10]), ...GAMES.map((g, i) => [gStart(i) - .02, gStart(i) + .18, 5]), [Q.built2 - .3, HIT + .3, 6]]);
  const basePost = makePost(IM, cuts);
  const post = t => { const p = basePost(t);
    if (onFootage(t)) { p.threshold = .9; p.bloom *= .6; p.streak *= .5; } else if (t < T.you) { p.threshold = .88; p.bloom *= .7; p.streak *= .6; }
    return p; };
  const music = { drums: .55, hit: HIT, pulse: 0, bars: Math.max(6, Math.round((HIT - .55) / 1.84)) };

  return { init, draw, prepare, samples, post, sfx, music, Q, T, duration };
})();
window.SFX_EVENTS = Shots.sfx();
