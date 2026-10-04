import hljs from 'highlight.js/lib/core';
import lua from 'highlight.js/lib/languages/lua';
import markdown from 'highlight.js/lib/languages/markdown';

// Same highlighter and languages as the site's FilesCard.tsx.
hljs.registerLanguage('lua', lua);
hljs.registerLanguage('markdown', markdown);

/** Highlight line by line: the excerpts have no multi-line strings or comments,
 *  and per-line HTML lets the stream reveal one line at a time. */
export const highlightLines = (lines: string[], language: string) =>
  lines.map((line) => hljs.highlight(line, {language, ignoreIllegals: true}).value);

// github-dark, the theme index.html loads for the site's code blocks.
export const HLJS_CSS = `
.hl { color: #c9d1d9; }
.hl .hljs-keyword, .hl .hljs-meta .hljs-keyword, .hl .hljs-template-tag, .hl .hljs-type { color: #ff7b72; }
.hl .hljs-title, .hl .hljs-title.function_, .hl .hljs-title.class_ { color: #d2a8ff; }
.hl .hljs-attr, .hl .hljs-attribute, .hl .hljs-literal, .hl .hljs-meta, .hl .hljs-number,
.hl .hljs-operator, .hl .hljs-variable, .hl .hljs-selector-attr, .hl .hljs-selector-class,
.hl .hljs-selector-id { color: #79c0ff; }
.hl .hljs-regexp, .hl .hljs-string, .hl .hljs-meta .hljs-string { color: #a5d6ff; }
.hl .hljs-built_in, .hl .hljs-symbol { color: #ffa657; }
.hl .hljs-comment, .hl .hljs-code, .hl .hljs-formula { color: #8b949e; }
.hl .hljs-name, .hl .hljs-quote, .hl .hljs-selector-tag, .hl .hljs-selector-pseudo { color: #7ee787; }
.hl .hljs-subst { color: #c9d1d9; }
.hl .hljs-section { color: #1f6feb; font-weight: 500; }
.hl .hljs-bullet { color: #f2cc60; }
.hl .hljs-emphasis { color: #c9d1d9; font-style: italic; }
.hl .hljs-strong { color: #c9d1d9; font-weight: 500; }
`;
