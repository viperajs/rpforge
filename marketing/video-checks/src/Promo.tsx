import {AbsoluteFill, Audio, Sequence, staticFile} from 'remotion';
import {loadFonts} from './fonts';
import {Catches} from './scenes/Catches';
import {Compile} from './scenes/Compile';
import {End} from './scenes/End';
import {Fixed} from './scenes/Fixed';
import {Hook} from './scenes/Hook';
import {Pillars} from './scenes/Pillars';
import {Report} from './scenes/Report';
import {Scan} from './scenes/Scan';
import {Send} from './scenes/Send';
import type {SceneProps} from './scenes/types';
import {Background, Flash, type Move} from './Stage';
import {fr, SCENES, type SceneId} from './time';

loadFonts();

const SCENE: Record<SceneId, [React.FC<SceneProps>, Move, Move]> = {
  hook: [Hook, 'none', 'none'],          // hard cut into the first drop
  pillars: [Pillars, 'punch', 'whip'],
  compile: [Compile, 'whip', 'whip'],
  scan: [Scan, 'whip', 'whip'],
  catches: [Catches, 'whip', 'whip'],
  send: [Send, 'whip', 'none'],          // breakdown, then hard cut into the second drop
  fixed: [Fixed, 'punch', 'whip'],
  report: [Report, 'whip', 'none'],
  end: [End, 'punch', 'none'],
};

export const Promo: React.FC = () => (
  <AbsoluteFill>
    <Background />
    {SCENES.map(([id, beat, beats]) => {
      const [Scene, enter, exit] = SCENE[id];
      return (
        <Sequence key={id} from={fr(beat)} durationInFrames={fr(beats)}>
          <Scene dur={fr(beats)} enter={enter} exit={exit} />
        </Sequence>
      );
    })}
    <Flash />
    <Audio src={staticFile('soundtrack.wav')} />
  </AbsoluteFill>
);
