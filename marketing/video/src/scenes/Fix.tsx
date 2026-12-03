// 6.6–9.4 s. A red console error, pasted into Fix my script; the mascot hammers
// the broken file whole; the fix comes back as a diff with a green check.
//
// The composer is the chat's own in Fix mode (Composer.tsx): the attach row,
// the error box with its real placeholder, the note field, the mode toggle and
// the send button, which reads plain "Fix" until a resource sets its price.
// The error, the file and the one-line fix are the repo's own test fixture
// (backend/tests/fixtures/fix/qb-broken-shop). The result is the FixCard's
// head, checks strip, file tab and DiffView.
import { clamp, decay, ease, lerp, noise, seg, spring } from '../lib/math';
import { CheckStamp, DirBlur } from '../components/fx';
import { Icon } from '../components/Icon';
import { BadgeGreen, Btn, BtnOutline, ChatComposer, DiffLine, ModeToggle, Scaled, StatusPill } from '../components/ui';
import { stripAt } from '../director';
import { FIX } from '../layout';
import { C, CARD_W, CARD_X, CARD_Y, F, H, K, W } from '../theme';
import { CUE, CUT } from '../timing';

export const ERROR_TEXT = 'SCRIPT ERROR: @qb-broken-shop/server.lua:1: No such export GetCoreObjects in resource qb-core';
const DEL = "local QBCore = exports['qb-core']:GetCoreObjects()";
const ADD = "local QBCore = exports['qb-core']:GetCoreObject()";

const D = CUE.drop;
const X = CUE.hit;

function Anvil() {
  return (
    <g>
      <path d="M-128 0 H96 Q150 4 172 30 Q120 34 92 58 L70 96 H118 V126 H-118 V96 H-70 L-86 52 Q-118 44 -128 0Z" fill="#0a0a10" />
      <path d="M-120 6 H94 Q136 9 156 26 Q112 32 86 54 L62 100 H110 V120 H-110 V100 H-62 L-80 48 Q-112 40 -120 6Z" fill="url(#anvil-steel)" />
      <path d="M-116 9 H96 Q128 12 142 21" stroke="#fff" strokeOpacity={0.3} strokeWidth={5} strokeLinecap="round" fill="none" />
      <rect x={-110} y={100} width={220} height={20} fill="#000" opacity={0.25} />
    </g>
  );
}

/** The broken file: two halves along a crack, until the hammer closes it. */
function BrokenFile({ f }: { f: number }) {
  const t = f - X;
  const mended = t >= 0;
  const gap = mended ? (1 - spring(t, 7, 0.5)) * 1 : 1;
  const shake = mended ? 0 : 1;
  const jx = noise(f * 1.7, 41) * 2.2 * shake;
  const squash = mended ? 0.34 * Math.exp(-t / 2.6) * Math.cos(t * 1.05) : 0;
  const glow = mended ? C.ok : C.accent2;
  const w = 168;
  const h = 196;
  const crack = `M-8 ${-h / 2} L14 -54 L-16 -16 L18 22 L-10 58 L6 ${h / 2}`;
  const body = (
    <>
      <path d={`M${-w / 2 + 16} ${-h / 2} H${w / 2 - 40} L${w / 2} ${-h / 2 + 40} V${h / 2 - 16} Q${w / 2} ${h / 2} ${w / 2 - 16} ${h / 2} H${-w / 2 + 16} Q${-w / 2} ${h / 2} ${-w / 2} ${h / 2 - 16} V${-h / 2 + 16} Q${-w / 2} ${-h / 2} ${-w / 2 + 16} ${-h / 2}Z`} fill={C.surface3} stroke={glow} strokeWidth={4} />
      <path d={`M${w / 2 - 40} ${-h / 2} V${-h / 2 + 40} H${w / 2}`} fill="#2a2a38" stroke={glow} strokeWidth={4} strokeLinejoin="round" />
      {[-34, -10, 14, 38].map((y, i) => (
        <rect key={y} x={-w / 2 + 24} y={y} width={[92, 118, 70, 104][i]} height={9} rx={4.5} fill={mended ? 'rgba(52,211,153,0.5)' : i === 0 ? 'rgba(239,68,68,0.85)' : 'rgba(255,255,255,0.16)'} />
      ))}
      <text x={-w / 2 + 22} y={-56} fontFamily="JetBrains Mono" fontWeight={700} fontSize={22} fill={C.text}>server.lua</text>
    </>
  );
  return (
    <g transform={`translate(${jx} 0) scale(${1 + squash * 0.5} ${1 - squash})`} style={{ transformBox: 'fill-box' }}>
      <ellipse cx={0} cy={0} rx={150} ry={150} fill={glow} opacity={0.16 + 0.1 * Math.sin(f * 0.6) * shake + 0.3 * decay(t, 6) * (mended ? 1 : 0)} filter="url(#file-glow)" />
      <g transform={`translate(0 ${h / 2}) scale(1) translate(0 ${-h / 2})`}>
        <clipPath id="half-l"><path d={`M${-w} ${-h} H-8 L14 -54 L-16 -16 L18 22 L-10 58 L6 ${h} H${-w}Z`} /></clipPath>
        <clipPath id="half-r"><path d={`M${w} ${-h} H-8 L14 -54 L-16 -16 L18 22 L-10 58 L6 ${h} H${w}Z`} /></clipPath>
        <g clipPath="url(#half-l)" transform={`translate(${-10 * gap} ${5 * gap}) rotate(${-4.5 * gap})`}>{body}</g>
        <g clipPath="url(#half-r)" transform={`translate(${10 * gap} ${-3 * gap}) rotate(${4 * gap})`}>{body}</g>
        {gap > 0.05 && <path d={crack} stroke="#ef4444" strokeWidth={5 * gap} fill="none" strokeLinejoin="round" opacity={0.9} />}
      </g>
    </g>
  );
}

