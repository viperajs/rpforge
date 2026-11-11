import type { ReactNode } from 'react';

const icons = {
  code: <><path d="m8 8-4 4 4 4m8-8 4 4-4 4M14 3l-4 18" /></>,
  convert: <><path d="M4 7h16m-4-4 4 4-4 4M20 17H4m4-4-4 4 4 4" /></>,
  lightbulb: <><path d="M9 18h6m-5 3h4M8.1 13.5a6 6 0 1 1 7.8 0C15 14.3 15 15 15 16H9c0-1 0-1.7-.9-2.5Z" /></>,
  credits: <><circle cx="12" cy="12" r="9" /><path d="m13 6-5 7h4l-1 5 5-7h-4l1-5Z" /></>,
  language: <><path d="M3 5h12M9 3v2m3 0c-1 5-4 8-9 10m2-7c1 3 4 6 7 7m1 6 4-10 4 10m-6.8-3h5.6" /></>,
  gift: <><path d="M4 11h16v10H4zM3 7h18v4H3zm9 0v14" /><path d="M12 7H8a3 3 0 1 1 3-3l1 3Zm0 0h4a3 3 0 1 0-3-3l-1 3Z" /></>,
  star: <path d="m12 3 2.8 5.7 6.2.9-4.5 4.4 1.1 6.2-5.6-3-5.6 3 1.1-6.2L3 9.6l6.2-.9L12 3Z" />,
  flag: <><path d="M5 21V3m0 1c5-3 9 3 14 0v10c-5 3-9-3-14 0" /></>,
  target: <><circle cx="12" cy="12" r="9" /><circle cx="12" cy="12" r="5" /><circle cx="12" cy="12" r="1" /></>,
  user: <><circle cx="12" cy="8" r="4" /><path d="M4 21v-2a8 8 0 0 1 16 0v2" /></>,
  building: <><path d="M5 21V3h14v18M3 21h18M9 7h1m4 0h1M9 11h1m4 0h1m-5 10v-6h4v6" /></>,
  sparkles: <><path d="m10 3 2.2 6.8L19 12l-6.8 2.2L10 21l-2.2-6.8L1 12l6.8-2.2L10 3Zm9-1 1 3 3 1-3 1-1 3-1-3-3-1 3-1 1-3Z" /></>,
  lock: <><rect x="5" y="10" width="14" height="11" rx="2" /><path d="M8 10V7a4 4 0 0 1 8 0v3m-4 5v2" /></>,
  inbox: <><path d="m3 13 3-9h12l3 9v7H3v-7Zm0 0h5l2 3h4l2-3h5" /></>,
  shield: <><path d="m12 3 8 3v6c0 5-8 9-8 9s-8-4-8-9V6l8-3Z" /><path d="m8 12 3 3 5-6" /></>,
  warning: <><path d="m12 3 10 18H2L12 3Zm0 6v5m0 3v.1" /></>,
  history: <><path d="M3 10a9 9 0 1 1 2 8M3 4v6h6m3-3v5l3 2" /></>,
  clipboard: <><rect x="7" y="3" width="10" height="4" rx="1" /><path d="M7 5H4v16h16V5h-3M8 12h8m-8 4h5" /></>,
  archive: <><rect x="3" y="3" width="18" height="4" rx="1" /><path d="M5 7v14h14V7m-10 4h6" /></>,
  files: <><path d="M8 3h8l4 4v10H8V3Zm8 0v4h4M4 7v14h12" /></>,
  download: <><path d="M12 3v12m-5-5 5 5 5-5M4 16v5h16v-5" /></>,
  upload: <><path d="M12 16V3m-5 5 5-5 5 5M4 16v5h16v-5" /></>,
  server: <><rect x="3" y="3" width="18" height="7" rx="2" /><rect x="3" y="14" width="18" height="7" rx="2" /><path d="M7 6.5h.01M7 17.5h.01M11 6.5h6m-6 11h6" /></>,
  check: <path d="m5 12 4 4L19 6" />,
  search: <><circle cx="11" cy="11" r="6.5" /><path d="m20 20-4.2-4.2" /></>,
  plus: <path d="M12 5v14M5 12h14" />,
  pencil: <path d="m4 20 4.5-1 10-10a2.1 2.1 0 0 0-3-3l-10 10L4 20Zm10-13 3 3" />,
  trash: <path d="M4 7h16M9 7V4h6v3m-8 0 1 13h8l1-13" />,
  paperclip: <path d="m20 11.5-8 8a5 5 0 0 1-7-7l8.5-8.5a3.3 3.3 0 0 1 4.7 4.7l-8.5 8.5a1.7 1.7 0 0 1-2.4-2.4l7.7-7.7" />,
  sliders: <path d="M4 7h10m4 0h2M4 17h4m4 0h8M14 5v4m-6 6v4" />,
  close: <path d="m6 6 12 12M6 18 18 6" />,
  menu: <path d="M4 6h16M4 12h16M4 18h16" />,
  info: <><circle cx="12" cy="12" r="9" /><path d="M12 11v6m0-10v.01" /></>,
  ban: <><circle cx="12" cy="12" r="9" /><path d="m6 6 12 12" /></>,
  circle: <circle cx="12" cy="12" r="9" />,
  thumbUp: <path d="M7 10v11m0-11 3.6-6.6a1.9 1.9 0 0 1 3.4 1.5L13 9h5.6a2 2 0 0 1 2 2.4l-1.4 7.1A3 3 0 0 1 16.3 21H4a1 1 0 0 1-1-1v-9a1 1 0 0 1 1-1h3Z" />,
  // The same hand, turned upside down.
  thumbDown: <path transform="rotate(180 12 12)" d="M7 10v11m0-11 3.6-6.6a1.9 1.9 0 0 1 3.4 1.5L13 9h5.6a2 2 0 0 1 2 2.4l-1.4 7.1A3 3 0 0 1 16.3 21H4a1 1 0 0 1-1-1v-9a1 1 0 0 1 1-1h3Z" />,
  // Fix my script: a wrench. Screenshots: a picture.
  wrench: <path d="M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.8-3.8a6 6 0 0 1-7.9 7.9l-6.9 6.9a2.1 2.1 0 0 1-3-3l6.9-6.9a6 6 0 0 1 7.9-7.9l-3.8 3.8Z" />,
  image: <><rect x="3" y="4" width="18" height="16" rx="2" /><circle cx="9" cy="10" r="1.6" /><path d="m21 16-5-5L5 20" /></>,
  eye: <><path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12Z" /><circle cx="12" cy="12" r="3" /></>,
  cursor: <path d="m5 3 14 7-6 2-2 6L5 3Z" />,
  undo: <path d="M9 14 4 9l5-5M4 9h11a5 5 0 0 1 0 10h-3" />,
  send: <path d="m4 12 16-8-6 16-2-7-8-1Z" />,
  panelLeft: <><rect x="3" y="4" width="18" height="16" rx="2" /><path d="M9 4v16" /></>,
  brush: <><path d="M14.5 4.5 19.5 9.5 11 18l-5-5 8.5-8.5Z" /><path d="M6 13c-2 0-3 1.5-3 3.5V20h3.5C8.5 20 10 19 10 17" /></>,
  // The home page's replay and clip controls.
  play: <path d="M7 4v16l13-8L7 4Z" />,
  pause: <path d="M8 5v14M16 5v14" />,
  replay: <><path d="M3 4v6h6" /><path d="M3.5 14a9 9 0 1 0 2.1-8.4L3 10" /></>,
  arrowRight: <path d="M4 12h16m-6-6 6 6-6 6" />,
} satisfies Record<string, ReactNode>;

export type IconName = keyof typeof icons;

/** Decorative icons inherit the surrounding text size and color; labels stay in text. */
export default function Icon({ name, className = '' }: { name: IconName; className?: string }) {
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      width="1em"
      height="1em"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.75}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      focusable="false"
      className={`ui-icon ${className}`}
    >
      {icons[name]}
    </svg>
  );
}
