import {Easing, useCurrentFrame} from 'remotion';
import {ramp, slam} from '../fx';
import {Shell} from '../Stage';
import {C, F, gradientText} from '../theme';
import {at, EV} from '../time';
import {Headline} from '../ui/bits';
import type {SceneProps} from './types';

// Beats 0-3: three lines slam in on the first three beats, then the camera
// pushes in over the riser into the drop.
export const Hook: React.FC<SceneProps> = (p) => {
  const f = useCurrentFrame();
  const [l1, l2, l3] = EV.hookLines.map((b) => at('hook', b));
  const push = 1 + 0.06 * ramp(f, at('hook', 3), p.dur, Easing.in(Easing.quad));
  return (
    <Shell {...p}>
      <div style={{textAlign: 'center', transform: `scale(${push})`}}>
        <div style={{...slam(f, l1), display: 'inline-block', marginBottom: 40, padding: '10px 26px', borderRadius: 999,
          border: '2px solid rgba(249,115,22,0.5)', fontFamily: F.display, fontWeight: 700, fontSize: 26,
          letterSpacing: '0.16em', color: C.accent}}>
          NEW IN SCRIPTFORGE
        </div>
        <Headline size={84} style={slam(f, l1)}>Every RP Forge script</Headline>
        <Headline size={84} style={{...slam(f, l2), marginTop: 10}}>
          now gets{' '}
          <span style={{position: 'relative', display: 'inline-block'}}>
            <span style={gradientText}>checked</span>
            <span style={{position: 'absolute', left: 0, bottom: -6, height: 10, borderRadius: 6, width: `${100 * ramp(f, l2 + 5, l2 + 13)}%`,
              background: `linear-gradient(90deg, ${C.accent}, ${C.accent2})`, boxShadow: '0 0 24px rgba(249,115,22,0.8)'}} />
          </span>
        </Headline>
        <div style={{...slam(f, l3), marginTop: 34, fontFamily: F.sans, fontWeight: 500, fontSize: 50, color: C.muted}}>
          before you get it.
        </div>
      </div>
    </Shell>
  );
};
