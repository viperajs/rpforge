import {fitText} from '@remotion/layout-utils';

export type Segment = {text: string; accent: boolean};

/** "Still *by hand?*" → [{"Still ", false}, {"by hand?", true}] */
export const parseAccents = (line: string): Segment[] =>
  line
    .split('*')
    .map((text, i) => ({text, accent: i % 2 === 1}))
    .filter((s) => s.text.length > 0);

/** The text without accent markers. */
export const plain = (s: string) => s.replace(/\*/g, '');

export const lines = (s: string) => s.split('\n');

/**
 * The largest font size (≤ maxSize) at which every line fits `width`.
 * Letter spacing must be in em so the measurement scales linearly.
 */
export const fitLines = ({
  text,
  width,
  maxSize,
  fontFamily,
  fontWeight,
  letterSpacing,
}: {
  text: string;
  width: number;
  maxSize: number;
  fontFamily: string;
  fontWeight: number;
  letterSpacing?: string;
}) => {
  let size = maxSize;
  for (const line of lines(text)) {
    const t = plain(line);
    if (!t.trim()) continue;
    const {fontSize} = fitText({
      text: t,
      withinWidth: width,
      fontFamily,
      fontWeight,
      letterSpacing,
    });
    size = Math.min(size, fontSize);
  }
  // A hair under the exact fit, so subpixel differences never wrap a line.
  return Math.floor(size * 0.985);
};

export const creditsText = (n: number) => `${n} ${n === 1 ? 'credit' : 'credits'}`;

export const euros = (amount: number, symbol: string) => `${symbol}${amount.toFixed(2)}`;
