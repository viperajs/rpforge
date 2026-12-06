// Keep released versions and wording in sync with backend/legal.py.
export const TERMS_VERSION = '2026-10-18';
export const REFUND_POLICY_VERSION = '2026-10-18';
/** The Terms once the server is on credits v2 (backend/legal.py
 * TERMS_VERSION_V2): usage-based credits, the three plans, their rollover. */
export const TERMS_VERSION_V2 = '2027-01-01';
export const CREDIT_DISCLOSURE = 'RPForge Credits are virtual credits that can only be used within RPForge. They have no cash value and cannot be withdrawn or exchanged for money.';
export const CONSENT_END = ' and request immediate access to the purchased digital credits. I understand that once credits are used, my right to cancel or receive a refund for the consumed digital service may be limited or lost, subject to applicable law.';
/** The monthly plan's checkout box, after "I agree to the Terms of Service and
 * Refund Policy" (backend/legal.py SUBSCRIPTION_CONSENT_TEXT). */
export const SUBSCRIPTION_CONSENT_END = " and request immediate access to the plan's digital credits. I understand that the plan renews every month at the price shown until I cancel it, that subscription credits I don't use expire at the end of each month except the carry-over described in the Terms, and that once credits are used, my right to cancel or receive a refund for the consumed digital service may be limited or lost, subject to applicable law.";
export const SUPPORT_EMAIL = (import.meta.env.VITE_SUPPORT_EMAIL || 'rpforgeai@proton.me').trim();
export const LEGAL_OPERATOR = (import.meta.env.VITE_LEGAL_OPERATOR || '').trim();
export const LEGAL_ADDRESS = (import.meta.env.VITE_LEGAL_ADDRESS || '').trim();
