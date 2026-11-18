/**
 * Shot 5 — the product (10–14 s). The camera lands in a ScriptForge window,
 * drawn for the ad (an illustration of the flow, not a screen capture):
 *
 *   10.0  "you / DESCRIBE IT."        the prompt types itself, a framework is picked
 *   11.0  "RP Forge / BUILDS IT."     the files are written one a sixteenth, the checks tick
 *   12.75                             "SCRIPT READY"
 *   13.0  "your server, / SCRIPT BY SCRIPT."   four more requests land, one an eighth
 */
import type { ReactNode } from 'react';
import { AbsoluteFill, Img, staticFile } from 'remotion';
import { bump, clamp, ease, easeIn, lerp, prog } from '../../kit/motion';
import { Embers, Flash } from '../fx/Overlays';
import { backOut, burst, expoOut, RgbTxt, Rise, Slam, Txt, typed } from '../fx/Type';
import { F, HEAT, K, useBox } from '../theme';
import { CHECKS, CUE, CUT, FILES, MORE_PROMPTS, PROMPT } from '../timing';

const WIN = { w: 760, h: 770 };
const fileAt = (k: number) => CUE.builds + k * 0.125;
const checkAt = (k: number) => CUE.checks + k * 0.25;
const moreAt = (k: number) => CUE.chips + k * 0.25;

/** A tick in a disc; the stroke draws itself from `at`. */
const Tick: React.FC<{ t: number; at: number; size: number; tone?: string }> = ({ t, at, size, tone = K.ok }) => {
  const p = prog(t, at, at + 0.16);
  return (
    <svg width={size} height={size} viewBox="0 0 44 44" style={{ flex: 'none', transform: `scale(${t < at ? 0 : backOut(prog(t, at, at + 0.2), 2.6)})` }}>
      <circle cx={22} cy={22} r={22} fill={tone} opacity={0.2} />
      <circle cx={22} cy={22} r={15.5} fill={tone} />
      <path d="M14.5 22.5 L19.6 27.4 L29.5 17" fill="none" stroke="#07070b" strokeWidth={4.4} strokeLinecap="round" strokeLinejoin="round" strokeDasharray={24} strokeDashoffset={24 * (1 - p)} />
    </svg>
  );
};

const label = { fontFamily: F.ui, fontWeight: 700, fontSize: 21, letterSpacing: '0.18em', color: K.subtle } as const;

/** 10–11 s: the request is typed, a framework is picked, Generate is pressed on the bar. */
const Describe: React.FC<{ t: number }> = ({ t }) => {
  const text = typed(PROMPT, t, CUE.typeFrom, CUE.typeTo);
  const caret = Math.floor(t * 4) % 2 === 0 || (t > CUE.typeFrom && t < CUE.typeTo) ? 1 : 0.15;
  const press = prog(t, CUE.builds - 0.1, CUE.builds);
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>
      <div style={{ display: 'flex', gap: 6, padding: 6, borderRadius: 16, background: 'rgba(255,255,255,0.05)' }}>
        {['Generate', 'Convert', 'Fix'].map((m, k) => (
          <div key={m} style={{ flex: 1, height: 50, display: 'flex', alignItems: 'center', justifyContent: 'center', borderRadius: 11, fontFamily: F.ui, fontWeight: 700, fontSize: 25,
            color: k === 0 ? '#ffffff' : K.subtle, background: k === 0 ? K.surface2 : 'transparent', boxShadow: k === 0 ? '0 0 0 1px rgba(255,255,255,0.1)' : undefined }}>{m}</div>
        ))}
      </div>
      <div style={label}>DESCRIBE YOUR FIVEM SCRIPT</div>
      <div style={{ minHeight: 178, padding: '26px 28px', borderRadius: 20, background: K.surface2, boxSizing: 'border-box',
        boxShadow: `0 0 0 2.5px ${K.orange}, 0 0 ${30 + 26 * bump(t, CUE.typeFrom, 4)}px rgba(249,115,22,0.45)` }}>
        <span style={{ fontFamily: F.ui, fontWeight: 600, fontSize: 46, lineHeight: 1.32, color: '#ffffff' }}>
          {text}<span style={{ display: 'inline-block', width: 4, height: '1.05em', marginLeft: 4, verticalAlign: '-0.18em', background: K.orange, opacity: caret }} />
        </span>
      </div>
      <div style={{ display: 'flex', gap: 14 }}>
        {['QBCore', 'ESX', 'Qbox'].map((fw, k) => {
          const on = k === 0, pick = on ? bump(t, CUE.describe + 0.12, 7) : 0;
          return (
            <div key={fw} style={{ padding: '13px 26px', borderRadius: 999, fontFamily: F.ui, fontWeight: 700, fontSize: 27, transform: `scale(${1 + 0.14 * pick})`,
              color: on ? '#ffffff' : K.muted, background: on ? 'rgba(249,115,22,0.2)' : 'rgba(255,255,255,0.05)', boxShadow: on ? `0 0 0 2px ${K.orange}` : '0 0 0 1px rgba(255,255,255,0.08)' }}>{fw}</div>
          );
        })}
      </div>
      <div style={{ height: 92, borderRadius: 20, background: HEAT, display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 14,
        fontFamily: F.ui, fontWeight: 800, fontSize: 34, color: '#ffffff', transform: `scale(${1 - 0.05 * Math.sin(Math.PI * press)})`,
        boxShadow: `0 18px 50px -14px rgba(249,115,22,${0.6 + 0.4 * press})` }}>
        Generate script
        <svg width={34} height={34} viewBox="0 0 24 24"><path d="M5 12h13M12 5l7 7-7 7" fill="none" stroke="#ffffff" strokeWidth={3} strokeLinecap="round" strokeLinejoin="round" /></svg>
      </div>
      {[0.5, 0.3].map((o, k) => <div key={k} style={{ height: 44, borderRadius: 12, background: `rgba(255,255,255,${0.1 * o})`, width: `${100 - k * 16}%` }} />)}
    </div>
  );
};

