// Small effects shared by the scenes. All of them are pure functions of the
// frame and a seed, so every render is the same.
import React from 'react';
import {AbsoluteFill, interpolate, random, useCurrentFrame} from 'remotion';
import {HEIGHT, WIDTH} from '../theme';

const clamp = {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'} as const;

// A short, decaying camera shake that starts on `at`.
export const shake = (frame: number, at: number, strength = 16, length = 12): {x: number; y: number} => {
  const t = frame - at;
  if (t < 0 || t >= length) return {x: 0, y: 0};
  const decay = Math.pow(1 - t / length, 2);
  return {
    x: (random(`shake-x-${at}-${t}`) - 0.5) * 2 * strength * decay,
    y: (random(`shake-y-${at}-${t}`) - 0.5) * 2 * strength * decay,
  };
};

// A ring that opens from a point and fades.
export const Shockwave: React.FC<{
  x: number;
  y: number;
  at: number;
  size?: number;
  length?: number;
  color?: string;
  width?: number;
}> = ({x, y, at, size = 900, length = 16, color = 'rgba(249, 115, 22, 0.9)', width = 10}) => {
  const frame = useCurrentFrame();
  const t = frame - at;
  if (t < 0 || t > length) return null;
  const p = 1 - Math.pow(1 - t / length, 3);
  const d = size * p;
  return (
    <div
      style={{
        position: 'absolute',
        left: x - d / 2,
        top: y - d / 2,
        width: d,
        height: d,
        borderRadius: '50%',
        border: `${Math.max(1, width * (1 - p))}px solid ${color}`,
        opacity: 1 - p,
        boxSizing: 'border-box',
      }}
    />
  );
};

// Sparks thrown from one point: out fast, then pulled down.
export const Sparks: React.FC<{
  x: number;
  y: number;
  at: number;
  seed: string;
  count?: number;
  power?: number;
  life?: number;
}> = ({x, y, at, seed, count = 22, power = 420, life = 26}) => {
  const frame = useCurrentFrame();
  const t = frame - at;
  if (t < 0 || t > life) return null;
  const p = t / life;
  const out = 1 - Math.pow(1 - p, 3);
  return (
    <>
      {new Array(count).fill(0).map((_, i) => {
        const angle = random(`${seed}-a-${i}`) * Math.PI * 2;
        const speed = power * (0.35 + 0.65 * random(`${seed}-s-${i}`));
        const size = 6 + random(`${seed}-z-${i}`) * 12;
        const px = x + Math.cos(angle) * speed * out;
        const py = y + Math.sin(angle) * speed * out + 520 * p * p;
        const hot = random(`${seed}-c-${i}`);
        return (
          <div
            key={i}
            style={{
              position: 'absolute',
              left: px - size / 2,
              top: py - size / 2,
              width: size,
              height: size * 0.5,
              borderRadius: size,
              background: hot < 0.35 ? '#fff3d6' : hot < 0.7 ? '#fbbf24' : '#f97316',
              boxShadow: '0 0 14px rgba(249, 115, 22, 0.9)',
              opacity: 1 - p * p,
              transform: `rotate(${angle + p * 2}rad) scale(${1 - 0.6 * p})`,
            }}
          />
        );
      })}
    </>
  );
};

// Embers drifting up, as over a forge. `amount` (0..1) fades the whole field.
const EMBERS = new Array(46).fill(0).map((_, i) => ({
  x: random(`ember-x-${i}`) * WIDTH,
  phase: random(`ember-p-${i}`),
  speed: 3.2 + random(`ember-s-${i}`) * 5.5,
  size: 4 + random(`ember-z-${i}`) * 9,
  swing: 20 + random(`ember-w-${i}`) * 60,
  tempo: 18 + random(`ember-t-${i}`) * 26,
  hot: random(`ember-c-${i}`),
}));

export const Embers: React.FC<{amount: number}> = ({amount}) => {
  const frame = useCurrentFrame();
  if (amount <= 0) return null;
  const span = HEIGHT + 200;
  return (
    <AbsoluteFill style={{opacity: amount, pointerEvents: 'none'}}>
      {EMBERS.map((e, i) => {
        const travelled = (e.phase * span + frame * e.speed) % span;
        const y = HEIGHT + 60 - travelled;
        const life = travelled / span;
        const x = e.x + Math.sin(frame / e.tempo + e.phase * 9) * e.swing;
        const fade = interpolate(life, [0, 0.1, 0.7, 1], [0, 1, 0.5, 0], clamp);
        return (
          <div
            key={i}
            style={{
              position: 'absolute',
              left: x,
              top: y,
              width: e.size,
              height: e.size,
              borderRadius: '50%',
              background: e.hot < 0.3 ? '#ffe9c2' : e.hot < 0.65 ? '#fbbf24' : '#f97316',
              boxShadow: `0 0 ${e.size * 2.4}px rgba(249, 115, 22, 0.85)`,
              opacity: fade * (0.45 + 0.55 * e.hot),
            }}
          />
        );
      })}
    </AbsoluteFill>
  );
};

// A band of light that crosses its (overflow: hidden) parent once.
export const Shine: React.FC<{from: number; to: number; opacity?: number}> = ({from, to, opacity = 0.16}) => {
  const frame = useCurrentFrame();
  if (frame < from || frame > to) return null;
  const p = (frame - from) / (to - from);
  return (
    <div
      style={{
        position: 'absolute',
        top: '-20%',
        left: `${-60 + p * 200}%`,
        width: '38%',
        height: '140%',
        transform: 'skewX(-18deg)',
        background: `linear-gradient(90deg, rgba(255, 255, 255, 0), rgba(255, 255, 255, ${opacity}), rgba(255, 255, 255, 0))`,
        pointerEvents: 'none',
      }}
    />
  );
};
