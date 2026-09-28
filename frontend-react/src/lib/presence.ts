import { API_BASE } from './api';

/**
 * Time-on-site heartbeat for the admin panel (backend admin_metrics.py).
 *
 * Each tab makes a random visit id, kept in sessionStorage (not a cookie), and
 * sends it every HEARTBEAT_MS while the tab is visible and the visitor has
 * touched the page in the last IDLE_MS. The server counts the time between
 * heartbeats, so a hidden or idle tab simply stops adding time. The login token
 * goes along when there is one, only to tell signed-in visits apart.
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

export function startPresence(): void {
  if (started || typeof document === 'undefined') return;
  started = true;

  const id = visitId();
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
      body: JSON.stringify({ session_id: id, resume }),
    }).catch(() => {
      /* best effort — never surfaces to the visitor */
    });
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
