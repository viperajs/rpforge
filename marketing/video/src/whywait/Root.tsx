import { Composition } from 'remotion';
import { Ad } from './Ad';
import { DURATION, FPS, type Variant } from './timing';

const frames = Math.round(DURATION * FPS);
const sizes = { '': [1080, 1920], Wide: [1920, 1080] } as const;
const variants: [string, Variant][] = [['WhyWait', 'coming'], ['WhyWaitLaunch', 'here']];

/** WhyWait / WhyWaitWide say "GTA 6 is coming"; WhyWaitLaunch / WhyWaitLaunchWide "GTA 6 is here". */
export const WhyWaitRoot: React.FC = () => (
  <>
    {variants.flatMap(([id, variant]) => Object.entries(sizes).map(([suffix, [width, height]]) => (
      <Composition key={id + suffix} id={id + suffix} component={Ad} defaultProps={{ variant }} width={width} height={height} fps={FPS} durationInFrames={frames} />
    )))}
  </>
);
