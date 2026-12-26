import { useEffect, useRef, useState } from 'react';
import hljs from 'highlight.js/lib/core';
import lua from 'highlight.js/lib/languages/lua';
import markdown from 'highlight.js/lib/languages/markdown';
import JSZip from 'jszip';
import Icon from '../Icon';
import DeployButton from '../DeployButton';
import VerificationPanel from './VerificationPanel';
import FeedbackBar from './FeedbackBar';
import DesignMode, { type UiView } from './DesignMode';
import { useToast } from '../../lib/toast';
import { copyToClipboard, fwClass, safeFilename, saveBlob } from '../../lib/format';
import { DISCORD_URL } from '../../lib/scriptforge';
import type { ChatFile } from '../../lib/chat';
import type { VerificationReport } from '../../lib/verification';
import type { GenerationFeedback } from '../../lib/feedback';
import { hasUi } from '../../lib/nuiPreview';
import { isSixm } from '../../lib/platform';

hljs.registerLanguage('lua', lua);
hljs.registerLanguage('markdown', markdown);

const isReadme = (f: ChatFile) => f.name.toLowerCase() === 'readme.md';

/** A built or converted resource: the automated checks, file tabs (README
 * first), highlighted code, copy/download, the whole-resource zip, Deploy to
 * Server, Design mode when it has a NUI page, the generation ID for bug
 * reports, and the "did it work?" rating. Used by ScriptForge, the Converter
 * and the Account history. Its files are the version Design mode shows; an
 * edit, a new design, an undo or another version there changes them here
 * (and the server reads that version for Deploy and the next update). */
