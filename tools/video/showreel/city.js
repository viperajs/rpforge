/**
 * The night city behind everything: sky, two skyline layers, generic neon
 * signs, an elevated freeway with light trails, rain and foreground bokeh.
 * No real place, brand or game asset — every building is a seeded rectangle.
 *
 * The static parts are painted once into offscreen canvases (a sharp and a
 * pre-blurred copy of each layer), so a frame only moves and crossfades them.
 */
const City = (() => {
  // The city lives in its own 1920×1080 space; a 9:16 episode scales it to cover the frame.
  const W = 1920, H = 1080;
  const L = {};
  const SIGNS = [];
  const CARS = [];
  const AVIATION = [];

  const BW = 2600, BH = 1300;
  const BOKEH = ['255,122,26', '255,61,110', '54,214,255', '255,176,46'];
  const SKY = [[0, '#04050b'], [.42, '#090a19'], [.7, '#1a0f26'], [.86, '#2e1424'], [1, '#3b1a16']];

  function paintLayer(w, h, seed, o) {
    const cv = canvas(w, h), c = cv.getContext('2d'), r = rng(seed);
    let x = -20;
    while (x < w) {
      const bw = lerp(o.minW, o.maxW, r() ** 1.3), bh = lerp(o.minH, o.maxH, r() ** 1.6);
      const top = h - bh;
      const g = c.createLinearGradient(0, top, 0, h);
      g.addColorStop(0, o.top); g.addColorStop(1, o.bottom);
      c.fillStyle = g;
      // Silhouettes: plain slab, stepped crown or a slim spire.
      const kind = r();
      c.fillRect(x, top, bw, bh);
      if (kind < .22) { c.fillRect(x + bw * .2, top - bh * .08, bw * .6, bh * .08 + 1); c.fillRect(x + bw * .38, top - bh * .14, bw * .24, bh * .06 + 1); }
      else if (kind < .34) { c.fillRect(x + bw * .47, top - bh * .22, Math.max(2, bw * .05), bh * .22);
        AVIATION.push({ layer: o.name, x: x + bw * .495, y: top - bh * .22, ph: r() * 3 }); }
      else if (kind < .44) { c.fillRect(x + bw * .15, top - 14, bw * .2, 14); }
      // Rim of city glow on the edge facing the camera's right.
      c.fillStyle = o.rim; c.fillRect(x + bw - 2, top, 2, bh);
      // Windows.
      const lit = o.lit * lerp(.35, 1.7, r());
      const warm = r() < .65;
      for (let wy = top + o.win[3]; wy < h - 10; wy += o.win[3]) {
        const band = r() < .06;
        for (let wx = x + o.win[2] * .6; wx < x + bw - o.win[0] - 2; wx += o.win[2]) {
          if (band || r() < lit) {
            const k = r();
            c.fillStyle = k < .12 ? '#bfe6ff' : warm ? (k < .6 ? '#ffb871' : '#ffd9a0') : (k < .6 ? '#8fd0ff' : '#e8f4ff');
            c.globalAlpha = lerp(.25, .95, r()) * o.winAlpha;
            c.fillRect(wx, wy, o.win[0], o.win[1]);
          }
        }
      }
      c.globalAlpha = 1;
      x += bw + (r() < .3 ? r() * o.gap : 0);
    }
    return cv;
  }

  function blurred(src, px) {
    const s = .5, cv = canvas(src.width * s, src.height * s), c = cv.getContext('2d');
    c.filter = `blur(${px * s}px)`; c.drawImage(src, 0, 0, cv.width, cv.height); return cv;
  }

  function init() {
    L.far = paintLayer(3400, 520, 7, { name: 'far', minW: 40, maxW: 150, minH: 90, maxH: 420, gap: 30,
      top: '#121227', bottom: '#0d0d1d', rim: 'rgba(255,140,80,.10)', lit: .07, winAlpha: .55, win: [3, 4, 9, 11] });
    L.mid = paintLayer(3600, 860, 21, { name: 'mid', minW: 110, maxW: 300, minH: 280, maxH: 820, gap: 60,
      top: '#0b0c18', bottom: '#06070d', rim: 'rgba(255,150,90,.16)', lit: .14, winAlpha: 1, win: [6, 9, 15, 19] });
    L.midB = blurred(L.mid, 14);

    // Smog lit from below by the streets.
    L.smog = canvas(1024, 256); { const c = L.smog.getContext('2d'), r = rng(99);
      for (let i = 0; i < 70; i++) { const x = r() * 1024, y = 120 + r() * 120, rad = 60 + r() * 140;
        const g = c.createRadialGradient(x, y, 0, x, y, rad);
        g.addColorStop(0, `rgba(${r() < .5 ? '255,120,60' : '170,90,200'},${.05 + r() * .06})`); g.addColorStop(1, 'rgba(0,0,0,0)');
        c.fillStyle = g; c.fillRect(0, 0, 1024, 256); } }

    // Back plate = sky + downtown glow + far skyline + smog, baked once. The
    // plate is larger than the frame so the camera can push and pan over it.
    L.back = canvas(BW, BH); { const c = L.back.getContext('2d');
      const g = c.createLinearGradient(0, 0, 0, BH); SKY.forEach(([s, col]) => g.addColorStop(s, col));
      c.fillStyle = g; c.fillRect(0, 0, BW, BH);
      const gl = c.createRadialGradient(BW * .6, BH * .74, 0, BW * .6, BH * .74, 1100);
      gl.addColorStop(0, 'rgba(255,110,40,.24)'); gl.addColorStop(.5, 'rgba(160,60,120,.09)'); gl.addColorStop(1, 'rgba(0,0,0,0)');
      c.fillStyle = gl; c.fillRect(0, 0, BW, BH);
      c.drawImage(L.far, (BW - L.far.width) / 2, BH * .655 - L.far.height + 60);
      c.globalCompositeOperation = 'lighter'; c.drawImage(L.smog, -100, BH * .45, BW + 200, 380); }
    L.backB = blurred(L.back, 12);

    // Bokeh sprites, one per colour.
    for (const col of BOKEH) { const cv = canvas(256, 256), c = cv.getContext('2d');
      const g = c.createRadialGradient(128, 128, 70, 128, 128, 128);
      g.addColorStop(0, `rgba(${col},.55)`); g.addColorStop(.86, `rgba(${col},.8)`); g.addColorStop(1, `rgba(${col},0)`);
      c.fillStyle = g; c.fillRect(0, 0, 256, 256); L['bokeh' + col] = cv; }

    // Freeway deck — pillars and rail — painted once.
    L.deck = canvas(3600, 260); { const c = L.deck.getContext('2d');
      const g = c.createLinearGradient(0, 40, 0, 120); g.addColorStop(0, '#15151f'); g.addColorStop(1, '#07070b');
      c.fillStyle = g; c.fillRect(0, 40, 3600, 70);
      c.fillStyle = 'rgba(255,170,110,.22)'; c.fillRect(0, 40, 3600, 2);
      c.fillStyle = '#05050a'; for (let x = 60; x < 3600; x += 420) c.fillRect(x, 110, 46, 150);
      c.fillStyle = 'rgba(255,255,255,.05)'; for (let x = 0; x < 3600; x += 24) c.fillRect(x, 26, 3, 14);
      c.fillRect(0, 26, 3600, 2); }

    const r = rng(5);
    const SIGNWORDS = ['MOTEL', 'DINER', 'GARAGE', 'OPEN', 'BAR', 'CLUB', 'NOODLE', 'HOTEL', 'TATTOO'];
    const COLORS = ['#ff7a1a', '#ff3d6e', '#36d6ff', '#ffb02e', '#b26bff', '#ff7a1a', '#3dffb0'];
    for (let i = 0; i < 16; i++) SIGNS.push({ x: 120 + i * 215 + r() * 80, y: 380 + r() * 300, word: SIGNWORDS[i % SIGNWORDS.length],
      color: COLORS[Math.floor(r() * COLORS.length)], vertical: r() < .45, size: 18 + r() * 14, ph: r() * 10, flick: r() < .3 });
    for (let i = 0; i < 26; i++) CARS.push({ dir: i % 2 ? 1 : -1, off: r() * 3600, speed: 520 + r() * 420, lane: r() });
  }

  // cam: { x, y, zoom, focus: 0 sharp → 1 soft, dim }
  function draw(c, t, cam) {
    const z = cam.zoom ?? 1, fx = cam.x ?? 0, fy = cam.y ?? 0, focus = clamp(cam.focus ?? 0), dim = cam.dim ?? 0;
    const layer = (img, blurImg, par, baseY) => {
      const sc = 1 + (z - 1) * par;
      c.save(); c.translate(W / 2, H * .62); c.scale(sc, sc); c.translate(-W / 2 - fx * par, -H * .62 - fy * par);
      const x0 = -(img.width - W) / 2;
      if (focus < .999) { c.globalAlpha = 1; c.drawImage(img, x0, baseY - img.height); }
      if (focus > .001) { c.globalAlpha = focus; c.drawImage(blurImg, x0, baseY - img.height, img.width, img.height); }
      c.restore(); return { s: sc, x0 };
    };
    layer(L.back, L.backB, .22, 660 + BH * .345);
    const mid = layer(L.mid, L.midB, .55, 930);

    // Neon signs and aviation lights ride on the mid layer's transform.
    c.save(); c.translate(W / 2, H * .62); c.scale(mid.s, mid.s); c.translate(-W / 2 - fx * .55, -H * .62 - fy * .55);
    c.translate(mid.x0, 0);
    c.globalCompositeOperation = 'lighter';
    for (const s of SIGNS) {
      let on = .85 + .15 * Math.sin(t * 3 + s.ph);
      if (s.flick) { const k = hash(Math.floor(t * 14) + s.ph * 100); if (k < .12) on *= .15; }
      c.globalAlpha = on * lerp(1, .55, focus);
      c.font = `800 ${s.size}px Outfit, sans-serif`; c.fillStyle = s.color; c.letterSpacing = '2px';
      if (s.vertical) { for (let i = 0; i < s.word.length; i++) c.fillText(s.word[i], s.x, s.y + i * s.size * 1.02); }
      else c.fillText(s.word, s.x, s.y);
    }
    for (const a of AVIATION) { if (a.layer !== 'mid') continue;
      const blink = (Math.sin(t * 3.2 + a.ph) > .55) ? 1 : .15;
      c.globalAlpha = blink; c.fillStyle = '#ff3b2f'; c.beginPath(); c.arc(a.x, a.y - 3, 3, 0, TAU); c.fill(); }
    c.restore();

    // Freeway + light trails (closest layer, parallax 1).
    const s3 = 1 + (z - 1) * 1;
    c.save(); c.translate(W / 2, H * .62); c.scale(s3, s3); c.translate(-W / 2 - fx, -H * .62 - fy);
    const dx = -(L.deck.width - W) / 2, deckY = 905;
    c.drawImage(L.deck, dx, deckY - 40);
    c.globalCompositeOperation = 'lighter';
    for (const car of CARS) {
      const x = dx + ((car.off + car.dir * car.speed * t) % 3600 + 3600) % 3600;
      const y = deckY + 18 + car.lane * 14 + (car.dir > 0 ? 8 : 0);
      const len = car.speed * .28;
      const col = car.dir > 0 ? [255, 50, 40] : [255, 225, 190];
      const tg = c.createLinearGradient(x, 0, x - car.dir * len, 0);
      tg.addColorStop(0, `rgba(${col},.95)`); tg.addColorStop(1, `rgba(${col},0)`);
      c.fillStyle = tg; c.fillRect(Math.min(x, x - car.dir * len), y - 1.5, len, 3);
      c.fillStyle = `rgba(${col},1)`; c.beginPath(); c.arc(x, y, 3.2, 0, TAU); c.fill();
    }
    c.restore();

    // Street-level haze.
    const hz = c.createLinearGradient(0, H * .62, 0, H); hz.addColorStop(0, 'rgba(255,120,60,0)');
    hz.addColorStop(.55, 'rgba(255,110,50,.05)'); hz.addColorStop(.8, 'rgba(8,7,14,.55)'); hz.addColorStop(1, 'rgba(5,5,10,.85)');
    c.fillStyle = hz; c.fillRect(0, H * .5, W, H * .5);
    if (dim > 0) { c.fillStyle = `rgba(4,4,9,${dim})`; c.fillRect(0, 0, W, H); }
  }

  // Rain: two depths of streaks falling at a slant.
  function rain(c, t, amt = 1, fx = 0) {
    if (amt <= 0) return;
    c.save(); c.globalCompositeOperation = 'lighter'; c.lineCap = 'round';
    for (let layer = 0; layer < 2; layer++) {
      const n = layer ? 90 : 160, sp = layer ? 2600 : 1700, len = layer ? 46 : 24;
      c.strokeStyle = layer ? 'rgba(190,215,255,.16)' : 'rgba(170,190,255,.10)'; c.lineWidth = layer ? 1.6 : 1;
      c.globalAlpha = amt; c.beginPath();
      for (let i = 0; i < n; i++) {
        const x0 = hash(i * 3.1 + layer * 50) * (W + 300), y0 = hash(i * 7.7 + layer * 90) * H;
        const y = (y0 + t * sp) % (H + 100) - 50, x = ((x0 - t * sp * .18 - fx * (layer ? .9 : .5)) % (W + 300) + W + 300) % (W + 300) - 150;
        c.moveTo(x, y); c.lineTo(x - len * .18, y + len);
      }
      c.stroke();
    }
    c.restore();
  }

  // Large out-of-focus lights in front of the lens.
  function bokeh(c, t, amt = 1, fx = 0) {
    if (amt <= 0) return;
    c.save(); c.globalCompositeOperation = 'lighter';
    for (let i = 0; i < 18; i++) {
      const x = ((hash(i * 1.7) * (W + 400) - fx * 1.6 + t * (10 + hash(i) * 25)) % (W + 400) + W + 400) % (W + 400) - 200;
      const y = hash(i * 9.3) * H, r = 30 + hash(i * 4.1) * 90;
      c.globalAlpha = clamp((.06 + hash(i * 2.2) * .1) * amt * (.7 + .3 * Math.sin(t * 1.3 + i)));
      c.drawImage(L['bokeh' + BOKEH[i % 4]], x - r, y - r, r * 2, r * 2);
    }
    c.restore();
  }
  return { init, draw, rain, bokeh };
})();
