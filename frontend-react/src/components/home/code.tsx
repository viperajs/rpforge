import hljs from 'highlight.js/lib/core';
import lua from 'highlight.js/lib/languages/lua';

if (!hljs.getLanguage('lua')) hljs.registerLanguage('lua', lua);

const escapeHtml = (s: string) => s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');

/** One line of code as HTML: Lua highlighted (highlight.js escapes it), any
 * other language escaped and left plain. Line by line, so a numbered view
 * never has a span cut across two rows. */
export function lineHtml(line: string, language: string): string {
  if (language !== 'lua') return escapeHtml(line);
  return hljs.highlight(line, { language: 'lua', ignoreIllegals: true }).value;
}

/** The indentation every non-empty line shares: an excerpt cut from deep
 * inside a function is shown from its own left edge, not eight spaces in. */
export function sharedIndent(lines: readonly string[]): number {
  const widths = lines.filter((l) => l.trim() !== '').map((l) => l.length - l.trimStart().length);
  return widths.length ? Math.min(...widths) : 0;
}

/** Numbered code rows. Highlighted at render, not in an effect, so the
 * prerendered page (prerender.ts) already carries the code and its colours.
 * `marks` are line numbers to set apart with `markClass`; `dedent` drops the
 * indentation the lines share (the numbers stay the file's own). */
export function CodeLines({ lines, language, from = 1, marks, markClass = '', dedent = false }: {
  lines: readonly string[];
  language: string;
  from?: number;
  marks?: readonly number[];
  markClass?: string;
  dedent?: boolean;
}) {
  const cut = dedent ? sharedIndent(lines) : 0;
  return (
    <code>
      {lines.map((full, i) => {
        const line = cut ? full.slice(Math.min(cut, full.length - full.trimStart().length)) : full;
        const n = from + i;
        return (
          <span key={n} className={`code-line ${marks?.includes(n) ? markClass : ''}`}>
            <i>{n}</i>
            <span dangerouslySetInnerHTML={{ __html: lineHtml(line, language) || ' ' }} />
          </span>
        );
      })}
    </code>
  );
}
