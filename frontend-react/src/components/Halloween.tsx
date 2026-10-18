import { useState, type CSSProperties } from 'react';
import { Link, useLocation } from 'react-router-dom';
import Icon from './Icon';
import { BUILD_CATALOG } from '../lib/buildCatalog';
import { starterOffer } from '../lib/catalog';
import {
  BANNER_CLOSED_KEY, halloweenOn, promoLastDayShort, saleBannerOn, SALE_NAME,
} from '../lib/halloween';

/* Halloween 2026 decor (lib/halloween.ts decides when). Every piece is
 * aria-hidden and ignores the pointer, except the banner's link and close
 * button. Drawn inline — no image, font or host the CSP doesn't already allow.
 * Motion stops under prefers-reduced-motion (index.css, HALLOWEEN). */

/** Read at render: the prerender (build time) and the browser agree while the
 * season runs, so the static page and the app paint the same frame. */
export const useHalloween = (): boolean => halloweenOn(Date.now());

/** A jack-o'-lantern. */
export function Pumpkin({ size = 24, className = '', glow = false }: { size?: number; className?: string; glow?: boolean }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 32 32"
      aria-hidden="true"
      className={`${glow ? 'hw-lantern' : ''} ${className}`}
    >
      <path d="M16 8.5c-.3-2.6.4-4.6 2.4-6" fill="none" stroke="#65a30d" strokeWidth="2.2" strokeLinecap="round" />
      <path d="M18.2 4.2c1.6-.9 3.3-.6 4.3.6" fill="none" stroke="#65a30d" strokeWidth="1.4" strokeLinecap="round" />
      <ellipse cx="9.6" cy="18.6" rx="7.4" ry="10" fill="#c2410c" />
      <ellipse cx="22.4" cy="18.6" rx="7.4" ry="10" fill="#c2410c" />
      <ellipse cx="16" cy="18.6" rx="7.6" ry="10.6" fill="#f97316" />
      <path d="M12.6 9.6c-1.3 2.6-1.8 5.6-1.6 9M19.4 9.6c1.3 2.6 1.8 5.6 1.6 9" fill="none" stroke="#c2410c" strokeWidth=".9" opacity=".7" />
      <path d="M8.4 16.4l2.6-3.6 2.6 3.6zM18.4 16.4l2.6-3.6 2.6 3.6z" fill="#fde047" />
      <path d="M15.2 19.2l.8-1.4.8 1.4z" fill="#fde047" />
      <path d="M8.2 21.2c2.4 3.6 5.2 5 7.8 5s5.4-1.4 7.8-5l-2.2.9-1.3-1.4-1.4 1.6-1.6-1.5-1.3 1.5-1.4-1.5-1.6 1.5-1.4-1.6-1.3 1.4z" fill="#fde047" />
    </svg>
  );
}

/** A bat: the body holds still, the wings beat (hw-flap). */
function Bat({ size }: { size: number }) {
  return (
    <svg width={size} height={size / 2} viewBox="0 0 64 32" aria-hidden="true" className="hw-bat-svg">
      <g className="hw-wings">
        <path d="M28 13C22 9 12 7 2 9c4 2 6 4 6 7 2-2 5-2 7-1 1 2 1 4 0 6 3-2 6-2 8-1 1 1 2 3 2 4 2-2 3-4 4-5z" />
        <path d="M36 13c6-4 16-6 26-4-4 2-6 4-6 7-2-2-5-2-7-1-1 2-1 4 0 6-3-2-6-2-8-1-1 1-2 3-2 4-2-2-3-4-4-5z" />
      </g>
      <ellipse cx="32" cy="16" rx="4.2" ry="6" />
      <path d="M29 11.5l.4-4.6 1.8 3.6zM35 11.5l-.4-4.6-1.8 3.6z" />
      <circle cx="30.6" cy="14.6" r=".9" fill="#fb923c" />
      <circle cx="33.4" cy="14.6" r=".9" fill="#fb923c" />
    </svg>
  );
}

type BatFlight = { top: string; x: string; size: number; duration: number; delay: number; opacity: number };

/** Bats crossing the area left to right. `x` is where each one sits when
 * motion is off; the negative delays put them mid-flight on the first frame. */
function Bats({ flights }: { flights: BatFlight[] }) {
  return (
    <>
      {flights.map((b, i) => (
        <div
          key={i}
          className="hw-bat hw-anim"
          style={{
            top: b.top,
            opacity: b.opacity,
            '--hw-x': b.x,
            animationDuration: `${b.duration}s`,
            animationDelay: `${b.delay}s`,
          } as CSSProperties}
        >
          <Bat size={b.size} />
        </div>
      ))}
    </>
  );
}

/** A spider web spun into a corner: radial threads and sagging rings. */
function Cobweb({ size, flip = false, className = '' }: { size: number; flip?: boolean; className?: string }) {
  const spokes = [0, 15, 30, 45, 60, 75, 90].map((deg) => (deg * Math.PI) / 180);
  const rings = [34, 62, 92, 124, 158];
  const at = (r: number, a: number) => [r * Math.cos(a), r * Math.sin(a)] as const;
  const ring = (r: number) => spokes.slice(1).map((a, i) => {
    const [x0, y0] = at(r, spokes[i]);
    const [x1, y1] = at(r, a);
    // The thread between two spokes sags toward the corner.
    const [cx, cy] = at(r * 0.84, (spokes[i] + a) / 2);
    return `${i === 0 ? `M${x0.toFixed(1)} ${y0.toFixed(1)}` : ''}Q${cx.toFixed(1)} ${cy.toFixed(1)} ${x1.toFixed(1)} ${y1.toFixed(1)}`;
  }).join('');
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 200 200"
      aria-hidden="true"
      className={className}
      style={flip ? { transform: 'scaleX(-1)' } : undefined}
    >
      <g fill="none" stroke="rgba(255,255,255,0.16)" strokeWidth="1">
        {spokes.map((a) => {
          const [x, y] = at(200, a);
          return <line key={a} x1="0" y1="0" x2={x.toFixed(1)} y2={y.toFixed(1)} />;
        })}
        {rings.map((r) => <path key={r} d={ring(r)} />)}
      </g>
    </svg>
  );
}

