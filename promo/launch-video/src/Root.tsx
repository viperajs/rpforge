import React from 'react';
import {Composition} from 'remotion';
import {VIDEO} from './brand';
import './fonts';
import {LaunchVideo} from './LaunchVideo';

export const RemotionRoot: React.FC = () => (
  <Composition
    id="LaunchVideo"
    component={LaunchVideo}
    width={VIDEO.width}
    height={VIDEO.height}
    fps={VIDEO.fps}
    durationInFrames={VIDEO.durationInFrames}
  />
);
