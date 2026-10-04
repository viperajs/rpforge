import { memo, useEffect, useRef } from 'react';
import Icon from '../Icon';
import FilesCard from './FilesCard';
import { useT } from '../../lib/i18n';
import type { ChatMessage, StreamState } from '../../lib/chat';

interface Props {
  messages: ChatMessage[];
  stream: StreamState | null;
  framework: string;
  onFramework: (f: string) => void;
  buildLabel: string;
  hasBuild: boolean;
  canBuild: boolean;
  /** Set when the balance can't cover the build — shown next to the button.
   * `trialOnly`: trial credits exist but this tier can't take them.
   * `switchTo`: the tier the balance (trial included) does cover, offered as
   * a one-click switch instead of a dead end. */
  shortBy: { required: number; balance: number; trialOnly: boolean;
    switchTo: { tier: string; label: string } | null } | null;
  onTier: (tier: string) => void;
  onBuild: (fresh: boolean) => void;
  resourceTitle: string;
}

/** The thread: user bubbles on the right, assistant replies as plain text on
 * the left, the Build button under the latest plan, and a live row while a
 * stream is open. */
export default function MessageList({ messages, stream, resourceTitle, ...build }: Props) {
  const endRef = useRef<HTMLDivElement>(null);
  const latestPlanId = [...messages].reverse().find((m) => m.kind === 'plan')?.id ?? null;

  useEffect(() => {
    // Smooth-scrolling on every streamed frame queues animations on top of
    // each other; jump while streaming, glide for new messages.
    endRef.current?.scrollIntoView({ behavior: stream ? 'auto' : 'smooth', block: 'end' });
  }, [messages.length, stream?.text.length, stream?.files.length]);

  return (
    <div className="chat-messages">
      {messages.map((m) => (
        <MessageRow
          key={m.id}
          m={m}
          build={m.id === latestPlanId ? build : null}
          resourceTitle={resourceTitle}
        />
      ))}
      {stream && <StreamingRow stream={stream} />}
      <div ref={endRef} />
    </div>
  );
}

type BuildProps = Omit<Props, 'messages' | 'stream' | 'resourceTitle'>;

// Memoized: while a stream is open the list re-renders every frame, and
// without this every FilesCard in the thread re-rendered with it.
const MessageRow = memo(function MessageRow({ m, build, resourceTitle }: {
  m: ChatMessage;
  build: BuildProps | null;
  resourceTitle: string;
}) {
  const t = useT();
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
  if (m.kind === 'pending') {
    return (
      <div className="chat-row" aria-live="polite">
        <div className="chat-assistant">
          <div className="chat-status"><span className="chat-dot" /> {t('chat.stillRunning')}</div>
        </div>
      </div>
    );
  }
  if (m.kind === 'plan') {
    return (
      <div className="chat-row">
        <div className="chat-assistant">
          <div className="chat-plan">{m.content}</div>
          {build && <BuildControls plan={m} {...build} />}
        </div>
      </div>
    );
  }
  return (
    <div className="chat-row">
      <div className="chat-assistant">
        <FilesCard
          files={m.files || []}
          title={resourceTitle || m.title || ''}
          generationId={m.generation_id}
          framework={m.framework}
          resourceName={m.resource_name}
          verification={m.verification}
          feedback={m.feedback}
        />
      </div>
    </div>
  );
});

function BuildControls({ plan, framework, onFramework, buildLabel, hasBuild, canBuild, shortBy, onBuild, onTier }:
  BuildProps & { plan: ChatMessage }) {
  const t = useT();
  // Building a plan in another framework than the one its text is written for
  // is refused by the server; say so before the click instead.
  const planFw = plan.framework && plan.framework !== framework ? plan.framework : null;
  return (
    <div className="mt-4">
      {planFw && (
        <p className="chat-warning" role="alert">
          ⚠ {t('chat.planFramework').replace(/\{fw\}/g, planFw)}{' '}
          <button type="button" className="chat-icon-btn" onClick={() => onFramework(planFw)}>
            {t('chat.useFramework').replace('{fw}', planFw)}
          </button>
        </p>
      )}
      <div className="flex flex-wrap items-center gap-2 mt-2">
        <button type="button" className="btn-primary text-sm" disabled={!canBuild || !!planFw} onClick={() => onBuild(false)}>
          <Icon name="sparkles" /> {buildLabel}
        </button>
        {hasBuild && (
          <button type="button" className="chat-icon-btn" disabled={!canBuild || !!planFw} onClick={() => onBuild(true)}>
            {t('chat.buildFresh')}
          </button>
        )}
      </div>
      {shortBy && (
        <p className="text-xs text-gray-500 mt-2">
          {shortBy.trialOnly && <span className="text-sky-400">{t('credits.trialStandardOnly')} </span>}
          {t('chat.needsCredits').replace('{required}', String(shortBy.required)).replace('{balance}', String(shortBy.balance))}
          {shortBy.switchTo && (
            <>
              {' '}
              <button type="button" className="chat-icon-btn" onClick={() => onTier(shortBy.switchTo!.tier)}>
                {t('chat.useTier').replace('{tier}', shortBy.switchTo.label)}
              </button>
            </>
          )}
        </p>
      )}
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
                {stream.files.map((f, i) => <li key={`${f}-${i}`}><Icon name="code" /> {t('chat.writingFile')} {f}</li>)}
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
