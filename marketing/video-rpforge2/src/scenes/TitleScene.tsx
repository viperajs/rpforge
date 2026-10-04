import {AbsoluteFill, useCurrentFrame} from 'remotion';
import {rise, sceneOpacity} from '../anim';
import {useLayout} from '../layout';
import {C, F, gradientText} from '../theme';

// 0–60: the name, then what it runs on.
export const TitleScene: React.FC<{duration: number}> = ({duration}) => {
  const frame = useCurrentFrame();
  const {top, bottom, side, vertical} = useLayout();
  return (
    <AbsoluteFill
      style={{
        opacity: sceneOpacity(frame, duration, 1, 10),
        padding: `${top}px ${side}px ${bottom}px`,
        justifyContent: 'center',
        alignItems: 'center',
        textAlign: 'center',
      }}
    >
      <div
        style={{
          ...rise(frame, 0, 20, 20),
          fontFamily: F.display,
          fontWeight: 800,
          fontSize: vertical ? 168 : 160,
          lineHeight: 1,
          letterSpacing: '-0.02em',
          color: C.text,
        }}
      >
        RPForge <span style={gradientText}>2.0</span>
      </div>
      <div
        style={{
          ...rise(frame, 16, 18, 16),
          marginTop: 40,
          fontFamily: F.sans,
          fontWeight: 500,
          fontSize: 58,
          color: C.textSoft,
        }}
      >
        runs on Claude Opus 5.5
      </div>
    </AbsoluteFill>
  );
};
