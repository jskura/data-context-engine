import { useRef, useEffect } from 'react';

const SQL_KEYWORDS = new Set([
  'SELECT', 'FROM', 'WHERE', 'JOIN', 'LEFT', 'RIGHT', 'INNER', 'OUTER', 'FULL',
  'ON', 'AND', 'OR', 'NOT', 'IN', 'EXISTS', 'BETWEEN', 'LIKE', 'IS', 'NULL',
  'AS', 'GROUP', 'BY', 'ORDER', 'HAVING', 'LIMIT', 'OFFSET', 'UNION', 'ALL',
  'INSERT', 'INTO', 'VALUES', 'UPDATE', 'SET', 'DELETE', 'CREATE', 'TABLE',
  'DROP', 'ALTER', 'INDEX', 'VIEW', 'WITH', 'CASE', 'WHEN', 'THEN', 'ELSE',
  'END', 'DISTINCT', 'COUNT', 'SUM', 'AVG', 'MIN', 'MAX', 'ASC', 'DESC',
  'CROSS', 'NATURAL', 'USING', 'EXCEPT', 'INTERSECT', 'OVER', 'PARTITION',
  'ROW_NUMBER', 'RANK', 'DENSE_RANK', 'LAG', 'LEAD', 'FIRST_VALUE', 'LAST_VALUE',
  'UNNEST', 'ARRAY', 'STRUCT', 'CAST', 'COALESCE', 'IFNULL', 'NULLIF',
  'TRUE', 'FALSE', 'DATE', 'TIMESTAMP', 'INTERVAL', 'EXTRACT', 'FORMAT',
]);

function highlightSql(sql: string): string {
  return sql.replace(/\b(\w+)\b/g, (match) => {
    if (SQL_KEYWORDS.has(match.toUpperCase())) {
      return `<span class="text-blue-400 font-semibold">${match}</span>`;
    }
    return match;
  }).replace(/'[^']*'/g, (match) => {
    return `<span class="text-green-400">${match}</span>`;
  }).replace(/(--.*$)/gm, (match) => {
    return `<span class="text-[var(--text-muted)] italic">${match}</span>`;
  });
}

interface SqlEditorProps {
  value: string;
  onChange: (value: string) => void;
  placeholder?: string;
}

export default function SqlEditor({ value, onChange, placeholder }: SqlEditorProps) {
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const highlightRef = useRef<HTMLPreElement>(null);

  // Sync scroll positions
  const handleScroll = () => {
    if (textareaRef.current && highlightRef.current) {
      highlightRef.current.scrollTop = textareaRef.current.scrollTop;
      highlightRef.current.scrollLeft = textareaRef.current.scrollLeft;
    }
  };

  useEffect(() => {
    handleScroll();
  }, [value]);

  const lines = value.split('\n');
  const lineCount = lines.length;

  return (
    <div className="relative rounded-lg border border-[var(--border)] bg-[var(--bg-surface)] overflow-hidden font-mono text-sm">
      {/* Line numbers */}
      <div className="absolute left-0 top-0 bottom-0 w-10 bg-[var(--bg-card)] border-r border-[var(--border)] select-none overflow-hidden">
        <div className="pt-3 px-1 text-right">
          {Array.from({ length: lineCount }, (_, i) => (
            <div key={i} className="text-xs text-[var(--text-muted)] leading-[1.5rem]">
              {i + 1}
            </div>
          ))}
        </div>
      </div>

      {/* Syntax highlighting overlay */}
      <pre
        ref={highlightRef}
        className="absolute top-0 left-10 right-0 bottom-0 p-3 overflow-hidden pointer-events-none whitespace-pre-wrap break-words leading-[1.5rem] text-[var(--text-primary)]"
        aria-hidden="true"
        dangerouslySetInnerHTML={{ __html: highlightSql(value) || `<span class="text-[var(--text-muted)]">${placeholder ?? ''}</span>` }}
      />

      {/* Actual textarea */}
      <textarea
        ref={textareaRef}
        value={value}
        onChange={e => onChange(e.target.value)}
        onScroll={handleScroll}
        placeholder={placeholder}
        spellCheck={false}
        className="relative w-full min-h-[300px] pl-13 pr-3 py-3 bg-transparent text-transparent caret-[var(--text-primary)] resize-none focus:outline-none leading-[1.5rem] placeholder:text-[var(--text-muted)]"
        style={{ caretColor: 'var(--text-primary)' }}
      />
    </div>
  );
}
