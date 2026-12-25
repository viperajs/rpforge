import Icon from './Icon';
import { useT } from '../lib/i18n';
import { PASSWORD_RULES, passwordStrength, STRENGTH_LABEL_KEY } from '../lib/password';

const BAR_COLOR = ['', 'bg-bad', 'bg-warn', 'bg-ok'];
const TEXT_COLOR = ['', 'text-bad', 'text-warn', 'text-ok'];

/** Live strength meter + rule checklist, shared by signup and password reset. */
export default function PasswordStrength({ password }: { password: string }) {
  const t = useT();

  if (!password) {
    return <p className="text-subtle text-xs mt-1.5">{t('auth.pw.hint')}</p>;
  }

  const strength = passwordStrength(password);

  return (
    <div className="mt-2 space-y-2">
      <div className="flex gap-1" aria-hidden="true">
        {[1, 2, 3].map((step) => (
          <span
            key={step}
            className={`h-1 flex-1 rounded-full transition-colors ${
              strength >= step ? BAR_COLOR[strength] : 'bg-surface-3'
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
              className={`flex items-center gap-1.5 text-xs ${done ? 'text-ok' : 'text-subtle'}`}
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
