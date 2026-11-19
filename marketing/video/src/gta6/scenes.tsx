// The six scenes of the short. Each one is drawn inside a <Sequence>, so
// useCurrentFrame() counts from the scene's own first frame.
import React from 'react';
import {
  AbsoluteFill,
  Img,
  OffthreadVideo,
  Sequence,
  interpolate,
  random,
  spring,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from 'remotion';
import {Caption, outline} from '../components/Caption';
import {
  ClockIcon,
  CoinsIcon,
  FileIcon,
  FolderIcon,
  GarageIcon,
  PeopleIcon,
  PersonIcon,
  PlusIcon,
  WrenchIcon,
} from '../components/icons';
import {COLORS, FONT_DISPLAY, FONT_MONO, SAFE, SAFE_CENTER_X, SAFE_WIDTH} from '../theme';
import {
  END,
  FILES,
  FILES_CAPTION,
  HOOK,
  JOB_CAPTION,
  PLAN_CAPTIONS,
  PLAN_PLACEHOLDER,
  PLAYERS_CAPTION,
} from './copy';

const clamp = {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'} as const;

// Where the picture of a scene sits, and where its caption does. Both are
// inside the safe area; the caption band ends above the bottom 20%.
const STAGE_TOP = 222;
const STAGE_BOTTOM = 1092;
const CAPTION_TOP = 1120;
const CAPTION_BOTTOM = 1506;
const CARD_WIDTH = 860;

const useInOut = (duration: number, delay = 0) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const enter = spring({frame: frame - delay, fps, config: {damping: 17, stiffness: 150, mass: 0.7}});
  const exit = interpolate(frame, [duration - 6, duration - 1], [1, 0], clamp);
  return {frame, fps, enter, exit};
};

const Card: React.FC<{
  top: number;
  height: number;
  width?: number;
  enter: number;
  exit: number;
  accent?: boolean;
  children: React.ReactNode;
  style?: React.CSSProperties;
}> = ({top, height, width = CARD_WIDTH, enter, exit, accent = false, children, style}) => (
  <div
    style={{
      position: 'absolute',
      left: SAFE_CENTER_X - width / 2,
      top,
      width,
      height,
      borderRadius: 36,
      background: 'linear-gradient(180deg, rgba(24, 24, 34, 0.96), rgba(13, 13, 19, 0.96))',
      border: accent ? '3px solid rgba(249, 115, 22, 0.7)' : '2px solid rgba(255, 255, 255, 0.12)',
      boxShadow: accent
        ? '0 50px 140px -30px rgba(249, 115, 22, 0.55), 0 30px 80px rgba(0, 0, 0, 0.7)'
        : '0 40px 110px rgba(0, 0, 0, 0.75)',
      opacity: Math.min(1, enter * 1.4) * exit,
      transform: `translateY(${(1 - enter) * 90}px) scale(${0.94 + 0.06 * enter - (1 - exit) * 0.04})`,
      overflow: 'hidden',
      ...style,
    }}
  >
    {children}
  </div>
);

const Bar: React.FC<{width: number; height?: number; color: string; style?: React.CSSProperties}> = ({
  width,
  height = 22,
  color,
  style,
}) => <div style={{width, height, borderRadius: height / 2, background: color, ...style}} />;

/* ─────────────────────────────────────────── 0.0–2.0 s: the hook */

export const HookScene: React.FC<{duration: number}> = ({duration}) => (
  <AbsoluteFill>
    <Caption lines={[HOOK.first]} top={360} bottom={520} size={132} weight={900} duration={duration} instant />
    <Sequence from={16} layout="none">
      <Caption lines={[HOOK.second]} top={520} bottom={680} size={132} weight={900} duration={duration - 16} />
    </Sequence>
  </AbsoluteFill>
);

/* ─────────────────────────────────────────── 2.0–4.5 s: the player list */

const SLOTS = 8;
const STILL_ONLINE = [1, 5];
const AVATARS = ['#60a5fa', '#34d399', '#fbbf24', '#a78bfa', '#f97316', '#f472b6', '#60a5fa', '#34d399'];

export const PlayersScene: React.FC<{duration: number}> = ({duration}) => {
  const {frame, enter, exit} = useInOut(duration);
  return (
    <AbsoluteFill>
      <Card top={STAGE_TOP + 8} height={846} enter={enter} exit={exit}>
        <div
          style={{
            display: 'flex',
            alignItems: 'center',
            gap: 22,
            height: 112,
            padding: '0 40px',
            borderBottom: `2px solid ${COLORS.line}`,
          }}
        >
          <PeopleIcon size={54} color={COLORS.muted} strokeWidth={1.9} />
          <Bar width={250} height={24} color="#3a3a48" />
          <div style={{flex: 1}} />
          <Bar width={96} height={24} color="#2a2a36" />
        </div>
        {new Array(SLOTS).fill(0).map((_, i) => {
          const stays = STILL_ONLINE.includes(i);
          // One by one the slots go grey, in no particular order.
          const leavesAt = 5 + random(`leave-${i}`) * 20;
          const on = stays ? 1 : interpolate(frame, [leavesAt, leavesAt + 5], [1, 0], clamp);
          const nameWidth = 190 + random(`name-${i}`) * 230;
          return (
            <div
              key={i}
              style={{
                position: 'relative',
                display: 'flex',
                alignItems: 'center',
                gap: 26,
                height: 90,
                padding: '0 40px',
                borderBottom: i === SLOTS - 1 ? 'none' : `1px solid ${COLORS.line}`,
              }}
            >
              <div
                style={{
                  position: 'relative',
                  width: 58,
                  height: 58,
                  borderRadius: 29,
                  background: '#22222c',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                }}
              >
                <div
                  style={{
                    position: 'absolute',
                    inset: 0,
                    borderRadius: 29,
                    background: AVATARS[i],
                    opacity: on,
                  }}
                />
                <PersonIcon
                  size={36}
                  color={on > 0.5 ? '#0b0b10' : '#3d3d4b'}
                  strokeWidth={2.2}
                  style={{position: 'relative'}}
                />
              </div>
              <div style={{position: 'relative', height: 24, width: nameWidth}}>
                <Bar width={nameWidth} height={24} color="#272732" style={{position: 'absolute'}} />
                <Bar width={nameWidth} height={24} color="#e6e6ee" style={{position: 'absolute', opacity: on}} />
              </div>
              <div style={{flex: 1}} />
              <div
                style={{
                  width: 24,
                  height: 24,
                  borderRadius: 12,
                  border: '3px solid #353542',
                  background: `rgba(52, 211, 153, ${on})`,
                  borderColor: on > 0.5 ? COLORS.ok : '#353542',
                  boxShadow: `0 0 ${22 * on}px rgba(52, 211, 153, ${0.8 * on})`,
                }}
              />
            </div>
          );
        })}
      </Card>
      <Sequence from={4} layout="none">
        <Caption
          lines={PLAYERS_CAPTION}
          top={CAPTION_TOP}
          bottom={CAPTION_BOTTOM}
          size={108}
          duration={duration - 4}
        />
      </Sequence>
    </AbsoluteFill>
  );
};

/* ─────────────────────────────────────────── 4.5–8.0 s: one job card */

const JOB_ROWS: Array<{Icon: typeof ClockIcon; width: number}> = [
  {Icon: ClockIcon, width: 300},
  {Icon: GarageIcon, width: 380},
  {Icon: CoinsIcon, width: 250},
];

export const JobScene: React.FC<{duration: number}> = ({duration}) => {
  const {frame, fps, enter, exit} = useInOut(duration);
  const tile = spring({frame: frame - 6, fps, config: {damping: 11, stiffness: 170, mass: 0.7}});
  const badge = spring({frame: frame - 16, fps, config: {damping: 10, stiffness: 200, mass: 0.6}});
  const float = Math.sin(frame / 18) * 6;
  const width = 700;
  return (
    <AbsoluteFill>
      <div style={{position: 'absolute', inset: 0, transform: `translateY(${float}px)`}}>
        <Card top={STAGE_TOP + 10} height={858} width={width} enter={enter} exit={exit} accent>
          <div style={{display: 'flex', flexDirection: 'column', alignItems: 'center', paddingTop: 62}}>
            <div
              style={{
                width: 250,
                height: 250,
                borderRadius: 60,
                background: `linear-gradient(135deg, ${COLORS.accent2}, ${COLORS.accent} 55%, #fbbf24)`,
                boxShadow: '0 30px 80px -10px rgba(249, 115, 22, 0.7)',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                transform: `scale(${0.4 + 0.6 * tile})`,
                opacity: Math.min(1, tile * 1.5),
              }}
            >
              <WrenchIcon
                size={150}
                color="#ffffff"
                strokeWidth={2}
                style={{transform: `rotate(${(1 - tile) * -70 + Math.sin(frame / 9) * 4}deg)`}}
              />
            </div>
            <Bar width={360} height={34} color="#ececf4" style={{marginTop: 54}} />
            <Bar width={230} height={20} color="#4a4a5a" style={{marginTop: 22}} />
          </div>
          <div style={{margin: '48px 54px 0', borderTop: `2px solid ${COLORS.line}`, paddingTop: 34}}>
            {JOB_ROWS.map(({Icon, width: w}, i) => {
              const row = spring({frame: frame - 14 - i * 4, fps, config: {damping: 16, stiffness: 160}});
              return (
                <div
                  key={i}
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    gap: 28,
                    height: 96,
                    opacity: row,
                    transform: `translateX(${(1 - row) * -40}px)`,
                  }}
                >
                  <div
                    style={{
                      width: 70,
                      height: 70,
                      borderRadius: 20,
                      background: 'rgba(249, 115, 22, 0.14)',
                      border: '2px solid rgba(249, 115, 22, 0.4)',
                      display: 'flex',
                      alignItems: 'center',
                      justifyContent: 'center',
                    }}
                  >
                    <Icon size={40} color={COLORS.accent} strokeWidth={2} />
                  </div>
                  <Bar width={w} height={24} color="#3c3c4a" />
                </div>
              );
            })}
          </div>
        </Card>
        {/* The "new" mark on the card's corner. */}
        <div
          style={{
            position: 'absolute',
            left: SAFE_CENTER_X + width / 2 - 62,
            top: STAGE_TOP + 10 - 34,
            width: 100,
            height: 100,
            borderRadius: 50,
            background: COLORS.text,
            boxShadow: '0 16px 40px rgba(0, 0, 0, 0.6)',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            transform: `scale(${badge}) rotate(${(1 - badge) * -90}deg)`,
            opacity: exit,
          }}
        >
          <PlusIcon size={62} color={COLORS.accent} strokeWidth={3.4} />
        </div>
      </div>
      <Sequence from={5} layout="none">
        <Caption lines={JOB_CAPTION} top={CAPTION_TOP} bottom={CAPTION_BOTTOM} size={94} duration={duration - 5} />
      </Sequence>
    </AbsoluteFill>
  );
};

