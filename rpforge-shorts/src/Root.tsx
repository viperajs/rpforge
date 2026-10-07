import React from 'react';
import {Composition} from 'remotion';
import {VIDEO} from './theme';
import {A_DURATION, VersionA} from './versionA/VersionA';
import {B_DURATION, VersionB} from './versionB/VersionB';

// Two cuts of the same offer for an A/B test. Copy and prices: src/config.ts.
// `showSafeZones: true` (Studio props panel, or --props) shades the areas
// platform UI covers.
export const RemotionRoot: React.FC = () => (
  <>
    <Composition
      id="VersionA"
      component={VersionA}
      durationInFrames={A_DURATION}
      fps={VIDEO.fps}
      width={VIDEO.width}
      height={VIDEO.height}
      defaultProps={{showSafeZones: false}}
    />
    <Composition
      id="VersionB"
      component={VersionB}
      durationInFrames={B_DURATION}
      fps={VIDEO.fps}
      width={VIDEO.width}
      height={VIDEO.height}
      defaultProps={{showSafeZones: false}}
    />
  </>
);
