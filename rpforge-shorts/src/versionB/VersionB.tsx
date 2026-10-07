import React from 'react';
import {AbsoluteFill, Series} from 'remotion';
import {Background} from '../components/Background';
import {CTA} from '../components/CTA';
import {SafeZoneOverlay, Scene} from '../components/Layout';
import {Music} from '../components/Music';
import {MUSIC, PROMO_CODES} from '../config';
import {FontGate} from '../fonts';
import {sec} from '../lib/anim';
import type {VersionProps} from '../versionA/VersionA';
import {BuilderCardB} from './BuilderCard';
import {CreditListB} from './CreditList';
import {HookB} from './Hook';
import {NoSubscriptionB} from './NoSubscription';

/** Version B — "Price-first / speed". Scene lengths in frames. */
export const B_SCENES = {
  hook: sec(2),
  list: sec(13),
  noSubscription: sec(7),
  builder: sec(5),
  cta: sec(3),
};
export const B_DURATION = Object.values(B_SCENES).reduce((a, b) => a + b, 0);

export const VersionB: React.FC<VersionProps> = ({showSafeZones}) => (
  <AbsoluteFill>
    <FontGate>
      <Background glowY={0.5} />
      <Series>
        {/* Hard cuts throughout: this cut is about pace. */}
        <Series.Sequence durationInFrames={B_SCENES.hook}>
          <HookB />
        </Series.Sequence>
        <Series.Sequence durationInFrames={B_SCENES.list}>
          <Scene duration={B_SCENES.list} exit={6}>
            <CreditListB />
          </Scene>
        </Series.Sequence>
        <Series.Sequence durationInFrames={B_SCENES.noSubscription}>
          <Scene duration={B_SCENES.noSubscription} exit={6}>
            <NoSubscriptionB duration={B_SCENES.noSubscription} />
          </Scene>
        </Series.Sequence>
        <Series.Sequence durationInFrames={B_SCENES.builder}>
          <Scene duration={B_SCENES.builder} exit={6}>
            <BuilderCardB duration={B_SCENES.builder} />
          </Scene>
        </Series.Sequence>
        <Series.Sequence durationInFrames={B_SCENES.cta}>
          <CTA code={PROMO_CODES.VersionB} />
        </Series.Sequence>
      </Series>
      {showSafeZones && <SafeZoneOverlay />}
    </FontGate>
    <Music file={MUSIC.VersionB.file} volume={MUSIC.VersionB.volume} duration={B_DURATION} />
  </AbsoluteFill>
);
