/** Screenshot → script (2026-10-08): what a screenshot may be before it is
 * uploaded. The server checks again (backend image_upload.py) and is what
 * really decides; this saves an upload that would be refused. Pure — the
 * canvas work that follows these decisions is lib/imageShrink.ts. */

/** A GIF is accepted too: the server keeps its first frame (all Claude reads), as a PNG. */
export const IMAGE_TYPES = ['image/png', 'image/jpeg', 'image/webp', 'image/gif'] as const;
export const IMAGE_ACCEPT = '.png,.jpg,.jpeg,.webp,.gif,image/png,image/jpeg,image/webp,image/gif';
/** What may be uploaded: the server's limit (image_upload.MAX_UPLOAD_BYTES). */
export const MAX_IMAGE_BYTES = 5 * 1024 * 1024;
/** What may be picked: a bigger picture is shrunk in the browser first. */
export const MAX_SOURCE_BYTES = 20 * 1024 * 1024;
/** The long side the server brings a screenshot down to (image_upload.MAX_LONG_SIDE). */
export const MAX_LONG_SIDE = 1568;
export const MAX_IMAGES = 2;
/** What the UI does has to be said in words: the screenshot only shows its look. */
export const SCREENSHOT_TEXT_MIN_CHARS = 10;
export const TOO_MANY_SCREENSHOTS = `You can attach up to ${MAX_IMAGES} screenshots to one message.`;

export type ImageType = (typeof IMAGE_TYPES)[number];

/** A refusal whose message the user can be shown (and that is logged as is). */
export class ScreenshotError extends Error {}

/** The type from the first bytes (PNG, JPEG, WebP, GIF), or null. */
export function sniffImageType(bytes: Uint8Array): ImageType | null {
  if (bytes.length >= 8 && bytes[0] === 0x89 && bytes[1] === 0x50 && bytes[2] === 0x4e && bytes[3] === 0x47) {
    return 'image/png';
  }
  if (bytes.length >= 3 && bytes[0] === 0xff && bytes[1] === 0xd8 && bytes[2] === 0xff) return 'image/jpeg';
  if (bytes.length >= 12 && String.fromCharCode(...bytes.subarray(0, 4)) === 'RIFF'
    && String.fromCharCode(...bytes.subarray(8, 12)) === 'WEBP') {
    return 'image/webp';
  }
  const gif = bytes.length >= 6 ? String.fromCharCode(...bytes.subarray(0, 6)) : '';
  if (gif === 'GIF87a' || gif === 'GIF89a') return 'image/gif';
  return null;
}

const mb = (bytes: number) => (bytes / 1024 / 1024).toFixed(1);

/** How many of `incoming` screenshots fit next to the `attached` ones. The
 * composer counts the ones still being read or shrunk as attached, so two
 * pastes in a row can't both see a free slot. */
export function screenshotSlots(attached: number, incoming: number): number {
  return Math.max(0, Math.min(incoming, MAX_IMAGES - attached));
}

/** Why `file` can't be a screenshot, or null when it can (before shrinking). */
export function screenshotProblem(file: { size: number; type: string; name: string }, head?: Uint8Array): string | null {
  const byName = /\.(png|jpe?g|webp|gif)$/i.test(file.name);
  const byType = (IMAGE_TYPES as readonly string[]).includes(file.type);
  if (head ? !sniffImageType(head) : !(byName || byType)) return 'Screenshots can be PNG, JPEG, WebP or GIF images.';
  return sizeProblem(file.size);
}

function sizeProblem(size: number): string | null {
  if (size > MAX_SOURCE_BYTES) {
    return `That image is ${mb(size)} MB — a screenshot can be up to ${MAX_SOURCE_BYTES / 1024 / 1024} MB.`;
  }
  if (size === 0) return 'That file is empty.';
  return null;
}

/** Picked, pasted or dropped files: the ones that take the slots left next to
 * `attached`, and the messages for the rest (each once). A file its name, type
 * or size already rules out takes no slot — notes.txt dropped with two PNGs
 * left one attached and "up to 2" — and one that says nothing about its type
 * (no extension, no type) is left to its bytes, read when it is attached. */
export function screenshotsToAttach<F extends { size: number; type: string; name: string }>(
  files: F[], attached: number,
): { take: F[]; problems: string[] } {
  const problems = new Set<string>();
  const fit = files.filter((file) => {
    const unsaid = !file.type && !/\.[^./\\]+$/.test(file.name);
    const problem = unsaid ? sizeProblem(file.size) : screenshotProblem(file);
    if (problem) problems.add(problem);
    return !problem;
  });
  const take = fit.slice(0, screenshotSlots(attached, fit.length));
  if (take.length < fit.length) problems.add(TOO_MANY_SCREENSHOTS);
  return { take, problems: [...problems] };
}

/** What a paste into the message box hands to screenshotsToAttach: every
 * pasted file, like a drop, so one that is no screenshot gets its message —
 * keeping only image/* files had passed over a file copied in Finder or
 * Explorer without a word. A picture pasted without a name is given one. */
export function pastedFiles(files: File[]): File[] {
  return files.map((f, i) => (f.name || !f.type.startsWith('image/') ? f
    : new File([f], `pasted-${i + 1}.png`, { type: f.type })));
}

/** A cap in MB as a refusal says it: a whole number as it is, else one
 * decimal rounded down, so the cap never reads as more than it is. */
const capMb = (cap: number) => {
  const x = cap / 1024 / 1024;
  return Number.isInteger(x) ? String(x) : (Math.floor(x * 10) / 10).toFixed(1);
};

