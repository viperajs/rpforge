import { Composition } from 'remotion';
import { Video } from './Video';
import { FPS, FRAMES, H, W } from './theme';

export function Root() {
  return (
    <Composition
      id="UnawareShort15"
      component={Video}
      width={W}
      height={H}
      fps={FPS}
      durationInFrames={FRAMES}
      defaultProps={{ guides: false, audio: false }}
    />
  );
}
