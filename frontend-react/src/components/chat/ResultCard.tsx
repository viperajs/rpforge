import FilesCard from './FilesCard';
import FixCard from './FixCard';
import type { UiView } from './DesignMode';
import type { ChatMessage } from '../../lib/chat';
import { builtAsNote } from '../../lib/sizeWarning';

/** A result message as its full card: a fix as a FixCard, a build or a
 * conversion as a FilesCard. The thread renders it in place; from 1400px the
 * page renders it in the panel instead (lib/chatPanel.ts). `onPatch` keeps the
 * page's copy of the message in step with what the card changed — the rating,
 * the Design mode version — so the card can move between the two places
 * without going back to what the server last sent. */
export default function ResultCard({ m, resourceTitle, onPatch }: {
  m: ChatMessage;
  resourceTitle: string;
  onPatch?: (id: number, patch: Partial<ChatMessage>) => void;
}) {
  if (m.kind === 'fix' && m.fix) {
    return (
      <FixCard
        files={m.files || []}
        title={m.title || resourceTitle || ''}
        generationId={m.generation_id}
        framework={m.framework}
        resourceName={m.resource_name}
        fix={m.fix}
        verification={m.verification}
        feedback={m.feedback}
        onFeedbackSaved={onPatch && ((feedback) => onPatch(m.id, { feedback }))}
      />
    );
  }
  // A core first version, or a build in parts that left something out: what
  // is still to add, above the files.
  const note = builtAsNote(m);
  return (
    <>
    {note && <p className="notice notice-accent mb-2" role="note">{note}</p>}
    <FilesCard
      files={m.files || []}
      title={resourceTitle || m.title || ''}
      generationId={m.generation_id}
      framework={m.framework}
      resourceName={m.resource_name}
      verification={m.verification}
      feedback={m.feedback}
      uiVersion={m.ui_version}
      onFeedbackSaved={onPatch && ((feedback) => onPatch(m.id, { feedback }))}
      onDesignChanged={onPatch && ((view: UiView) => onPatch(m.id, {
        files: view.files, ui_version: view.version, ...(view.verification ? { verification: view.verification } : {}),
      }))}
    />
    </>
  );
}
