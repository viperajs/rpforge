// 2.3–6.6 s. One sentence typed into ScriptForge, one tap, and the files of a
// whole resource fly out and settle into the list the chat really shows while
// it writes. The frame is the home page's own replay frame (BuildReplay.tsx):
// its bar, its composer with the "Generate" button (shown without a price, as
// that composer does before a tier is known), the user bubble, the status pill
// and the file rows.
import { clamp, ease, lerp, rand, seg, spring, vlerp, type Vec } from '../lib/math';
import { DirBlur } from '../components/fx';
import { Icon } from '../components/Icon';
import { Btn, FileRow, Frame, FrameBar, FwBadge, Scaled, StatusPill, UserBubble } from '../components/ui';
import { GEN, at } from '../layout';
import { C, CARD_X, CARD_Y, F, K } from '../theme';
import { CUE, CUT } from '../timing';

// One of the example ideas the empty chat offers (lib/emptyState.ts).
export const SENTENCE = 'Bank heist with a hacking minigame';
// What a build with an in-game page is made of.
export const FILES = ['fxmanifest.lua', 'config.lua', 'client.lua', 'server.lua', 'html/index.html', 'html/style.css', 'html/script.js'];

const T = CUE.tap;
const landAt = (i: number) => CUE.lands[i];
const doneAt = (i: number) => CUE.dones[i];
const ORDER = [3, 0, 5, 1, 6, 2, 4];
// Where each file hangs for a moment at the top of the burst (its left edge).
const PEAKS: Vec[] = [[110, 560], [560, 512], [84, 708], [610, 650], [318, 604], [470, 768], [176, 800]];
const slot = (i: number): Vec => at(18, GEN.rowsY + i * GEN.rowPitch + 9.4);

/** Where a file chip is, and how it sits, on its way from the button to its row. */
function chip(i: number, f: number) {
  const t0 = T + 0.5 + ORDER[i] * 1.3;
  const land = landAt(i);
  if (f < t0 || f > land + 0.01) return null;
  const peak = PEAKS[i];
  const out = ease.b(seg(f, t0, t0 + 8));
  const home = ease.io(seg(f, t0 + 8, land));
  const from = vlerp(GEN.button, peak, out);
  const p = vlerp(from, slot(i), home);
  const lift = Math.sin(home * Math.PI) * -60;
  return {
    x: p[0], y: p[1] + lift,
    rot: (rand(i, 6) - 0.5) * 46 * (1 - home) * out,
    scale: lerp(0.25, 1.12, out) * lerp(1, 1 / 1.12, home),
    pill: 1 - seg(home, 0.7, 1),
  };
}