/** A spider on its thread, bobbing down from the top edge of its area. */
function Spider({ left, drop }: { left: string; drop: string }) {
  return (
    <div className="hw-spider hw-anim" style={{ left, '--hw-drop': drop } as CSSProperties} aria-hidden="true">
      <span className="hw-thread" />
      <svg width="26" height="26" viewBox="0 0 26 26">
        <g stroke="#3f3f46" strokeWidth="1.4" fill="none" strokeLinecap="round">
          <path d="M10 11 4 6M10 13 3 12M10 15 4 19M11 16l-4 6M16 11l6-5M16 13l7-1M16 15l6 4M15 16l4 6" />
        </g>
        <ellipse cx="13" cy="14" rx="4" ry="5" fill="#27272a" />
        <circle cx="13" cy="8.6" r="2.6" fill="#27272a" />
        <circle cx="12" cy="8.2" r=".7" fill="#f97316" />
        <circle cx="14" cy="8.2" r=".7" fill="#f97316" />
      </svg>
    </div>
  );
}

/** The home hero's night: a moon, a web with its spider, bats, two lanterns. */
export function HalloweenHero() {
  if (!useHalloween()) return null;
  return (
    <div className="pointer-events-none absolute inset-0 overflow-hidden" aria-hidden="true">
      <div className="hw-moon" />
      <Cobweb size={190} className="absolute left-0 top-0 h-auto w-[110px] opacity-90 sm:w-[190px]" />
      <Spider left="clamp(58px, 9vw, 120px)" drop="clamp(30px, 10vw, 150px)" />
      {/* They keep to the band above the text, crossing the moon now and then. */}
      <Bats
        flights={[
          { top: '18px', x: '22vw', size: 52, duration: 24, delay: -5, opacity: 0.9 },
          { top: '50px', x: '50vw', size: 36, duration: 32, delay: -18, opacity: 0.7 },
          { top: '6px', x: '72vw', size: 28, duration: 40, delay: -29, opacity: 0.55 },
        ]}
      />
      <div className="absolute bottom-3 right-4 hidden items-end gap-1 sm:flex">
        <Pumpkin size={44} glow />
        <Pumpkin size={30} glow className="-ml-1" />
      </div>
    </div>
  );
}

/** A page header's corner: a web, its spider and a bat. */
export function HalloweenCorner() {
  if (!useHalloween()) return null;
  return (
    <div className="pointer-events-none absolute inset-0 overflow-hidden" aria-hidden="true">
      <div className="absolute inset-0" style={{ background: 'radial-gradient(ellipse 60% 70% at 90% 0%, rgba(249,115,22,0.12), transparent 65%)' }} />
      <Cobweb size={170} flip className="absolute right-0 top-0 h-auto w-[110px] opacity-90 sm:w-[170px]" />
      <Spider left="calc(100% - clamp(62px, 9vw, 112px))" drop="clamp(34px, 9vw, 110px)" />
      <Bats
        flights={[
          { top: '16px', x: '60vw', size: 46, duration: 28, delay: -8, opacity: 0.8 },
          { top: '58px', x: '30vw', size: 30, duration: 42, delay: -27, opacity: 0.5 },
        ]}
      />
    </div>
  );
}

const readClosed = (): boolean => {
  try { return localStorage.getItem(BANNER_CLOSED_KEY) === '1'; } catch { return false; }
};

/** The sale's strip under the navbar, on every page until the sale ends.
 * The price is the build's (BUILD_CATALOG) — the build that ran the promo. */
export function HalloweenBanner() {
  const { pathname } = useLocation();
  const [closed, setClosed] = useState(readClosed);
  if (closed || !saleBannerOn(Date.now(), BUILD_CATALOG.promo)) return null;
  const until = promoLastDayShort(BUILD_CATALOG.promo.ends_at);
  const close = () => {
    setClosed(true);
    try { localStorage.setItem(BANNER_CLOSED_KEY, '1'); } catch { /* the banner still closes for this page */ }
  };
  return (
    <div className="hw-banner shrink-0">
      <div className="page flex min-h-10 items-center gap-2 py-1.5 text-sm">
        <Pumpkin size={22} className="shrink-0" />
        <p className="min-w-0 flex-1 text-[#fed7aa]">
          <strong className="font-semibold text-white">{SALE_NAME} prices</strong>
          <span className="hidden sm:inline"> on credit packs until {until} — {starterOffer(BUILD_CATALOG)}.</span>
          <span className="sm:hidden"> until {promoLastDayShort(BUILD_CATALOG.promo.ends_at, undefined, 'short')}</span>
          {pathname !== '/pricing' && (
            <Link to="/pricing" className="ml-2 font-semibold text-accent hover:underline whitespace-nowrap">
              <span className="hidden sm:inline">See prices</span><span className="sm:hidden">Prices</span> →
            </Link>
          )}
        </p>
        <button type="button" onClick={close} className="icon-btn !h-7 !w-7 shrink-0 text-[#fed7aa]" aria-label={`Hide the ${SALE_NAME} banner`}>
          <Icon name="close" />
        </button>
      </div>
    </div>
  );
}
