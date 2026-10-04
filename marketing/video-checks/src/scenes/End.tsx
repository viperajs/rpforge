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
        <Img src={staticFile('mark.png')} style={{...popIn(f, 0), width: 250, height: 'auto'}} />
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
