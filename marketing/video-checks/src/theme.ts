// Tokens copied from frontend-react/tailwind.config.ts and src/index.css
// (including the .chat-verify / .sev-* / .stage-* block) so the video looks
// like the site. Change them there first, then here.
export const C = {
  bg: '#07070b',
  surface: '#0d0d13',
  surface2: '#13131a',
  codeBg: '#111827',
  accent: '#f97316',
  accentDark: '#ea580c',
  accent2: '#ef4444',
  tabActive: '#fdba74',
  text: '#f0f0f5',
  textSoft: '#d1d5db',
  muted: '#9ca3af',
  dim: '#6b7280',
  green: '#6ee7b7',
  border: 'rgba(255,255,255,0.08)',
  borderSoft: 'rgba(255,255,255,0.06)',
};

export type Sev = 'critical' | 'high' | 'medium' | 'low';
export type Tone = Sev | 'clean';

export const SEV: Record<Tone, {bg: string; fg: string; bd: string}> = {
  critical: {bg: 'rgba(239,68,68,0.14)', fg: '#fca5a5', bd: 'rgba(239,68,68,0.35)'},
  high: {bg: 'rgba(249,115,22,0.14)', fg: '#fdba74', bd: 'rgba(249,115,22,0.35)'},
  medium: {bg: 'rgba(234,179,8,0.12)', fg: '#fde047', bd: 'rgba(234,179,8,0.3)'},
  low: {bg: 'rgba(148,163,184,0.12)', fg: '#cbd5e1', bd: 'rgba(148,163,184,0.25)'},
  clean: {bg: 'rgba(16,185,129,0.12)', fg: '#6ee7b7', bd: 'rgba(16,185,129,0.3)'},
};

export const STAGE: Record<string, {bg: string; fg: string; label: string}> = {
  passed: {bg: 'rgba(16,185,129,0.12)', fg: '#6ee7b7', label: 'passed'},
  failed: {bg: 'rgba(239,68,68,0.14)', fg: '#fca5a5', label: 'issues'},
  warn: {bg: 'rgba(234,179,8,0.12)', fg: '#fde047', label: 'warnings'},
  skipped: {bg: 'rgba(148,163,184,0.12)', fg: '#cbd5e1', label: 'skipped'},
};

export const F = {
  display: "'Outfit', system-ui, sans-serif",
  sans: "'Inter', system-ui, sans-serif",
  mono: "'JetBrains Mono', 'Fira Code', monospace",
};

// .text-gradient
export const gradientText = {
  background: `linear-gradient(135deg, ${C.accent} 0%, ${C.accent2} 100%)`,
  WebkitBackgroundClip: 'text',
  backgroundClip: 'text',
  WebkitTextFillColor: 'transparent',
  color: 'transparent',
} as const;