export function Fix({ f }: { f: number }) {
  if (f < CUT.fix - 4 || f > CUT.convert + 4) return null;
  const inT = spring(f - (CUT.fix - 3), 14, 0.8);
  const inV = spring(f - (CUT.fix - 3.5), 14, 0.8) - spring(f - (CUT.fix - 2.5), 14, 0.8);
  const outT = ease.i(seg(f, CUT.convert - 4, CUT.convert + 2));

  // The composer leaves upwards once the error is in it.
  const sent = ease.i(seg(f, D + 3, D + 10));
  const sentV = ease.i(seg(f + 0.5, D + 3, D + 10)) - ease.i(seg(f - 0.5, D + 3, D + 10));
  const pasted = f >= D;
  const pasteFlash = decay(f - D, 4) * (pasted ? 1 : 0);

  // The red line: slams in, is carried, becomes the box's text.
  const slam = spring(f - CUE.slam, 11, 0.42);
  const strip = stripAt(f);
  const carry = seg(f, CUE.grab + 3, D);
  const stripVisible = f >= CUE.slam && f < D;
  const glitch = decay(f - CUE.slam, 3) * (f >= CUE.slam ? 1 : 0);

  const pillIn = spring(f - (D + 6), 12, 0.5);
  const pillOut = seg(f, X + 4, X + 9);

  const anvilIn = spring(f - (CUT.fix + 2), 16, 0.55);
  const fileIn = spring(f - (CUT.fix + 7), 14, 0.5);
  const fileOut = ease.io(seg(f, X + 7, X + 15));

  const cardIn = spring(f - (X + 4), 14, 0.8);
  const cardV = spring(f - (X + 3.5), 14, 0.8) - spring(f - (X + 4.5), 14, 0.8);
  const badge = spring(f - CUE.fixed, 9, 0.45);
  const checks = spring(f - (CUE.fixed + 3), 12, 0.55);
  const delIn = seg(f, CUE.diff, CUE.diff + 3);
  const addIn = seg(f, CUE.diff + 3, CUE.diff + 6);
  const sweep = seg(f, CUE.diff + 3, CUE.diff + 12);

  return (
    <div style={{ position: 'absolute', inset: 0, opacity: 1 - outT, transform: `scale(${1 + outT * 0.5})`, transformOrigin: '50% 42%', filter: outT > 0.02 ? `blur(${outT * 14}px)` : undefined }}>
      {/* Fix my script: the composer */}
      {sent < 1 && (
        <DirBlur x={Math.abs(inV) * 1300 * 0.17} y={Math.abs(sentV) * 900 * 0.17}>
          <div style={{ position: 'absolute', inset: 0, transform: `translate(${(1 - inT) * 1300}px, ${-sent * 900}px)`, opacity: 1 - seg(sent, 0.6, 1) }}>
            <Scaled x={CARD_X} y={CARD_Y} w={400}>
              <ChatComposer style={{ borderColor: pasted ? C.accentLine : C.lineStrong }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: 8, margin: '4px 0 6px' }}>
                  <BtnOutline><Icon name="paperclip" /> Attach the resource (.zip)</BtnOutline>
                  <span style={{ fontSize: 13, color: C.subtle }}>or paste its files</span>
                </div>
                <div style={{
                  margin: '4px 0 6px', padding: 8, height: 70, borderRadius: 10, background: C.bg,
                  border: `1px solid ${pasted ? C.accentLine : C.line}`, fontFamily: F.mono, fontSize: 11.5, lineHeight: 1.5,
                  color: pasted ? `rgb(${lerp(229, 252, pasteFlash)},${lerp(231, 165, pasteFlash)},${lerp(235, 165, pasteFlash)})` : C.faint,
                  boxShadow: pasted ? `0 0 ${28 * pasteFlash}px rgba(249,115,22,${0.7 * pasteFlash})` : undefined,
                  overflowWrap: 'anywhere',
                }}>
                  {pasted ? ERROR_TEXT : 'Paste the console error — the red text from your server console or F8 (required)'}
                </div>
                <div style={{ padding: '6px 4px', fontSize: 15.2, lineHeight: 1.5, color: C.faint }}>What did you expect to happen? (optional)</div>
                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8, marginTop: 4 }}>
                  <ModeToggle mode="Fix" />
                  <Btn sm style={{ opacity: 0.45, boxShadow: 'none' }}><Icon name="wrench" /> Fix</Btn>
                </div>
              </ChatComposer>
            </Scaled>
          </div>
        </DirBlur>
      )}

      {/* The red line from the server console */}
      {stripVisible && (
        <div style={{
          position: 'absolute', left: strip[0] - CARD_W / 2, top: strip[1] - 66, width: CARD_W, height: 132,
          transform: `translateX(${glitch * noise(f * 3, 5) * 26}px) scale(${lerp(1.5, 1, slam) * lerp(1, 0.9, carry)}) rotate(${-1.5 * (1 - carry) + carry * 2 * Math.sin(f)}deg)`,
          opacity: clamp(slam * 3) * (1 - seg(carry, 0.8, 1) * 0.6),
          display: 'flex', alignItems: 'center', padding: '0 30px 0 34px', boxSizing: 'border-box', borderRadius: 26,
          background: `rgba(16,8,10,${0.96 * (1 - carry)})`, border: `2.4px solid rgba(239,68,68,${0.6 * (1 - carry)})`,
          borderLeft: `10px solid rgba(239,68,68,${1 - carry})`,
          boxShadow: `0 0 ${70 * (1 - carry)}px rgba(239,68,68,${0.45 + 0.4 * glitch}), 0 30px 60px -30px rgba(0,0,0,0.9)`,
          fontFamily: F.mono, fontWeight: 500, fontSize: 29, lineHeight: 1.36, color: '#f87171',
          textShadow: `${glitch * 8}px 0 rgba(96,165,250,0.8), ${-glitch * 8}px 0 rgba(239,68,68,0.9), 0 0 18px rgba(239,68,68,0.55)`,
          overflowWrap: 'anywhere',
        }}>
          {ERROR_TEXT}
        </div>
      )}

      {/* The chat's status while it works */}
      {pillIn > 0 && pillOut < 1 && (
        <div style={{
          position: 'absolute', left: 0, top: FIX.pill[1] - 60, width: W, display: 'flex', justifyContent: 'center',
          opacity: clamp(pillIn * 2) * (1 - pillOut), transform: `scale(${(0.7 + 0.3 * pillIn) * 3.1}) translateY(${-pillOut * 14}px)`,
        }}>
          <StatusPill label="Finding the problem and fixing it…" pulse={0.5 + 0.5 * Math.sin(f * 0.9)} style={{ fontFamily: F.sans }} />
        </div>
      )}

      {/* The anvil and the file on it */}
      <svg viewBox={`0 0 ${W} ${H}`} width={W} height={H} style={{ position: 'absolute', inset: 0, overflow: 'visible' }}>
        <defs>
          <linearGradient id="anvil-steel" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0" stopColor="#6b7280" />
            <stop offset="0.5" stopColor="#3b3f4c" />
            <stop offset="1" stopColor="#1f2230" />
          </linearGradient>
          <filter id="file-glow" x="-60%" y="-60%" width="220%" height="220%"><feGaussianBlur stdDeviation="30" /></filter>
        </defs>
        <g transform={`translate(${FIX.anvil[0]} ${FIX.anvil[1] + (1 - anvilIn) * 420 + 5 * decay(f - X, 2) * (f >= X ? 1 : 0)})`} opacity={1 - seg(f, CUT.convert - 5, CUT.convert)}>
          <Anvil />
        </g>
        {fileOut < 1 && (
          <g
            transform={`translate(${lerp(FIX.file[0], 300, fileOut)} ${lerp(FIX.file[1] - (1 - fileIn) * 900, 640, fileOut)}) scale(${lerp(1, 0.3, fileOut)}) rotate(${(1 - fileIn) * -20})`}
            opacity={clamp(fileIn * 3) * (1 - seg(fileOut, 0.6, 1))}
          >
            <g transform="translate(0 98)"><g transform="translate(0 -98)"><BrokenFile f={f} /></g></g>
          </g>
        )}
      </svg>

      {/* The fix: the FixCard */}
      {cardIn > 0 && (
        <DirBlur y={Math.abs(cardV) * 760 * 0.17}>
          <div style={{ position: 'absolute', inset: 0, transform: `translateY(${(1 - cardIn) * 760}px)`, opacity: clamp(cardIn * 2.5) }}>
            <Scaled x={CARD_X} y={CARD_Y} w={400}>
              <div style={{ overflow: 'hidden', borderRadius: 16, border: `1px solid ${C.lineStrong}`, background: C.surface, boxShadow: '0 28px 60px -40px rgba(0,0,0,0.95), 0 40px 110px -60px rgba(52,211,153,0.55)' }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: 10, padding: '18px 20px', borderBottom: `1px solid ${C.line}`, background: 'linear-gradient(180deg, rgba(255,255,255,0.03), rgba(255,255,255,0))' }}>
                  <BadgeGreen style={{ opacity: clamp(badge * 3), transform: `scale(${lerp(1.7, 1, badge)})`, transformOrigin: '0 50%' }}>
                    <Icon name="wrench" /> Fixed
                  </BadgeGreen>
                  <span style={{ fontSize: 13.5, color: C.muted, opacity: seg(f, CUE.fixed + 4, CUE.fixed + 8) }}>1 file changed</span>
                </div>
                <div style={{ borderBottom: `1px solid ${C.line}`, fontSize: 13.1, background: 'linear-gradient(180deg, rgba(52,211,153,0.06), rgba(52,211,153,0.015))', opacity: clamp(checks * 2) }}>
                  <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8, padding: '11px 20px' }}>
                    <span style={{ display: 'inline-flex', alignItems: 'center', gap: 7, fontFamily: F.display, fontWeight: 600, fontSize: 14.4, color: '#6ee7b7' }}>
                      <Icon name="shield" /> Automated checks
                    </span>
                    <span style={{
                      display: 'inline-flex', alignItems: 'center', padding: '1px 8px', borderRadius: 9999, fontSize: 11.2, fontWeight: 600,
                      background: 'rgba(16,185,129,0.12)', color: '#6ee7b7', border: '1px solid rgba(16,185,129,0.3)', whiteSpace: 'nowrap',
                      transform: `scale(${0.6 + 0.4 * checks})`,
                    }}>
                      No issues found
                    </span>
                  </div>
                </div>
                <div style={{ display: 'flex', gap: 2, padding: '8px 10px 0', borderBottom: `1px solid ${C.line}`, background: C.codeHead }}>
                  <span style={{
                    display: 'inline-flex', alignItems: 'center', gap: 6, padding: '8px 12px', borderRadius: '8px 8px 0 0',
                    fontFamily: F.mono, fontSize: 11.8, color: '#fdba74', background: C.codeBg, border: `1px solid ${C.line}`, borderBottom: 0,
                  }}>
                    server.lua
                    <span style={{ fontSize: 10.9 }}><span style={{ color: '#34d399' }}>+1</span> <span style={{ color: '#f87171' }}>−1</span></span>
                  </span>
                </div>
                <div style={{ position: 'relative', padding: '10px 0', background: C.codeBg, fontFamily: F.mono, fontSize: 12, lineHeight: 1.55, overflow: 'hidden' }}>
                  <DiffLine kind="hunk">@@ -1 +1 @@</DiffLine>
                  <DiffLine kind="del" style={{ opacity: delIn, transform: `translateX(${(1 - delIn) * -14}px)` }}>-{DEL}</DiffLine>
                  <DiffLine kind="add" style={{ opacity: addIn, transform: `translateX(${(1 - addIn) * -14}px)` }}>+{ADD}</DiffLine>
                  {sweep > 0 && sweep < 1 && (
                    <div style={{ position: 'absolute', top: 0, bottom: 0, left: `${sweep * 130 - 30}%`, width: '26%', background: 'linear-gradient(90deg, transparent, rgba(167,243,208,0.22), transparent)' }} />
                  )}
                </div>
              </div>
            </Scaled>
          </div>
        </DirBlur>
      )}

      <CheckStamp f={f} at={FIX.check} start={CUE.fixed} r={66} />
    </div>
  );
}