/** Why the shrunk picture still can't be uploaded, or null. `cap`: the one in
 * force (GET /limits screenshot_bytes), which the env can lower under 5 MB. */
export function shrunkProblem(bytes: number, cap: number = MAX_IMAGE_BYTES): string | null {
  if (bytes <= cap) return null;
  return `That screenshot is still ${mb(bytes)} MB after shrinking it — it can be up to `
    + `${capMb(cap)} MB. Crop it to the UI and try again.`;
}

/** The size inside MAX_LONG_SIDE × MAX_LONG_SIDE with the same aspect ratio —
 * the server's own (image_upload._fit), so it doesn't resample it again. */
export function fitLongSide(width: number, height: number): { width: number; height: number } {
  const scale = Math.min(1, MAX_LONG_SIDE / Math.max(width, height));
  return { width: Math.max(1, Math.round(width * scale)), height: Math.max(1, Math.round(height * scale)) };
}

export interface Encoding { type: 'image/png' | 'image/webp' | 'image/jpeg'; quality?: number }

/** How a picked picture is re-encoded before upload, or null when it is sent
 * as it is (it already fits; the server strips and re-encodes it anyway). A
 * GIF always is: its first frame, as a PNG. The encodings are tried in order
 * and the first within MAX_IMAGE_BYTES wins: a PNG (or GIF) stays a PNG when
 * it fits, then WebP — JPEG where the browser can't write WebP — then both at
 * a lower quality. */
export function shrinkPlan(source: { type: ImageType; width: number; height: number; size: number },
  cap: number = MAX_IMAGE_BYTES): { width: number; height: number; encodings: Encoding[] } | null {
  const size = fitLongSide(source.width, source.height);
  const scaled = size.width !== source.width || size.height !== source.height;
  if (!scaled && source.size <= cap && source.type !== 'image/gif') return null;
  const lossy: Encoding[] = [
    { type: 'image/webp', quality: 0.9 }, { type: 'image/jpeg', quality: 0.9 },
    { type: 'image/webp', quality: 0.75 }, { type: 'image/jpeg', quality: 0.75 },
  ];
  const lossless = source.type === 'image/png' || source.type === 'image/gif';
  return { ...size, encodings: lossless ? [{ type: 'image/png' }, ...lossy] : lossy };
}

/** "822 KB", "7.1 MB". */
export function formatBytes(bytes: number): string {
  return bytes < 1024 * 1024 ? `${Math.max(1, Math.round(bytes / 1024))} KB` : `${mb(bytes)} MB`;
}

interface Pictured { width: number; height: number; bytes: number }

/** What became of the picked picture (`source`) on the way: fewer pixels,
 * fewer bytes, or neither. A GIF's first frame as a PNG can weigh more than
 * the GIF: never "compressed" then. */
function reduced(sent: Pictured, source: Pictured | undefined, firstFrame: boolean): 'shrunk' | 'compressed' | null {
  if (source && (source.width !== sent.width || source.height !== sent.height)) return 'shrunk';
  return source && !firstFrame && source.bytes > sent.bytes ? 'compressed' : null;
}

/** What the composer's thumbnail says about the picture that is uploaded,
 * and what became of the picked one (`source`) on the way: its title and
 * what a screen reader reads. */
export function describeShot(sent: Pictured, source?: Pictured, firstFrame = false): string {
  const notes: string[] = firstFrame ? ["the GIF's first frame"] : [];
  const how = reduced(sent, source, firstFrame);
  if (how === 'shrunk') notes.push(`shrunk from ${source!.width}×${source!.height}, ${formatBytes(source!.bytes)}`);
  if (how === 'compressed') notes.push(`compressed from ${formatBytes(source!.bytes)}`);
  const text = `${sent.width}×${sent.height} · ${formatBytes(sent.bytes)}`;
  return notes.length ? `${text} — ${notes.join(', ')}` : text;
}

/** The lines the thumbnail itself shows, short enough for its 96 px: the
 * size that is uploaded and, when the picture was shrunk or compressed, what
 * it weighed before. describeShot's sentence is only a title, and a phone
 * never shows one. */
export function shotCaption(sent: Pictured, source?: Pictured, firstFrame = false): string[] {
  const size = formatBytes(sent.bytes);
  return reduced(sent, source, firstFrame) ? [size, `from ${formatBytes(source!.bytes)}`] : [size];
}

// The line a screenshot build writes before its first file
// (ai_generator.SCREENSHOT_TURN_NOTE; read with _SCREENSHOT_NAMES_RE).
const NAMES_LINE = /^[ \t>*_`#-]*SCREENSHOT NAMES[*_` \t]*:/i;
const NAMES_LEAD = /^[ \t>*_`#-]*/;

/** `text` (a build streaming in) without its SCREENSHOT NAMES line — the
 * names it read in the screenshots are for the server's check, not for the
 * live view. The last line is still arriving: the start of one is hidden too. */
export function withoutScreenshotNames(text: string): string {
  const lines = text.split('\n');
  const last = lines.length - 1;
  return lines.filter((line, i) => {
    if (NAMES_LINE.test(line)) return false;
    if (i !== last) return true;
    const rest = line.replace(NAMES_LEAD, '').toUpperCase();
    return !(rest && ('SCREENSHOT NAMES'.startsWith(rest) || /^SCREENSHOT NAMES[*_` \t]*$/.test(rest)));
  }).join('\n');
}
