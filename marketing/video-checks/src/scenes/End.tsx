import {Img, staticFile, useCurrentFrame} from 'remotion';
import {popIn, rise, slam} from '../fx';
import {Shell} from '../Stage';
import {C, F, gradientText} from '../theme';
import {at, EV} from '../time';
import type {SceneProps} from './types';

// Beats 36-39: the end card on the final hit; holds to the last frame.
export const End: React.FC<SceneProps> = (p) => {
  const f = useCurrentFrame();
  return (
    <Shell {...p}>
      <div style={{display: 'flex', flexDirection: 'column', alignItems: 'center', textAlign: 'center'}}>
        <div style={{position: 'relative', display: 'flex', justifyContent: 'center'}}>
          <div style={{position: 'absolute', left: '50%', top: '50%', width: 1300, height: 1300, marginLeft: -650, marginTop: -650,
            borderRadius: '50%', opacity: 0.55 * Math.min(1, f / 6), transform: `rotate(${f * 0.6}deg)`,
            background: 'repeating-conic-gradient(rgba(249,115,22,0.16) 0deg 6deg, transparent 6deg 18deg)',
            WebkitMaskImage: 'radial-gradient(circle, #000 0%, transparent 62%)', maskImage: 'radial-gradient(circle, #000 0%, transparent 62%)'}} />
          <Img src={staticFile('mark.png')} style={{...popIn(f, 0), position: 'relative', width: 250, height: 'auto',
            filter: `drop-shadow(0 0 ${30 + 30 * Math.exp(-f / 10)}px rgba(249,115,22,0.55))`}} />
        </div>
        <div style={{...slam(f, 2), ...gradientText, marginTop: 34, fontFamily: F.display, fontWeight: 800, fontSize: 148, lineHeight: 1, letterSpacing: '-0.02em'}}>
          rpforge.co
        </div>
        <div style={{...rise(f, at('end', EV.endLine), 8, 14), marginTop: 40, fontFamily: F.sans, fontWeight: 600, fontSize: 46, color: C.text}}>
          Failed builds are never charged.
        </div>
        <div style={{...rise(f, at('end', EV.endFrameworks), 8, 12), marginTop: 18, fontFamily: F.sans, fontWeight: 500, fontSize: 32, color: C.muted}}>
          QBCore · ESX · Qbox · Standalone
        </div>
      </div>
    </Shell>
  );
};
