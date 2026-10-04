import {AbsoluteFill, useCurrentFrame} from 'remotion';
import {rise, sceneOpacity} from '../anim';
import {useLayout} from '../layout';
import {C, F, gradientText} from '../theme';

// 540–600: holds to the last frame.
export const OutroScene: React.FC<{duration: number}> = ({duration}) => {
  const frame = useCurrentFrame();
  const {top, bottom, side, vertical} = useLayout();
  return (
    <AbsoluteFill
      style={{
        opacity: sceneOpacity(frame, duration + 10, 10, 1),
        padding: `${top}px ${side}px ${bottom}px`,
        justifyContent: 'center',
        alignItems: 'center',
        textAlign: 'center',
      }}
    >
      <div style={{...rise(frame, 0, 18, 18), fontFamily: F.display, fontWeight: 800, fontSize: vertical ? 150 : 140, lineHeight: 1, ...gradientText}}>
        rpforge.co
      </div>
      <div
        style={{
          ...rise(frame, 10, 18, 14),
          marginTop: 48,
          padding: '20px 34px',
          borderRadius: 18,
          border: '2px solid rgba(249,115,22,0.5)',
          fontFamily: F.sans,
          fontWeight: 500,
          fontSize: vertical ? 46 : 44,
          lineHeight: 1.3,
          color: C.text,
        }}
      >
        Free trial: 5 Standard generations
      </div>
    </AbsoluteFill>
  );
};
