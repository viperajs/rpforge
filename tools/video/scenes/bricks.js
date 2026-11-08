/**
 * Toy-brick drawing for heist-bot-bricks.html: studded tiles, brick-mosaic text
 * and walls of bricks, drawn on a 2D canvas. Generic plastic bricks — no brand's
 * logo, name or figure.
 *
 *   Bricks.tile(color, s)              a 1x1 tile seen from above (sprite canvas)
 *   Bricks.brick(color, w, h, studs)   a brick seen from the front, studs on top (sprite)
 *   Bricks.baseplate(color, s)         data URL of one stud cell, for a CSS background
 *   Bricks.mosaic(text, rows)          the tiles that spell text, rows tiles tall (Outfit 900)
 *   Bricks.drawMosaic(ctx, m, o)       draws it: built tile by tile, knocked down at o.out
 *   Bricks.PAL                         colour ramps: grad, white, money, dark, green, yellow
 *
 * Every motion is a function of t — sprites are cached, nothing is random.
 */
(function () {
  const hash = n => { const x = Math.sin(n * 127.1 + 311.7) * 43758.5453; return x - Math.floor(x); };
  const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
  // settles like a dropped brick: one small bounce
  const drop = p => (p >= 1 ? 1 : p < .72 ? (p / .72) ** 2 : 1 - .09 * Math.sin((p - .72) / .28 * Math.PI));

  function shade(hex, k) {
    const n = parseInt(hex.slice(1), 16), r = n >> 16, g = (n >> 8) & 255, b = n & 255;
    const f = c => Math.round(k >= 0 ? c + (255 - c) * k : c * (1 + k));
    return `rgb(${f(r)},${f(g)},${f(b)})`;
  }
  function rr(g, x, y, w, h, r) {
    g.beginPath(); g.moveTo(x + r, y); g.arcTo(x + w, y, x + w, y + h, r); g.arcTo(x + w, y + h, x, y + h, r);
    g.arcTo(x, y + h, x, y, r); g.arcTo(x, y, x + w, y, r); g.closePath();
  }
  const cache = new Map();
  function sprite(key, w, h, paint) {
    if (cache.has(key)) return cache.get(key);
    const c = document.createElement('canvas'); c.width = Math.ceil(w); c.height = Math.ceil(h);
    paint(c.getContext('2d')); cache.set(key, c); return c;
  }

  // 1x1 tile from above: rounded square, a stud with a lit top-left edge and a shadow
  function tile(color, s) {
    return sprite(`t${color}${s}`, s, s, g => {
      const lg = g.createLinearGradient(0, 0, s, s); lg.addColorStop(0, shade(color, .16)); lg.addColorStop(1, shade(color, -.2));
      g.fillStyle = lg; rr(g, .5, .5, s - 1, s - 1, s * .1); g.fill();
      g.strokeStyle = shade(color, -.42); g.lineWidth = Math.max(1, s * .045); g.stroke();
      const c = s / 2, r = s * .3;
      g.fillStyle = shade(color, -.35); g.beginPath(); g.arc(c + s * .04, c + s * .05, r, 0, Math.PI * 2); g.fill();
      const rg = g.createRadialGradient(c - r * .45, c - r * .45, r * .1, c, c, r);
      rg.addColorStop(0, shade(color, .42)); rg.addColorStop(1, shade(color, -.04));
      g.fillStyle = rg; g.beginPath(); g.arc(c, c, r, 0, Math.PI * 2); g.fill();
      g.strokeStyle = shade(color, .5); g.lineWidth = Math.max(1, s * .04);
      g.beginPath(); g.arc(c, c, r * .82, Math.PI * 1.05, Math.PI * 1.7); g.stroke();
    });
  }

  // a brick from the front: body with a lit top edge, studs sticking up from the top
  function brick(color, w, h, studs) {
    const sh = Math.round(h * .22), pitch = w / studs;
    return sprite(`b${color}${w}x${h}x${studs}`, w, h + sh, g => {
      for (let i = 0; i < studs; i++) {
        const x = i * pitch + pitch * .2, sw = pitch * .6;
        const lg = g.createLinearGradient(x, 0, x + sw, 0);
        lg.addColorStop(0, shade(color, .3)); lg.addColorStop(.5, shade(color, .05)); lg.addColorStop(1, shade(color, -.3));
        g.fillStyle = lg; rr(g, x, 1, sw, sh + 4, Math.min(4, sw * .15)); g.fill();
        g.fillStyle = shade(color, .45); g.fillRect(x + 2, 1, sw - 4, Math.max(1, sh * .18));
      }
      const lg = g.createLinearGradient(0, sh, 0, sh + h);
      lg.addColorStop(0, shade(color, .14)); lg.addColorStop(.5, color); lg.addColorStop(1, shade(color, -.25));
      g.fillStyle = lg; rr(g, .5, sh, w - 1, h - .5, Math.min(6, h * .12)); g.fill();
      g.fillStyle = shade(color, .4); g.fillRect(3, sh + 1, w - 6, Math.max(2, h * .07));
      g.fillStyle = shade(color, -.4); g.fillRect(3, sh + h - Math.max(2, h * .08), w - 6, Math.max(2, h * .08));
      g.strokeStyle = shade(color, -.5); g.lineWidth = 1.5; rr(g, .75, sh, w - 1.5, h - .75, Math.min(6, h * .12)); g.stroke();
    });
  }

  function baseplate(color, s) { return tile(color, s).toDataURL(); }

  // Which tiles spell `text`: draw it 4x, then keep every cell that is mostly ink.
  const mos = new Map();
  function mosaic(text, rows) {
    const ready = document.fonts.check('900 40px Outfit');
    const key = text + '|' + rows;
    const hit = mos.get(key); if (hit && (hit.ready || !ready)) return hit;
    const SS = 4, px = rows * SS / .7;
    const c = document.createElement('canvas'), g = c.getContext('2d');
    const font = `900 ${px}px Outfit, Inter, sans-serif`;
    g.font = font; g.letterSpacing = `${SS * .9}px`;
    const w = Math.ceil(g.measureText(text).width + SS * 4), h = Math.ceil(rows * SS * 1.34);
    c.width = w; c.height = h;
    g.font = font; g.letterSpacing = `${SS * .9}px`; g.fillStyle = '#fff'; g.textBaseline = 'alphabetic';
    g.fillText(text, SS, rows * SS + SS * .2);
    const d = g.getImageData(0, 0, w, h).data, cols = Math.ceil(w / SS), R = Math.ceil(h / SS), cells = [];
    let maxX = 0;
    for (let y = 0; y < R; y++) for (let x = 0; x < cols; x++) {
      let a = 0;
      for (let yy = 0; yy < SS; yy++) for (let xx = 0; xx < SS; xx++) {
        const px2 = x * SS + xx, py = y * SS + yy;
        if (px2 < w && py < h) a += d[(py * w + px2) * 4 + 3];
      }
      if (a / (SS * SS) > 255 * .42) { cells.push({ x, y }); maxX = Math.max(maxX, x); }
    }
    const m = { cols: maxX + 1, rows: R, cells, ready };
    mos.set(key, m); return m;
  }

  const PAL = {
    grad: ['#fdba74', '#fb923c', '#f97316', '#ea580c', '#ef4444'],
    white: ['#f4f4f5', '#e4e4e7', '#fafafa'],
    money: ['#d9f99d', '#a3e635', '#4ade80', '#22c55e'],
    dark: ['#3a3b44', '#33343c', '#2c2d35', '#3f404a'],
    green: ['#4ade80', '#22c55e'],
    yellow: ['#fde047', '#facc15'],
  };
  // a ramp runs across the word (grad, money); a flat colour just varies a little brick to brick
  const ramp = { grad: true, money: true };
  function colorOf(pal, cell, m) {
    const p = PAL[pal];
    if (ramp[pal]) return p[Math.min(p.length - 1, Math.floor(cell.x / Math.max(1, m.cols) * p.length))];
    return p[Math.floor(hash(cell.x * 7.3 + cell.y * 13.1) * p.length)];
  }

  /**
   * o: {x, y, s (tile px), pal, t, in (build start), span (build length), out (knock-down start)}
   * Tiles drop in left to right; at o.out they tumble away.
   */
  function drawMosaic(ctx, m, o) {
    const span = o.span ?? .26;
    for (const c of m.cells) {
      const a = o.in + (c.x / Math.max(1, m.cols)) * span + hash(c.x * 7.1 + c.y * 3.3) * .05;
      if (o.t < a) continue;
      const p = clamp((o.t - a) / .14);
      let x = o.x + c.x * o.s, y = o.y + c.y * o.s - (1 - drop(p)) * o.s * 6;
      if (o.out !== undefined && o.t > o.out) {
        const q = o.t - o.out - hash(c.x * 3.7 + c.y * 9.1) * .08;
        if (q > 0) {
          if (q > .6) continue;
          x += (hash(c.x + c.y * 31) - .5) * 900 * q; y += -260 * q + 2600 * q * q;
        }
      }
      ctx.drawImage(tile(colorOf(o.pal, c, m), o.s), x, y, o.s, o.s);
    }
  }

  window.Bricks = { tile, brick, baseplate, mosaic, drawMosaic, PAL, shade, hash, drop };
})();
