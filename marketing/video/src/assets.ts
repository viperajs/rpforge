// Optional assets. A file that is not in assets/ is simply left out: the short
// renders silent without the voice-over and shows a labelled placeholder
// without the screen recording.
import {getStaticFiles} from '@remotion/studio';
import {staticFile} from 'remotion';

export const optionalAsset = (path: string): string | null => {
  const found = getStaticFiles().some((file) => file.name === path);
  return found ? staticFile(path) : null;
};
