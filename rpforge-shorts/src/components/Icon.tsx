import React from 'react';

// The site's own icon set (frontend-react/src/components/Icon.tsx), so the
// mock app reads as the real one.
const PATHS = {
  credits: (
    <>
      <circle cx="12" cy="12" r="9" />
      <path d="m13 6-5 7h4l-1 5 5-7h-4l1-5Z" />
    </>
  ),
  gift: (
    <>
      <path d="M4 11h16v10H4zM3 7h18v4H3zm9 0v14" />
      <path d="M12 7H8a3 3 0 1 1 3-3l1 3Zm0 0h4a3 3 0 1 0-3-3l-1 3Z" />
    </>
  ),
  sparkles: (
    <path d="m10 3 2.2 6.8L19 12l-6.8 2.2L10 21l-2.2-6.8L1 12l6.8-2.2L10 3Zm9-1 1 3 3 1-3 1-1 3-1-3-3-1 3-1 1-3Z" />
  ),
  convert: <path d="M4 7h16m-4-4 4 4-4 4M20 17H4m4-4-4 4 4 4" />,
  check: <path d="m5 12 4 4L19 6" />,
  history: <path d="M3 10a9 9 0 1 1 2 8M3 4v6h6m3-3v5l3 2" />,
  warning: <path d="m12 3 10 18H2L12 3Zm0 6v5m0 3v.1" />,
  download: <path d="M12 3v12m-5-5 5 5 5-5M4 16v5h16v-5" />,
  files: <path d="M8 3h8l4 4v10H8V3Zm8 0v4h4M4 7v14h12" />,
  arrow: <path d="M5 12h14m-6-6 6 6-6 6" />,
} satisfies Record<string, React.ReactNode>;

export type IconName = keyof typeof PATHS;

export const Icon: React.FC<{
  name: IconName;
  size: number;
  color?: string;
  strokeWidth?: number;
  style?: React.CSSProperties;
}> = ({name, size, color = 'currentColor', strokeWidth = 1.9, style}) => (
  <svg
    width={size}
    height={size}
    viewBox="0 0 24 24"
    fill="none"
    stroke={color}
    strokeWidth={strokeWidth}
    strokeLinecap="round"
    strokeLinejoin="round"
    style={{flexShrink: 0, display: 'block', ...style}}
  >
    {PATHS[name]}
  </svg>
);

/** A mouse pointer, drawn white with a dark outline. */
export const Cursor: React.FC<{size: number; style?: React.CSSProperties}> = ({size, style}) => (
  <svg width={size} height={size * 1.25} viewBox="0 0 20 25" style={{display: 'block', ...style}}>
    <path
      d="M2 1.5v19.2l5.1-4.9 3.3 7.6 3.6-1.6-3.3-7.5h7.1L2 1.5Z"
      fill="#ffffff"
      stroke="#0b0b0d"
      strokeWidth={1.4}
      strokeLinejoin="round"
    />
  </svg>
);
