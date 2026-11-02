/**
 * What every episode shares: the voice-over clock (cue matching, the
 * narrator's mouth), the UI kit (panels, chips, code, cursor, sparks), camera
 * shake, the narrator's picture-in-picture, the RPForge end card, the opening
 * and the post settings. An episode (episodes/<name>.js) keeps only its own
 * script, shots and sound cues.
 */

// ---------------------------------------------------------------- voice-over clock
// Matches each cue's pattern against the words in order, so "RP Forge" said
// twice gives two cues. Returns {cue: start time, cue_end: end time, end}.
function cueTimes(words, cues) {
  const Q = {}; let i = 0; const norm = w => w.toLowerCase().replace(/[^a-z0-9-]/g, '');
  for (const [k, re] of cues) {
    while (i < words.length && !re.test(norm(words[i].w))) i++;
    if (i >= words.length) throw new Error('cue not found in the voice-over: ' + k);
    Q[k] = words[i].s; Q[k + '_end'] = words[i].e; i++;
  }
  Q.end = words[words.length - 1].e;
  return Q;
}
const fallbackWords = list => list.map(([w, s, e]) => ({ w, s, e }));

// The narrator's mouth: loudness from the take (or a syllable pulse over the
// estimated words), shape from the letter being spoken.
function makeSpeech(VOD, FALLBACK) {
  return t => {
    let env;
    if (VOD) { const r = VOD.envRate, i = t * r, a = Math.floor(i);
      const at = k => VOD.env[clamp(k, 0, VOD.env.length - 1)] || 0;
      // 50 ms look-around keeps the LEDs from flickering frame to frame.
      env = 0; for (let k = -2; k <= 2; k++) env += lerp(at(a + k), at(a + k + 1), i - a) * (3 - Math.abs(k)); env /= 9;
    } else {
      env = 0; for (const w of FALLBACK) if (t >= w.s && t < w.e) {
        const syl = Math.max(1, (w.w.toLowerCase().match(/[aeiouy]+/g) || []).length);
        env = .25 + .75 * Math.abs(Math.sin(Math.PI * syl * (t - w.s) / (w.e - w.s)));
      }
    }
    let ch = '';
    if (VOD && VOD.chars) { for (const c of VOD.chars) if (t >= c.s && t < c.e) { ch = c.c.toLowerCase(); break; } }
    else for (const w of FALLBACK) if (t >= w.s && t < w.e) ch = w.w[Math.floor((t - w.s) / (w.e - w.s) * w.w.length)].toLowerCase();
    let open = clamp((env - .06) * 1.5), wide = .35, round = 0;
    if ('eiy'.includes(ch)) wide = 1; else if ('ouw'.includes(ch)) { round = 1; wide = 0; } else if ('a'.includes(ch)) wide = .6;
    if ('mbp'.includes(ch) && ch) open *= .15;
    return { open, wide, round, env };
  };
}

// Whip pan between two shots: both move together, fastest at the cut, so
// with the motion blur it reads as one camera move rather than two slides.
const whip = (t, tc, dur = .46) => E.inOutExpo(prog(t, tc - dur / 2, tc + dur / 2));
const flicker = (t, a, b) => { if (t < a) return 0; if (t > b) return 1; const k = hash(Math.floor(t * 40)); return k < .45 ? .1 : k < .7 ? .6 : 1; };
const BLINKS = [1.6, 4.9, 8.1, 11.2, 13.9];
const blinkAt = t => { for (const b of BLINKS) { const d = t - b; if (d > 0 && d < .16) return Math.sin(d / .16 * Math.PI); } return 0; };

