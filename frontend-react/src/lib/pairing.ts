// Pairing a server (components/PairedServers.tsx). The pairing happens on the
// game server — the companion calls /deploy/exchange with the code — so the
// page has no event to wait for: it re-reads the server list while the code it
// issued can still be used, with the modal open or not (copying the command is
// the last step in the modal, so Done often comes before rpforge_pair). Pure,
// so node's test runner can import it.

/** How often the list is re-read while a pairing code is live. */
export const PAIR_POLL_MS = 3000;

/** The delay before the next read of /deploy/servers, or null to stop: no
 * code was issued, or it has expired (nothing can pair with it any more). */
export function pairingPollDelay(o: {
  issuedAt: number | null;
  expiresInMinutes: number;
  now: number;
}): number | null {
  if (o.issuedAt === null) return null;
  if (o.now >= o.issuedAt + o.expiresInMinutes * 60_000) return null;
  return PAIR_POLL_MS;
}

/** The servers in `after` that were not in `before`, the list as it stood when
 * the code was issued. A re-paired server keeps its server_id (the exchange
 * rotates its token on the same row), so it is not new. With no list to
 * compare (it had not loaded yet) nothing is new: every server would look it. */
export function newlyPaired<T extends { server_id: string }>(
  before: readonly { server_id: string }[] | null,
  after: readonly T[],
): T[] {
  if (before === null) return [];
  const known = new Set(before.map((s) => s.server_id));
  return after.filter((s) => !known.has(s.server_id));
}
