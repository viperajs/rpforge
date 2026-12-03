// Pieces of the real product UI, rebuilt at the site's own CSS sizes (see the
// class named beside each one in frontend-react/src/index.css) and scaled as a
// whole by <Scaled>. Text, labels and states are the product's; framework
// chips carry text only (no third-party logos), and no control shows a price.
import type { CSSProperties, ReactNode } from 'react';
import { C, F, K, SHADOW_FRAME } from '../theme';
import { Icon, type IconName } from './Icon';

/** A box laid out in site pixels, drawn K times larger at (x, y) of the video. */
export function Scaled({ x, y, w, k = K, style, children }: {
  x: number; y: number; w: number; k?: number; style?: CSSProperties; children: ReactNode;
}) {
  return (
    <div style={{
      position: 'absolute', left: x, top: y, width: w, transform: `scale(${k})`, transformOrigin: '0 0',
      fontFamily: F.sans, fontSize: 16, color: C.text, lineHeight: 1.5, ...style,
    }}>
      {children}
    </div>
  );
}

/** .frame.frame-lit */
export function Frame({ children, style }: { children: ReactNode; style?: CSSProperties }) {
  return (
    <div style={{
      position: 'relative', overflow: 'hidden', borderRadius: 16, border: `1px solid ${C.lineStrong}`,
      background: C.surface, boxShadow: SHADOW_FRAME, ...style,
    }}>
      {children}
    </div>
  );
}

/** .frame-bar */
export function FrameBar({ children }: { children: ReactNode }) {
  return (
    <div style={{
      display: 'flex', alignItems: 'center', gap: 10, minHeight: 46, padding: '0 14px',
      borderBottom: `1px solid ${C.line}`, background: C.surface2, fontFamily: F.mono, fontSize: 11.5,
      letterSpacing: '0.02em', color: C.subtle,
    }}>
      {children}
    </div>
  );
}

const FW_BADGE: Record<string, [string, string, string]> = {
  ESX: ['rgba(59,130,246,0.13)', C.esx, 'rgba(59,130,246,0.28)'],
  QBCore: ['rgba(16,185,129,0.13)', C.qbcore, 'rgba(16,185,129,0.28)'],
  Qbox: ['rgba(245,158,11,0.13)', C.qbox, 'rgba(245,158,11,0.28)'],
  Standalone: ['rgba(139,92,246,0.13)', C.standalone, 'rgba(139,92,246,0.28)'],
};
/** .fw-badge */
export function FwBadge({ fw, style }: { fw: keyof typeof FW_BADGE; style?: CSSProperties }) {
  const [bg, fg, line] = FW_BADGE[fw];
  return (
    <span style={{
      display: 'inline-block', padding: '2px 10px', borderRadius: 9999, fontSize: 11.2, fontWeight: 600,
      textTransform: 'uppercase', letterSpacing: '0.04em', background: bg, color: fg, border: `1px solid ${line}`, ...style,
    }}>
      {fw}
    </span>
  );
}

/** .btn-primary(.btn-sm) */
export function Btn({ children, sm, style }: { children: ReactNode; sm?: boolean; style?: CSSProperties }) {
  return (
    <span style={{
      display: 'inline-flex', alignItems: 'center', justifyContent: 'center', gap: 8, whiteSpace: 'nowrap',
      minHeight: sm ? 36 : 44, padding: sm ? '0 13.6px' : '0 18px', borderRadius: 10,
      fontFamily: F.display, fontWeight: 600, fontSize: sm ? 13.6 : 15.2, color: '#fff',
      background: C.accent, border: `1px solid ${C.accent}`,
      boxShadow: 'inset 0 1px 0 rgba(255,255,255,0.22), 0 10px 28px -14px rgba(249,115,22,0.9)', ...style,
    }}>
      {children}
    </span>
  );
}

/** .btn-outline.btn-sm */
export function BtnOutline({ children }: { children: ReactNode }) {
  return (
    <span style={{
      display: 'inline-flex', alignItems: 'center', gap: 8, minHeight: 36, padding: '0 13.6px', borderRadius: 10,
      fontFamily: F.display, fontWeight: 600, fontSize: 13.6, color: C.text, border: `1px solid ${C.lineStrong}`,
      whiteSpace: 'nowrap',
    }}>
      {children}
    </span>
  );
}

/** .replay-user */
export function UserBubble({ children, style }: { children: ReactNode; style?: CSSProperties }) {
  return (
    <div style={{
      alignSelf: 'flex-end', maxWidth: '94%', padding: '10px 14px', borderRadius: '14px 14px 4px 14px',
      background: C.surface3, fontSize: 14, lineHeight: 1.5, ...style,
    }}>
      {children}
    </div>
  );
}

/** .chat-status with its .chat-dot */
export function StatusPill({ label, pulse, style, done }: { label: string; pulse: number; style?: CSSProperties; done?: boolean }) {
  return (
    <div style={{
      display: 'inline-flex', alignSelf: 'flex-start', alignItems: 'center', gap: 9, padding: '6px 13px 6px 11px',
      borderRadius: 99, border: `1px solid ${C.lineStrong}`, background: C.surface, fontSize: 13.1, color: C.text,
      whiteSpace: 'nowrap', ...style,
    }}>
      <span style={{
        width: 8, height: 8, borderRadius: 99, background: done ? C.ok : C.accent, flexShrink: 0,
        opacity: done ? 1 : 0.35 + 0.65 * pulse,
      }} />
      {label}
    </div>
  );
}

