import { useId, useState, type FormEvent } from 'react';
import Icon from '../Icon';
import { useT } from '../../lib/i18n';
import { useToast } from '../../lib/toast';
import { trackEvent } from '../../lib/presence';
import {
  FEEDBACK_TEXT_MAX, rateGeneration,
  type GenerationFeedback, type RanOnServer, type Rating,
} from '../../lib/feedback';

const RAN_OPTIONS: RanOnServer[] = ['yes', 'no', 'not_tried'];

/** ask: the question and two thumbs · details: a thumb is picked and the
 * follow-up is open · thanks: sent, with an Edit link back to details. */
type Step = 'ask' | 'details' | 'thanks';

interface Draft {
  step: Step;
  rating: Rating | null;
  ran: RanOnServer | null;
  comment: string;
}

/** "Did this script work for you?" at the bottom of a FilesCard. A thumb is
 * saved the moment it's clicked — one click already counts — and the
 * follow-up (did it run on the server, an optional comment) refines that same
 * rating: every save replaces the whole rating. `feedback` only seeds the
 * state; the bar keeps its own while mounted. */
export default function FeedbackBar({ generationId, feedback, onSaved }: {
  generationId: number;
  feedback?: GenerationFeedback | null;
  onSaved?: (fb: GenerationFeedback) => void;
}) {
  const t = useT();
  const { show } = useToast();
  const id = useId();
  const [draft, setDraft] = useState<Draft>(() => ({
    step: feedback ? 'thanks' : 'ask',
    rating: feedback?.rating ?? null,
    ran: feedback?.ran_on_server ?? null,
    comment: feedback?.comment ?? '',
  }));
  const [saving, setSaving] = useState(false);

  /** Shows `next` at once and saves it. On failure the step and rating go back
   * to what they were; anything typed in the meantime stays. */
  async function save(next: Draft): Promise<boolean> {
    const prev = draft;
    setDraft(next);
    setSaving(true);
    try {
      const fb = await rateGeneration(generationId, {
        rating: next.rating!,
        ran_on_server: next.ran,
        comment: next.comment.trim() || null,
      });
      onSaved?.({ rating: fb.rating, ran_on_server: fb.ran_on_server, comment: fb.comment, updated_at: fb.updated_at });
      return true;
    } catch {
      setDraft((d) => ({ ...d, step: prev.step, rating: prev.rating }));
      show(t('feedback.saveFailed'), 'error');
      return false;
    } finally {
      setSaving(false);
    }
  }

  async function rate(rating: Rating) {
    if (saving || (draft.step === 'details' && draft.rating === rating)) return;
    // A fixed label for the visit journey — never the comment.
    if (await save({ ...draft, step: 'details', rating })) trackEvent('action', `Rated script · ${rating}`);
  }

  function send(e: FormEvent) {
    e.preventDefault();
    if (!saving && draft.rating) void save({ ...draft, step: 'thanks' });
  }

  const label = (rating: Rating) => t(rating === 'up' ? 'feedback.up' : 'feedback.down');
  const icon = (rating: Rating) => (rating === 'up' ? 'thumbUp' : 'thumbDown');

  if (draft.step === 'thanks' && draft.rating) {
    return (
      <div className="chat-feedback">
        <div className="chat-feedback-row">
          <span className="chat-feedback-done">
            <Icon name={icon(draft.rating)} />
            <span className="sr-only">{label(draft.rating)}</span>
          </span>
          <span>{t('feedback.thanks')}</span>
          <button
            type="button"
            className="chat-icon-btn underline underline-offset-2"
            onClick={() => setDraft((d) => ({ ...d, step: 'details' }))}
          >
            {t('feedback.edit')}
          </button>
        </div>
      </div>
    );
  }

  const placeholder = t(draft.rating === 'down' ? 'feedback.commentDown' : 'feedback.commentUp');
  return (
    <div className="chat-feedback">
      <div className="chat-feedback-row">
        <span id={`${id}-q`}>{t('feedback.prompt')}</span>
        <div className="flex gap-1.5" role="group" aria-labelledby={`${id}-q`}>
          {(['up', 'down'] as const).map((r) => (
            <button
              key={r}
              type="button"
              className="chat-icon-btn chat-choice chat-thumb"
              aria-pressed={draft.rating === r}
              aria-label={label(r)}
              title={label(r)}
              onClick={() => void rate(r)}
            >
              <Icon name={icon(r)} />
            </button>
          ))}
        </div>
      </div>
      {draft.step === 'details' && (
        <form className="chat-feedback-more" onSubmit={send}>
          <p id={`${id}-ran`}>{t('feedback.ranQuestion')}</p>
          <div className="chat-feedback-row" role="group" aria-labelledby={`${id}-ran`}>
            {RAN_OPTIONS.map((r) => (
              <button
                key={r}
                type="button"
                className="chat-icon-btn chat-choice"
                aria-pressed={draft.ran === r}
                onClick={() => setDraft((d) => ({ ...d, ran: d.ran === r ? null : r }))}
              >
                {t(`feedback.ran.${r}`)}
              </button>
            ))}
          </div>
          <textarea
            className="chat-feedback-text"
            rows={3}
            maxLength={FEEDBACK_TEXT_MAX}
            value={draft.comment}
            placeholder={placeholder}
            aria-label={placeholder}
            onChange={(e) => {
              const comment = e.target.value;
              setDraft((d) => ({ ...d, comment }));
            }}
          />
          <button type="submit" className="chat-icon-btn chat-feedback-send" disabled={saving}>
            {t('feedback.send')}
          </button>
        </form>
      )}
    </div>
  );
}
