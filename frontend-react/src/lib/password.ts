/**
 * Password policy — the client-side copy of the rule the backend enforces on
 * register and password reset (backend/auth.py: password_problem).
 *
 * Login deliberately does not check any of this, so accounts created before
 * the policy existed keep working.
 */
export const PASSWORD_MIN_LENGTH = 8;

export interface PasswordRule {
  /** i18n key describing the rule. */
  key: string;
  test: (password: string) => boolean;
}

export const PASSWORD_RULES: PasswordRule[] = [
  { key: 'auth.pw.length', test: (p) => p.length >= PASSWORD_MIN_LENGTH },
  { key: 'auth.pw.letter', test: (p) => /[a-zA-Z]/.test(p) },
  { key: 'auth.pw.number', test: (p) => /\d/.test(p) },
];

/** Rules the password still fails, in display order. */
export function passwordProblems(password: string): PasswordRule[] {
  return PASSWORD_RULES.filter((rule) => !rule.test(password));
}

export function isPasswordValid(password: string): boolean {
  return passwordProblems(password).length === 0;
}

/** 0 = empty, 1 = weak, 2 = fair, 3 = strong. */
export function passwordStrength(password: string): 0 | 1 | 2 | 3 {
  if (!password) return 0;
  let score = 0;
  if (password.length >= PASSWORD_MIN_LENGTH) score += 1;
  if (password.length >= 12) score += 1;
  if (/[a-z]/.test(password) && /[A-Z]/.test(password)) score += 1;
  if (/\d/.test(password)) score += 1;
  if (/[^a-zA-Z0-9]/.test(password)) score += 1;
  if (score <= 2) return 1;
  if (score <= 4) return 2;
  return 3;
}

export const STRENGTH_LABEL_KEY = [
  'auth.pw.weak', 'auth.pw.weak', 'auth.pw.fair', 'auth.pw.strong',
];
