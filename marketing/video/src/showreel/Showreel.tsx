import React from 'react';
import { AbsoluteFill, Audio, Sequence, staticFile } from 'remotion';
import { FPS, buildTimeline } from '../timeline.mjs';
import { LAYOUT, type Format } from '../layout';
import { C } from '../theme';
import type { VideoProps } from '../types';
import { Captions } from '../components/Captions';
import { Backdrop, Grain, Vignette } from '../components/Fx';
import { Particles, Shockwave, Streaks } from '../components/Burst';
import type { SceneProps } from '../Video';
import { Slam } from './Slam';
import { Drop } from './Drop';
import { Scan } from './Scan';
import { Burst } from './Burst';
import { Stamp } from './Stamp';

const SCENES: Record<number, React.FC<SceneProps>> = { 1: Slam, 2: Drop, 3: Scan, 4: Burst, 5: Stamp };
// Which scenes carry the caption as big centred type instead of the lower bar.
const HERO = new Set([1, 5]);

/** The 15-second showreel cut: five scenes, every cut with a shockwave,
 * sparks and streaks, the same real footage and the same honesty rules. */
export const Showreel: React.FC<VideoProps & { format: Format }> = ({ timing, meta, sfx, format }) => {
  const L = LAYOUT[format];
  if (!meta || !timing.lines.length) {
    return <AbsoluteFill style={{ background: C.bg, color: C.muted, justifyContent: 'center', alignItems: 'center', fontFamily: 'sans-serif', fontSize: 32 }}>
      Run `npm run shots` and `npm run vo -- --set showreel` first.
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
          <Sequence key={scene.id} from={scene.from} durationInFrames={scene.durationInFrames} name={`Showreel ${scene.id}`}>
            <Audio src={staticFile(scene.file)} />
            {sfx && i > 0 && <Audio src={staticFile('sfx/whoosh.wav')} volume={0.22} />}
            <SceneComp scene={scene} format={format} shots={shots} sfx={sfx} />
            {i > 0 && <Streaks at={0} width={L.width} height={L.height} />}
            {i > 0 && <Particles at={0} cx={L.width / 2} cy={L.height / 2} />}
            {i > 0 && <Shockwave at={0} cx={L.width / 2} cy={L.height / 2} size={Math.min(L.width, L.height) * 1.1} />}
            <Captions text={scene.text} seconds={scene.seconds} format={format} hero={HERO.has(scene.id)} />
          </Sequence>
        );
      })}
      <Vignette />
      <Grain />
    </AbsoluteFill>
  );
};
