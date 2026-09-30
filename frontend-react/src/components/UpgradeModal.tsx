import type { ReactNode } from 'react';
import Icon from './Icon';
import { AnimatePresence, motion } from 'framer-motion';
import { Link } from 'react-router-dom';
import { useT } from '../lib/i18n';

interface Props {
  open: boolean;
  onClose: () => void;
  icon?: ReactNode;
  /** What the blocked action costs and what the user has — a 4- or 8-credit
   * build must not be explained as "1 credit, you have 0". */
  required?: number;
  balance?: number;
  /** The user has trial credits, but they only pay for Standard. */
  trialOnly?: boolean;
}

/** Shown when a generation is blocked by too small a credit balance (HTTP 402
 * or the client-side check before sending). */
export default function UpgradeModal({
  open, onClose, icon = <Icon name="credits" />, required = 1, balance = 0, trialOnly = false,
}: Props) {
  const t = useT();
  const credits = (n: number) => `${n} ${n === 1 ? t('common.credit') : t('common.credits')}`;
  const [before, after] = t('upgrade.needs').split('{required}');
  const [between, end] = (after ?? '').split('{balance}');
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
          >
            <div className="text-5xl mb-4">{icon}</div>
            <h2 className="text-xl font-bold mb-2 font-display">
              {balance > 0 || trialOnly ? t('upgrade.titleShort') : t('upgrade.title')}
            </h2>
            {trialOnly && <p className="text-sky-400 text-sm font-semibold mb-2">{t('credits.trialStandardOnly')}</p>}
            <p className="text-gray-400 text-sm mb-2">
              {before}<strong className="text-white">{credits(required)}</strong>{between}
              <strong className="text-red-400">{balance}</strong>{end}
            </p>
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
