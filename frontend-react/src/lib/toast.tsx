import Icon from '../components/Icon';
import { createContext, useContext, useState, useCallback, ReactNode } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { trackEvent } from './presence';
import { toastStackClasses } from './frame';

type ToastType = 'success' | 'error' | 'info';
interface Toast {
  id: number;
  message: string;
  type: ToastType;
}

interface ToastContextValue {
  /** `log`: what an error toast records in the admin visit journey instead of
   * `message`, when the message carries the user's own content (a file name,
   * an email) — that journey takes fixed labels and our own messages only. */
  show: (message: string, type?: ToastType, log?: string) => void;
}

const ToastContext = createContext<ToastContextValue | undefined>(undefined);

const ICONS: Record<ToastType, ReactNode> = { success: <Icon name="check" />, error: <Icon name="close" />, info: <Icon name="info" /> };
const BG: Record<ToastType, string> = {
  success: 'bg-[#052e16] border-green-500/30 text-green-300',
  error:   'bg-[#2d0a0a] border-red-500/30 text-red-300',
  info:    'bg-[#0f1429] border-indigo-500/30 text-indigo-300',
};

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([]);

  const show = useCallback((message: string, type: ToastType = 'info', log?: string) => {
    // Errors the visitor saw feed the admin panel's visit journeys.
    if (type === 'error') trackEvent('error', log ?? message);
    const id = Date.now() + Math.random();
    setToasts((t) => [...t, { id, message, type }]);
    setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), 3200);
  }, []);

  return (
    <ToastContext.Provider value={{ show }}>
      {children}
      <div className={toastStackClasses}>
        <AnimatePresence>
          {toasts.map((t) => (
            <motion.div
              key={t.id}
              initial={{ opacity: 0, x: 60, scale: 0.95 }}
              animate={{ opacity: 1, x: 0, scale: 1 }}
              exit={{ opacity: 0, x: 60, scale: 0.95 }}
              transition={{ type: 'spring', stiffness: 320, damping: 26 }}
              className={`flex items-center gap-3 rounded-lg border px-4 py-3 text-sm shadow-2xl ${BG[t.type]}`}
            >
              <span className="text-lg leading-none">{ICONS[t.type]}</span>
              <span className="font-medium">{t.message}</span>
            </motion.div>
          ))}
        </AnimatePresence>
      </div>
    </ToastContext.Provider>
  );
}

export function useToast() {
  const ctx = useContext(ToastContext);
  if (!ctx) throw new Error('useToast must be used within <ToastProvider>');
  return ctx;
}
