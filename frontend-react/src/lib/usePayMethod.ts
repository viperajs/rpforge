import { useCallback, useEffect, useRef, useState } from 'react';
import { ApiError } from './api';
import {
  DEFAULT_METHOD, NEW_TAB_FEATURES, PAY_CRYPTO_PATH, cryptoChoice, methodAfterSelect, methodInForce, quotedPack,
  type CryptoChoice, type CryptoPack, type CryptoQuote, type PayMethod, type PurchaseKind, type ShownPack,
} from './cryptoPay';
import { createCryptoOrder, cryptoQuote } from './cryptoPayApi';

/** The order the review box made, as far as the pricing page needs it: its
 * amount. The address is /pay-crypto's to show and is not kept here. */
export interface MadeOrder { id: string; usdc_amount: string }

export interface PayWith {
  /** The selector's Crypto option (lib/cryptoPay.ts cryptoChoice). */
  choice: CryptoChoice;
  /** Card, or Crypto while it can be picked and was. */
  method: PayMethod;
  /** The quote's pack for the pack shown: what an order is made from. */
  pack: CryptoPack | null;
  /** The quote's network name and how long an order stays open. */
  network: string;
  orderMinutes: number;
  /** The order made for the pack shown, until another selection. */
  made: MadeOrder | null;
  /** Why the last order was not made. */
  problem: { message: string; code: string } | null;
  pick: (method: PayMethod) => void;
  /** The page's selection changed: carry the choice, forget the order. */
  selected: (kind: PurchaseKind) => void;
  /** Create the order and open /pay-crypto in a new tab. Resolves to whether it
   * was made, and whether the server says the page's numbers are stale. */
  create: (termsVersion: string, refundPolicyVersion: string) => Promise<{ made: boolean; stale: boolean; code: string }>;
}

/** "Pay with: Card / Crypto (USDC)" for the pricing pages' review box: the
 * public quote, the user's choice and the order a "Continue with crypto"
 * makes. Every decision is lib/cryptoPay.ts's; this only holds the state.
 * Card is untouched: beyond reading the quote, nothing here runs unless
 * Crypto is picked. */
export function usePayMethod(kind: PurchaseKind | null, shown: ShownPack | null, prices: unknown): PayWith {
  const [quote, setQuote] = useState<CryptoQuote | null>(null);
  const [chosen, setChosen] = useState<PayMethod>(DEFAULT_METHOD);
  const [made, setMade] = useState<MadeOrder | null>(null);
  const [problem, setProblem] = useState<PayWith['problem']>(null);
  const reads = useRef(0);

  const refresh = useCallback(() => {
    const read = ++reads.current;
    // A failed read keeps what the page has: no selector on a first failure.
    cryptoQuote().then((next) => { if (read === reads.current) setQuote(next); }).catch(() => { /* keep */ });
  }, []);
  // On load, and again whenever the page's own prices are replaced (`prices`
  // is its catalog): the quote is only shown beside the prices it matches.
  useEffect(refresh, [refresh, prices]);

  const pack = quotedPack(quote, shown);
  const choice = cryptoChoice(quote, kind ?? 'pack', pack);
  const method = methodInForce(chosen, choice);

  const pick = useCallback((next: PayMethod) => {
    setChosen(next);
    setProblem(null);
    if (next === 'crypto') refresh();
  }, [refresh]);

  const selected = useCallback((next: PurchaseKind) => {
    setChosen((was) => methodAfterSelect(was, next));
    setMade(null);
    setProblem(null);
    // A pack's total is quoted at the moment it is picked.
    if (next === 'pack') refresh();
  }, [refresh]);

  const create = useCallback(async (termsVersion: string, refundPolicyVersion: string) => {
    if (!pack) return { made: false, stale: false, code: 'no_quote' };
    setProblem(null);
    try {
      const { order } = await createCryptoOrder(pack, termsVersion, refundPolicyVersion);
      setMade({ id: order.id, usdc_amount: order.usdc_amount });
      // The order is the first thing on /pay-crypto. A browser that blocks the
      // tab says nothing (or throws), so the box also shows a link to it.
      try { window.open(PAY_CRYPTO_PATH, '_blank', NEW_TAB_FEATURES); } catch { /* the link in the box */ }
      return { made: true, stale: false, code: '' };
    } catch (e: any) {
      // A 409 in a sentence is checkout's "the package / the policies have
      // changed"; one with a code is the order's own refusal (three open, busy).
      const stale = e instanceof ApiError && e.status === 409 && !e.body?.detail?.error;
      const code = String(e?.body?.detail?.error ?? e?.status ?? 'error');
      setProblem({ message: e?.message || 'The order could not be created.', code });
      if (e instanceof ApiError) refresh();
      return { made: false, stale, code };
    }
  }, [pack, refresh]);

  return {
    choice, method, pack, network: quote ? quote.network : '', orderMinutes: quote ? quote.order_minutes : 0,
    made, problem, pick, selected, create,
  };
}
