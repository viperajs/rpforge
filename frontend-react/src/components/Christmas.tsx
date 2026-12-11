import { useEffect, useState, type CSSProperties } from 'react';
import { Link, useLocation } from 'react-router';
import Icon from './Icon';
import { apiFetch } from '../lib/api';
import { PACK_KEYS, parseCatalog, type Catalog } from '../lib/catalog';
import {
  CHRISTMAS_BANNER_CLOSED_KEY, CHRISTMAS_NAME, christmasBonusEndsIn, christmasBonusOn, christmasLastDay, christmasOffer,
  christmasOn,
} from '../lib/christmas';

/* Christmas 2026 decor (lib/christmas.ts decides when). Every piece is
 * aria-hidden and ignores the pointer, except the banner's link and close
 * button. Drawn inline — no image, font or host the CSP doesn't already allow.
 * Motion stops under prefers-reduced-motion (index.css, CHRISTMAS): the snow
 * then rests where it is and the lights stay lit. */

/** Read at render, like the Halloween decor. */
export const useChristmas = (): boolean => christmasOn(Date.now());

/** A six-armed snow crystal. */
export function Snowflake({ size = 16, className = '' }: { size?: number; className?: string }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" aria-hidden="true" className={className}>
      <g fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round">
        {[0, 60, 120].map((deg) => (
          <g key={deg} transform={`rotate(${deg} 12 12)`}>
            <path d="M12 2v20" />
            <path d="M9.4 4.6 12 7l2.6-2.4M9.4 19.4 12 17l2.6 2.4" />
          </g>
        ))}
      </g>
      <circle cx="12" cy="12" r="1.6" fill="currentColor" />
    </svg>
  );
}

/** A small, fixed pseudo-random sequence: the same flakes on every render. */
function sequence(seed: number) {
  let s = seed;
  return () => {
    s = (s * 1664525 + 1013904223) % 4294967296;
    return s / 4294967296;
  };
}

type Flake = { left: number; size: number; duration: number; delay: number; opacity: number; drift: number; rest: number; crystal: boolean };

function makeFlakes(count: number, seed: number, crystals: number): Flake[] {
  const r = sequence(seed);
  return Array.from({ length: count }, (_, i) => {
    const near = r() < 0.22;                        // a few big, soft flakes close to the eye
    return {
      left: r() * 100,
      size: near ? 5 + r() * 3 : 2 + r() * 2.6,
      duration: near ? 9 + r() * 5 : 13 + r() * 12,
      delay: -r() * 25,
      opacity: near ? 0.55 + r() * 0.25 : 0.4 + r() * 0.4,
      drift: (r() - 0.5) * 70,
      rest: r(),
      crystal: i < crystals,
    };
  });
}

/** Snow falling through the area: soft dots and a few crystals. `fall` is how
 * far (px) a flake travels before it fades. */
function Snow({ count, seed, fall, crystals = 4, className = '' }: { count: number; seed: number; fall: number; crystals?: number; className?: string }) {
  const flakes = makeFlakes(count, seed, crystals);
  return (
    <div className={`absolute inset-0 ${className}`}>
      {flakes.map((f, i) => (
        <span
          key={i}
          className={`xm-flake xm-anim ${f.crystal ? 'xm-crystal' : ''}`}
          style={{
            left: `${f.left}%`,
            width: f.crystal ? f.size * 2.6 : f.size,
            height: f.crystal ? f.size * 2.6 : f.size,
            animationDuration: `${f.duration}s`,
            animationDelay: `${f.delay}s`,
            '--xm-o': f.opacity,
            '--xm-drift': `${f.drift}px`,
            '--xm-fall': `${fall}px`,
            '--xm-rest': `${Math.round(f.rest * fall * 0.9)}px`,
          } as CSSProperties}
        >
          {f.crystal && <Snowflake size={Math.round(f.size * 2.6)} />}
        </span>
      ))}
    </div>
  );
}

const BULB_COLORS = ['#f97316', '#ef4444', '#22c55e', '#7dd3fc', '#facc15'];