/** One row of .chat-file-progress */
export function FileRow({ name, state, style }: { name: string; state: 'writing' | 'done'; style?: CSSProperties }) {
  return (
    <div style={{
      display: 'flex', alignItems: 'center', gap: 8, fontFamily: F.mono, fontSize: 12.5, lineHeight: 1.5,
      color: state === 'writing' ? C.text : C.muted, whiteSpace: 'nowrap', ...style,
    }}>
      <Icon name={state === 'done' ? 'check' : 'code'} style={{ color: state === 'done' ? C.ok : C.accent }} />
      {name}
    </div>
  );
}

/** .chat-composer */
export function ChatComposer({ children, style }: { children: ReactNode; style?: CSSProperties }) {
  return (
    <div style={{
      position: 'relative', padding: '12px 14px', borderRadius: 18, border: `1px solid ${C.lineStrong}`,
      background: `linear-gradient(180deg, rgba(255,255,255,0.028), rgba(255,255,255,0) 70px), ${C.surface}`,
      boxShadow: '0 -22px 50px -34px rgba(0,0,0,0.95), 0 26px 70px -46px rgba(249,115,22,0.35)', ...style,
    }}>
      {children}
    </div>
  );
}

/** .composer-label */
export function ComposerLabel({ children }: { children: ReactNode }) {
  return (
    <span style={{
      fontFamily: F.mono, fontSize: 10.2, letterSpacing: '0.12em', textTransform: 'uppercase', color: C.faint,
      width: 38, flexShrink: 0,
    }}>
      {children}
    </span>
  );
}

export const FRAMEWORKS = ['QBCore', 'ESX', 'Qbox', 'Standalone'] as const;
/** .fw-chips of .fw-chip — text only. `glow` 0..1 lifts the pressed chip. */
export function FwChips({ value, disabled, glow = 0 }: { value: string | null; disabled?: string; glow?: number }) {
  return (
    <div style={{ display: 'flex', gap: 6 }}>
      {FRAMEWORKS.map((fw) => {
        const on = fw === value;
        return (
          <span key={fw} style={{
            display: 'inline-flex', alignItems: 'center', minHeight: 32, padding: '0 11px', borderRadius: 99,
            fontSize: 12.8, color: on ? '#fff' : C.muted, background: on ? C.accentSoft : C.bg,
            border: `1px solid ${on ? C.accent : C.lineStrong}`, opacity: fw === disabled ? 0.35 : 1,
            boxShadow: on && glow > 0 ? `0 0 ${18 * glow}px rgba(249,115,22,${0.55 * glow})` : undefined,
          }}>
            {fw}
          </span>
        );
      })}
    </div>
  );
}

const MODES: [string, IconName][] = [['Generate', 'sparkles'], ['Convert', 'convert'], ['Fix', 'wrench']];
/** .mode-toggle */
export function ModeToggle({ mode }: { mode: 'Generate' | 'Convert' | 'Fix' }) {
  return (
    <div style={{
      display: 'inline-flex', padding: 2, gap: 2, borderRadius: 10, background: C.bg, border: `1px solid ${C.line}`,
    }}>
      {MODES.map(([label, icon]) => {
        const on = label === mode;
        return (
          <span key={label} style={{
            display: 'inline-flex', alignItems: 'center', gap: 6, minHeight: 32, padding: '0 12px', borderRadius: 8,
            fontSize: 13.1, fontWeight: 500, color: on ? '#fff' : C.muted, background: on ? C.surface3 : 'transparent',
            boxShadow: on ? `inset 0 0 0 1px ${C.accentLine}` : undefined,
          }}>
            <Icon name={icon} /> {label}
          </span>
        );
      })}
    </div>
  );
}

/** .badge.badge-green */
export function BadgeGreen({ children, style }: { children: ReactNode; style?: CSSProperties }) {
  return (
    <span style={{
      display: 'inline-flex', alignItems: 'center', gap: 5, padding: '2px 8px', borderRadius: 9999,
      fontFamily: F.mono, fontSize: 10.9, fontWeight: 600, textTransform: 'uppercase', letterSpacing: '0.05em',
      background: 'rgba(16,185,129,0.12)', color: C.ok, border: '1px solid rgba(16,185,129,0.28)', ...style,
    }}>
      {children}
    </span>
  );
}

/** .diff-view lines */
export function DiffLine({ kind, children, style }: { kind: 'hunk' | 'del' | 'add' | 'ctx'; children: ReactNode; style?: CSSProperties }) {
  const look = {
    hunk: { color: '#93c5fd', background: 'rgba(59,130,246,0.08)' },
    del: { color: '#fca5a5', background: 'rgba(239,68,68,0.12)' },
    add: { color: '#a7f3d0', background: 'rgba(52,211,153,0.12)' },
    ctx: { color: '#9ca3af', background: 'transparent' },
  }[kind];
  return <span style={{ display: 'block', padding: '0 14px', whiteSpace: 'pre', ...look, ...style }}>{children}</span>;
}
