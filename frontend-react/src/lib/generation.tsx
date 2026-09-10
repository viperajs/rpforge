import {
  ReactNode,
  createContext,
  useCallback,
  useContext,
  useRef,
  useState,
} from 'react';
import { ApiError, apiFetch, apiFetchForm, streamSSE } from './api';
import { useAuth } from './auth';
import { useToast } from './toast';
import { notifyCreditsChanged } from './credits';
import type { ConvertOutput, ScriptOutput } from '../types';

/**
 * App-level store for in-flight ScriptForge generations.
 *
 * The provider is mounted above the router, so requests started here keep
 * running when the user navigates away from /scriptforge — the page merely
 * re-subscribes to this state on remount and shows the still-live stream or
 * the finished result. Success/failure toasts fire globally, and the navbar
 * shows a persistent indicator while anything is generating.
 *
 * Script generation and paste-mode conversion stream live over SSE
 * (/generate/script/stream, /convert/stream) so the UI can show code
 * appearing in real time instead of a spinner; zip-upload conversion stays on
 * the plain /generate/convert/zip request (no live text to show for it).
 * The backend reserves the tier's credits up front and refunds failures.
 * Refresh the balance after either outcome so a temporary hold seen while
 * navigating never leaves the UI showing a stale balance after a refund.
 */

/** File currently being written, as reported by the stream's file_start
 * events. `total` is null when the backend doesn't know the eventual file
 * count up front (fresh ScriptForge generation) — known for conversions. */
export interface LiveFile {
  name: string;
  index: number;
  total: number | null;
}

interface ScriptJob {
  busy: boolean;
  startedAt: number | null;
  result: ScriptOutput | null;
  /** Generation id of the current result — needed to Deploy to Server. */
  generationId: number | null;
  antiTamper: boolean;
  /** Failure message (backend includes "No credit was charged."); null when ok. */
  error: string | null;
  /** Raw stream text: kept for draft review on failure; cleared on success or a new request. */
  liveText: string;
  liveFile: LiveFile | null;
  /** Tier of the in-flight request, for the "usually takes…" estimate. */
  tier: string;
}

interface ConvertJob {
  busy: boolean;
  startedAt: number | null;
  result: ConvertOutput | null;
  error: string | null;
  liveText: string;
  liveFile: LiveFile | null;
  tier: string;
  /** False for a zip upload — that path doesn't stream, so the UI falls back
   * to a plain spinner instead of the live text panel. */
  streaming: boolean;
}

interface GenerationContextValue {
  script: ScriptJob;
  convert: ConvertJob;
  /** True while any ScriptForge request is in flight (navbar indicator). */
  isGenerating: boolean;
  startScript(body: { description: string; framework: string; features: string; model?: string }, antiTamper: boolean): void;
  startConvert(body: { code: string; from_framework: string; to_framework: string }, estimatedTier?: string): void;
  startConvertZip(file: File, from_framework: string, to_framework: string): void;
  /** Re-open a history item as the current result. */
  showScriptResult(result: ScriptOutput, antiTamper: boolean, generationId?: number | null): void;
  showConvertResult(result: ConvertOutput): void;
  /** Set when a request came back 402 — the page opens the upgrade modal. */
  upgradeNeeded: boolean;
  clearUpgradeNeeded(): void;
  /** Prompt handed off by the Prompt Builder ("Send to ScriptForge"). */
  pendingScriptPrompt: { description: string; framework: string } | null;
  sendToScriptForge(description: string, framework: string): void;
  clearPendingScriptPrompt(): void;
}

const GenerationContext = createContext<GenerationContextValue | null>(null);

const IDLE_SCRIPT: ScriptJob = {
  busy: false, startedAt: null, result: null, generationId: null, antiTamper: false, error: null,
  liveText: '', liveFile: null, tier: 'standard',
};
const IDLE_CONVERT: ConvertJob = {
  busy: false, startedAt: null, result: null, error: null,
  liveText: '', liveFile: null, tier: 'standard', streaming: false,
};

