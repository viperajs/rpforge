/**
 * Shot 6 — the proof (14–16 s). "MADE WITH RPFORGE." over six in-game
 * screenshots of a HUD made with RP Forge for an ESX server — the same crops
 * the site shows under "Made with RP Forge" (public/whywait/hud, copied from
 * frontend-react/public/showcase). They fly into a grid one an eighth.
 */
import { AbsoluteFill, Img, staticFile } from 'remotion';
import { bump, clamp, ease, lerp, prog } from '../../kit/motion';
import { Embers } from '../fx/Overlays';
import { backOut, burst, expoOut, RgbTxt, Rise, Slam, Txt } from '../fx/Type';
import { F, HEAT, K, useBox } from '../theme';
import { CUE, CUT } from '../timing';

/** The grid, 760 × 776: file, box, and the direction each tile arrives from. */
const TILES: { file: string; x: number; y: number; w: number; h: number; dx: number; dy: number }[] = [
  { file: 'hud-compass', x: 0, y: 0, w: 760, h: 187, dx: 0, dy: -1 },
  { file: 'hud-speedometer', x: 341, y: 203, w: 419, h: 204, dx: 1, dy: 0 },
  { file: 'hud-notifications', x: 0, y: 203, w: 325, h: 300, dx: -1, dy: 0 },
  { file: 'hud-player-card', x: 0, y: 519, w: 450, h: 256, dx: -1, dy: 1 },
  { file: 'hud-status-bars', x: 466, y: 519, w: 294, h: 256, dx: 1, dy: 1 },
  { file: 'hud-status-hexagon', x: 341, y: 423, w: 419, h: 80, dx: 1, dy: 0 },
];
const GRID = { w: 760, h: 776 };
const tileAt = (k: number) => CUE.tiles + k * 0.25;

export const Proof: React.FC<{ t: number }> = ({ t }) => {
  const { W, portrait, safe } = useBox();
  const col = portrait ? { x: safe.x + 15, w: safe.w - 30, top: 300, align: 'center' } : { x: 290, w: 620, top: 300, align: 'flex-start' };
  const grid = portrait ? { x: 160, y: 648, s: 0.965 } : { x: 928, y: 152, s: 0.9 };
  const origin = portrait ? '50% 50%' : '0% 50%';
  const enter = expoOut(prog(t, CUT.proof, CUT.proof + 0.16));
  const push = 1 + 0.03 * ease(prog(t, CUT.proof, CUT.cta));
  const sweep = prog(t, CUE.riser2 + 0.56, CUE.riser2 + 0.96);
  const gx = grid.x + (GRID.w * grid.s) / 2, gy = grid.y + (GRID.h * grid.s) / 2;
  return (
    <AbsoluteFill style={{ background: K.bg, transform: `translateX(${(1 - enter) * 100}%)`, filter: enter < 0.98 ? `blur(${((1 - enter) * 22).toFixed(1)}px)` : undefined }}>
      <AbsoluteFill style={{ background: `radial-gradient(ellipse 72% 44% at ${gx}px ${gy}px, rgba(239,68,68,0.34) 0%, rgba(249,115,22,0.12) 50%, rgba(7,7,11,0) 100%)` }} />
      <Embers t={t} n={40} seed="proof" speed={1.2} />

      <div style={{ position: 'absolute', left: col.x, width: col.w, top: col.top, display: 'flex', flexDirection: 'column', alignItems: col.align }}>
        <Rise t={t} at={CUT.proof + 0.04} dur={0.2}><Txt text="made with" width={col.w} face={{ size: portrait ? 100 : 84, weight: 700, tracking: 0.08, color: '#ffffff' }} /></Rise>
        <Slam t={t} at={CUT.proof + 0.1} from={1.9} dur={0.16} origin={origin}>
          <RgbTxt text="RPFORGE." width={col.w} split={22 * burst(t, CUT.proof + 0.1, 0.22)} face={{ size: portrait ? 236 : 190, fill: HEAT, glow: '0 0 54px rgba(249,115,22,0.6)' }} />
        </Slam>
        <Rise t={t} at={CUT.proof + 0.3} dur={0.25} style={{ marginTop: portrait ? 10 : 18 }}>
          <div style={{ fontFamily: F.mono, fontWeight: 700, fontSize: portrait ? 30 : 26, letterSpacing: '0.08em', color: K.ice, whiteSpace: 'nowrap' }}>
            ESX HUD <span style={{ color: K.orange }}>//</span> IN-GAME SCREENSHOTS
          </div>
        </Rise>
      </div>

      <div style={{ position: 'absolute', left: grid.x, top: grid.y, width: GRID.w, height: GRID.h, transformOrigin: '50% 50%', transform: `scale(${grid.s * push})` }}>
        {TILES.map((tile, k) => {
          const at = tileAt(k);
          if (t < at) return null;
          const e = backOut(prog(t, at, at + 0.24), 1.5), hit = bump(t, at, 7);
          return (
            <div key={tile.file} style={{ position: 'absolute', left: tile.x, top: tile.y, width: tile.w, height: tile.h, borderRadius: 16, overflow: 'hidden', background: '#0b0b12',
              transform: `translate(${(1 - e) * tile.dx * 260}px, ${(1 - e) * tile.dy * 260}px) scale(${lerp(0.7, 1, e)}) rotate(${(1 - e) * (tile.dx || 1) * 9}deg)`, opacity: clamp(prog(t, at, at + 0.08)),
              boxShadow: `0 0 0 ${1.5 + 2 * hit}px rgba(${hit > 0.1 ? '249,115,22' : '255,255,255'},${0.16 + 0.84 * hit}), 0 0 ${50 * hit}px rgba(249,115,22,0.6), 0 24px 60px -24px rgba(0,0,0,0.9)` }}>
              <Img src={staticFile(`whywait/hud/${tile.file}.webp`)} style={{ width: '100%', height: '100%', objectFit: 'cover', display: 'block' }} />
              <div style={{ position: 'absolute', inset: 0, background: '#ffffff', opacity: 0.55 * burst(t, at, 0.12), mixBlendMode: 'overlay' }} />
              {/* one pass of light across the finished grid */}
              <div style={{ position: 'absolute', top: -40, bottom: -40, width: 150, left: lerp(-240, GRID.w + 90, sweep) - tile.x, transform: 'skewX(-20deg)',
                background: 'linear-gradient(90deg, rgba(255,255,255,0) 0%, rgba(255,255,255,0.3) 50%, rgba(255,255,255,0) 100%)', opacity: sweep > 0 && sweep < 1 ? 1 : 0 }} />
            </div>
          );
        })}
      </div>
      <AbsoluteFill style={{ background: `radial-gradient(circle at ${W / 2}px ${gy}px, rgba(255,214,150,0.5) 0%, rgba(7,7,11,0) 70%)`, opacity: 0.6 * ease(prog(t, CUT.cta - 0.5, CUT.cta)), mixBlendMode: 'screen' }} />
    </AbsoluteFill>
  );
};