/* ─────────────────────────────────────────── 8.0–15.0 s: the Plan step */

// The real screen recording when assets/rec/plan-step.mp4 is there, a grey
// labelled placeholder when it is not. The product's UI is never drawn here.
export const PlanScene: React.FC<{duration: number; recording: string | null}> = ({duration, recording}) => {
  const {frame, enter, exit} = useInOut(duration);
  const each = duration / PLAN_CAPTIONS.length;
  const current = Math.min(PLAN_CAPTIONS.length - 1, Math.floor(frame / each));
  const top = STAGE_TOP - 6;
  const height = 842;
  return (
    <AbsoluteFill>
      {recording ? (
        // The recording keeps its own shape: as large as the stage allows, no
        // bars around it, nothing drawn over it.
        <div
          style={{
            position: 'absolute',
            left: SAFE_CENTER_X - CARD_WIDTH / 2,
            top,
            width: CARD_WIDTH,
            height,
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            opacity: Math.min(1, enter * 1.4) * exit,
            transform: `translateY(${(1 - enter) * 90}px) scale(${0.94 + 0.06 * enter - (1 - exit) * 0.04})`,
          }}
        >
          <OffthreadVideo
            src={recording}
            muted
            style={{
              display: 'block',
              maxWidth: '100%',
              maxHeight: '100%',
              borderRadius: 28,
              border: '3px solid rgba(255, 255, 255, 0.22)',
              boxShadow: '0 40px 110px rgba(0, 0, 0, 0.75)',
              background: '#0b0b10',
            }}
          />
        </div>
      ) : (
        <Card
          top={top}
          height={height}
          enter={enter}
          exit={exit}
          style={{background: '#8b9099', border: '3px solid rgba(255, 255, 255, 0.22)'}}
        >
          <div
            style={{
              width: '100%',
              height: '100%',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              background:
                'repeating-linear-gradient(135deg, rgba(255, 255, 255, 0.05) 0 36px, rgba(0, 0, 0, 0.05) 36px 72px)',
              fontFamily: FONT_MONO,
              fontWeight: 700,
              fontSize: 54,
              color: '#15161b',
              textAlign: 'center',
              whiteSpace: 'nowrap',
            }}
          >
            {PLAN_PLACEHOLDER}
          </div>
        </Card>
      )}
      {/* Three pips: which of the three captions is up. */}
      <div
        style={{
          position: 'absolute',
          left: SAFE.left,
          width: SAFE_WIDTH,
          top: top + height + 30,
          display: 'flex',
          justifyContent: 'center',
          gap: 16,
          opacity: enter * exit,
        }}
      >
        {PLAN_CAPTIONS.map((_, i) => {
          const fill = interpolate(frame, [i * each, (i + 1) * each], [0, 1], clamp);
          return (
            <div
              key={i}
              style={{width: 120, height: 10, borderRadius: 5, background: 'rgba(255, 255, 255, 0.2)', overflow: 'hidden'}}
            >
              <div
                style={{
                  width: `${(i < current ? 1 : fill) * 100}%`,
                  height: '100%',
                  borderRadius: 5,
                  background: COLORS.accent,
                }}
              />
            </div>
          );
        })}
      </div>
      {PLAN_CAPTIONS.map((lines, i) => (
        <Sequence key={i} from={Math.round(i * each) + (i === 0 ? 5 : 0)} durationInFrames={Math.round(each)} layout="none">
          <Caption
            lines={lines}
            top={CAPTION_TOP + 56}
            bottom={CAPTION_BOTTOM}
            size={98}
            duration={Math.round(each) - (i === 0 ? 5 : 0)}
          />
        </Sequence>
      ))}
    </AbsoluteFill>
  );
};

