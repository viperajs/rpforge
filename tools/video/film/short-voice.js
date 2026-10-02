/* Озвученият клип (1080x1920, 31 s) — глас Arthur (Higgsfield Seed Audio).
 *
 *   0.0  глас: "Stop writing FiveM scripts by hand." — всяка дума удря, когато се изрича
 *   2.9  музика: "Type one sentence." → безплатен план
 *   7.9  музика: "Get every file." → 8 файла
 *  13.2  глас: "It's checked before you pay. If a build comes back broken, it costs nothing."
 *  18.3  глас: "Want a change? Just ask. Then push it straight to your server."
 *  23.6  глас: "RP Forge. Build your FiveM server with AI at rpforge.co."
 *
 * Гласът: promo/voice/how-it-works/ (raw/ е суровият запис). Времената на
 * думите НЕ са на око — извадени са с faster-whisper от самите файлове, затова
 * надписите светват точно с гласа. Ако смениш запис, извади ги наново.
 *
 * Средата (стъпки 1–2) е само на музика: два реда от гласа не можаха да се
 * генерират (дневен лимит на акаунта). Когато ги има, сложи ги във FILM.voice
 * при 3.0 и 8.0 и нищо друго не трябва да се пипа.
 */
'use strict';

const DURATION = 31;
FILM.duration = DURATION;
FILM.out = 'promo/shorts/rpforge-voice-31s.mp4';
FILM.music = { start: 0, drumsFrom: 3, drumsTo: 23.2, full: [[3, 13]], light: [[13, 23.2]], gaps: [[23.2, 23.6]],
               arpFrom: 3, fills: false };

const VO = { hook: 0.05, check: 13.2, change: 18.3, cta: 23.6 };
const DIR_VO = 'promo/voice/how-it-works/';
FILM.voice = [
  { src: DIR_VO + '1-hook.wav', at: VO.hook },
  { src: DIR_VO + '4-checked.wav', at: VO.check },
  { src: DIR_VO + '5-change.wav', at: VO.change },
  { src: DIR_VO + '6-cta.wav', at: VO.cta },
];
// думите и кога започват спрямо началото на своя запис (faster-whisper, small.en)
const wt = (at, list) => list.map(([w, o]) => [w, +(at + o).toFixed(3)]);
const SAY = {
  hook: wt(VO.hook, [['Stop', 0], ['writing', 0.34], ['FiveM', 0.74], ['scripts', 1.44], ['by', 1.76], ['hand.', 2.14]]),
  pay: wt(VO.check, [["It's", 0], ['checked', 0.30], ['before', 0.58], ['you', 0.96], ['pay.', 1.14]]),
  broken: wt(VO.check, [['If', 1.68], ['a', 1.76], ['build', 1.90], ['comes', 2.14], ['back', 2.40], ['broken,', 2.70], ['it', 3.58], ['costs', 3.82], ['nothing.', 4.10]]),
  ask: wt(VO.change, [['Want', 0], ['a', 0.22], ['change?', 0.38], ['Just', 1.42], ['ask.', 1.60]]),
  push: wt(VO.change, [['Then', 2.46], ['push', 2.68], ['it', 2.92], ['straight', 3.12], ['to', 3.36], ['your', 3.58], ['server.', 3.74]]),
  build: wt(VO.cta, [['Build', 1.56], ['your', 1.60], ['FiveM', 1.88], ['server', 2.46], ['with', 2.88], ['AI.', 3.36]]),
  url: +(VO.cta + 4.42).toFixed(3),
};
const at = (list, word) => list.find(([w]) => w.startsWith(word))[1];

