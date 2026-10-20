import timelineJson from "./timeline.json";
import brandJson from "../brand.json";

export type Word = {
  text: string;
  accent: boolean;
  clause: number;
  startFrame: number;
  endFrame: number;
};

export type Card = { title: string; sub: string; icon: string; startFrame: number };

export type Scene = {
  index: number;
  scene: "hook" | "logo" | "benefits" | "code" | "cta";
  text: string;
  words: Word[];
  startFrame: number;
  durationFrames: number;
  voice: { file: string; startFrame: number; seconds: number };
  cards?: Card[];
  code?: string;
  file?: string;
  framework?: string;
  priceLabel?: string;
  footnote?: string;
};

export type Timeline = {
  fps: number;
  durationFrames: number;
  scenes: Scene[];
  music: string | null;
  musicVolume: number;
  musicDuck: boolean;
  gameplay: string | null;
};

export const timeline = timelineJson as unknown as Timeline;
export const brand = brandJson;
export const C = brand.colors;
