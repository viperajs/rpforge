import { useEffect, useRef, useState } from 'react';
import type { KeyboardEvent, PointerEvent as ReactPointerEvent, ReactNode, RefObject } from 'react';
import { createPortal } from 'react-dom';
import Icon from '../Icon';
import type { IconName } from '../Icon';
import Hint from './Hint';
import { dayTicks, niceScale, shortDay } from '../../lib/adminFormat';

/* Hand-drawn SVG charts for the admin overview (no chart library). They follow
   the dataviz method: thin marks, 2px lines, 4px rounded data ends square at
   the baseline, a 2px surface gap between stacked segments, hairline grid, a
   legend for two or more series, a crosshair or per-column tooltip that also
   works from the keyboard (arrow keys), and a table view for every chart. */

const SURFACE = 'var(--surface)';

export interface Series {
  key: string;
  label: string;
  color: string;
  values: number[];
  icon?: IconName;
}

/** Width of an element, kept current with a ResizeObserver. */
function useWidth<T extends HTMLElement>(): [RefObject<T>, number] {
  const ref = useRef<T>(null);
  const [width, setWidth] = useState(0);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    setWidth(el.clientWidth);
    const ro = new ResizeObserver(([entry]) => setWidth(Math.floor(entry.contentRect.width)));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  return [ref, width];
}

// ─── Frame, legend, tooltip ─────────────────────────────────────────────────

export function ChartCard({
  title, hint, note, legend, chart, table, extra,
}: {
  title: string;
  hint: string;
  note?: ReactNode;
  legend?: ReactNode;
  chart: ReactNode;
  table: ReactNode;
  extra?: ReactNode;
}) {
  const [showTable, setShowTable] = useState(false);
  return (
    <section className="panel chart-card">
      <div className="chart-head">
        <div className="min-w-0">
          <h3 className="panel-title">{title} <Hint text={hint} /></h3>
          {note && <div className="panel-note">{note}</div>}
        </div>
        <button type="button" className="btn-ghost btn-sm" aria-pressed={showTable} onClick={() => setShowTable((s) => !s)}>
          <Icon name={showTable ? 'sliders' : 'clipboard'} /> {showTable ? 'Chart' : 'Table'}
        </button>
      </div>
      {extra}
      {!showTable && legend}
      <div className={showTable ? 'chart-table' : 'chart-body'}>{showTable ? table : chart}</div>
    </section>
  );
}

export function Legend({ items, shape = 'rect' }: { items: { label: string; color: string; icon?: IconName }[]; shape?: 'rect' | 'line' }) {
  return (
    <ul className="chart-legend" aria-label="Legend">
      {items.map((it) => (
        <li key={it.label}>
          <span className={shape === 'line' ? 'chart-keyline' : 'chart-swatch'} style={{ background: it.color }} aria-hidden="true" />
          {it.icon && <Icon name={it.icon} />}
          {it.label}
        </li>
      ))}
    </ul>
  );
}

interface TipRow { label: string; value: string; color?: string; icon?: IconName }

function ChartTooltip({ anchor, title, rows }: { anchor: { x: number; y: number }; title: string; rows: TipRow[] }) {
  const ref = useRef<HTMLDivElement>(null);
  const [pos, setPos] = useState<{ left: number; top: number } | null>(null);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const w = el.offsetWidth;
    const h = el.offsetHeight;
    let left = anchor.x + 14;
    if (left + w > window.innerWidth - 8) left = anchor.x - w - 14;
    const top = Math.max(8, Math.min(anchor.y - h / 2, window.innerHeight - h - 8));
    setPos({ left: Math.max(8, left), top });
  }, [anchor.x, anchor.y, title]);
  return createPortal(
    <div ref={ref} className="chart-tooltip" role="status"
         style={pos ? { left: pos.left, top: pos.top } : { left: -9999, top: 0, visibility: 'hidden' }}>
      <div className="chart-tooltip-title">{title}</div>
      {rows.map((r) => (
        <div key={r.label} className="chart-tooltip-row">
          {r.color && <span className="chart-keyline" style={{ background: r.color }} aria-hidden="true" />}
          {r.icon && <Icon name={r.icon} />}
          <span>{r.label}</span>
          <strong>{r.value}</strong>
        </div>
      ))}
    </div>,
    document.body,
  );
}