export function Generate({ f }: { f: number }) {
  if (f < CUT.generate - 1 || f > CUT.fix + 4) return null;
  const flipIn = spring(f - (CUT.generate - 0.5), 17, 0.56);
  const outT = ease.i(seg(f, CUT.fix - 5, CUT.fix + 2));
  const outV = ease.i(seg(f + 0.5, CUT.fix - 5, CUT.fix + 2)) - ease.i(seg(f - 0.5, CUT.fix - 5, CUT.fix + 2));
  const grow = spring(f - T, 19, 0.6);
  const height = lerp(GEN.cardTyping, GEN.cardBuilt, grow);

  const typed = Math.round(ease.l(seg(f, CUE.typeFrom, CUE.typeTo)) * SENTENCE.length);
  const typing = f >= CUE.typeFrom && f < CUE.typeTo + 2;
  const caretOn = typing || Math.floor(f / 8) % 2 === 0;
  const press = clamp(1 - Math.abs(f - (T + 1)) / 3.2);
  const composerOut = seg(f, T + 1.5, T + 7);
  const bubbleIn = spring(f - (T + 1), 14, 0.58);
  const pillIn = spring(f - (T + 6), 12, 0.5);
  const allDone = f >= CUE.filesDone;
  const ring = seg(f, T, T + 12);

  return (
    <>
      <DirBlur x={Math.abs(outV) * 1300 * 0.17}>
        <div style={{ position: 'absolute', inset: 0, perspective: 1900, transform: `translateX(${-outT * 1300}px)` }}>
          <div style={{
            position: 'absolute', inset: 0, transformOrigin: `50% ${CARD_Y + 260}px`,
            transform: `rotateY(${92 * (1 - flipIn)}deg) rotateX(${1.1 * Math.sin(f * 0.045)}deg) rotateZ(${0.25 * Math.sin(f * 0.03)}deg) scale(${1 + 0.018 * seg(f, CUT.generate, CUT.fix)})`,
            opacity: seg(f, CUT.generate - 0.5, CUT.generate + 1),
          }}>
            <Scaled x={CARD_X} y={CARD_Y} w={400}>
              <Frame style={{ height }}>
                <FrameBar>
                  <b style={{ fontWeight: 500, color: C.text }}>ScriptForge</b>
                  <FwBadge fw="QBCore" style={{ marginLeft: 'auto', fontFamily: F.sans }} />
                </FrameBar>

                {/* Sent: the sentence, the status, the files as they are written */}
                <div style={{ position: 'absolute', left: 18, right: 18, top: 46 + 18, display: 'flex', flexDirection: 'column' }}>
                  <UserBubble style={{
                    opacity: clamp(bubbleIn * 2), transformOrigin: '100% 100%',
                    transform: `translateY(${(1 - bubbleIn) * 46}px) scale(${0.9 + 0.1 * bubbleIn})`,
                  }}>
                    {SENTENCE}
                  </UserBubble>
                </div>
                <div style={{ position: 'absolute', left: 18, top: 46 + 18 + 41 + 12, opacity: clamp(pillIn * 2), transform: `scale(${0.7 + 0.3 * pillIn})`, transformOrigin: '0 50%' }}>
                  <StatusPill label={allDone ? 'Checking your script…' : 'Generating your script…'} pulse={0.5 + 0.5 * Math.sin(f * 0.42)} />
                </div>
                {FILES.map((name, i) => {
                  const t = f - landAt(i);
                  if (t < 0) return null;
                  const done = f >= doneAt(i);
                  const pop = spring(f - doneAt(i), 9, 0.45);
                  return (
                    <div key={name} style={{ position: 'absolute', left: 18, top: GEN.rowsY + i * GEN.rowPitch }}>
                      <FileRow name={name} state={done ? 'done' : 'writing'} style={{
                        transform: `scale(${1 + 0.1 * Math.exp(-t / 2.2) + (done ? 0.07 * (1 - pop) : 0)})`, transformOrigin: '0 50%',
                      }} />
                    </div>
                  );
                })}

                {/* Typing: the composer */}
                {composerOut < 1 && (
                  <div style={{
                    position: 'absolute', left: 18, right: 18, top: GEN.composerY, opacity: 1 - composerOut,
                    transform: `translateY(${composerOut * 16}px) scale(${1 - composerOut * 0.03})`,
                    display: 'flex', alignItems: 'flex-end', gap: 10, minHeight: 66, padding: '10px 10px 10px 14px',
                    borderRadius: 14, border: `1px solid ${typing || typed ? C.accentLine : C.lineStrong}`, background: C.composer,
                  }}>
                    <p style={{ flex: 1, minWidth: 0, alignSelf: 'center', margin: 0, fontSize: 14, lineHeight: 1.5, color: typed ? C.text : C.faint }}>
                      {typed ? SENTENCE.slice(0, typed) : 'Describe your script or ask for a change…'}
                      <span style={{
                        display: 'inline-block', width: 2, height: '1.05em', marginLeft: 1, verticalAlign: '-0.16em',
                        background: C.accent, opacity: caretOn ? 1 : 0,
                      }} />
                    </p>
                    <Btn sm style={{
                      transform: `scale(${1 - 0.09 * press})`,
                      filter: `brightness(${1 + 0.5 * press})`,
                      boxShadow: `inset 0 1px 0 rgba(255,255,255,0.22), 0 10px 28px -14px rgba(249,115,22,0.9), 0 0 ${26 * press}px rgba(249,115,22,${0.9 * press})`,
                    }}>
                      <Icon name="sparkles" /> Generate
                    </Btn>
                  </div>
                )}
              </Frame>
            </Scaled>
          </div>
        </div>
      </DirBlur>

      {/* The tap */}
      {ring > 0 && ring < 1 && (
        <div style={{
          position: 'absolute', left: GEN.button[0] + 64 - 150, top: GEN.button[1] + 22 - 150, width: 300, height: 300, borderRadius: 999,
          border: `${10 * (1 - ring)}px solid ${C.accent}`, opacity: 1 - ring, transform: `scale(${0.2 + ring * 1.5})`,
        }} />
      )}

      {/* The files, in flight */}
      {FILES.map((name, i) => {
        const trail = [1.8, 1.2, 0.6, 0].map((d) => chip(i, f - d));
        return trail.map((c, g) => c && (
          <div key={`${name}${g}`} style={{
            position: 'absolute', left: c.x, top: c.y, opacity: g === 3 ? 1 : 0.1 + g * 0.09,
            transform: `translate(${-14 * c.pill * K / 2.4}px, -50%) rotate(${c.rot}deg) scale(${c.scale})`, transformOrigin: '0 50%',
          }}>
            <div style={{
              display: 'inline-flex', alignItems: 'center', gap: 8 * K, padding: `${7 * K * c.pill}px ${12 * K * c.pill}px`,
              borderRadius: 99, fontFamily: F.mono, fontSize: 12.5 * K, lineHeight: 1.5, color: C.text, whiteSpace: 'nowrap',
              background: `rgba(28,28,38,${0.96 * c.pill})`, border: `${2.4 * c.pill}px solid rgba(249,115,22,${0.7 * c.pill})`,
              boxShadow: `0 0 ${40 * c.pill}px rgba(249,115,22,${0.5 * c.pill}), 0 20px 40px -18px rgba(0,0,0,${0.9 * c.pill})`,
            }}>
              <Icon name="code" style={{ color: C.accent }} /> {name}
            </div>
          </div>
        ));
      })}
    </>
  );
}
