import type { ReactNode } from 'react';
import Icon from './Icon';
import { AnimatePresence, motion } from 'framer-motion';
import { Link } from 'react-router-dom';
import { useT } from '../lib/i18n';
import { useDialog } from '../lib/useDialog';

interface Props {
  open: boolean;
  onClose: () => void;
  icon?: ReactNode;
  /** What the blocked action costs and what the user has — a 4- or 8-credit
   * build must not be explained as "1 credit, you have 0". */
  required?: number;
  balance?: number;
  /** Trial credits this charge could take — counted beside the paid ones, as
   * the navbar does (lib/shortfall.ts). */
  trial?: number;
  /** The user has trial credits, but they only pay for Standard. */
  trialOnly?: boolean;
  /** Paid and trial credits both short: one charge is never split across them. */
  oneBucket?: boolean;
}

/** Shown when a generation is blocked by too small a credit balance (HTTP 402
 * or the client-side check before sending). */
export default function UpgradeModal({
  open, onClose, icon = <Icon name="credits" />, required = 1, balance = 0, trial = 0, trialOnly = false,
  oneBucket = false,
}: Props) {
  const t = useT();
  const boxRef = useDialog<HTMLDivElement>(open, onClose);
  const credits = (n: number) => `${n} ${n === 1 ? t('common.credit') : t('common.credits')}`;
  const values: Record<string, string> = trial > 0
    ? { required: credits(required), balance: credits(balance),
        trial: t(trial === 1 ? 'upgrade.trialOne' : 'upgrade.trialMany').replace('{n}', String(trial)) }
    : { required: credits(required), balance: String(balance) };
  // Placeholders at the odd indexes: "This costs {required} — you have {balance} …".
  const needs = t(trial > 0 ? 'upgrade.needsTrial' : 'upgrade.needs').split(/\{(\w+)\}/);
  return (
    <AnimatePresence>
      {open && (
        <motion.div
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          className="modal-overlay"
          onClick={(e) => { if (e.target === e.currentTarget) onClose(); }}
        >
          <motion.div
            initial={{ opacity: 0, y: 20, scale: 0.96 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: 20, scale: 0.96 }}
            transition={{ type: 'spring', damping: 24, stiffness: 260 }}
            className="modal-box text-center"
            ref={boxRef}
            role="dialog"
            aria-modal="true"
            aria-label="Not enough credits"
          >
            <div className="text-5xl mb-4">{icon}</div>
            <h2 className="text-xl font-bold mb-2 font-display">
              {balance > 0 || trial > 0 || trialOnly ? t('upgrade.titleShort') : t('upgrade.title')}
            </h2>
            {trialOnly && <p className="text-sky-400 text-sm font-semibold mb-2">{t('credits.trialStandardOnly')}</p>}
            <p className="text-gray-400 text-sm mb-2">
              {needs.map((part, i) => (i % 2 === 0 ? part : (
                <strong key={i} className={`whitespace-nowrap ${part === 'required' ? 'text-white' : 'text-red-400'}`}>
                  {values[part]}
                </strong>
              )))}
            </p>
            {oneBucket && <p className="text-sky-400 text-sm font-semibold mb-2">{t('upgrade.oneBucket')}</p>}
            <p className="text-gray-500 text-sm mb-6">{t('upgrade.noExpiry')}</p>
            <div className="flex gap-3 justify-center">
              <button onClick={onClose} className="btn-ghost">{t('upgrade.later')}</button>
              <Link to="/pricing" onClick={onClose} className="btn-primary">{t('common.buyCredits')}</Link>
            </div>
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}
