import React from 'react';
import { AbsoluteFill, Audio, Sequence, staticFile } from 'remotion';
import { FPS, buildTimeline } from './timeline.mjs';
import { LAYOUT, type Format } from './layout';
import { C } from './theme';
import type { Scene, VideoProps } from './types';
import { Captions } from './components/Captions';
import { Backdrop, Grain, Vignette } from './components/Fx';
import { Hook } from './scenes/Hook';
import { Paste } from './scenes/Paste';
import { Results } from './scenes/Results';
import { Mistakes } from './scenes/Mistakes';
import { Frameworks } from './scenes/Frameworks';
import { Jobs } from './scenes/Jobs';
import { EndCard } from './scenes/EndCard';

export type SceneProps = { scene: Scene; format: Format; shots: VideoProps['meta']['mobile']; sfx: boolean };

const SCENES: Record<number, React.FC<SceneProps>> = {
  1: Hook, 2: Paste, 3: Results, 4: Mistakes, 5: Frameworks, 6: Jobs, 7: EndCard,
};

export const Video: React.FC<VideoProps & { format: Format }> = ({ timing, meta, sfx, format }) => {
  const L = LAYOUT[format];
  if (!meta || !timing.lines.length) {
    return <AbsoluteFill style={{ background: C.bg, color: C.muted, justifyContent: 'center', alignItems: 'center', fontFamily: 'sans-serif', fontSize: 32 }}>
      Run `npm run shots` and `npm run vo` first.
    </AbsoluteFill>;
  }
  const { scenes } = buildTimeline(timing, FPS);
  const shots = meta[L.metaKey];
  return (
    <AbsoluteFill style={{ background: C.bg }}>
      <Backdrop />
      {scenes.map((scene, i) => {
        const SceneComp = SCENES[scene.id];
        return (
          <Sequence key={scene.id} from={scene.from} durationInFrames={scene.durationInFrames} name={`Scene ${scene.id}`}>
            <Audio src={staticFile(scene.file)} />
            {sfx && i > 0 && <Audio src={staticFile('sfx/whoosh.wav')} volume={0.16} />}
            <SceneComp scene={scene} format={format} shots={shots} sfx={sfx} />
            <Captions text={scene.text} seconds={scene.seconds} format={format} />
          </Sequence>
        );
      })}
      <Vignette />
      <Grain />
    </AbsoluteFill>
  );
};
