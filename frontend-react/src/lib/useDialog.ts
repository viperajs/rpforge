import { useEffect, useRef } from 'react';
import { FOCUSABLE, tabTarget } from './dialog.ts';

/** What every modal dialog does with the keyboard: Escape closes it, Tab
 * stays inside it, focus moves into it when it opens and back to where it was
 * when it closes. Put the returned ref on the dialog's box.
 *
 * Until 2026-11-09 the sign-in, credits, re-auth, pairing and upgrade dialogs
 * had none of it: Tab walked on into the page behind the overlay and only a
 * click closed them. */
export function useDialog<T extends HTMLElement>(open: boolean, onClose: () => void) {
  const ref = useRef<T>(null);
  const close = useRef(onClose);
  close.current = onClose;

  useEffect(() => {
    if (!open) return undefined;
    const before = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    const box = ref.current;
    if (box && !box.contains(document.activeElement)) {
      if (!box.hasAttribute('tabindex')) box.tabIndex = -1;
      box.focus({ preventScroll: true });
    }
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.stopPropagation();
        close.current();
        return;
      }
      const current = ref.current;
      if (e.key !== 'Tab' || !current) return;
      const controls = Array.from(current.querySelectorAll<HTMLElement>(FOCUSABLE))
        .filter((el) => el.offsetParent !== null || el === document.activeElement);
      const target = tabTarget(controls.length, controls.indexOf(document.activeElement as HTMLElement), e.shiftKey);
      if (target === null) return;
      e.preventDefault();
      controls[target].focus();
    };
    document.addEventListener('keydown', onKey);
    return () => {
      document.removeEventListener('keydown', onKey);
      if (before && document.contains(before)) before.focus({ preventScroll: true });
    };
  }, [open]);

  return ref;
}