/** String lights draped along the top edge: a wire sagging between hooks and
 * a bulb every few steps along it, twinkling out of step. The wire is a
 * stretched SVG; the bulbs are placed on the same curve in percent, so they
 * keep their shape at any width. */
function Lights({ swags = 6, perSwag = 4, sag = 26 }: { swags?: number; perSwag?: number; sag?: number }) {
  const width = 100 / swags;
  const wire = Array.from({ length: swags }, (_, i) => {
    const x0 = i * width;
    const x1 = x0 + width;
    return `${i === 0 ? `M${x0} 0` : ''}Q${x0 + width / 2} ${sag * 2} ${x1} 0`;
  }).join('');
  const bulbs = Array.from({ length: swags * perSwag }, (_, n) => {
    const i = Math.floor(n / perSwag);
    const t = ((n % perSwag) + 0.5) / perSwag;
    return { x: i * width + t * width, y: 4 * sag * t * (1 - t), n };
  });
  return (
    <div className="xm-lights" style={{ '--xm-sag': `${sag}px` } as CSSProperties}>
      <svg className="xm-wire" viewBox={`0 -2 100 ${sag + 6}`} preserveAspectRatio="none" aria-hidden="true">
        <path d={wire} fill="none" stroke="#33443a" strokeWidth="1.6" vectorEffect="non-scaling-stroke" />
      </svg>
      {bulbs.map((b) => (
        <span
          key={b.n}
          className={`xm-bulb xm-anim ${b.n % 2 ? 'xm-alt' : ''}`}
          style={{
            left: `${b.x}%`,
            top: b.y,
            '--xm-c': BULB_COLORS[b.n % BULB_COLORS.length],
            animationDelay: `${-((b.n * 0.37) % 2.4)}s`,
            animationDuration: `${2.2 + (b.n % 3) * 0.5}s`,
          } as CSSProperties}
        />
      ))}
    </div>
  );
}

/** A fir with a garland, baubles and a star that glows. */
export function ChristmasTree({ size = 80, className = '' }: { size?: number; className?: string }) {
  return (
    <svg width={size} height={size * 1.25} viewBox="0 0 80 100" aria-hidden="true" className={className}>
      <defs>
        <linearGradient id="xm-fir" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#22c55e" />
          <stop offset="0.55" stopColor="#15803d" />
          <stop offset="1" stopColor="#0f3d24" />
        </linearGradient>
      </defs>
      <rect x="35" y="82" width="10" height="13" rx="2" fill="#5b3a22" />
      <path d="M40 40 70 84Q40 90 10 84Z" fill="url(#xm-fir)" />
      <path d="M40 26 62 62Q40 67 18 62Z" fill="url(#xm-fir)" />
      <path d="M40 12 54 40Q40 44 26 40Z" fill="url(#xm-fir)" />
      <g fill="none" stroke="#fdba74" strokeWidth="1.3" strokeLinecap="round" opacity=".85">
        <path d="M29 37Q40 43 51 35" />
        <path d="M22 58Q40 66 58 56" />
        <path d="M15 80Q40 89 66 77" />
      </g>
      <g>
        <circle cx="33" cy="47" r="2.6" fill="#ef4444" />
        <circle cx="49" cy="52" r="2.6" fill="#facc15" />
        <circle cx="27" cy="71" r="3" fill="#7dd3fc" />
        <circle cx="45" cy="74" r="3" fill="#f97316" />
        <circle cx="58" cy="69" r="2.6" fill="#ef4444" />
        <circle cx="40" cy="28" r="2.2" fill="#f97316" />
      </g>
      <path
        className="xm-star xm-anim"
        d="M40 0l2.9 6.2 6.7.8-5 4.6 1.4 6.6L40 14.9l-6 3.3 1.4-6.6-5-4.6 6.7-.8z"
        fill="#fde047"
      />
    </svg>
  );
}

