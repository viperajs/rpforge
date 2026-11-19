// Small generic glyphs on a 24 x 24 grid. The wrench is Lucide's (ISC licence);
// the others are drawn here from plain shapes.
import React from 'react';

type IconProps = {size: number; color: string; strokeWidth?: number; style?: React.CSSProperties};

const Svg: React.FC<IconProps & {children: React.ReactNode}> = ({size, color, strokeWidth = 2, style, children}) => (
  <svg
    width={size}
    height={size}
    viewBox="0 0 24 24"
    fill="none"
    stroke={color}
    strokeWidth={strokeWidth}
    strokeLinecap="round"
    strokeLinejoin="round"
    style={{display: 'block', ...style}}
  >
    {children}
  </svg>
);

export const WrenchIcon: React.FC<IconProps> = (props) => (
  <Svg {...props}>
    <path d="M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.77-3.77a6 6 0 0 1-7.94 7.94l-6.91 6.91a2.12 2.12 0 0 1-3-3l6.91-6.91a6 6 0 0 1 7.94-7.94l-3.76 3.76z" />
  </Svg>
);

export const PersonIcon: React.FC<IconProps> = (props) => (
  <Svg {...props}>
    <circle cx="12" cy="8.5" r="3.6" />
    <path d="M4.8 20.2c.9-3.6 3.7-5.6 7.2-5.6s6.3 2 7.2 5.6" />
  </Svg>
);

export const PeopleIcon: React.FC<IconProps> = (props) => (
  <Svg {...props}>
    <circle cx="9" cy="8.5" r="3.2" />
    <path d="M2.8 19.6c.8-3.2 3.2-5 6.2-5s5.4 1.8 6.2 5" />
    <path d="M15.6 5.6a3.2 3.2 0 0 1 0 5.8" />
    <path d="M18 14.9c1.7.7 2.8 2.3 3.3 4.7" />
  </Svg>
);

export const ClockIcon: React.FC<IconProps> = (props) => (
  <Svg {...props}>
    <circle cx="12" cy="12" r="8.6" />
    <path d="M12 7.2V12l3.2 2" />
  </Svg>
);

export const GarageIcon: React.FC<IconProps> = (props) => (
  <Svg {...props}>
    <path d="M3 20.5V9.8L12 4l9 5.8v10.7" />
    <path d="M7 20.5v-7.8h10v7.8" />
    <path d="M7 15.8h10M7 18.3h10" />
  </Svg>
);

export const CoinsIcon: React.FC<IconProps> = (props) => (
  <Svg {...props}>
    <ellipse cx="12" cy="7" rx="7.5" ry="3.2" />
    <path d="M4.5 7v5c0 1.8 3.4 3.2 7.5 3.2s7.5-1.4 7.5-3.2V7" />
    <path d="M4.5 12v5c0 1.8 3.4 3.2 7.5 3.2s7.5-1.4 7.5-3.2v-5" />
  </Svg>
);

export const PlusIcon: React.FC<IconProps> = (props) => (
  <Svg {...props}>
    <path d="M12 5v14M5 12h14" />
  </Svg>
);

export const FolderIcon: React.FC<IconProps> = (props) => (
  <Svg {...props}>
    <path d="M3 7.2c0-1.1.9-2 2-2h4.2l2.2 2.4H19c1.1 0 2 .9 2 2v8.2c0 1.1-.9 2-2 2H5c-1.1 0-2-.9-2-2z" />
  </Svg>
);

export const FileIcon: React.FC<IconProps> = (props) => (
  <Svg {...props}>
    <path d="M6.5 3h7.2L19 8.3v11.2c0 .8-.7 1.5-1.5 1.5h-11c-.8 0-1.5-.7-1.5-1.5v-15c0-.8.7-1.5 1.5-1.5z" />
    <path d="M13.5 3.2v5.3H19" />
  </Svg>
);
