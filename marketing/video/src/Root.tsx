import { Composition } from 'remotion';
import { Short } from './Short';
import { DURATION, FPS } from './timing';

export const RemotionRoot: React.FC = () => (
  <>
    <Composition id="ForgeShort" component={Short} width={1080} height={1920} fps={FPS} durationInFrames={Math.round(DURATION * FPS)} />
    <Composition id="ForgeShortWide" component={Short} width={1920} height={1080} fps={FPS} durationInFrames={Math.round(DURATION * FPS)} />
  </>
);
