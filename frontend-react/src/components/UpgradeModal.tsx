import type { ReactNode } from 'react';
import Icon from './Icon';
import { AnimatePresence, motion } from 'framer-motion';
import { Link } from 'react-router-dom';

interface Props {
  open: boolean;
  onClose: () => void;
  icon?: ReactNode;
  title?: string;
}

/** Shown when a generation is blocked by an empty credit balance (HTTP 402). */
export default function UpgradeModal({
  open,
  onClose,
  icon = <Icon name="credits" />,
  title = 'Out of Credits',
}: Props) {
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
            <h2 className="text-xl font-bold mb-2 font-display">{title}</h2>
            <p className="text-gray-400 text-sm mb-2">
              Each generation uses <strong className="text-white">1 credit</strong> — you have{' '}
              <strong className="text-red-400">0</strong> left.
            </p>
            <p className="text-gray-500 text-sm mb-6">
              Credits never expire. Grab a pack and keep building.
            </p>
            <div className="flex gap-3 justify-center">
              <button onClick={onClose} className="btn-ghost">Later</button>
              <Link to="/pricing" onClick={onClose} className="btn-primary">Buy Credits →</Link>
            </div>
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}
