import type { Rect } from './layout';

export type Line = { id: number; text: string; file: string; seconds: number; origin: string };
export type Timing = { source: string | null; tempo?: number; lines: Line[] };
export type Scene = Line & { from: number; durationInFrames: number; audioFrames: number };

export type Finding = { rule: string; where: string; box: Rect; ruleBox: Rect; whereBox: Rect };
export type TextareaFont = { family: string; size: number; weight: string; lineHeight: number; color: string; background: string };

export type Shots = {
  viewport: { w: number; h: number };
  scale: number;
  shots: {
    empty: { file: string; title: Rect; check: Rect };
    pasted: {
      file: string; manifest: Rect; gtav: Rect; gameLine: Rect; ioLine: Rect; ioOpen: Rect;
      inputLine: Rect; inputTag: Rect; check: Rect; textareaFont: TextareaFont;
    };
    pastedTail: { file: string; ioLine: Rect; ioOpen: Rect; inputLine: Rect; inputTag: Rect };
    checkButton: { file: string; check: Rect };
    results: { file: string; summary: Rect; framework: Rect; storedNote: Rect; findings: Finding[] };
    resultsCard: { file: string; card: Rect };
    resultsFull: { file: string; size: { w: number; h: number }; summary: Rect; findings: Finding[] };
    clean: { file: string; summary: Rect; framework: Rect };
    cleanCard: { file: string; size: { w: number; h: number }; summary: Rect };
    navbar: { file: string; size?: { w: number; h: number }; tab: Rect };
  };
};

export type Meta = { base: string; takenAt: string; mobile: Shots; desktop: Shots };

export type VideoProps = {
  timing: Timing;
  meta: Meta;
  sfx: boolean;
};
