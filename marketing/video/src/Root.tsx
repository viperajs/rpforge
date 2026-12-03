import './fonts';
import './styles';
import { Composition } from 'remotion';
import { Explainer, TOTAL_FRAMES } from './Video';
import { Cover } from './Cover';
import { FPS, SIZES } from './lib/format';

export function Root() {
  return (
    <>
      <Composition id="Explainer-9x16" component={Explainer} fps={FPS} durationInFrames={TOTAL_FRAMES} {...SIZES.portrait} />
      <Composition id="Explainer-16x9" component={Explainer} fps={FPS} durationInFrames={TOTAL_FRAMES} {...SIZES.landscape} />
      <Composition id="Cover-9x16" component={Cover} fps={FPS} durationInFrames={1} {...SIZES.portrait} />
      <Composition id="Cover-16x9" component={Cover} fps={FPS} durationInFrames={1} {...SIZES.landscape} />
    </>
  );
}
