import React from 'react';
import {MARK_GRADIENT} from '../brand';

/**
 * The RP Forge mark — anvil, slanted bracket, chevron — rebuilt as vectors
 * from promo/logo/mark.png (straight edges idealised: the three diagonals
 * share one slope; the anvil's curves are cubic fits within 2px of the
 * original), so it stays crisp at any camera distance.
 */
export const MARK_VIEWBOX = {x: 2, y: 2, w: 1228, h: 614};

export const MARK_PATHS = {
  anvil:
    'M2 53 L380 53 L411 166 L411 2 L889 2 L644 616 L360 616 L360 513.5 ' +
    'C418.8 510.9 514 470.6 514 405.6 C514 349.7 481.8 309 425.4 309 ' +
    'C334.3 309 250.1 291.6 169.3 248.5 C102.7 213 11.9 130.9 2 53 Z',
  bracket: 'M958 2 L1230 2 L1230 104 L1026 104 L863.2 512 L1047 512 L1047 616 L713 616 Z',
  chevron: 'M1050 155 L1142 155 L1230 309 L1142 463 L1050 463 L1138 309 Z',
} as const;

export type PartPose = {x?: number; y?: number; opacity?: number; scale?: number};

export const Mark: React.FC<{
  height: number;
  anvil?: PartPose;
  bracket?: PartPose;
  chevron?: PartPose;
  id?: string;
  style?: React.CSSProperties;
}> = ({height, anvil = {}, bracket = {}, chevron = {}, id = 'mark', style}) => {
  const {x, y, w, h} = MARK_VIEWBOX;
  const part = (key: keyof typeof MARK_PATHS, pose: PartPose, cx: number, cy: number) => (
    <path
      d={MARK_PATHS[key]}
      fill={`url(#${id}-grad)`}
      opacity={pose.opacity ?? 1}
      transform={`translate(${pose.x ?? 0} ${pose.y ?? 0}) translate(${cx} ${cy}) scale(${pose.scale ?? 1}) translate(${-cx} ${-cy})`}
    />
  );
  return (
    <svg
      width={(height * w) / h}
      height={height}
      viewBox={`${x} ${y} ${w} ${h}`}
      style={{display: 'block', overflow: 'visible', ...style}}
    >
      <defs>
        <linearGradient id={`${id}-grad`} x1={x} y1={0} x2={x + w} y2={0} gradientUnits="userSpaceOnUse">
          <stop offset="0" stopColor={MARK_GRADIENT[0]} />
          <stop offset="1" stopColor={MARK_GRADIENT[1]} />
        </linearGradient>
      </defs>
      {part('anvil', anvil, 445, 309)}
      {part('bracket', bracket, 972, 309)}
      {part('chevron', chevron, 1140, 309)}
    </svg>
  );
};
