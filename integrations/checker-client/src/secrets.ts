// Files that are never sent: server.cfg, .env files, key and certificate
// files, and any file that names the server's license key or RCON password
// other than to read it, or that holds a license key.
// Judged by name first; the content test runs on every file that would be sent.

// The test is "is this mention a read", never "does this line set it". The
// first version listed the ways to set a convar and sent everything else, so
// ExecuteCommand('sv_licenseKey "…"'), ('sv_licenseKey %s'):format(key),
// ['sv_licenseKey'] = '…' and a JSON ["+set", "sv_licenseKey", "…"] all left
// the machine. A way to set one that nobody thought of is now kept back too;
// the price is a file that only talks about a convar in a comment.

/** Either convar, in any case, anywhere in the text. */
const MENTION = /sv_licenseKey|rcon_password/gi;
/** What stands right before a mention that is a read: GetConvar(' — the name is its first argument. */
const READ_BEFORE = /\bGetConvar(?:Int|Bool|Float)?\s*\(\s*(['"`])$/;
/** How far back a mention is looked at. Bounded, so the scan stays linear in the text. */
const READ_WINDOW = 48;
/** A Cfx.re license key written out: cfxk_ and at least one more character of it. */
const LICENSE_KEY = /\bcfxk_[0-9A-Za-z]/;

export const NAMES_SECRET = "names sv_licenseKey or rcon_password";
export const HOLDS_KEY = "holds a cfxk_ license key";

function baseName(path: string): string {
  const parts = path.split(/[\\/]/);
  return (parts[parts.length - 1] ?? "").toLowerCase();
}

/** Why a file with this name is never sent, or null. */
export function secretByName(path: string): string | null {
  const name = baseName(path);
  if (name === "server.cfg") return "server config";
  if (name === ".env" || name.startsWith(".env.")) return "environment file";
  if (name.endsWith(".key")) return "private key file";
  if (name.endsWith(".pem")) return "key or certificate file";
  return null;
}

/**
 * Why this text is never sent, or null: it holds a cfxk_ license key, or it
 * names sv_licenseKey or rcon_password anywhere but as the convar a
 * GetConvar call reads. One pass over the text, a bounded look back per
 * mention.
 */
export function serverSecret(content: string): string | null {
  if (LICENSE_KEY.test(content)) return HOLDS_KEY;
  for (const mention of content.matchAll(MENTION)) {
    const start = mention.index ?? 0;
    const read = READ_BEFORE.exec(content.slice(Math.max(0, start - READ_WINDOW), start));
    // GetConvar('sv_licenseKey', …): the opening quote, the name, the same quote.
    if (!read || content[start + mention[0].length] !== read[1]) return NAMES_SECRET;
  }
  return null;
}

/**
 * Why this file must not be sent, or null when it may be.
 * Pass the content to test it too; without it only the name is judged.
 */
export function secretReason(path: string, content?: string): string | null {
  const byName = secretByName(path);
  if (byName) return byName;
  return content === undefined ? null : serverSecret(content);
}
