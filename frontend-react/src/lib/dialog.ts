/** Keyboard rules of a modal dialog, the pure part (the hook is useDialog.ts).
 *
 * Tab stays inside the dialog: from the last control it goes to the first,
 * Shift+Tab from the first to the last, and from anywhere outside (or from the
 * dialog's own box) into it. Returns the index of the control to focus, or
 * null when the browser's own Tab does the right thing. */
export function tabTarget(count: number, index: number, shift: boolean): number | null {
  if (count <= 0) return null;
  if (index < 0) return shift ? count - 1 : 0;
  if (shift && index === 0) return count - 1;
  if (!shift && index === count - 1) return 0;
  return null;
}

export const FOCUSABLE = [
  'a[href]', 'button:not([disabled])', 'input:not([disabled]):not([type="hidden"])', 'select:not([disabled])',
  'textarea:not([disabled])', '[tabindex]:not([tabindex="-1"])',
].join(',');
