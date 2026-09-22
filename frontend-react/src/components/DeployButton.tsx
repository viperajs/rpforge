import Icon from './Icon';
import { useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { useToast } from '../lib/toast';
import {
  listServers, queueDeployment, getDeploymentStatus, isOnline, lastSeenLabel,
  type PairedServer, type DeploymentStatus,
} from '../lib/deploy';

const STATUS_LABEL: Record<DeploymentStatus, string> = {
  queued: 'Queued — waiting for the server to pick it up…',
  installing: 'Installing on the server…',
  installed: 'Installed and started',
  action_required: 'Files staged — one manual step left',
  failed: 'Install failed',
};

/**
 * Deploy-to-Server control for one generation. Loads the caller's paired
 * servers, lets them pick one (if more than one), queues the deployment, then
 * polls its status until it reaches a terminal state (installed/failed).
 */
export default function DeployButton({ generationId, compact }: { generationId: number; compact?: boolean }) {
  const { show } = useToast();
  const [open, setOpen] = useState(false);
  const [servers, setServers] = useState<PairedServer[] | null>(null);
  const [deploymentId, setDeploymentId] = useState<number | null>(null);
  const [status, setStatus] = useState<DeploymentStatus | null>(null);
  const [error, setError] = useState<string>('');
  const [queueing, setQueueing] = useState(false);
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);

  useEffect(() => () => { if (pollRef.current) clearInterval(pollRef.current); }, []);

  async function openPicker() {
    setOpen(true);
    if (servers === null) {
      try { setServers(await listServers()); }
      catch { setServers([]); show('Could not load your paired servers.', 'error'); }
    }
  }

  async function deploy(serverId: string) {
    setQueueing(true);
    setError('');
    try {
      const { deployment_id, status: st } = await queueDeployment(generationId, serverId);
      setDeploymentId(deployment_id);
      setStatus(st);
      setOpen(false);
      startPolling(deployment_id);
      show('Deployment queued.', 'success');
    } catch (e: any) {
      show(e?.message || 'Could not queue the deployment.', 'error');
    } finally {
      setQueueing(false);
    }
  }

  function startPolling(id: number) {
    if (pollRef.current) clearInterval(pollRef.current);
    pollRef.current = setInterval(async () => {
      try {
        const s = await getDeploymentStatus(id);
        setStatus(s.status);
        setError(s.error || '');
        if (s.status === 'installed' || s.status === 'action_required' || s.status === 'failed') {
          if (pollRef.current) clearInterval(pollRef.current);
          const message = s.status === 'installed' ? 'Installed on the server!'
            : s.status === 'action_required' ? 'Files staged — one manual step left.'
            : 'Deployment failed.';
          show(message, s.status === 'failed' ? 'error' : 'success');
        }
      } catch { /* transient — keep polling */ }
    }, 3000);
  }

  // ── Active deployment: show live status instead of the button ──
  if (deploymentId && status) {
    const done = status === 'installed';
    const actionRequired = status === 'action_required';
    const failed = status === 'failed';
    const terminal = done || actionRequired || failed;
    return (
      <div className={`text-xs rounded-lg px-3 py-2 border ${
        done ? 'border-green-500/30 text-green-300 bg-green-500/5'
        : failed ? 'border-red-500/30 text-red-300 bg-red-500/5'
        : actionRequired ? 'border-blue-500/30 text-blue-300 bg-blue-500/5'
        : 'border-amber-500/30 text-amber-300 bg-amber-500/5'
      }`}>
        <div className="flex items-center gap-2">
          {!terminal && <span className="inline-block w-2 h-2 rounded-full bg-amber-400 animate-pulse" />}
          <span>{STATUS_LABEL[status]}</span>
        </div>
        {failed && error && <div className="mt-1 text-red-400/90 break-words">{error}</div>}
        {actionRequired && error && <div className="mt-1 text-blue-300/90 break-words">{error}</div>}
        {terminal && (
          <button
            onClick={() => { setDeploymentId(null); setStatus(null); setError(''); }}
            className="mt-1 text-gray-400 hover:text-white underline"
          >
            Deploy again
          </button>
        )}
      </div>
    );
  }

  return (
    <div className="relative inline-block">
      <button
        onClick={open ? () => setOpen(false) : openPicker}
        className={`btn-ghost ${compact ? 'text-xs py-1.5 px-3' : 'text-sm'}`}
        style={{ color: '#60a5fa', borderColor: '#3b82f633' }}
      >
        <Icon name="upload" /> Deploy to Server
      </button>

      {open && (
        <div className="absolute right-0 z-20 mt-2 w-72 bg-[#0d0d13] border border-white/10 rounded-xl shadow-xl p-2">
          {servers === null && <div className="px-3 py-3 text-gray-500 text-xs">Loading servers…</div>}

          {servers && servers.length === 0 && (
            <div className="px-3 py-3 text-xs text-gray-400">
              No paired servers yet.
              <Link to="/dashboard#servers" onClick={() => setOpen(false)} className="text-blue-400 hover:underline ml-1">
                Pair one →
              </Link>
            </div>
          )}

          {servers && servers.length > 0 && (
            <div className="space-y-1">
              <div className="px-2 py-1 text-[10px] uppercase tracking-wider text-gray-600">Deploy to</div>
              {servers.map((s) => (
                <button
                  key={s.server_id}
                  disabled={queueing}
                  onClick={() => deploy(s.server_id)}
                  className="w-full flex items-center justify-between gap-2 px-3 py-2 rounded-lg hover:bg-white/[0.05] text-left disabled:opacity-50"
                >
                  <span className="min-w-0">
                    <span className="block text-sm text-white truncate">{s.name}</span>
                    <span className="block text-[11px] text-gray-500">{lastSeenLabel(s.last_seen)}</span>
                  </span>
                  <span className={`w-2 h-2 rounded-full flex-shrink-0 ${isOnline(s.last_seen) ? 'bg-green-400' : 'bg-gray-600'}`}
                        title={isOnline(s.last_seen) ? 'online' : 'offline'} />
                </button>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