export default function FilesCard({
  files, title, generationId, framework, resourceName, verification, feedback, onFeedbackSaved, uiVersion, onDesignChanged,
}: {
  files: ChatFile[];
  title: string;
  generationId: number | null;
  framework?: string | null;
  /** The zip's folder — the name the README's `ensure` line and Deploy use. */
  resourceName?: string;
  /** Automated checks for this generation; absent on older generations. */
  verification?: VerificationReport | null;
  /** The user's saved rating — only seeds the rating bar when it mounts. */
  feedback?: GenerationFeedback | null;
  onFeedbackSaved?: (fb: GenerationFeedback) => void;
  /** The Design mode version these files are (1 = as generated). */
  uiVersion?: number;
  /** Design mode changed the files: a parent keeping its own copy updates it. */
  onDesignChanged?: (view: UiView) => void;
}) {
  const { show } = useToast();
  // What the server sent, until Design mode changes it; a newer copy from the
  // server (a reloaded thread) wins again.
  const [view, setView] = useState<UiView>({ files, version: uiVersion ?? 1, verification });
  useEffect(() => { setView({ files, version: uiVersion ?? 1, verification }); }, [files, uiVersion, verification]);
  const shown = view.files;
  // README first: it is where install steps and the check results live.
  const ordered = [...shown.filter(isReadme), ...shown.filter((f) => !isReadme(f))];
  // Deploy and Design mode work on FiveM resources only (the server refuses
  // the rest, main._ui_generation).
  const fivem = !isSixm(framework);
  const withUi = fivem && hasUi(shown);
  const [active, setActive] = useState(0);
  const [designing, setDesigning] = useState(false);
  const file = ordered[Math.min(active, ordered.length - 1)];

  if (!file) return null;

  async function copy(text: string, done: string) {
    try {
      await copyToClipboard(text);
      show(done, 'success');
    } catch {
      show("Couldn't copy — select it and copy it by hand.", 'error');
    }
  }

  async function downloadZip() {
    const folder = resourceName || safeFilename(title || 'rpforge_script');
    const zip = new JSZip();
    const dir = zip.folder(folder)!;
    shown.forEach((f) => dir.file(f.name, f.content));
    saveBlob(`${folder}.zip`, await zip.generateAsync({ type: 'blob' }));
  }

  return (
    <div className="result">
      <div className="result-head">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <h3 className="h-card truncate">{title || 'Your resource'}</h3>
            {framework && <span className={`fw-badge ${fwClass(framework)}`}>{framework}</span>}
          </div>
          <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-subtle">
            <span>{shown.length} {shown.length === 1 ? 'file' : 'files'}</span>
            {view.version > 1 && <span>Design version {view.version}</span>}
            {resourceName && <span className="mono">resources/{resourceName}</span>}
            {generationId !== null && (
              <button
                type="button"
                className="mono inline-flex items-center gap-1 hover:text-ink"
                title="Copy the generation ID"
                onClick={() => copy(String(generationId), 'Generation ID copied')}
              >
                ID #{generationId} <Icon name="clipboard" />
              </button>
            )}
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button type="button" className="btn-primary btn-sm" onClick={downloadZip}>
            <Icon name="download" /> Download .zip
          </button>
          {fivem && generationId !== null && <DeployButton generationId={generationId} compact />}
        </div>
      </div>

      {view.verification?.stages?.length ? <VerificationPanel report={view.verification} /> : null}

      <div className="result-tabs band-night" role="tablist" aria-label="Files">
        {ordered.map((f, i) => (
          <button
            key={`${f.name}-${i}`}
            type="button"
            role="tab"
            aria-selected={i === active}
            className={`chat-file-tab ${i === active ? 'is-active' : ''}`}
            onClick={() => setActive(i)}
          >
            {isReadme(f) ? <><Icon name="info" /> README</> : f.name}
          </button>
        ))}
      </div>
      <CodeView
        file={file}
        onCopy={() => copy(file.content, 'Copied')}
        onDownload={() => saveBlob(file.name, new Blob([file.content], { type: 'text/plain' }))}
      />

      {withUi && (
        <div className="design-entry">
          <button type="button" className="btn-primary btn-lg design-entry-btn" onClick={() => setDesigning(true)}>
            <Icon name="brush" /> Open Design mode
          </button>
          <p className="design-entry-note">
            See this script's UI full screen and change it by clicking on it.
            {view.version > 1 ? ` Showing version ${view.version}.` : ''}
          </p>
        </div>
      )}
      {withUi && designing && (
        <DesignMode
          generationId={generationId}
          files={shown}
          version={view.version}
          resourceName={resourceName}
          title={title}
          onApplied={(next) => { setView(next); onDesignChanged?.(next); }}
          onClose={() => setDesigning(false)}
        />
      )}

      {generationId !== null && (
        <p className="result-bug">
          <Icon name="flag" />
          <span>
            Something wrong with this script? Post <strong className="mono">#{generationId}</strong> in{' '}
            <a href={DISCORD_URL} target="_blank" rel="noopener noreferrer" className="link">#bug-reports on our Discord</a>.
          </span>
        </p>
      )}
      {generationId !== null && (
        <FeedbackBar key={generationId} generationId={generationId} feedback={feedback} onSaved={onFeedbackSaved} />
      )}
    </div>
  );
}

export function CodeView({ file, onCopy, onDownload }: { file: ChatFile; onCopy: () => void; onDownload: () => void }) {
  const ref = useRef<HTMLElement>(null);
  const lines = file.content.split('\n').length;

  useEffect(() => {
    if (!ref.current) return;
    ref.current.textContent = file.content;
    ref.current.removeAttribute('data-highlighted');
    try { hljs.highlightElement(ref.current); } catch { /* unknown language — plain text is fine */ }
  }, [file]);

  return (
    <div className="chat-code">
      <div className="chat-code-head band-night">
        <span className="mono text-xs text-subtle truncate">{file.name} · {lines} lines</span>
        <div className="flex gap-1">
          <button type="button" className="chat-icon-btn" onClick={onCopy}><Icon name="clipboard" /> Copy</button>
          <button type="button" className="chat-icon-btn" onClick={onDownload}><Icon name="download" /> File</button>
        </div>
      </div>
      <pre className="hljs-pre"><code ref={ref} className={`language-${file.language || 'lua'}`} /></pre>
    </div>
  );
}
