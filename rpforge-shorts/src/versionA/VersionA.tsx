import React from 'react';
import {AbsoluteFill, Series} from 'remotion';
import {Background} from '../components/Background';
import {CTA} from '../components/CTA';
import {SafeZoneOverlay, Scene} from '../components/Layout';
import {Music} from '../components/Music';
import {Voiceover} from '../components/Voiceover';
import {PROMO_CODES} from '../config';
import {FontGate} from '../fonts';
import {A_SCENES} from '../timeline';
import {FixA} from './Fix';
import {HookA} from './Hook';
import {OfferA} from './Offer';
import {PainA} from './Pain';

export {A_SCENES, A_DURATION} from '../timeline';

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
    <Voiceover version="VersionA" />
    <Music version="VersionA" />
  </AbsoluteFill>
);
