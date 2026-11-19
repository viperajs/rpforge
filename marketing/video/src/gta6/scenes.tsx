// The six scenes of the short. Each one is drawn inside a <Sequence>, so
// useCurrentFrame() counts from the scene's own first frame; `from` is that
// frame on the short's timeline, used to place the caption cues.
import React from 'react';
import {
  AbsoluteFill,
  Img,
  OffthreadVideo,
  Sequence,
  interpolate,
  interpolateColors,
  spring,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from 'remotion';
import {Caption, outline} from '../components/Caption';
import {Shine, Shockwave, Sparks, shake} from '../components/fx';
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
  FPS,
  HOOK,
  JOB,
  PLAN_CAPTIONS,
  PLAN_PLACEHOLDER,
  PLAYERS,
  cueFrames,
} from './copy';

const clamp = {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'} as const;
const clamp01 = (n: number): number => Math.max(0, Math.min(1, n));
const easeOut = (n: number): number => 1 - Math.pow(1 - clamp01(n), 3);

// Where the picture of a scene sits, and where its caption does. Both are
// inside the safe area; the caption band ends above the bottom 20%.
const STAGE_TOP = 222;
const STAGE_MID = 650;
const CAPTION_TOP = 1120;
const CAPTION_BOTTOM = 1506;
const CARD_WIDTH = 860;

type SceneProps = {from: number; duration: number};

const useScene = (duration: number) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const enter = spring({frame, fps, config: {damping: 15, stiffness: 140, mass: 0.75}});
  const exit = interpolate(frame, [duration - 6, duration - 1], [0, 1], clamp);
  return {frame, fps, enter, exit};
};

// The picture of a scene: it rises in out of a blur, leaning back, and leaves
// upwards. Everything inside moves with it, in 3D.
const Stage: React.FC<{
  enter: number;
  exit: number;
  rotateX?: number;
  rotateY?: number;
  lift?: number;
  children: React.ReactNode;
}> = ({enter, exit, rotateX = 0, rotateY = 0, lift = 0, children}) => {
  const e = clamp01(enter);
  return (
    <div
      style={{
        position: 'absolute',
        inset: 0,
        transformOrigin: `${SAFE_CENTER_X}px ${STAGE_MID}px`,
        transform: `perspective(1700px) translateY(${(1 - enter) * 190 - exit * 120 + lift}px) scale(${
          0.84 + 0.16 * enter - exit * 0.08
        }) rotateX(${rotateX + (1 - e) * 16}deg) rotateY(${rotateY}deg)`,
        opacity: clamp01(enter * 1.6) * (1 - exit),
        filter: e < 1 || exit > 0 ? `blur(${(1 - e) * 10 + exit * 12}px)` : undefined,
      }}
    >
      {children}
    </div>
  );
};

