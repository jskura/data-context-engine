import { useRef, useEffect, useState, useCallback } from 'react';
import getCaretCoordinates from 'textarea-caret';
import SchemaAutocomplete from './SchemaAutocomplete.tsx';
import { detectAutocompleteContext } from '../../../lib/autocompleteContext.ts';
import { extractPartialInput } from '../../../lib/autocompleteContext.ts';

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
  onExecute?: () => void;
  executing?: boolean;
}

export default function SqlEditor({ value, onChange, placeholder, onExecute, executing }: SqlEditorProps) {
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const highlightRef = useRef<HTMLPreElement>(null);
  const containerRef = useRef<HTMLDivElement>(null);

  const [cursorPosition, setCursorPosition] = useState(0);
  const [caretRect, setCaretRect] = useState<{ top: number; left: number } | null>(null);
  const [autocompleteVisible, setAutocompleteVisible] = useState(false);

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

  // Update cursor position and caret coordinates
  const updateCursorInfo = useCallback(() => {
    const textarea = textareaRef.current;
    if (!textarea) return;

    const pos = textarea.selectionStart;
    // Use the textarea's live value (not React state) to avoid stale closures
    const currentValue = textarea.value;
    setCursorPosition(pos);

    // Compute caret pixel coordinates for autocomplete positioning
    try {
      const coords = getCaretCoordinates(textarea, pos);
      // Offset by the textarea's position relative to the container
      setCaretRect({
        top: coords.top - textarea.scrollTop,
        left: coords.left - textarea.scrollLeft + 40, // 40px for line numbers
      });
    } catch {
      // Fallback: position at bottom-left of editor
      setCaretRect({ top: textarea.offsetHeight - 30, left: 40 });
    }

    // Determine if autocomplete should be visible
    const mode = detectAutocompleteContext(currentValue, pos);
    setAutocompleteVisible(mode.type !== 'none');
  }, []);

  const handleAcceptAutocomplete = useCallback((text: string) => {
    const textarea = textareaRef.current;
    if (!textarea) return;

    const partial = extractPartialInput(value, cursorPosition);
    const before = value.slice(0, cursorPosition - partial.length);
    const after = value.slice(cursorPosition);
    const newValue = `${before}${text}${after}`;
    onChange(newValue);
    setAutocompleteVisible(false);

    // Set cursor position after the inserted text
    requestAnimationFrame(() => {
      if (textareaRef.current) {
        const newPos = before.length + text.length;
        textareaRef.current.selectionStart = newPos;
        textareaRef.current.selectionEnd = newPos;
        textareaRef.current.focus();
      }
    });
  }, [value, cursorPosition, onChange]);

  const handleDismissAutocomplete = useCallback(() => {
    setAutocompleteVisible(false);
  }, []);

  // Ctrl+Enter to execute
  useEffect(() => {
    if (!onExecute) return;
    const handler = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key === 'Enter') {
        e.preventDefault();
        onExecute();
      }
    };
    window.addEventListener('keydown', handler);
    return () => window.removeEventListener('keydown', handler);
  }, [onExecute]);

  const lines = value.split('\n');
  const lineCount = lines.length;

  return (
    <div ref={containerRef} className="relative rounded-lg border border-[var(--border)] bg-[var(--bg-surface)] overflow-hidden font-mono text-sm">
      {/* Toolbar with Run button */}
      {onExecute && (
        <div className="flex items-center justify-between px-3 py-1.5 border-b border-[var(--border)] bg-[var(--bg-card)]">
          <span className="text-[10px] text-[var(--text-muted)]">SQL Editor</span>
          <button
            onClick={onExecute}
            disabled={executing || !value.trim()}
            className="flex items-center gap-1.5 px-3 py-1 rounded-md text-xs font-medium transition-colors disabled:opacity-40 disabled:cursor-not-allowed bg-emerald-600 hover:bg-emerald-500 text-white"
          >
            {executing ? (
              <>
                <div className="w-3 h-3 border-2 border-white border-t-transparent rounded-full animate-spin" />
                Running...
              </>
            ) : (
              <>
                <svg width="10" height="12" viewBox="0 0 10 12" fill="currentColor">
                  <path d="M0 0 L10 6 L0 12 Z" />
                </svg>
                Run
                <span className="text-[9px] opacity-60 ml-1">Ctrl+Enter</span>
              </>
            )}
          </button>
        </div>
      )}

      {/* Editor area */}
      <div className="relative">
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
          onInput={updateCursorInfo}
          onSelect={updateCursorInfo}
          onKeyUp={updateCursorInfo}
          onClick={updateCursorInfo}
          placeholder={placeholder}
          spellCheck={false}
          className="relative w-full min-h-[300px] pl-13 pr-3 py-3 bg-transparent text-transparent caret-[var(--text-primary)] resize-none focus:outline-none leading-[1.5rem] placeholder:text-[var(--text-muted)]"
          style={{ caretColor: 'var(--text-primary)' }}
        />

        {/* Schema autocomplete popup */}
        <SchemaAutocomplete
          sql={value}
          cursorPosition={cursorPosition}
          caretRect={caretRect}
          onAccept={handleAcceptAutocomplete}
          onDismiss={handleDismissAutocomplete}
          visible={autocompleteVisible}
        />
      </div>
    </div>
  );
}