/* ─────────────────────────────────────────── 15.0–18.0 s: the files */

const FILE_COLORS: Record<string, string> = {lua: '#60a5fa', html: COLORS.accent, md: '#a1a1aa'};
const TYPE_EVERY = 10;
const TYPE_FOR = 8;

export const FilesScene: React.FC<{duration: number}> = ({duration}) => {
  const {frame, enter, exit} = useInOut(duration);
  const typing = Math.min(FILES.length - 1, Math.max(0, Math.floor((frame - 3) / TYPE_EVERY)));
  return (
    <AbsoluteFill>
      <Card top={STAGE_TOP} height={856} enter={enter} exit={exit}>
        <div
          style={{
            display: 'flex',
            alignItems: 'center',
            gap: 22,
            height: 112,
            padding: '0 40px',
            borderBottom: `2px solid ${COLORS.line}`,
          }}
        >
          <FolderIcon size={56} color={COLORS.accent} strokeWidth={1.9} />
          <Bar width={300} height={26} color="#3a3a48" />
        </div>
        <div style={{padding: '14px 40px 0'}}>
          {FILES.map((name, i) => {
            const start = 3 + i * TYPE_EVERY;
            const shown = Math.round(interpolate(frame, [start, start + TYPE_FOR], [0, name.length], clamp));
            const started = frame >= start;
            const caret = i === typing && started && (shown < name.length || Math.floor(frame / 8) % 2 === 0);
            const ext = name.split('.').pop() ?? '';
            return (
              <div key={name} style={{display: 'flex', alignItems: 'center', gap: 26, height: 118}}>
                <FileIcon
                  size={60}
                  color={FILE_COLORS[ext] ?? COLORS.muted}
                  strokeWidth={1.8}
                  style={{opacity: started ? 1 : 0.12}}
                />
                <div
                  style={{
                    fontFamily: FONT_MONO,
                    fontWeight: 700,
                    fontSize: 56,
                    lineHeight: 1,
                    color: COLORS.text,
                    whiteSpace: 'pre',
                    display: 'flex',
                    alignItems: 'center',
                  }}
                >
                  {name.slice(0, shown)}
                  <span
                    style={{
                      display: 'inline-block',
                      width: 26,
                      height: 58,
                      marginLeft: 6,
                      background: COLORS.accent,
                      opacity: caret ? 1 : 0,
                    }}
                  />
                </div>
              </div>
            );
          })}
        </div>
      </Card>
      <Sequence from={5} layout="none">
        <Caption
          lines={FILES_CAPTION}
          top={CAPTION_TOP}
          bottom={CAPTION_BOTTOM}
          size={100}
          duration={duration - 5}
        />
      </Sequence>
    </AbsoluteFill>
  );
};