const Card: React.FC<{
  top: number;
  height: number;
  width?: number;
  accent?: boolean;
  children: React.ReactNode;
  style?: React.CSSProperties;
}> = ({top, height, width = CARD_WIDTH, accent = false, children, style}) => (
  <div
    style={{
      position: 'absolute',
      left: SAFE_CENTER_X - width / 2,
      top,
      width,
      height,
      borderRadius: 36,
      background: 'linear-gradient(180deg, rgba(24, 24, 34, 0.96), rgba(13, 13, 19, 0.96))',
      border: accent ? '3px solid rgba(249, 115, 22, 0.75)' : '2px solid rgba(255, 255, 255, 0.12)',
      boxShadow: accent
        ? '0 50px 140px -30px rgba(249, 115, 22, 0.6), 0 30px 80px rgba(0, 0, 0, 0.7)'
        : '0 40px 110px rgba(0, 0, 0, 0.75)',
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

/* ─────────────────────────────────────────── the hook */

// "GTA 6 is out." is on screen from the very first frame. "Not on PC." hits on
// the beat the voice says it: the frame shakes, a ring opens and (in the
// backdrop) the windows go dark.
export const hookImpactFrame = (from: number): number => cueFrames(HOOK.second.cues, from)[0];

export const HookScene: React.FC<SceneProps> = ({from, duration}) => {
  const frame = useCurrentFrame();
  const impact = hookImpactFrame(from);
  const jolt = shake(frame, impact, 20, 12);
  // The line opens a little larger and settles. It stays inside the safe area
  // even at its largest, on frame 0.
  const settle = 1 + 0.09 * Math.pow(1 - clamp01(frame / 9), 3);
  const flash = interpolate(frame, [impact, impact + 1, impact + 6], [0, 0.2, 0], clamp);
  const bar = easeOut((frame - impact - 8) / 8);
  const until = duration - 6;
  const leave = interpolate(frame, [until, until + 5], [0, 1], clamp);
  return (
    <AbsoluteFill>
      <AbsoluteFill style={{background: '#fff', opacity: flash}} />
      <AbsoluteFill style={{transform: `translate(${jolt.x}px, ${jolt.y}px)`}}>
        <Shockwave x={SAFE_CENTER_X} y={610} at={impact} size={1500} length={18} width={14} />
        <div
          style={{
            position: 'absolute',
            inset: 0,
            transformOrigin: `${SAFE_CENTER_X}px 440px`,
            transform: `scale(${settle})`,
          }}
        >
          <Caption
            lines={HOOK.first.lines}
            cues={cueFrames(HOOK.first.cues, from)}
            top={356}
            bottom={520}
            size={126}
            weight={900}
            until={until}
            mode="pulse"
          />
        </div>
        <Caption
          lines={HOOK.second.lines}
          cues={cueFrames(HOOK.second.cues, from)}
          top={520}
          bottom={700}
          size={146}
          weight={900}
          until={until}
          tilt={-3}
        />
        {/* The line under the punchline, struck in one stroke. */}
        <div
          style={{
            position: 'absolute',
            left: SAFE_CENTER_X - 330,
            top: 706,
            width: 660 * bar,
            height: 16,
            borderRadius: 8,
            background: `linear-gradient(90deg, ${COLORS.accent2}, ${COLORS.accent}, #fbbf24)`,
            boxShadow: '0 0 34px rgba(249, 115, 22, 0.8)',
            transform: 'rotate(-3deg)',
            transformOrigin: '0 50%',
            opacity: 1 - leave,
          }}
        />
      </AbsoluteFill>
    </AbsoluteFill>
  );
};

/* ─────────────────────────────────────────── the player list */

const SLOTS = 8;
const STILL_ONLINE = [1, 5];
const LEAVE_ORDER = [3, 6, 0, 7, 2, 4];
const AVATARS = ['#60a5fa', '#34d399', '#fbbf24', '#a78bfa', '#f97316', '#f472b6', '#60a5fa', '#34d399'];
const NAME_WIDTHS = [300, 395, 388, 258, 330, 214, 292, 386];

export const PlayersScene: React.FC<SceneProps> = ({from, duration}) => {
  const {frame, enter, exit} = useScene(duration);
  const quietFrom = Math.round(PLAYERS.quietFrom * FPS) - from;
  const quietTo = Math.round(PLAYERS.quietTo * FPS) - from;
  // Two slots are already empty early on; the others go grey, one by one,
  // while the voice says the city went quiet.
  const leaveAt = (slot: number): number => {
    const k = LEAVE_ORDER.indexOf(slot);
    if (k < 2) return 16 + k * 20;
    return quietFrom + ((k - 2) / (LEAVE_ORDER.length - 3)) * (quietTo - quietFrom);
  };
  const online = (slot: number): number =>
    STILL_ONLINE.includes(slot) ? 1 : 1 - clamp01((frame - leaveAt(slot)) / 6);
  const filled = new Array(SLOTS).fill(0).reduce((sum: number, _, i) => sum + online(i), 0) / SLOTS;

  return (
    <AbsoluteFill>
      <Stage enter={enter} exit={exit} rotateX={3} rotateY={Math.sin(frame / 34) * 2.6} lift={Math.sin(frame / 22) * 5}>
        <Card top={STAGE_TOP + 8} height={846}>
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
            <Bar width={210} height={24} color="#3a3a48" />
            <div style={{flex: 1}} />
            {/* How full the server is, as a bar: it drains as players leave. */}
            <div style={{width: 250, height: 22, borderRadius: 11, background: '#22222c', overflow: 'hidden'}}>
              <div
                style={{
                  width: `${filled * 100}%`,
                  height: '100%',
                  borderRadius: 11,
                  background: interpolateColors(filled, [0.25, 0.6, 1], [COLORS.accent2, '#fbbf24', COLORS.ok]),
                }}
              />
            </div>
          </div>
          {new Array(SLOTS).fill(0).map((_, i) => {
            const on = online(i);
            const stays = STILL_ONLINE.includes(i);
            const t = stays ? -1 : frame - leaveAt(i);
            const flash = t >= 0 ? interpolate(t, [0, 2, 10], [0, 0.26, 0], clamp) : 0;
            const jolt = t >= 0 && t < 9 ? Math.sin(t * 2.4) * 7 * (1 - t / 9) : 0;
            const ping = ((frame + i * 9) % 34) / 34;
            const nameWidth = NAME_WIDTHS[i];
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
                  background: `rgba(239, 68, 68, ${flash})`,
                  transform: `translateX(${jolt}px)`,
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
                    transform: `scale(${0.84 + 0.16 * on})`,
                  }}
                >
                  <div style={{position: 'absolute', inset: 0, borderRadius: 29, background: AVATARS[i], opacity: on}} />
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
                <div style={{position: 'relative', width: 24, height: 24}}>
                  <div
                    style={{
                      position: 'absolute',
                      inset: 0,
                      borderRadius: 12,
                      border: `3px solid ${COLORS.ok}`,
                      opacity: on * (1 - ping) * 0.9,
                      transform: `scale(${1 + ping * 1.9})`,
                    }}
                  />
                  <div
                    style={{
                      position: 'absolute',
                      inset: 0,
                      borderRadius: 12,
                      border: `3px solid ${on > 0.5 ? COLORS.ok : '#353542'}`,
                      background: `rgba(52, 211, 153, ${on})`,
                      boxShadow: `0 0 ${22 * on}px rgba(52, 211, 153, ${0.8 * on})`,
                    }}
                  />
                </div>
              </div>
            );
          })}
        </Card>
      </Stage>
      <Caption
        lines={PLAYERS.caption.lines}
        cues={cueFrames(PLAYERS.caption.cues, from)}
        top={CAPTION_TOP}
        bottom={CAPTION_BOTTOM}
        size={108}
        until={duration - 6}
      />
    </AbsoluteFill>
  );
};

