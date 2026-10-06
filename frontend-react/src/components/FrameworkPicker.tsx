import Icon from './Icon';

export const FRAMEWORKS = ['QBCore', 'ESX', 'Qbox', 'Standalone'] as const;
export type Framework = (typeof FRAMEWORKS)[number];

export function isFramework(v: unknown): v is Framework {
  return typeof v === 'string' && (FRAMEWORKS as readonly string[]).includes(v);
}

// The frameworks' own logos (public/frameworks/, from their GitHub
// organisations). Standalone has no logo, so it gets a simple mark.
const LOGOS: Partial<Record<Framework, string>> = {
  QBCore: '/frameworks/qbcore.png',
  ESX: '/frameworks/esx.png',
  Qbox: '/frameworks/qbox.png',
};

// The Qbox logo is a drawing on a transparent background; it reads best on light.
const LOGO_BG: Partial<Record<Framework, string>> = {
  Qbox: '#f4f1ea',
};

const NOTE: Record<Framework, string> = {
  QBCore: 'qb-core',
  ESX: 'es_extended',
  Qbox: 'qbx_core',
  Standalone: 'No framework',
};

/** One node, nothing around it — the Standalone mark. */
function StandaloneMark({ size }: { size: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="var(--fw-standalone)"
      strokeWidth={1.6} strokeLinecap="round" aria-hidden="true" focusable="false">
      <circle cx="12" cy="12" r="3.6" />
      <circle cx="12" cy="12" r="8.6" strokeDasharray="2.4 3" />
    </svg>
  );
}

/** A framework's logo in a square tile. Decorative: the name is always next to it. */
export function FrameworkLogo({ framework, size = 44 }: { framework: Framework; size?: number }) {
  const src = LOGOS[framework];
  return (
    <span
      className="inline-flex flex-shrink-0 items-center justify-center overflow-hidden rounded-xl"
      style={{
        width: size, height: size,
        background: src ? LOGO_BG[framework] ?? 'transparent' : 'rgba(167,139,250,0.1)',
        border: src ? '1px solid rgba(255,255,255,0.08)' : '1px solid rgba(167,139,250,0.28)',
      }}
    >
      {src
        ? <img src={src} alt="" width={size} height={size} loading="lazy" decoding="async" className="h-full w-full object-cover" />
        : <StandaloneMark size={Math.round(size * 0.55)} />}
    </span>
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
            <FrameworkLogo framework={fw} size={compact ? 36 : 44} />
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
