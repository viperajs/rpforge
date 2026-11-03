/**
 * The tiktok cut's cover: one still, no voice, to post or pin where the video
 * isn't (9:16; episodes/coverwide.js is the 16:9 one). Render it with
 *
 *     node render.js --ep cover --still 1 --out <dir>
 *     node render.js --ep coverwide --still 1 --out <dir>
 *
 * It tells the video's story in one look: the game on a real FiveM server,
 * RPForge's files card with its checks, the narrator, the brand. Like the
 * tiktok cut it shows no table game or payout large enough to read, keeps the
 * build card's request line (it names the app's genre) out of frame, and carries the
 * "no real money" label. The 9:16 one keeps its headline inside the middle 3:4
 * (y 240–1680), which is all a TikTok profile grid shows of a cover.
 */
const WIDE = !!window.COVER_WIDE;
if (!WIDE) setFormat(1080, 1920);
const Shots = (() => {
  const duration = 2, AT = 1;
  let MARK = null;
  function init({ mark }) { MARK = mark; }
  const GREEN = '#34d399', AMBER = '#fbbf24', ORANGE = '#ff8a3d', INK = '#ececf2';
  // The frames drawn: the game as the player's QBCore phone shows its home
  // screen with the app's icon (the app's own screens list its games), and
  // the files card on its README's verification table.
  const GAME = ['g_open', 1.65], CARD = ['d_card', 3.65];
  const GAME_SRC = [520, 60, 1400, 1020], ICON = [1523, 782, 52, 50];   // g_open px: the crop shown, the app's icon
  // Parts of the files card (its own px): its checks and file tabs; the verification table.
  const BAND_TABS = [0, 140, 780, 97], BAND_VERIF = [0, 452, 780, 250];

  // A line of words in several colours, centred (or left-aligned) at x.
  function line(c, x, y, parts, f, { align = 'center', track = -1, maxW = 1e9 } = {}) {
    c.save(); c.font = f; c.letterSpacing = track + 'px'; c.textBaseline = 'alphabetic';
    const sp = c.measureText(' ').width, ws = parts.map(p => c.measureText(p.s).width);
    const total = ws.reduce((a, b) => a + b, 0) + sp * (parts.length - 1), k = Math.min(1, maxW / total);
    c.translate(x, y); c.scale(k, k);
    let cx = align === 'center' ? -total / 2 : 0;
    parts.forEach((p, i) => {
      c.shadowColor = 'rgba(0,0,0,.6)'; c.shadowBlur = 18; c.shadowOffsetY = 4;
      c.fillStyle = p.fill || INK; c.fillText(p.s, cx, 0); cx += ws[i] + sp; });
    c.restore(); return total * k;
  }
  function label(c, x, y, align = 'center') {
    const s = 'GTA V ROLEPLAY · IN-GAME CURRENCY · NO REAL MONEY', f = font(800, 24, 'ui');
    c.save(); c.font = f; c.letterSpacing = '1px'; const w = c.measureText(s).width + 36; c.restore();
    chip(c, align === 'center' ? x - w / 2 : x, y, s, { col: AMBER, f, h: 48, dot: false, fill: 'rgba(10,10,16,.82)' });
  }
  // A screenshot in a rounded frame with a drop shadow, turned by rot.
  function framed(c, cx, cy, w, h, rot, body, { r = 18, edge = 'rgba(255,255,255,.16)' } = {}) {
    c.save(); c.translate(cx, cy); c.rotate(rot);
    c.save(); c.shadowColor = 'rgba(0,0,0,.7)'; c.shadowBlur = 60; c.shadowOffsetY = 24;
    rrect(c, -w / 2, -h / 2, w, h, r); c.fillStyle = '#0b0b10'; c.fill(); c.restore();
    c.save(); rrect(c, -w / 2, -h / 2, w, h, r); c.clip(); body(-w / 2, -h / 2); c.restore();
    c.strokeStyle = edge; c.lineWidth = 2; rrect(c, -w / 2, -h / 2, w, h, r); c.stroke();
    c.restore();
  }
  function tag(c, x, y, s, col) { chip(c, x, y, s, { col, f: font(800, 22, 'ui'), h: 46, fill: 'rgba(10,10,16,.88)' }); }
  // The game, GAME_SRC of the frame w wide, the app's icon boxed and named.
  function game(c, cx, cy, w, rot) {
    const k = w / GAME_SRC[2], h = GAME_SRC[3] * k;
    framed(c, cx, cy, w, h, rot, (x, y) => {
      Footage.draw(c, GAME[0], GAME[1], x, y, w, h, GAME_SRC);
      const f = { x: x - GAME_SRC[0] * k, y: y - GAME_SRC[1] * k, s: k };
      Footage.box(c, f, ICON, 1, GREEN, 8);
      // The name left of the phone, level with the icon.
      const cy = f.y + (ICON[1] + ICON[3] / 2) * k, px = f.x + 1452 * k;
      chip(c, px - 172, cy - 22, 'THE APP', { col: GREEN, f: font(800, 22, 'ui'), h: 44, fill: 'rgba(10,10,16,.88)' });
    });
    return h;
  }
  // The files card as bands stacked with gaps: its own pixels, never the request line.
  function card(c, x, y, w, rot = 0, gap = 14) {
    const s = w / 780, bands = [BAND_TABS, BAND_VERIF];
    const h = bands.reduce((a, b) => a + b[3] * s, 0) + gap * (bands.length - 1);
    c.save(); c.translate(x + w / 2, y + h / 2); c.rotate(rot); c.translate(-w / 2, -h / 2);
    let yy = 0;
    for (const b of bands) {
      const bh = b[3] * s;
      framed(c, w / 2, yy + bh / 2, w, bh, 0, (bx, by) => Footage.draw(c, CARD[0], CARD[1], bx, by, w, bh, b), { r: 14 });
      yy += bh + gap;
    }
    c.restore(); return h;
  }
  function narrator(c, x, y, s) {
    Character.draw(c, { x, y, scale: s, time: AT, open: .05, wide: .35, round: 0, smile: .75, blink: 0, turn: .15, tilt: -.02,
      look: [.2, .1], rim: 1, ledGlow: 1, bodyDx: 0 });
  }
  // The mark and the wordmark, left-aligned at x (or centred), the wordmark's baseline at y.
  function brand(c, x, y, size, align = 'left') {
    c.save(); c.font = font(900, size); c.letterSpacing = '-2px';
    const a = c.measureText('RP').width, b = c.measureText('Forge').width;
    const mh = size * 1.05, mw = mh * MARK.width / MARK.height, gap = size * .22, tot = mw + gap + a + b;
    const x0 = align === 'center' ? x - tot / 2 : x;
    c.drawImage(MARK, x0, y - size * .82 - (mh - size * .82) / 2 - size * .02, mw, mh);
    const tx = x0 + mw + gap; c.textBaseline = 'alphabetic';
    c.fillStyle = '#f4f4f8'; c.fillText('RP', tx, y);
    const g = c.createLinearGradient(tx + a, 0, tx + a + b, 0); g.addColorStop(0, '#ff8a3d'); g.addColorStop(1, '#fb923c');
    c.fillStyle = g; c.fillText('Forge', tx + a, y);
    c.restore(); return { x: x0, w: tot };
  }
  function shade(c) {
    if (WIDE) { const g = c.createLinearGradient(0, 0, W * .55, 0); g.addColorStop(0, 'rgba(4,4,10,.82)'); g.addColorStop(1, 'rgba(4,4,10,.35)');
      c.fillStyle = g; c.fillRect(0, 0, W, H); }
    let g = c.createLinearGradient(0, 0, 0, H * .45); g.addColorStop(0, 'rgba(4,4,10,.9)'); g.addColorStop(1, 'rgba(4,4,10,0)');
    c.fillStyle = g; c.fillRect(0, 0, W, H * .45);
    g = c.createLinearGradient(0, H * .6, 0, H); g.addColorStop(0, 'rgba(4,4,10,0)'); g.addColorStop(1, 'rgba(4,4,10,.85)');
    c.fillStyle = g; c.fillRect(0, H * .6, W, H * .4);
  }
  function inCity(c, fn) { const k = Math.max(W / 1920, H / 1080); c.save(); c.translate(W / 2, H / 2); c.scale(k, k); c.translate(-960, -540); fn(); c.restore(); }

  // ---------------------------------------------------------------- 9:16
  function tall(c) {
    label(c, W / 2, 176);
    line(c, W / 2, 330, [{ s: 'THIS' }, { s: 'PHONE', fill: GREEN }, { s: 'APP' }], font(900, 104), { maxW: 980 });
    line(c, W / 2, 412, [{ s: 'RUNS' }, { s: 'ON' }, { s: 'A' }, { s: 'REAL' }, { s: 'FIVEM' }, { s: 'SERVER' }], font(900, 64), { maxW: 980 });
    game(c, W / 2, 815, 1000, -.02);
    tag(c, 52, 452, 'IN GAME · QBCORE SERVER', GREEN);
    card(c, 120, 1226, 860, .015);
    tag(c, 80, 1180, 'BUILT BY RPFORGE · CHECKED FIRST', ORANGE);
    narrator(c, 210, 1765, .5);
    // Below the grid's 3:4 (it ends at y 1680) rather than cut by it.
    line(c, 440, 1752, [{ s: 'RPFORGE', fill: ORANGE }, { s: 'BUILT' }, { s: 'IT.' }], font(900, 64), { align: 'left', maxW: 600 });
    brand(c, 444, 1840, 54);
    text(c, 'rpforge.co', 448, 1893, { f: font(600, 30, 'ui'), fill: '#e8e8f0', track: 1 });
  }

  // ---------------------------------------------------------------- 16:9
  function wide(c) {
    label(c, 90, 96, 'left');
    line(c, 90, 270, [{ s: 'THIS' }, { s: 'PHONE', fill: GREEN }, { s: 'APP' }], font(900, 118), { align: 'left', maxW: 800 });
    line(c, 90, 360, [{ s: 'RUNS' }, { s: 'ON' }, { s: 'A' }, { s: 'REAL' }, { s: 'FIVEM' }, { s: 'SERVER' }], font(900, 62), { align: 'left', maxW: 800 });
    line(c, 90, 480, [{ s: 'RPFORGE', fill: ORANGE }, { s: 'BUILT' }, { s: 'IT.' }], font(900, 96), { align: 'left', maxW: 800 });
    game(c, 1430, 345, 820, .02);
    tag(c, 1000, 48, 'IN GAME · QBCORE SERVER', GREEN);
    card(c, 1040, 712, 760, -.012, 12);
    tag(c, 1010, 652, 'BUILT BY RPFORGE · CHECKED FIRST', ORANGE);
    narrator(c, 250, 905, .45);
    brand(c, 480, 860, 60);
    text(c, 'rpforge.co', 484, 925, { f: font(600, 32, 'ui'), fill: '#e8e8f0', track: 1 });
  }

  function draw(c, t) {
    inCity(c, () => { City.draw(c, AT, { zoom: 1.08, x: 30, y: 0, focus: .55, dim: .35 }); City.rain(c, AT, .4, 30); });
    shade(c);
    if (WIDE) wide(c); else tall(c);
  }
  const prepare = () => Footage.need([GAME, CARD]);
  const samples = () => 1;
  const post = t => ({ threshold: .9, bloom: .55, streak: .25, ca: .0008, grain: .018, vignette: .45, time: t,
    flash: 0, exposure: 1, glitch: 0, sat: 1.06, tint: [1, 1, 1] });
  const sfx = () => [];
  const music = { drums: 0, hit: 1, pulse: 0, bars: 1 };
  return { init, draw, prepare, samples, post, sfx, music, duration, Q: {}, T: {} };
})();
window.SFX_EVENTS = Shots.sfx();
