import { useState } from 'react';
import { Link } from 'react-router';
import Icon from '../Icon';
import { FrameworkMark, isFramework } from '../FrameworkPicker';
import { groupByDay, type ConversationSummary } from '../../lib/chat';

interface Props {
  conversations: ConversationSummary[];
  activeId: number | null;
  open: boolean;
  busy: boolean;
  query: string;
  onQuery: (q: string) => void;
  /** The list is still loading (first page or a new search). */
  loading: boolean;
  /** More (older) conversations exist than are loaded. */
  hasMore: boolean;
  onLoadMore: () => void;
  onClose: () => void;
  onSelect: (id: number) => void;
  onNew: () => void;
  onRename: (id: number, title: string) => void;
  onDelete: (id: number) => void;
}

function shortDate(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '';
  const today = new Date();
  return d.toDateString() === today.toDateString()
    ? d.toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' })
    : d.toLocaleDateString(undefined, { month: 'short', day: 'numeric' });
}

/** Saved chats, newest first: New chat, title search, rename, delete. A drawer
 * below md (768px). Delete takes two clicks instead of a browser confirm().
 * While a stream is running, switching/renaming/deleting is disabled — the
 * stream belongs to the chat that was open when it started. */
export default function ChatSidebar({
  conversations, activeId, open, busy, query, onQuery, loading, hasMore, onLoadMore,
  onClose, onSelect, onNew, onRename, onDelete,
}: Props) {
  const [editing, setEditing] = useState<number | null>(null);
  const [draft, setDraft] = useState('');
  const [confirmId, setConfirmId] = useState<number | null>(null);

  return (
    <>
      {open && <div className="chat-scrim md:hidden" onClick={onClose} aria-hidden="true" />}
      <aside className={`chat-sidebar band-night ${open ? 'is-open' : ''}`} aria-label="Chat history">
        <div className="flex items-center gap-2">
          <button type="button" className="btn-outline btn-sm flex-1" disabled={busy} onClick={onNew}>
            <Icon name="plus" /> New chat
          </button>
          {/* md:hidden on a wrapper: .icon-btn's display rule would win on the button. */}
          <div className="md:hidden">
            <button type="button" className="icon-btn" onClick={onClose} aria-label="Close history">
              <Icon name="close" />
            </button>
          </div>
        </div>

        <label className="chat-search mt-3">
          <Icon name="search" />
          <input
            type="search"
            value={query}
            placeholder="Search chats"
            aria-label="Search chats"
            maxLength={100}
            onChange={(e) => onQuery(e.target.value)}
          />
        </label>

        <nav className="mt-3 flex-1 overflow-y-auto -mx-1 px-1" aria-label="Chats">
          {!loading && conversations.length === 0 && (
            <p className="px-2 py-6 text-center text-sm text-subtle">
              {query.trim() ? 'No chats match that.' : 'Your chats show up here.'}
            </p>
          )}
          {groupByDay(conversations).map((group) => (
            <div key={group.key} className="mb-3">
              <p className="chat-group-label">{group.key}</p>
              <ul className="flex flex-col gap-0.5">
                {group.items.map((c) => (
                  <li key={c.id} className={`chat-conv ${c.id === activeId ? 'is-active' : ''}`}>
                    {editing === c.id ? (
                      <form
                        className="flex-1 p-1"
                        onSubmit={(e) => {
                          e.preventDefault();
                          const title = draft.trim();
                          if (title) onRename(c.id, title);
                          setEditing(null);
                        }}
                      >
                        <input
                          autoFocus
                          className="chat-rename"
                          value={draft}
                          maxLength={120}
                          aria-label="Chat name"
                          onChange={(e) => setDraft(e.target.value)}
                          onBlur={() => setEditing(null)}
                          onKeyDown={(e) => { if (e.key === 'Escape') setEditing(null); }}
                        />
                      </form>
                    ) : (
                      <button
                        type="button"
                        className="chat-conv-title"
                        disabled={busy}
                        onClick={() => onSelect(c.id)}
                        title={c.title}
                        aria-current={c.id === activeId ? 'true' : undefined}
                      >
                        <span className="chat-conv-icon" title={c.framework}>
                          {isFramework(c.framework) ? <FrameworkMark framework={c.framework} size={15} /> : <Icon name="code" />}
                        </span>
                        <span className="min-w-0 flex-1">
                          <span className="block truncate">{c.title}</span>
                          <span className="block truncate text-[0.7rem] text-faint">{c.framework} · {shortDate(c.updated_at)}</span>
                        </span>
                      </button>
                    )}
                    {editing !== c.id && (
                      <div className="chat-conv-actions">
                        <button
                          type="button"
                          className="chat-icon-btn"
                          disabled={busy}
                          aria-label={`Rename “${c.title}”`}
                          title="Rename"
                          onClick={() => { setEditing(c.id); setDraft(c.title); setConfirmId(null); }}
                        >
                          <Icon name="pencil" />
                        </button>
                        <button
                          type="button"
                          className={`chat-icon-btn ${confirmId === c.id ? 'text-bad' : ''}`}
                          disabled={busy}
                          aria-label={confirmId === c.id ? 'Click again to delete' : `Delete “${c.title}”`}
                          title={confirmId === c.id ? 'Click again to delete' : 'Delete'}
                          onClick={() => {
                            if (confirmId === c.id) { onDelete(c.id); setConfirmId(null); }
                            else setConfirmId(c.id);
                          }}
                          onBlur={() => setConfirmId((id) => (id === c.id ? null : id))}
                        >
                          {confirmId === c.id ? 'Delete?' : <Icon name="trash" />}
                        </button>
                      </div>
                    )}
                  </li>
                ))}
              </ul>
            </div>
          ))}
          {hasMore && (
            <button type="button" className="chat-icon-btn w-full justify-center" onClick={onLoadMore}>
              Show more
            </button>
          )}
        </nav>
        <nav className="chat-legal" aria-label="Legal">
          <Link to="/terms">Terms</Link>
          <Link to="/privacy">Privacy</Link>
          <Link to="/refund-policy">Refunds</Link>
        </nav>
      </aside>
    </>
  );
}
