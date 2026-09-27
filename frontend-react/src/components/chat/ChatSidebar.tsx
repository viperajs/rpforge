import { useState } from 'react';
import Icon from '../Icon';
import { useT } from '../../lib/i18n';
import { groupByDay, type ConversationSummary } from '../../lib/chat';

interface Props {
  conversations: ConversationSummary[];
  activeId: number | null;
  open: boolean;
  busy: boolean;
  /** More (older) conversations exist than are loaded. */
  hasMore: boolean;
  onLoadMore: () => void;
  onClose: () => void;
  onSelect: (id: number) => void;
  onNew: () => void;
  onRename: (id: number, title: string) => void;
  onDelete: (id: number) => void;
}

/** Saved chats. A drawer below md (768px); delete takes two clicks instead of a
 * browser confirm() dialog. While a stream is in flight, switching/renaming/
 * deleting conversations is disabled — the running stream is tied to the
 * conversation that was active when it started (see ScriptForge.tsx). */
export default function ChatSidebar({
  conversations, activeId, open, busy, hasMore, onLoadMore, onClose, onSelect, onNew, onRename, onDelete,
}: Props) {
  const t = useT();
  const [editing, setEditing] = useState<number | null>(null);
  const [draft, setDraft] = useState('');
  const [confirmId, setConfirmId] = useState<number | null>(null);

  return (
    <>
      {open && <div className="chat-scrim md:hidden" onClick={onClose} aria-hidden="true" />}
      <aside className={`chat-sidebar ${open ? 'is-open' : ''}`} aria-label={t('chat.sidebar.open')}>
        <div className="flex items-center gap-2">
          <button type="button" className="btn-primary flex-1 text-sm" disabled={busy} onClick={onNew}>+ {t('chat.new')}</button>
          {/* md:hidden on a wrapper: .chat-icon-btn's own display rule sits
              after Tailwind's utilities and would win over it on the button. */}
          <div className="md:hidden">
            <button type="button" className="chat-icon-btn" onClick={onClose} aria-label={t('nav.closeMenu')}>
              <Icon name="close" />
            </button>
          </div>
        </div>
        <nav className="mt-4 flex-1 overflow-y-auto">
          {groupByDay(conversations).map((group) => (
            <div key={group.key} className="mb-4">
              <p className="chat-group-label">{t(`chat.${group.key}`)}</p>
              <ul>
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
                          aria-label={t('chat.rename')}
                          onChange={(e) => setDraft(e.target.value)}
                          onBlur={() => setEditing(null)}
                        />
                      </form>
                    ) : (
                      <button type="button" className="chat-conv-title" disabled={busy} onClick={() => onSelect(c.id)} title={c.title}>
                        {c.title}
                      </button>
                    )}
                    {editing !== c.id && (
                      <div className="chat-conv-actions">
                        <button
                          type="button"
                          className="chat-icon-btn"
                          disabled={busy}
                          onClick={() => { setEditing(c.id); setDraft(c.title); setConfirmId(null); }}
                        >
                          {t('chat.rename')}
                        </button>
                        <button
                          type="button"
                          className="chat-icon-btn"
                          disabled={busy}
                          aria-label={t('chat.delete')}
                          onClick={() => {
                            if (confirmId === c.id) { onDelete(c.id); setConfirmId(null); }
                            else setConfirmId(c.id);
                          }}
                          onBlur={() => setConfirmId((id) => (id === c.id ? null : id))}
                        >
                          {confirmId === c.id ? t('chat.confirmDelete') : <Icon name="close" />}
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
              {t('common.showMore')}
            </button>
          )}
        </nav>
      </aside>
    </>
  );
}
