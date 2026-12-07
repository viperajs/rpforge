import { useEffect, useRef, useState } from 'react';
import { apiFetch } from './api';
import { NO_QUOTE, QUOTE_DEBOUNCE_MS, quoteAnswer, type QuoteState } from './quote';

/** The size quote of what the composer holds (POST /chat/quote, lib/quote.ts):
 * asked QUOTE_DEBOUNCE_MS after the last change of `body`, an answer for an
 * older body dropped. `body` null: nothing to quote. The body is compared by
 * identity — memoise it on what it is made of. A body whose answer is not in
 * reads as loading from its first render, never as the last body's answer
 * (the effect that starts the ask runs after that render). */
export function useQuote(body: Record<string, unknown> | null): QuoteState {
  const [state, setState] = useState<{ body: Record<string, unknown> | null; quote: QuoteState }>(
    { body: null, quote: NO_QUOTE });
  const asked = useRef(0);
  useEffect(() => {
    const id = ++asked.current;
    if (!body) {
      setState({ body, quote: NO_QUOTE });
      return undefined;
    }
    setState({ body, quote: { ...NO_QUOTE, loading: true } });
    const abort = new AbortController();
    const timer = setTimeout(() => {
      apiFetch('/chat/quote', { method: 'POST', body: JSON.stringify(body), signal: abort.signal })
        .then((answer) => {
          if (asked.current === id) setState({ body, quote: { ...quoteAnswer(answer), loading: false, failed: false } });
        })
        .catch(() => {
          if (asked.current === id && !abort.signal.aborted) setState({ body, quote: { ...NO_QUOTE, failed: true } });
        });
    }, QUOTE_DEBOUNCE_MS);
    return () => {
      clearTimeout(timer);
      abort.abort();
    };
  }, [body]);
  if (!body) return NO_QUOTE;
  return state.body === body ? state.quote : { ...NO_QUOTE, loading: true };
}