/* ─────────────────────────────────────────── one job card */

const JOB_ROWS: Array<{Icon: typeof ClockIcon; width: number}> = [
  {Icon: ClockIcon, width: 300},
  {Icon: GarageIcon, width: 380},
  {Icon: CoinsIcon, width: 250},
];

export const JobScene: React.FC<SceneProps> = ({from, duration}) => {
  const {frame, fps, exit} = useScene(duration);
  // The card swings in like a door and overshoots a little.
  const swing = spring({frame, fps, config: {damping: 12, stiffness: 120, mass: 0.8}});
  const tile = spring({frame: frame - 5, fps, config: {damping: 9, stiffness: 190, mass: 0.7}});
  const badge = spring({frame: frame - 13, fps, config: {damping: 9, stiffness: 210, mass: 0.6}});
  // Two quick turns of the wrench, then it rests.
  const turn = frame < 34 ? Math.sin((frame - 8) / 2.6) * 26 * Math.pow(1 - clamp01((frame - 8) / 26), 1.5) : 0;
  const width = 700;
  const cardTop = STAGE_TOP + 10;
  const tileY = cardTop + 62 + 125;
  return (
    <AbsoluteFill>
      <Shockwave x={SAFE_CENTER_X} y={tileY} at={4} size={1300} length={18} />
      <Stage
        enter={swing}
        exit={exit}
        rotateX={2}
        rotateY={(1 - swing) * -78 + Math.sin(frame / 20) * 3.5}
        lift={Math.sin(frame / 16) * 7}
      >
        <Card top={cardTop} height={858} width={width} accent>
          <div style={{display: 'flex', flexDirection: 'column', alignItems: 'center', paddingTop: 62}}>
            <div
              style={{
                width: 250,
                height: 250,
                borderRadius: 60,
                background: `linear-gradient(135deg, ${COLORS.accent2}, ${COLORS.accent} 55%, #fbbf24)`,
                boxShadow: `0 30px ${80 + 30 * Math.sin(frame / 7)}px -10px rgba(249, 115, 22, 0.8)`,
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                transform: `scale(${0.3 + 0.7 * tile})`,
                opacity: clamp01(tile * 1.5),
              }}
            >
              <WrenchIcon
                size={150}
                color="#ffffff"
                strokeWidth={2}
                style={{transform: `rotate(${(1 - clamp01(tile)) * -120 + turn}deg)`}}
              />
            </div>
            <Bar width={360 * easeOut((frame - 10) / 10)} height={34} color="#ececf4" style={{marginTop: 54}} />
            <Bar width={230 * easeOut((frame - 14) / 10)} height={20} color="#4a4a5a" style={{marginTop: 22}} />
          </div>
          <div style={{margin: '48px 54px 0', borderTop: `2px solid ${COLORS.line}`, paddingTop: 34}}>
            {JOB_ROWS.map(({Icon, width: w}, i) => {
              const at = 18 + i * 6;
              const pop = spring({frame: frame - at, fps, config: {damping: 10, stiffness: 220, mass: 0.6}});
              return (
                <div key={i} style={{display: 'flex', alignItems: 'center', gap: 28, height: 96}}>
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
                      transform: `scale(${pop})`,
                    }}
                  >
                    <Icon size={40} color={COLORS.accent} strokeWidth={2} />
                  </div>
                  <Bar width={w * easeOut((frame - at - 2) / 12)} height={24} color="#4a4a5c" />
                </div>
              );
            })}
          </div>
          <Shine from={22} to={44} />
        </Card>
        {/* The "new" mark on the card's corner. */}
        <div
          style={{
            position: 'absolute',
            left: SAFE_CENTER_X + width / 2 - 62,
            top: cardTop - 34,
            width: 100,
            height: 100,
            borderRadius: 50,
            background: COLORS.text,
            boxShadow: '0 16px 40px rgba(0, 0, 0, 0.6)',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            transform: `scale(${badge}) rotate(${(1 - badge) * -180}deg)`,
          }}
        >
          <PlusIcon size={62} color={COLORS.accent} strokeWidth={3.4} />
        </div>
      </Stage>
      <Sparks x={SAFE_CENTER_X} y={tileY} at={6} seed="job" count={26} power={520} life={28} />
      <Caption
        lines={JOB.caption.lines}
        cues={cueFrames(JOB.caption.cues, from)}
        top={CAPTION_TOP}
        bottom={CAPTION_BOTTOM}
        size={94}
        until={duration - 6}
      />
    </AbsoluteFill>
  );
};