/** A wrapped present with its ribbon and bow. */
export function Gift({ size = 34, box = '#b91c1c', ribbon = '#fbbf24', className = '' }: { size?: number; box?: string; ribbon?: string; className?: string }) {
  return (
    <svg width={size} height={size} viewBox="0 0 40 40" aria-hidden="true" className={className}>
      <rect x="4" y="15" width="32" height="23" rx="2.5" fill={box} />
      <rect x="2" y="10" width="36" height="8" rx="2" fill={box} style={{ filter: 'brightness(1.15)' }} />
      <rect x="17.5" y="10" width="5" height="28" fill={ribbon} />
      <path d="M20 10c-3-6-11-7-10-2 .6 3 6 3 10 2zM20 10c3-6 11-7 10-2-.6 3-6 3-10 2z" fill={ribbon} />
      <circle cx="20" cy="10" r="2.2" fill={ribbon} style={{ filter: 'brightness(0.85)' }} />
    </svg>
  );
}

/** A bow for the corner of the featured pack's card: the gift of the season. */
export function GiftBow({ size = 52, className = '' }: { size?: number; className?: string }) {
  return (
    <svg width={size} height={size * 0.8} viewBox="0 0 80 64" aria-hidden="true" className={`xm-bow ${className}`}>
      <defs>
        <linearGradient id="xm-ribbon" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#f87171" />
          <stop offset="1" stopColor="#b91c1c" />
        </linearGradient>
      </defs>
      <path d="M36 32 24 62l8-4 5 6 6-30zM44 32l12 30-8-4-5 6-6-30z" fill="#dc2626" />
      <path d="M40 30C30 8 6 2 5 18c-1 13 18 17 35 12z" fill="url(#xm-ribbon)" />
      <path d="M40 30C50 8 74 2 75 18c1 13-18 17-35 12z" fill="url(#xm-ribbon)" />
      <path d="M40 30C31 16 15 12 14 19c-1 6 12 10 26 11zM40 30c9-14 25-18 26-11 1 6-12 10-26 11z" fill="#991b1b" opacity=".55" />
      <path d="M12 13c4-4 12-3 18 3" stroke="#fecaca" strokeWidth="2" strokeLinecap="round" fill="none" opacity=".55" />
      <ellipse cx="40" cy="30" rx="7" ry="6" fill="#ef4444" />
      <ellipse cx="38.5" cy="28.5" rx="2.6" ry="1.8" fill="#fecaca" opacity=".6" />
    </svg>
  );
}

/** A Santa hat, tipped onto the logo's anvil. */
export function SantaHat({ size = 22, className = '' }: { size?: number; className?: string }) {
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden="true" className={className}>
      <path d="M6 23C7 12 14 5 23 6c4 .5 6 4 5 8-.6-2.4-2.4-3.6-4.6-3.2C19 11.6 17 17 17 23z" fill="#dc2626" />
      <path d="M17 23c0-4 1-8 3-10.6" stroke="#991b1b" strokeWidth="1.2" fill="none" opacity=".6" />
      <rect x="3" y="21" width="17" height="6" rx="3" fill="#f8fafc" />
      <circle cx="28.4" cy="15" r="3.2" fill="#f8fafc" />
    </svg>
  );
}

/** The home hero's winter night: lights along the top, snow, a cold glow, a
 * drift along the bottom and a tree with its presents. */
export function ChristmasHero() {
  if (!useChristmas()) return null;
  return (
    <div className="pointer-events-none absolute inset-0 overflow-hidden" aria-hidden="true">
      <div className="xm-glow" />
      <Snow count={56} seed={2026} fall={900} crystals={7} />
      <Lights swags={6} perSwag={4} sag={26} />
      <div className="xm-drift" />
      {/* Left of the corner Forge, the helper, stands in. */}
      <div className="absolute bottom-2 right-24 hidden items-end sm:flex">
        <Gift size={30} box="#166534" ribbon="#f97316" className="-mr-1" />
        <ChristmasTree size={70} />
        <Gift size={34} className="-ml-2" />
      </div>
    </div>
  );
}

/** A page header's winter: lights, a little snow and a green glow. */
export function ChristmasCorner() {
  if (!useChristmas()) return null;
  return (
    <div className="pointer-events-none absolute inset-0 overflow-hidden" aria-hidden="true">
      <div className="absolute inset-0" style={{ background: 'radial-gradient(ellipse 60% 70% at 88% 0%, rgba(34,197,94,0.12), transparent 65%)' }} />
      <Snow count={22} seed={1225} fall={420} crystals={3} />
      <Lights swags={5} perSwag={4} sag={20} />
      <div className="absolute bottom-2 right-6 hidden items-end lg:flex">
        <Gift size={26} box="#166534" ribbon="#f97316" className="-mr-1" />
        <ChristmasTree size={58} />
        <Gift size={28} className="-ml-1.5" />
      </div>
    </div>
  );
}

