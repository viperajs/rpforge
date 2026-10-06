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
        sans:    ['Inter', 'system-ui', 'sans-serif'],
        display: ['Outfit', 'system-ui', 'sans-serif'],
        mono:    ['JetBrains Mono', 'Fira Code', 'Consolas', 'monospace'],
      },
      colors: {
        bg:        '#07070b',
        surface:   '#0d0d13',
        'surface-2': '#13131a',
        'surface-3': '#1c1c26',
        accent:    '#f97316',
        'accent-hover': '#ea580c',
        'accent-2': '#ef4444',
        ink:       '#f0f0f5',
        muted:     '#a1a1aa',
        subtle:    '#71717a',
        faint:     '#52525b',
        line:      'rgba(255,255,255,0.07)',
        'line-strong': 'rgba(255,255,255,0.12)',
        amber: {
          DEFAULT: '#f59e0b',
        },
      },
      boxShadow: {
        'glow-amber':  '0 6px 24px rgba(249,115,22,0.22)',
        'glow-strong': '0 0 24px rgba(249,115,22,0.4)',
      },
      keyframes: {
        glowBorder: {
          '0%, 100%': { boxShadow: '0 0 8px rgba(249,115,22,0.22)' },
          '50%':       { boxShadow: '0 0 20px rgba(249,115,22,0.4)' },
        },
        spin: { to: { transform: 'rotate(360deg)' } },
        blink: { '50%': { opacity: '0' } },
      },
      animation: {
        'glow-pulse': 'glowBorder 2.5s ease-in-out infinite',
        'slow-spin':  'spin 0.7s linear infinite',
        'cursor-blink': 'blink 1s step-end infinite',
      },
    },
  },
  plugins: [],
} satisfies Config;
