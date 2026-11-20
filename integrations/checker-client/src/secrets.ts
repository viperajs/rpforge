// Files that are never sent: server.cfg, .env files, key and certificate
// files, and any file that sets the server's license key or RCON password.
// Judged by name first; the content test runs on every file that would be sent.

const SETTING = String.raw`(?:sv_licenseKey|rcon_password)`;
const QUOTE = "['\"`]";

// Each pattern is linear in the text: no nested repetition, and the one
// multiline pattern starts with [ \t]*, never \s* (which would run across
// blank lines from every line start).
const SETS_SECRET: readonly RegExp[] = [
  // server.cfg style: `sv_licenseKey "…"`, `set rcon_password …`
  new RegExp(String.raw`^[ \t]*(?:set[ars]?[ \t]+)?${SETTING}[ \t]+\S`, "im"),
  // the same line inside a string: ExecuteCommand('set rcon_password …')
  new RegExp(String.raw`\bset[ars]?\s+${SETTING}\s+\S`, "i"),
  // SetConvar('sv_licenseKey', …)
  new RegExp(String.raw`\bSetConvar(?:Replicated|ServerInfo)?\s*\(\s*${QUOTE}${SETTING}${QUOTE}\s*,`, "i"),
  // an assignment or an object key: sv_licenseKey = "…", "rcon_password": "…"
  // (a comparison, `== x`, is not one)
  new RegExp(String.raw`\b${SETTING}${QUOTE}?\s*[:=](?!=)\s*\S`, "i"),
];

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

/** True when the text sets sv_licenseKey or rcon_password. Reading them (GetConvar) does not count. */
export function setsServerSecret(content: string): boolean {
  return SETS_SECRET.some((pattern) => pattern.test(content));
}

/**
 * Why this file must not be sent, or null when it may be.
 * Pass the content to test it too; without it only the name is judged.
 */
export function secretReason(path: string, content?: string): string | null {
  const byName = secretByName(path);
  if (byName) return byName;
  if (content !== undefined && setsServerSecret(content)) return "sets sv_licenseKey or rcon_password";
  return null;
}
