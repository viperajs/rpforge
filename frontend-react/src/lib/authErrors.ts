/**
 * The API returns human-readable English `detail` strings. Translate the ones
 * the auth endpoints actually emit and show anything else verbatim, so a new
 * backend message degrades to readable English instead of an empty box.
 *
 * Keep the needles in sync with PASSWORD_MESSAGES in backend/auth.py.
 */
const AUTH_ERROR_MAP: Array<[needle: string, key: string]> = [
  ['invalid email or password', 'auth.err.invalidCredentials'],
  ['email already registered', 'auth.err.emailTaken'],
  ['at least 8 characters', 'auth.err.pwTooShort'],
  ['must contain a letter', 'auth.err.pwNeedsLetter'],
  ['must contain a number', 'auth.err.pwNeedsNumber'],
  ['valid email address', 'auth.err.invalidEmail'],
  ['disposable email', 'auth.err.disposableEmail'],
];

export function authErrorText(
  message: string | undefined,
  t: (key: string, fallback?: string) => string,
): string {
  const raw = (message || '').trim();
  if (!raw) return t('err.generic');
  const lower = raw.toLowerCase();
  for (const [needle, key] of AUTH_ERROR_MAP) {
    if (lower.includes(needle)) return t(key);
  }
  return raw;
}