/** Index under the pointer / keyboard cursor, shared by both day charts. */
function useDayCursor(count: number) {
  const [index, setIndex] = useState<number | null>(null);
  const [anchor, setAnchor] = useState<{ x: number; y: number } | null>(null);
  function onKeyDown(e: KeyboardEvent<SVGSVGElement>, toScreen: (i: number) => { x: number; y: number }) {
    if (!count) return;
    let next = index ?? count - 1;
    if (e.key === 'ArrowLeft') next = Math.max(0, next - 1);
    else if (e.key === 'ArrowRight') next = Math.min(count - 1, next + 1);
    else if (e.key === 'Home') next = 0;
    else if (e.key === 'End') next = count - 1;
    else if (e.key === 'Escape') { setIndex(null); setAnchor(null); return; }
    else return;
    e.preventDefault();
    setIndex(next);
    setAnchor(toScreen(next));
  }
  return { index, anchor, setIndex, setAnchor, onKeyDown };
}

// ─── Line chart (crosshair) ─────────────────────────────────────────────────

const M = { top: 12, bottom: 26, left: 52 };

/** `format` labels the y-axis ticks; `valueFormat` (default: the same) the
 * exact values in the tooltip — an axis reads "€40", a value "€46.12". */
export function LineChart({
  days, series, format, valueFormat = format, height = 220, label,
}: {
  days: string[]; series: Series[]; format: (n: number) => string; valueFormat?: (n: number) => string;
  height?: number; label: string;
}) {
  const [box, width] = useWidth<HTMLDivElement>();
  const cursor = useDayCursor(days.length);
  const svgRef = useRef<SVGSVGElement>(null);
  const right = width > 420 ? 76 : 16;
  const plotW = Math.max(10, width - M.left - right);
  const plotH = height - M.top - M.bottom;
  const max = Math.max(0, ...series.flatMap((s) => s.values));
  const scale = niceScale(max);
  const n = days.length;
  const x = (i: number) => M.left + (n <= 1 ? plotW / 2 : (i * plotW) / (n - 1));
  const y = (v: number) => M.top + plotH - (v / scale.max) * plotH;
  const ticks = dayTicks(days, Math.max(2, Math.floor(plotW / 72)));

  const ends = series.map((s) => ({ s, y: y(s.values[n - 1] ?? 0) }));
  const labelsFit = right > 16 && ends.every((a, i) => ends.every((b, j) => i === j || Math.abs(a.y - b.y) >= 14));

  function toScreen(i: number) {
    const r = svgRef.current?.getBoundingClientRect();
    return { x: (r?.left ?? 0) + x(i), y: (r?.top ?? 0) + M.top + plotH / 2 };
  }
  function onMove(e: ReactPointerEvent<SVGRectElement>) {
    const r = svgRef.current?.getBoundingClientRect();
    if (!r || !n) return;
    const px = e.clientX - r.left - M.left;
    const i = Math.max(0, Math.min(n - 1, Math.round(n <= 1 ? 0 : (px / plotW) * (n - 1))));
    cursor.setIndex(i);
    cursor.setAnchor({ x: e.clientX, y: e.clientY });
  }
  const i = cursor.index;

  return (
    <div ref={box}>
      {width > 0 && (
        <svg ref={svgRef} className="chart-svg chart-plot" width={width} height={height} role="img" aria-label={label}
             tabIndex={0} onKeyDown={(e) => cursor.onKeyDown(e, toScreen)}
             onBlur={() => { cursor.setIndex(null); cursor.setAnchor(null); }}>
          {scale.ticks.map((t) => (
            <g key={t}>
              <line x1={M.left} x2={M.left + plotW} y1={y(t)} y2={y(t)} stroke={t === 0 ? 'var(--viz-axis)' : 'var(--viz-grid)'} strokeWidth={1} />
              <text x={M.left - 8} y={y(t) + 4} textAnchor="end">{format(t)}</text>
            </g>
          ))}
          {ticks.map((d) => (
            <text key={d} x={x(d)} y={height - 8} textAnchor={d === 0 ? 'start' : d === n - 1 ? 'end' : 'middle'}>{shortDay(days[d])}</text>
          ))}
          {i !== null && <line x1={x(i)} x2={x(i)} y1={M.top} y2={M.top + plotH} stroke="var(--viz-axis)" strokeWidth={1} />}
          {series.map((s) => (
            <path key={s.key} d={s.values.map((v, k) => `${k ? 'L' : 'M'}${x(k).toFixed(1)},${y(v).toFixed(1)}`).join('')}
                  fill="none" stroke={s.color} strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" />
          ))}
          {series.map((s) => (
            <circle key={s.key} cx={x(i ?? n - 1)} cy={y(s.values[i ?? n - 1] ?? 0)} r={4} fill={s.color} stroke={SURFACE} strokeWidth={2} />
          ))}
          {labelsFit && ends.map(({ s, y: ly }) => (
            <text key={s.key} className="chart-label" x={M.left + plotW + 10} y={ly + 4}>{s.label}</text>
          ))}
          <rect x={M.left} y={M.top} width={plotW} height={plotH} fill="transparent"
                onPointerMove={onMove} onPointerLeave={() => { cursor.setIndex(null); cursor.setAnchor(null); }} />
        </svg>
      )}
      {i !== null && cursor.anchor && (
        <ChartTooltip anchor={cursor.anchor} title={shortDay(days[i])}
                      rows={series.map((s) => ({ label: s.label, value: valueFormat(s.values[i] ?? 0), color: s.color }))} />
      )}
    </div>
  );
}

