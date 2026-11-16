import { C, FONT } from '../brand';
import { useLayout } from './layout';

export type ChipSpec = { label: string; value: React.ReactNode; dot?: string; good?: boolean; pulse?: number };

/** One HUD pill: a dot, a label and a value. Green when `good`. */
export const Chip: React.FC<ChipSpec> = ({ label, value, dot = C.accent, good = false, pulse = 0 }) => {
  const tone = good ? C.ok : dot;
  return (
    <div style={{ display: 'flex', alignItems: 'center', gap: 14, padding: '13px 24px 13px 20px', borderRadius: 999,
      background: good ? 'rgba(6,40,30,0.82)' : 'rgba(13,13,19,0.78)',
      boxShadow: `0 10px 40px rgba(0,0,0,0.45), 0 0 ${8 + 34 * pulse}px ${tone}${good ? '88' : '55'}`,
      fontFamily: FONT.sans, color: C.text, transform: `scale(${1 + 0.06 * pulse})` }}>
      <div style={{ width: 14, height: 14, borderRadius: 7, background: tone, boxShadow: `0 0 14px ${tone}` }} />
      <div style={{ fontWeight: 800, fontSize: 21, letterSpacing: '0.16em', color: good ? '#a7f3d0' : C.muted }}>{label}</div>
      <div style={{ fontWeight: 800, fontSize: 31, minWidth: 64, textAlign: 'right', fontVariantNumeric: 'tabular-nums', color: good ? '#d1fae5' : C.text }}>{value}</div>
    </div>
  );
};

/** One or more chips in a row at the top centre (inside the safe area). */
export const ChipRow: React.FC<{ chips: ChipSpec[]; show: number }> = ({ chips, show }) => {
  const L = useLayout();
  if (show <= 0.001) return null;
  return (
    <div style={{ position: 'absolute', left: 0, right: 0, top: L.chipY, display: 'flex', justifyContent: 'center', gap: 16,
      opacity: Math.min(1, show * 1.5), transform: `translateY(${(1 - show) * -24}px) scale(${0.92 + 0.08 * show})` }}>
      {chips.map((c, i) => <Chip key={i} {...c} />)}
    </div>
  );
};
