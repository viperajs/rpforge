import type { ReactNode } from 'react';
import Icon from './Icon';

export const FRAMEWORKS = ['QBCore', 'ESX', 'Qbox', 'Standalone'] as const;
export type Framework = (typeof FRAMEWORKS)[number];

export function isFramework(v: unknown): v is Framework {
  return typeof v === 'string' && (FRAMEWORKS as readonly string[]).includes(v);
}

/** Simple original marks — shapes that hint at each framework, not their logos. */
const MARKS: Record<Framework, ReactNode> = {
  // A cube: the "core" everything plugs into.
  QBCore: <><path d="M12 2.8 20.2 7.4v9.2L12 21.2l-8.2-4.6V7.4L12 2.8Z" /><path d="M3.8 7.4 12 12l8.2-4.6M12 12v9.2" /></>,
  // Stacked layers: an extended base.
  ESX: <><path d="m12 3.2 8.8 4.4L12 12 3.2 7.6 12 3.2Z" /><path d="m3.2 12 8.8 4.4 8.8-4.4" /><path d="m3.2 16.4 8.8 4.4 8.8-4.4" /></>,
  // A box with its lid.
  Qbox: <><path d="M3 4.5h18v4H3z" /><path d="M4.5 8.5v11h15v-11" /><path d="M10 12.5h4" /></>,
  // One node, nothing around it.
  Standalone: <><circle cx="12" cy="12" r="3.6" /><circle cx="12" cy="12" r="8.6" strokeDasharray="2.4 3" /></>,
};

// Literal hex (the --fw-* tokens' values): Safari ignores var() inside SVG
// presentation attributes such as stroke, which left the marks invisible there.
const COLOR: Record<Framework, string> = {
  QBCore: '#34d399',
  ESX: '#60a5fa',
  Qbox: '#fbbf24',
  Standalone: '#a78bfa',
};

// The same hues as the fw-* badges, as RGB so the tile can tint them.
const RGB: Record<Framework, string> = {
  QBCore: '52,211,153',
  ESX: '96,165,250',
  Qbox: '251,191,36',
  Standalone: '167,139,250',
};

const NOTE: Record<Framework, string> = {
  QBCore: 'qb-core',
  ESX: 'es_extended',
  Qbox: 'qbx_core',
  Standalone: 'No framework',
};

export function FrameworkMark({ framework, size = 26 }: { framework: Framework; size?: number }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke={COLOR[framework]}
      strokeWidth={1.6}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      focusable="false"
    >
      {MARKS[framework]}
    </svg>
  );
}

/** Big pick-one cards. `disabled` greys out options that can't be picked
 * (the Converter's source framework on the target side). */
export default function FrameworkPicker({
  value, onChange, disabled = [], compact = false, label,
}: {
  value: Framework | null;
  onChange: (f: Framework) => void;
  disabled?: Framework[];
  compact?: boolean;
  /** Accessible name of the group. */
  label: string;
}) {
  return (
    <div role="group" aria-label={label} className={`grid gap-2.5 ${compact ? 'grid-cols-2' : 'grid-cols-2 sm:grid-cols-4'}`}>
      {FRAMEWORKS.map((fw) => {
        const selected = value === fw;
        return (
          <button
            key={fw}
            type="button"
            aria-pressed={selected}
            disabled={disabled.includes(fw)}
            onClick={() => onChange(fw)}
            className={`fw-card ${compact ? 'fw-card-small' : ''}`}
          >
            <span
              className="inline-flex items-center justify-center rounded-xl"
              style={{
                width: compact ? 36 : 44, height: compact ? 36 : 44,
                background: `rgba(${RGB[fw]},0.1)`,
                border: `1px solid rgba(${RGB[fw]},0.28)`,
              }}
            >
              <FrameworkMark framework={fw} size={compact ? 20 : 24} />
            </span>
            <span className="min-w-0">
              <span className="block font-display font-semibold text-base leading-tight">{fw}</span>
              <span className="block mono text-xs text-subtle mt-0.5">{NOTE[fw]}</span>
            </span>
            <span className="fw-card-check" aria-hidden="true"><Icon name="check" /></span>
          </button>
        );
      })}
    </div>
  );
}

/** Small pick-one chips with the same marks — the chat's controls row. */
export function FrameworkChips({
  value, onChange, disabled = [], label,
}: {
  value: Framework | null;
  onChange: (f: Framework) => void;
  disabled?: Framework[];
  label: string;
}) {
  return (
    <div role="group" aria-label={label} className="flex flex-wrap gap-1.5">
      {FRAMEWORKS.map((fw) => (
        <button
          key={fw}
          type="button"
          className="fw-chip"
          aria-pressed={value === fw}
          disabled={disabled.includes(fw)}
          onClick={() => onChange(fw)}
        >
          <FrameworkMark framework={fw} size={16} />
          {fw}
        </button>
      ))}
    </div>
  );
}
