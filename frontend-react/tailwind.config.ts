import type { Config } from 'tailwindcss';

export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      // 375px is the narrowest phone we support; `xs` is the "not the very
      // smallest phone" step where optional chrome (BETA badge, secondary
      // labels) can come back.
      screens: {
        xs: '400px',
      },
      fontFamily: {
        sans:    ['Sofia Sans', 'system-ui', 'sans-serif'],
        display: ['Sofia Sans Extra Condensed', 'Arial Narrow', 'system-ui', 'sans-serif'],
        mono:    ['JetBrains Mono', 'Fira Code', 'Consolas', 'monospace'],
      },
      // The channels live in src/index.css (:root and the .band-* sets), so
      // a utility follows the block of the page it is used in.
      colors: Object.fromEntries(([
        ['bg', 'bg'], ['surface', 'surface'], ['surface-2', 'surface-2'], ['surface-3', 'surface-3'],
        ['ink', 'ink'], ['ink-2', 'ink-2'], ['muted', 'muted'], ['subtle', 'subtle'], ['faint', 'faint'],
        ['line', 'line'], ['line-strong', 'line-strong'],
        ['accent', 'accent'], ['accent-hover', 'accent-hover'], ['accent-text', 'accent-text'],
        ['pick', 'pick'], ['pick-ink', 'pick-ink'],
        ['ok', 'ok'], ['warn', 'warn'], ['bad', 'bad'], ['info', 'info'],
      ] as const).map(([name, channel]) => [name, `rgb(var(--c-${channel}) / <alpha-value>)`])),
      keyframes: {
        spin: { to: { transform: 'rotate(360deg)' } },
        blink: { '50%': { opacity: '0' } },
      },
      animation: {
        'slow-spin':  'spin 0.7s linear infinite',
        'cursor-blink': 'blink 1s step-end infinite',
      },
    },
  },
  plugins: [],
} satisfies Config;
