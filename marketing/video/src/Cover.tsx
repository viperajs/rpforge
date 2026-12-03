// The cover of each cut. The hook is the home page's own hero (pages/Home.tsx:
// eyebrow "FiveM script generator", "Describe a script. / Get every file."),
// beside the replayed build's files as the home page lists them
// (components/home/BuildReplay.tsx, lib/demos/coffeeShop.ts) and the mascot
// at its anvil. 9:16 keeps everything inside the platforms' safe area.
import { AbsoluteFill, useVideoConfig } from 'remotion';
import { COFFEE_SHOP } from '../../../frontend-react/src/lib/demos/coffeeShop';
import { fwClass } from '../../../frontend-react/src/lib/format';
import { Background } from './components/Stage';
import { Mascot, compose, restPose } from './components/Mascot';
import { Sparks } from './components/Fx';
import { BrandMark, FRAMEWORKS, FwMark, Icon, UI, Wordmark } from './components/ui';
import { Anvil } from './scenes/Reveal';

const FILES = COFFEE_SHOP.files.map((f) => ({ name: f.name, lines: f.content.split('\n').length }));

function FilesCard({ width, scale, tilt }: { width: number; scale: number; tilt: number }) {
  return (
    <div style={{ transform: `perspective(1800px) rotateY(${tilt}deg) rotateX(4deg)`, transformOrigin: 'center', filter: 'drop-shadow(0 40px 60px rgba(0,0,0,0.65))' }}>
      <UI width={width / scale} scale={scale}>
        <div className="frame frame-lit">
          <div className="frame-bar">
            <span className="truncate"><b>ScriptForge</b> / {COFFEE_SHOP.folder}</span>
            <span className={`fw-badge ${fwClass(COFFEE_SHOP.framework)}`}>{COFFEE_SHOP.framework}</span>
          </div>
          <div className="replay-progress" style={{ ['--p' as string]: 1 } as React.CSSProperties} aria-hidden="true" />
          <div style={{ padding: 18 }}>
            <ul className="replay-files" style={{ gap: 8, fontSize: '0.8rem' }}>
              {FILES.map((f) => (
                <li key={f.name} data-state="done">
                  <Icon name="check" />
                  <span className="truncate">{f.name}</span>
                  <small>{f.lines} lines</small>
                </li>
              ))}
            </ul>
          </div>
        </div>
      </UI>
    </div>
  );
}

function Headline({ size, align }: { size: number; align: 'center' | 'left' }) {
  return (
    <div style={{ textAlign: align }}>
      <div className="eyebrow" style={{ fontSize: size * 0.24, justifyContent: align === 'center' ? 'center' : undefined, display: 'flex', marginBottom: size * 0.3 }}>
        FiveM script generator
      </div>
      <h1 style={{ fontFamily: 'Outfit, system-ui, sans-serif', fontWeight: 700, fontSize: size, lineHeight: 1.07, letterSpacing: '-0.018em', color: '#f0f0f5', margin: 0, textShadow: '0 8px 40px rgba(0,0,0,0.7)' }}>
        Describe a script.<br />
        <span style={{ color: '#ff9144' }}>Get every file.</span>
      </h1>
    </div>
  );
}

function Frameworks({ size }: { size: number }) {
  return (
    <div style={{ display: 'flex', alignItems: 'center', gap: size * 0.9, fontFamily: 'Outfit, system-ui, sans-serif', fontWeight: 600, fontSize: size, color: '#d4d4dc' }}>
      {FRAMEWORKS.map((fw) => (
        <span key={fw} style={{ display: 'flex', alignItems: 'center', gap: size * 0.4 }}>
          <FwMark fw={fw} size={size * 1.25} /> {fw}
        </span>
      ))}
    </div>
  );
}

export function Cover() {
  const { width, height } = useVideoConfig();
  const P = height > width;
  // The mascot holds its hammer up over the anvil, sparks still in the air.
  const mascot = P
    ? compose(restPose(910, 1265, 1.05, -1), { armR: -150, armL: 40, expression: 'happy', glow: 0.9, look: -0.6, lean: 3 })
    : compose(restPose(1040, 965, 1.3, 1), { armR: -150, armL: 40, expression: 'happy', glow: 0.9, look: 0.7, lean: -3 });
  const anvil = { x: 1260, top: 852, w: 220 };

  return (
    <AbsoluteFill className="video-root">
      <Background frame={40} heat={0.55} pan={180} />
      {P ? (
        <>
          <div style={{ position: 'absolute', left: 60, right: 60, top: 250 }}>
            <Headline size={112} align="center" />
          </div>
          <div style={{ position: 'absolute', left: 70, top: 640, width: 700 }}>
            <FilesCard width={700} scale={1.85} tilt={-8} />
          </div>
          <Mascot pose={mascot} frame={30} mouth="E" mouthFrame={0} />
          <div style={{ position: 'absolute', left: 0, right: 0, top: 1335, display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 18 }}>
            <BrandMark height={50} />
            <Wordmark size={74} />
            <span style={{ marginLeft: 16, fontFamily: '"JetBrains Mono", monospace', fontWeight: 700, fontSize: 40, color: '#fdba74' }}>rpforge.co</span>
          </div>
          <div style={{ position: 'absolute', left: 0, right: 0, top: 1450, display: 'flex', justifyContent: 'center' }}>
            <Frameworks size={34} />
          </div>
        </>
      ) : (
        <>
          <div style={{ position: 'absolute', left: 110, top: 150, width: 860 }}>
            <Headline size={104} align="left" />
          </div>
          <div style={{ position: 'absolute', left: 110, top: 560, display: 'flex', alignItems: 'center', gap: 20 }}>
            <BrandMark height={50} />
            <Wordmark size={72} />
            <span style={{ marginLeft: 18, fontFamily: '"JetBrains Mono", monospace', fontWeight: 700, fontSize: 38, color: '#fdba74' }}>rpforge.co</span>
          </div>
          <div style={{ position: 'absolute', left: 110, top: 690 }}>
            <Frameworks size={32} />
          </div>
          <div style={{ position: 'absolute', left: 1180, top: 110, width: 640 }}>
            <FilesCard width={640} scale={1.75} tilt={-10} />
          </div>
          <Anvil x={anvil.x} top={anvil.top} w={anvil.w} glow={0.9} />
          <Sparks frame={18} at={12} x={anvil.x - 20} y={anvil.top + 6} count={34} power={1.2} seed={7} spread={1.5} />
          <Mascot pose={mascot} frame={30} mouth="E" mouthFrame={0} />
        </>
      )}
    </AbsoluteFill>
  );
}
