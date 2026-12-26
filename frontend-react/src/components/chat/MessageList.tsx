import { memo, useEffect, useRef, useState, type ReactNode } from 'react';
import Icon from '../Icon';
import BrandMark from '../BrandMark';
import ImageThumbs from './ImageThumbs';
import ResultCard from './ResultCard';
import ResultSummary from './ResultSummary';
import QuestionsCard, { type GuidedActions } from './QuestionsCard';
import type { ChatMessage, StreamState } from '../../lib/chat';
import { isResult, resultKey } from '../../lib/chatPanel';
import { withoutScreenshotNames } from '../../lib/images';
import { answersShown, openQuestionsId } from '../../lib/guided';
import {
  MAX_PLAN_CHARS, activePlanId, joinPlan, planCardEditing, planEditOverBy, planFrameworkConflict, splitPlan,
} from '../../lib/scriptforge';
import { scrollKey, streamStatus } from '../../lib/turn';
import { useLimits } from '../../lib/useLimits';

/** What the latest plan's buttons need from the page. */
export interface PlanActions {
  /** The picked framework; null in a chat for another game than GTA V. */
  framework: string | null;
  onUseFramework: (fw: string) => void;
  /** "Generate · 1 credit" — the price is the selected tier's. */
  generateLabel: string;
  /** Credits v2: "This will use ~10 credits (balance: 190)." under the plan
   * card's Generate — absent before the switch. */
  generateNote?: string;
  canGenerate: boolean;
  /** Editing a plan is free: a balance short of the tier never locks it. */
  canEdit: boolean;
  /** Generate the plan as it is, or as the user edited it. */
  onGenerate: (editedPlan?: string) => void;
  /** The plan as the user is editing it (undefined when unchanged): a change
   * typed below revises it. Must be stable — the card reports through it. */
  onEdit: (editedPlan?: string) => void;
  /** A line above Generate: the free credit an account's first build uses
   * (lib/guided.ts freeCreditLine). */
  note?: string | null;
}

/** The result panel beside the thread (lib/chatPanel.ts), while it is open:
 * which result it shows, and how a result's short card brings it there. */
export interface PanelLink {
  shown: number | null;
  onPick: (m: ChatMessage) => void;
}

interface Props {
  messages: ChatMessage[];
  stream: StreamState | null;
  actions: PlanActions;
  resourceTitle: string;
  /** Set while the panel is open: results are short cards here, the full one is there. */
  panel?: PanelLink | null;
  /** A card changed its message (a rating, a Design mode version). */
  onPatch?: (id: number, patch: Partial<ChatMessage>) => void;
  /** Set while the live row's run can be stopped (lib/turn.ts canStop). */
  onStop?: () => void;
  /** What the open questions card does (the Plan step's questions). */
  guided?: GuidedActions | null;
}

/** The assistant's side of the thread: the mark, then what it wrote. */
function AssistantRow({ children, live = false }: { children: ReactNode; live?: boolean }) {
  return (
    <div className="chat-row" aria-live={live ? 'polite' : undefined}>
      <span className="chat-avatar" aria-hidden="true"><BrandMark height={10} /></span>
      {children}
    </div>
  );
}

/** The thread: user bubbles on the right; plans, files and errors on the left;
 * a live row while a stream is open. Only the newest plan with nothing built
 * from it yet gets Generate / Edit. */
export default function MessageList({
  messages, stream, actions, resourceTitle, panel = null, onPatch, onStop, guided = null,
}: Props) {
  const endRef = useRef<HTMLDivElement>(null);
  const activeId = activePlanId(messages);
  const openId = openQuestionsId(messages);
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
          guided={m.id === openId ? guided : null}
          resourceTitle={resourceTitle}
          inPanel={!!panel && isResult(m)}
          selected={!!panel && isResult(m) && resultKey(m) === panel.shown}
          onPick={panel?.onPick}
          onPatch={onPatch}
        />
      ))}
      {stream && <StreamingRow stream={stream} onStop={onStop} />}
      <div ref={endRef} />
    </div>
  );
}