// ---------------------------------------------------------------- logo
// The mark split into its three pieces (anvil, bracket, chevron) by
// flood-filling the alpha mask, so the end card can assemble it.
function splitLogo(mark) {
  const cv = canvas(mark.width, mark.height), c = cv.getContext('2d', { willReadFrequently: true });
  c.drawImage(mark, 0, 0); const A = c.getImageData(0, 0, cv.width, cv.height).data;
  const w = cv.width, h = cv.height, lab = new Int32Array(w * h); let n = 0; const boxes = [];
  for (let p = 0; p < w * h; p++) {
    if (lab[p] || A[p * 4 + 3] < 24) continue;
    n++; const st = [p]; lab[p] = n; const b = [w, h, 0, 0, 0];
    while (st.length) { const q = st.pop(), x = q % w, y = (q - x) / w; b[4]++;
      if (x < b[0]) b[0] = x; if (y < b[1]) b[1] = y; if (x > b[2]) b[2] = x; if (y > b[3]) b[3] = y;
      for (const r of [q - 1, q + 1, q - w, q + w]) if (r >= 0 && r < w * h && !lab[r] && A[r * 4 + 3] >= 24 && Math.abs((r % w) - x) <= 1) { lab[r] = n; st.push(r); } }
    boxes[n] = b;
  }
  const big = boxes.map((b, i) => [i, b]).filter(([, b]) => b && b[4] > 2000).sort((a, b) => a[1][0] - b[1][0]);
  return big.map(([id, b]) => {
    const pc = canvas(b[2] - b[0] + 3, b[3] - b[1] + 3), px = pc.getContext('2d');
    const out = px.createImageData(pc.width, pc.height);
    for (let y = b[1]; y <= b[3]; y++) for (let x = b[0]; x <= b[2]; x++) {
      const p = y * w + x;
      // Antialiased edge pixels below the threshold join their nearest piece.
      let own = lab[p] === id;
      if (!own && !lab[p]) for (const r of [p - 1, p + 1, p - w, p + w]) if (lab[r] === id) own = true;
      if (own) { const o = ((y - b[1]) * pc.width + (x - b[0])) * 4; for (let k = 0; k < 4; k++) out.data[o + k] = A[p * 4 + k]; }
    }
    px.putImageData(out, 0, 0);
    return { img: pc, x: b[0], y: b[1] };
  });
}

// ---------------------------------------------------------------- code
const COL = { kw: '#ff8a3d', str: '#5ee6a8', fn: '#7cc0ff', num: '#ffc857', com: '#5b6170', id: '#e8e8f0', p: '#8b8b9a' };
const KW = {
  lua: /^(local|function|if|then|end|return|not|and|or|nil|true|false)$/,
  js: /^(const|let|var|function|if|else|return|new|true|false|null|document|window)$/,
};
function tokenize(line, lang = 'lua') {
  const kw = KW[lang], com = lang === 'js' ? /(\/\/.*$)/ : /(--.*$)/;
  const re = new RegExp(com.source + /|('(?:[^'\\]|\\.)*')|([A-Za-z_$][A-Za-z0-9_$]*)(\s*\()?|(\d+(?:\.\d+)?)|(\s+)|(.)/.source, 'g');
  const out = []; let m;
  while ((m = re.exec(line))) {
    if (m[1]) out.push([m[1], COL.com]); else if (m[2]) out.push([m[2], COL.str]);
    else if (m[3]) { out.push([m[3], kw.test(m[3]) ? COL.kw : m[4] ? COL.fn : COL.id]); if (m[4]) out.push([m[4], COL.p]); }
    else if (m[5]) out.push([m[5], COL.num]); else if (m[6]) out.push([m[6], COL.p]); else out.push([m[7], COL.p]);
  }
  return out;
}
const codeLength = lines => lines.reduce((s, l) => s + l.length + 1, 0);
const hex = h => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16));

