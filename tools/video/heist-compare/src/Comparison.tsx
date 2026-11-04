import React from 'react';
import { AbsoluteFill, Sequence } from 'remotion';
import './theme';
import { SCENES } from './timeline';
import { Hook } from './scenes/Hook';
import { Theirs } from './scenes/Theirs';
import { Ours } from './scenes/Ours';
import { Table } from './scenes/Table';
import { Cta } from './scenes/Cta';
import { CutFlash } from './ui';

// No audio: the music goes on afterwards.
export const Comparison: React.FC<{ vertical: boolean }> = ({ vertical }) => (
  <AbsoluteFill style={{ background: '#05060b' }}>
    <Sequence from={SCENES.hook.from} durationInFrames={SCENES.hook.dur}><Hook vertical={vertical} /></Sequence>
    <Sequence from={SCENES.theirs.from} durationInFrames={SCENES.theirs.dur}><Theirs vertical={vertical} /><CutFlash /></Sequence>
    <Sequence from={SCENES.ours.from} durationInFrames={SCENES.ours.dur}><Ours vertical={vertical} /></Sequence>
    <Sequence from={SCENES.table.from} durationInFrames={SCENES.table.dur}><Table vertical={vertical} /><CutFlash /></Sequence>
    <Sequence from={SCENES.cta.from} durationInFrames={SCENES.cta.dur}><Cta vertical={vertical} /><CutFlash /></Sequence>
  </AbsoluteFill>
);
