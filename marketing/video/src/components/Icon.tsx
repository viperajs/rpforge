// The site's own line icons (frontend-react/src/components/Icon.tsx): the same
// 24-unit paths, so a recreated control carries the mark the real one does.
import type { CSSProperties } from 'react';

const PATHS = {
  sparkles: 'm10 3 2.2 6.8L19 12l-6.8 2.2L10 21l-2.2-6.8L1 12l6.8-2.2L10 3Zm9-1 1 3 3 1-3 1-1 3-1-3-3-1 3-1 1-3Z',
  convert: 'M4 7h16m-4-4 4 4-4 4M20 17H4m4-4-4 4 4 4',
  wrench: 'M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.8-3.8a6 6 0 0 1-7.9 7.9l-6.9 6.9a2.1 2.1 0 0 1-3-3l6.9-6.9a6 6 0 0 1 7.9-7.9l-3.8 3.8Z',
  check: 'm5 12 4 4L19 6',
  code: 'm8 8-4 4 4 4m8-8 4 4-4 4M14 3l-4 18',
  shield: 'm12 3 8 3v6c0 5-8 9-8 9s-8-4-8-9V6l8-3Zm-4 9 3 3 5-6',
  paperclip: 'm21 11-8.6 8.6a5.5 5.5 0 0 1-7.8-7.8l8.6-8.6a3.7 3.7 0 0 1 5.2 5.2l-8.6 8.6a1.8 1.8 0 0 1-2.6-2.6l7.9-7.9',
} as const;
export type IconName = keyof typeof PATHS;

export function Icon({ name, size = '1em', style }: { name: IconName; size?: number | string; style?: CSSProperties }) {
  return (
    <svg
      viewBox="0 0 24 24"
      width={size}
      height={size}
      fill="none"
      stroke="currentColor"
      strokeWidth={2}
      strokeLinecap="round"
      strokeLinejoin="round"
      style={{ flexShrink: 0, ...style }}
    >
      <path d={PATHS[name]} />
    </svg>
  );
}
