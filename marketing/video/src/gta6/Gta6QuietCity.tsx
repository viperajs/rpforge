// "GTA 6 is out. Your FiveM city just went quiet." — 20 s, 1080 x 1920, 30 fps.
import React from 'react';
import {AbsoluteFill, Audio, Sequence, interpolate, useCurrentFrame} from 'remotion';
import {optionalAsset} from '../assets';
import {City} from '../components/City';
import {SafeAreaGuide} from '../components/SafeAreaGuide';
import {loadFonts} from '../fonts';
import {COLORS} from '../theme';
import {PLAN_RECORDING, SCENES, VOICE_OVER} from './copy';
import {EndScene, FilesScene, HookScene, JobScene, PlanScene, PlayersScene} from './scenes';

loadFonts();

export type ShortProps = {
  // Review only: tint the parts of the frame Shorts covers with its own UI.
  showSafeArea: boolean;
};

const clamp = {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'} as const;

// The city is one layer under the whole short: sharp for the hook, then out of
// focus and darker behind the cards, darkest behind the end card.
const Backdrop: React.FC = () => {
  const frame = useCurrentFrame();
  const back = interpolate(frame, [SCENES.players.from - 6, SCENES.players.from + 8], [0, 1], clamp);
  const end = interpolate(frame, [SCENES.end.from - 4, SCENES.end.from + 8], [0, 1], clamp);
  const push = 1 + 0.05 * Math.min(1, frame / SCENES.hook.duration) + 0.05 * (frame / 600) + 0.04 * back;
  return (
    <AbsoluteFill style={{background: COLORS.bg}}>
      <AbsoluteFill
        style={{
          transform: `scale(${push})`,
          transformOrigin: '50% 61.5%',
          filter: back > 0 ? `blur(${back * 9}px)` : undefined,
        }}
      >
        <City frame={frame} />
      </AbsoluteFill>
      <AbsoluteFill
        style={{
          background:
            'linear-gradient(180deg, rgba(4, 5, 13, 0.55) 0%, rgba(4, 5, 13, 0) 22%, rgba(4, 5, 13, 0) 70%, rgba(4, 5, 13, 0.6) 100%)',
        }}
      />
      <AbsoluteFill style={{background: `rgba(7, 7, 11, ${0.56 * back + 0.26 * end})`}} />
    </AbsoluteFill>
  );
};

export const Gta6QuietCity: React.FC<ShortProps> = ({showSafeArea}) => {
  const voiceOver = optionalAsset(VOICE_OVER);
  const recording = optionalAsset(PLAN_RECORDING);
  return (
    <AbsoluteFill style={{background: COLORS.bg}}>
      <Backdrop />
      <Sequence from={SCENES.hook.from} durationInFrames={SCENES.hook.duration}>
        <HookScene duration={SCENES.hook.duration} />
      </Sequence>
      <Sequence from={SCENES.players.from} durationInFrames={SCENES.players.duration}>
        <PlayersScene duration={SCENES.players.duration} />
      </Sequence>
      <Sequence from={SCENES.job.from} durationInFrames={SCENES.job.duration}>
        <JobScene duration={SCENES.job.duration} />
      </Sequence>
      <Sequence from={SCENES.plan.from} durationInFrames={SCENES.plan.duration}>
        <PlanScene duration={SCENES.plan.duration} recording={recording} />
      </Sequence>
      <Sequence from={SCENES.files.from} durationInFrames={SCENES.files.duration}>
        <FilesScene duration={SCENES.files.duration} />
      </Sequence>
      <Sequence from={SCENES.end.from} durationInFrames={SCENES.end.duration}>
        <EndScene />
      </Sequence>
      {voiceOver ? <Audio src={voiceOver} /> : null}
      {showSafeArea ? <SafeAreaGuide /> : null}
    </AbsoluteFill>
  );
};
