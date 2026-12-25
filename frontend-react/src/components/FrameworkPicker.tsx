export const FRAMEWORKS = ['QBCore', 'ESX', 'Qbox', 'Standalone'] as const;
export type Framework = (typeof FRAMEWORKS)[number];

export function isFramework(v: unknown): v is Framework {
  return typeof v === 'string' && (FRAMEWORKS as readonly string[]).includes(v);
}

// The frameworks' own logos (public/frameworks/, the projects' GitHub
// organisation images). Standalone has no logo, so it keeps a simple mark.
const LOGOS: Partial<Record<Framework, string>> = {
  QBCore: '/frameworks/qbcore.png',
  ESX: '/frameworks/esx.png',
  Qbox: '/frameworks/qbox.png',
};
// Qbox's drawing has a transparent background; it reads best on light.
const LOGO_BG: Partial<Record<Framework, string>> = { Qbox: '#f4f1ea' };

/** A framework's logo (Standalone: a drawn mark), `size` px square.
 * Decorative: the framework's name is always shown next to it. */
export function FrameworkMark({ framework, size = 26 }: { framework: Framework; size?: number }) {
  const src = LOGOS[framework];
  if (src) {
    return (
      <img
        src={src}
        alt=""
        width={size}
        height={size}
        loading="lazy"
        decoding="async"
        className="inline-block flex-shrink-0 object-cover"
        style={{ width: size, height: size, borderRadius: Math.max(3, Math.round(size * 0.14)), background: LOGO_BG[framework] }}
      />
    );
  }
  // Standalone: one node, nothing around it.
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="var(--fw-mark, currentColor)"
      strokeWidth={1.6}
      strokeLinecap="round"
      aria-hidden="true"
      focusable="false"
      className="flex-shrink-0"
    >
      <circle cx="12" cy="12" r="3.6" />
      <circle cx="12" cy="12" r="8.6" strokeDasharray="2.4 3" />
    </svg>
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
    <div role="group" aria-label={label} className="fw-chips flex flex-wrap gap-1.5">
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
