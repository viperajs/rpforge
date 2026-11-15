import { useLayout } from '../layout';

/**
 * A full-frame SVG whose children are drawn on the 1080×1080 stage (origin at
 * its centre). `zoom` is the camera's push-in, (fx, fy) the stage point that stays put;
 * `shake` moves the whole stage by a few pixels.
 */
export const Stage: React.FC<{ zoom?: number; fx?: number; fy?: number; shake?: [number, number]; bg?: React.ReactNode; children: React.ReactNode }> =
  ({ zoom = 1, fx = 0, fy = 0, shake = [0, 0], bg, children }) => {
    const L = useLayout();
    const s0 = L.stage.s;
    return (
      <svg width={L.W} height={L.H} viewBox={`0 0 ${L.W} ${L.H}`} style={{ position: 'absolute', inset: 0 }}>
        {bg}
        <g transform={`translate(${L.stage.cx + s0 * fx + shake[0]} ${L.stage.cy + s0 * fy + shake[1]}) scale(${s0 * zoom}) translate(${-fx} ${-fy})`}>
          {children}
        </g>
      </svg>
    );
  };

/** A frame-filling background: a vertical gradient and an optional soft glow. */
export const Backdrop: React.FC<{ top: string; bottom: string; glow?: { x: number; y: number; r: number; color: string; a: number }; id: string }> =
  ({ top, bottom, glow, id }) => {
    const L = useLayout();
    return (
      <>
        <defs>
          <linearGradient id={`${id}-bg`} x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor={top} /><stop offset="1" stopColor={bottom} /></linearGradient>
          {glow && <radialGradient id={`${id}-glow`}><stop offset="0" stopColor={glow.color} stopOpacity={glow.a} /><stop offset="1" stopColor={glow.color} stopOpacity={0} /></radialGradient>}
        </defs>
        <rect x={0} y={0} width={L.W} height={L.H} fill={`url(#${id}-bg)`} />
        {glow && <circle cx={glow.x * L.W} cy={glow.y * L.H} r={glow.r * Math.max(L.W, L.H)} fill={`url(#${id}-glow)`} />}
      </>
    );
  };
