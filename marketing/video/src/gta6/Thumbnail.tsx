// The short's cover: the quiet street with the title over it.
import React from 'react';
import {AbsoluteFill} from 'remotion';
import {Caption} from '../components/Caption';
import {City} from '../components/City';
import {SafeAreaGuide} from '../components/SafeAreaGuide';
import {loadFonts} from '../fonts';
import {COLORS} from '../theme';
import {TITLE} from './copy';
import type {ShortProps} from './Gta6QuietCity';

loadFonts();

export const Gta6QuietCityThumb: React.FC<ShortProps> = ({showSafeArea}) => (
  <AbsoluteFill style={{background: COLORS.bg}}>
    <AbsoluteFill style={{transform: 'scale(1.04)', transformOrigin: '50% 61.5%'}}>
      {/* A moment into the short: half the windows are already dark. */}
      <City frame={56} push={0.45} rain={false} />
    </AbsoluteFill>
    <AbsoluteFill
      style={{
        background:
          'linear-gradient(180deg, rgba(4, 5, 13, 0.6) 0%, rgba(4, 5, 13, 0.15) 30%, rgba(4, 5, 13, 0) 70%, rgba(4, 5, 13, 0.6) 100%)',
      }}
    />
    <Caption lines={[TITLE.first]} top={330} bottom={500} size={136} weight={900} mode="still" />
    <Caption lines={TITLE.second.map((line) => `*${line}*`)} top={510} bottom={740} size={98} weight={900} mode="still" />
    {showSafeArea ? <SafeAreaGuide /> : null}
  </AbsoluteFill>
);