/** 11–13 s: the files are written, the checks pass, the script is ready. */
const Builds: React.FC<{ t: number }> = ({ t }) => {
  const done = t >= CUE.ready, bar = ease(prog(t, CUE.builds, CUE.checks));
  const banner = t < CUE.ready ? 0 : backOut(prog(t, CUE.ready, CUE.ready + 0.22), 2);
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 14, height: '100%' }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 14, padding: '15px 20px', borderRadius: 14, background: K.surface2 }}>
        <span style={{ width: 12, height: 12, borderRadius: 6, background: K.orange, boxShadow: `0 0 12px ${K.orange}`, flex: 'none' }} />
        <span style={{ fontFamily: F.mono, fontWeight: 600, fontSize: 27, color: '#ffffff', whiteSpace: 'nowrap' }}>{PROMPT}</span>
      </div>
      <div style={{ height: 8, borderRadius: 4, background: 'rgba(255,255,255,0.07)', overflow: 'hidden' }}>
        <div style={{ height: '100%', width: `${bar * 100}%`, background: done ? K.ok : HEAT, boxShadow: `0 0 16px ${done ? K.ok : K.orange}` }} />
      </div>
      <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
        {FILES.map((f, k) => {
          const at = fileAt(k);
          if (t < at) return <div key={f} style={{ height: 54 }} />;
          const e = expoOut(prog(t, at, at + 0.16));
          return (
            <div key={f} style={{ height: 54, display: 'flex', alignItems: 'center', gap: 16, padding: '0 16px', borderRadius: 12, boxSizing: 'border-box',
              background: `rgba(249,115,22,${0.2 * bump(t, at, 7) + 0.04})`, transform: `translateX(${(1 - e) * -34}px)`, opacity: clamp(e * 2) }}>
              <svg width={26} height={30} viewBox="0 0 26 30" style={{ flex: 'none' }}>
                <path d="M3 1.5h13l7 7V28.5H3z" fill="none" stroke={K.orange} strokeWidth={2.4} strokeLinejoin="round" /><path d="M16 1.5v7h7" fill="none" stroke={K.orange} strokeWidth={2.4} strokeLinejoin="round" />
              </svg>
              <span style={{ fontFamily: F.mono, fontWeight: 600, fontSize: 28, color: '#ffffff', flex: 1 }}>{f}</span>
              <Tick t={t} at={at + 0.22} size={32} />
            </div>
          );
        })}
      </div>
      <div style={{ display: 'flex', gap: 10, marginTop: 4 }}>
        {CHECKS.map((c, k) => {
          const at = checkAt(k), on = t >= at;
          return (
            <div key={c} style={{ flex: 1, height: 62, display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 8, borderRadius: 14, whiteSpace: 'nowrap',
              fontFamily: F.ui, fontWeight: 700, fontSize: 20, color: on ? '#ffffff' : K.subtle, transform: `scale(${1 + 0.1 * bump(t, at, 8)})`,
              background: on ? 'rgba(52,211,153,0.16)' : 'rgba(255,255,255,0.04)', boxShadow: on ? `0 0 0 2px ${K.ok}` : '0 0 0 1px rgba(255,255,255,0.08)' }}>
              {on && <Tick t={t} at={at} size={26} />}{c}
            </div>
          );
        })}
      </div>
      {banner > 0 && (
        <div style={{ position: 'absolute', left: 0, right: 0, top: 118, height: 432, background: 'rgba(12,12,18,0.8)', opacity: clamp(banner * 3) }} />
      )}
      {banner > 0 && (
        <div style={{ position: 'absolute', left: 24, right: 24, top: 250, height: 168, borderRadius: 24, display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 22,
          background: 'linear-gradient(120deg, #0f3d2e 0%, #116149 100%)', transform: `scale(${0.7 + 0.3 * banner})`, opacity: clamp(banner * 3),
          boxShadow: `0 0 0 3px ${K.ok}, 0 0 ${60 + 80 * bump(t, CUE.ready, 5)}px rgba(52,211,153,0.6)` }}>
          <Tick t={t} at={CUE.ready + 0.04} size={88} />
          <Txt text="Script ready" face={{ size: 98, color: '#ffffff' }} />
        </div>
      )}
    </div>
  );
};

