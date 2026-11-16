import {
  describeShot, formatBytes, ScreenshotError, shotCaption, shrinkPlan, shrunkProblem, MAX_IMAGE_BYTES, type ImageType,
} from './images';

/** Screenshot → script: a picked picture made ready to upload, in the
 * browser. A 4000×3000 PNG of a 4K screen is over the server's 5 MB, and the
 * server would bring it down to 1568 px anyway, so the browser does that
 * first (lib/images.ts decides how; this does the canvas work). */

export interface ReadyScreenshot {
  /** What is uploaded: the shrunk copy, or the picked file itself. */
  file: File;
  width: number;
  height: number;
  /** "1568×1176 · 1.2 MB — shrunk from 4000×3000, 7.1 MB" */
  info: string;
  /** What the thumbnail shows: ["1.2 MB", "from 7.1 MB"] */
  caption: string[];
}

interface Decoded { image: CanvasImageSource; width: number; height: number; close: () => void }

/** The picture, upright (EXIF orientation applied), and for a GIF its first frame. */
async function decode(file: Blob): Promise<Decoded> {
  if (typeof createImageBitmap === 'function') {
    try {
      const bitmap = await createImageBitmap(file, { imageOrientation: 'from-image' });
      return { image: bitmap, width: bitmap.width, height: bitmap.height, close: () => bitmap.close() };
    } catch { /* a browser without the option, or this format: try an <img> */ }
  }
  const url = URL.createObjectURL(file);
  const img = new Image();
  img.src = url;
  try {
    await img.decode();
  } catch (e) {
    URL.revokeObjectURL(url);
    throw e;
  }
  return { image: img, width: img.naturalWidth, height: img.naturalHeight, close: () => URL.revokeObjectURL(url) };
}

const CANT_SHRINK = "Couldn't shrink that image in this browser. Crop it to the UI and try again.";
const EXTENSIONS: Record<string, string> = { 'image/png': 'png', 'image/webp': 'webp', 'image/jpeg': 'jpg' };

/** `file` (already sniffed as `type`) as it should be uploaded, within `cap`
 * (the one in force: GET /limits screenshot_bytes). Throws ScreenshotError
 * with a message for the user. */
export async function readyScreenshot(file: File, type: ImageType, cap: number = MAX_IMAGE_BYTES):
  Promise<ReadyScreenshot> {
  let decoded: Decoded;
  try {
    decoded = await decode(file);
  } catch {
    // The server reads more than some browsers do; within its limit it decides.
    if (file.size <= cap) {
      return { file, width: 0, height: 0, info: formatBytes(file.size), caption: [formatBytes(file.size)] };
    }
    throw new ScreenshotError("Couldn't read that image to shrink it. Save it as PNG or JPEG and try again.");
  }
  try {
    const source = { width: decoded.width, height: decoded.height, bytes: file.size };
    const plan = shrinkPlan({ type, width: decoded.width, height: decoded.height, size: file.size }, cap);
    if (!plan) {
      return { file, width: source.width, height: source.height, info: describeShot(source), caption: shotCaption(source) };
    }
    const canvas = document.createElement('canvas');
    canvas.width = plan.width;
    canvas.height = plan.height;
    const ctx = canvas.getContext('2d');
    if (!ctx) throw new ScreenshotError(CANT_SHRINK);
    ctx.imageSmoothingEnabled = true;
    ctx.imageSmoothingQuality = 'high';
    ctx.drawImage(decoded.image, 0, 0, plan.width, plan.height);
    decoded.close();            // the full-size picture isn't needed while encoding
    let smallest: number | null = null;
    for (const encoding of plan.encodings) {
      const blob = await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, encoding.type, encoding.quality));
      // A browser that can't write a type hands back a PNG instead: next one.
      if (!blob || blob.type !== encoding.type) continue;
      smallest = Math.min(smallest ?? blob.size, blob.size);
      if (shrunkProblem(blob.size, cap)) continue;
      const name = `${file.name.replace(/\.[^.]*$/, '') || 'screenshot'}.${EXTENSIONS[encoding.type]}`;
      const sent = { width: plan.width, height: plan.height, bytes: blob.size };
      return {
        file: new File([blob], name, { type: encoding.type }),
        width: plan.width,
        height: plan.height,
        info: describeShot(sent, source, type === 'image/gif'),
        caption: shotCaption(sent, source, type === 'image/gif'),
      };
    }
    throw new ScreenshotError((smallest !== null && shrunkProblem(smallest, cap)) || CANT_SHRINK);
  } finally {
    decoded.close();
  }
}
