import { Suspense, lazy, useEffect, useState } from 'react';
import { useLocation } from 'react-router';
import { buddyAllowed, useBuddyHidden } from '../../lib/buddyBus';

// Forge is its own download (components/buddy/ForgeBuddy.tsx + buddy.css),
// fetched once the page is idle. Never in the prerendered HTML: effects don't
// run there, so nothing of it renders.
const ForgeBuddy = lazy(() => import('./ForgeBuddy'));

type IdleWindow = Window & {
  requestIdleCallback?: (cb: () => void, opts?: { timeout: number }) => number;
  cancelIdleCallback?: (id: number) => void;
};

export default function BuddyMount() {
  const { pathname } = useLocation();
  const hidden = useBuddyHidden();
  const [ready, setReady] = useState(false);
  useEffect(() => {
    const w = window as IdleWindow;
    if (w.requestIdleCallback) {
      const id = w.requestIdleCallback(() => setReady(true), { timeout: 3000 });
      return () => w.cancelIdleCallback?.(id);
    }
    const t = window.setTimeout(() => setReady(true), 1500);
    return () => window.clearTimeout(t);
  }, []);
  if (!ready || hidden || !buddyAllowed(pathname)) return null;
  return <Suspense fallback={null}><ForgeBuddy /></Suspense>;
}
