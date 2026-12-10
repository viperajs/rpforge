import { useId, useState } from 'react';
import Icon from '../Icon';
import {
  MAX_ANSWER_CHARS, answerOf, answersToSend, canSubmit, initialPicks, pickedFramework,
  type GuidedQuestions, type PickState, type QuestionId,
} from '../../lib/guided';

/** What the open questions card needs from the page. */
export interface GuidedActions {
  /** "Plan anyway" is offered (the account bought credits). */
  canSkip: boolean;
  /** A turn is running: the card waits. */
  busy: boolean;
  onAnswer: (answers: Record<string, string>, framework: string | null) => void;
  onSkip: () => void;
}

/** The Plan step's questions before a vague first plan (backend
 * first_build.py): quick picks and a field of one's own per question, in the
 * language the user wrote in. Answered or left behind, it is a short line. */
export default function QuestionsCard({ q, actions }: { q: GuidedQuestions; actions: GuidedActions | null }) {
  const [state, setState] = useState<PickState>(() => initialPicks(q));
  const base = useId();

  if (!actions) {
    return (
      <div className="chat-plan-card guided-card is-closed">
        <div className="chat-plan-head !mb-0 !pb-0 !border-0">
          <span className="badge badge-amber">Questions</span>
          <span className="text-xs text-subtle">{q.intro}</span>
        </div>
      </div>
    );
  }

  const pick = (id: QuestionId, value: string) =>
    setState((s) => ({ picked: { ...s.picked, [id]: value }, typed: { ...s.typed, [id]: '' } }));
  const type = (id: QuestionId, value: string) => setState((s) => ({ ...s, typed: { ...s.typed, [id]: value } }));
  const ready = canSubmit(q, state) && !actions.busy;

  return (
    <form
      className="chat-plan-card guided-card"
      onSubmit={(e) => {
        e.preventDefault();
        if (ready) actions.onAnswer(answersToSend(q, state), pickedFramework(state));
      }}
    >
      <div className="chat-plan-head">
        <span className="badge badge-amber">Questions</span>
        <span className="text-xs text-subtle">Free · no credit is used</span>
      </div>
      <p className="text-sm text-ink mb-4">{q.intro}</p>
      <div className="guided-questions">
        {q.questions.map((x) => {
          const chosen = answerOf(state, x.id);
          const typed = state.typed[x.id] ?? '';
          return (
            <fieldset key={x.id} className="guided-q">
              <legend className="guided-q-label">{x.label}</legend>
              {x.options.length > 0 && (
                <div className="guided-chips">
                  {x.options.map((o) => (
                    <button
                      key={o.value}
                      type="button"
                      className="fw-chip guided-chip"
                      aria-pressed={!typed.trim() && chosen === o.value}
                      disabled={actions.busy}
                      onClick={() => pick(x.id, o.value)}
                    >
                      {o.label}
                    </button>
                  ))}
                </div>
              )}
              {x.free_text && (
                <input
                  id={`${base}-${x.id}`}
                  className="input-dark guided-input"
                  value={typed}
                  maxLength={MAX_ANSWER_CHARS}
                  placeholder={q.free_text}
                  aria-label={`${x.label} ${q.free_text}`}
                  disabled={actions.busy}
                  onChange={(e) => type(x.id, e.target.value)}
                />
              )}
            </fieldset>
          );
        })}
      </div>
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2 mt-5">
        <button type="submit" className="btn-primary btn-sm" disabled={!ready}>
          <Icon name="sparkles" /> {q.submit}
        </button>
        {actions.canSkip && (
          <button type="button" className="link text-sm" disabled={actions.busy} onClick={actions.onSkip}>
            {q.skip}
          </button>
        )}
      </div>
    </form>
  );
}
