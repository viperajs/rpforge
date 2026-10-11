import React from 'react';
import {AbsoluteFill, getStaticFiles, Html5Audio, staticFile, useCurrentFrame} from 'remotion';
import {C} from './brand';
import {Backdrop} from './components/Backdrop';
import {MotionBlur} from './components/MotionBlur';
import {Plane} from './components/Plane';
import {ANCHOR, type Cam, evalCamera, projectPlane, type Vec3} from './lib/camera';
import {EASE, clamp, jolt, progress, ramp} from './lib/motion';
import {Composer} from './scenes/Composer';
import {EndCard} from './scenes/EndCard';
import {Hook} from './scenes/Hook';
import {PriceList} from './scenes/PriceList';
import {T} from './beats';
import {CAM_MOVES, CAM_START, PLANES} from './timeline';

const cameraAt = (frame: number): Cam => {
  const cam = evalCamera(frame, CAM_START, CAM_MOVES);
  // The hook's full stop lands hard enough to nudge the camera.
  cam.y += jolt(frame, T.hookToken, 5);
  return cam;
};

// Screen-space speed (px/frame) of whatever the camera is looking at.
const cameraSpeed = (frame: number) => {
  const a = cameraAt(frame - 0.5);
  const b = cameraAt(frame + 0.5);
  let max = 0;
  for (const p of Object.values(PLANES) as Vec3[]) {
    const pa = projectPlane(p, a);
    const pb = projectPlane(p, b);
    if (pa.d < 260 || pb.d < 260) continue;
    for (const [u, v] of [[0, 0], [1080, 1920], [ANCHOR.x, ANCHOR.y]]) {
      const ax = pa.dx + (u - ANCHOR.x) * pa.s;
      const ay = pa.dy + (v - ANCHOR.y) * pa.s;
      const bx = pb.dx + (u - ANCHOR.x) * pb.s;
      const by = pb.dy + (v - ANCHOR.y) * pb.s;
      max = Math.max(max, Math.hypot(bx - ax, by - ay));
    }
  }
  return max + Math.abs(b.roll - a.roll) * 30;
};

// Windows where things inside a scene move fast even though the camera
// doesn't: [from, to, samples].
const LOCAL_BLUR: [number, number, number][] = [
  [-5, 26, 6], // hook letters rising
  [T.cursorIn, T.click, 10], // the pointer's flight
  [T.genStart - 4, T.genStart + 14, 4], // the file card rising
  [T.rowsStart - 14, T.rowsStart + 34, 4], // list rows sliding in
  [T.promise1, T.promise1 + 28, 6], // promise lines rising
  [T.cardIn, T.urlIn + 14, 12], // end card: the big price rising, logo parts, URL
];

const SHUTTER = 0.5; // 180°
const MAX_SAMPLES = 32;

/**
 * Enough samples that consecutive ones land ≤3px apart, so fast moves read
 * as a smear rather than a stack of echoes; still frames render once.
 */
const blurSamples = (frame: number) => {
  const v = cameraSpeed(frame);
  let n = v < 1.5 ? 1 : Math.min(MAX_SAMPLES, Math.max(2, Math.ceil((v * SHUTTER) / 3)));
  for (const [a, b, k] of LOCAL_BLUR) if (frame >= a && frame <= b) n = Math.max(n, k);
  return n;
};

const World: React.FC = () => {
  const frame = useCurrentFrame();
  const cam = cameraAt(frame);

  const layers: {key: string; plane: Vec3; opacity: number; blur?: number; node: React.ReactNode}[] = [
    {key: 'hook', plane: PLANES.hook, opacity: frame < T.fly[1] + 4 ? 1 : 0, node: <Hook frame={frame} />},
    {
      key: 'ui',
      plane: PLANES.ui,
      opacity: frame < T.whip[1] + 8 ? progress(frame, T.teaser, T.teaser + 8) : 0,
      node: <Composer frame={frame} />,
    },
    {
      key: 'list',
      plane: PLANES.list,
      // Rack focus: the list goes soft and dark as the promise sharpens over it.
      opacity: frame > T.whip[0] - 6 && frame < T.drop[1] + 2 ? 1 - ramp(frame, T.drop[0] + 2, T.drop[1], EASE.in) : 0,
      blur: 22 * ramp(frame, T.drop[0], T.drop[1], EASE.outSoft),
      node: <PriceList frame={frame} />,
    },
    {key: 'end', plane: PLANES.end, opacity: frame > T.drop[0] - 2 ? 1 : 0, node: <EndCard frame={frame} />},
  ];
  layers.sort((p, q) => projectPlane(q.plane, cam).d - projectPlane(p.plane, cam).d);

  return (
    <AbsoluteFill style={{transform: `rotate(${cam.roll}deg)`, transformOrigin: `${ANCHOR.x}px ${ANCHOR.y}px`}}>
      <Backdrop cam={cam} />
      {layers.map((l) => (
        <Plane key={l.key} plane={l.plane} cam={cam} opacity={clamp(l.opacity)} blur={l.blur}>
          {l.node}
        </Plane>
      ))}
    </AbsoluteFill>
  );
};

// Sound design is synthesised by `npm run sfx` (run automatically before
// studio and render). Without the file the video simply renders silent.
const HAS_SFX = getStaticFiles().some((f) => f.name === 'sfx.wav');

export const LaunchVideo: React.FC = () => {
  const frame = useCurrentFrame();
  return (
    <AbsoluteFill style={{background: C.bg}}>
      <MotionBlur samples={blurSamples(frame)} shutter={SHUTTER} background={C.bg}>
        <World />
      </MotionBlur>
      {/* Outside the blur: the blur renders its children many times over. */}
      {HAS_SFX && <Html5Audio src={staticFile('sfx.wav')} />}
    </AbsoluteFill>
  );
};
