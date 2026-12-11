import { API_BASE } from './api.ts';

/**
 * Time-on-site heartbeat for the admin panel (backend admin_metrics.py).
 *
 * Each tab makes a random visit id, kept in sessionStorage (not a cookie), and
 * sends it every HEARTBEAT_MS while the tab is visible and the visitor has
 * touched the page in the last IDLE_MS. The server counts the time between
 * heartbeats, so a hidden or idle tab simply stops adding time. The login token
 * goes along when there is one, only to tell signed-in visits apart.
 *
 * Each heartbeat also carries the page path (never the query string), which is
 * how the admin panel builds a visit's journey; trackPage() sends one right away
 * on navigation and trackEvent() records an action or error shown on the way.
 */
const HEARTBEAT_MS = 30_000; // must match admin_metrics.HEARTBEAT_INTERVAL
const IDLE_MS = 5 * 60_000;
const SESSION_KEY = 'rpforge_visit';

function visitId(): string {
  const fresh = () =>
    typeof crypto !== 'undefined' && 'randomUUID' in crypto
      ? crypto.randomUUID().replace(/-/g, '')
      : Array.from({ length: 32 }, () => Math.floor(Math.random() * 16).toString(16)).join('');
  try {
    let id = sessionStorage.getItem(SESSION_KEY);
    if (!id || !/^[A-Za-z0-9_-]{16,64}$/.test(id)) {
      id = fresh();
      sessionStorage.setItem(SESSION_KEY, id);
    }
    return id;
  } catch {
    return fresh();
  }
}

let started = false;
let beatNow: ((resume?: boolean) => void) | null = null;
let currentVisit: string | null = null;

/** Call on every route change: the time so far goes to the previous page. */
export function trackPage(): void {
  beatNow?.();
}

/** Record something that happened during the visit — an action ("Build ·
 * RPForge 2.0", "Opened checkout") or an error the visitor saw. Never user
 * content: only fixed labels and our own error messages. */
export function trackEvent(kind: 'action' | 'error', label: string): void {
  if (!currentVisit || !label.trim()) return;
  void fetch(`${API_BASE}/analytics/event`, {
    method: 'POST',
    keepalive: true,
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ session_id: currentVisit, kind, label: label.slice(0, 300) }),
  }).catch(() => {
    /* best effort */
  });
}

export function startPresence(): void {
  if (started || typeof document === 'undefined') return;
  started = true;

  const id = visitId();
  currentVisit = id;
  let lastInput = Date.now();

  const active = () => document.visibilityState === 'visible' && Date.now() - lastInput < IDLE_MS;

  // resume: the tab was hidden or idle until now — restart the clock, count nothing.
  const beat = (resume = false) => {
    let token: string | null = null;
    try {
      token = localStorage.getItem('rpforge_token');
    } catch {
      /* storage blocked — count the visit as signed out */
    }
    void fetch(`${API_BASE}/analytics/heartbeat`, {
      method: 'POST',
      keepalive: true,
      headers: {
        'Content-Type': 'application/json',
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: JSON.stringify({ session_id: id, resume, path: window.location.pathname }),
    }).catch(() => {
      /* best effort — never surfaces to the visitor */
    });
  };

  beatNow = (resume = false) => {
    lastInput = Date.now();
    beat(resume);
  };

  const onInput = () => {
    const wasIdle = Date.now() - lastInput >= IDLE_MS;
    lastInput = Date.now();
    // Back from idle: start the clock again now rather than at the next tick.
    if (wasIdle && document.visibilityState === 'visible') beat(true);
  };
  for (const ev of ['pointerdown', 'keydown', 'scroll', 'touchstart', 'mousemove']) {
    window.addEventListener(ev, onInput, { passive: true, capture: true });
  }

  document.addEventListener('visibilitychange', () => {
    // Leaving: count the time since the last tick. Returning: restart the clock.
    if (document.visibilityState === 'hidden') {
      if (Date.now() - lastInput < IDLE_MS) beat();
    } else {
      lastInput = Date.now();
      beat(true);
    }
  });

  window.setInterval(() => {
    if (active()) beat();
  }, HEARTBEAT_MS);

  if (document.visibilityState === 'visible') beat();
}
