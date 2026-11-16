/**
 * Our submarine: a dark silhouette lit faintly from above — a blunt-bowed
 * hull tapering to the stern, the sail with its planes, the stern planes and
 * rudder, a propeller, a deck hatch, and one red warning light on the sail.
 * Bow to the left; origin at the hull's centre; about 960 units long.
 */
export const Submarine: React.FC<{ id: string; light: number }> = ({ id, light }) => (
  <g>
    <defs>
      <linearGradient id={`${id}-hull`} x1="0" y1="0" x2="0" y2="1">
        <stop offset="0" stopColor="#2a3d4f" /><stop offset="0.35" stopColor="#152331" /><stop offset="1" stopColor="#060b11" />
      </linearGradient>
      <linearGradient id={`${id}-sail`} x1="0" y1="0" x2="0" y2="1">
        <stop offset="0" stopColor="#2f4458" /><stop offset="1" stopColor="#0d1620" />
      </linearGradient>
      <radialGradient id={`${id}-red`}>
        <stop offset="0" stopColor="#ff4d4d" stopOpacity={0.85} /><stop offset="0.35" stopColor="#ff2e2e" stopOpacity={0.35} /><stop offset="1" stopColor="#ff2e2e" stopOpacity={0} />
      </radialGradient>
    </defs>
    {/* rudder and stern planes, behind the hull */}
    <path d="M 392 -40 L 432 -112 L 458 -112 L 452 -20 Z" fill={`url(#${id}-sail)`} />
    <path d="M 392 40 L 432 112 L 458 112 L 452 20 Z" fill="#070c12" />
    {/* the hull */}
    <path d="M -480 0 C -480 -46 -432 -62 -378 -62 L 322 -62 C 382 -62 438 -32 474 -9 L 474 9 C 438 32 382 62 322 62 L -378 62 C -432 62 -480 46 -480 0 Z" fill={`url(#${id}-hull)`} />
    <path d="M -462 -26 C -446 -50 -414 -58 -378 -58 L 322 -58 C 360 -58 400 -44 432 -28 L 428 -24 C 396 -38 360 -50 322 -50 L -378 -50 C -410 -50 -440 -44 -458 -22 Z" fill="#6f8ea8" opacity={0.28} />
    {/* stern plane, propeller hub and blades */}
    <path d="M 360 -7 L 452 -11 L 458 0 L 452 11 L 360 7 Z" fill="#0b131c" />
    <ellipse cx={484} cy={0} rx={10} ry={16} fill="#101923" />
    <rect x={478} y={-34} width={12} height={68} rx={6} fill="#0b121a" />
    {/* the sail with its planes */}
    <path d="M -236 -60 L -216 -150 C -213 -162 -205 -168 -194 -168 L -96 -168 C -86 -168 -79 -162 -77 -150 L -58 -60 Z" fill={`url(#${id}-sail)`} />
    <path d="M -214 -158 C -210 -164 -204 -166 -194 -166 L -96 -166 C -88 -166 -82 -162 -80 -156 Z" fill="#7b98b2" opacity={0.3} />
    <rect x={-268} y={-126} width={240} height={12} rx={6} fill="#0f1a24" />
    {/* deck escape hatch */}
    <rect x={14} y={-74} width={58} height={14} rx={7} fill="#1d2c3a" />
    {/* limber holes along the hull */}
    {Array.from({ length: 11 }, (_, k) => <rect key={k} x={-320 + k * 56} y={22} width={30} height={7} rx={3.5} fill="#03070b" opacity={0.7} />)}
    {/* the red warning light and its glow */}
    <circle cx={-146} cy={-176} r={150} fill={`url(#${id}-red)`} opacity={0.15 + 0.85 * light} />
    <rect x={-152} y={-184} width={12} height={14} rx={3} fill="#2a1414" />
    <circle cx={-146} cy={-186} r={9} fill={light > 0.4 ? '#ff6b6b' : '#7f1d1d'} />
  </g>
);
