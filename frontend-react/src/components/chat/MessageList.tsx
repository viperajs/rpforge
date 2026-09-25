import { useEffect, useRef } from 'react';
import Icon from '../Icon';
import FilesCard from './FilesCard';
import { useT } from '../../lib/i18n';
import type { ChatMessage, StreamState } from '../../lib/chat';

interface Props {
  messages: ChatMessage[];
  stream: StreamState | null;
  buildLabel: string;
  canBuild: boolean;
  onBuild: () => void;
  resourceTitle: string;
}

/** The thread: user bubbles on the right, assistant replies as plain text on
 * the left, the Build button under the latest plan, and a live row while a
 * stream is open. */
export default function MessageList({ messages, stream, buildLabel, canBuild, onBuild, resourceTitle }: Props) {
  const endRef = useRef<HTMLDivElement>(null);
  const latestPlanId = [...messages].reverse().find((m) => m.kind === 'plan')?.id ?? null;

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' });
  }, [messages.length, stream?.text.length, stream?.files.length]);

  return (
    <div className="chat-messages">
      {messages.map((m) => (
        <MessageRow
          key={m.id}
          m={m}
          showBuild={m.id === latestPlanId}
          buildLabel={buildLabel}
          canBuild={canBuild}
          onBuild={onBuild}
          resourceTitle={resourceTitle}
        />
      ))}
      {stream && <StreamingRow stream={stream} />}
      <div ref={endRef} />
    </div>
  );
}

function MessageRow({ m, showBuild, buildLabel, canBuild, onBuild, resourceTitle }: {
  m: ChatMessage;
  showBuild: boolean;
  buildLabel: string;
  canBuild: boolean;
  onBuild: () => void;
  resourceTitle: string;
}) {
  if (m.role === 'user') {
    return (
      <div className="chat-row chat-row-user">
        <div className="chat-bubble-user">{m.content}</div>
      </div>
    );
  }
  if (m.kind === 'error') {
    return (
      <div className="chat-row">
        <div className="chat-error" role="alert"><Icon name="warning" /> <span>{m.content}</span></div>
      </div>
    );
  }
  if (m.kind === 'plan') {
    return (
      <div className="chat-row">
        <div className="chat-assistant">
          <div className="chat-plan">{m.content}</div>
          {showBuild && (
            <button type="button" className="btn-primary text-sm mt-4" disabled={!canBuild} onClick={onBuild}>
              <Icon name="sparkles" /> {buildLabel}
            </button>
          )}
        </div>
      </div>
    );
  }
  return (
    <div className="chat-row">
      <div className="chat-assistant">
        <FilesCard files={m.files || []} title={resourceTitle || m.title || ''} generationId={m.generation_id} />
      </div>
    </div>
  );
}

function tail(text: string, lines = 12): string {
  return text.split('\n').slice(-lines).join('\n');
}

function StreamingRow({ stream }: { stream: StreamState }) {
  const t = useT();
  const label = stream.kind === 'plan' ? t('chat.planning')
    : stream.kind === 'build' ? t('chat.building') : t('chat.converting');
  return (
    <div className="chat-row" aria-live="polite">
      <div className="chat-assistant">
        <div className="chat-status"><span className="chat-dot" /> {label}</div>
        {stream.kind === 'plan' ? (
          stream.text && <div className="chat-plan">{stream.text}</div>
        ) : (
          <>
            {stream.files.length > 0 && (
              <ul className="chat-file-progress">
                {stream.files.map((f) => <li key={f}><Icon name="code" /> {t('chat.writingFile')} {f}</li>)}
              </ul>
            )}
            {stream.text && <pre className="chat-live-tail">{tail(stream.text)}</pre>}
            <p className="text-xs text-gray-500 mt-2">{t('chat.stayOnPage')}</p>
          </>
        )}
      </div>
    </div>
  );
}
