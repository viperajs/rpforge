// The one-time notice before code leaves the machine. Pure.

/** The name the notice gives the server: "rpforge.co" for RPForge's own
 * hosts, else the host the setting points at. */
export function displayHost(apiUrl: string): string {
  let host: string;
  try {
    host = new URL(apiUrl).host.toLowerCase();
  } catch {
    return apiUrl;
  }
  const name = host.replace(/:\d+$/, '');
  if (name === 'rpforge.co' || name.endsWith('.rpforge.co') || name === 'rpforge.onrender.com') return 'rpforge.co';
  return host;
}

/** A server on this machine: nothing leaves it, so there is nothing to tell. */
export function isLoopback(apiUrl: string): boolean {
  let name: string;
  try {
    name = new URL(apiUrl).hostname.toLowerCase();
  } catch {
    return false;
  }
  return name === 'localhost' || name.endsWith('.localhost') || name === '[::1]' || /^127(\.\d{1,3}){3}$/.test(name);
}

export function noticeText(apiUrl: string): string {
  return `Code files of this resource are sent to ${displayHost(apiUrl)} for a static check. Nothing is executed or stored.`;
}

/** Whether the notice still has to be shown: once per server name, never
 * for this machine. */
export function noticeNeeded(apiUrl: string, acknowledged: readonly string[]): boolean {
  if (isLoopback(apiUrl)) return false;
  return !acknowledged.includes(displayHost(apiUrl));
}