/* ─────────────────────────────────────────── the Plan step */

// The real screen recording when assets/rec/plan-step.mp4 is there, a grey
// labelled placeholder when it is not. The product's UI is never drawn here.
export const PlanScene: React.FC<SceneProps & {recording: string | null}> = ({from, duration, recording}) => {
  const {frame, enter, exit} = useScene(duration);
  const starts = PLAN_CAPTIONS.map((c) => Math.max(0, Math.round(c.from * FPS) - from));
  const top = STAGE_TOP - 6;
  const height = 842;
  // The recording itself is never turned, only eased in.
  const drift = recording ? 0 : Math.sin(frame / 30) * 1.6;
  return (
    <AbsoluteFill>
      <Stage enter={enter} exit={exit} rotateY={drift} lift={Math.sin(frame / 24) * 5}>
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
          <Card top={top} height={height} style={{background: '#8b9099', border: '3px solid rgba(255, 255, 255, 0.22)'}}>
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
          }}
        >
          {PLAN_CAPTIONS.map((_, i) => {
            const start = starts[i];
            const end = i + 1 < starts.length ? starts[i + 1] : duration;
            const fill = clamp01((frame - start) / (end - start));
            const active = frame >= start && frame < end;
            return (
              <div
                key={i}
                style={{
                  width: active ? 150 : 110,
                  height: 10,
                  borderRadius: 5,
                  background: 'rgba(255, 255, 255, 0.2)',
                  overflow: 'hidden',
                }}
              >
                <div style={{width: `${fill * 100}%`, height: '100%', borderRadius: 5, background: COLORS.accent}} />
              </div>
            );
          })}
        </div>
      </Stage>
      {PLAN_CAPTIONS.map((caption, i) => {
        const start = starts[i];
        const end = i + 1 < starts.length ? starts[i + 1] : duration;
        return (
          <Sequence key={i} from={start} durationInFrames={end - start} layout="none">
            <Caption
              lines={caption.lines}
              cues={cueFrames(caption.cues, from + start)}
              top={CAPTION_TOP + 56}
              bottom={CAPTION_BOTTOM}
              size={98}
              until={end - start - 5}
            />
          </Sequence>
        );
      })}
    </AbsoluteFill>
  );
};

