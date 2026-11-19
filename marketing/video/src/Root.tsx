import React from 'react';
import {Composition, Still} from 'remotion';
import {DURATION, FPS} from './gta6/copy';
import {Gta6QuietCity} from './gta6/Gta6QuietCity';
import {Gta6QuietCityThumb} from './gta6/Thumbnail';
import {HEIGHT, WIDTH} from './theme';

export const Root: React.FC = () => (
  <>
    <Composition
      id="Gta6QuietCity"
      component={Gta6QuietCity}
      width={WIDTH}
      height={HEIGHT}
      fps={FPS}
      durationInFrames={DURATION}
      defaultProps={{showSafeArea: false}}
    />
    <Still
      id="Gta6QuietCityThumb"
      component={Gta6QuietCityThumb}
      width={WIDTH}
      height={HEIGHT}
      defaultProps={{showSafeArea: false}}
    />
  </>
);