export function GenerationProvider({ children }: { children: ReactNode }) {
  const { refreshUser } = useAuth();
  const { show } = useToast();

  const [script, setScript] = useState<ScriptJob>(IDLE_SCRIPT);
  const [convert, setConvert] = useState<ConvertJob>(IDLE_CONVERT);
  const [upgradeNeeded, setUpgradeNeeded] = useState(false);
  const [pendingScriptPrompt, setPendingScriptPrompt] = useState<
    { description: string; framework: string } | null
  >(null);

  const handleError = useCallback((err: unknown, fallback: string): string | null => {
    if (err instanceof ApiError && err.status === 402) {
      notifyCreditsChanged();
      setUpgradeNeeded(true);
      return null; // handled by the upgrade modal, not the error panel
    }
    const msg = (err as any)?.message || fallback;
    show(msg, 'error');
    return msg;
  }, [show]);

  // In-flight guards live in refs (not state) so start* stays synchronous and
  // idempotent — React state updaters must be pure, and StrictMode may invoke
  // them twice, which would double-fire the request and burn two credits.
  const scriptInFlight = useRef(false);
  const convertInFlight = useRef(false);

  const startScript = useCallback((
    body: { description: string; framework: string; features: string; model?: string },
    antiTamper: boolean,
  ) => {
    if (scriptInFlight.current) return; // one script generation at a time
    scriptInFlight.current = true;
    const tier = body.model || 'standard';
    setScript({ ...IDLE_SCRIPT, busy: true, startedAt: Date.now(), antiTamper, tier });
    void (async () => {
      try {
        let result: ScriptOutput | null = null;
        let generationId: number | null = null;
        for await (const evt of streamSSE('/generate/script/stream', body)) {
          if (evt.type === 'chunk') {
            setScript((s) => (s.busy ? { ...s, liveText: s.liveText + evt.text } : s));
          } else if (evt.type === 'file_start') {
            setScript((s) => (s.busy ? { ...s, liveFile: { name: evt.name, index: evt.index, total: evt.total ?? null } } : s));
          } else if (evt.type === 'done') {
            result = evt.result;
            generationId = evt.generation_id;
          } else if (evt.type === 'error') {
            throw new Error(evt.message);
          }
        }
        if (!result) throw new Error('Stream ended without a result');
        setScript({ ...IDLE_SCRIPT, result, generationId, antiTamper, tier });
        show('Script generated!', 'success');
      } catch (err) {
        const msg = handleError(err, 'Generation failed');
        setScript((s) => ({ ...s, busy: false, result: null, generationId: null, error: msg, liveFile: null }));
      } finally {
        scriptInFlight.current = false;
        refreshUser();
        notifyCreditsChanged();
      }
    })();
  }, [refreshUser, show, handleError]);

  const startConvert = useCallback((
    body: { code: string; from_framework: string; to_framework: string },
    estimatedTier: string = 'standard',
  ) => {
    if (convertInFlight.current) return;
    convertInFlight.current = true;
    // The backend independently re-derives the real tier server-side for
    // billing — `estimatedTier` (the caller's own multi-file detection, same
    // heuristic the submit button's cost preview already uses) only drives
    // the "usually takes…" display text while the stream is in flight.
    setConvert({ ...IDLE_CONVERT, busy: true, startedAt: Date.now(), streaming: true, tier: estimatedTier });
    void (async () => {
      try {
        let result: ConvertOutput | null = null;
        for await (const evt of streamSSE('/convert/stream', body)) {
          if (evt.type === 'chunk') {
            setConvert((c) => (c.busy ? { ...c, liveText: c.liveText + evt.text } : c));
          } else if (evt.type === 'file_start') {
            setConvert((c) => (c.busy ? { ...c, liveFile: { name: evt.name, index: evt.index, total: evt.total ?? null } } : c));
          } else if (evt.type === 'done') {
            result = evt.result;
          } else if (evt.type === 'error') {
            throw new Error(evt.message);
          }
        }
        if (!result) throw new Error('Stream ended without a result');
        setConvert({ ...IDLE_CONVERT, result });
        show('Script converted!', 'success');
      } catch (err) {
        const msg = handleError(err, 'Conversion failed');
        setConvert({ ...IDLE_CONVERT, error: msg });
      } finally {
        convertInFlight.current = false;
        refreshUser();
        notifyCreditsChanged();
      }
    })();
  }, [refreshUser, show, handleError]);

  const startConvertZip = useCallback((file: File, from_framework: string, to_framework: string) => {
    if (convertInFlight.current) return;
    convertInFlight.current = true;
    setConvert({ ...IDLE_CONVERT, busy: true, startedAt: Date.now(), streaming: false });
    void (async () => {
      try {
        const fd = new FormData();
        fd.append('file', file);
        fd.append('from_framework', from_framework);
        fd.append('to_framework', to_framework);
        const json = await apiFetchForm<{ result: ConvertOutput }>('/generate/convert/zip', fd);
        setConvert({ ...IDLE_CONVERT, result: json.result });
        show('Resource converted!', 'success');
      } catch (err) {
        const msg = handleError(err, 'Conversion failed');
        setConvert({ ...IDLE_CONVERT, error: msg });
      } finally {
        convertInFlight.current = false;
        refreshUser();
        notifyCreditsChanged();
      }
    })();
  }, [refreshUser, show, handleError]);

  const showScriptResult = useCallback((result: ScriptOutput, antiTamper: boolean, generationId: number | null = null) => {
    setScript((s) => (s.busy ? s : { ...IDLE_SCRIPT, result, generationId, antiTamper }));
  }, []);

  const showConvertResult = useCallback((result: ConvertOutput) => {
    setConvert((c) => (c.busy ? c : { ...IDLE_CONVERT, result }));
  }, []);

  const clearUpgradeNeeded = useCallback(() => setUpgradeNeeded(false), []);

  const sendToScriptForge = useCallback((description: string, framework: string) => {
    setPendingScriptPrompt({ description, framework });
  }, []);
  const clearPendingScriptPrompt = useCallback(() => setPendingScriptPrompt(null), []);

  return (
    <GenerationContext.Provider
      value={{
        script,
        convert,
        isGenerating: script.busy || convert.busy,
        startScript,
        startConvert,
        startConvertZip,
        showScriptResult,
        showConvertResult,
        upgradeNeeded,
        clearUpgradeNeeded,
        pendingScriptPrompt,
        sendToScriptForge,
        clearPendingScriptPrompt,
      }}
    >
      {children}
    </GenerationContext.Provider>
  );
}

export function useGeneration(): GenerationContextValue {
  const ctx = useContext(GenerationContext);
  if (!ctx) throw new Error('useGeneration must be used inside GenerationProvider');
  return ctx;
}
