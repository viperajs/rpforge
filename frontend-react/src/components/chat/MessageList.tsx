import { memo, useEffect, useRef, useState } from 'react';
import Icon from '../Icon';
import FilesCard from './FilesCard';
import FixCard from './FixCard';
import ImageThumbs from './ImageThumbs';
import type { ChatMessage, StreamState } from '../../lib/chat';
import { withoutScreenshotNames } from '../../lib/images';
import {
  MAX_PLAN_CHARS, activePlanId, joinPlan, planCardEditing, planEditOverBy, planFrameworkConflict, splitPlan,
} from '../../lib/scriptforge';
import { scrollKey } from '../../lib/turn';

/** What the latest plan's buttons need from the page. */
export interface PlanActions {
  framework: string;
  onUseFramework: (fw: string) => void;
  /** "Generate · 1 credit" — the price is the selected tier's. */
  generateLabel: string;
  canGenerate: boolean;
  /** Editing a plan is free: a balance short of the tier never locks it. */
  canEdit: boolean;
  /** Generate the plan as it is, or as the user edited it. */
  onGenerate: (editedPlan?: string) => void;
  /** The plan as the user is editing it (undefined when unchanged): a change
   * typed below revises it. Must be stable — the card reports through it. */
  onEdit: (editedPlan?: string) => void;
}

interface Props {
  messages: ChatMessage[];
  stream: StreamState | null;
  actions: PlanActions;
  resourceTitle: string;
}

/** The thread: user bubbles on the right; plans, files and errors on the left;
 * a live row while a stream is open. Only the newest plan with nothing built
 * from it yet gets Generate / Edit. */
export default function MessageList({ messages, stream, actions, resourceTitle }: Props) {
  const endRef = useRef<HTMLDivElement>(null);
  const activeId = activePlanId(messages);
  const end = scrollKey(messages, stream);

  useEffect(() => {
    // Smooth-scrolling on every streamed frame queues animations on top of
    // each other; jump while streaming, glide for new messages.
    endRef.current?.scrollIntoView({ behavior: stream ? 'auto' : 'smooth', block: 'end' });
  }, [end]);

  return (
    <div className="chat-messages">
      {messages.map((m, i) => (
        <MessageRow
          key={m.id}
          m={m}
          prev={messages[i - 1]}
          actions={m.id === activeId ? actions : null}
          resourceTitle={resourceTitle}
        />
      ))}
      {stream && <StreamingRow stream={stream} />}
      <div ref={endRef} />
    </div>
  );
}