// Draws tokenised lines; `shown` = characters revealed so far (the stream):
// the newest characters glow hot and cool down as more arrive.
function drawCode(c, lines, x, y, { size = 22, lh = 35, shown = 1e9, now = 0, gutter = true, ticks = null, alpha = 1, hot = null } = {}) {
  c.save(); c.font = font(400, size, 'mono'); c.textBaseline = 'alphabetic';
  const cw = c.measureText('M').width;
  let n = 0, caret = null;
  lines.forEach((toks, li) => {
    const ly = y + li * lh;
    if (hot && hot[li] > 0) { c.save(); c.globalAlpha = alpha * hot[li]; c.fillStyle = 'rgba(52,211,153,.14)'; c.fillRect(x - 12, ly - size * 1.05, 2000, size * 1.5); c.restore(); }
    if (gutter) { c.globalAlpha = .35 * alpha; c.fillStyle = '#8b8b9a'; c.textAlign = 'right'; c.fillText(String(li + 1), x - 26, ly); c.textAlign = 'left';
      if (ticks && ticks[li] > 0) { const p = ticks[li]; c.globalAlpha = alpha * p; c.strokeStyle = '#34d399'; c.lineWidth = 3; c.lineCap = 'round';
        c.beginPath(); c.moveTo(x - 76, ly - 8); c.lineTo(x - 70, ly - 2); c.lineTo(x - 58, ly - 15); c.stroke(); } }
    let cx = x;
    for (const [s, col] of toks) for (let i = 0; i < s.length; i++) {
      if (n >= shown) break;
      const age = shown - n;              // 0 = newest character
      c.globalAlpha = alpha; c.fillStyle = col;
      if (age < 26) { const k = 1 - age / 26; c.fillStyle = `rgb(${mix3(hex(col), [255, 230, 200], k * .85).map(Math.round)})`; }
      c.fillText(s[i], cx, ly); cx += cw; n++;
    }
    if (n < shown) { n++; caret = [cx, ly]; } else if (!caret) caret = [cx, ly];
  });
  if (caret && shown < 1e8) { c.globalAlpha = alpha * (now % .5 < .3 ? 1 : .25); c.fillStyle = '#ffb072'; c.fillRect(caret[0] + 2, caret[1] - size * .85, 3, size * 1.05); }
  c.restore();
  return cw;
}

