// 0–2.3 s. The viewer's own problem: a server console flooding with script
// errors and a server nobody is on. Neither is an RP Forge screen — they are
// drawn as plain, unbranded stand-ins for the owner's console and server list.
//
// The scene also plays the loop: its entrance starts at local frame -12, over
// the outgoing end card, so the last frame of the video runs into the first.
import { clamp, decay, ease, seg, spring } from '../lib/math';
import { DirBlur } from '../components/fx';
import { C, CARD_W, CARD_X, CARD_Y, F } from '../theme';

type Line = ['e' | 'w' | 'n', string];
const POOL: Line[] = [
  ['e', "SCRIPT ERROR: @my_script/server.lua:42:"],
  ['e', "  attempt to index a nil value (global 'ESX')"],
  ['n', '> handler (@my_script/server.lua:42)'],
  ['w', 'Warning: could not find client script'],
  ['e', 'Failed to load script client.lua.'],
  ['e', "Couldn't start resource my_script."],
  ['e', 'SCRIPT ERROR: @my_script/client.lua:17:'],
  ['e', "  attempt to call a nil value (field 'Notify')"],
  ['n', 'Stopping resource my_script'],
  ['e', 'No such export GetItems in resource inventory'],
  ['e', 'SCRIPT ERROR: @my_script/server.lua:88:'],
  ['e', "  attempt to compare number with nil"],
];
const COLOR = { e: '#f87171', w: C.warn, n: C.subtle };
const ROWS = 10;
const ROW_H = 39;
export const CONSOLE_H = 64 + ROWS * ROW_H + 30;

export function Hook({ lf }: { lf: number }) {
  if (lf < -13 || lf > 71) return null;
  const inT = spring(lf + 13, 12.5, 0.66);
  const inV = spring(lf + 13.5, 12.5, 0.66) - spring(lf + 12.5, 12.5, 0.66);
  const dy = (1 - inT) * 1500;
  const flip = ease.i(seg(lf, 63.5, 70));
  // Lines pour in: a new one every other frame, slower once the point is made.
  const count = 6 + Math.floor(Math.max(0, lf + 12) * 0.5) + Math.floor(Math.max(0, lf - 20) * 0.1);
  const shift = (Math.max(0, lf + 12) * 0.5) % 1;
  const jolt = lf > 0 && Math.floor(lf) % 11 === 3 ? 7 : 0;
  const pulse = 0.5 + 0.5 * Math.sin(lf * 0.5);
  const rowIn = spring(lf + 11, 13, 0.56);

  return (
    <DirBlur y={Math.abs(inV) * 1500 * 0.17}>
      <div style={{ position: 'absolute', inset: 0, transform: `translateY(${dy}px)`, perspective: 1900 }}>
        <div style={{
          position: 'absolute', inset: 0, transformOrigin: `50% ${CARD_Y + 260}px`,
          transform: `rotateY(${-92 * flip}deg) rotateX(${1.6 * Math.sin(lf * 0.05)}deg) scale(${1 + 0.02 * seg(lf, 0, 70)})`,
          opacity: 1 - seg(lf, 68, 70),
        }}>
          {/* The console */}
          <div style={{
            position: 'absolute', left: CARD_X + jolt, top: CARD_Y, width: CARD_W, height: CONSOLE_H, overflow: 'hidden',
            borderRadius: 38, border: '2.4px solid rgba(239,68,68,0.38)', background: '#09090d',
            boxShadow: `0 0 0 2px rgba(255,255,255,0.03), 0 70px 150px -60px rgba(239,68,68,${0.55 + 0.25 * pulse}), 0 40px 90px -40px rgba(0,0,0,0.9)`,
          }}>
            <div style={{
              display: 'flex', alignItems: 'center', gap: 14, height: 64, padding: '0 28px', background: '#101016',
              borderBottom: '2px solid rgba(255,255,255,0.07)', fontFamily: F.mono, fontSize: 24, color: C.subtle,
            }}>
              {[0, 1, 2].map((i) => <span key={i} style={{ width: 16, height: 16, borderRadius: 99, background: 'rgba(255,255,255,0.14)' }} />)}
              <span style={{ marginLeft: 10 }}>server console</span>
              <span style={{ marginLeft: 'auto', color: '#f87171', opacity: 0.55 + 0.45 * pulse }}>● errors</span>
            </div>
            <div style={{ position: 'absolute', left: 28, right: 20, top: 78, height: ROWS * ROW_H, overflow: 'hidden' }}>
              <div style={{ transform: `translateY(${-shift * ROW_H}px)` }}>
                {Array.from({ length: ROWS + 1 }, (_, r) => {
                  const n = count - ROWS + r;
                  const [kind, text] = POOL[((n % POOL.length) + POOL.length) % POOL.length];
                  const fresh = r >= ROWS - 1 ? 1 : 0;
                  return (
                    <div key={n} style={{
                      height: ROW_H, lineHeight: `${ROW_H}px`, fontFamily: F.mono, fontSize: 26, fontWeight: kind === 'e' ? 500 : 400,
                      color: COLOR[kind], whiteSpace: 'pre', opacity: clamp(0.5 + r / ROWS) * (fresh ? 0.55 + 0.45 * shift : 1),
                      textShadow: kind === 'e' ? `0 0 ${16 + 10 * fresh}px rgba(239,68,68,${0.45 + 0.3 * fresh})` : undefined,
                    }}>
                      {text}
                    </div>
                  );
                })}
              </div>
            </div>
            <div style={{ position: 'absolute', inset: 0, background: 'linear-gradient(180deg, transparent 66px, rgba(9,9,13,0.96) 66px, rgba(9,9,13,0) 160px)', pointerEvents: 'none' }} />
            <div style={{ position: 'absolute', inset: 0, background: `rgba(239,68,68,${0.07 * decay(lf % 11, 2)})` }} />
          </div>

          {/* The server, as a server list shows it */}
          <div style={{
            position: 'absolute', left: 124, top: CARD_Y + CONSOLE_H - 52, width: 832, height: 148,
            transform: `translateY(${(1 - rowIn) * 240}px) rotate(${-2 + (1 - rowIn) * 8}deg) translateZ(60px)`,
            display: 'flex', alignItems: 'center', gap: 26, padding: '0 38px', borderRadius: 34,
            background: C.surface2, border: `2.4px solid ${C.lineStrong}`, boxShadow: '0 40px 90px -30px rgba(0,0,0,0.95)',
          }}>
            <span style={{ width: 26, height: 26, borderRadius: 99, background: C.faint, boxShadow: '0 0 0 8px rgba(255,255,255,0.05)' }} />
            <div style={{ fontFamily: F.sans, fontWeight: 600, fontSize: 40, color: C.text }}>Your server</div>
            <svg width={150} height={50} viewBox="0 0 150 50" style={{ marginLeft: 'auto', opacity: 0.5 }}>
              <path d="M0 25 H150" stroke={C.faint} strokeWidth={4} strokeLinecap="round" strokeDasharray="10 9" />
            </svg>
            <div style={{ fontFamily: F.display, fontWeight: 800, fontSize: 58, color: '#f87171', letterSpacing: '-0.02em', whiteSpace: 'nowrap', opacity: 0.75 + 0.25 * pulse }}>
              0 players
            </div>
          </div>
        </div>
      </div>
    </DirBlur>
  );
}