// ─── Stacked columns (one per day) ──────────────────────────────────────────

function topRounded(x: number, y: number, w: number, h: number, r: number): string {
  const rr = Math.min(r, w / 2, h);
  return `M${x},${y + h}V${y + rr}Q${x},${y} ${x + rr},${y}H${x + w - rr}Q${x + w},${y} ${x + w},${y + rr}V${y + h}Z`;
}

export function StackedColumns({
  days, series, format, height = 220, label, integer = true, totalLabel = 'Total',
}: {
  days: string[]; series: Series[]; format: (n: number) => string; height?: number; label: string;
  integer?: boolean; totalLabel?: string;
}) {
  const [box, width] = useWidth<HTMLDivElement>();
  const cursor = useDayCursor(days.length);
  const svgRef = useRef<SVGSVGElement>(null);
  const plotW = Math.max(10, width - M.left - 12);
  const plotH = height - M.top - M.bottom;
  const n = days.length;
  const totals = days.map((_, d) => series.reduce((sum, s) => sum + (s.values[d] ?? 0), 0));
  const scale = niceScale(Math.max(0, ...totals), integer);
  const band = plotW / Math.max(1, n);
  const barW = Math.max(2, Math.min(24, band * 0.62));
  const cx = (d: number) => M.left + band * d + band / 2;
  const h = (v: number) => (v / scale.max) * plotH;
  const ticks = dayTicks(days, Math.max(2, Math.floor(plotW / 72)));

  function toScreen(d: number) {
    const r = svgRef.current?.getBoundingClientRect();
    return { x: (r?.left ?? 0) + cx(d), y: (r?.top ?? 0) + M.top + plotH / 2 };
  }
  function onMove(e: ReactPointerEvent<SVGRectElement>) {
    const r = svgRef.current?.getBoundingClientRect();
    if (!r || !n) return;
    const d = Math.max(0, Math.min(n - 1, Math.floor((e.clientX - r.left - M.left) / band)));
    cursor.setIndex(d);
    cursor.setAnchor({ x: e.clientX, y: e.clientY });
  }
  const sel = cursor.index;

  return (
    <div ref={box}>
      {width > 0 && (
        <svg ref={svgRef} className="chart-svg chart-plot" width={width} height={height} role="img" aria-label={label}
             tabIndex={0} onKeyDown={(e) => cursor.onKeyDown(e, toScreen)}
             onBlur={() => { cursor.setIndex(null); cursor.setAnchor(null); }}>
          {scale.ticks.map((t) => (
            <g key={t}>
              <line x1={M.left} x2={M.left + plotW} y1={M.top + plotH - h(t)} y2={M.top + plotH - h(t)}
                    stroke={t === 0 ? 'var(--viz-axis)' : 'var(--viz-grid)'} strokeWidth={1} />
              <text x={M.left - 8} y={M.top + plotH - h(t) + 4} textAnchor="end">{format(t)}</text>
            </g>
          ))}
          {ticks.map((d) => (
            <text key={d} x={cx(d)} y={height - 8} textAnchor={d === 0 && n > 1 ? 'start' : d === n - 1 && n > 1 ? 'end' : 'middle'}>
              {shortDay(days[d])}
            </text>
          ))}
          {sel !== null && (
            <rect x={M.left + band * sel} y={M.top} width={band} height={plotH} fill="rgba(255,255,255,0.04)" />
          )}
          {days.map((_, d) => {
            let base = M.top + plotH;
            const segs = series.map((s) => ({ s, v: s.values[d] ?? 0 })).filter((p) => p.v > 0);
            return (
              <g key={d}>
                {segs.map(({ s, v }, k) => {
                  const full = h(v);
                  const isTop = k === segs.length - 1;
                  // A 2px surface gap sits on top of every segment but the last.
                  const drawn = Math.max(1, isTop ? full : full - 2);
                  const top = base - full;
                  base = top;
                  const x0 = cx(d) - barW / 2;
                  return isTop
                    ? <path key={s.key} d={topRounded(x0, top, barW, drawn, 4)} fill={s.color} />
                    : <rect key={s.key} x={x0} y={top + 2} width={barW} height={drawn} fill={s.color} />;
                })}
              </g>
            );
          })}
          <rect x={M.left} y={M.top} width={plotW} height={plotH} fill="transparent"
                onPointerMove={onMove} onPointerLeave={() => { cursor.setIndex(null); cursor.setAnchor(null); }} />
        </svg>
      )}
      {sel !== null && cursor.anchor && (
        <ChartTooltip anchor={cursor.anchor} title={shortDay(days[sel])}
                      rows={[
                        ...series.map((s) => ({ label: s.label, value: format(s.values[sel] ?? 0), color: s.color, icon: s.icon })),
                        { label: totalLabel, value: format(totals[sel]) },
                      ]} />
      )}
    </div>
  );
}