/* ─────────────────────────────────────────── 18.0–20.0 s: the end card */

export const EndScene: React.FC = () => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const mark = spring({frame, fps, config: {damping: 13, stiffness: 150, mass: 0.7}});
  const url = spring({frame: frame - 4, fps, config: {damping: 14, stiffness: 170, mass: 0.7}});
  const line = interpolate(frame, [12, 20], [0, 1], clamp);
  const rule = interpolate(frame, [8, 20], [0, 1], clamp);
  return (
    <AbsoluteFill>
      <AbsoluteFill
        style={{
          background:
            'radial-gradient(900px 760px at 47% 44%, rgba(249, 115, 22, 0.3), rgba(249, 115, 22, 0.06) 55%, rgba(7, 7, 11, 0) 75%)',
          opacity: mark,
        }}
      />
      <div
        style={{
          position: 'absolute',
          left: SAFE.left,
          width: SAFE_WIDTH,
          top: SAFE.top,
          height: SAFE.bottom - SAFE.top,
          display: 'flex',
          flexDirection: 'column',
          alignItems: 'center',
          justifyContent: 'center',
          fontFamily: FONT_DISPLAY,
          textAlign: 'center',
        }}
      >
        <Img
          src={staticFile('brand/mark.png')}
          style={{
            width: 300,
            height: 'auto',
            opacity: mark,
            transform: `scale(${0.7 + 0.3 * mark})`,
            filter: 'drop-shadow(0 24px 50px rgba(249, 115, 22, 0.45))',
          }}
        />
        <div
          style={{
            marginTop: 70,
            fontWeight: 900,
            fontSize: 164,
            lineHeight: 1,
            letterSpacing: '-0.03em',
            color: COLORS.text,
            opacity: Math.min(1, url * 1.4),
            transform: `translateY(${(1 - url) * 50}px) scale(${0.9 + 0.1 * url})`,
            ...outline(64),
          }}
        >
          {END.url}
        </div>
        <div
          style={{
            marginTop: 34,
            width: 560 * rule,
            height: 10,
            borderRadius: 5,
            background: `linear-gradient(90deg, ${COLORS.accent2}, ${COLORS.accent}, #fbbf24)`,
          }}
        />
        <div
          style={{
            marginTop: 48,
            fontWeight: 700,
            fontSize: 45,
            lineHeight: 1.2,
            color: '#e4e4ec',
            opacity: line,
            whiteSpace: 'nowrap',
            textShadow: '0 4px 18px rgba(0, 0, 0, 0.9)',
          }}
        >
          {END.line}
        </div>
      </div>
    </AbsoluteFill>
  );
};
