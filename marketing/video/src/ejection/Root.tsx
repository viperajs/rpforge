import { Composition } from 'remotion';
import { Short } from './Short';
import { DURATION, FPS } from './timing';

export const EjectionRoot: React.FC = () => (
  <>
    <Composition id="EjectionShort" component={Short} width={1080} height={1920} fps={FPS} durationInFrames={Math.round(DURATION * FPS)} />
    <Composition id="EjectionShortWide" component={Short} width={1920} height={1080} fps={FPS} durationInFrames={Math.round(DURATION * FPS)} />
  </>
);