function buildFilm() {

const HOOK = [-0.06, at(SAY.hook, 'writing'), at(SAY.hook, 'FiveM'), at(SAY.hook, 'scripts'), at(SAY.hook, 'by')];
const SLASH = at(SAY.hook, 'hand') + 0.08;
const STAMP = at(SAY.pay, 'checked'), BROKEN = at(SAY.broken, 'broken'), NOTHING = at(SAY.broken, 'costs');
const BUBBLE = at(SAY.ask, 'change'), UPDATED = at(SAY.ask, 'ask'), PUSH = at(SAY.push, 'push'), LIVE = at(SAY.push, 'server');
const STRIKE = VO.cta;

shortBase({
  strikes: [
    ...HOOK.map((a, i) => [Math.max(0, a), 0.2 + i * 0.05, 0.12]),
    [3.0, 0.3, 0.12], [STAMP, 0.4, 0.22], [LIVE, 0.3, 0.2], [STRIKE, 0.85, 1],
  ],
  duration: DURATION,
});

// ── 0.0 · кука: думите удрят с гласа ────────────────────────────────────
(function hook() {
  const S = $('#v-hook'), lines = $$('#v-hook .hk-line'), slash = $('#v-slash'), box = $('#v-hook .hook');
  HOOK.forEach(a => cue(Math.max(0, a), 'hit'));
  cue(2.2, 'riser', { d: 0.75 });
  cue(SLASH, 'whoosh', { d: 0.2, v: 0.7 });
  scene('v-hook', 0, 2.95, t => {
    sceneFade(S, t, -1, 2.95, { fin: 0.01, fout: 0.3, zout: 0.25, blur: 16 });
    css(box, { transform: `scale(${(1 + p(t, 0, 2.8, E.linear) * 0.05).toFixed(4)})` });
    lines.forEach((el, i) => {
      const k = p(t, HOOK[i], 0.14, E.outExpo);
      const dim = i === 4 ? 1 - p(t, SLASH + 0.1, 0.2) * 0.45 : 1;
      css(el, { opacity: (clamp(k * 3) * dim).toFixed(3), transform: `scale(${lerp(1.6, 1, k).toFixed(4)})`,
                filter: k >= 1 ? 'none' : `blur(${((1 - k) * 16).toFixed(2)}px)` });
    });
    css(slash, { transform: `scaleX(${p(t, SLASH, 0.12, E.outCubic).toFixed(4)}) rotate(-4deg)` });
  });
})();

// ── 2.9 · едно изречение (музика) ───────────────────────────────────────
(function typeIt() {
  const S = $('#v-type'), cap = $('#v-type .cap'), comp = $('#vt-comp'), input = $('#vt-input'), send = $('#vt-send');
  const tap = $('#vt-tap'), plan = $('#vt-plan');
  const PROMPT = 'Drug lab with 3 stations and police alerts';
  html(input, esc(PROMPT));
  const sp = rel(send);
  const typer = Typer(PROMPT, 3.5, 28, 5);
  const SEND = typer.end + 0.25;
  cue(SEND, 'click'); cue(SEND + 0.3, 'success', { v: 0.6 });
  scene('v-type', 2.85, 8.0, t => {
    sceneFade(S, t, 2.85, 8.0, { fin: 0.2, fout: 0.3, zin: 0.1, zout: 0.1 });
    Array.from(cap.children).forEach((el, i) => rise(el, p(t, 2.95 + i * 0.1, 0.5, E.outQuint), { y: 40, blur: 10 }));
    const ck = p(t, 3.1, 0.55, E.outBackSoft);
    css(comp, { opacity: clamp(ck * 1.5), transform: `translate3d(0, ${((1 - ck) * 90).toFixed(1)}px, 0) scale(${lerp(0.9, 1, ck).toFixed(4)})` });
    const n = typer.count(t);
    const caret = t < SEND ? (n < PROMPT.length || Math.floor(t * 4) % 2 === 0 ? '<i class="caret"></i>' : '<i class="caret" style="opacity:0"></i>') : '';
    html(input, t < typer.start ? '<span class="ph">Describe your script…</span>' + caret : esc(PROMPT.slice(0, n)) + caret);
    css(send, { transform: `scale(${t >= SEND - 0.05 && t < SEND + 0.14 ? 0.92 : 1})` });
    tapFx(tap, t, SEND, sp.cx, sp.cy);
    const pk = p(t, SEND + 0.25, 0.5, E.outBack);
    css(plan, { opacity: clamp(pk * 1.5), transform: `translate3d(0, ${((1 - pk) * 40).toFixed(1)}px, 0) scale(${lerp(0.8, 1, pk).toFixed(4)})` });
  });
})();

// ── 7.9 · всеки файл (музика) ───────────────────────────────────────────
(function build() {
  const S = $('#v-build'), cap = $('#v-build .cap'), card = $('#vb-card'), rowsEl = $('#vb-rows'), count = $('#vb-count');
  const FILES = [['fxmanifest.lua', 16], ['config.lua', 18], ['client.lua', 22], ['server.lua', 45],
                 ['html/index.html', 13], ['html/style.css', 5], ['html/app.js', 5], ['README.md', 9]];
  rowsEl.innerHTML = FILES.map(([n, l]) => `<div class="frow"><svg width="34" height="34" viewBox="0 0 24 24" fill="none" stroke="#fb923c" stroke-width="2"><path d="M14 2H6a2 2 0 00-2 2v16a2 2 0 002 2h12a2 2 0 002-2V8z"/><path d="M14 2v6h6"/></svg><span>${n}</span><span class="ln">${l}</span><span class="ok">✓</span></div>`).join('');
  const rows = $$('.frow', rowsEl);
  const R0 = 8.45, STEP = 0.3;
  rows.forEach((_, i) => cue(R0 + i * STEP + 0.1, 'check'));
  scene('v-build', 7.85, 13.15, t => {
    sceneFade(S, t, 7.85, 13.15, { fin: 0.25, fout: 0.3, zin: 0.08, zout: 0.1 });
    Array.from(cap.children).forEach((el, i) => rise(el, p(t, 7.95 + i * 0.1, 0.5, E.outQuint), { y: 40, blur: 10 }));
    const ck = p(t, 8.1, 0.6, E.outQuint);
    css(card, { opacity: ck, transform: `translate3d(0, ${((1 - ck) * 100).toFixed(1)}px, 0) scale(${lerp(0.94, 1, ck).toFixed(4)})`,
                boxShadow: `0 60px 140px -30px rgba(0,0,0,0.95), 0 0 ${(80 * inOut(t, 11.0, 13.0, 0.3, 1)).toFixed(0)}px rgba(74,222,128,0.35)` });
    let n = 0;
    rows.forEach((el, i) => {
      const a = R0 + i * STEP, k = p(t, a, 0.28, E.outQuint);
      if (t >= a) n++;
      css(el, { opacity: k, transform: `translate3d(${((1 - k) * 80).toFixed(1)}px, 0, 0)`, background: t >= a && t < a + 0.3 ? `rgba(249,115,22,${(0.18 * (1 - (t - a) / 0.3)).toFixed(3)})` : 'transparent' });
      const ok = el.lastChild, c = p(t, a + 0.1, 0.3, E.outBack);
      css(ok, { opacity: clamp(c * 2), transform: `scale(${c.toFixed(4)})` });
    });
    text(count, `${n} / 8`);
  });
})();

// ── 13.2 · проверено преди плащане (глас) ───────────────────────────────
(function check() {
  const S = $('#v-check'), good = $('#vc-good'), stamp = $('#vc-stamp'), bad = $('#vc-bad'), zero = $('#vc-zero');
  const kar = Karaoke($('#vc-kar'), [
    { from: 13.1, to: at(SAY.broken, 'If') - 0.1, words: SAY.pay },
    { from: at(SAY.broken, 'If') - 0.1, to: 18.25, words: SAY.broken },
  ]);
  cue(STAMP, 'stamp'); cue(BROKEN, 'pop', { v: 0.6 }); cue(NOTHING, 'coin');
  burst(STAMP + 0.02, 540, rel(stamp).cy, 80, { seed: 61, power: 0.55, up: 0.6 });
  scene('v-check', 13.0, 18.25, t => {
    sceneFade(S, t, 13.0, 18.25, { fin: 0.2, fout: 0.3, zin: 0.06, zout: 0.1 });
    kar(t);
    const gk = p(t, 13.15, 0.5, E.outBackSoft);
    css(good, { opacity: clamp(gk * 1.5), transform: `translate3d(0, ${((1 - gk) * 60).toFixed(1)}px, 0) scale(${lerp(0.92, 1, gk).toFixed(4)})` });
    const s = p(t, STAMP, 0.4, E.outExpo);
    css(stamp, { opacity: t < STAMP ? 0 : clamp(s * 2), transform: `translate(-50%, -50%) scale(${lerp(2.4, 1, s).toFixed(4)}) rotate(${lerp(-14, -6, s).toFixed(2)}deg)` });
    const bk = p(t, BROKEN, 0.35, E.outBack);
    const [gx] = glitch(bad.firstChild, t, t >= BROKEN && t < BROKEN + 0.4 ? 1 - (t - BROKEN) / 0.4 : 0);
    css(bad, { opacity: clamp(bk * 1.5), transform: `translate3d(${gx.toFixed(1)}px, ${((1 - bk) * 50).toFixed(1)}px, 0) scale(${lerp(0.9, 1, clamp(bk)).toFixed(4)})` });
    const zk = p(t, NOTHING, 0.35, E.outBack);
    css(zero, { opacity: clamp(zk * 1.5), transform: `scale(${lerp(0.6, 1, zk).toFixed(4)})` });
  });
})();

// ── 18.3 · промяна → деплой (глас) ──────────────────────────────────────
(function change() {
  const S = $('#v-change'), bub = $('#vd-bub'), tag = $('#vd-tag'), term = $('#vd-term'), body = $('#vd-body');
  const kar = Karaoke($('#vd-kar'), [
    { from: 18.2, to: at(SAY.push, 'Then') - 0.1, words: SAY.ask },
    { from: at(SAY.push, 'Then') - 0.1, to: 23.4, words: SAY.push },
  ]);
  const ensT = Typer('ensure drug-lab', PUSH + 0.55, 30, 9);
  const LINES = [
    [PUSH + 0.1, '', '[rpforge_deploy] deployment 12: wrote 8 file(s)'],
    [PUSH + 0.3, 'm', '# one manual step: move it into resources/'],
    [ensT.start - 0.01, 'type', ''],
    [LIVE, 'g', 'Started resource drug-lab'],
  ];
  cue(BUBBLE, 'pop'); cue(UPDATED, 'success', { v: 0.5 }); cue(PUSH, 'whoosh', { d: 0.25, v: 0.6 }); cue(LIVE, 'success');
  burst(LIVE + 0.02, 540, rel(term).y + 300, 70, { seed: 71, power: 0.55, up: 0.7 });
  scene('v-change', 18.15, 23.4, t => {
    sceneFade(S, t, 18.15, 23.4, { fin: 0.2, fout: 0.3, zin: 0.06, zout: 0.1 });
    kar(t);
    const bk = p(t, BUBBLE, 0.4, E.outBackSoft);
    css(bub, { opacity: clamp(bk * 1.5), transform: `translate3d(0, ${((1 - bk) * 30).toFixed(1)}px, 0) scale(${lerp(0.85, 1, bk).toFixed(4)})` });
    const tk = p(t, UPDATED, 0.35, E.outBack);
    css(tag, { opacity: clamp(tk * 1.5), transform: `scale(${lerp(0.7, 1, tk).toFixed(4)})` });
    const mk = p(t, PUSH - 0.05, 0.4, E.outBackSoft);
    css(term, { opacity: clamp(mk * 1.5), transform: `translate3d(0, ${((1 - mk) * 120).toFixed(1)}px, 0)`,
                boxShadow: `0 60px 140px -30px rgba(0,0,0,0.95), 0 0 ${(90 * inOut(t, LIVE, LIVE + 1.4, 0.1, 1)).toFixed(0)}px rgba(74,222,128,0.5)` });
    let out = '';
    for (const [s, c, str] of LINES) {
      if (t < s) break;
      if (c === 'type') {
        const n = ensT.count(t);
        out += `<div><span class="p">&gt; </span><span class="c">${esc(ensT.str.slice(0, n))}</span></div>`;
      } else out += `<div class="${c}" style="opacity:${p(t, s, 0.12).toFixed(3)}${c === 'm' ? ';color:#fcd34d' : ''}">${esc(str)}</div>`;
    }
    html(body, out);
  });
})();

// ── 23.6 · RP Forge (глас) ──────────────────────────────────────────────
(function cta() {
  const S = $('#v-cta'), mark = $('#vf-mark'), word = $('#vf-word'), url = $('#vf-url');
  const kar = Karaoke($('#vf-kar'), [{ from: at(SAY.build, 'Build') - 0.15, to: DURATION + 1, words: SAY.build }]);
  cue(STRIKE - 0.6, 'riser', { d: 0.6 });
  cue(STRIKE, 'impact');
  cue(SAY.url, 'pop');
  burst(STRIKE, 540, rel(mark).cy, 240, { seed: 7, power: 1.0 });
  scene('v-cta', 23.3, DURATION, t => {
    sceneFade(S, t, 23.3, DURATION + 1, { fin: 0.01 });
    const k = p(t, STRIKE, 0.5, E.outExpo), cool = p(t, STRIKE, 1.5, E.outCubic);
    css(mark, {
      opacity: t < STRIKE ? 0 : 1,
      transform: `translate3d(0, ${(Math.sin((t - STRIKE) * 1.6) * 5).toFixed(2)}px, 0) scale(${lerp(1.35, 1, k).toFixed(4)})`,
      filter: `brightness(${lerp(3.4, 1, cool).toFixed(3)}) saturate(${lerp(0.35, 1, cool).toFixed(3)}) drop-shadow(0 0 ${lerp(80, 30, cool).toFixed(1)}px rgba(249,115,22,${lerp(0.95, 0.5, cool).toFixed(3)}))`,
    });
    rise(word, p(t, STRIKE + 0.2, 0.5, E.outQuint), { y: 60, blur: 10 });
    kar(t);
    const u = p(t, SAY.url, 0.5, E.outBack), pulse = 0.5 + 0.5 * Math.sin((t - SAY.url) * 5);
    css(url, { opacity: clamp(u * 1.5), transform: `translateX(-50%) scale(${lerp(0.7, 1, u).toFixed(4)})` });
    css(url.firstChild, { boxShadow: `0 16px 70px rgba(249,115,22,${(0.35 + pulse * 0.35).toFixed(3)}), 0 0 0 ${(pulse * 12).toFixed(1)}px rgba(249,115,22,${(0.14 * (1 - pulse)).toFixed(3)})` });
  });
})();

}

bootFilm(buildFilm);