// ---------------------------------------------------------------- UI pieces
function panel(c, x, y, w, h, { r = 22, a = 1, edge = .9, glow = 0 } = {}) {
  c.save(); c.globalAlpha *= a;
  rrect(c, x, y, w, h, r);
  const g = c.createLinearGradient(0, y, 0, y + h); g.addColorStop(0, 'rgba(22,22,32,.94)'); g.addColorStop(1, 'rgba(11,11,17,.94)');
  c.fillStyle = g; c.fill();
  c.lineWidth = 1.5; c.strokeStyle = 'rgba(255,255,255,.09)'; c.stroke();
  // Top edge catches the brand light.
  const e = c.createLinearGradient(x, 0, x + w, 0);
  e.addColorStop(0, 'rgba(249,115,22,0)'); e.addColorStop(.5, `rgba(255,140,60,${.75 * edge})`); e.addColorStop(1, 'rgba(249,115,22,0)');
  c.strokeStyle = e; c.lineWidth = 2; c.beginPath(); c.moveTo(x + r, y + .5); c.lineTo(x + w - r, y + .5); c.stroke();
  if (glow > 0) { c.globalAlpha *= glow; c.strokeStyle = '#ff8a3d'; c.lineWidth = 3; rrect(c, x, y, w, h, r); c.stroke(); }
  c.restore();
}
function chip(c, x, y, label, { col = '#f97316', f = font(700, 22, 'ui'), h = 44, a = 1, dot = true, fill = null } = {}) {
  c.save(); c.globalAlpha *= a; c.font = f;
  const tw = c.measureText(label).width, w = tw + (dot ? 56 : 36);
  rrect(c, x, y, w, h, h / 2); c.fillStyle = fill || `rgba(${hex(col)},.13)`; c.fill();
  c.strokeStyle = `rgba(${hex(col)},.55)`; c.lineWidth = 1.5; c.stroke();
  if (dot) { c.fillStyle = col; c.beginPath(); c.arc(x + 24, y + h / 2, 6, 0, TAU); c.fill(); }
  c.fillStyle = '#f0f0f5'; c.textBaseline = 'middle'; c.fillText(label, x + (dot ? 40 : 18), y + h / 2 + 1);
  c.restore(); return w;
}
// Forge sparks: deterministic bursts of short glowing streaks with gravity.
function sparks(c, t, t0, x, y, { n = 40, sp = 900, ang = -Math.PI / 2, spread = Math.PI, life = .7, g = 1600, seed = 1, col = [255, 170, 80], len = .035, size = 2.6 } = {}) {
  const dt = t - t0; if (dt < 0 || dt > life * 1.6) return;
  c.save(); c.globalCompositeOperation = 'lighter'; c.lineCap = 'round';
  for (let i = 0; i < n; i++) {
    const r = hash(seed * 31.7 + i * 7.13), r2 = hash(seed * 13.1 + i * 3.71), r3 = hash(seed * 5.3 + i * 11.9);
    const L = life * (.45 + .55 * r3); if (dt > L) continue;
    const a = ang + (r - .5) * spread, v = sp * (.35 + .65 * r2);
    const px = (u) => [x + Math.cos(a) * v * u, y + Math.sin(a) * v * u + .5 * g * u * u];
    const [x1, y1] = px(dt), [x0, y0] = px(Math.max(0, dt - len));
    const k = 1 - dt / L;
    c.strokeStyle = `rgba(${col[0]},${Math.round(col[1] + 60 * k)},${Math.round(col[2] + 80 * k * k)},${Math.min(1, k * 1.4)})`;
    c.lineWidth = size * (.5 + k); c.beginPath(); c.moveTo(x0, y0); c.lineTo(x1, y1); c.stroke();
  }
  c.restore();
}
function ring(c, t, t0, x, y, { r0 = 20, r1 = 260, dur = .5, col = '255,140,60', w = 6 } = {}) {
  const p = prog(t, t0, t0 + dur); if (p <= 0 || p >= 1) return;
  c.save(); c.globalCompositeOperation = 'lighter'; c.strokeStyle = `rgba(${col},${(1 - p) ** 1.5})`;
  c.lineWidth = w * (1 - p) + 1; c.beginPath(); c.arc(x, y, lerp(r0, r1, E.outExpo(p)), 0, TAU); c.stroke(); c.restore();
}
function cursor(c, x, y, press = 0, a = 1) {
  c.save(); c.globalAlpha *= a; c.translate(x, y); c.scale(1 - press * .12, 1 - press * .12);
  c.beginPath(); c.moveTo(0, 0); c.lineTo(0, 38); c.lineTo(10, 29); c.lineTo(17, 44); c.lineTo(24, 41); c.lineTo(17, 26); c.lineTo(30, 26); c.closePath();
  c.fillStyle = '#fff'; c.fill(); c.lineWidth = 2.5; c.strokeStyle = '#0a0a0f'; c.stroke(); c.restore();
}
function check(c, x, y, s, p, col = '#34d399', w = 10) {
  if (p <= 0) return;
  c.save(); c.strokeStyle = col; c.lineWidth = w; c.lineCap = 'round'; c.lineJoin = 'round';
  const pts = [[-.42, .02], [-.12, .32], [.46, -.3]]; const segL = [Math.hypot(.3, .3), Math.hypot(.58, .62)], tot = segL[0] + segL[1];
  let rem = p * tot; c.beginPath(); c.moveTo(x + pts[0][0] * s, y + pts[0][1] * s);
  for (let i = 0; i < 2 && rem > 0; i++) { const k = Math.min(1, rem / segL[i]); rem -= segL[i];
    c.lineTo(x + lerp(pts[i][0], pts[i + 1][0], k) * s, y + lerp(pts[i][1], pts[i + 1][1], k) * s); }
  c.stroke(); c.restore();
}
function fileIcon(c, x, y, w, h, name, col, a = 1) {
  c.save(); c.globalAlpha *= a;
  panel(c, x, y, w, h, { r: 16, edge: .4 });
  // Dog-eared page glyph.
  const gx = x + 28, gy = y + 26, gw = 40, gh = 50;
  c.fillStyle = `rgba(${hex(col)},.18)`; c.strokeStyle = col; c.lineWidth = 2.5;
  c.beginPath(); c.moveTo(gx, gy); c.lineTo(gx + gw - 13, gy); c.lineTo(gx + gw, gy + 13); c.lineTo(gx + gw, gy + gh); c.lineTo(gx, gy + gh); c.closePath(); c.fill(); c.stroke();
  c.beginPath(); c.moveTo(gx + gw - 13, gy); c.lineTo(gx + gw - 13, gy + 13); c.lineTo(gx + gw, gy + 13); c.stroke();
  for (let i = 0; i < 3; i++) { c.fillStyle = `rgba(${hex(col)},.7)`; c.fillRect(gx + 8, gy + 24 + i * 8, (i === 2 ? 14 : 24), 3); }
  text(c, name, x + 28, y + h - 30, { f: font(500, 21, 'mono'), fill: '#e8e8f0' });
  c.restore();
}
function sendButton(c, x, y, r, press = 0) {
  c.save(); c.translate(x, y); c.scale(1 - press * .14, 1 - press * .14);
  const g = c.createLinearGradient(-r, -r, r, r); g.addColorStop(0, '#ffa04d'); g.addColorStop(1, '#ea580c');
  c.fillStyle = g; c.beginPath(); c.arc(0, 0, r, 0, TAU); c.fill();
  c.strokeStyle = '#fff'; c.lineWidth = r * .13; c.lineCap = 'round'; c.lineJoin = 'round';
  const k = r / 38;
  c.beginPath(); c.moveTo(-13 * k, 0); c.lineTo(13 * k, 0); c.moveTo(3 * k, -11 * k); c.lineTo(14 * k, 0); c.lineTo(3 * k, 11 * k); c.stroke();
  c.restore();
}

