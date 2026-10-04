import T from './timeline.json';

/** 120 BPM at 30 fps: 15 frames per beat. */
export const FPS = T.fps;
export const FPB = (T.fps * 60) / T.bpm;
export const TOTAL = Math.round(T.beats * FPB);
export const fr = (beat: number) => Math.round(beat * FPB);
export const EV = T.events;

export type SceneId = 'hook' | 'pillars' | 'compile' | 'scan' | 'catches' | 'send' | 'fixed' | 'report' | 'end';
export const SCENES = T.scenes as Array<[SceneId, number, number]>;

const startBeat = (id: SceneId) => {
  const s = SCENES.find((x) => x[0] === id);
  if (!s) throw new Error(`unknown scene ${id}`);
  return s[1];
};
/** An event's frame relative to the start of its scene (useCurrentFrame inside a Sequence). */
export const at = (id: SceneId, beat: number) => fr(beat) - fr(startBeat(id));

/** Frames a kick lands on (groove beats + the final hit), for the background pulse. */
export const KICKS: number[] = (() => {
  const out: number[] = [];
  for (const [a, z] of T.music.groove) for (let b = a; b < z; b++) out.push(fr(b));
  out.push(fr(T.beats - 4));
  return out.sort((x, y) => x - y);
})();
export const DROPS: number[] = T.music.drops.map(fr);