/* ─────────────────────────────────────────── the files */

const FILE_COLORS: Record<string, string> = {lua: '#60a5fa', html: COLORS.accent, md: '#a1a1aa'};
const TYPE_EVERY = 6;
const TYPE_FOR = 5;
const ROW_HEIGHT = 118;

export const FilesScene: React.FC<SceneProps> = ({from, duration}) => {
  const {frame, fps, enter, exit} = useScene(duration);
  const startOf = (i: number): number => 3 + i * TYPE_EVERY;
  const typing = Math.min(FILES.length - 1, Math.max(0, Math.floor((frame - 3) / TYPE_EVERY)));
  const written = clamp01((frame - 3) / (TYPE_EVERY * (FILES.length - 1) + TYPE_FOR));
  const lastDone = startOf(FILES.length - 1) + TYPE_FOR;
  return (
    <AbsoluteFill>
      <Stage enter={enter} exit={exit} rotateX={2} rotateY={Math.sin(frame / 26) * -2.4} lift={Math.sin(frame / 20) * 4}>
        <Card top={STAGE_TOP} height={856}>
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
            <div style={{flex: 1}} />
            {/* How much of the resource is written. */}
            <div style={{width: 170, height: 14, borderRadius: 7, background: '#22222c', overflow: 'hidden'}}>
              <div
                style={{
                  width: `${written * 100}%`,
                  height: '100%',
                  borderRadius: 7,
                  background: `linear-gradient(90deg, ${COLORS.accent2}, ${COLORS.accent}, #fbbf24)`,
                }}
              />
            </div>
          </div>
          <div style={{position: 'relative', padding: '14px 40px 0'}}>
            {FILES.map((name, i) => {
              const t = frame - startOf(i);
              const shown = Math.round(interpolate(t, [0, TYPE_FOR], [0, name.length], clamp));
              const started = t >= 0;
              const slide = spring({frame: t, fps, config: {damping: 14, stiffness: 220, mass: 0.5}});
              const caret = i === typing && started && (shown < name.length || Math.floor(frame / 6) % 2 === 0);
              // A short glow when a name is complete.
              const done = interpolate(t, [TYPE_FOR, TYPE_FOR + 2, TYPE_FOR + 12], [0, 1, 0], clamp);
              const ext = name.split('.').pop() ?? '';
              return (
                <div
                  key={name}
                  style={{
                    position: 'relative',
                    display: 'flex',
                    alignItems: 'center',
                    gap: 26,
                    height: ROW_HEIGHT,
                    margin: '0 -18px',
                    padding: '0 18px',
                    borderRadius: 18,
                    background: `rgba(249, 115, 22, ${0.16 * done})`,
                  }}
                >
                  <FileIcon
                    size={60}
                    color={FILE_COLORS[ext] ?? COLORS.muted}
                    strokeWidth={1.8}
                    style={{
                      opacity: started ? 1 : 0.1,
                      transform: `scale(${started ? 0.5 + 0.5 * slide : 1})`,
                    }}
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
                      transform: `translateX(${started ? (1 - slide) * -26 : 0}px)`,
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
                        boxShadow: '0 0 22px rgba(249, 115, 22, 0.9)',
                        opacity: caret ? 1 : 0,
                      }}
                    />
                  </div>
                </div>
              );
            })}
          </div>
          <Shine from={lastDone + 2} to={lastDone + 20} opacity={0.12} />
        </Card>
      </Stage>
      <Caption
        lines={FILES_CAPTION.lines}
        cues={cueFrames(FILES_CAPTION.cues, from)}
        top={CAPTION_TOP}
        bottom={CAPTION_BOTTOM}
        size={100}
        until={duration - 6}
      />
    </AbsoluteFill>
  );
};