/** 13–14 s: the script joins the server, and four more requests land beside it. */
const Server: React.FC<{ t: number }> = ({ t }) => {
  const rows = [PROMPT, ...MORE_PROMPTS];
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 13 }}>
      <div style={label}>YOUR SERVER · FIVEM</div>
      {rows.map((r, k) => {
        const at = k === 0 ? CUE.chips - 1 : moreAt(k - 1);
        if (t < at) return null;
        const e = backOut(prog(t, at, at + 0.2), 1.6);
        return (
          <div key={r} style={{ height: 106, display: 'flex', alignItems: 'center', gap: 20, padding: '0 24px', borderRadius: 18, boxSizing: 'border-box', background: K.surface2,
            transform: `translateX(${(1 - e) * 70}px) scale(${0.94 + 0.06 * e})`, opacity: clamp(e * 2),
            boxShadow: `0 0 0 ${1 + 2 * bump(t, at, 6)}px rgba(249,115,22,${0.25 + 0.75 * bump(t, at, 6)}), 0 0 ${40 * bump(t, at, 6)}px rgba(249,115,22,0.5)` }}>
            <span style={{ width: 16, height: 16, borderRadius: 4, background: HEAT, transform: 'rotate(45deg)', flex: 'none' }} />
            <span style={{ fontFamily: F.ui, fontWeight: 600, fontSize: 30, color: '#ffffff', flex: 1, whiteSpace: 'nowrap' }}>{r}</span>
            <Tick t={t} at={k === 0 ? CUE.chips - 1 : at + 0.1} size={46} />
          </div>
        );
      })}
    </div>
  );
};

const Head: React.FC<{ t: number; from: number; to: number; align: string; children: ReactNode }> = ({ t, from, to, align, children }) => {
  if (t < from || t >= to) return null;
  return <div style={{ display: 'flex', flexDirection: 'column', alignItems: align }}>{children}</div>;
};

