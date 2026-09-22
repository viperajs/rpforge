import Icon from './Icon';
import { useT } from '../lib/i18n';
import { PASSWORD_RULES, passwordStrength, STRENGTH_LABEL_KEY } from '../lib/password';

const BAR_COLOR = ['', 'bg-red-500', 'bg-amber-500', 'bg-emerald-500'];
const TEXT_COLOR = ['', 'text-red-400', 'text-amber-400', 'text-emerald-400'];

/** Live strength meter + rule checklist, shared by signup and password reset. */
export default function PasswordStrength({ password }: { password: string }) {
  const t = useT();

  if (!password) {
    return <p className="text-[#71717a] text-xs mt-1.5">{t('auth.pw.hint')}</p>;
  }

  const strength = passwordStrength(password);

  return (
    <div className="mt-2 space-y-2">
      <div className="flex gap-1" aria-hidden="true">
        {[1, 2, 3].map((step) => (
          <span
            key={step}
            className={`h-1 flex-1 rounded-full transition-colors ${
              strength >= step ? BAR_COLOR[strength] : 'bg-white/10'
            }`}
          />
        ))}
      </div>
      <p className={`text-xs ${TEXT_COLOR[strength]}`}>{t(STRENGTH_LABEL_KEY[strength])}</p>
      <ul className="space-y-1">
        {PASSWORD_RULES.map((rule) => {
          const done = rule.test(password);
          return (
            <li
              key={rule.key}
              className={`flex items-center gap-1.5 text-xs ${done ? 'text-emerald-400' : 'text-[#71717a]'}`}
            >
              <span aria-hidden="true">{done ? <Icon name="check" /> : <Icon name="circle" />}</span>
              {t(rule.key)}
            </li>
          );
        })}
      </ul>
    </div>
  );
}
