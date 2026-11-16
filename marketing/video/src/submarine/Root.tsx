import { Composition } from 'remotion';
import { Short } from './Short';
import { DURATION, FPS } from './timing';

export const SubmarineRoot: React.FC = () => (
  <>
    <Composition id="SubmarineShort" component={Short} width={1080} height={1920} fps={FPS} durationInFrames={Math.round(DURATION * FPS)} />
    <Composition id="SubmarineShortWide" component={Short} width={1920} height={1080} fps={FPS} durationInFrames={Math.round(DURATION * FPS)} />
  </>
);
