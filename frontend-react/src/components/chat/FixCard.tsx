import { useRef, useState } from 'react';
import JSZip from 'jszip';
import Icon from '../Icon';
import VerificationPanel from './VerificationPanel';
import FeedbackBar from './FeedbackBar';
import DiffView from './DiffView';
import { CodeView } from './FilesCard';
import { useToast } from '../../lib/toast';
import { copyToClipboard, fwClass, safeFilename, saveBlob } from '../../lib/format';
import { DISCORD_URL } from '../../lib/scriptforge';
import {
  assembleFixedZip, codeOnlyZip, encodeText, fixErrorToast, fixSourceFor, readFixZip, rememberFixSource,
  staleFixedFiles, zipBlob, type FixSource,
} from '../../lib/fix';
import type { ChatFile, FixInfo } from '../../lib/chat';
import type { VerificationReport } from '../../lib/verification';
import type { GenerationFeedback } from '../../lib/feedback';

/** A finished Fix my script: what was wrong, what changed (a diff per file,
 * or the whole fixed file), the automated checks, and the fixed resource —
 * rebuilt from the user's own zip, so everything the fix didn't touch comes
 * back byte for byte. Used in the chat and the Account history. */
export default function FixCard({
  files, title, generationId, framework, resourceName, fix, verification, feedback, onFeedbackSaved,
}: {
  files: ChatFile[];
  title: string;
  generationId: number | null;
  framework?: string | null;
  resourceName?: string;
  fix: FixInfo;
  verification?: VerificationReport | null;
  feedback?: GenerationFeedback | null;
  onFeedbackSaved?: (fb: GenerationFeedback) => void;
}) {
  const { show } = useToast();
  const changes = fix.changes || [];
  const [open, setOpen] = useState<string | null>(changes[0]?.name ?? null);
  const [whole, setWhole] = useState(false);
  const [source, setSource] = useState<FixSource | null>(() => fixSourceFor(generationId));
  const [working, setWorking] = useState(false);
  const reattachRef = useRef<HTMLInputElement>(null);
  const fromZip = (fix.source_name || '').toLowerCase().endsWith('.zip');
  const folder = resourceName || safeFilename(title || 'fixed_resource');
  const result = { files, changes, notes_file: fix.notes_file };
  const changedFiles = files.filter((f) => changes.some((c) => c.name === f.name) || f.name === fix.notes_file);

  async function download() {
    setWorking(true);
    try {
      const blob = source ? await assembleFixedZip(source, result) : await codeOnlyZip(result, folder);
      saveBlob(`${folder}.zip`, blob);
    } catch (e) {
      const { message, log } = fixErrorToast(e,
        "Couldn't build the zip — try again, or download the changed files only.");
      show(message, 'error', log);
    } finally {
      setWorking(false);
    }
  }

  async function downloadChanged() {
    const zip = new JSZip();
    const dir = zip.folder(folder)!;
    changedFiles.forEach((f) => dir.file(f.name, encodeText(f.content, f.encoding)));
    saveBlob(`${folder}-changed.zip`, await zipBlob(zip));
  }

  async function reattach(file: File) {
    setWorking(true);
    try {
      const src = await readFixZip(file, file.name);
      const missing = changes.filter((c) => c.status === 'modified' && !src.files.some((f) => f.name === c.name));
      if (missing.length) {
        show(`That zip doesn't have ${missing.map((c) => c.name).join(', ')} — is it the resource you fixed?`, 'error',
          'Fix zip: re-attached zip lacks the fixed files');
        return;
      }
      // Same names aren't enough: the download replaces each fixed file whole.
      const stale = staleFixedFiles(src, result);
      if (stale.length) {
        const one = stale.length === 1;
        show(`${stale.join(', ')} in that zip ${one ? "isn't" : "aren't"} the version you fixed, so the full download `
          + `would lose what is different in ${one ? 'it' : 'them'}. Add the original ${fix.source_name}, or use `
          + '"Changed files only".', 'error', 'Fix zip: re-attached zip has other versions of the fixed files');
        return;
      }
      setSource(src);
      if (generationId !== null) rememberFixSource(generationId, src);
      show('Got it — the download now has the whole resource.', 'success');
    } catch (e) {
      const { message, log } = fixErrorToast(e, "Couldn't read that zip.");
      show(message, 'error', log);
    } finally {
      setWorking(false);
    }
  }

  async function copy(text: string, done: string) {
    try {
      await copyToClipboard(text);
      show(done, 'success');
    } catch {
      show("Couldn't copy — select it and copy it by hand.", 'error');
    }
  }

  const kept = [
    fix.unchanged_count ? `${fix.unchanged_count} code file${fix.unchanged_count === 1 ? '' : 's'}` : null,
    fix.other_files_count ? `${fix.other_files_count} other file${fix.other_files_count === 1 ? '' : 's'}` : null,
  ].filter(Boolean).join(' and ');
  const openFile = open ? files.find((f) => f.name === open) : undefined;
  const openChange = open ? changes.find((c) => c.name === open) : undefined;

  return (
    <div className="result">
      <div className="result-head">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <span className="badge badge-green"><Icon name="wrench" /> Fixed</span>
            <h3 className="h-card truncate">{title || 'Your resource'}</h3>
            {framework && <span className={`fw-badge ${fwClass(framework)}`}>{framework}</span>}
          </div>
          <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-subtle">
            <span>{changes.length} file{changes.length === 1 ? '' : 's'} changed</span>
            {kept && <span>{kept} left exactly as they were</span>}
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
          <button type="button" className="btn-primary btn-sm" disabled={working} onClick={download}>
            {/* Pasted code or files attached on their own: the fixed code files and the notes, in a folder. */}
            <Icon name="download" /> {source ? 'Download fixed resource' : fromZip ? 'Download fixed code' : 'Download fixed files'}
          </button>
          <button type="button" className="btn-outline btn-sm" onClick={downloadChanged}>
            Changed files only
          </button>
        </div>
      </div>

      {fromZip && !source && (
        <div className="fix-reattach">
          <Icon name="info" />
          <span className="flex-1">
            To download the complete resource — stream files, images and sounds included, exactly as they were —
            add the original <strong>{fix.source_name}</strong> again. It stays in your browser.
          </span>
          <button type="button" className="btn-outline btn-sm" disabled={working} onClick={() => reattachRef.current?.click()}>
            <Icon name="paperclip" /> Add the zip
          </button>
          <input ref={reattachRef} type="file" accept=".zip,application/zip" className="hidden" onChange={(e) => {
            const f = e.target.files?.[0];
            e.target.value = '';
            if (f) void reattach(f);
          }} />
        </div>
      )}

      {(fix.summary?.wrong?.length || fix.summary?.changed?.length) ? (
        <div className="fix-summary">
          {fix.summary?.wrong?.length ? (
            <section>
              <h4>What was wrong</h4>
              <ul>{fix.summary.wrong.map((w, i) => <li key={i}>{w}</li>)}</ul>
            </section>
          ) : null}
          {fix.summary?.changed?.length ? (
            <section>
              <h4>What I changed</h4>
              <ul>{fix.summary.changed.map((c, i) => <li key={i}>{c}</li>)}</ul>
            </section>
          ) : null}
        </div>
      ) : null}

      {verification?.stages?.length ? <VerificationPanel report={verification} /> : null}

      <div className="result-tabs" role="tablist" aria-label="Changed files">
        {changes.map((c) => (
          <button
            key={c.name}
            type="button"
            role="tab"
            aria-selected={open === c.name}
            className={`chat-file-tab ${open === c.name ? 'is-active' : ''}`}
            onClick={() => setOpen(c.name)}
          >
            {c.name}
            <span className="diff-count"><span className="diff-count-add">+{c.added}</span> <span className="diff-count-del">−{c.removed}</span></span>
            {c.status === 'added' && <span className="badge badge-blue !py-0">new</span>}
          </button>
        ))}
      </div>
      {openChange && (
        <div className="fix-file">
          <div className="chat-code-head">
            <span className="mono text-xs text-subtle truncate">{openChange.name} · {whole ? 'whole file after the fix' : 'changes'}</span>
            <div className="mini-seg" role="group" aria-label="Show">
              <button type="button" aria-pressed={!whole} onClick={() => setWhole(false)}>Changes</button>
              <button type="button" aria-pressed={whole} onClick={() => setWhole(true)}>Whole file</button>
            </div>
          </div>
          {whole && openFile ? (
            <CodeView
              file={openFile}
              onCopy={() => copy(openFile.content, 'Copied')}
              onDownload={() => saveBlob(openFile.name.split('/').pop() || openFile.name,
                new Blob([encodeText(openFile.content, openFile.encoding)], { type: 'text/plain' }))}
            />
          ) : <DiffView diff={openChange.diff} />}
        </div>
      )}

      {generationId !== null && (
        <p className="result-bug">
          <Icon name="flag" />
          <span>
            Still broken? Post <strong className="mono">#{generationId}</strong> and the new console error in{' '}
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
