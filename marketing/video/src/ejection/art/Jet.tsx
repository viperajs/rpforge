/**
 * Our jet: a generic single-seat fighter seen from the side, nose to the
 * right — a long pointed fuselage, a bubble canopy, a swept wing, one swept
 * fin and a tailplane. No real type, no markings, no numbers. Origin at the
 * fuselage's centre; about 1000 units long.
 *
 * `light` (0..1) is the red warning glow inside the cockpit; `flat` draws the
 * plain one-colour profile the diagram uses.
 */
export const JET = { canopy: [210, -60] as const, seat: [205, -40] as const, exhaust: [-500, 0] as const, finTop: [-420, -208] as const };

const FUSELAGE = 'M 500 0 C 452 -12 372 -32 262 -40 L -380 -36 C -430 -34 -462 -30 -472 -24 L -472 24 C -442 32 -402 38 -362 40 L 300 40 C 400 36 462 18 500 0 Z';
export const CANOPY = 'M 108 -40 C 128 -86 168 -94 210 -94 C 258 -94 290 -70 312 -40 Z';
const FIN = 'M -290 -36 L -392 -196 C -398 -204 -410 -208 -420 -208 L -446 -208 L -438 -36 Z';
const TAILPLANE = 'M -330 6 L -452 54 L -486 54 L -470 8 Z';
const WING = 'M 150 22 L -150 118 C -158 122 -170 124 -182 124 L -232 124 L -100 30 Z';
const RIM = 'M 488 -4 C 440 -18 366 -36 262 -42 L -380 -38 L -380 -33 L 262 -37 C 362 -31 436 -14 488 -1 Z';

export const Jet: React.FC<{ id: string; light?: number; canopy?: boolean; flat?: string }> = ({ id, light = 0, canopy = true, flat }) => {
  if (flat) {
    return (
      <g fill={flat}>
        <path d={WING} opacity={0.7} /><path d={TAILPLANE} opacity={0.7} /><path d={FIN} /><path d={FUSELAGE} /><path d={CANOPY} opacity={0.55} />
      </g>
    );
  }
  return (
    <g>
      <defs>
        <linearGradient id={`${id}-body`} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#5a6678" /><stop offset="0.45" stopColor="#2c3443" /><stop offset="1" stopColor="#141922" />
        </linearGradient>
        <linearGradient id={`${id}-fin`} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#4c586a" /><stop offset="1" stopColor="#202733" />
        </linearGradient>
        <linearGradient id={`${id}-glass`} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#7d9bbb" /><stop offset="1" stopColor="#1b2735" />
        </linearGradient>
        <radialGradient id={`${id}-red`}>
          <stop offset="0" stopColor="#ff4a4a" stopOpacity={0.95} /><stop offset="0.5" stopColor="#ff2b2b" stopOpacity={0.4} /><stop offset="1" stopColor="#ff2b2b" stopOpacity={0} />
        </radialGradient>
        <clipPath id={`${id}-canopy`}><path d={CANOPY} /></clipPath>
      </defs>
      <path d={WING} fill="#1a202a" />
      <path d={TAILPLANE} fill="#1d232d" />
      <path d={FIN} fill={`url(#${id}-fin)`} />
      <path d={FUSELAGE} fill={`url(#${id}-body)`} />
      <path d={RIM} fill="#9aa6b8" opacity={0.45} />
      <rect x={-500} y={-22} width={34} height={44} rx={10} fill="#0d1016" />
      {canopy && (
        <g>
          <path d={CANOPY} fill={`url(#${id}-glass)`} />
          <g clipPath={`url(#${id}-canopy)`}>
            <circle cx={198} cy={-62} r={15} fill="#11161d" opacity={0.85} />
            <ellipse cx={205} cy={-56} rx={95} ry={38} fill={`url(#${id}-red)`} opacity={light} />
          </g>
          <path d="M 140 -62 C 160 -84 196 -90 236 -86 L 232 -80 C 196 -83 166 -78 148 -58 Z" fill="#ffffff" opacity={0.35} />
        </g>
      )}
      <circle cx={-428} cy={-200} r={6} fill={light > 0.5 ? '#ff5c5c' : '#5a1a1a'} />
    </g>
  );
};
