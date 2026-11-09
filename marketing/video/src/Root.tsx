import React from 'react';
import { CalculateMetadataFunction, Composition, staticFile } from 'remotion';
import './fonts';
import { Video } from './Video';
import { LAYOUT, type Format } from './layout';
import { FPS, buildTimeline } from './timeline.mjs';
import type { VideoProps } from './types';

const PLACEHOLDER: VideoProps = {
  timing: { source: null, lines: [] },
  meta: null as unknown as VideoProps['meta'],
  sfx: false,
};

// Duration comes from the voiceover: public/audio/timing.json (npm run vo)
// and the footage rectangles from public/shots/meta.json (npm run shots).
const calculateMetadata: CalculateMetadataFunction<VideoProps> = async ({ props }) => {
  const [timing, meta] = await Promise.all([
    fetch(staticFile('audio/timing.json')).then((r) => r.json()),
    fetch(staticFile('shots/meta.json')).then((r) => r.json()),
  ]);
  const sfx = await fetch(staticFile('sfx/whoosh.wav'), { method: 'HEAD' }).then((r) => r.ok).catch(() => false);
  const { durationInFrames } = buildTimeline(timing, FPS);
  return { durationInFrames, props: { ...props, timing, meta, sfx } };
};

function comp(id: string, format: Format) {
  const L = LAYOUT[format];
  return (
    <Composition
      id={id}
      component={Video as React.FC<VideoProps>}
      width={L.width}
      height={L.height}
      fps={FPS}
      durationInFrames={30 * 34}
      defaultProps={{ ...PLACEHOLDER, format } as VideoProps & { format: Format }}
      calculateMetadata={calculateMetadata}
    />
  );
}

export const Root: React.FC = () => (
  <>
    {comp('Checker-9x16', '9x16')}
    {comp('Checker-16x9', '16x9')}
  </>
);
