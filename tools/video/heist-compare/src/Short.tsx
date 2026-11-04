import React from 'react';
import { AbsoluteFill, Sequence } from 'remotion';
import './theme';
import { OURS_SHORT, SHORT_SCENES as S, THEIRS_SHORT } from './timeline';
import { HookShort } from './scenes/HookShort';
import { Theirs } from './scenes/Theirs';
import { Ours } from './scenes/Ours';
import { Table } from './scenes/Table';
import { Cta } from './scenes/Cta';
import { CutFlash } from './ui';

// The 30 s 9:16 cut: the same scenes, claims and footage as the long one, faster, with a split-screen hook.
export const Short: React.FC = () => (
  <AbsoluteFill style={{ background: '#05060b' }}>
    <Sequence from={S.hook.from} durationInFrames={S.hook.dur}><HookShort /></Sequence>
    <Sequence from={S.theirs.from} durationInFrames={S.theirs.dur}><Theirs vertical quick THEIRS={THEIRS_SHORT} /><CutFlash color="#ff3b4e" /></Sequence>
    <Sequence from={S.ours.from} durationInFrames={S.ours.dur}><Ours vertical OURS={OURS_SHORT} /></Sequence>
    <Sequence from={S.table.from} durationInFrames={S.table.dur}><Table vertical fast /><CutFlash /></Sequence>
    <Sequence from={S.cta.from} durationInFrames={S.cta.dur}><Cta vertical /><CutFlash /></Sequence>
  </AbsoluteFill>
);
