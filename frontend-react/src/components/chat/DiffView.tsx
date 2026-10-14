/** A unified diff, line by line: added lines green, removed red, hunk headers
 * muted. Text only — never parsed as HTML. */
export default function DiffView({ diff }: { diff: string }) {
  const lines = diff.split('\n');
  return (
    <pre className="diff-view" aria-label="Changes">
      {lines.map((line, i) => (
        <span key={i} className={lineClass(line)}>{line || ' '}{'\n'}</span>
      ))}
    </pre>
  );
}

function lineClass(line: string): string {
  if (line.startsWith('+++') || line.startsWith('---')) return 'diff-file';
  if (line.startsWith('@@')) return 'diff-hunk';
  if (line.startsWith('+')) return 'diff-add';
  if (line.startsWith('-')) return 'diff-del';
  return 'diff-ctx';
}
