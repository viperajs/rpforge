/** Screenshot → script (2026-10-08): what a screenshot may be before it is
 * uploaded. The server checks again (backend image_upload.py) and is what
 * really decides; this saves an upload that would be refused. Pure. */

/** A GIF is accepted too: the server keeps its first frame (all Claude reads), as a PNG. */
export const IMAGE_TYPES = ['image/png', 'image/jpeg', 'image/webp', 'image/gif'] as const;
export const IMAGE_ACCEPT = '.png,.jpg,.jpeg,.webp,.gif,image/png,image/jpeg,image/webp,image/gif';
export const MAX_IMAGE_BYTES = 5 * 1024 * 1024;
export const MAX_IMAGES = 2;
/** What the UI does has to be said in words: the screenshot only shows its look. */
export const SCREENSHOT_TEXT_MIN_CHARS = 10;

export type ImageType = (typeof IMAGE_TYPES)[number];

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

/** Why `file` can't be attached as the next screenshot, or null when it can. */
export function screenshotProblem(file: { size: number; type: string; name: string }, alreadyAttached: number,
  head?: Uint8Array): string | null {
  if (alreadyAttached >= MAX_IMAGES) return `You can attach up to ${MAX_IMAGES} screenshots to one message.`;
  const byName = /\.(png|jpe?g|webp|gif)$/i.test(file.name);
  const byType = (IMAGE_TYPES as readonly string[]).includes(file.type);
  if (head ? !sniffImageType(head) : !(byName || byType)) return 'Screenshots can be PNG, JPEG, WebP or GIF images.';
  if (file.size > MAX_IMAGE_BYTES) {
    return `That image is ${(file.size / 1024 / 1024).toFixed(1)} MB — a screenshot can be up to 5 MB.`;
  }
  if (file.size === 0) return 'That file is empty.';
  return null;
}
