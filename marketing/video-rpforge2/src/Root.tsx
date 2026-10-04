import {Composition} from 'remotion';
import {Promo} from './Promo';

export const FPS = 30;
export const DURATION = 600;

export const RemotionRoot: React.FC = () => (
  <>
    <Composition id="Square" component={Promo} durationInFrames={DURATION} fps={FPS} width={1080} height={1080} />
    <Composition id="Reels" component={Promo} durationInFrames={DURATION} fps={FPS} width={1080} height={1920} />
  </>
);
