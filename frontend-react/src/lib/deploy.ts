import { apiFetch, API_BASE } from './api';

export interface PairedServer {
  server_id: string;
  name: string;
  last_seen: string | null;
  created_at: string | null;
}

export type DeploymentStatus = 'queued' | 'installing' | 'installed' | 'action_required' | 'failed';

export interface DeploymentState {
  deployment_id: number;
  server_id: string;
  generation_id: number;
  status: DeploymentStatus;
  error: string;
  updated_at: string | null;
}

export function listServers(): Promise<PairedServer[]> {
  return apiFetch<PairedServer[]>('/deploy/servers');
}

/** Direct download link for the rpforge_deploy companion resource — no auth,
 * the zip carries no secrets. The API URL is baked into config.lua server-side. */
export function companionDownloadUrl(): string {
  return `${API_BASE}/deploy/companion.zip`;
}

export function createPairCode(): Promise<{ code: string; expires_in_minutes: number }> {
  return apiFetch('/deploy/pair', { method: 'POST' });
}

export function revokeServer(serverId: string): Promise<{ revoked: boolean }> {
  return apiFetch(`/deploy/servers/${encodeURIComponent(serverId)}`, { method: 'DELETE' });
}

export function queueDeployment(
  generationId: number,
  serverId: string,
): Promise<{ deployment_id: number; status: DeploymentStatus }> {
  return apiFetch('/deploy/queue', {
    method: 'POST',
    body: JSON.stringify({ generation_id: generationId, server_id: serverId }),
  });
}

export function getDeploymentStatus(deploymentId: number): Promise<DeploymentState> {
  return apiFetch<DeploymentState>(`/deploy/status/${deploymentId}`);
}

/** "3m ago" / "just now" for the last-seen indicator. */
export function lastSeenLabel(iso: string | null): string {
  if (!iso) return 'never seen';
  const then = new Date(/Z$|[+-]\d\d:?\d\d$/.test(iso) ? iso : `${iso}Z`).getTime();
  const secs = Math.max(0, Math.floor((Date.now() - then) / 1000));
  if (secs < 60) return 'online now';
  if (secs < 3600) return `${Math.floor(secs / 60)}m ago`;
  if (secs < 86400) return `${Math.floor(secs / 3600)}h ago`;
  return `${Math.floor(secs / 86400)}d ago`;
}

/** A server is considered live if seen within ~90s (3× the default poll). */
export function isOnline(iso: string | null): boolean {
  if (!iso) return false;
  const then = new Date(/Z$|[+-]\d\d:?\d\d$/.test(iso) ? iso : `${iso}Z`).getTime();
  return Date.now() - then < 90_000;
}
