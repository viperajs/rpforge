import {AbsoluteFill, Sequence} from 'remotion';
import {Background} from './Background';
import {loadFonts} from './fonts';
import {ChecksScene} from './scenes/ChecksScene';
import {CodeScene} from './scenes/CodeScene';
import {FrameworksScene} from './scenes/FrameworksScene';
import {OutroScene} from './scenes/OutroScene';
import {PromptScene} from './scenes/PromptScene';
import {TitleScene} from './scenes/TitleScene';

loadFonts();

// [from, duration] at 30 fps — 600 frames, 20 s.
const SCENES = [
  [0, 60, TitleScene],
  [60, 120, PromptScene],
  [180, 150, CodeScene],
  [330, 120, ChecksScene],
  [450, 90, FrameworksScene],
  [540, 60, OutroScene],
] as const;

export const Promo: React.FC = () => (
  <AbsoluteFill>
    <Background />
    {SCENES.map(([from, duration, Scene]) => (
      <Sequence key={from} from={from} durationInFrames={duration}>
        <Scene duration={duration} />
      </Sequence>
    ))}
  </AbsoluteFill>
);