// ---------------------------------------------------------------- camera shake + post
function makeImpacts() {
  const list = [];
  return {
    list,
    add: (t0, a, d = .35) => list.push({ t0, a, d }),
    shake: t => { let x = 0, y = 0;
      for (const im of list) { const dt = t - im.t0; if (dt < 0 || dt > im.d * 3) continue;
        const k = im.a * Math.exp(-dt / im.d * 3); x += k * noise(t * 38, im.t0 * 10); y += k * noise(t * 41, im.t0 * 10 + 5); }
      return [x, y]; },
  };
}
// Motion-blur sub-frames: more where things move fast.
function makeSamples(windows) { return t => { let k = 2; for (const [a, b, n] of windows) if (t >= a && t <= b) k = Math.max(k, n); return k; }; }
// Post settings: impacts lift the exposure and the aberration; cuts glitch.
function makePost(impacts, glitchCuts) {
  return t => {
    let flash = 0, ca = .0012, glitch = 0, expo = 1;
    for (const im of impacts.list) { const dt = t - im.t0; if (dt >= 0 && dt < .5) { const k = Math.exp(-dt * 14);
      expo += im.a * .03 * k; flash += im.a * .0012 * k; ca += im.a * .0004 * Math.exp(-dt * 10); } }
    for (const tc of glitchCuts) { const p = prog(t, tc - .09, tc + .09); if (p > 0 && p < 1) glitch = Math.max(glitch, Math.sin(p * Math.PI) * .8); }
    return { threshold: .74, bloom: .85 + (expo - 1) * .6, streak: .38, ca, grain: .022, vignette: .5, time: t,
      flash, exposure: expo, glitch, sat: 1.06, tint: [1, 1, 1] };
  };
}

// ---------------------------------------------------------------- narrator after the opener
// A round picture-in-picture with a ring that moves with the voice.
function bubble(c, t, sp, inAt, outAt, { x: X = 170, y: Y = 920 } = {}) {
  const inP = tw(t, inAt, inAt + .43, E.outBack);
  const out = tw(t, outAt, outAt + .22, E.inCubic);
  if (inP <= 0 || out >= 1) return;
  const R = 112, s = inP * (1 - out);
  c.save(); c.translate(X, Y); c.scale(s, s);
  c.save(); c.globalCompositeOperation = 'lighter';
  for (let i = 0; i < 64; i++) {
    const a = i / 64 * TAU - Math.PI / 2, k = sp.env * (.4 + .6 * Math.abs(Math.sin(i * 1.7 + t * 9)));
    c.strokeStyle = `rgba(255,140,60,${.25 + .6 * k})`; c.lineWidth = 3.4; c.lineCap = 'round';
    c.beginPath(); c.moveTo(Math.cos(a) * (R + 12), Math.sin(a) * (R + 12)); c.lineTo(Math.cos(a) * (R + 14 + 26 * k), Math.sin(a) * (R + 14 + 26 * k)); c.stroke();
  }
  c.restore();
  c.beginPath(); c.arc(0, 0, R, 0, TAU); c.fillStyle = '#0b0b14'; c.fill();
  c.save(); c.beginPath(); c.arc(0, 0, R, 0, TAU); c.clip();
  const g = c.createRadialGradient(40, 60, 10, 0, 0, R); g.addColorStop(0, '#3a1b2a'); g.addColorStop(1, '#0b0b14'); c.fillStyle = g; c.fillRect(-R, -R, 2 * R, 2 * R);
  Character.draw(c, { x: 0, y: 26, scale: .33, time: t, ...sp, smile: .5, blink: blinkAt(t), turn: .2, look: [.8, -.3], tilt: .02 * fbm(t * .6, 2), rim: 1, ledGlow: 1 });
  c.restore();
  c.lineWidth = 3; c.strokeStyle = 'rgba(255,140,60,.85)'; c.beginPath(); c.arc(0, 0, R, 0, TAU); c.stroke();
  c.restore();
}

