/**
 * The narrator: a hooded figure in an LED face mask, lit orange from the
 * right (the brand neon) and cyan from the left (the city). The mask's LED
 * matrix is the mouth — it is driven by the voice-over's loudness and by the
 * letter being spoken (wide on e/i, round on o/u, shut on m/b/p).
 *
 * Origin (0, 0) is the centre of the face; at scale 1 the figure is about
 * 1000 px tall from hood top to the bottom of the chest.
 */
const Character = (() => {
  let markImg = null;
  const LED = { cols: 23, rows: 10, x0: -104, x1: 104, y0: 30, y1: 150 };

  function setMark(img) { markImg = img; }

  // Paths — built per frame because the features shift with the head turn.
  function hoodOuter(c) {
    c.beginPath(); c.moveTo(0, -305);
    c.bezierCurveTo(150, -305, 245, -200, 255, -40);
    c.bezierCurveTo(262, 80, 240, 170, 205, 240);
    c.lineTo(-205, 240);
    c.bezierCurveTo(-240, 170, -262, 80, -255, -40);
    c.bezierCurveTo(-245, -200, -150, -305, 0, -305); c.closePath();
  }
  function hoodInner(c, k) {
    c.beginPath(); c.moveTo(k, -238);
    c.bezierCurveTo(k + 115, -232, k + 172, -130, k + 172, -10);
    c.bezierCurveTo(k + 172, 110, k + 120, 210, k, 262);
    c.bezierCurveTo(k - 120, 210, k - 172, 110, k - 172, -10);
    c.bezierCurveTo(k - 172, -130, k - 115, -232, k, -238); c.closePath();
  }
  function torso(c) {
    c.beginPath(); c.moveTo(-600, 820);
    c.bezierCurveTo(-590, 600, -560, 440, -470, 370);
    c.bezierCurveTo(-380, 300, -240, 262, -110, 250);
    c.lineTo(110, 250);
    c.bezierCurveTo(240, 262, 380, 300, 470, 370);
    c.bezierCurveTo(560, 440, 590, 600, 600, 820); c.closePath();
  }
  function faceShape(c, k) {
    c.beginPath(); c.ellipse(k, -6, 122, 168, 0, 0, TAU);
  }
  function maskShape(c, k) {
    c.beginPath(); c.moveTo(k - 126, 26);
    c.bezierCurveTo(k - 70, 6, k - 30, -6, k, -6);
    c.bezierCurveTo(k + 30, -6, k + 70, 6, k + 126, 26);
    c.bezierCurveTo(k + 130, 80, k + 118, 120, k + 84, 150);
    c.bezierCurveTo(k + 54, 172, k + 26, 180, k, 180);
    c.bezierCurveTo(k - 26, 180, k - 54, 172, k - 84, 150);
    c.bezierCurveTo(k - 118, 120, k - 130, 80, k - 126, 26); c.closePath();
  }

  // Is LED (col,row) lit, and how bright? → 0..1
  function mouthLevel(lx, ly, m) {
    const cy = 94;
    const a = 30 + 34 * m.wide + 10 * m.open * (1 - m.round) - 14 * m.round;
    const b = 4 + 40 * m.open * (1 - .25 * m.wide) + 8 * m.round * m.open;
    if (m.open < .06) {
      // Closed: a thin line with a slight smile.
      const yy = cy + m.smile * 9 * (1 - (lx / a) ** 2) - m.smile * 4;
      return Math.abs(lx) < a && Math.abs(ly - yy) < 6.5 ? .95 : 0;
    }
    const v = (lx / a) ** 2 + ((ly - cy) / b) ** 2;
    if (v > 1.12) return 0;
    if (v > .58) return 1;            // lips
    return ly < cy - b * .35 ? .7 : .32;   // teeth row brighter than the mouth's depth
  }

  function draw(c, o) {
    const k = (o.turn || 0) * 14;           // feature shift for a hint of head turn
    const m = { open: clamp(o.open || 0), wide: clamp(o.wide || 0), round: clamp(o.round || 0), smile: o.smile ?? .6 };
    const glow = o.ledGlow ?? 1, rim = o.rim ?? 1;
    c.save();
    c.translate(o.x, o.y); c.scale(o.scale, o.scale);

    // ---- Torso (moves less than the head) ----
    c.save(); c.translate(-(o.bodyDx || 0), -(o.bodyDy || 0));
    torso(c);
    let g = c.createLinearGradient(0, 240, 0, 820); g.addColorStop(0, '#1c1b24'); g.addColorStop(1, '#0b0b10');
    c.fillStyle = g; c.fill();
    c.save(); torso(c); c.clip();
    // Key (orange, right) and fill (cyan, left).
    g = c.createLinearGradient(600, 0, 150, 0); g.addColorStop(0, `rgba(255,120,40,${.42 * rim})`); g.addColorStop(1, 'rgba(255,120,40,0)');
    c.fillStyle = g; c.fillRect(-600, 200, 1200, 600);
    g = c.createLinearGradient(-600, 0, -180, 0); g.addColorStop(0, 'rgba(60,200,255,.26)'); g.addColorStop(1, 'rgba(60,200,255,0)');
    c.fillStyle = g; c.fillRect(-600, 200, 1200, 600);
    // Fabric folds.
    c.strokeStyle = 'rgba(0,0,0,.45)'; c.lineWidth = 10; c.lineCap = 'round';
    c.beginPath(); c.moveTo(-120, 300); c.quadraticCurveTo(-170, 470, -150, 720); c.stroke();
    c.beginPath(); c.moveTo(140, 300); c.quadraticCurveTo(190, 480, 175, 720); c.stroke();
    c.strokeStyle = 'rgba(255,255,255,.04)'; c.lineWidth = 6;
    c.beginPath(); c.moveTo(-400, 360); c.quadraticCurveTo(-450, 520, -440, 800); c.stroke();
    c.beginPath(); c.moveTo(400, 360); c.quadraticCurveTo(450, 520, 442, 800); c.stroke();
    // Chest print: the anvil mark.
    if (markImg) { c.globalAlpha = .9; c.drawImage(markImg, 200, 420, 120, 120 * markImg.height / markImg.width); c.globalAlpha = 1; }
    c.restore();
    // Rim light on the shoulders.
    c.save(); torso(c); c.clip(); c.lineWidth = 9; c.globalAlpha = rim;
    g = c.createLinearGradient(-600, 0, 600, 0);
    g.addColorStop(0, 'rgba(90,220,255,.85)'); g.addColorStop(.3, 'rgba(90,220,255,0)'); g.addColorStop(.7, 'rgba(255,130,40,0)'); g.addColorStop(1, 'rgba(255,140,50,1)');
    c.strokeStyle = g; torso(c); c.stroke(); c.restore();
    c.restore();

    // ---- Head group ----
    c.save(); c.rotate(o.tilt || 0);
    // Hood
    hoodOuter(c);
    g = c.createLinearGradient(0, -305, 0, 240); g.addColorStop(0, '#24232e'); g.addColorStop(1, '#121118');
    c.fillStyle = g; c.fill();
    c.save(); hoodOuter(c); c.clip();
    g = c.createLinearGradient(260, 0, 40, 0); g.addColorStop(0, `rgba(255,125,45,${.45 * rim})`); g.addColorStop(1, 'rgba(255,125,45,0)');
    c.fillStyle = g; c.fillRect(-300, -320, 600, 600);
    g = c.createLinearGradient(-260, 0, -80, 0); g.addColorStop(0, 'rgba(70,210,255,.3)'); g.addColorStop(1, 'rgba(70,210,255,0)');
    c.fillStyle = g; c.fillRect(-300, -320, 600, 600);
    // Hood seam
    c.strokeStyle = 'rgba(0,0,0,.4)'; c.lineWidth = 5; c.beginPath(); c.moveTo(k * .3, -305); c.quadraticCurveTo(k * .5, -270, k * .6, -238); c.stroke();
    c.lineWidth = 12; c.strokeStyle = g;
    c.restore();
    // Hood rim light
    c.save(); hoodOuter(c); c.clip(); c.lineWidth = 10; c.globalAlpha = rim;
    g = c.createLinearGradient(-260, 0, 260, 0);
    g.addColorStop(0, 'rgba(90,225,255,.95)'); g.addColorStop(.32, 'rgba(90,225,255,0)'); g.addColorStop(.62, 'rgba(255,130,40,0)'); g.addColorStop(1, 'rgba(255,150,60,1)');
    c.strokeStyle = g; hoodOuter(c); c.stroke(); c.restore();

    // Opening: deep shadow, with the hood's thickness lit along its edge.
    hoodInner(c, k * .45); c.fillStyle = '#050407'; c.fill();
    c.save(); hoodInner(c, k * .45); c.clip();
    c.lineWidth = 16; c.strokeStyle = 'rgba(0,0,0,.9)'; hoodInner(c, k * .45); c.stroke();
    c.restore();
    c.save(); c.lineWidth = 4; g = c.createLinearGradient(-170, 0, 170, 0);
    g.addColorStop(0, 'rgba(90,220,255,.35)'); g.addColorStop(.4, 'rgba(0,0,0,0)'); g.addColorStop(.75, 'rgba(0,0,0,0)'); g.addColorStop(1, 'rgba(255,140,60,.55)');
    c.strokeStyle = g; hoodInner(c, k * .45); c.stroke(); c.restore();

    // Face
    c.save(); hoodInner(c, k * .45); c.clip();
    faceShape(c, k);
    g = c.createLinearGradient(0, -180, 0, 160); g.addColorStop(0, '#120d0d'); g.addColorStop(.35, '#3a2722'); g.addColorStop(1, '#2c1d19');
    c.fillStyle = g; c.fill();
    c.save(); faceShape(c, k); c.clip();
    // Hood casts the forehead into shadow.
    g = c.createLinearGradient(0, -180, 0, -60); g.addColorStop(0, 'rgba(3,2,4,.95)'); g.addColorStop(1, 'rgba(3,2,4,0)');
    c.fillStyle = g; c.fillRect(-200, -200, 400, 160);
    // Cheek lights.
    g = c.createRadialGradient(k + 120, 0, 0, k + 120, 0, 150); g.addColorStop(0, 'rgba(255,130,50,.35)'); g.addColorStop(1, 'rgba(255,130,50,0)');
    c.fillStyle = g; c.fillRect(-200, -200, 400, 400);
    g = c.createRadialGradient(k - 130, -10, 0, k - 130, -10, 130); g.addColorStop(0, 'rgba(80,210,255,.22)'); g.addColorStop(1, 'rgba(80,210,255,0)');
    c.fillStyle = g; c.fillRect(-200, -200, 400, 400);
    // The mask's LEDs light the face from below as it talks.
    g = c.createRadialGradient(k, 60, 10, k, 40, 170); g.addColorStop(0, `rgba(255,120,30,${.18 + .3 * m.open * glow})`); g.addColorStop(1, 'rgba(255,120,30,0)');
    c.fillStyle = g; c.fillRect(-200, -200, 400, 400);
    c.restore();

    // Brows
    const by = -78 - (o.brow || 0) * 9;
    c.fillStyle = '#0d0909';
    for (const sx of [-1, 1]) {
      c.beginPath(); const bx = k * 1.1 + sx * 52;
      c.moveTo(bx - sx * 38, by + 6); c.quadraticCurveTo(bx, by - 10 - (o.brow || 0) * 3, bx + sx * 36, by + 2);
      c.quadraticCurveTo(bx, by - 2, bx - sx * 38, by + 10); c.closePath(); c.fill();
    }
    // Eyes
    const open = 1 - clamp(o.blink || 0);
    const lx = (o.look?.[0] || 0) * 7, ly = (o.look?.[1] || 0) * 4;
    for (const sx of [-1, 1]) {
      const ex = k * 1.15 + sx * 50, ey = -40, ew = 31, eh = 15 * open + .5;
      c.save();
      c.beginPath(); c.moveTo(ex - ew, ey); c.quadraticCurveTo(ex, ey - eh * 1.45, ex + ew, ey - 2);
      c.quadraticCurveTo(ex, ey + eh * 1.05, ex - ew, ey); c.closePath();
      c.fillStyle = '#b9b1ad'; c.fill(); c.clip();
      c.fillStyle = '#4a3326'; c.beginPath(); c.arc(ex + lx, ey + ly - 1, 12.5, 0, TAU); c.fill();
      c.fillStyle = '#7a5134'; c.beginPath(); c.arc(ex + lx, ey + ly - 1, 9, 0, TAU); c.fill();
      c.fillStyle = '#050304'; c.beginPath(); c.arc(ex + lx, ey + ly - 1, 5.6, 0, TAU); c.fill();
      c.fillStyle = 'rgba(255,255,255,.95)'; c.beginPath(); c.arc(ex + lx + 4, ey + ly - 5, 2.6, 0, TAU); c.fill();
      c.fillStyle = 'rgba(255,150,70,.8)'; c.beginPath(); c.arc(ex + lx - 3, ey + ly + 4, 1.6, 0, TAU); c.fill();
      // Upper-lid shadow
      g = c.createLinearGradient(0, ey - 16, 0, ey); g.addColorStop(0, 'rgba(10,6,6,.85)'); g.addColorStop(1, 'rgba(10,6,6,0)');
      c.fillStyle = g; c.fillRect(ex - 40, ey - 20, 80, 22);
      c.restore();
      c.strokeStyle = '#0a0606'; c.lineWidth = 3.5;
      c.beginPath(); c.moveTo(ex - ew - 2, ey + 1); c.quadraticCurveTo(ex, ey - eh * 1.45 - 2, ex + ew + 2, ey - 3); c.stroke();
    }

    // LED mask
    maskShape(c, k);
    g = c.createLinearGradient(0, -6, 0, 180); g.addColorStop(0, '#16151c'); g.addColorStop(1, '#08080b');
    c.fillStyle = g; c.fill();
    c.save(); maskShape(c, k); c.clip();
    const sxp = (LED.x1 - LED.x0) / (LED.cols - 1), syp = (LED.y1 - LED.y0) / (LED.rows - 1);
    for (let j = 0; j < LED.rows; j++) for (let i = 0; i < LED.cols; i++) {
      const px = LED.x0 + i * sxp, py = LED.y0 + j * syp;
      const lvl = mouthLevel(px, py, m) * glow;
      c.fillStyle = lvl > 0 ? `rgba(255,${Math.round(120 + 70 * lvl)},${Math.round(40 + 40 * lvl)},${.25 + .75 * lvl})` : 'rgba(255,140,70,.16)';
      c.beginPath(); c.arc(k + px, py, lvl > 0 ? 3.4 : 2.6, 0, TAU); c.fill();
    }
    // Gloss
    g = c.createLinearGradient(0, -6, 0, 70); g.addColorStop(0, 'rgba(255,255,255,.14)'); g.addColorStop(1, 'rgba(255,255,255,0)');
    c.fillStyle = g; c.beginPath(); c.ellipse(k + 30, 22, 80, 26, -.05, 0, TAU); c.fill();
    c.restore();
    c.lineWidth = 3; g = c.createLinearGradient(-130, 0, 130, 0);
    g.addColorStop(0, 'rgba(90,220,255,.5)'); g.addColorStop(.5, 'rgba(255,255,255,.05)'); g.addColorStop(1, 'rgba(255,150,70,.8)');
    c.strokeStyle = g; maskShape(c, k); c.stroke();
    c.restore(); // face clip

    // Drawstrings
    for (const sx of [-1, 1]) {
      const sw = Math.sin((o.time || 0) * 2.1 + sx) * 6;
      c.strokeStyle = '#d9d3cc'; c.lineWidth = 7; c.lineCap = 'round';
      const x0 = sx * 58, y0 = 238;
      c.beginPath(); c.moveTo(x0, y0); c.quadraticCurveTo(x0 + sx * 6, y0 + 90, x0 + sw + sx * 4, y0 + 175); c.stroke();
      c.strokeStyle = 'rgba(0,0,0,.35)'; c.lineWidth = 3; c.stroke();
      c.fillStyle = '#ff8a3a'; rrect(c, x0 + sw + sx * 4 - 6, y0 + 172, 12, 30, 4); c.fill();
    }
    c.restore(); // head group
    c.restore();
  }
  return { draw, setMark };
})();
