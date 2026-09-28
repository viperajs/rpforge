/* Short #3 — деплой до сървъра (1080x1920, 15 s).
 *
 *   0.0  кука: думите изскачат отдолу — "STILL / UPLOADING / EVERY / SCRIPT?" — и червен X
 *   1.5  "Deploy to server" → файловете летят към конзолата на FXServer →
 *        staged → `ensure drug-lab` → Started resource
 *   8.0  пет карти: сдвояване веднъж, всеки билд, твоят сървър, безплатно, нула качвания
 *  11.8  удар по наковалнята → rpforge.co
 *
 * Честно за последната стъпка: companion-ът пише в собствената си папка и
 * казва да я преместиш и да пуснеш `ensure` (companion/rpforge_deploy/server.lua,
 * CLAUDE.md "Why it can't be one-click"). Затова куката е "UPLOADING", не
 * "FTP" — качването наистина го няма, достъпът до файловете — не.
 */
'use strict';

const DURATION = 15;
FILM.duration = DURATION;
FILM.out = 'promo/shorts/rpforge-deploy-15s.mp4';
FILM.music = { start: 1.5, drumsFrom: 1.5, drumsTo: 11.3, full: [[1.5, 11.3]], light: [], gaps: [[11.3, 11.8]],
               arpFrom: 0, fills: false, transpose: -2, prog: [0, 2, 3, 1] };

