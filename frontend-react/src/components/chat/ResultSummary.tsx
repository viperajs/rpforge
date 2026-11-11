import Icon from '../Icon';
import { fwClass } from '../../lib/format';
import { checksLine, resultFacts } from '../../lib/chatPanel';
import type { ChatMessage } from '../../lib/chat';

/** A result in the thread while the panel beside it shows the resource
 * (lib/chatPanel.ts): what it is, how many files, what the checks said, its
 * ID. Pressing it brings that result into the panel. */
export default function ResultSummary({ m, title, selected, onPick }: {
  m: ChatMessage;
  title: string;
  selected: boolean;
  onPick: () => void;
}) {
  const checks = checksLine(m);
  const icon = m.kind === 'fix' ? 'wrench' : m.kind === 'convert' ? 'convert' : 'files';
  return (
    <button type="button" className={`result-summary ${selected ? 'is-selected' : ''}`} aria-pressed={selected} onClick={onPick}>
      <span className="icon-tile"><Icon name={icon} /></span>
      <span className="min-w-0 flex-1">
        <span className="result-summary-title">
          {m.kind === 'fix' && <span className="badge badge-green">Fixed</span>}
          <strong>{title || 'Your resource'}</strong>
          {m.framework && <span className={`fw-badge ${fwClass(m.framework)} flex-shrink-0`}>{m.framework}</span>}
        </span>
        <span className="result-summary-meta">
          <span>{resultFacts(m)}</span>
          {checks.tone !== 'none' && (
            <span data-tone={checks.tone}>
              <Icon name={checks.tone === 'high' ? 'warning' : 'shield'} /> {checks.text}
            </span>
          )}
          {m.generation_id !== null && <span className="mono">ID #{m.generation_id}</span>}
        </span>
      </span>
      <span className="result-summary-go">
        {selected ? 'Shown' : 'Open'} <Icon name="arrowRight" />
      </span>
    </button>
  );
}
