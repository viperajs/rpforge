/**
 * The heist robot — beanie, bandit mask, screen face — shared by heist-bot.html
 * (15 s) and heist-bot-30.html (30 s).
 *
 *   Robot.mount(parent, skin)  adds the robot (and its picture-in-picture ring) to parent;
 *                              skin 'bricks' builds it from toy bricks (same parts, same motion);
 *                              a frame waits for Robot.ready before it is captured
 *   Robot.render(t, cue)       poses it at time t; cue is the scene's choreography:
 *     keys      [[t, [x, y, scale, rot, clipR], ease?], ...]  x,y = the base point on screen;
 *               clipR < 1300 clips it into a circle (PiP)
 *     arms(t)   → {L, R} arm angles (deg, 0 = hanging down)
 *     eyes(t)   → [left, right] eye shapes (open flat happy dollar lock flame hash star)
 *     look(t)   → [x, y] where the pupils point
 *     tilt      keys for the head tilt (deg)
 *     shake(t)  → extra head rotation (a "no"), optional
 *     blinks, pops (squash), antPops (antenna wobble), antHit (antenna flash), swaps (eye pop),
 *     finger(t) → bool (left hand points), thumbFrom (right thumb up from then on)
 *     mouth, bright, fps — heist-bot-*-data.js: the voice's loudness and brightness per frame
 *
 * Pure function of t, like the scenes: no timers, no Math.random.
 */
