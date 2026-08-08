import { useEffect, useState } from 'react';
import { useToast } from '../lib/toast';
import {
  listServers, createPairCode, revokeServer, isOnline, lastSeenLabel,
  type PairedServer,
} from '../lib/deploy';

/**
 * Settings section: manage the servers the rpforge_deploy companion has paired
 * to this account. Pair a new one (shows a one-time code), see last-seen, revoke.
 */
export default function PairedServers() {
  const { show } = useToast();
  const [servers, setServers] = useState<PairedServer[] | null>(null);
  const [pairing, setPairing] = useState(false);
  const [code, setCode] = useState<string | null>(null);
  const [expiresIn, setExpiresIn] = useState<number>(10);

  async function refresh() {
    try { setServers(await listServers()); }
    catch { setServers([]); }
  }
  useEffect(() => { refresh(); }, []);

  async function pair() {
    setPairing(true);
    try {
      const r = await createPairCode();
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
    <div id="servers" className="bg-[#0d0d13] border border-white/[0.07] rounded-xl overflow-hidden mb-8 scroll-mt-24">
      <div className="flex items-center justify-between px-5 py-4 border-b border-[#1e1e1e]">
        <div>
          <h2 className="font-bold text-white">Paired Servers</h2>
          <p className="text-gray-500 text-xs mt-0.5">
            Deploy generated scripts straight to your FiveM server with the <code className="text-gray-400">rpforge_deploy</code> resource.
          </p>
        </div>
        <button onClick={pair} disabled={pairing} className="btn-primary text-sm">
          {pairing ? 'Generating…' : 'Pair New Server'}
        </button>
      </div>

      {code && (
        <div className="mx-5 mt-4 rounded-lg border border-blue-500/30 bg-blue-500/5 p-4">
          <div className="text-xs text-gray-400 mb-1">In your FiveM server console, run:</div>
          <div className="flex items-center gap-2 flex-wrap">
            <code className="text-lg font-black tracking-widest text-blue-300 select-all">rpforge_pair {code}</code>
            <button
              onClick={() => { navigator.clipboard?.writeText(`rpforge_pair ${code}`); show('Copied!', 'success'); }}
              className="btn-ghost text-xs py-1 px-2"
            >Copy</button>
          </div>
          <div className="text-[11px] text-gray-500 mt-2">
            Valid for {expiresIn} minutes · one-time use · the server appears below once it pairs.
          </div>
        </div>
      )}

      <div className="p-2">
        {servers === null && <div className="px-3 py-6 text-center text-gray-600 text-sm">Loading…</div>}

        {servers && servers.length === 0 && (
          <div className="px-3 py-8 text-center">
            <div className="text-3xl mb-2">🖥️</div>
            <p className="text-gray-500 text-sm">No servers paired yet.</p>
          </div>
        )}

        {servers && servers.length > 0 && (
          <div className="divide-y divide-[#1a1a1a]">
            {servers.map((s) => (
              <div key={s.server_id} className="flex items-center gap-3 px-3 py-3">
                <span className={`w-2.5 h-2.5 rounded-full flex-shrink-0 ${isOnline(s.last_seen) ? 'bg-green-400' : 'bg-gray-600'}`}
                      title={isOnline(s.last_seen) ? 'online' : 'offline'} />
                <div className="flex-1 min-w-0">
                  <div className="text-sm text-white truncate">{s.name}</div>
                  <div className="text-[11px] text-gray-500 font-mono truncate">{s.server_id}</div>
                </div>
                <div className="text-xs text-gray-500 flex-shrink-0">{lastSeenLabel(s.last_seen)}</div>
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
