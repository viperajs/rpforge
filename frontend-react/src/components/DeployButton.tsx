import Icon from './Icon';
import { useEffect, useRef, useState } from 'react';
import { Link } from 'react-router';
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
      <div className={`notice !block !px-3 !py-2 !text-xs ${
        done ? 'notice-ok' : failed ? 'notice-error' : actionRequired ? '' : 'notice-warn'
      }`}>
        <div className="flex items-center gap-2">
          {!terminal && <span className="chat-dot" />}
          <span>{STATUS_LABEL[status]}</span>
        </div>
        {(failed || actionRequired) && error && <div className="mt-1 break-words">{error}</div>}
        {terminal && (
          <button
            type="button"
            onClick={() => { setDeploymentId(null); setStatus(null); setError(''); }}
            className="link mt-1"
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
        type="button"
        onClick={open ? () => setOpen(false) : openPicker}
        aria-haspopup="menu"
        aria-expanded={open}
        className={compact ? 'btn-outline btn-sm' : 'btn-outline'}
      >
        <Icon name="upload" /> Deploy to Server
      </button>

      {open && (
        <div className="menu !w-72" role="menu">
          {servers === null && <div className="px-3 py-3 text-xs text-subtle">Loading servers…</div>}

          {servers && servers.length === 0 && (
            <div className="px-3 py-3 text-xs text-muted">
              No paired servers yet.{' '}
              <Link to="/dashboard#servers" onClick={() => setOpen(false)} className="link">Pair one</Link>
            </div>
          )}

          {servers && servers.length > 0 && (
            <>
              <div className="field-label !mb-0 px-3 py-1.5">Deploy to</div>
              {servers.map((s) => (
                <button
                  key={s.server_id}
                  type="button"
                  role="menuitem"
                  disabled={queueing}
                  onClick={() => deploy(s.server_id)}
                  className="menu-item w-full justify-between py-1.5 disabled:opacity-50"
                >
                  <span className="min-w-0">
                    <span className="block truncate text-sm text-ink">{s.name}</span>
                    <span className="block text-[11px] text-subtle">{lastSeenLabel(s.last_seen)}</span>
                  </span>
                  <span
                    className="h-2 w-2 flex-shrink-0 rounded-full"
                    style={{ background: isOnline(s.last_seen) ? 'var(--ok)' : 'var(--faint)' }}
                    title={isOnline(s.last_seen) ? 'online' : 'offline'}
                  />
                </button>
              ))}
            </>
          )}
        </div>
      )}
    </div>
  );
}