export const Product: React.FC<{ t: number }> = ({ t }) => {
  const { portrait, safe } = useBox();
  const col = portrait ? { x: safe.x + 15, w: safe.w - 30, top: 318, align: 'center' } : { x: 290, w: 660, top: 300, align: 'flex-start' };
  const win = portrait ? { x: 160, y: 650, s: 1 } : { x: 1010, y: 172, s: 0.85 };
  const origin = portrait ? '50% 50%' : '0% 50%';
  const land = expoOut(prog(t, CUT.product, CUT.product + 0.3));
  const kick = 0.035 * (bump(t, CUE.builds, 9) + bump(t, CUE.chips, 9)) + 0.05 * bump(t, CUE.ready, 8);
  const leave = easeIn(prog(t, CUT.proof - 0.12, CUT.proof));
  const ready = t >= CUE.ready && t < CUE.chips;
  const small = { size: portrait ? 100 : 84, weight: 700, tracking: 0.08, color: '#ffffff' };
  const big = portrait ? 220 : 176;
  const glowAt = win.x + (WIN.w * win.s) / 2, glowY = win.y + (WIN.h * win.s) / 2;
  return (
    <AbsoluteFill style={{ background: K.bg, transform: `translateX(${-leave * 100}%)`, filter: leave > 0.02 ? `blur(${(leave * 22).toFixed(1)}px)` : undefined }}>
      <AbsoluteFill style={{ background: `radial-gradient(ellipse 70% 44% at ${glowAt}px ${glowY}px, rgba(${ready ? '52,211,153' : '239,68,68'},${0.3 + 0.2 * bump(t, CUE.ready, 4)}) 0%, rgba(249,115,22,0.1) 50%, rgba(7,7,11,0) 100%)` }} />
      <Embers t={t} n={36} seed="product" />

      <div style={{ position: 'absolute', left: col.x, width: col.w, top: col.top }}>
        <Head t={t} from={CUT.product} to={CUE.builds} align={col.align}>
          <Rise t={t} at={CUE.describe}><Txt text="you" width={col.w} face={small} /></Rise>
          <Slam t={t} at={CUE.describe + 0.04} from={1.9} dur={0.16} origin={origin}>
            <RgbTxt text="DESCRIBE IT." width={col.w} split={22 * burst(t, CUE.describe + 0.04, 0.22)} face={{ size: big, color: '#ffffff' }} />
          </Slam>
        </Head>
        <Head t={t} from={CUE.builds} to={CUE.chips} align={col.align}>
          <Rise t={t} at={CUE.builds} dur={0.2}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 18, height: portrait ? 100 : 84 }}>
              <Img src={staticFile('brand/mark.png')} style={{ height: portrait ? 78 : 66, width: portrait ? 156 : 132 }} />
              <span style={{ fontFamily: F.brand, fontWeight: 800, fontSize: portrait ? 84 : 70, letterSpacing: '-0.035em', lineHeight: 1, color: '#ffffff' }}>
                RP <span style={{ backgroundImage: HEAT, WebkitBackgroundClip: 'text', backgroundClip: 'text', color: 'transparent' }}>Forge</span>
              </span>
            </div>
          </Rise>
          <Slam t={t} at={CUE.builds + 0.04} from={1.9} dur={0.16} origin={origin}>
            <RgbTxt text="BUILDS IT." width={col.w} split={22 * burst(t, CUE.builds + 0.04, 0.22)} face={{ size: big, fill: HEAT, glow: '0 0 54px rgba(249,115,22,0.6)' }} />
          </Slam>
        </Head>
        <Head t={t} from={CUE.chips} to={CUT.proof + 1} align={col.align}>
          <Rise t={t} at={CUE.chips} dur={0.2}><Txt text="your server," width={col.w} face={small} /></Rise>
          <Slam t={t} at={CUE.chips + 0.04} from={1.9} dur={0.16} origin={origin}>
            <RgbTxt text="SCRIPT BY SCRIPT." width={col.w} split={22 * burst(t, CUE.chips + 0.04, 0.22)} face={{ size: big, fill: HEAT, glow: '0 0 54px rgba(249,115,22,0.6)' }} />
          </Slam>
        </Head>
      </div>

      {/* the window */}
      <div style={{ position: 'absolute', left: win.x, top: win.y, width: WIN.w, height: WIN.h, transformOrigin: '0 0', transform: `scale(${win.s})` }}>
        <div style={{ position: 'absolute', inset: 0, borderRadius: 30, background: '#0c0c12', overflow: 'hidden', transformOrigin: '50% 50%',
          transform: `scale(${lerp(1.5, 1, land) + kick})`, opacity: clamp(land * 3), filter: land < 0.98 ? `blur(${((1 - land) * 16).toFixed(1)}px)` : undefined,
          boxShadow: `0 0 0 2px ${ready ? K.ok : 'rgba(255,255,255,0.1)'}, 0 50px 130px -40px rgba(${ready ? '52,211,153' : '249,115,22'},0.7), 0 40px 90px -30px rgba(0,0,0,0.9)` }}>
          <div style={{ height: 70, display: 'flex', alignItems: 'center', gap: 12, padding: '0 24px', background: '#13131b', boxShadow: '0 1px 0 rgba(255,255,255,0.07)' }}>
            {['#ef4444', '#f59e0b', '#34d399'].map(c => <span key={c} style={{ width: 15, height: 15, borderRadius: 8, background: c, opacity: 0.85 }} />)}
            <Img src={staticFile('brand/mark.png')} style={{ height: 30, width: 60, marginLeft: 12 }} />
            <span style={{ fontFamily: F.brand, fontWeight: 700, fontSize: 26, color: '#ffffff', letterSpacing: '-0.01em' }}>ScriptForge</span>
            <span style={{ flex: 1 }} />
            <span style={{ fontFamily: F.mono, fontWeight: 700, fontSize: 19, letterSpacing: '0.12em', color: ready || t >= CUE.chips ? K.ok : K.orange }}>
              {t < CUE.builds ? 'NEW SCRIPT' : t < CUE.ready ? 'BUILDING' : 'READY'}
            </span>
          </div>
          <div style={{ position: 'absolute', left: 0, right: 0, top: 70, bottom: 0, padding: 28, boxSizing: 'border-box' }}>
            {t < CUE.builds ? <Describe t={t} /> : t < CUE.chips ? <Builds t={t} /> : <Server t={t} />}
          </div>
          <AbsoluteFill style={{ background: '#ffffff', opacity: 0.5 * (burst(t, CUE.builds, 0.14) + burst(t, CUE.chips, 0.14)), mixBlendMode: 'overlay' }} />
        </div>
      </div>

      <Flash t={t} at={CUT.product} color="#ffe6c2" peak={0.8} dur={0.28} />
      <Flash t={t} at={CUE.ready} color={K.ok} peak={0.3} dur={0.25} />
    </AbsoluteFill>
  );
};