/* ─────────────────────────────────────────── the end card */

export const EndScene: React.FC = () => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const mark = spring({frame, fps, config: {damping: 10, stiffness: 150, mass: 0.8}});
  const line = spring({frame: frame - 24, fps, config: {damping: 16, stiffness: 150}});
  const rule = easeOut((frame - 16) / 12);
  const glow = 0.85 + 0.15 * Math.sin(frame / 6);
  const markY = SAFE.top + (SAFE.bottom - SAFE.top) / 2 - 190;
  return (
    <AbsoluteFill>
      <AbsoluteFill
        style={{
          background:
            'radial-gradient(900px 760px at 47% 44%, rgba(249, 115, 22, 0.34), rgba(249, 115, 22, 0.07) 55%, rgba(7, 7, 11, 0) 75%)',
          opacity: clamp01(mark) * glow,
        }}
      />
      <Shockwave x={SAFE_CENTER_X} y={markY} at={2} size={1500} length={20} width={12} />
      <Sparks x={SAFE_CENTER_X} y={markY} at={3} seed="end" count={30} power={620} life={30} />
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
          transform: `scale(${1 + 0.035 * clamp01(frame / 60)})`,
        }}
      >
        <Img
          src={staticFile('brand/mark.png')}
          style={{
            width: 300,
            height: 'auto',
            opacity: clamp01(mark * 1.5),
            transform: `scale(${0.3 + 0.7 * mark}) rotate(${(1 - clamp01(mark)) * -14}deg)`,
            filter: `drop-shadow(0 24px ${50 * glow}px rgba(249, 115, 22, 0.55))`,
          }}
        />
        {/* The address rises letter by letter. */}
        <div
          style={{
            marginTop: 70,
            fontWeight: 900,
            fontSize: 164,
            lineHeight: 1,
            letterSpacing: '-0.03em',
            color: COLORS.text,
            whiteSpace: 'nowrap',
            ...outline(64),
          }}
        >
          {END.url.split('').map((letter, i) => {
            const rise = spring({frame: frame - 6 - i * 1.4, fps, config: {damping: 11, stiffness: 210, mass: 0.6}});
            return (
              <span
                key={i}
                style={{
                  display: 'inline-block',
                  opacity: clamp01(rise * 1.6),
                  transform: `translateY(${(1 - rise) * 90}px) scale(${0.7 + 0.3 * rise})`,
                }}
              >
                {letter}
              </span>
            );
          })}
        </div>
        <div
          style={{
            marginTop: 34,
            width: 560 * rule,
            height: 10,
            borderRadius: 5,
            background: `linear-gradient(90deg, ${COLORS.accent2}, ${COLORS.accent}, #fbbf24)`,
            boxShadow: `0 0 ${26 * glow}px rgba(249, 115, 22, 0.75)`,
          }}
        />
        <div
          style={{
            marginTop: 48,
            fontWeight: 700,
            fontSize: 45,
            lineHeight: 1.2,
            color: '#e4e4ec',
            opacity: clamp01(line),
            transform: `translateY(${(1 - line) * 26}px)`,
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
