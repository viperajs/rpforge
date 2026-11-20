// The text of every notification the extension shows. Pure.
//
// The editor reads [label](command:…) in a notification as a link that runs
// the command when clicked, arguments included. The extension's messages
// carry file names and the server's words, and a file can be named
// "x===[Show details](command:workbench.action.showCommands).lua": until
// 2026-11-20 that name gave a working command link in three error toasts.
// Every show*Message call takes plainText(…) as its first argument, and
// test/unit/notify.test.ts fails on one that does not.

// C0 controls, DEL and the C1 controls, and the line and paragraph
// separators, built from their numbers so that none sits in this file.
const CONTROL = new RegExp(
  `[${[[0x00, 0x1f], [0x7f, 0x9f], [0x2028, 0x2029]]
    .map(([from, to]) => `\\u{${from.toString(16)}}-\\u{${to.toString(16)}}`)
    .join('')}]`,
  'gu',
);

/**
 * `text` as a notification may show it: no "](" left, so nothing in it is a
 * link, and no control character or line break. A space goes between the
 * brackets; nothing is removed.
 */
export function plainText(text: string): string {
  return text.replace(CONTROL, ' ').replace(/\]\(/g, '] (');
}
