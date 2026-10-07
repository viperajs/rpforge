import React from 'react';
import {Html5Audio, Sequence, staticFile, useVideoConfig} from 'remotion';
import manifest from '../../public/voice/manifest.json';
import {VOICE} from '../config';
import type {VersionId} from '../timeline';

export type VoiceClip = {file: string; at: number; duration: number; text: string; speed: number | null};
type Entry = {voice: string; speed: number; clips: VoiceClip[]};

/**
 * The narration clips of a version (written by `npm run voice`), or [] when
 * its voiceover is off. Throws when the audio no longer matches the lines in
 * src/config.ts, so a render never ships stale narration.
 */
export const voiceClips = (version: VersionId): VoiceClip[] => {
  const cfg = VOICE[version];
  if (!cfg.enabled) return [];
  // Runtime data written by scripts/voice.ts; its shape is checked below.
  const entry = (manifest as unknown as Partial<Record<VersionId, Entry>>)[version];
  const lines = [...cfg.lines].sort((a, b) => a.at - b.at);
  const recorded = entry?.voice === 'recorded';
  const stale =
    !entry ||
    entry.clips.length !== lines.length ||
    entry.clips.some((clip, i) => clip.text !== lines[i].text || clip.at !== lines[i].at) ||
    (!recorded && (entry.voice !== VOICE.voice || entry.speed !== cfg.speed));
  if (stale) {
    throw new Error(
      `The ${version} voiceover doesn't match VOICE in src/config.ts. Run \`npm run voice\`, then render again.`,
    );
  }
  return entry.clips;
};

/** Plays each line of narration at its time. */
export const Voiceover: React.FC<{version: VersionId}> = ({version}) => {
  const {fps} = useVideoConfig();
  return (
    <>
      {voiceClips(version).map((clip) => (
        <Sequence
          key={clip.file}
          from={Math.round(clip.at * fps)}
          durationInFrames={Math.ceil(clip.duration * fps) + 1}
          name={`Voice: ${clip.text}`}
          layout="none"
        >
          <Html5Audio src={staticFile(clip.file)} volume={VOICE.volume} />
        </Sequence>
      ))}
    </>
  );
};
