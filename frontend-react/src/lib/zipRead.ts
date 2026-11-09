import type JSZip from 'jszip';

/** Reading a zip entry with a ceiling on what it may unpack to.
 *
 * `entry.async(...)` inflates the whole entry before anyone can look at its
 * size, and a few kilobytes of zip can declare gigabytes of zeros: picking
 * such a file froze the tab and then killed it. `readEntry` unpacks in
 * JSZip's own 16 KB steps and stops at the first step past `maxBytes`, so a
 * bomb costs at most the cap. Pure apart from JSZip. */

export class EntryTooLarge extends Error {
  entryName: string;

  limit: number;

  constructor(entryName: string, limit: number) {
    super(`${entryName} unpacks to more than ${limit} bytes`);
    this.name = 'EntryTooLarge';
    this.entryName = entryName;
    this.limit = limit;
  }
}

/** JSZip's streaming reader of one entry. Public API since 3.0, missing from
 * the package's own type declarations. */
interface EntryStream {
  on(event: 'data', callback: (chunk: Uint8Array) => void): EntryStream;
  on(event: 'error', callback: (error: Error) => void): EntryStream;
  on(event: 'end', callback: () => void): EntryStream;
  pause(): EntryStream;
  resume(): EntryStream;
}

export function readEntry(entry: JSZip.JSZipObject, maxBytes: number): Promise<Uint8Array> {
  return new Promise((resolve, reject) => {
    const chunks: Uint8Array[] = [];
    let size = 0;
    let settled = false;
    const stream = (entry as unknown as { internalStream(type: 'uint8array'): EntryStream }).internalStream('uint8array');
    stream
      .on('data', (chunk) => {
        if (settled) return;
        size += chunk.length;
        if (size > maxBytes) {
          settled = true;
          stream.pause();
          chunks.length = 0;
          reject(new EntryTooLarge(entry.name, maxBytes));
          return;
        }
        chunks.push(chunk);
      })
      .on('error', (e) => {
        if (settled) return;
        settled = true;
        reject(e);
      })
      .on('end', () => {
        if (settled) return;
        settled = true;
        const out = new Uint8Array(size);
        let at = 0;
        for (const chunk of chunks) { out.set(chunk, at); at += chunk.length; }
        resolve(out);
      })
      .resume();
  });
}
