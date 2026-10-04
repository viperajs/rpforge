// Paths copied from the site's frontend-react/src/components/Icon.tsx so the
// video uses the same icon set as the product.
const PATHS = {
  code: <path d="m8 8-4 4 4 4m8-8 4 4-4 4M14 3l-4 18" />,
  shield: <><path d="m12 3 8 3v6c0 5-8 9-8 9s-8-4-8-9V6l8-3Z" /><path d="m8 12 3 3 5-6" /></>,
  warning: <path d="m12 3 10 18H2L12 3Zm0 6v5m0 3v.1" />,
  files: <path d="M8 3h8l4 4v10H8V3Zm8 0v4h4M4 7v14h12" />,
  history: <path d="M3 10a9 9 0 1 1 2 8M3 4v6h6m3-3v5l3 2" />,
  check: <path d="m5 12 4 4L19 6" />,
  clipboard: <><rect x="7" y="3" width="10" height="4" rx="1" /><path d="M7 5H4v16h16V5h-3M8 12h8m-8 4h5" /></>,
  inbox: <path d="m3 13 3-9h12l3 9v7H3v-7Zm0 0h5l2 3h4l2-3h5" />,
  sparkles: <path d="m10 3 2.2 6.8L19 12l-6.8 2.2L10 21l-2.2-6.8L1 12l6.8-2.2L10 3Zm9-1 1 3 3 1-3 1-1 3-1-3-3-1 3-1 1-3Z" />,
  credits: <><circle cx="12" cy="12" r="9" /><path d="m13 6-5 7h4l-1 5 5-7h-4l1-5Z" /></>,
};
export type IconName = keyof typeof PATHS;

export const Icon: React.FC<{name: IconName; size: number; color?: string; stroke?: number; style?: React.CSSProperties}> = ({
  name, size, color = 'currentColor', stroke = 1.9, style,
}) => (
  <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke={color} strokeWidth={stroke}
    strokeLinecap="round" strokeLinejoin="round" style={{flexShrink: 0, ...style}}>
    {PATHS[name]}
  </svg>
);
