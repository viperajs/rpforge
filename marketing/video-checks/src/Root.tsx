import {Composition} from 'remotion';
import {Promo} from './Promo';
import {FPS, TOTAL} from './time';

export const RemotionRoot: React.FC = () => (
  <>
    <Composition id="Square" component={Promo} durationInFrames={TOTAL} fps={FPS} width={1080} height={1080} />
    <Composition id="Reels" component={Promo} durationInFrames={TOTAL} fps={FPS} width={1080} height={1920} />
  </>
);
