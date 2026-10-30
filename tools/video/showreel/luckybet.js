/**
 * LuckyBet, the in-game dice casino from the owner's Design mode recording
 * (2026-10-29): the Dice screen as the recording shows it — the header with
 * its "DEMO · FAKE MONEY" badge and balance, the game tabs, the roll result,
 * the result bar and target slider, target / payout / win chance, Roll under
 * / Roll over, the Bet button and the bet amount with ½, 2× and Max. Shared
 * by the episodes that show it (design, casino).
 */
const LuckyBet = (() => {
  // On a 390×780 base. st: build(k) 0..1 per element, gold 0 (green) → 1
  // (the edited Bet button), hist 0..1 (the v3 row of recent rolls), roll
  // (the shown result), bal (the shown balance), grey 0..1 (the opener's
  // draft), outline: [id, p] the Edit selection, hover: id. For the
  // showcase: amount (the bet), keys [½, 2×, Max] pressed 0..1, statHide
  // [bool×3] and noBadge (taken out of the phone to be shown on their own),
  // shift(k) → [dx, dy] (an element lifted off the screen, phone units) and
  // plate(k) 0..1 (the glass card under a lifted element).
  const PH = { w: 390, h: 780 };
  // Kept just under the bloom threshold: the recording's brighter green and a
  // pure gold threw a halo and streaks across the whole frame.
  const GREEN = [30, 196, 108], GOLD = [214, 150, 8], GOLD_TOP = [232, 184, 60];
  const HIST = [['73.41', 1], ['21.05', 0], ['88.12', 1], ['44.90', 0], ['61.37', 1]];
  function boxes(st) {
    const so = 46 * (st.hist || 0);
    return { header: [18, 52, 354, 58], tabs: [18, 118, 354, 34], hist: [18, 162, 354, 36], result: [18, 162 + so, 354, 118],
      slider: [18, 290 + so, 354, 34], stats: [18, 334 + so, 354, 58], toggle: [18, 402 + so, 354, 40], bet: [18, 452 + so, 354, 50],
      footer: [18, 682, 354, 66] };
  }
  function money(v) { return '$' + Math.round(v).toLocaleString('en-US'); }
  function drawPhone(c, x, y, s, st = {}) {
    const P = k => clamp(st.build ? st.build(k) : 1);
    const grey = st.grey || 0;
    const green = grey > .5 ? 'rgb(96,104,116)' : `rgb(${GREEN})`;
    const B = boxes(st);
    c.save(); c.translate(x, y); c.scale(s, s);
    // Frame.
    rrect(c, 0, 0, PH.w, PH.h, 54); c.fillStyle = '#05070a'; c.fill();
    c.lineWidth = 3; c.strokeStyle = 'rgba(255,255,255,.14)'; c.stroke();
    rrect(c, 8, 8, PH.w - 16, PH.h - 16, 47); const sg = c.createLinearGradient(0, 0, 0, PH.h); sg.addColorStop(0, grey > .5 ? '#15171c' : '#111c22'); sg.addColorStop(1, '#0b1216');
    c.fillStyle = sg; c.fill();
    c.save(); if (!st.shift) { rrect(c, 8, 8, PH.w - 16, PH.h - 16, 47); c.clip(); }
    rrect(c, 140, 18, 110, 28, 14); c.fillStyle = '#000'; c.fill();
    text(c, '23:06', 40, 38, { f: font(700, 15, 'ui'), fill: '#e8e8f0' });
    c.fillStyle = '#e8e8f0'; for (let i = 0; i < 4; i++) c.fillRect(318 + i * 5, 36 - i * 3, 3, 4 + i * 3); rrect(c, 342, 27, 24, 12, 3); c.fill();
    const pop = (k, fn) => { const p = P(k); if (p <= 0) return; const [bx, by, bw, bh] = B[k] || [0, 0, PH.w, PH.h];
      c.save(); if (st.shift) { const [dx, dy] = st.shift(k); c.translate(dx, dy); }
      c.globalAlpha *= clamp(p * 2); const sc = lerp(.92, 1, E.outBack(p)); c.translate(bx + bw / 2, by + bh / 2); c.scale(sc, sc); c.translate(-bx - bw / 2, -by - bh / 2);
      const pl = st.plate ? st.plate(k) : 0;
      if (pl > 0) { rrect(c, bx - 9, by - 9, bw + 18, bh + 18, 16); c.fillStyle = `rgba(13,22,28,${.94 * pl})`; c.fill(); c.strokeStyle = `rgba(52,211,153,${.6 * pl})`; c.lineWidth = 2; c.stroke(); }
      fn(bx, by, bw, bh); c.restore(); };
    const card = (bx, by, bw, bh, r = 14) => { rrect(c, bx, by, bw, bh, r); c.fillStyle = 'rgba(255,255,255,.045)'; c.fill(); };
    // Header: logo, name, DEMO · FAKE MONEY, balance, close.
    pop('header', (bx, by) => {
      logo(c, bx + 2, by + 6, green);
      text(c, 'LuckyBet', bx + 56, by + 26, { f: font(800, 22), fill: grey > .5 ? '#b0b4bd' : '#f4f4f8' });
      if (!st.noBadge) badge(c, bx + 56, by + 34, grey);
      rrect(c, bx + 206, by + 16, 22, 18, 4); c.fillStyle = green; c.fill(); c.fillStyle = '#0b1216'; c.fillRect(bx + 218, by + 22, 7, 6);
      text(c, 'BALANCE', bx + 236, by + 20, { f: font(700, 11, 'ui'), fill: 'rgba(255,255,255,.5)', track: 1 });
      const pay = st.payFlash || 0;
      text(c, money(st.bal ?? 10000), bx + 236, by + 42, { f: font(800, 19, 'ui'), fill: pay > 0 ? `rgb(${mix3([244, 244, 248], GREEN, pay).map(Math.round)})` : '#f4f4f8' });
      c.strokeStyle = 'rgba(255,255,255,.5)'; c.lineWidth = 2.5; c.lineCap = 'round';
      c.beginPath(); c.moveTo(bx + 334, by + 21); c.lineTo(bx + 346, by + 33); c.moveTo(bx + 346, by + 21); c.lineTo(bx + 334, by + 33); c.stroke();
    });
    // Game tabs.
    pop('tabs', (bx, by) => {
      let tx = bx; ['Dice', 'Crash', 'Mines', 'Plinko', 'Limbo', 'Blackjack'].forEach((l, i) => { c.font = font(700, 14, 'ui'); const w = c.measureText(l).width + 28;
        rrect(c, tx, by + 2, w, 30, 15); c.fillStyle = i === 0 ? green : 'rgba(255,255,255,.06)'; c.fill();
        text(c, l, tx + 14, by + 22, { f: font(700, 14, 'ui'), fill: i === 0 ? '#06140c' : 'rgba(255,255,255,.6)' }); tx += w + 7; });
    });
    // v3: a row of recent rolls.
    const hi = clamp(st.hist || 0);
    if (hi > 0) { const [bx, by, bw, bh] = B.hist; c.save(); c.globalAlpha *= hi; c.beginPath(); c.rect(bx - 4, by - 4, bw + 8, (bh + 8) * hi); c.clip();
      text(c, 'LAST', bx + 2, by + 23, { f: font(700, 11, 'ui'), fill: 'rgba(255,255,255,.45)', track: 1 });
      HIST.forEach(([v, win], i) => { const hx = bx + 40 + i * 63; rrect(c, hx, by + 4, 58, 28, 8);
        c.fillStyle = win ? 'rgba(34,224,122,.16)' : 'rgba(239,68,68,.16)'; c.fill();
        text(c, v, hx + 29, by + 23, { f: font(700, 13, 'mono'), fill: win ? `rgb(${GREEN})` : '#f87171', align: 'center' }); });
      c.restore(); }
    // Roll result.
    pop('result', (bx, by, bw, bh) => {
      card(bx, by, bw, bh, 16);
      text(c, 'ROLL RESULT', bx + bw / 2, by + 32, { f: font(700, 13, 'ui'), fill: 'rgba(255,255,255,.55)', align: 'center', track: 2 });
      const won = st.won || 0;
      text(c, (st.roll ?? 50).toFixed(2), bx + bw / 2, by + 92, { f: font(800, 56), fill: won > 0 ? `rgb(${mix3([244, 244, 248], GREEN, won).map(Math.round)})` : '#f4f4f8', align: 'center' });
    });
    // Result bar (red under the target, green over it) and the target slider.
    pop('slider', (bx, by, bw) => {
      const tgt = .5, m = clamp((st.roll ?? 50) / 100);
      rrect(c, bx, by + 6, bw * tgt, 8, 4); c.fillStyle = grey > .5 ? '#4b5260' : '#ef4444'; c.fill();
      rrect(c, bx + bw * tgt, by + 6, bw * (1 - tgt), 8, 4); c.fillStyle = green; c.fill();
      c.fillStyle = '#fff'; c.beginPath(); c.arc(bx + bw * m, by + 10, 10, 0, TAU); c.fill();
      rrect(c, bx + 4, by + 26, bw - 8, 4, 2); c.fillStyle = 'rgba(255,255,255,.1)'; c.fill();
      rrect(c, bx + 4, by + 26, (bw - 8) * tgt, 4, 2); c.fillStyle = green; c.fill();
      c.fillStyle = green; c.beginPath(); c.arc(bx + 4 + (bw - 8) * tgt, by + 28, 6, 0, TAU); c.fill();
    });
    pop('stats', (bx, by) => {
      STATS.forEach((_, i) => { if (!(st.statHide && st.statHide[i])) statCard(c, i, bx + i * 120, by); });
    });
    pop('toggle', (bx, by, bw, bh) => {
      card(bx, by, bw, bh, 12); rrect(c, bx + bw / 2 + 2, by + 4, bw / 2 - 6, bh - 8, 9); c.fillStyle = 'rgba(255,255,255,.1)'; c.fill();
      text(c, 'Roll under', bx + bw / 4, by + 26, { f: font(600, 15, 'ui'), fill: 'rgba(255,255,255,.55)', align: 'center' });
      text(c, 'Roll over', bx + bw * .75, by + 26, { f: font(700, 15, 'ui'), fill: '#fff', align: 'center' });
    });
    // The Bet button: green, or gold after the first edit.
    pop('bet', (bx, by, bw, bh) => {
      const gd = clamp(st.gold || 0), press = st.press || 0;
      c.save(); c.translate(bx + bw / 2, by + bh / 2); c.scale(1 - press * .05, 1 - press * .05); c.translate(-bx - bw / 2, -by - bh / 2);
      rrect(c, bx, by, bw, bh, 14);
      if (grey > .5) c.fillStyle = 'rgb(96,104,116)';
      else { const g = c.createLinearGradient(bx, by, bx, by + bh); const top = mix3(GREEN, GOLD_TOP, gd), bot = mix3(GREEN, GOLD, gd);
        g.addColorStop(0, `rgb(${top.map(Math.round)})`); g.addColorStop(1, `rgb(${bot.map(Math.round)})`); c.fillStyle = g; }
      c.fill();
      const sweep = st.sweep || 0;
      if (sweep > 0 && sweep < 1) { c.save(); rrect(c, bx, by, bw, bh, 14); c.clip(); c.globalCompositeOperation = 'lighter';
        const sx = lerp(bx - 60, bx + bw + 60, sweep), g = c.createLinearGradient(sx - 50, 0, sx + 50, 0);
        g.addColorStop(0, 'rgba(255,255,255,0)'); g.addColorStop(.5, 'rgba(255,240,200,.85)'); g.addColorStop(1, 'rgba(255,255,255,0)');
        c.fillStyle = g; c.fillRect(bx, by, bw, bh); c.restore(); }
      text(c, `Bet $${st.amount ?? 100} · Roll over`, bx + bw / 2, by + 32, { f: font(800, 18, 'ui'), fill: '#08140d', align: 'center' });
      c.restore();
    });
    pop('footer', (bx, by) => {
      c.fillStyle = 'rgba(255,255,255,.06)'; c.fillRect(0, by - 8, PH.w, 1.5);
      text(c, 'BET AMOUNT', bx, by + 12, { f: font(700, 12, 'ui'), fill: 'rgba(255,255,255,.5)', track: 1 });
      card(bx, by + 22, 210, 38, 10); text(c, '$', bx + 12, by + 47, { f: font(800, 16, 'ui'), fill: green });
      text(c, String(st.amount ?? 100), bx + 26, by + 47, { f: font(800, 16, 'ui'), fill: '#f4f4f8' });
      ['½', '2×', 'Max'].forEach((l, i) => { const kx = bx + 220 + i * 46, kp = st.keys ? st.keys[i] || 0 : 0;
        if (kp > 0) { c.save(); c.translate(kx + 20, by + 41); c.scale(1 - kp * .08, 1 - kp * .08); c.translate(-kx - 20, -by - 41); }
        card(kx, by + 22, 40, 38, 10);
        if (kp > 0) { rrect(c, kx, by + 22, 40, 38, 10); c.fillStyle = `rgba(${GREEN},${.45 * kp})`; c.fill(); c.strokeStyle = `rgba(${GREEN},${kp})`; c.lineWidth = 2; c.stroke(); }
        text(c, l, kx + 20, by + 47, { f: font(700, 14, 'ui'), fill: '#f4f4f8', align: 'center' });
        if (kp > 0) c.restore(); });
    });
    c.fillStyle = 'rgba(255,255,255,.35)'; rrect(c, 140, PH.h - 22, 110, 5, 3); c.fill();
    c.restore();
    // Edit-mode hover and selection outlines (dashed, like a design tool).
    if (st.hover && B[st.hover]) { const [bx, by, bw, bh] = B[st.hover]; c.save(); c.setLineDash([6, 5]); c.strokeStyle = 'rgba(167,139,250,.9)'; c.lineWidth = 2 / s * .9; rrect(c, bx - 4, by - 4, bw + 8, bh + 8, 10); c.stroke(); c.restore(); }
    if (st.outline) { const [id, p] = st.outline; const [bx, by, bw, bh] = B[id]; if (p > 0) { c.save(); c.globalAlpha *= p; c.strokeStyle = '#a78bfa'; c.lineWidth = 3 / s;
      const g = lerp(18, 5, E.outExpo(p)); rrect(c, bx - g, by - g, bw + 2 * g, bh + 2 * g, 12); c.stroke();
      c.fillStyle = '#a78bfa'; for (const [hx, hy] of [[bx - g, by - g], [bx + bw + g, by - g], [bx - g, by + bh + g], [bx + bw + g, by + bh + g]]) c.fillRect(hx - 5, hy - 5, 10, 10);
      c.restore(); } }
    c.restore();
  }

  // The app's mark: a die face of six pips in a green tile (44×44 at x, y).
  function logo(c, x, y, green) {
    rrect(c, x, y, 44, 44, 12); c.fillStyle = green; c.fill();
    c.fillStyle = '#0b1216'; c.beginPath(); c.arc(x + 22, y + 22, 10, 0, TAU); c.fill();
    c.fillStyle = green; for (let i = 0; i < 6; i++) { const a = i / 6 * TAU; c.beginPath(); c.arc(x + 22 + Math.cos(a) * 6.5, y + 22 + Math.sin(a) * 6.5, 2, 0, TAU); c.fill(); }
  }
  // The header's badge, 136×20 at x, y.
  function badge(c, x, y, grey = 0, fill = '#f59e0b') {
    rrect(c, x, y, 136, 20, 6); c.fillStyle = grey > .5 ? '#5b6170' : fill; c.fill();
    text(c, 'DEMO · FAKE MONEY', x + 68, y + 15, { f: font(800, 11.5, 'ui'), fill: '#1a1205', align: 'center', track: 1 });
  }
  // One of the three stat cards under the slider, 114×58 at x, y.
  const STATS = [['TARGET', '50.00'], ['PAYOUT', '1.98×'], ['WIN CHANCE', '49.99%']];
  function statCard(c, i, x, y) {
    const [l, v] = STATS[i];
    rrect(c, x, y, 114, 58, 12); c.fillStyle = 'rgba(255,255,255,.045)'; c.fill();
    text(c, l, x + 12, y + 22, { f: font(700, 11, 'ui'), fill: 'rgba(255,255,255,.5)', track: 1 });
    text(c, v, x + 12, y + 46, { f: font(800, 17, 'ui'), fill: '#f4f4f8' });
  }

  return { PH, GREEN, boxes, money, draw: drawPhone, logo, badge, statCard, STATS };
})();