function buildFilm() {

const HOOK = [-0.06, 0.25, 0.5, 0.75];
const X1 = 1.05, X2 = 1.17;
const TAP = 2.7, INSTALL = 3.4, STAGED = 4.3, LIVE = 6.2;
const CARDS = [8.0, 8.5, 9.0, 9.5, 10.0];
const STRIKE = 11.8;

shortBase({
  strikes: [
    ...HOOK.map((a, i) => [Math.max(0, a), 0.24 + i * 0.06, 0.15]),
    [X1, 0.5, 0.25], [1.5, 0.3, 0.12], [LIVE, 0.35, 0.25],
    ...CARDS.map(a => [a, 0.18, 0.08]),
    [STRIKE, 0.85, 1],
  ],
  duration: DURATION,
});

// ── 0.0 · кука: думите изскачат отдолу, после X ────────────────────────
(function hook() {
  const S = $('#h-hook'), lines = $$('#h-hook .hk-line'), box = $('#h-hook .hook'), strokes = $$('#hk-x path');
  HOOK.forEach(a => cue(Math.max(0, a) + 0.08, 'hit'));
  cue(X1, 'stamp'); cue(X2, 'whoosh', { d: 0.15, v: 0.7 });
  cue(0.1, 'riser', { d: 1.4 });
  scene('h-hook', 0, 1.7, t => {
    sceneFade(S, t, -1, 1.7, { fin: 0.01, fout: 0.3, zout: 0.25, blur: 16 });
    css(box, { transform: `scale(${(1 + p(t, 0, 1.5, E.linear) * 0.04).toFixed(4)})` });
    lines.forEach((el, i) => {
      const a = HOOK[i], k = p(t, a, 0.3, E.outBack);
      const dim = 1 - p(t, X1 + 0.05, 0.2) * 0.4;
      css(el, {
        opacity: (clamp(p(t, a, 0.08, E.linear) * 1.2) * dim).toFixed(3),
        transform: `translate3d(0, ${((1 - k) * 240).toFixed(1)}px, 0) rotate(${((1 - k) * (i % 2 ? 7 : -7)).toFixed(2)}deg)`,
      });
    });
    [X1, X2].forEach((a, i) => css(strokes[i], { strokeDashoffset: (1 - p(t, a, 0.12, E.outCubic)).toFixed(4), opacity: t < a ? 0 : 1 }));
  });
})();

// ── 1.5 · браузър → сървър ──────────────────────────────────────────────
(function deploy() {
  const S = $('#h-dep'), kick = $('#h-dep .kick'), h1 = $('#dp-h1'), h2 = $('#dp-h2');
  const card = $('#dp-card'), btn = $('#dp-btn'), q = $('#dp-q'), ins = $('#dp-i'), st = $('#dp-s');
  const wire = $('#dp-wire'), chipsEl = $('#dp-chips'), term = $('#dp-term'), body = $('#dp-body'), tap = $('#dp-tap');
  const FILES = ['fxmanifest.lua', 'config.lua', 'client.lua', 'server.lua', 'html/index.html', 'html/style.css', 'html/app.js', 'README.md'];
  chipsEl.innerHTML = FILES.map(f => `<span class="chipfly">${f}</span>`).join('');
  const chips = $$('.chipfly', chipsEl);
  const r = rng(77), paths = FILES.map(() => ({ x0: 200 + r() * 520, x1: 380 + r() * 160, wob: (r() - 0.5) * 160 }));
  const fly = i => INSTALL + 0.05 + i * 0.1;
  const ensT = Typer('ensure drug-lab', 5.25, 22, 8);
  const LINES = [
    [1.7, 'm', '[rpforge_deploy] paired. waiting for deployments…'],
    [INSTALL, '', '[rpforge_deploy] checking for pending deployments...'],
    [STAGED - 0.1, '', '[rpforge_deploy] deployment 12: wrote 8 file(s) to resources/rpforge_deploy/deployed/drug-lab'],
    [4.85, 'y', '# one manual step: move it into resources/'],
    [ensT.start - 0.01, 'type', ''],
    [LIVE, 'g', 'Started resource drug-lab'],
  ];
  const bp = rel(btn);
  cue(TAP, 'click');
  FILES.forEach((_, i) => cue(fly(i) + 0.3, 'tick', { v: 0.8 }));
  cue(STAGED, 'pop'); cue(LIVE, 'success');
  burst(LIVE + 0.02, 540, 1380, 90, { seed: 31, power: 0.6, up: 0.7 });
  scene('h-dep', 1.45, 7.95, t => {
    sceneFade(S, t, 1.45, 7.95, { fin: 0.2, fout: 0.3, zin: 0.1, zout: 0.1 });
    rise(kick, p(t, 1.5, 0.5, E.outQuint), { y: 40, blur: 10 });
    const sw = p(t, LIVE, 0.35, E.outCubic);
    rise(h1, p(t, 1.6, 0.5, E.outQuint) * (1 - sw), { y: 40, blur: 10 });
    rise(h2, sw, { y: 40, blur: 10 });
    const ck = p(t, 1.7, 0.6, E.outBackSoft), tk = p(t, 1.9, 0.6, E.outBackSoft);
    css(card, { opacity: clamp(ck * 1.5), transform: `translate3d(0, ${((1 - ck) * -80).toFixed(1)}px, 0) scale(${lerp(0.92, 1, ck).toFixed(4)})` });
    css(term, { opacity: clamp(tk * 1.5), transform: `translate3d(0, ${((1 - tk) * 100).toFixed(1)}px, 0) scale(${lerp(0.92, 1, tk).toFixed(4)})`,
                boxShadow: `0 60px 140px -30px rgba(0,0,0,0.95), 0 0 ${(90 * inOut(t, LIVE, LIVE + 1.5, 0.1, 1.2)).toFixed(0)}px rgba(74,222,128,0.55)` });

    // кнопката → опашка → инсталиране → staged
    const press = t >= TAP - 0.05 && t < TAP + 0.14 ? 0.95 : 1;
    css(btn, { opacity: 1 - p(t, TAP + 0.1, 0.15), transform: `scale(${press})`, boxShadow: t > 2.3 && t < TAP + 0.2 ? `0 0 ${(34 + 18 * Math.sin(t * 14)).toFixed(0)}px rgba(249,115,22,0.75)` : 'none' });
    css(q, { opacity: p(t, TAP + 0.1, 0.15) * (1 - p(t, INSTALL, 0.15)) });
    css(ins, { opacity: p(t, INSTALL, 0.15) * (1 - p(t, STAGED, 0.15)) });
    css(st, { opacity: p(t, STAGED, 0.15), boxShadow: `0 0 ${(40 * inOut(t, STAGED, STAGED + 1.2, 0.1, 0.8)).toFixed(0)}px rgba(249,115,22,0.6)` });
    tapFx(tap, t, TAP, bp.cx, bp.cy);

    // файловете летят по жицата към конзолата
    css(wire, { opacity: (inOut(t, INSTALL - 0.1, STAGED + 0.3, 0.15, 0.3) * (0.6 + 0.4 * Math.sin(t * 20))).toFixed(3),
                backgroundPositionY: `${((t * 160) % 28).toFixed(1)}px` });
    chips.forEach((el, i) => {
      const u = clamp((t - fly(i)) / 0.55), pth = paths[i];
      const e = E.inOutCubic(u);
      const x = lerp(pth.x0, pth.x1, e) + Math.sin(u * Math.PI) * pth.wob - 110;
      const y = lerp(840, 1130, e);
      css(el, { opacity: u <= 0 || u >= 1 ? 0 : Math.min(1, u * 6, (1 - u) * 5).toFixed(3),
                transform: `translate3d(${x.toFixed(1)}px, ${y.toFixed(1)}px, 0) scale(${lerp(1, 0.6, e).toFixed(3)})` });
    });

    let out = '';
    for (const [s, c, str] of LINES) {
      if (t < s) break;
      if (c === 'type') {
        const n = ensT.count(t);
        out += `<div><span class="p">&gt; </span><span class="c">${esc(ensT.str.slice(0, n))}</span>${t < LIVE ? '<i class="caret" style="width:16px;height:32px;margin-bottom:-6px"></i>' : ''}</div>`;
      } else out += `<div class="${c}" style="opacity:${p(t, s, 0.15).toFixed(3)}">${esc(str)}</div>`;
    }
    html(body, out);
  });
})();

rapidCards('h-burst', CARDS, 7.85, 11.4);
ctaScene({ strike: STRIKE, duration: DURATION });

}

bootFilm(buildFilm);