// ---------------------------------------------------------------- opening + end card
// Bars part like an eye opening, behind a hot anamorphic line.
function eyeOpen(c, t) {
  const o = tw(t, .02, .5, E.outExpo);
  if (o >= 1) return;
  const gap = H / 2 * o;
  c.fillStyle = '#000'; c.fillRect(0, 0, W, H / 2 - gap); c.fillRect(0, H / 2 + gap, W, H / 2 - gap);
  const ln = 1 - tw(t, .05, .45);
  c.save(); c.globalCompositeOperation = 'lighter';
  const g = c.createLinearGradient(0, 0, W, 0); g.addColorStop(0, 'rgba(255,120,40,0)'); g.addColorStop(.5, `rgba(255,220,190,${ln})`); g.addColorStop(1, 'rgba(255,120,40,0)');
  c.fillStyle = g; c.fillRect(0, H / 2 - gap - 2, W * tw(t, 0, .18, E.outExpo) * 1.2, 4); c.fillRect(W - W * tw(t, 0, .18, E.outExpo) * 1.2, H / 2 + gap - 2, W * 1.2, 4);
  c.restore();
}

// The lockup: the mark grows from `from` ({x, y, w}: where it starts, centre
// and width) over whatever `under` draws, its three pieces slam together on `hit`, then the wordmark,
// rpforge.co, the X handle and the tagline. `kicker` ({s, at}) is a line over the mark.
// `dy` moves the whole lockup down (a 9:16 frame centres it); `from` is in the moved space.
function endCard(c, t, o) {
  if (t < o.start - .02) return;
  c.save(); c.translate(0, o.dy || 0); endCardBody(c, t, o); c.restore();
}
function endCardBody(c, t, { start, hit, from, mark, parts, under = null, kicker = null, dy = 0 }) {
  { const g = c.createRadialGradient(W / 2, 540, 80, W / 2, 540, 900);
    g.addColorStop(0, `rgba(5,5,10,${.8 * tw(t, start - .02, start + .4)})`); g.addColorStop(1, 'rgba(5,5,10,0)');
    c.fillStyle = g; c.fillRect(0, -dy, W, H); }
  if (under) under();                    // whatever the mark grows out of
  if (kicker) { const k = tw(t, kicker.at, kicker.at + .45, E.outExpo);
    if (k > 0) text(c, kicker.s, W / 2, 200 + (1 - k) * 16, { f: font(800, 30), fill: '#ececf2', track: 14, align: 'center', alpha: k }); }
  const grow = tw(t, start + .22, hit + .05, E.outExpo);
  if (grow > 0 && parts.length) {
    const mw = lerp(from.w, 520, grow), sc = mw / mark.width;
    const cx = lerp(from.x, W / 2, grow), cy = lerp(from.y, 380, grow);
    const slam = E.spring(prog(t, hit - .2, hit + .35), 11, 7);
    const sepX = [-90, 40, 120], sepY = [10, -20, 10];
    parts.forEach((pt, i) => {
      const k = 1 - slam;
      const x = cx - mw / 2 + pt.x * sc + sepX[i] * k * grow, y = cy - (mark.height * sc) / 2 + pt.y * sc + sepY[i] * k * grow;
      c.drawImage(pt.img, x, y, pt.img.width * sc, pt.img.height * sc);
    });
    ring(c, t, hit, W / 2, 380, { r0: 160, r1: 760, dur: .8, w: 10 });
    sparks(c, t, hit, W / 2, 440, { n: 70, sp: 1500, spread: TAU, life: .9, g: 1100, seed: 41 });
  }
  const wm = tw(t, hit - .02, hit + .45, E.outExpo);
  if (wm > 0) {
    c.save(); c.globalAlpha = wm; c.font = font(900, 132); c.letterSpacing = '-3px'; c.textBaseline = 'alphabetic';
    const a = c.measureText('RP').width, b = c.measureText('Forge').width, x0 = W / 2 - (a + b) / 2, y0 = 700 + (1 - wm) * 30;
    c.fillStyle = '#f4f4f8'; c.fillText('RP', x0, y0);
    const g = c.createLinearGradient(x0 + a, 0, x0 + a + b, 0); g.addColorStop(0, '#ff8a3d'); g.addColorStop(1, '#fb923c');
    c.fillStyle = g; c.fillText('Forge', x0 + a, y0);
    // Specular glint across the wordmark.
    const gl = prog(t, hit + .45, hit + 1.05);
    if (gl > 0 && gl < 1) { c.save(); c.globalCompositeOperation = 'source-atop'; const gx = lerp(x0 - 200, x0 + a + b + 200, gl);
      const gg = c.createLinearGradient(gx - 80, 0, gx + 80, 0); gg.addColorStop(0, 'rgba(255,255,255,0)'); gg.addColorStop(.5, 'rgba(255,255,255,.75)'); gg.addColorStop(1, 'rgba(255,255,255,0)');
      c.fillStyle = gg; c.fillRect(x0 - 50, y0 - 130, a + b + 100, 160); c.restore(); }
    c.restore();
  }
  const sub = tw(t, hit + .18, hit + .6, E.outExpo);
  if (sub > 0) {
    c.save(); c.globalAlpha = sub; c.font = font(600, 36, 'ui'); c.letterSpacing = '1px'; c.textBaseline = 'middle';
    const s1 = 'rpforge.co', s2 = '@RPForge1';
    const w1 = c.measureText(s1).width, w2 = c.measureText(s2).width, gap = 70, xg = 46;
    const tot = w1 + gap + xg + 14 + w2; let x = W / 2 - tot / 2; const y = 790 + (1 - sub) * 18;
    c.fillStyle = '#e8e8f0'; c.fillText(s1, x, y); x += w1 + gap / 2;
    c.fillStyle = 'rgba(255,255,255,.25)'; c.beginPath(); c.arc(x, y, 4, 0, TAU); c.fill(); x += gap / 2;
    // X glyph in a rounded tile.
    rrect(c, x, y - 23, xg, xg, 12); c.fillStyle = 'rgba(255,255,255,.08)'; c.fill(); c.strokeStyle = 'rgba(255,255,255,.18)'; c.lineWidth = 1.5; c.stroke();
    c.strokeStyle = '#f0f0f5'; c.lineWidth = 4; c.lineCap = 'round';
    c.beginPath(); c.moveTo(x + 14, y - 11); c.lineTo(x + 32, y + 11); c.moveTo(x + 32, y - 11); c.lineTo(x + 14, y + 11); c.stroke();
    x += xg + 14; c.fillStyle = '#e8e8f0'; c.fillText(s2, x, y);
    c.restore();
  }
  const tag = tw(t, hit + .3, hit + .75, E.outExpo);
  if (tag > 0) text(c, 'AI SCRIPT GENERATOR FOR FIVEM', W / 2, 872 + (1 - tag) * 12, { f: font(700, 20), fill: 'rgba(255,170,110,.8)', track: 9, align: 'center', alpha: tag });
}

// A key click wherever typed text gains a character (every other one past
// the first few — at this speed every key would blur into a buzz).
function keyClicks(typed, a, b) { const out = []; let last = 0;
  for (let t = a; t < b; t += .001) { const n = typed(t); if (n > last) { if (n < 6 || n % 2 === 0) out.push({ t, k: 'key', n }); last = n; } }
  return out; }
