// Two tools for dense UI.
//
// useFocusRects(): measures every [data-focus] element under a ref, in the
// ref's own CSS pixels (offsets, so the video's scaling and camera moves do
// not change them), once the fonts are in. A FocusCamera then moves in on
// whichever part the voice-over is talking about.
//
// Probe: with the input prop `probe`, logs the on-screen box of every
// [data-probe] element (`PROBE <frame> <json>`); `node scripts/render.mjs probe`
// prints them, and the scenes' layouts take the buttons' centres from there,
// so the mascot's hammer lands on the button it means.
import { useLayoutEffect, useRef, useState, type CSSProperties, type ReactNode, type RefObject } from 'react';
import { flushSync } from 'react-dom';
import { continueRender, delayRender, getInputProps, interpolate, Easing } from 'remotion';

export interface Rect { x: number; y: number; w: number; h: number }
export type Rects = Record<string, Rect>;

export function useFocusRects(): [RefObject<HTMLDivElement>, Rects | null] {
  const ref = useRef<HTMLDivElement>(null);
  const [rects, setRects] = useState<Rects | null>(null);
  const [handle] = useState(() => delayRender('Measuring the UI'));
  useLayoutEffect(() => {
    let open = true;
    const finish = () => { if (open) { open = false; continueRender(handle); } };
    document.fonts.ready.then(() => {
      const root = ref.current;
      if (root) {
        const out: Rects = {};
        root.querySelectorAll<HTMLElement>('[data-focus]').forEach((el) => {
          let x = 0, y = 0;
          let e: HTMLElement | null = el;
          while (e && e !== root) {
            x += e.offsetLeft; y += e.offsetTop;
            e = e.offsetParent as HTMLElement | null;
          }
          out[el.dataset.focus as string] = { x, y, w: el.offsetWidth, h: el.offsetHeight };
        });
        flushSync(() => setRects(out));
      }
      finish();
    }).catch(finish);
    return finish;
  }, [handle]);
  return [ref, rects];
}

/** One framing: the part to centre (null: the whole thing as laid out), how
 * far in, and where on screen that part's centre goes. With `keepX`, only the
 * part's height is followed: the screen x `keepX` (the whole card's centre,
 * say) goes to the anchor's x, so a zoom never pushes the card's sides off. */
export interface Framing { at: number; focus: string | null; zoom: number; anchor?: { x: number; y: number }; keepX?: number }

const ease = Easing.bezier(0.45, 0, 0.2, 1);

/** The camera's translate and scale on `frame`: each framing is reached over
 * `move` frames from the one before. `origin` is where the measured element's
 * top-left sits on screen and `scale` its UI scale. */
export function cameraAt(frame: number, framings: Framing[], rects: Rects | null, origin: { x: number; y: number }, scale: number, move = 14) {
  const pose = (f: Framing) => {
    const r = f.focus && rects ? rects[f.focus] : undefined;
    if (!r || !f.anchor) return { tx: 0, ty: 0, z: 1 };
    const cx = origin.x + scale * (r.x + r.w / 2);
    const cy = origin.y + scale * (r.y + r.h / 2);
    return { tx: f.anchor.x - (f.keepX ?? cx) * f.zoom, ty: f.anchor.y - cy * f.zoom, z: f.zoom };
  };
  let cur = pose(framings[0]);
  for (let i = 1; i < framings.length; i++) {
    const f = framings[i];
    if (frame < f.at) break;
    const next = pose(f);
    const k = interpolate(frame, [f.at, f.at + move], [0, 1], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp', easing: ease });
    cur = { tx: cur.tx + (next.tx - cur.tx) * k, ty: cur.ty + (next.ty - cur.ty) * k, z: cur.z + (next.z - cur.z) * k };
  }
  return cur;
}

/** A screen-sized layer the camera moves, clipped to a band of the screen
 * (top..bottom) with soft edges. */
export function CameraLayer({ cam, clip, children, fade = 40 }: {
  cam: { tx: number; ty: number; z: number }; clip?: { top: number; bottom: number }; children: ReactNode; fade?: number;
}) {
  const inner = (
    <div style={{ position: 'absolute', inset: 0, transformOrigin: '0 0', transform: `translate(${cam.tx}px, ${cam.ty}px) scale(${cam.z})` }}>
      {children}
    </div>
  );
  if (!clip) return inner;
  const h = clip.bottom - clip.top;
  const mask = `linear-gradient(to bottom, transparent, black ${fade}px, black ${h - fade}px, transparent)`;
  const style: CSSProperties = {
    position: 'absolute', left: 0, right: 0, top: clip.top, height: h, overflow: 'hidden',
    WebkitMaskImage: mask, maskImage: mask,
  };
  return (
    <div style={style}>
      <div style={{ position: 'absolute', left: 0, right: 0, top: -clip.top, height: clip.bottom + 2000 }}>{inner}</div>
    </div>
  );
}

/** Logs every [data-probe] box on this frame when rendering with the `probe` input prop. */
export function Probe({ frame }: { frame: number }) {
  const on = Boolean((getInputProps() as { probe?: boolean }).probe);
  const [handle] = useState(() => (on ? delayRender('Probing') : null));
  useLayoutEffect(() => {
    if (!on || handle === null) return;
    document.fonts.ready.then(() => {
      requestAnimationFrame(() => {
        const out: Record<string, { x: number; y: number; w: number; h: number }> = {};
        document.querySelectorAll<HTMLElement>('[data-probe]').forEach((el) => {
          const r = el.getBoundingClientRect();
          out[el.dataset.probe as string] = { x: Math.round(r.x + r.width / 2), y: Math.round(r.y + r.height / 2), w: Math.round(r.width), h: Math.round(r.height) };
        });
        console.log(`PROBE ${frame} ${JSON.stringify(out)}`);
        continueRender(handle);
      });
    });
  }, [on, handle, frame]);
  return null;
}
