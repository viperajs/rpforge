import { C, FONT } from '../brand';
import { useLayout } from '../layout';

/** The small HUD pill at the top centre: a dot, a label and a value. */
export const Chip: React.FC<{ label: string; children: React.ReactNode; show: number; dot?: string; pulse?: number }> =
  ({ label, children, show, dot = C.accent, pulse = 0 }) => {
    const L = useLayout();
    if (show <= 0.001) return null;
    return (
      <div style={{ position: 'absolute', left: 0, right: 0, top: L.chipY, display: 'flex', justifyContent: 'center',
        opacity: Math.min(1, show * 1.5), transform: `translateY(${(1 - show) * -24}px) scale(${0.92 + 0.08 * show + 0.05 * pulse})` }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 16, padding: '14px 26px 14px 22px', borderRadius: 999,
          background: 'rgba(13,13,19,0.78)', boxShadow: `0 10px 40px rgba(0,0,0,0.45), 0 0 ${30 * pulse}px ${dot}66`,
          fontFamily: FONT.sans, color: C.text }}>
          <div style={{ width: 14, height: 14, borderRadius: 7, background: dot, boxShadow: `0 0 14px ${dot}` }} />
          <div style={{ fontWeight: 800, fontSize: 22, letterSpacing: '0.16em', color: C.muted }}>{label}</div>
          <div style={{ display: 'flex', alignItems: 'center', gap: 12, fontWeight: 800, fontSize: 32, fontVariantNumeric: 'tabular-nums' }}>{children}</div>
        </div>
      </div>
    );
  };

/** A right arrow drawn as a shape (the fonts' latin subset has no →). */
export const Arrow: React.FC<{ color?: string; size?: number }> = ({ color = C.muted, size = 28 }) => (
  <svg width={size} height={size * 0.6} viewBox="0 0 30 18"><path d="M0 7 H20 V1 L30 9 L20 17 V11 H0 Z" fill={color} /></svg>
);