(function () {
  const $ = id => document.getElementById(id);
  const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
  const prog = (t, a, b) => clamp((t - a) / (b - a));
  const lerp = (a, b, p) => a + (b - a) * p;
  const easeInOut = p => (p < .5 ? 4 * p * p * p : 1 - Math.pow(-2 * p + 2, 3) / 2);
  const hash = n => { const x = Math.sin(n * 127.1 + 311.7) * 43758.5453; return x - Math.floor(x); };
  const noise = (t, seed) => { const i = Math.floor(t), f = t - i, u = f * f * (3 - 2 * f);
    return lerp(hash(i + seed * 57), hash(i + 1 + seed * 57), u) * 2 - 1; };
  const win = (t, a, b) => t >= a && t < b;
  const impulse = (t, at, decay = 9) => (t >= at ? Math.exp(-(t - at) * decay) : 0);
  function kf(t, keys) {
    if (t <= keys[0][0]) return keys[0][1];
    for (let i = 1; i < keys.length; i++) {
      const [t1, v1, e] = keys[i];
      if (t < t1) {
        const [t0, v0] = keys[i - 1];
        const p = (e || easeInOut)((t - t0) / (t1 - t0));
        return Array.isArray(v0) ? v0.map((a, j) => lerp(a, v1[j], p)) : lerp(v0, v1, p);
      }
    }
    return keys[keys.length - 1][1];
  }

  const CSS = `#botWrap{left:0;top:0;width:760px;height:800px;transform-origin:380px 740px}
#bot{position:absolute;left:0;top:0;overflow:visible}
#pipRing{border-radius:50%;border:5px solid #f97316;box-shadow:0 0 30px rgba(249,115,22,.55),inset 0 0 30px rgba(249,115,22,.25)}
#pipDisc{border-radius:50%;background:radial-gradient(circle at 50% 35%,#24161a 0%,#0c0c12 70%)}`;
  const MARKUP = `  <div class="abs" id="pipDisc"></div>
  <div class="abs" id="botWrap">
    <svg id="bot" width="760" height="800" viewBox="-380 -740 760 800">
      <defs>
        <linearGradient id="gBody" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#2a2a36"/><stop offset="1" stop-color="#121219"/></linearGradient>
        <linearGradient id="gHead" x1="0" y1="0" x2="0.3" y2="1"><stop offset="0" stop-color="#34343f"/><stop offset=".55" stop-color="#1c1c25"/><stop offset="1" stop-color="#121218"/></linearGradient>
        <linearGradient id="gRim" x1="0" y1="0" x2="1" y2="0.4"><stop offset="0" stop-color="#fb923c"/><stop offset=".35" stop-color="#f97316" stop-opacity=".55"/><stop offset=".6" stop-color="#f97316" stop-opacity="0"/></linearGradient>
        <linearGradient id="gBeanie" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#1d1d26"/><stop offset="1" stop-color="#0d0d12"/></linearGradient>
        <radialGradient id="gScreen" cx=".5" cy=".4" r=".75"><stop offset="0" stop-color="#140a08"/><stop offset="1" stop-color="#030306"/></radialGradient>
        <filter id="glow" x="-80%" y="-80%" width="260%" height="260%"><feGaussianBlur stdDeviation="5" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>
        <filter id="soft" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="14"/></filter>
        <pattern id="scan" width="6" height="6" patternUnits="userSpaceOnUse"><rect width="6" height="3" fill="rgba(255,255,255,.035)"/></pattern>
        <clipPath id="screenClip"><rect x="-150" y="-378" width="300" height="168" rx="44"/></clipPath>
        <clipPath id="mouthClip"><rect id="mouthClipR" x="-40" y="-260" width="80" height="20" rx="10"/></clipPath>
      </defs>
      <g id="botRoot">
        <ellipse cx="0" cy="40" rx="230" ry="40" fill="#f97316" opacity=".16" filter="url(#soft)"/>
        <!-- arms behind the torso -->
        <g id="armL" transform="translate(-170,-140)">
          <rect x="-22" y="-10" width="44" height="160" rx="22" fill="url(#gBody)" stroke="rgba(255,255,255,.07)" stroke-width="2"/>
          <rect x="-22" y="58" width="44" height="10" fill="#f97316" opacity=".8"/>
          <g id="handL" transform="translate(0,165)"><circle r="36" fill="#2b2b37" stroke="rgba(255,255,255,.08)" stroke-width="2"/>
            <rect id="fingerL" x="-10" y="10" width="20" height="58" rx="10" fill="#2b2b37" stroke="rgba(255,255,255,.08)" stroke-width="2"/></g>
        </g>
        <g id="armR" transform="translate(170,-140)">
          <rect x="-22" y="-10" width="44" height="160" rx="22" fill="url(#gBody)" stroke="rgba(255,255,255,.07)" stroke-width="2"/>
          <rect x="-22" y="58" width="44" height="10" fill="#f97316" opacity=".8"/>
          <g id="handR" transform="translate(0,165)"><circle r="36" fill="#2b2b37" stroke="rgba(255,255,255,.08)" stroke-width="2"/>
            <g id="thumbR"><rect x="-10" y="-74" width="20" height="56" rx="10" fill="#2b2b37" stroke="rgba(255,255,255,.08)" stroke-width="2"/></g>
            <rect id="fingerR" x="-10" y="10" width="20" height="58" rx="10" fill="#2b2b37" stroke="rgba(255,255,255,.08)" stroke-width="2"/></g>
        </g>
        <!-- torso -->
        <path d="M-180 70L-162 -112Q-152 -178 -92 -182L92 -182Q152 -178 162 -112L180 70Z" fill="url(#gBody)" stroke="rgba(255,255,255,.08)" stroke-width="2"/>
        <path d="M-150 -132Q0 -150 150 -132" stroke="#f97316" stroke-width="4" fill="none" opacity=".7"/>
        <rect x="-78" y="-112" width="156" height="104" rx="24" fill="#0a0a10" stroke="rgba(249,115,22,.35)" stroke-width="2"/>
        <image href="../../../promo/logo/mark.png" x="-56" y="-88" width="112" height="56"/>
        <rect id="chestLed" x="-40" y="16" width="80" height="10" rx="5" fill="#f97316"/>
        <rect x="-42" y="-212" width="84" height="42" rx="12" fill="#101017"/>
        <!-- head -->
        <g id="head">
          <rect x="-200" y="-470" width="400" height="282" rx="92" fill="url(#gHead)"/>
          <rect x="-200" y="-470" width="400" height="282" rx="92" fill="none" stroke="url(#gRim)" stroke-width="6"/>
          <rect x="-226" y="-380" width="36" height="96" rx="15" fill="#191921"/><circle cx="-208" cy="-332" r="7" fill="#fb923c" filter="url(#glow)"/>
          <rect x="190" y="-380" width="36" height="96" rx="15" fill="#191921"/><circle cx="208" cy="-332" r="7" fill="#fb923c" filter="url(#glow)"/>
          <!-- screen face -->
          <rect x="-150" y="-378" width="300" height="168" rx="44" fill="url(#gScreen)" stroke="rgba(251,146,60,.28)" stroke-width="3"/>
          <g clip-path="url(#screenClip)">
            <rect x="-150" y="-378" width="300" height="168" fill="url(#scan)"/>
            <g id="mouth" filter="url(#glow)">
              <rect id="mouthR" x="-40" y="-260" width="80" height="20" rx="10" fill="#fb923c"/>
              <g clip-path="url(#mouthClip)" id="mouthBars"></g>
              <path id="smile" d="M-42 -262Q0 -226 42 -262" stroke="#fb923c" stroke-width="11" fill="none" stroke-linecap="round"/>
            </g>
            <g id="cheeks" opacity=".5"><ellipse cx="-104" cy="-238" rx="16" ry="8" fill="#ef4444" filter="url(#glow)"/><ellipse cx="104" cy="-238" rx="16" ry="8" fill="#ef4444" filter="url(#glow)"/></g>
            <path d="M-130 -372Q-60 -380 -20 -372L-120 -300Z" fill="rgba(255,255,255,.05)"/>
          </g>
          <!-- bandit mask: two eye holes -->
          <g id="mask">
            <g id="tails" transform="translate(196,-330)">
              <path id="tail1" d="M0 0C30 -10 60 -6 96 -22L92 -2C62 8 30 10 0 14Z" fill="#08080b"/>
              <path id="tail2" d="M0 6C26 14 54 26 84 26L80 46C50 44 24 30 0 20Z" fill="#0c0c10"/>
            </g>
            <path fill-rule="evenodd" fill="#08080b" stroke="rgba(255,255,255,.06)" stroke-width="2"
              d="M-208 -338C-188 -370 -58 -372 0 -352C58 -372 188 -370 208 -338C204 -300 150 -278 74 -290C40 -296 -40 -296 -74 -290C-150 -278 -204 -300 -208 -338Z
                 M-104 -320a42 27 0 1 0 84 0a42 27 0 1 0 -84 0Z M20 -320a42 27 0 1 0 84 0a42 27 0 1 0 -84 0Z"/>
            <path d="M-196 -344C-150 -364 -60 -364 -6 -350" stroke="rgba(255,255,255,.12)" stroke-width="3" fill="none"/>
          </g>
          <g id="eyes" filter="url(#glow)"><g id="eyeL" transform="translate(-62,-320)"></g><g id="eyeR" transform="translate(62,-320)"></g></g>
          <!-- beanie -->
          <path d="M-206 -414L-206 -436C-206 -528 -112 -560 0 -560C112 -560 206 -528 206 -436L206 -414Z" fill="url(#gBeanie)"/>
          <g opacity=".5" stroke="rgba(255,255,255,.07)" stroke-width="3" id="ribs"></g>
          <rect x="-214" y="-452" width="428" height="56" rx="22" fill="#17171f" stroke="rgba(255,255,255,.05)" stroke-width="2"/>
          <g id="cuffRibs" stroke="rgba(255,255,255,.06)" stroke-width="4"></g>
          <rect x="116" y="-442" width="56" height="34" rx="8" fill="#f97316"/>
          <text x="144" y="-418" text-anchor="middle" font-family="Outfit" font-weight="900" font-size="22" fill="#0a0a0f">RP</text>
          <!-- antenna through the beanie -->
          <g id="ant" transform="translate(0,-556)">
            <rect x="-6" y="-70" width="12" height="74" rx="6" fill="#3d3d4b"/>
            <circle id="antBall" cy="-80" r="17" fill="#fb923c" filter="url(#glow)"/>
          </g>
        </g>
      </g>
    </svg>
  </div>
  <div class="abs" id="pipRing"></div>`;
  // The same robot built from toy bricks: same part ids, so Robot.render drives it unchanged.
  const BRICK_MARKUP = `  <div class="abs" id="pipDisc"></div>
  <div class="abs" id="botWrap">
    <svg id="bot" width="760" height="800" viewBox="-380 -740 760 800">
      <defs>
        <linearGradient id="gOr" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fdba74"/><stop offset=".12" stop-color="#fb8a3c"/><stop offset=".6" stop-color="#f97316"/><stop offset="1" stop-color="#c2410c"/></linearGradient>
        <linearGradient id="gOrSide" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#fff" stop-opacity=".22"/><stop offset=".08" stop-color="#fff" stop-opacity="0"/><stop offset=".92" stop-color="#000" stop-opacity="0"/><stop offset="1" stop-color="#000" stop-opacity=".25"/></linearGradient>
        <linearGradient id="gGr" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#e5e7eb"/><stop offset=".15" stop-color="#c3c7cf"/><stop offset="1" stop-color="#8b909b"/></linearGradient>
        <linearGradient id="gDk" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#5b5e6b"/><stop offset=".1" stop-color="#454752"/><stop offset=".6" stop-color="#363841"/><stop offset="1" stop-color="#25262d"/></linearGradient>
        <linearGradient id="gBk" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#3a3b44"/><stop offset=".15" stop-color="#22232a"/><stop offset="1" stop-color="#121217"/></linearGradient>
        <linearGradient id="gStud" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#fff" stop-opacity=".35"/><stop offset=".45" stop-color="#fff" stop-opacity=".05"/><stop offset="1" stop-color="#000" stop-opacity=".3"/></linearGradient>
        <radialGradient id="gScreen" cx=".5" cy=".4" r=".75"><stop offset="0" stop-color="#140a08"/><stop offset="1" stop-color="#030306"/></radialGradient>
        <filter id="glow" x="-80%" y="-80%" width="260%" height="260%"><feGaussianBlur stdDeviation="5" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>
        <filter id="soft" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="14"/></filter>
        <pattern id="scan" width="6" height="6" patternUnits="userSpaceOnUse"><rect width="6" height="3" fill="rgba(255,255,255,.035)"/></pattern>
        <clipPath id="screenClip"><rect x="-150" y="-378" width="300" height="168" rx="16"/></clipPath>
        <clipPath id="mouthClip"><rect id="mouthClipR" x="-40" y="-260" width="80" height="20" rx="10"/></clipPath>
      </defs>
      <g id="botRoot">
        <ellipse cx="0" cy="44" rx="240" ry="34" fill="#000" opacity=".45" filter="url(#soft)"/>
        <!-- arms: two 1x1 bricks each, a round brick for a hand -->
        <g id="armL" transform="translate(-170,-140)">
          <rect x="-30" y="-16" width="60" height="86" rx="5" fill="url(#gGr)" stroke="#6b7080" stroke-width="2"/>
          <rect x="-30" y="72" width="60" height="86" rx="5" fill="url(#gGr)" stroke="#6b7080" stroke-width="2"/>
          <rect x="-26" y="-12" width="52" height="5" fill="#fff" opacity=".5"/><rect x="-26" y="76" width="52" height="5" fill="#fff" opacity=".5"/>
          <rect x="-30" y="30" width="60" height="10" fill="#f97316"/>
          <g id="handL" transform="translate(0,165)"><circle r="36" fill="url(#gDk)" stroke="#1f2026" stroke-width="3"/><circle r="22" fill="none" stroke="#5b5e6b" stroke-width="5"/>
            <rect id="fingerL" x="-11" y="12" width="22" height="58" rx="4" fill="url(#gDk)" stroke="#1f2026" stroke-width="2"/></g>
        </g>
        <g id="armR" transform="translate(170,-140)">
          <rect x="-30" y="-16" width="60" height="86" rx="5" fill="url(#gGr)" stroke="#6b7080" stroke-width="2"/>
          <rect x="-30" y="72" width="60" height="86" rx="5" fill="url(#gGr)" stroke="#6b7080" stroke-width="2"/>
          <rect x="-26" y="-12" width="52" height="5" fill="#fff" opacity=".5"/><rect x="-26" y="76" width="52" height="5" fill="#fff" opacity=".5"/>
          <rect x="-30" y="30" width="60" height="10" fill="#f97316"/>
          <g id="handR" transform="translate(0,165)"><circle r="36" fill="url(#gDk)" stroke="#1f2026" stroke-width="3"/><circle r="22" fill="none" stroke="#5b5e6b" stroke-width="5"/>
            <g id="thumbR"><rect x="-11" y="-78" width="22" height="58" rx="4" fill="url(#gDk)" stroke="#1f2026" stroke-width="2"/><rect x="-15" y="-86" width="30" height="12" rx="3" fill="url(#gDk)" stroke="#1f2026" stroke-width="2"/></g>
            <rect id="fingerR" x="-11" y="12" width="22" height="58" rx="4" fill="url(#gDk)" stroke="#1f2026" stroke-width="2"/></g>
        </g>
        <!-- torso: a 2x4 brick, studs on top -->
        <g fill="url(#gOr)" stroke="#9a3412" stroke-width="2">
          <rect x="-164" y="-208" width="52" height="24" rx="4"/><rect x="-72" y="-208" width="52" height="24" rx="4"/>
          <rect x="20" y="-208" width="52" height="24" rx="4"/><rect x="112" y="-208" width="52" height="24" rx="4"/></g>
        <g fill="url(#gStud)"><rect x="-164" y="-208" width="52" height="24" rx="4"/><rect x="-72" y="-208" width="52" height="24" rx="4"/>
          <rect x="20" y="-208" width="52" height="24" rx="4"/><rect x="112" y="-208" width="52" height="24" rx="4"/></g>
        <rect x="-186" y="-190" width="372" height="236" rx="10" fill="url(#gOr)" stroke="#9a3412" stroke-width="3"/>
        <rect x="-186" y="-190" width="372" height="236" rx="10" fill="url(#gOrSide)"/>
        <rect x="-178" y="-184" width="356" height="7" rx="3" fill="#fff" opacity=".45"/>
        <rect x="-84" y="-146" width="168" height="114" rx="8" fill="#15151b" stroke="#7c2d12" stroke-width="3"/>
        <image href="../../../promo/logo/mark.png" x="-56" y="-120" width="112" height="56"/>
        <rect id="chestLed" x="-40" y="-2" width="80" height="12" rx="3" fill="#fde68a"/>
        <rect x="-46" y="-228" width="92" height="44" rx="6" fill="url(#gGr)" stroke="#6b7080" stroke-width="2"/>
        <!-- head: a dark 2x3 brick with a printed screen -->
        <g id="head">
          <rect x="-206" y="-470" width="412" height="284" rx="14" fill="url(#gDk)" stroke="#1f2026" stroke-width="3"/>
          <rect x="-198" y="-462" width="396" height="8" rx="3" fill="#fff" opacity=".22"/>
          <rect x="-206" y="-470" width="412" height="284" rx="14" fill="url(#gOrSide)" opacity=".7"/>
          <rect x="-234" y="-378" width="30" height="92" rx="5" fill="url(#gGr)" stroke="#6b7080" stroke-width="2"/><circle cx="-219" cy="-332" r="7" fill="#fb923c" filter="url(#glow)"/>
          <rect x="204" y="-378" width="30" height="92" rx="5" fill="url(#gGr)" stroke="#6b7080" stroke-width="2"/><circle cx="219" cy="-332" r="7" fill="#fb923c" filter="url(#glow)"/>
          <rect x="-150" y="-378" width="300" height="168" rx="16" fill="url(#gScreen)" stroke="#111216" stroke-width="4"/>
          <g clip-path="url(#screenClip)">
            <rect x="-150" y="-378" width="300" height="168" fill="url(#scan)"/>
            <g id="mouth" filter="url(#glow)">
              <rect id="mouthR" x="-40" y="-260" width="80" height="20" rx="10" fill="#fb923c"/>
              <g clip-path="url(#mouthClip)" id="mouthBars"></g>
              <path id="smile" d="M-42 -262Q0 -226 42 -262" stroke="#fb923c" stroke-width="11" fill="none" stroke-linecap="round"/>
            </g>
            <g id="cheeks" opacity=".5"><ellipse cx="-104" cy="-238" rx="16" ry="8" fill="#ef4444" filter="url(#glow)"/><ellipse cx="104" cy="-238" rx="16" ry="8" fill="#ef4444" filter="url(#glow)"/></g>
            <path d="M-140 -372L-40 -372L-140 -300Z" fill="rgba(255,255,255,.06)"/>
          </g>
          <!-- the bandit mask, printed on -->
          <g id="mask">
            <g id="tails" transform="translate(200,-330)">
              <path id="tail1" d="M0 -2L92 -20L92 0L0 14Z" fill="#0b0b0e" stroke="#2a2b31" stroke-width="2"/>
              <path id="tail2" d="M0 8L80 26L78 46L0 22Z" fill="#111115" stroke="#2a2b31" stroke-width="2"/>
            </g>
            <path fill-rule="evenodd" fill="#0b0b0e" stroke="#2a2b31" stroke-width="2"
              d="M-210 -346L-150 -364L0 -352L150 -364L210 -346L206 -298L74 -290L0 -296L-74 -290L-206 -298Z
                 M-104 -320a42 27 0 1 0 84 0a42 27 0 1 0 -84 0Z M20 -320a42 27 0 1 0 84 0a42 27 0 1 0 -84 0Z"/>
          </g>
          <g id="eyes" filter="url(#glow)"><g id="eyeL" transform="translate(-62,-320)"></g><g id="eyeR" transform="translate(62,-320)"></g></g>
          <!-- cap: a black slope brick with studs; the knit is printed -->
          <g fill="url(#gBk)" stroke="#000" stroke-width="2">
            <rect x="-128" y="-566" width="54" height="24" rx="4"/><rect x="-27" y="-566" width="54" height="24" rx="4"/><rect x="74" y="-566" width="54" height="24" rx="4"/></g>
          <g fill="url(#gStud)"><rect x="-128" y="-566" width="54" height="24" rx="4"/><rect x="-27" y="-566" width="54" height="24" rx="4"/><rect x="74" y="-566" width="54" height="24" rx="4"/></g>
          <path d="M-214 -414L-214 -448L-176 -546L176 -546L214 -448L214 -414Z" fill="url(#gBk)" stroke="#000" stroke-width="3"/>
          <path d="M-170 -538L170 -538" stroke="#fff" stroke-width="4" opacity=".18"/>
          <g opacity=".35" stroke="rgba(255,255,255,.08)" stroke-width="3" id="ribs"></g>
          <rect x="-220" y="-454" width="440" height="52" rx="7" fill="#202128" stroke="#000" stroke-width="2"/>
          <g id="cuffRibs" stroke="rgba(255,255,255,.07)" stroke-width="4"></g>
          <rect x="112" y="-444" width="62" height="34" rx="5" fill="#f97316" stroke="#9a3412" stroke-width="2"/>
          <text x="143" y="-420" text-anchor="middle" font-family="Outfit" font-weight="900" font-size="22" fill="#0a0a0f">RP</text>
          <!-- antenna on the middle stud -->
          <g id="ant" transform="translate(0,-556)">
            <rect x="-18" y="-16" width="36" height="12" rx="3" fill="url(#gGr)" stroke="#6b7080" stroke-width="2"/>
            <rect x="-5" y="-72" width="10" height="60" rx="3" fill="#4b4d58"/>
            <circle id="antBall" cy="-80" r="17" fill="#fb923c" filter="url(#glow)"/>
          </g>
        </g>
      </g>
    </svg>
  </div>
  <div class="abs" id="pipRing"></div>`;

  const EYES = {
  open:   '<rect x="-14" y="-21" width="28" height="42" rx="14" fill="#fb923c"/><rect x="-6" y="-14" width="9" height="12" rx="4" fill="#ffedd5"/>',
  flat:   '<rect x="-20" y="-3" width="40" height="13" rx="6.5" fill="#fb923c"/>',
  happy:  '<path d="M-20 8Q0 -20 20 8" stroke="#fb923c" stroke-width="10" fill="none" stroke-linecap="round"/>',
  dollar: '<text y="18" text-anchor="middle" font-family="Outfit" font-weight="900" font-size="54" fill="#a3e635">$</text>',
  lock:   '<rect x="-15" y="-4" width="30" height="24" rx="5" fill="#fb923c"/><path d="M-9 -4V-12A9 9 0 0 1 9 -12V-4" stroke="#fb923c" stroke-width="6" fill="none"/>',
  flame:  '<path d="M0 -24C11 -11 18 -4 16 7C14 17 6 22 0 22C-6 22 -14 17 -16 7C-18 -4 -7 -8 0 -24Z" fill="#fb923c"/><path d="M0 -2C5 4 7 8 6 12C5 16 2 18 0 18C-2 18 -5 16 -6 12C-7 8 -4 5 0 -2Z" fill="#fef3c7"/>',
  hash:   '<text y="17" text-anchor="middle" font-family="Outfit" font-weight="900" font-size="50" fill="#fb923c">#</text>',
  star:   '<path d="M0 -24L6 -7L24 -7L10 4L15 22L0 11L-15 22L-10 4L-24 -7L-6 -7Z" fill="#fb923c"/>',
};
  let mbars = [];
  function setEye(el, mode) { if (el._m !== mode) { el._m = mode; el.innerHTML = `<g class="eg">${EYES[mode]}</g>`; } return el.firstChild; }

  function mount(parent, skin) {
    const st = document.createElement('style'); st.textContent = CSS; document.head.appendChild(st);
    parent.insertAdjacentHTML('beforeend', skin === 'bricks' ? BRICK_MARKUP : MARKUP);
    $('ribs').innerHTML = Array.from({ length: 21 }, (_, i) => { const x = -190 + i * 19; return `<path d="M${x} -440 Q${x * .92} -500 ${x * .55} -548"/>`; }).join('');
    $('cuffRibs').innerHTML = Array.from({ length: 22 }, (_, i) => { const x = -200 + i * 19; return `<line x1="${x}" y1="-446" x2="${x}" y2="-402"/>`; }).join('');
    $('mouthBars').innerHTML = Array.from({ length: 9 }, (_, i) => `<rect class="mb" x="${-52 + i * 12}" width="7" rx="3" fill="#0a0507"/>`).join('');
    mbars = [...document.querySelectorAll('.mb')];
    // The chest logo is an SVG <image> added by script, so the page's load event
    // doesn't wait for it; a frame must not be captured before it has decoded.
    const im = new Image();
    im.src = document.querySelector('#bot image').getAttribute('href');
    window.Robot.ready = im.decode().catch(() => {});
  }

  function render(t, c) {
    const fi = Math.max(0, Math.min(c.mouth.length - 1, Math.round(t * c.fps)));
    const talk = c.mouth[fi], br8 = c.bright[fi];
    const [bx, by, bs, br, clipR] = kf(t, c.keys);
    const bob = Math.sin(t * 2.2) * 7 - talk * 6;
    // squash on landing / pops
    let sq = 0; for (const p of c.pops) sq += impulse(t, p, 7) * Math.sin((t - p) * 26) * .06;
    const wrap = $('botWrap');
    wrap.style.transform = `translate(${bx - 380}px,${by - 740 + bob}px) rotate(${br}deg) scale(${bs * (1 - sq)},${bs * (1 + sq)})`;
    wrap.style.clipPath = clipR < 1300 ? `circle(${clipR}px at 380px ${740 - 330}px)` : 'none';
    // PiP ring + disc follow the clip circle on screen
    const pip = 1 - prog(clipR, 300, 520);
    const cx = bx, cy = by + bob - 330 * bs, rr = clipR * bs;
    for (const id of ['pipRing', 'pipDisc']) {
      const el = $(id); el.style.display = pip > 0.01 ? '' : 'none';
      if (pip > 0.01) Object.assign(el.style, { opacity: pip, left: cx - rr - 5 + 'px', top: cy - rr - 5 + 'px', width: 2 * rr + 10 + 'px', height: 2 * rr + 10 + 'px' });
    }
    // head: tilt with speech + scripted beats
    const shake = c.shake ? c.shake(t) : 0;
    const tilt = kf(t, c.tilt);
    const nod = noise(t * 5, 3) * 4 * talk;
    $('head').setAttribute('transform', `translate(0,${talk * -5 + Math.sin(t * 2.2 + .6) * 3}) rotate(${tilt + shake + nod} 0 -200)`);
    // antenna lags behind the head
    let wob = 0; for (const p of c.antPops) wob += impulse(t, p, 3);
    const antR = -(tilt + shake) * .9 + Math.sin(t * 11) * 6 * wob + noise(t * 3, 9) * 4;
    $('ant').setAttribute('transform', `translate(0,-556) rotate(${antR})`);
    $('antBall').setAttribute('r', 15 + 5 * talk + 6 * impulse(t, c.antHit, 4));
    // mask tails flutter
    $('tails').setAttribute('transform', `translate(196,-330) rotate(${Math.sin(t * 7) * 8 + noise(t * 4, 2) * 6})`);
    // mouth: height from loudness, width from brightness (ee vs oo)
    const [ml, mr] = c.eyes(t);
    const mh = 8 + talk * 46, mw = 66 + br8 * 46 - talk * 8;
    const smile = ['happy', 'star', 'dollar'].includes(ml) && talk < .08;
    for (const id of ['mouthR', 'mouthClipR']) {
      const r = $(id);
      r.setAttribute('x', -mw / 2); r.setAttribute('width', mw);
      r.setAttribute('y', -252 - mh / 2); r.setAttribute('height', mh); r.setAttribute('rx', Math.min(mh / 2, 18));
    }
    $('mouthR').style.display = smile ? 'none' : ''; $('mouthBars').style.display = smile ? 'none' : ''; $('smile').style.display = smile ? '' : 'none';
    mbars.forEach((b, i) => {
      const h = talk > .05 ? (6 + Math.abs(noise(t * 18 + i * 1.7, i)) * mh * .9) : 0;
      b.setAttribute('y', -252 - h / 2); b.setAttribute('height', h);
    });
    $('cheeks').setAttribute('opacity', .25 + .5 * (['happy', 'star'].includes(mr) ? 1 : 0));
    // eyes
    let bl = 1; for (const b of c.blinks) { const p = prog(t, b, b + .14); if (p > 0 && p < 1) bl = Math.min(bl, Math.abs(1 - 2 * p) * .9 + .1); }
    const [lx, ly] = c.look(t);
    const swap = Math.max(...c.swaps.map(s => impulse(t, s, 14)));
    [[$('eyeL'), ml], [$('eyeR'), mr]].forEach(([el, mode]) => {
      const g = setEye(el, mode);
      const isShape = mode === 'open';
      g.setAttribute('transform', `translate(${lx},${ly}) scale(${(1 + swap * .35)},${(isShape ? bl : 1) * (1 + swap * .35)})`);
    });
    $('chestLed').setAttribute('opacity', .5 + .5 * talk);
    // arms
    const { L, R } = c.arms(t);
    $('armL').setAttribute('transform', `translate(-170,-140) rotate(${L})`);
    $('armR').setAttribute('transform', `translate(170,-140) rotate(${R})`);
    // left hand points (finger out) while presenting; right hand shows the thumb only for the thumbs-up
    $('fingerL').style.display = c.finger(t) ? '' : 'none';
    $('fingerR').style.display = 'none';
    $('thumbR').style.display = t >= c.thumbFrom ? '' : 'none';
    // keep the thumb pointing up on screen whatever the arm's angle
    $('handR').setAttribute('transform', `translate(0,165) rotate(${-R - br})`);
  }

  window.Robot = { mount, render, kf, impulse, win };
})();
