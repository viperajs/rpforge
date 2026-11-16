/** The browser's device id (anti-farming, 2026-11-16): one random id, made
 * once and kept in local storage AND a first-party cookie — either copy
 * restores the other, so clearing one doesn't make a new device. It goes to
 * the API only as the X-Device-Id header of sign-up, sign-in (password or
 * Google) and email verification; the server keeps it with the account
 * (backend/security.py clean_device_id) and gives one free credit per device.
 * It is a soft signal: it never blocks a signup, a sign-in or a purchase.
 * No fingerprinting — nothing about the browser goes into it. The cookie
 * stays on this site: the API is another site and never receives it.
 *
 * ensureDeviceId is pure (its storage, cookie jar and randomness are passed
 * in) so tests/device.test.mjs runs it in node; deviceId() wires it to the
 * browser. */

export const DEVICE_STORAGE_KEY = 'rpforge_device';
export const DEVICE_COOKIE = 'rpforge_device';
export const DEVICE_HEADER = 'X-Device-Id';
export const DEVICE_COOKIE_MAX_AGE = 60 * 60 * 24 * 730; // two years, in seconds

// The server's rule (security._DEVICE_ID_RE): anything else is ignored there.
const DEVICE_ID_RE = /^[A-Za-z0-9_-]{16,64}$/;

export function isDeviceId(value: unknown): value is string {
  return typeof value === 'string' && DEVICE_ID_RE.test(value);
}

interface KeyStore {
  getItem(key: string): string | null;
  setItem(key: string, value: string): void;
}

interface CookieJar {
  get(): string;
  set(line: string): void;
}

export interface DeviceEnv {
  storage?: KeyStore | null;
  cookie?: CookieJar | null;
  random: () => string;
  secure?: boolean;
}

export function readCookie(cookies: string, name: string): string | null {
  for (const part of (cookies || '').split(';')) {
    const eq = part.indexOf('=');
    if (eq < 0) continue;
    if (part.slice(0, eq).trim() === name) {
      const value = part.slice(eq + 1).trim();
      return value || null;
    }
  }
  return null;
}

export function deviceCookie(id: string, secure: boolean): string {
  return `${DEVICE_COOKIE}=${id}; Path=/; Max-Age=${DEVICE_COOKIE_MAX_AGE}; SameSite=Lax${secure ? '; Secure' : ''}`;
}

function attempt<T>(fn: () => T): T | null {
  try {
    return fn();
  } catch {
    return null; // blocked storage or cookies: the id just isn't kept there
  }
}

/** The id this browser keeps, made now if it has none. Null only when no
 * usable id can be made (then the requests go without the header). */
export function ensureDeviceId(env: DeviceEnv): string | null {
  const stored = env.storage ? attempt(() => env.storage!.getItem(DEVICE_STORAGE_KEY)) : null;
  const cookied = env.cookie ? attempt(() => readCookie(env.cookie!.get(), DEVICE_COOKIE)) : null;
  const known = isDeviceId(stored) ? stored : isDeviceId(cookied) ? cookied : null;
  const id = known ?? attempt(env.random);
  if (!isDeviceId(id)) return null;
  if (stored !== id && env.storage) attempt(() => env.storage!.setItem(DEVICE_STORAGE_KEY, id));
  if (cookied !== id && env.cookie) attempt(() => env.cookie!.set(deviceCookie(id, Boolean(env.secure))));
  return id;
}

function randomId(): string {
  if (typeof crypto.randomUUID === 'function') return crypto.randomUUID();
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  return Array.from(bytes, (b) => b.toString(16).padStart(2, '0')).join('');
}

/** This browser's device id (made on first use). */
export function deviceId(): string | null {
  if (typeof window === 'undefined') return null;
  return ensureDeviceId({
    storage: attempt(() => window.localStorage),
    cookie: { get: () => document.cookie, set: (line) => { document.cookie = line; } },
    random: randomId,
    secure: window.location.protocol === 'https:',
  });
}

/** The header for the sign-up, sign-in and verification requests. */
export function deviceHeaders(): Record<string, string> {
  const id = deviceId();
  return id ? { [DEVICE_HEADER]: id } : {};
}
