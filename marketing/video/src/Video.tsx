// The explainer: the forge's room, each chapter's shot with its camera move,
// the mascot on top of them (it keeps its place while the world whips past),
// and the captions over everything. One composition, two cuts: every scene
// lays out from useLayout(), which reads the composition's size.
import { useMemo } from 'react';
import { AbsoluteFill, useCurrentFrame } from 'remotion';
import script from './data/vo-script.json';
import vo from './data/vo-alignment.json';
import { buildTimeline, type Chapter } from './lib/timeline';
import { beats, type Beats } from './lib/beats';
import { FPS, CAPTION_CHARS } from './lib/format';
import { useLayout, type Layout } from './lib/layout';
import { blendPose, pose, type Step } from './lib/choreo';
import { clamp, ramp } from './lib/anim';
import { interpolate } from 'remotion';
import { Background, OVERLAP, Shot, type Move } from './components/Stage';
import { CaptionBand, Captions } from './components/Fx';
import { Mascot, type Pose } from './components/Mascot';
import { ChapterTitle, type SceneProps } from './scenes/common';
import { Probe } from './lib/focus';
import { Problem, problemSteps } from './scenes/Problem';
import { Reveal, revealSteps } from './scenes/Reveal';
import { Build, buildSteps } from './scenes/Build';
import { Screenshot, screenshotSteps } from './scenes/Screenshot';
import { Fix, fixSteps } from './scenes/Fix';
import { Convert, convertSteps } from './scenes/Convert';
import { Trust, trustSteps } from './scenes/Trust';
import { Checker, checkerSteps } from './scenes/Checker';
import { End, endSteps } from './scenes/End';

/** Chapters that open with their title (it slams in over the scene, then parks as an eyebrow). */
const TITLED = new Set(['build', 'screenshot', 'fix', 'convert', 'trust', 'checker']);

type Steps = (B: Beats, L: Layout) => { start: { x: number; y: number; scale: number; facing: 1 | -1 }; steps: Step[] };

const SCENES: Record<string, {
  Scene: (p: SceneProps) => JSX.Element | null;
  steps: Steps;
  enter: Move; exit: Move;
  drift?: { rx?: [number, number]; ry?: [number, number]; scale?: [number, number] };
}> = {
  problem: { Scene: Problem, steps: problemSteps, enter: 'fade', exit: 'collapse', drift: { scale: [1.04, 1] } },
  reveal: { Scene: Reveal, steps: revealSteps, enter: 'fade', exit: 'zoomIn', drift: { scale: [0.98, 1.03] } },
  build: { Scene: Build, steps: buildSteps, enter: 'zoomIn', exit: 'whipLeft', drift: { ry: [-2.5, 2.5], rx: [1.5, -1] } },
  screenshot: { Scene: Screenshot, steps: screenshotSteps, enter: 'whipLeft', exit: 'whipLeft', drift: { ry: [2.5, -2], scale: [1, 1.02] } },
  fix: { Scene: Fix, steps: fixSteps, enter: 'whipLeft', exit: 'whipUp', drift: { ry: [-2, 2], rx: [1, -1] } },
  convert: { Scene: Convert, steps: convertSteps, enter: 'whipUp', exit: 'whipLeft', drift: { scale: [1, 1.04] } },
  trust: { Scene: Trust, steps: trustSteps, enter: 'whipLeft', exit: 'whipLeft', drift: { ry: [2, -2] } },
  checker: { Scene: Checker, steps: checkerSteps, enter: 'whipLeft', exit: 'zoomOut', drift: { ry: [-2, 2], scale: [1, 1.02] } },
  end: { Scene: End, steps: endSteps, enter: 'zoomOut', exit: 'none', drift: { scale: [1, 1.03] } },
};

/** The timeline for a cut (captions are broken to its width). */
export function useTimeline(captionChars: number) {
  return useMemo(() => buildTimeline(script.chapters, vo.alignment, FPS, captionChars), [captionChars]);
}

export const TOTAL_FRAMES = buildTimeline(script.chapters, vo.alignment, FPS, CAPTION_CHARS.portrait).total;

function mascotPose(frame: number, chapters: Chapter[], B: Beats, L: Layout): Pose {
  const poseIn = (c: Chapter, f: number) => {
    const { start, steps } = SCENES[c.id].steps(B, L);
    return pose(f, start, steps);
  };
  // The hand-over between two chapters: a hop from where it was to where it goes.
  for (const c of chapters) {
    if (c.index === 0) continue;
    if (frame >= c.from - OVERLAP && frame < c.from + OVERLAP + 1) {
      const prev = chapters[c.index - 1];
      const a = poseIn(prev, c.from - OVERLAP);
      const b = poseIn(c, c.from + OVERLAP + 1);
      return blendPose(a, b, (frame - (c.from - OVERLAP)) / (2 * OVERLAP + 1));
    }
  }
  const owner = chapters.find((c) => frame >= c.from && frame < c.from + c.duration) ?? chapters[chapters.length - 1];
  return poseIn(owner, frame);
}

export function Explainer() {
  const frame = useCurrentFrame();
  const L = useLayout();
  const tl = useTimeline(L.captionChars);
  const B = useMemo(() => beats(tl), [tl]);
  const owner = tl.chapters.find((c) => frame >= c.from && frame < c.from + c.duration) ?? tl.chapters[tl.chapters.length - 1];

  const heat = owner.id === 'reveal'
    ? interpolate(frame, [B.reveal.hit - 2, B.reveal.hit + 2, B.reveal.end], [0.2, 1, 0.55], clamp)
    : owner.id === 'end' ? 0.6 : owner.id === 'problem' ? 0.05 : 0.3;
  const tint = owner.id === 'problem' ? 1 - ramp(frame, B.problem.end - 10, B.problem.end) : 0;
  const pan = frame * 1.4 + owner.index * 260;
  const mp = mascotPose(frame, tl.chapters, B, L);
  const centred = owner.id === 'reveal' || owner.id === 'end' || L.portrait;
  const captionX = centred ? L.width / 2 : 1180;
  // The mascot fades with the collapse into the forge and comes back out of it.
  const mascotOpacity = interpolate(frame, [B.problem.end - 6, B.problem.end + 2, B.problem.end + 10], [1, 0, 1], clamp);

  return (
    <AbsoluteFill className="video-root">
      <Background frame={frame} heat={heat} tint={tint} pan={pan} />
      {tl.chapters.map((ch, i) => {
        const start = ch.from - OVERLAP;
        const end = ch.from + ch.duration + OVERLAP;
        if (frame < (i === 0 ? 0 : start) || frame >= end) return null;
        const S = SCENES[ch.id];
        return (
          <Shot key={ch.id} frame={frame - start} enter={S.enter} exit={S.exit} duration={ch.duration} drift={S.drift}>
            <S.Scene frame={frame} tl={tl} B={B} L={L} ch={ch} />
            {TITLED.has(ch.id) && <ChapterTitle frame={frame} from={ch.from} title={ch.title} L={L} />}
          </Shot>
        );
      })}
      <div style={{ position: 'absolute', inset: 0, opacity: mascotOpacity }}>
        <Mascot pose={mp} frame={frame} mouth={tl.mouth} mouthFrame={frame} />
      </div>
      <CaptionBand y={L.captionY} height={L.portrait ? 190 : 120} opacity={0.9} />
      <Captions frame={frame} tl={tl} x={captionX} y={L.captionY} size={L.captionSize} maxWidth={L.portrait ? 960 : 1100} />
      <Probe frame={frame} />
    </AbsoluteFill>
  );
}
