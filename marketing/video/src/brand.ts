/** The site's palette (frontend-react/src/index.css :root) plus the few art colours. */
export const C = {
  bg: '#07070b',
  surface: '#0d0d13',
  surface2: '#13131a',
  surface3: '#1c1c26',
  text: '#f0f0f5',
  muted: '#a1a1aa',
  subtle: '#71717a',
  accent: '#f97316',
  accent2: '#ef4444',
  ok: '#34d399',
  // art only
  ember: '#ffb347',
  glow: '#ffd29a',
  steel: '#6b7280',
  steelLight: '#9ca3af',
  coldBlue: '#7fa6c4',
  coldBlueDark: '#46698a',
  oil: '#0f0b07',
};
export const GRADIENT = `linear-gradient(135deg, ${C.accent} 0%, ${C.accent2} 100%)`;
export const FONT = {
  display: "'Outfit', system-ui, sans-serif",
  sans: "'Inter', system-ui, sans-serif",
  mono: "'JetBrains Mono', ui-monospace, monospace",
};
