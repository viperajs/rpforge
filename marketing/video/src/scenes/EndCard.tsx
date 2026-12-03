// 12.2–15 s. The hammer lands and the logo is forged: the mark, the wordmark as
// the navbar sets it ("RP" in ink, "Forge" in the brand gradient), the address
// typed out as the voice starts on it — each part lighting up again when it is
// said — and the four frameworks the site supports.
import { Img, staticFile } from 'remotion';
import { clamp, decay, ease, lerp, noise, seg, spring } from '../lib/math';
import { DirBlur } from '../components/fx';
import { END } from '../layout';
import { C, F, GRADIENT, W } from '../theme';
import { ADDRESS, CUE, CUT } from '../timing';

const E = CUT.end;
const URL = ADDRESS;
const FRAMEWORKS = ['QBCore', 'ESX', 'Qbox', 'Standalone'];

// When each character of the address is spoken, and when it is typed (the cue
// sheet has both: the key clicks in the soundtrack fall on the same frames).
const saidFrames = CUE.urlSaid;
const urlFrames = CUE.urlTyped;
const TYPED = urlFrames[URL.length - 1];
const SAID = saidFrames[URL.length - 1];
// The line under it follows the address.
const FW_FROM = TYPED + 3;

export function EndCard({ f }: { f: number }) {
  if (f < E - 2) return null;
  const hit = spring(f - (E - 0.5), 13, 0.46);
  const outT = ease.i(seg(f, 438, 448));
  const outV = ease.i(seg(f + 0.5, 438, 448)) - ease.i(seg(f - 0.5, 438, 448));
  const glitch = seg(f, 431, 437) * (1 - seg(f, 446, 449));
  const gx = glitch * noise(f * 2.3, 9) * 22;
  const heat = decay(f - E, 9) * (f >= E ? 1 : 0);
  const wordIn = (i: number) => spring(f - (E + 8 + i * 1.4), 12, 0.48);
  const pill = spring(f - (CUE.url - 5), 14, 0.56);
  const shown = urlFrames.filter((at) => f >= at).length;
  const lastAt = shown ? urlFrames[shown - 1] : 0;
  const typingUrl = f < TYPED + 9;
  const urlDone = spring(f - (TYPED + 3), 12, 0.42);
  const urlSaid = decay(f - (SAID + 3), 7) * (f >= SAID + 3 ? 1 : 0);

  return (
    <DirBlur y={Math.abs(outV) * 1500 * 0.17}>
      <div style={{
        position: 'absolute', inset: 0, transform: `translate(${gx}px, ${-outT * 1600}px)`,
        opacity: seg(f, E - 1.5, E + 1),
        filter: glitch > 0.05 ? `drop-shadow(${glitch * 9}px 0 rgba(239,68,68,0.75)) drop-shadow(${-glitch * 9}px 0 rgba(96,165,250,0.5))` : undefined,
      }}>
        {/* Forge light behind the mark */}
        <div style={{
          position: 'absolute', left: END.mark[0] - 520, top: END.mark[1] - 420, width: 1040, height: 840,
          background: `radial-gradient(closest-side, rgba(249,115,22,${0.3 + 0.5 * heat}), rgba(239,68,68,${0.1 + 0.2 * heat}) 45%, transparent 72%)`,
          transform: `scale(${0.8 + 0.3 * hit + 0.03 * Math.sin(f * 0.12)})`,
        }} />
        <Img
          src={staticFile('brand/mark.png')}
          style={{
            position: 'absolute', left: END.mark[0] - 250, top: END.mark[1] - 125.5, width: 500,
            transform: `scale(${lerp(1.7, 1, hit)}, ${lerp(1.3, 1, hit)}) rotate(${(1 - hit) * -7}deg)`,
            filter: `brightness(${1 + 1.6 * heat}) drop-shadow(0 0 ${30 + 60 * heat}px rgba(249,115,22,${0.45 + 0.4 * heat}))`,
          }}
        />

        {/* RP Forge */}
        <div style={{
          position: 'absolute', left: 0, width: W, top: END.word - 95, height: 190, display: 'flex', justifyContent: 'center',
          fontFamily: F.display, fontWeight: 800, fontSize: 156, lineHeight: '190px', letterSpacing: '-0.03em', whiteSpace: 'pre',
        }}>
          {[...'RP Forge'].map((ch, i) => {
            const s = wordIn(i);
            const forge = i >= 3;
            return (
              <span key={i} style={{
                display: 'inline-block', opacity: clamp(s * 2.5), transform: `translateY(${(1 - s) * 90}px) scale(${0.6 + 0.4 * s})`,
                transformOrigin: '50% 100%',
                ...(forge
                  ? { background: GRADIENT, backgroundSize: '520px 100%', backgroundPosition: `${-(i - 3) * 86}px 0`, WebkitBackgroundClip: 'text', backgroundClip: 'text', WebkitTextFillColor: 'transparent', color: 'transparent' }
                  : { color: C.text }),
              }}>
                {ch === ' ' ? ' ' : ch}
              </span>
            );
          })}
        </div>

        {/* rpforge.co */}
        <div style={{ position: 'absolute', left: 0, width: W, top: END.url - 68, display: 'flex', justifyContent: 'center' }}>
          <div style={{
            display: 'flex', alignItems: 'center', height: 136, padding: '0 58px', borderRadius: 99, boxSizing: 'border-box',
            minWidth: lerp(136, 560, pill), opacity: clamp(pill * 3),
            transform: `scale(${(0.6 + 0.4 * pill) * (1 + 0.05 * decay(f - (TYPED + 3), 5) * (f >= TYPED + 3 ? 1 : 0) + 0.045 * urlSaid)})`,
            background: `rgba(249,115,22,${0.1 + 0.08 * urlSaid})`, border: `3px solid ${C.accentLine}`,
            boxShadow: `0 0 ${50 + 40 * urlDone + 50 * urlSaid}px -8px rgba(249,115,22,${0.5 + 0.3 * urlDone}), inset 0 2px 0 rgba(255,255,255,0.08)`,
            fontFamily: F.display, fontWeight: 700, fontSize: 86, letterSpacing: '-0.01em', color: '#fff', whiteSpace: 'pre',
          }}>
            {[...URL].map((ch, i) => {
              const s = spring(f - urlFrames[i], 9, 0.45);
              // Said after it was typed: the character jumps with the voice.
              const said = saidFrames[i] > urlFrames[i] + 2 && f >= saidFrames[i] ? decay(f - saidFrames[i], 5.5) : 0;
              return (
                <span key={i} style={{
                  display: i < shown ? 'inline-block' : 'none',
                  transform: `translateY(${(1 - s) * 26 - said * 13}px) scale(${0.5 + 0.5 * s + 0.1 * said})`,
                  color: i >= 7 ? '#fdba74' : '#fff', textShadow: said > 0.02 ? `0 0 ${said * 34}px rgba(253,186,116,${said * 0.95})` : undefined,
                }}>
                  {ch}
                </span>
              );
            })}
            {typingUrl && (
              <span style={{ display: 'inline-block', width: 6, height: 76, marginLeft: 6, borderRadius: 3, background: C.accent, opacity: f - lastAt < 4 || Math.floor(f / 6) % 2 ? 1 : 0.2 }} />
            )}
          </div>
        </div>

        {/* The frameworks */}
        <div style={{
          position: 'absolute', left: 0, width: W, top: END.frameworks - 30, height: 60, display: 'flex', justifyContent: 'center', alignItems: 'center',
          gap: 18, fontFamily: F.sans, fontWeight: 600, fontSize: 40, color: C.muted, whiteSpace: 'nowrap',
        }}>
          {FRAMEWORKS.map((name, i) => {
            const s = spring(f - (FW_FROM + i * 2.6), 11, 0.5);
            return (
              <span key={name} style={{ display: 'inline-flex', alignItems: 'center', gap: 18, opacity: clamp(s * 2.5), transform: `translateY(${(1 - s) * 30}px)` }}>
                {i > 0 && <span style={{ color: C.faint }}>·</span>}
                {name}
              </span>
            );
          })}
        </div>
      </div>
    </DirBlur>
  );
}