// Memoized: while a stream is open the list re-renders every frame, and
// without this every FilesCard in the thread re-rendered with it.
const MessageRow = memo(function MessageRow({
  m, prev, actions, guided = null, resourceTitle, inPanel, selected, onPick, onPatch,
}: {
  m: ChatMessage;
  prev?: ChatMessage;
  actions: PlanActions | null;
  guided?: GuidedActions | null;
  resourceTitle: string;
  /** The panel is open and this result's full card is there (or can be). */
  inPanel: boolean;
  selected: boolean;
  onPick?: (m: ChatMessage) => void;
  onPatch?: (id: number, patch: Partial<ChatMessage>) => void;
}) {
  if (m.role === 'user' && m.kind === 'plan') {
    // The spec a build used. A description or a change already shows as its
    // own bubble; only a plan the user edited by hand is worth showing.
    if (prev?.role !== 'assistant' || prev.kind !== 'plan') return null;
    return (
      <div className="chat-row chat-row-user">
        <details className="chat-bubble-user band-night chat-edited">
          <summary><Icon name="pencil" /> Edited the plan</summary>
          <div className="chat-plan mt-2">{splitPlan(m.content).body}</div>
        </details>
      </div>
    );
  }
  if (m.role === 'user' && m.kind === 'fix_request') return <FixRequestBubble m={m} />;
  if (m.role === 'user' && m.kind === 'text' && prev?.kind === 'questions' && prev.questions) {
    // The answers to the questions above, merged into the idea on the server:
    // only what they added shows ("Plan anyway" adds nothing).
    const added = answersShown(prev.questions, m.content);
    return (
      <div className="chat-row chat-row-user">
        <div className={`chat-bubble-user band-night${added ? '' : ' text-subtle'}`}>{added ?? prev.questions.skip}</div>
      </div>
    );
  }
  if (m.role === 'user') {
    return (
      <div className="chat-row chat-row-user">
        <div className="chat-bubble-user band-night">
          {m.images?.length ? <ImageThumbs images={m.images} /> : null}
          {m.content}
        </div>
      </div>
    );
  }
  if (m.kind === 'error') {
    return (
      <AssistantRow>
        <div className="notice notice-error min-w-0 flex-1" role="alert"><Icon name="warning" /> <span>{m.content}</span></div>
      </AssistantRow>
    );
  }
  if (m.kind === 'pending') {
    return (
      <AssistantRow live>
        <div className="chat-status !mb-0"><span className="chat-dot" /> Still running — this started earlier and shows up here when it finishes.</div>
      </AssistantRow>
    );
  }
  if (m.kind === 'plan') return <PlanCard m={m} actions={actions} />;
  if (m.kind === 'questions' && m.questions) {
    return (
      <AssistantRow>
        <QuestionsCard q={m.questions} actions={guided} />
      </AssistantRow>
    );
  }
  // A message with no files draws nothing (FilesCard returns null): no row for it.
  if (!isResult(m)) return null;
  if (inPanel && onPick) {
    return (
      <AssistantRow>
        <ResultSummary
          m={m}
          title={m.kind === 'fix' ? m.title || resourceTitle : resourceTitle || m.title || ''}
          selected={selected}
          onPick={() => onPick(m)}
        />
      </AssistantRow>
    );
  }
  return (
    <AssistantRow>
      <div className="chat-assistant">
        <ResultCard m={m} resourceTitle={resourceTitle} onPatch={onPatch} />
      </div>
    </AssistantRow>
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
  // An edit goes back whole, and the server takes at most its plan cap of it
  // (GET /limits plan_chars, at most MAX_PLAN_CHARS).
  const planCap = useLimits().plan_chars;
  const over = planEditOverBy(edited, planCap);
  // The page sends the edit with a change typed below; a card that stops being
  // the active plan, or leaves the page, takes it back.
  const onEdit = actions?.onEdit;
  useEffect(() => {
    if (!onEdit) return;
    onEdit(edited);
    return () => onEdit(undefined);
  }, [onEdit, edited]);

  return (
    <AssistantRow>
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
            {actions.note && (
              <p className="notice mb-3 guided-note">
                <Icon name="gift" />
                <span>{actions.note}</span>
              </p>
            )}
            {over > 0 && (
              <p className="notice notice-warn mb-3" role="alert">
                <Icon name="warning" />
                <span>
                  An edited plan can be at most {planCap.toLocaleString('en-US')} characters, and this one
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
            {actions.generateNote && <p className="text-xs text-subtle mt-2" aria-live="polite">{actions.generateNote}</p>}
            <p className="text-xs text-subtle mt-2">
              {editor ? 'The script is built from this text.' : 'Want something different? Edit it, or type a change below — plans are free.'}
            </p>
          </div>
        )}
      </div>
    </AssistantRow>
  );
}

/** The user's fix request: what was attached, the console error, the note. */
function FixRequestBubble({ m }: { m: ChatMessage }) {
  const req = m.fix_request;
  return (
    <div className="chat-row chat-row-user">
      <div className="chat-bubble-user band-night chat-fix-request">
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

function StreamingRow({ stream, onStop }: { stream: StreamState; onStop?: () => void }) {
  // A screenshot build's SCREENSHOT NAMES line is for the server's check only.
  const live = stream.kind === 'plan' ? '' : withoutScreenshotNames(tail(stream.text));
  // Once the code is written, it is being checked and leaving no longer cancels it.
  const { label, note, filesDone } = streamStatus(stream);
  return (
    <AssistantRow live>
      <div className="chat-assistant">
        <div className="chat-status"><span className="chat-dot" /> {label}</div>
        {stream.kind === 'plan' ? (
          stream.text && <div className="chat-plan-card"><div className="chat-plan">{splitPlan(stream.text).body}</div></div>
        ) : (
          <>
            {stream.files.length > 0 && (
              <ul className="chat-file-progress">
                {stream.files.map((f, i) => (
                  <li key={`${f}-${i}`} className="flex items-center gap-2" data-state={i < filesDone ? 'done' : 'writing'}>
                    <Icon name={i < filesDone ? 'check' : 'code'} /> <span>{f}</span>
                  </li>
                ))}
              </ul>
            )}
            {live.trim() && <pre className="chat-live-tail">{live}</pre>}
            <p className="text-xs text-subtle mt-3">{note}</p>
            {/* The only thing that cancels a run: closing the tab does not. */}
            {onStop && (
              <button type="button" className="btn-outline btn-sm mt-3" onClick={onStop}>
                <Icon name="close" /> Stop
              </button>
            )}
          </>
        )}
      </div>
    </AssistantRow>
  );
}
