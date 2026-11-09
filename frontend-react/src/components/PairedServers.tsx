import Icon from './Icon';
import { useEffect, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { useToast } from '../lib/toast';
import { useDialog } from '../lib/useDialog';
import {
  listServers, createPairCode, revokeServer, isOnline, lastSeenLabel, companionDownloadUrl,
  type PairedServer,
} from '../lib/deploy';
import { newlyPaired, pairingPollDelay } from '../lib/pairing';

/**
 * Settings section: manage the servers the rpforge_deploy companion has paired
 * to this account. Download the companion, walk through pairing it (modal),
 * see last-seen, revoke.
 */
export default function PairedServers() {
  const { show } = useToast();
  const [servers, setServers] = useState<PairedServer[] | null>(null);
  const [modalOpen, setModalOpen] = useState(false);
  const [pairing, setPairing] = useState(false);
  const [code, setCode] = useState<string | null>(null);
  const [expiresIn, setExpiresIn] = useState<number>(10);
  // The latest code issued: when, for how long, and the list as it stood then.
  const [issued, setIssued] = useState<{ at: number; minutes: number; before: PairedServer[] | null } | null>(null);

  async function refresh() {
    try { setServers(await listServers()); }
    catch { setServers([]); }
  }
  useEffect(() => { refresh(); }, []);

  // The companion pairs from the game server, so nothing tells this page:
  // re-read the list while the code can still be used (also after Done), and
  // once a server that was not there before is in it, say so and close the
  // modal so the list shows it.
  useEffect(() => {
    if (!issued) return;
    let stopped = false;
    let timer: number | undefined;
    const next = () => {
      const delay = pairingPollDelay({ issuedAt: issued.at, expiresInMinutes: issued.minutes, now: Date.now() });
      if (delay === null) return;
      timer = window.setTimeout(async () => {
        try {
          const list = await listServers();
          if (stopped) return;
          setServers(list);
          const paired = newlyPaired(issued.before, list);
          if (paired.length) {
            setIssued(null);
            setModalOpen(false);
            show(`Server "${paired[0].name}" paired.`, 'success');
            return;
          }
        } catch { /* try again on the next tick */ }
        if (!stopped) next();
      }, delay);
    };
    next();
    return () => { stopped = true; window.clearTimeout(timer); };
  }, [issued]);

  function openPairingModal() {
    setCode(null);
    setModalOpen(true);
  }

  function closePairingModal() {
    setModalOpen(false);
    refresh();
  }

  async function pair() {
    setPairing(true);
    try {
      const r = await createPairCode();
      setIssued({ at: Date.now(), minutes: r.expires_in_minutes, before: servers });
      setCode(r.code);
      setExpiresIn(r.expires_in_minutes);
    } catch (e: any) {
      show(e?.message || 'Could not create a pairing code.', 'error');
    } finally {
      setPairing(false);
    }
  }

  async function revoke(s: PairedServer) {
    if (!confirm(`Revoke "${s.name}"? Its deploy token stops working immediately.`)) return;
    try {
      await revokeServer(s.server_id);
      show('Server revoked.', 'success');
      refresh();
    } catch (e: any) {
      show(e?.message || 'Could not revoke the server.', 'error');
    }
  }

  return (
    <div id="servers" className="bg-surface border border-line rounded-[14px] overflow-hidden scroll-mt-24">
      <div className="flex flex-wrap items-center justify-between gap-3 px-5 py-4 border-b border-line">
        <div className="min-w-0">
          <h2 className="h-card">Deploy to Server</h2>
          <p className="text-subtle text-xs mt-0.5">
            Deploy generated scripts straight to your FiveM server with the <code className="text-gray-400">rpforge_deploy</code> resource.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <a href={companionDownloadUrl()} download className="btn-ghost">
            <Icon name="download" /> Download companion
          </a>
          <button onClick={openPairingModal} className="btn-primary btn-sm">
            Pair a server
          </button>
        </div>
      </div>

      <PairingModal
        open={modalOpen}
        code={code}
        expiresIn={expiresIn}
        pairing={pairing}
        onGenerateCode={pair}
        onClose={closePairingModal}
      />

      <div className="p-2">
        {servers === null && <div className="px-3 py-6 text-center text-gray-600 text-sm">Loading…</div>}

        {servers && servers.length === 0 && (
          <div className="px-3 py-8 text-center">
            <div className="text-3xl mb-2"><Icon name="server" /></div>
            <p className="text-gray-500 text-sm">No servers paired yet.</p>
          </div>
        )}

        {servers && servers.length > 0 && (
          <div className="divide-y divide-[#1a1a1a]">
            {servers.map((s) => (
              <div key={s.server_id} className="flex items-center gap-2 sm:gap-3 px-3 py-3 flex-wrap">
                <span className={`w-2.5 h-2.5 rounded-full flex-shrink-0 ${isOnline(s.last_seen) ? 'bg-green-400' : 'bg-gray-600'}`}
                      title={isOnline(s.last_seen) ? 'online' : 'offline'} />
                <div className="flex-1 min-w-0">
                  <div className="text-sm text-white truncate">{s.name}</div>
                  <div className="text-[11px] text-gray-500 font-mono truncate">{s.server_id}</div>
                </div>
                <div className="text-xs text-gray-500 flex-shrink-0 hidden xs:block">{lastSeenLabel(s.last_seen)}</div>
                <button onClick={() => revoke(s)} className="btn-ghost text-xs py-1 px-2 text-red-400 border-red-500/20">
                  Revoke
                </button>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

interface PairingModalProps {
  open: boolean;
  code: string | null;
  expiresIn: number;
  pairing: boolean;
  onGenerateCode: () => void;
  onClose: () => void;
}

/** Walks through the full first-time setup: download the companion, drop it
 * into resources/, ensure it, restart, then run rpforge_pair <code>. The code
 * itself is a separate, on-demand step (5) since it's single-use with a
 * 10-minute TTL and steps 1-4 can easily take longer than that. */
function PairingModal({ open, code, expiresIn, pairing, onGenerateCode, onClose }: PairingModalProps) {
  const { show } = useToast();
  const boxRef = useDialog<HTMLDivElement>(open, onClose);

  return (
    <AnimatePresence>
      {open && (
        <motion.div
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          className="modal-overlay"
          onClick={(e) => { if (e.target === e.currentTarget) onClose(); }}
        >
          <motion.div
            initial={{ opacity: 0, y: 20, scale: 0.96 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: 20, scale: 0.96 }}
            transition={{ type: 'spring', damping: 24, stiffness: 260 }}
            className="modal-box text-left max-w-lg"
            ref={boxRef}
            role="dialog"
            aria-modal="true"
            aria-label="Pair a FiveM server"
          >
            <h2 className="text-xl font-bold mb-1 font-display text-white">Pair a FiveM Server</h2>
            <p className="text-gray-500 text-sm mb-5">
              One-time setup. After pairing, use <strong className="text-white">Deploy to Server</strong> on any generation.
            </p>

            <ol className="space-y-4">
              <li className="flex gap-3">
                <StepNumber n={1} />
                <div className="flex-1 min-w-0">
                  <div className="text-sm text-white font-medium mb-1.5">Download the companion resource</div>
                  <a href={companionDownloadUrl()} download className="btn-ghost text-xs py-1.5 px-3 inline-block">
                    <Icon name="download" /> rpforge_deploy.zip
                  </a>
                </div>
              </li>

              <li className="flex gap-3">
                <StepNumber n={2} />
                <div className="flex-1 min-w-0 text-sm text-gray-300 pt-1">
                  Unzip it into your server's <code className="text-gray-400 bg-white/5 px-1 rounded">resources/</code> folder,
                  so you end up with <code className="text-gray-400 bg-white/5 px-1 rounded">resources/rpforge_deploy/</code>.
                </div>
              </li>

              <li className="flex gap-3">
                <StepNumber n={3} />
                <div className="flex-1 min-w-0">
                  <div className="text-sm text-gray-300 mb-1.5 pt-1">Add to <code className="text-gray-400 bg-white/5 px-1 rounded">server.cfg</code>:</div>
                  <CopyLine text="ensure rpforge_deploy" onCopy={() => show('Copied!', 'success')} />
                </div>
              </li>

              <li className="flex gap-3">
                <StepNumber n={4} />
                <div className="flex-1 min-w-0 text-sm text-gray-300 pt-1">
                  Restart your server (or run <code className="text-gray-400 bg-white/5 px-1 rounded">refresh</code> then{' '}
                  <code className="text-gray-400 bg-white/5 px-1 rounded">ensure rpforge_deploy</code> in the console).
                </div>
              </li>

              <li className="flex gap-3">
                <StepNumber n={5} />
                <div className="flex-1 min-w-0">
                  <div className="text-sm text-gray-300 mb-1.5 pt-1">Run the pairing command in your server console:</div>
                  {!code ? (
                    <button onClick={onGenerateCode} disabled={pairing} className="btn-primary text-xs py-1.5 px-3">
                      {pairing ? 'Generating…' : 'Generate Pairing Code'}
                    </button>
                  ) : (
                    <>
                      <CopyLine text={`rpforge_pair ${code}`} onCopy={() => show('Copied!', 'success')} highlight />
                      <div className="text-[11px] text-gray-500 mt-2">
                        Valid for {expiresIn} minutes · one-time use · the server appears below once it pairs.{' '}
                        <button onClick={onGenerateCode} disabled={pairing} className="text-blue-400 hover:underline">
                          Generate a new code
                        </button>
                      </div>
                    </>
                  )}
                </div>
              </li>
            </ol>

            <div className="flex justify-end mt-6">
              <button onClick={onClose} className="btn-ghost">Done</button>
            </div>
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}

function StepNumber({ n }: { n: number }) {
  return (
    <span className="flex-shrink-0 w-6 h-6 rounded-full bg-white/[0.07] text-gray-300 text-xs font-bold flex items-center justify-center">
      {n}
    </span>
  );
}

function CopyLine({ text, onCopy, highlight }: { text: string; onCopy: () => void; highlight?: boolean }) {
  return (
    <div className="flex items-center gap-2 flex-wrap">
      <code className={highlight
        ? 'text-lg font-black tracking-widest text-blue-300 select-all'
        : 'text-xs text-gray-300 bg-white/5 px-2 py-1 rounded select-all'}>
        {text}
      </code>
      <button
        onClick={() => { navigator.clipboard?.writeText(text); onCopy(); }}
        className="btn-ghost text-xs py-1 px-2"
      >Copy</button>
    </div>
  );
}
