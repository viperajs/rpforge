import {C, F, SEV, STAGE, type Tone} from '../theme';

export const Kicker: React.FC<{children: React.ReactNode; style?: React.CSSProperties}> = ({children, style}) => (
  <div style={{fontFamily: F.display, fontWeight: 700, fontSize: 30, letterSpacing: '0.16em', textTransform: 'uppercase', color: C.accent, ...style}}>
    {children}
  </div>
);

export const Headline: React.FC<{size: number; children: React.ReactNode; style?: React.CSSProperties}> = ({size, children, style}) => (
  <div style={{fontFamily: F.display, fontWeight: 800, fontSize: size, lineHeight: 1.06, letterSpacing: '-0.02em', color: C.text, ...style}}>
    {children}
  </div>
);

/** .sev-chip, scaled up for video. */
export const SevChip: React.FC<{tone: Tone; children: React.ReactNode; size?: number; style?: React.CSSProperties}> = ({tone, children, size = 24, style}) => (
  <span
    style={{
      display: 'inline-flex', alignItems: 'center', justifyContent: 'center', whiteSpace: 'nowrap',
      padding: `${Math.round(size * 0.18)}px ${Math.round(size * 0.62)}px`, borderRadius: 999,
      fontFamily: F.sans, fontWeight: 600, fontSize: size, lineHeight: 1.25,
      background: SEV[tone].bg, color: SEV[tone].fg, border: `2px solid ${SEV[tone].bd}`, ...style,
    }}
  >
    {children}
  </span>
);

/** .stage-pill */
export const StagePill: React.FC<{status: string; size?: number}> = ({status, size = 22}) => {
  const s = STAGE[status] ?? STAGE.skipped;
  return (
    <span style={{display: 'inline-block', minWidth: size * 5.4, padding: `2px ${size * 0.4}px`, borderRadius: 10, textAlign: 'center',
      fontFamily: F.sans, fontWeight: 600, fontSize: size, background: s.bg, color: s.fg}}>
      {s.label}
    </span>
  );
};