// ─── Horizontal bars (one series, labelled) ─────────────────────────────────

export function BarList({ rows, format, color = 'var(--viz-bar)' }: {
  rows: { label: string; value: number; note?: string }[];
  format: (n: number) => string;
  color?: string;
}) {
  const max = Math.max(0, ...rows.map((r) => r.value));
  return (
    <div className="bar-list">
      {rows.map((r) => (
        <div key={r.label} className="bar-list-row">
          <span className="truncate">{r.label}</span>
          <span className="bar-list-track" aria-hidden="true">
            <span className="bar-list-fill" style={{ width: max ? `${(r.value / max) * 100}%` : 0, background: color }} />
          </span>
          <span className="bar-list-value">{format(r.value)}{r.note && <span>{r.note}</span>}</span>
        </div>
      ))}
    </div>
  );
}

/** The table twin every chart carries (the accessible way to read it). */
export function DayTable({ days, columns }: { days: string[]; columns: { label: string; values: string[] }[] }) {
  return (
    <table className="data-table">
      <thead>
        <tr>
          <th>Day</th>
          {columns.map((c) => <th key={c.label} className="num">{c.label}</th>)}
        </tr>
      </thead>
      <tbody>
        {days.map((d, i) => (
          <tr key={d}>
            <td>{shortDay(d)}</td>
            {columns.map((c) => <td key={c.label} className="num">{c.values[i]}</td>)}
          </tr>
        )).reverse()}
      </tbody>
    </table>
  );
}
