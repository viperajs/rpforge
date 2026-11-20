import { useEffect, useRef, useState } from 'react';
import Icon from './Icon';
import { copyToClipboard } from '../lib/format';

/** A command or snippet with a Copy button. The text is in the markup as
 * written (the prerendered HTML carries it), selectable when copying fails. */
export default function CopyBox({ label, text }: { label: string; text: string }) {
  const [state, setState] = useState<'idle' | 'copied' | 'failed'>('idle');
  const timer = useRef<number | undefined>(undefined);

  useEffect(() => () => window.clearTimeout(timer.current), []);

  async function copy() {
    let next: 'copied' | 'failed' = 'copied';
    try {
      await copyToClipboard(text);
    } catch {
      next = 'failed';
    }
    setState(next);
    window.clearTimeout(timer.current);
    timer.current = window.setTimeout(() => setState('idle'), 2000);
  }

  return (
    <div className="result">
      <div className="flex items-center justify-between gap-3 border-b border-line py-1.5 pl-4 pr-2">
        <span className="mono truncate text-xs text-subtle">{label}</span>
        <button type="button" className="btn-ghost btn-sm shrink-0" onClick={copy} aria-label={`Copy: ${label}`}>
          <Icon name={state === 'copied' ? 'check' : 'clipboard'} />
          <span aria-live="polite">{state === 'copied' ? 'Copied' : state === 'failed' ? 'Select and copy' : 'Copy'}</span>
        </button>
      </div>
      <pre className="hljs-pre select-all" style={{ background: 'var(--code-bg)' }}><code>{text}</code></pre>
    </div>
  );
}
