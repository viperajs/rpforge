import {
  ReactNode,
  createContext,
  useCallback,
  useContext,
  useRef,
  useState,
} from 'react';
import { ApiError, apiFetch } from './api';
import { useAuth } from './auth';
import { useToast } from './toast';
import { notifyCreditsChanged } from './credits';
import type { ConvertOutput, ScriptOutput } from '../types';

/**
 * App-level store for in-flight ScriptForge generations.
 *
 * The provider is mounted above the router, so requests started here keep
 * running when the user navigates away from /scriptforge — the page merely
 * re-subscribes to this state on remount and shows the still-running spinner
 * or the finished result. Success/failure toasts fire globally, and the
 * navbar shows a persistent indicator while anything is generating.
 *
 * Credit rules are untouched: the backend deducts on success only; this
 * store just calls the same endpoints and the same refresh hooks as before.
 */

interface ScriptJob {
  busy: boolean;
  startedAt: number | null;
  result: ScriptOutput | null;
  antiTamper: boolean;
  /** Failure message (backend includes "No credit was charged."); null when ok. */
  error: string | null;
}

interface ConvertJob {
  busy: boolean;
  startedAt: number | null;
  result: ConvertOutput | null;
  error: string | null;
}

interface GenerationContextValue {
  script: ScriptJob;
  convert: ConvertJob;
  /** True while any ScriptForge request is in flight (navbar indicator). */
  isGenerating: boolean;
  startScript(body: { description: string; framework: string; features: string; model?: string }, antiTamper: boolean): void;
  startConvert(body: { code: string; from_framework: string; to_framework: string }): void;
  /** Re-open a history item as the current result. */
  showScriptResult(result: ScriptOutput, antiTamper: boolean): void;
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

export function GenerationProvider({ children }: { children: ReactNode }) {
  const { refreshUser } = useAuth();
  const { show } = useToast();

  const [script, setScript] = useState<ScriptJob>({
    busy: false, startedAt: null, result: null, antiTamper: false, error: null,
  });
  const [convert, setConvert] = useState<ConvertJob>({
    busy: false, startedAt: null, result: null, error: null,
  });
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
    setScript({ busy: true, startedAt: Date.now(), result: null, antiTamper, error: null });
    void (async () => {
      try {
        const json = await apiFetch<{ result: ScriptOutput }>('/generate/script', {
          method: 'POST',
          body: JSON.stringify(body),
        });
        setScript({ busy: false, startedAt: null, result: json.result, antiTamper, error: null });
        refreshUser();
        notifyCreditsChanged();
        show('Script generated!', 'success');
      } catch (err) {
        const msg = handleError(err, 'Generation failed');
        setScript({ busy: false, startedAt: null, result: null, antiTamper: false, error: msg });
      } finally {
        scriptInFlight.current = false;
      }
    })();
  }, [refreshUser, show, handleError]);

  const startConvert = useCallback((
    body: { code: string; from_framework: string; to_framework: string },
  ) => {
    if (convertInFlight.current) return;
    convertInFlight.current = true;
    setConvert({ busy: true, startedAt: Date.now(), result: null, error: null });
    void (async () => {
      try {
        const json = await apiFetch<{ result: ConvertOutput }>('/generate/convert', {
          method: 'POST',
          body: JSON.stringify(body),
        });
        setConvert({ busy: false, startedAt: null, result: json.result, error: null });
        refreshUser();
        notifyCreditsChanged();
        show('Script converted!', 'success');
      } catch (err) {
        const msg = handleError(err, 'Conversion failed');
        setConvert({ busy: false, startedAt: null, result: null, error: msg });
      } finally {
        convertInFlight.current = false;
      }
    })();
  }, [refreshUser, show, handleError]);

  const showScriptResult = useCallback((result: ScriptOutput, antiTamper: boolean) => {
    setScript((s) => (s.busy ? s : { busy: false, startedAt: null, result, antiTamper, error: null }));
  }, []);

  const showConvertResult = useCallback((result: ConvertOutput) => {
    setConvert((c) => (c.busy ? c : { busy: false, startedAt: null, result, error: null }));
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
