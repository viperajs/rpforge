import {AbsoluteFill, useCurrentFrame} from 'remotion';
import {rise, sceneOpacity} from '../anim';
import {useLayout} from '../layout';
import {C, F} from '../theme';

// The Framework dropdown's options (frontend-react/src/components/chat/Composer.tsx).
// Shown as "QBCore · ESX" / "Qbox · Standalone" so no line ends on a dot.
const ROWS = [['QBCore', 'ESX'], ['Qbox', 'Standalone']];

// 450–540.
export const FrameworksScene: React.FC<{duration: number}> = ({duration}) => {
  const frame = useCurrentFrame();
  const {top, bottom, side, vertical} = useLayout();
  const size = vertical ? 92 : 96;
  return (
    <AbsoluteFill
      style={{
        opacity: sceneOpacity(frame, duration),
        padding: `${top}px ${side}px ${bottom}px`,
        justifyContent: 'center',
        alignItems: 'center',
        textAlign: 'center',
      }}
    >
      <div style={{...rise(frame, 0, 16, 16), fontFamily: F.sans, fontWeight: 500, fontSize: 44, color: C.muted, marginBottom: 44}}>
        Pick your framework
      </div>
      <div style={{fontFamily: F.display, fontWeight: 700, fontSize: size, lineHeight: 1.25, color: C.text}}>
        {ROWS.map((row, r) => (
          <div key={r} style={{display: 'flex', justifyContent: 'center', whiteSpace: 'nowrap'}}>
            {row.map((name, j) => {
              const i = r * 2 + j;
              return (
                <span key={name} style={rise(frame, 6 + i * 8, 16, 18)}>
                  {j > 0 && <span style={{color: C.accent, margin: '0 0.3em'}}>·</span>}
                  {name}
                </span>
              );
            })}
          </div>
        ))}
      </div>
    </AbsoluteFill>
  );
};
