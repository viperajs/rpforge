import {AbsoluteFill} from 'remotion';
import {C} from './theme';

/** body + body::before dot grid + .hero-gradient from the site's index.css. */
export const Background: React.FC = () => (
  <AbsoluteFill style={{backgroundColor: C.bg}}>
    <AbsoluteFill
      style={{
        backgroundImage: 'radial-gradient(circle, rgba(255,255,255,0.055) 1.5px, transparent 1.5px)',
        backgroundSize: '40px 40px',
      }}
    />
    <AbsoluteFill
      style={{
        background: 'radial-gradient(ellipse 90% 60% at 50% -10%, rgba(249,115,22,0.12) 0%, transparent 65%)',
      }}
    />
  </AbsoluteFill>
);
