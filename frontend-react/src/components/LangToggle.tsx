import { useI18n, Lang } from '../lib/i18n';

const LANGS: Lang[] = ['en', 'bg'];

/** EN/BG switch. English is the default; the choice lives in localStorage. */
export default function LangToggle({ className = '' }: { className?: string }) {
  const { lang, setLang, t } = useI18n();

  return (
    <div
      role="group"
      aria-label={t('nav.language')}
      className={`inline-flex items-center rounded-lg border border-white/[0.12] bg-[#13131a] p-0.5 ${className}`}
    >
      {LANGS.map((l) => (
        <button
          key={l}
          type="button"
          onClick={() => setLang(l)}
          aria-pressed={lang === l}
          className={`icon-btn px-2 text-xs font-bold uppercase tracking-wider ${
            lang === l ? 'bg-[#1c1c26] text-amber-400' : 'text-gray-500'
          }`}
        >
          {l}
        </button>
      ))}
    </div>
  );
}
