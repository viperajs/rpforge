import {C, F, type Sev} from '../theme';
import {SevChip, StagePill} from './bits';
import {Icon} from './Icon';

// The "Automated checks" panel (frontend-react/src/components/chat/VerificationPanel.tsx),
// at video scale. Same title colours, icons, chips, stage pills and strings.

export type Finding = {severity: Sev; rule: string; file: string; line: number; message: string};

export const ChecksPanel: React.FC<{
  counts: Record<Sev, number>;
  toggle?: string;
  children?: React.ReactNode;
  style?: React.CSSProperties;
}> = ({counts, toggle, children, style}) => {
  const order: Sev[] = ['critical', 'high', 'medium', 'low'];
  const worst = order.find((s) => counts[s] > 0) ?? null;
  const loud = worst === 'critical' || worst === 'high';
  const titleColor = worst === null ? C.green : loud ? '#fdba74' : C.textSoft;
  return (
    <div style={{borderRadius: 26, border: `2px solid ${C.border}`, background: C.surface, overflow: 'hidden',
      boxShadow: '0 24px 70px rgba(0,0,0,0.5)', fontFamily: F.sans, ...style}}>
      <div style={{display: 'flex', flexWrap: 'wrap', alignItems: 'center', justifyContent: 'space-between', gap: 14,
        padding: '20px 26px', borderBottom: children ? `2px solid ${C.borderSoft}` : undefined}}>
        <span style={{display: 'inline-flex', alignItems: 'center', gap: 12, fontWeight: 600, fontSize: 32, color: titleColor}}>
          <Icon name={loud ? 'warning' : 'shield'} size={36} />
          Automated checks
        </span>
        <span style={{display: 'inline-flex', alignItems: 'center', gap: 10}}>
          {worst === null
            ? <SevChip tone="clean">No issues found</SevChip>
            : order.filter((s) => counts[s] > 0).map((s) => <SevChip key={s} tone={s}>{`${counts[s]} ${s}`}</SevChip>)}
          {toggle && <span style={{fontSize: 22, color: C.dim, marginLeft: 6}}>{toggle}</span>}
        </span>
      </div>
      {children && <div style={{display: 'flex', flexDirection: 'column', gap: 14, padding: '18px 26px 24px'}}>{children}</div>}
    </div>
  );
};

export const StageRow: React.FC<{status: string; label: string; style?: React.CSSProperties}> = ({status, label, style}) => (
  <div style={{display: 'flex', alignItems: 'center', gap: 16, fontSize: 28, color: '#e5e7eb', ...style}}>
    <StagePill status={status} />
    {label}
  </div>
);

export const FindingRow: React.FC<{f: Finding; style?: React.CSSProperties}> = ({f, style}) => (
  <div style={{padding: '16px 20px', borderRadius: 16, background: 'rgba(255,255,255,0.035)', ...style}}>
    <div style={{display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: 12}}>
      <SevChip tone={f.severity} size={22}>{f.severity}</SevChip>
      <code style={{fontFamily: F.mono, fontSize: 24, color: '#fdba74'}}>{f.rule}</code>
      <span style={{fontFamily: F.mono, fontSize: 22, color: C.muted}}>{f.file}:{f.line}</span>
    </div>
    <p style={{margin: '10px 0 0', fontSize: 25, lineHeight: 1.4, color: C.textSoft}}>{f.message}</p>
  </div>
);
