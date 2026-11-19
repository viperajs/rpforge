// "GTA 6 is out. Your FiveM city just went quiet." — 20 s, 1080 x 1920, 30 fps.
import React from 'react';
import {AbsoluteFill, Audio, Sequence, interpolate, useCurrentFrame} from 'remotion';
import {optionalAsset} from '../assets';
import {City, type CityTimes} from '../components/City';
import {Embers, shake} from '../components/fx';
import {SafeAreaGuide} from '../components/SafeAreaGuide';
import {loadFonts} from '../fonts';
import {COLORS} from '../theme';
import {DURATION, PLAN_RECORDING, SCENES, VOICE_OVER} from './copy';
import {EndScene, FilesScene, HookScene, JobScene, PlanScene, PlayersScene, hookImpactFrame} from './scenes';

loadFonts();

export type ShortProps = {
  // Review only: tint the parts of the frame Shorts covers with its own UI.
  showSafeArea: boolean;
};

const clamp = {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'} as const;

// The windows go dark on "Not on PC." and come back on once the job ships.
const CITY_TIMES: CityTimes = {
  blackoutAt: SCENES.hook.from + hookImpactFrame(SCENES.hook.from),
  relightFrom: SCENES.job.from,
  relightTo: SCENES.end.from + 20,
};

const CUTS = [SCENES.players.from, SCENES.job.from, SCENES.plan.from, SCENES.files.from, SCENES.end.from];

// The city is one layer under the whole short. The camera pushes down the
// empty street for the hook; behind the cards the city is out of focus and
// darker, and every cut gives it a small kick.
const Backdrop: React.FC = () => {
  const frame = useCurrentFrame();
  const back = interpolate(frame, [SCENES.players.from - 6, SCENES.players.from + 8], [0, 1], clamp);
  const end = interpolate(frame, [SCENES.end.from - 4, SCENES.end.from + 10], [0, 1], clamp);
  const hook = Math.min(1, frame / SCENES.hook.duration);
  const push = 0.72 * (1 - Math.pow(1 - hook, 2)) + 0.28 * (frame / DURATION);
  const kick = CUTS.reduce((sum, cut) => (frame >= cut ? sum + Math.exp(-(frame - cut) / 5) * 0.035 : sum), 0);
  const jolt = shake(frame, CITY_TIMES.blackoutAt, 14, 12);
  return (
    <AbsoluteFill style={{background: COLORS.bg}}>
      <AbsoluteFill
        style={{
          transform: `translate(${jolt.x}px, ${jolt.y}px) scale(${1.04 + 0.05 * back + kick})`,
          transformOrigin: '50% 61.5%',
          filter: back > 0 ? `blur(${back * (9 - 3 * end)}px)` : undefined,
        }}
      >
        <City frame={frame} times={CITY_TIMES} push={push} sway={Math.sin(frame / 80) * 0.5} />
      </AbsoluteFill>
      <AbsoluteFill
        style={{
          background:
            'linear-gradient(180deg, rgba(4, 5, 13, 0.55) 0%, rgba(4, 5, 13, 0) 22%, rgba(4, 5, 13, 0) 70%, rgba(4, 5, 13, 0.6) 100%)',
        }}
      />
      <AbsoluteFill style={{background: `rgba(7, 7, 11, ${0.52 * back + 0.14 * end})`}} />
    </AbsoluteFill>
  );
};

// Embers start to rise when the job ships and fill the end card.
const Forge: React.FC = () => {
  const frame = useCurrentFrame();
  const amount =
    interpolate(frame, [SCENES.job.from, SCENES.job.from + 24], [0, 0.5], clamp) +
    interpolate(frame, [SCENES.end.from, SCENES.end.from + 12], [0, 0.5], clamp);
  return <Embers amount={amount} />;
};

export const Gta6QuietCity: React.FC<ShortProps> = ({showSafeArea}) => {
  const voiceOver = optionalAsset(VOICE_OVER);
  const recording = optionalAsset(PLAN_RECORDING);
  return (
    <AbsoluteFill style={{background: COLORS.bg}}>
      <Backdrop />
      <Forge />
      <Sequence from={SCENES.hook.from} durationInFrames={SCENES.hook.duration}>
        <HookScene {...SCENES.hook} />
      </Sequence>
      <Sequence from={SCENES.players.from} durationInFrames={SCENES.players.duration}>
        <PlayersScene {...SCENES.players} />
      </Sequence>
      <Sequence from={SCENES.job.from} durationInFrames={SCENES.job.duration}>
        <JobScene {...SCENES.job} />
      </Sequence>
      <Sequence from={SCENES.plan.from} durationInFrames={SCENES.plan.duration}>
        <PlanScene {...SCENES.plan} recording={recording} />
      </Sequence>
      <Sequence from={SCENES.files.from} durationInFrames={SCENES.files.duration}>
        <FilesScene {...SCENES.files} />
      </Sequence>
      <Sequence from={SCENES.end.from} durationInFrames={SCENES.end.duration}>
        <EndScene />
      </Sequence>
      {voiceOver ? <Audio src={voiceOver} /> : null}
      {showSafeArea ? <SafeAreaGuide /> : null}
    </AbsoluteFill>
  );
};
