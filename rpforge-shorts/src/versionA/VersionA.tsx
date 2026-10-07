import React from 'react';
import {AbsoluteFill, Series} from 'remotion';
import {Background} from '../components/Background';
import {CTA} from '../components/CTA';
import {SafeZoneOverlay, Scene} from '../components/Layout';
import {Music} from '../components/Music';
import {MUSIC, PROMO_CODES} from '../config';
import {FontGate} from '../fonts';
import {sec} from '../lib/anim';
import {FixA} from './Fix';
import {HookA} from './Hook';
import {OfferA} from './Offer';
import {PainA} from './Pain';

/** Version A — "Pain → solution". Scene lengths in frames. */
export const A_SCENES = {
  hook: sec(3),
  pain: sec(7),
  fix: sec(10),
  offer: sec(7),
  cta: sec(3),
};
export const A_DURATION = Object.values(A_SCENES).reduce((a, b) => a + b, 0);

export type VersionProps = {showSafeZones: boolean};

export const VersionA: React.FC<VersionProps> = ({showSafeZones}) => (
  <AbsoluteFill>
    <FontGate>
      <Background />
      <Series>
        {/* Hard cut from the hook into the pains. */}
        <Series.Sequence durationInFrames={A_SCENES.hook}>
          <HookA />
        </Series.Sequence>
        <Series.Sequence durationInFrames={A_SCENES.pain}>
          <PainA duration={A_SCENES.pain} />
        </Series.Sequence>
        <Series.Sequence durationInFrames={A_SCENES.fix}>
          <Scene duration={A_SCENES.fix}>
            <FixA />
          </Scene>
        </Series.Sequence>
        <Series.Sequence durationInFrames={A_SCENES.offer}>
          <Scene duration={A_SCENES.offer}>
            <OfferA />
          </Scene>
        </Series.Sequence>
        <Series.Sequence durationInFrames={A_SCENES.cta}>
          <CTA code={PROMO_CODES.VersionA} />
        </Series.Sequence>
      </Series>
      {showSafeZones && <SafeZoneOverlay />}
    </FontGate>
    <Music file={MUSIC.VersionA.file} volume={MUSIC.VersionA.volume} duration={A_DURATION} />
  </AbsoluteFill>
);
