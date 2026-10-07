import React from 'react';
import {Html5Audio, interpolate, staticFile} from 'remotion';
import {MUSIC} from '../config';
import {sec} from '../lib/anim';

/** The optional music bed: nothing when `file` is '', otherwise the track
 *  from public/ (or a URL), looped, faded in and out. */
export const Music: React.FC<{file: string; volume: number; duration: number}> = ({file, volume, duration}) => {
  if (!file) return null;
  const fadeIn = Math.max(1, sec(MUSIC.fadeInSeconds));
  const fadeOut = Math.max(1, sec(MUSIC.fadeOutSeconds));
  const src = /^https?:\/\//.test(file) ? file : staticFile(file);
  return (
    <Html5Audio
      src={src}
      loop
      volume={(f) =>
        volume *
        interpolate(f, [0, fadeIn, duration - fadeOut, duration], [0, 1, 1, 0], {
          extrapolateLeft: 'clamp',
          extrapolateRight: 'clamp',
        })
      }
    />
  );
};
