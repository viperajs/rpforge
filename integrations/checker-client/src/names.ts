// Names the checker API refuses. One path with such a name and the API
// refuses the whole check ("… is not a file path inside the resource
// folder"), so the client leaves the file out and says so.

const CONTROL = /[\u0000-\u001f\u007f]/;

/** Why the API takes no path with this file or folder name in it, or null. */
export function refusedName(name: string): string | null {
  if (CONTROL.test(name)) return "a control character in its name";
  if (name.includes("===")) return '"===" in its name';
  if (name.includes(":")) return '":" in its name';
  if (name.includes("\\")) return '"\\" in its name';
  return null;
}

/** Whether a resource folder's name can go in front of its paths: one plain path segment. */
export function sendableFolderName(name: string): boolean {
  if (name === "" || name === "." || name === ".." || name !== name.trim()) return false;
  return !name.includes("/") && refusedName(name) === null;
}
