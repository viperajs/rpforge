import { apiFetch } from './api';
import { adminFetch, listQuery } from './admin';
import type { AdminCryptoOrder, AdminCryptoPage, CryptoApproval, CryptoOrder, CryptoPack, CryptoPage, CryptoQuote } from './cryptoPay';

/** The crypto endpoints (backend main.py "Crypto payments"). An order sends
 * the pack exactly as the page showed it — the server's own numbers — and the
 * server refuses anything else with a 409, as card checkout does. */

/** Public: whether the server takes crypto payments and what each pack comes
 * to in USDC — what the pricing page's "Pay with" selector shows. */
export const cryptoQuote = () => apiFetch<CryptoQuote>('/crypto/quote');

/** How many crypto orders the account has, by what they wait for: the Account
 * page's entry. Counts only — the orders themselves are /pay-crypto's. */
export const cryptoOrdersSummary = () => apiFetch<{ total: number; pending: number; submitted: number }>('/crypto/orders/summary');

export const cryptoPage = () => apiFetch<CryptoPage>('/crypto/orders');

export function createCryptoOrder(pack: CryptoPack, termsVersion: string, refundPolicyVersion: string) {
  return apiFetch<{ order: CryptoOrder }>('/crypto/orders', {
    method: 'POST',
    body: JSON.stringify({
      pack: pack.key,
      terms_accepted: true,
      terms_version: termsVersion,
      refund_policy_version: refundPolicyVersion,
      amount: pack.amount,
      credits: pack.credits,
      bonus_credits: pack.bonus_credits,
      currency: pack.currency,
    }),
  });
}

export const submitTxHash = (orderId: string, txHash: string) =>
  apiFetch<{ order: CryptoOrder }>(`/crypto/orders/${encodeURIComponent(orderId)}/tx`, {
    method: 'POST',
    body: JSON.stringify({ tx_hash: txHash }),
  });

// ─── Admin → Crypto payments ─────────────────────────────────────────────────

export const adminCryptoOrders = (params: { q?: string; status?: string; limit: number; offset: number }) =>
  adminFetch<AdminCryptoPage>(`/admin/crypto/orders${listQuery(params)}`);

export const recheckCryptoOrder = (id: string) =>
  adminFetch<{ order: AdminCryptoOrder }>(`/admin/crypto/orders/${encodeURIComponent(id)}/recheck`, { method: 'POST' });

/** Approve the order for the transaction the admin is looking at: the server
 * grants nothing when the order carries another hash by now. */
export const approveCryptoOrder = (order: Pick<AdminCryptoOrder, 'id' | 'tx_hash'>, confirmUnmatched: boolean) =>
  adminFetch<CryptoApproval>(`/admin/crypto/orders/${encodeURIComponent(order.id)}/approve`, {
    method: 'POST',
    body: JSON.stringify({ tx_hash: order.tx_hash, confirm_unmatched: confirmUnmatched }),
  });

export const rejectCryptoOrder = (id: string, reason: string) =>
  adminFetch<{ order: AdminCryptoOrder }>(`/admin/crypto/orders/${encodeURIComponent(id)}/reject`, {
    method: 'POST',
    body: JSON.stringify({ reason }),
  });
