import { useEffect, useRef, useState } from 'react';
import hljs from 'highlight.js/lib/core';
import lua from 'highlight.js/lib/languages/lua';
import markdown from 'highlight.js/lib/languages/markdown';
import JSZip from 'jszip';
import Icon from '../Icon';
import DeployButton from '../DeployButton';
import VerificationPanel from './VerificationPanel';
import FeedbackBar from './FeedbackBar';
import { useToast } from '../../lib/toast';
import { useT } from '../../lib/i18n';
import { copyToClipboard, fwClass, safeFilename } from '../../lib/format';
import type { ChatFile } from '../../lib/chat';
import type { VerificationReport } from '../../lib/verification';
import type { GenerationFeedback } from '../../lib/feedback';

hljs.registerLanguage('lua', lua);
hljs.registerLanguage('markdown', markdown);

function saveBlob(name: string, blob: Blob) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = name;
  document.body.appendChild(a);
  a.click();
  a.remove();
  // Revoking in the same tick can cancel the download in Firefox and Safari.
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

/** A built or converted resource: file tabs, highlighted code, copy/download,
 * whole-resource zip, Deploy to Server, the automated checks, and the "did it
 * work?" rating. Used by the chat and the Dashboard's history. */
export default function FilesCard({
  files, title, generationId, framework, resourceName, verification, feedback, onFeedbackSaved,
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
}) {
  const t = useT();
  const { show } = useToast();
  const [active, setActive] = useState(0);
  const file = files[Math.min(active, files.length - 1)];

  if (!file) return null;

  async function copy() {
    try {
      await copyToClipboard(file.content);
      show(t('chat.copied'), 'success');
    } catch {
      show(t('chat.copyFailed'), 'error');
    }
  }

  async function downloadZip() {
    const folder = resourceName || safeFilename(title || 'rpforge_script');
    const zip = new JSZip();
    const dir = zip.folder(folder)!;
    files.forEach((f) => dir.file(f.name, f.content));
    saveBlob(`${folder}.zip`, await zip.generateAsync({ type: 'blob' }));
  }

  return (
    <div className="chat-files">
      <div className="chat-files-head">
        <span className="chat-files-title">
          <Icon name="code" /> <span className="truncate">{title || t('chat.filesTitle')}</span>
          {framework && <span className={`fw-badge ${fwClass(framework)}`}>{framework}</span>}
        </span>
        <div className="flex flex-wrap items-center gap-2">
          <button type="button" className="chat-icon-btn" onClick={downloadZip}>
            <Icon name="download" /> {t('chat.downloadZip')}
          </button>
          {generationId !== null && <DeployButton generationId={generationId} compact />}
        </div>
      </div>
      {verification?.stages?.length ? <VerificationPanel report={verification} /> : null}
      <div className="chat-files-tabs" role="tablist">
        {files.map((f, i) => (
          <button
            key={`${f.name}-${i}`}
            type="button"
            role="tab"
            aria-selected={i === active}
            className={`chat-file-tab ${i === active ? 'is-active' : ''}`}
            onClick={() => setActive(i)}
          >
            {f.name}
          </button>
        ))}
      </div>
      <CodeView
        file={file}
        onCopy={copy}
        onDownload={() => saveBlob(file.name, new Blob([file.content], { type: 'text/plain' }))}
      />
      {generationId !== null && (
        <FeedbackBar key={generationId} generationId={generationId} feedback={feedback} onSaved={onFeedbackSaved} />
      )}
    </div>
  );
}

function CodeView({ file, onCopy, onDownload }: { file: ChatFile; onCopy: () => void; onDownload: () => void }) {
  const t = useT();
  const ref = useRef<HTMLElement>(null);

  useEffect(() => {
    if (!ref.current) return;
    ref.current.textContent = file.content;
    ref.current.removeAttribute('data-highlighted');
    try { hljs.highlightElement(ref.current); } catch { /* unknown language — plain text is fine */ }
  }, [file]);

  return (
    <div className="chat-code">
      <div className="chat-code-head">
        <span className="font-mono text-xs text-gray-500 truncate">{file.name}</span>
        <div className="flex gap-1.5">
          <button type="button" className="chat-icon-btn" onClick={onDownload}>{t('chat.download')}</button>
          <button type="button" className="chat-icon-btn" onClick={onCopy}>{t('chat.copy')}</button>
        </div>
      </div>
      <pre className="hljs-pre"><code ref={ref} className={`language-${file.language || 'lua'}`} /></pre>
    </div>
  );
}
