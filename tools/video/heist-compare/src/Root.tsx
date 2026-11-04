import React from 'react';
import { Composition } from 'remotion';
import { Comparison } from './Comparison';
import { Short } from './Short';
import { DURATION, FPS, SHORT_DURATION } from './timeline';

export const RemotionRoot: React.FC = () => (
  <>
    <Composition id="Landscape" component={Comparison} durationInFrames={DURATION} fps={FPS} width={1920} height={1080} defaultProps={{ vertical: false }} />
    <Composition id="Vertical" component={Comparison} durationInFrames={DURATION} fps={FPS} width={1080} height={1920} defaultProps={{ vertical: true }} />
    <Composition id="Short" component={Short} durationInFrames={SHORT_DURATION} fps={FPS} width={1080} height={1920} />
  </>
);
