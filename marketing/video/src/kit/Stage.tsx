import { useLayout } from './layout';

/**
 * A full-frame SVG whose children are drawn on the 1080×1080 stage (origin at
 * its centre). `zoom` is the camera's push-in, (fx, fy) the stage point that
 * stays put — or, with `at`, the stage point the camera puts at that spot of
 * the frame (fractions of its width and height); `shake` moves the whole stage
 * by a few pixels.
 */
export const Stage: React.FC<{ zoom?: number; fx?: number; fy?: number; at?: [number, number]; shake?: [number, number]; bg?: React.ReactNode; children: React.ReactNode }> =
  ({ zoom = 1, fx = 0, fy = 0, at, shake = [0, 0], bg, children }) => {
    const L = useLayout();
    const s0 = L.stage.s;
    const [px, py] = at ? [at[0] * L.W, at[1] * L.H] : [L.stage.cx + s0 * fx, L.stage.cy + s0 * fy];
    return (
      <svg width={L.W} height={L.H} viewBox={`0 0 ${L.W} ${L.H}`} style={{ position: 'absolute', inset: 0 }}>
        {bg}
        <g transform={`translate(${px + shake[0]} ${py + shake[1]}) scale(${s0 * zoom}) translate(${-fx} ${-fy})`}>
          {children}
        </g>
      </svg>
    );
  };

/** Stage → screen, for anything that must follow the art in screen space. */
export function stageToScreen(L: ReturnType<typeof useLayout>, x: number, y: number, zoom = 1, fx = 0, fy = 0) {
  const s0 = L.stage.s;
  return [L.stage.cx + s0 * fx + s0 * zoom * (x - fx), L.stage.cy + s0 * fy + s0 * zoom * (y - fy)] as const;
}

/** A frame-filling vertical gradient. */
export const Gradient: React.FC<{ id: string; stops: [number, string][] }> = ({ id, stops }) => {
  const L = useLayout();
  return (
    <>
      <defs>
        <linearGradient id={id} x1="0" y1="0" x2="0" y2="1">{stops.map(([o, c], k) => <stop key={k} offset={o} stopColor={c} />)}</linearGradient>
      </defs>
      <rect x={0} y={0} width={L.W} height={L.H} fill={`url(#${id})`} />
    </>
  );
};
