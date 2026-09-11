import { useEffect, useRef } from 'react';

const CLIENT_ID = import.meta.env.VITE_GOOGLE_CLIENT_ID as string | undefined;
/** True when the client id is configured — the modal hides the divider if not. */
export const GOOGLE_ENABLED = Boolean(CLIENT_ID);

// ?hl=en pins the library itself to English. Without it GIS follows the browser
// locale, so the same page renders a Bulgarian button for a Bulgarian visitor.
const GSI_SRC = 'https://accounts.google.com/gsi/client?hl=en';

declare global {
  interface Window { google?: any; }
}

function loadGsi(): Promise<void> {
  return new Promise((resolve, reject) => {
    if (window.google?.accounts?.id) return resolve();
    const existing = document.querySelector(`script[src="${GSI_SRC}"]`);
    if (existing) { existing.addEventListener('load', () => resolve()); return; }
    const s = document.createElement('script');
    s.src = GSI_SRC; s.async = true; s.defer = true;
    s.onload = () => resolve();
    s.onerror = () => reject(new Error('Failed to load Google script'));
    document.head.appendChild(s);
  });
}

export default function GoogleButton({ onCredential }: { onCredential: (c: string) => void }) {
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!GOOGLE_ENABLED) return;  // not configured → render nothing
    let cancelled = false;
    loadGsi().then(() => {
      if (cancelled || !ref.current || !window.google) return;
      window.google.accounts.id.initialize({
        client_id: CLIENT_ID,
        callback: (resp: { credential: string }) => onCredential(resp.credential),
      });
      window.google.accounts.id.renderButton(ref.current, {
        theme: 'outline',
        size: 'large',
        width: 320,
        text: 'continue_with',
        // locale keeps the label English for every visitor (and stops the
        // button from changing size between locales).
        locale: 'en',
      });
    }).catch(() => { /* network/script failure — button just won't show */ });
    return () => { cancelled = true; };
  }, [onCredential]);

  if (!GOOGLE_ENABLED) return null;
  return <div ref={ref} className="flex justify-center" />;
}
