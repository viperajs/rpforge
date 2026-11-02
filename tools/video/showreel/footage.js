/**
 * The owner's footage (footage/clips.js, cut into frames by footage.py), frame
 * accurate: before drawing a frame an episode says which clip frames its
 * motion-blur sub-frames need (Shots.prepare(times) → Footage.need, awaited by
 * main.js), then draws them
 * with Footage.draw. A frame that isn't there fails the render and says what
 * to run. Episodes without footage never touch any of this.
 */
const Footage = (() => {
  const F = window.FOOTAGE || { fps: 30, clips: {} }, FPS = F.fps, cache = new Map(), KEEP = 96;
  const count = id => Math.round((F.clips[id].to - F.clips[id].from) * FPS);
  // u: seconds into the clip; past either end it holds the first or last frame.
  const index = (id, u) => clamp(Math.floor(u * FPS + 1e-6), 0, count(id) - 1);
  const url = (id, i) => `footage/frames/${id}/${String(i + 1).padStart(5, '0')}.jpg`;

  // list: [clip, u] pairs, everything the next frame draws.
  async function need(list) {
    const waits = [];
    for (const [id, u] of list) {
      if (!F.clips[id]) throw new Error('no footage clip ' + id + ' in footage/clips.js');
      const i = index(id, u), k = id + ':' + i;
      let e = cache.get(k);
      if (!e) { const im = new Image(); im.src = url(id, i);
        e = { im, ready: im.decode().catch(() => { throw new Error(`footage frame ${url(id, i)} is missing — run python3 footage.py`); }) }; }
      cache.delete(k); cache.set(k, e);     // most recently used last
      waits.push(e.ready);
    }
    await Promise.all(waits);
    while (cache.size > KEEP) cache.delete(cache.keys().next().value);
  }
  function frame(id, u) {
    const e = cache.get(id + ':' + index(id, u));
    if (!e) throw new Error(`footage ${id} at ${u.toFixed(2)}s drawn without Footage.need()`);
    return e.im;
  }
  // The clip's frame at u into [x, y, w, h]; src: a rectangle of the clip's own pixels.
  function draw(c, id, u, x, y, w, h, src = null) {
    const im = frame(id, u);
    c.save(); c.imageSmoothingQuality = 'high';
    if (src) c.drawImage(im, src[0], src[1], src[2], src[3], x, y, w, h); else c.drawImage(im, x, y, w, h);
    c.restore();
  }
  // The phone out of a footage crop, centred at (cx, cy), s screen px per clip px.
  // In-game crops hold the phone at [10, 10, 460, 918]; Design mode's fill theirs.
  const OUTLINE = { game: [10, 10, 460, 918, 52], design: [0, 0, 516, 1036, 64] };
  function phone(c, id, u, cx, cy, s, kind = 'game', a = 1) {
    const [ox, oy, ow, oh, r] = OUTLINE[kind], cw = kind === 'game' ? 480 : 516, ch = kind === 'game' ? 940 : 1036;
    const x = cx - (ox + ow / 2) * s, y = cy - (oy + oh / 2) * s;
    c.save(); c.globalAlpha *= a;
    { c.save(); c.globalCompositeOperation = 'lighter'; const g = c.createRadialGradient(cx, cy, 30, cx, cy, 520 * s);
      g.addColorStop(0, 'rgba(30,196,108,.12)'); g.addColorStop(1, 'rgba(30,196,108,0)'); c.fillStyle = g; c.fillRect(cx - 640 * s, cy - 640 * s, 1280 * s, 1280 * s); c.restore(); }
    rrect(c, x + ox * s, y + (oy + 14) * s, ow * s, oh * s, r * s); c.fillStyle = 'rgba(0,0,0,.55)'; c.fill();
    c.save(); rrect(c, x + ox * s, y + oy * s, ow * s, oh * s, r * s); c.clip();
    draw(c, id, u, x, y, cw * s, ch * s);
    c.restore();
    c.strokeStyle = 'rgba(255,255,255,.14)'; c.lineWidth = 2; rrect(c, x + ox * s, y + oy * s, ow * s, oh * s, r * s); c.stroke();
    c.restore();
    return { x, y, s };
  }
  // A box round part of something drawn at f = {x, y, s} (rect in its own px).
  function box(c, f, rect, a, col = '#34d399', pad = 6) {
    if (a <= 0) return;
    const [rx, ry, rw, rh] = rect;
    c.save(); c.globalAlpha *= a; rrect(c, f.x + rx * f.s - pad, f.y + ry * f.s - pad, rw * f.s + 2 * pad, rh * f.s + 2 * pad, 10);
    c.fillStyle = `rgba(${hex(col)},.1)`; c.fill(); c.strokeStyle = col; c.lineWidth = 3; c.stroke(); c.restore();
  }
  return { need, frame, draw, count, FPS, phone, box };
})();
