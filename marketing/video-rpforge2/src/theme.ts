// Tokens copied from frontend-react/tailwind.config.ts and src/index.css so the
// video looks like the site. Change them there first, then here.
export const C = {
  bg: '#07070b',
  surface: '#0d0d13',
  surface2: '#13131a',
  surface3: '#1c1c26',
  composer: '#101017',      // .chat-composer
  select: '#16161e',        // .chat-select
  codeBg: '#111827',        // .chat-code pre / .chat-file-tab.is-active
  codeHead: '#0f172a',      // .chat-code-head
  accent: '#f97316',
  accentDark: '#ea580c',
  accent2: '#ef4444',
  tabActive: '#fdba74',     // .chat-file-tab.is-active text
  text: '#f0f0f5',
  textSoft: '#d1d5db',
  muted: '#9ca3af',
  dim: '#6b7280',
  border: 'rgba(255,255,255,0.08)',
  borderSoft: 'rgba(255,255,255,0.06)',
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
