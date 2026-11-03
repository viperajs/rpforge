/**
 * A still of the script itself: LuckyBet's screens as they ran on the owner's
 * QBCore server, cut from the same footage (9:16; episodes/appcoverwide.js is
 * the 16:9 one). Render it with
 *
 *     node render.js --ep appcover --still 1 --out <dir>
 *     node render.js --ep appcoverwide --still 1 --out <dir>
 *
 * Each phone is one frame of a footage clip (file number N of its frames),
 * picked without a "YOU WON" pop-up on it. The app's own money is the game's;
 * the label says so, as on every footage cut. Not the TikTok cover: these
 * screens are the games (see episodes/cover.js for that).
 */
const WIDE = !!window.COVER_WIDE;
if (!WIDE) setFormat(1080, 1920);
const Shots = (() => {
  const duration = 2, AT = 1;
  let MARK = null;
  function init({ mark }) { MARK = mark; }
  const GREEN = '#34d399', APP = '#2ef07c', AMBER = '#fbbf24', ORANGE = '#ff8a3d', INK = '#ececf2';
  const at = n => (n - .5) / Footage.FPS;   // the middle of frame file n
  const SCREEN = {
    lobby: ['p_lobbyend', at(66), 'LOBBY'], dice: ['p_dice', at(117), 'DICE'], mines: ['p_mines', at(89), 'MINES'],
    plinko: ['p_plinko', at(48), 'PLINKO'], blackjack: ['p_blackjack', at(74), 'BLACKJACK'], roulette: ['p_roulette', at(117), 'ROULETTE'],
    hilo: ['p_hilo', at(62), 'HILO'], wheel: ['p_wheel', at(64), 'WHEEL'], wallet: ['p_wallet', at(97), 'WALLET'],
  };
  const PH_H = 918, PH_W = 460;   // the phone inside an in-game crop (Footage.phone's outline)

  function caption(c, x, y, s) {
    const f = font(800, 22, 'ui');
    c.save(); c.font = f; c.letterSpacing = '3px'; const w = c.measureText(s).width + 36; c.restore();
    c.save(); c.font = f; c.letterSpacing = '3px'; rrect(c, x - w / 2, y, w, 40, 20); c.fillStyle = 'rgba(10,10,16,.85)'; c.fill();
    c.strokeStyle = 'rgba(46,240,124,.45)'; c.lineWidth = 1.5; c.stroke();
    c.fillStyle = INK; c.textAlign = 'center'; c.textBaseline = 'middle'; c.fillText(s, x + 1.5, y + 21); c.restore();
  }
  // One screen as a phone centred at (cx, cy), PH_H * s tall, its name under it.
  function screen(c, key, cx, cy, s, capY = cy + PH_H * s / 2 + 22) {
    const [id, u, name] = SCREEN[key];
    Footage.phone(c, id, u, cx, cy, s, 'game');
    caption(c, cx, capY, name);
  }
  function label(c, x, y, align = 'center') {
    const s = 'GTA V ROLEPLAY · IN-GAME CURRENCY · NO REAL MONEY', f = font(800, 22, 'ui');
    c.save(); c.font = f; c.letterSpacing = '1px'; const w = c.measureText(s).width + 36; c.restore();
    chip(c, align === 'center' ? x - w / 2 : x, y, s, { col: AMBER, f, h: 44, dot: false, fill: 'rgba(10,10,16,.82)' });
  }
  // The app's own logo tile and name, the name's baseline at y.
  function appName(c, x, y, size, align = 'left') {
    c.save(); c.font = font(900, size); c.letterSpacing = '-1px';
    const tile = size * 1.05, gap = size * .28, w = c.measureText('LuckyBet').width, tot = tile + gap + w;
    const x0 = align === 'center' ? x - tot / 2 : x;
    c.save(); c.translate(x0, y - size * .78 - (tile - size * .78) / 2); c.scale(tile / 44, tile / 44); LuckyBet.logo(c, 0, 0, APP); c.restore();
    c.fillStyle = '#f4f6f8'; c.textBaseline = 'alphabetic'; c.fillText('LuckyBet', x0 + tile + gap, y);
    c.restore();
  }
  function brandWidth(c, size) {
    c.save(); c.font = font(900, size); c.letterSpacing = '-2px'; const w = c.measureText('RP').width + c.measureText('Forge').width; c.restore();
    return size * 1.05 * MARK.width / MARK.height + size * .22 + w;
  }
  function brand(c, x, y, size, align = 'left') {
    c.save(); c.font = font(900, size); c.letterSpacing = '-2px';
    const a = c.measureText('RP').width, b = c.measureText('Forge').width;
    const mh = size * 1.05, mw = mh * MARK.width / MARK.height, gap = size * .22, tot = mw + gap + a + b;
    const x0 = align === 'center' ? x - tot / 2 : align === 'right' ? x - tot : x;
    c.drawImage(MARK, x0, y - size * .82 - (mh - size * .82) / 2 - size * .02, mw, mh);
    const tx = x0 + mw + gap; c.textBaseline = 'alphabetic';
    c.fillStyle = '#f4f4f8'; c.fillText('RP', tx, y);
    const g = c.createLinearGradient(tx + a, 0, tx + a + b, 0); g.addColorStop(0, '#ff8a3d'); g.addColorStop(1, '#fb923c');
    c.fillStyle = g; c.fillText('Forge', tx + a, y);
    c.restore(); return tot;
  }
  function glow(c, x, y, r, a = .16) {
    c.save(); c.globalCompositeOperation = 'lighter'; const g = c.createRadialGradient(x, y, 20, x, y, r);
    g.addColorStop(0, `rgba(46,240,124,${a})`); g.addColorStop(1, 'rgba(46,240,124,0)'); c.fillStyle = g; c.fillRect(x - r, y - r, 2 * r, 2 * r); c.restore();
  }
  function shade(c) {
    c.fillStyle = 'rgba(4,4,10,.62)'; c.fillRect(0, 0, W, H);
    let g = c.createLinearGradient(0, 0, 0, H * .3); g.addColorStop(0, 'rgba(4,4,10,.85)'); g.addColorStop(1, 'rgba(4,4,10,0)');
    c.fillStyle = g; c.fillRect(0, 0, W, H * .3);
    g = c.createLinearGradient(0, H * .75, 0, H); g.addColorStop(0, 'rgba(4,4,10,0)'); g.addColorStop(1, 'rgba(4,4,10,.9)');
    c.fillStyle = g; c.fillRect(0, H * .75, W, H * .25);
  }
  function inCity(c, fn) { const k = Math.max(W / 1920, H / 1080); c.save(); c.translate(W / 2, H / 2); c.scale(k, k); c.translate(-960, -540); fn(); c.restore(); }

  // ---------------------------------------------------------------- 9:16: six screens, 3 × 2
  const TALL = [['lobby', 'dice', 'mines'], ['blackjack', 'roulette', 'wheel']];
  function tall(c) {
    appName(c, W / 2, 232, 92, 'center');
    text(c, 'AN IN-GAME PHONE APP FOR QBCORE', W / 2, 298, { f: font(800, 32), fill: 'rgba(236,236,242,.85)', track: 4, align: 'center' });
    const s = .64, colX = [W / 2 - 340, W / 2, W / 2 + 340], rowY = [680, 1350];
    glow(c, W / 2, 1020, 760);
    TALL.forEach((row, r) => row.forEach((k, i) => screen(c, k, colX[i], rowY[r], s)));
    label(c, W / 2, 1738);
    // "BUILT WITH" and the brand as one centred group, rpforge.co under it.
    const tw = measure(c, 'BUILT WITH', font(800, 26), 6), bw = brandWidth(c, 52), x0 = W / 2 - (tw + 26 + bw) / 2;
    text(c, 'BUILT WITH', x0, 1838, { f: font(800, 26), fill: 'rgba(236,236,242,.8)', track: 6 });
    brand(c, x0 + tw + 26, 1842, 52);
    text(c, 'rpforge.co', W / 2, 1892, { f: font(600, 28, 'ui'), fill: '#e8e8f0', track: 1, align: 'center' });
  }

  // ---------------------------------------------------------------- 16:9: five screens in a fan
  const FAN = [['blackjack'], ['dice'], ['lobby'], ['mines'], ['roulette']];
  function wide(c) {
    appName(c, 90, 128, 72);
    text(c, 'AN IN-GAME PHONE APP FOR QBCORE', 92, 182, { f: font(800, 26), fill: 'rgba(236,236,242,.85)', track: 4 });
    text(c, 'BUILT WITH', W - 90 - 300, 120, { f: font(800, 22), fill: 'rgba(236,236,242,.8)', track: 6, align: 'right' });
    brand(c, W - 90, 126, 50, 'right');
    text(c, 'rpforge.co', W - 92, 178, { f: font(600, 26, 'ui'), fill: '#e8e8f0', track: 1, align: 'right' });
    glow(c, W / 2, 600, 820, .2);
    // Outer pair first, behind; the lobby last, in front.
    const pos = [[W / 2 - 690, .58], [W / 2 - 365, .65], [W / 2, .74], [W / 2 + 365, .65], [W / 2 + 690, .58]];
    // Every name on one line, under the tallest phone.
    for (const i of [0, 4, 1, 3, 2]) { const [x, s] = pos[i]; screen(c, FAN[i][0], x, 582, s, 940); }
    label(c, W / 2, 1006);
  }

  function draw(c, t) {
    inCity(c, () => { City.draw(c, AT, { zoom: 1.08, x: 30, y: 0, focus: .5, dim: .4 }); City.rain(c, AT, .3, 30); });
    shade(c);
    if (WIDE) wide(c); else tall(c);
  }
  const prepare = () => Footage.need(Object.values(SCREEN).map(([id, u]) => [id, u]));
  const samples = () => 1;
  const post = t => ({ threshold: .92, bloom: .45, streak: .2, ca: .0006, grain: .016, vignette: .45, time: t,
    flash: 0, exposure: 1, glitch: 0, sat: 1.05, tint: [1, 1, 1] });
  const sfx = () => [];
  const music = { drums: 0, hit: 1, pulse: 0, bars: 1 };
  return { init, draw, prepare, samples, post, sfx, music, duration, Q: {}, T: {} };
})();
window.SFX_EVENTS = Shots.sfx();