// Memoized: while a stream is open the list re-renders every frame, and
// without this every FilesCard in the thread re-rendered with it.
const MessageRow = memo(function MessageRow({ m, prev, actions, resourceTitle }: {
  m: ChatMessage;
  prev?: ChatMessage;
  actions: PlanActions | null;
  resourceTitle: string;
}) {
  if (m.role === 'user' && m.kind === 'plan') {
    // The spec a build used. A description or a change already shows as its
    // own bubble; only a plan the user edited by hand is worth showing.
    if (prev?.role !== 'assistant' || prev.kind !== 'plan') return null;
    return (
      <div className="chat-row chat-row-user">
        <details className="chat-bubble-user chat-edited">
          <summary><Icon name="pencil" /> Edited the plan</summary>
          <div className="chat-plan mt-2">{splitPlan(m.content).body}</div>
        </details>
      </div>
    );
  }
  if (m.role === 'user' && m.kind === 'fix_request') return <FixRequestBubble m={m} />;
  if (m.role === 'user') {
    return (
      <div className="chat-row chat-row-user">
        <div className="chat-bubble-user">
          {m.images?.length ? <ImageThumbs images={m.images} /> : null}
          {m.content}
        </div>
      </div>
    );
  }
  if (m.kind === 'error') {
    return (
      <div className="chat-row">
        <div className="notice notice-error" role="alert"><Icon name="warning" /> <span>{m.content}</span></div>
      </div>
    );
  }
  if (m.kind === 'pending') {
    return (
      <div className="chat-row" aria-live="polite">
        <div className="chat-status"><span className="chat-dot" /> Still running — this started earlier and shows up here when it finishes.</div>
      </div>
    );
  }
  if (m.kind === 'plan') return <PlanCard m={m} actions={actions} />;
  if (m.kind === 'fix' && m.fix) {
    return (
      <div className="chat-row">
        <div className="chat-assistant">
          <FixCard
            files={m.files || []}
            title={m.title || resourceTitle || ''}
            generationId={m.generation_id}
            framework={m.framework}
            resourceName={m.resource_name}
            fix={m.fix}
            verification={m.verification}
            feedback={m.feedback}
          />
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

function PlanCard({ m, actions }: { m: ChatMessage; actions: PlanActions | null }) {
  const { head, body, tail } = splitPlan(m.content);
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(body);
  // Built from or superseded: its text again, never an editor with no buttons.
  const editor = planCardEditing(editing, !!actions);
  // Building a plan in another framework than its text is written for is
  // refused by the server; say so before the click instead. An edited plan's
  // own "Framework:" line decides, as on the server.
  const edited = editor && draft.trim() !== body ? joinPlan(draft, tail, head) : undefined;
  const planFw = actions ? planFrameworkConflict(m.framework, actions.framework, edited) : null;
  // An edit goes back whole, and the server takes at most MAX_PLAN_CHARS of it.
  const over = planEditOverBy(edited);
  // The page sends the edit with a change typed below; a card that stops being
  // the active plan, or leaves the page, takes it back.
  const onEdit = actions?.onEdit;
  useEffect(() => {
    if (!onEdit) return;
    onEdit(edited);
    return () => onEdit(undefined);
  }, [onEdit, edited]);

  return (
    <div className="chat-row">
      <div className="chat-plan-card">
        <div className="chat-plan-head">
          <span className="badge badge-amber">Plan</span>
          <span className="text-xs text-subtle">Free · {actions ? 'edit it or generate it' : 'not charged'}</span>
        </div>
        {editor ? (
          <textarea
            className="input-dark text-[0.9rem]"
            rows={12}
            value={draft}
            aria-label="Edit the plan"
            onChange={(e) => setDraft(e.target.value)}
          />
        ) : (
          <div className="chat-plan">{body}</div>
        )}
        {actions && (
          <div className="mt-4">
            {planFw && (
              <p className="notice notice-warn mb-3" role="alert">
                <Icon name="warning" />
                <span>
                  This plan is written for {planFw}.{' '}
                  <button type="button" className="link" onClick={() => actions.onUseFramework(planFw)}>Use {planFw}</button>
                  {' '}or {editor ? 'start it' : 'edit it to start'} with &ldquo;Framework: {actions.framework}&rdquo;.
                </span>
              </p>
            )}
            {over > 0 && (
              <p className="notice notice-warn mb-3" role="alert">
                <Icon name="warning" />
                <span>
                  An edited plan can be at most {MAX_PLAN_CHARS.toLocaleString('en-US')} characters, and this one
                  is {over.toLocaleString('en-US')} over. Shorten it, or Cancel to generate the plan as it was written.
                </span>
              </p>
            )}
            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                className="btn-primary btn-sm"
                disabled={!actions.canGenerate || !!planFw || over > 0 || (editor && draft.trim().length < 3)}
                onClick={() => actions.onGenerate(edited)}
              >
                <Icon name="sparkles" /> {actions.generateLabel}
              </button>
              {editor ? (
                <button type="button" className="btn-ghost btn-sm" onClick={() => { setEditing(false); setDraft(body); }}>Cancel</button>
              ) : (
                <button type="button" className="btn-ghost btn-sm" disabled={!actions.canEdit} onClick={() => setEditing(true)}>
                  <Icon name="pencil" /> Edit
                </button>
              )}
            </div>
            <p className="text-xs text-subtle mt-2">
              {editor ? 'The script is built from this text.' : 'Want something different? Edit it, or type a change below — plans are free.'}
            </p>
          </div>
        )}
      </div>
    </div>
  );
}

/** The user's fix request: what was attached, the console error, the note. */
function FixRequestBubble({ m }: { m: ChatMessage }) {
  const req = m.fix_request;
  return (
    <div className="chat-row chat-row-user">
      <div className="chat-bubble-user chat-fix-request">
        <div className="flex items-center gap-2 font-medium text-ink">
          <Icon name="wrench" /> <span className="truncate">Fix {req?.source || 'my script'}</span>
        </div>
        {req && (
          <div className="text-xs text-subtle mt-0.5">
            {req.framework} · {req.files} code file{req.files === 1 ? '' : 's'}
            {req.other_files ? ` · ${req.other_files} other file${req.other_files === 1 ? '' : 's'} kept` : ''}
          </div>
        )}
        <pre className="chat-error-pre">{req?.error || m.content}</pre>
        {req?.note && <p className="mt-2">{req.note}</p>}
      </div>
    </div>
  );
}

function tail(text: string, lines = 12): string {
  return text.split('\n').slice(-lines).join('\n');
}

function StreamingRow({ stream }: { stream: StreamState }) {
  // A screenshot build's SCREENSHOT NAMES line is for the server's check only.
  const live = stream.kind === 'plan' ? '' : withoutScreenshotNames(tail(stream.text));
  const label = stream.kind === 'plan' ? 'Writing a plan…'
    : stream.kind === 'build' ? 'Generating your script…'
    : stream.kind === 'fix' ? 'Finding the problem and fixing it…' : 'Converting…';
  return (
    <div className="chat-row" aria-live="polite">
      <div className="chat-assistant">
        <div className="chat-status"><span className="chat-dot" /> {label}</div>
        {stream.kind === 'plan' ? (
          stream.text && <div className="chat-plan-card"><div className="chat-plan">{splitPlan(stream.text).body}</div></div>
        ) : (
          <>
            {stream.files.length > 0 && (
              <ul className="chat-file-progress">
                {stream.files.map((f, i) => (
                  <li key={`${f}-${i}`} className="flex items-center gap-2">
                    <Icon name={i < stream.files.length - 1 ? 'check' : 'code'} /> <span className="mono">{f}</span>
                  </li>
                ))}
              </ul>
            )}
            {live.trim() && <pre className="chat-live-tail">{live}</pre>}
            <p className="text-xs text-subtle mt-3">
              {stream.kind === 'fix'
                ? 'The fixed resource is checked automatically when it\'s done; if a check fails, the fix is corrected once — and a fix that still fails isn\'t charged. '
                : 'The files are checked automatically when they\'re done; if a check fails, the draft is corrected once. '}
              You can keep using the site. Closing the tab while {stream.kind === 'fix' ? 'the fix' : 'the code'} is
              still being written cancels it, and nothing is charged; once it's written, the checks finish on the
              server and the result is saved in this chat.
            </p>
          </>
        )}
      </div>
    </div>
  );
}
