import React from 'react';
import {Html5Audio, interpolate, staticFile, useVideoConfig} from 'remotion';
import {MUSIC} from '../config';
import {sec} from '../lib/anim';
import type {VersionId} from '../timeline';
import {voiceClips} from './Voiceover';

const clamp = {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'} as const;
/** Frames the music takes to dip under the voice and to come back. */
const DUCK_RAMP = 6;

/** The optional music bed: nothing when the version's `file` is '', otherwise
 *  the track from public/ (or a URL), looped, faded in and out, and dipped
 *  under the voiceover while it speaks. */
export const Music: React.FC<{version: VersionId}> = ({version}) => {
  const {fps, durationInFrames} = useVideoConfig();
  const {file, volume} = MUSIC[version];
  if (!file) return null;

  const fadeIn = Math.max(1, sec(MUSIC.fadeInSeconds));
  const fadeOut = Math.max(1, sec(MUSIC.fadeOutSeconds));
  const speech = voiceClips(version).map((c) => {
    const from = Math.round(c.at * fps);
    return [from, Math.max(from + 1, Math.round((c.at + c.duration) * fps))];
  });
  const duck = (f: number) =>
    speech.reduce((g, [from, to]) => {
      const inside = interpolate(f, [from - DUCK_RAMP, from, to, to + DUCK_RAMP], [0, 1, 1, 0], clamp);
      return Math.min(g, 1 - (1 - MUSIC.underVoice) * inside);
    }, 1);

  return (
    <Html5Audio
      src={/^https?:\/\//.test(file) ? file : staticFile(file)}
      loop
      volume={(f) =>
        volume *
        duck(f) *
        interpolate(f, [0, fadeIn, durationInFrames - fadeOut, durationInFrames], [0, 1, 1, 0], clamp)
      }
    />
  );
};