const readClosed = (): boolean => {
  try { return localStorage.getItem(CHRISTMAS_BANNER_CLOSED_KEY) === '1'; } catch { return false; }
};

/** The server's catalog and when, on the visitor's clock, it arrived. */
interface LiveCatalog { catalog: Catalog; readAt: number }

/** One read of GET /credits/packs per page load for the banner: only the
 * server knows whether the bonus is on (CHRISTMAS_ENABLED). */
let liveCatalog: Promise<LiveCatalog | null> | null = null;
const loadLiveCatalog = (): Promise<LiveCatalog | null> => {
  liveCatalog ??= apiFetch<unknown>('/credits/packs')
    .then((data) => ({ catalog: parseCatalog(data), readAt: Date.now() }))
    .catch(() => null);
  return liveCatalog;
};

/** The bonus's strip under the navbar, on every page while the server says
 * the Christmas bonus is live. Nothing renders before it has answered, and it
 * comes down when the bonus ends on the server's clock, also on a page left
 * open across that moment: it quotes a pack's price, and the bonus ends with
 * the price table it opened under. */
export function ChristmasBanner() {
  const { pathname } = useLocation();
  const [closed, setClosed] = useState(readClosed);
  const [live, setLive] = useState<LiveCatalog | null>(null);
  const [tick, setTick] = useState(0);
  const season = useChristmas();
  useEffect(() => {
    if (!season || closed) return;
    let alive = true;
    loadLiveCatalog().then((c) => { if (alive) setLive(c); });
    return () => { alive = false; };
  }, [season, closed]);
  const endsIn = (): number => (live
    ? christmasBonusEndsIn(Date.now(), live.readAt, live.catalog.promo.server_now, live.catalog.christmas.ends_at) : 0);
  useEffect(() => {
    const left = endsIn();
    if (left <= 0) return;
    // (A timer cannot wait longer than 2^31 ms: a longer wait is taken in steps.)
    const id = window.setTimeout(() => setTick((n) => n + 1), Math.min(left + 250, 2_147_000_000));
    return () => window.clearTimeout(id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [live, tick]);
  const catalog = live?.catalog;
  if (closed || !catalog || endsIn() <= 0
    || !christmasBonusOn(Date.now(), catalog.christmas, PACK_KEYS.map((k) => catalog[k]))) return null;
  const close = () => {
    setClosed(true);
    try { localStorage.setItem(CHRISTMAS_BANNER_CLOSED_KEY, '1'); } catch { /* the banner still closes for this page */ }
  };
  return (
    <div className="xm-banner shrink-0">
      <div className="page flex min-h-10 items-center gap-2 py-1.5 text-sm">
        <Snowflake size={16} className="shrink-0 text-sky-200" />
        <p className="min-w-0 flex-1 text-[#d1fae5]">
          <strong className="font-semibold text-white">{CHRISTMAS_NAME} bonus</strong>
          <span className="hidden sm:inline"> on credit packs until {christmasLastDay(catalog.christmas.ends_at)} — Builder is {christmasOffer(catalog)}.</span>
          <span className="sm:hidden"> until {christmasLastDay(catalog.christmas.ends_at, undefined, 'short')}</span>
          {pathname !== '/pricing' && (
            <Link to="/pricing" className="ml-2 font-semibold text-accent hover:underline whitespace-nowrap">
              <span className="hidden sm:inline">See prices</span><span className="sm:hidden">Prices</span> →
            </Link>
          )}
        </p>
        <button type="button" onClick={close} className="icon-btn !h-7 !w-7 shrink-0 text-[#d1fae5]" aria-label={`Hide the ${CHRISTMAS_NAME} banner`}>
          <Icon name="close" />
        </button>
      </div>
    </div>
  );
}
