import {AbsoluteFill, Easing, useCurrentFrame} from 'remotion';
import {ramp} from './fx';
import {useLayout} from './layout';
import {C} from './theme';
import {DROPS, KICKS} from './time';

/** body + dot grid + .hero-gradient from the site, with a glow that breathes on every kick. */
export const Background: React.FC = () => {
  const f = useCurrentFrame();
  let last = -1;
  for (const k of KICKS) if (k <= f) last = k;
  const pulse = last < 0 ? 0 : Math.exp(-(f - last) / 5);
  const x = 50 + 9 * Math.sin(f / 95);
  return (
    <AbsoluteFill style={{backgroundColor: C.bg}}>
      <AbsoluteFill style={{backgroundImage: 'radial-gradient(circle, rgba(255,255,255,0.055) 1.5px, transparent 1.5px)', backgroundSize: '40px 40px'}} />
      <AbsoluteFill style={{background: `radial-gradient(ellipse 95% 55% at ${x}% -8%, rgba(249,115,22,${0.11 + 0.08 * pulse}) 0%, transparent 66%)`}} />
      <AbsoluteFill style={{background: `radial-gradient(ellipse 70% 40% at ${100 - x}% 108%, rgba(239,68,68,${0.05 + 0.04 * pulse}) 0%, transparent 70%)`}} />
      <AbsoluteFill style={{background: 'radial-gradient(ellipse at center, transparent 58%, rgba(0,0,0,0.5) 100%)'}} />
    </AbsoluteFill>
  );
};

/** A soft light hit on each drop. */
export const Flash: React.FC = () => {
  const f = useCurrentFrame();
  let o = 0;
  for (const d of DROPS) if (f >= d && f < d + 6) o = Math.max(o, 0.26 * Math.pow(1 - (f - d) / 6, 1.5));
  if (!o) return null;
  return <AbsoluteFill style={{background: 'radial-gradient(circle at 50% 40%, rgba(255,237,213,0.95) 0%, rgba(249,115,22,0.7) 45%, rgba(249,115,22,0) 80%)', opacity: o, mixBlendMode: 'screen'}} />;
};

export type Move = 'punch' | 'whip' | 'none';

/** The "camera" every scene sits in: how it enters, a slow push-in while it
 *  plays, and a whip out when the next cut is a whip. Content is laid out
 *  inside the platform-safe box. */
export const Shell: React.FC<{
  dur: number; enter: Move; exit: Move; children: React.ReactNode; center?: boolean; transform?: string;
}> = ({dur, enter, exit, children, center = true, transform = ''}) => {
  const f = useCurrentFrame();
  const {top, bottom, side} = useLayout();
  let tx = 0, blur = 0, opacity = 1;
  let scale = 1 + 0.025 * (f / dur);
  if (enter === 'punch') scale *= 1.08 - 0.08 * ramp(f, 0, 9);
  if (enter === 'whip') {
    const p = ramp(f, 0, 7, Easing.out(Easing.quad));
    tx += (1 - p) * 130; blur += (1 - p) * 10;
  }
  if (exit === 'whip') {
    const p = ramp(f, dur - 4, dur, Easing.in(Easing.quad));
    tx -= p * 150; blur += p * 10; opacity = 1 - 0.55 * p;
  }
  return (
    <AbsoluteFill style={{transform: `translateX(${tx}px) scale(${scale}) ${transform}`, filter: blur > 0.05 ? `blur(${blur}px)` : undefined, opacity}}>
      <AbsoluteFill style={{padding: `${top}px ${side}px ${bottom}px`, display: 'flex', flexDirection: 'column',
        justifyContent: center ? 'center' : 'flex-start'}}>
        {children}
      </AbsoluteFill>
    </AbsoluteFill>
  );
};
