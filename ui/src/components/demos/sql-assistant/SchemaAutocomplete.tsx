import { useState, useEffect, useCallback, useRef } from 'react';
import { schemaCache } from '../../../lib/schemaCache.ts';
import { detectAutocompleteContext, extractPartialInput } from '../../../lib/autocompleteContext.ts';
import type { AutocompleteMode } from '../../../lib/autocompleteContext.ts';
import type { CachedColumn } from '../../../lib/schemaCache.ts';

interface AutocompleteItem {
  label: string;           // What gets inserted
  detail?: string;         // Shown to the right (data type, badge)
  badges?: string[];       // [PII], [FK], etc.
}

interface SchemaAutocompleteProps {
  sql: string;
  cursorPosition: number;
  /** Pixel coordinates of the caret within the editor. */
  caretRect: { top: number; left: number } | null;
  onAccept: (text: string) => void;
  onDismiss: () => void;
  visible: boolean;
}

const MAX_ITEMS = 8;

export default function SchemaAutocomplete({
  sql,
  cursorPosition,
  caretRect,
  onAccept,
  onDismiss,
  visible,
}: SchemaAutocompleteProps) {
  const [items, setItems] = useState<AutocompleteItem[]>([]);
  const [selectedIndex, setSelectedIndex] = useState(0);
  const listRef = useRef<HTMLDivElement>(null);

  // Compute items when context changes
  useEffect(() => {
    if (!visible) return;

    const mode = detectAutocompleteContext(sql, cursorPosition);
    const partial = extractPartialInput(sql, cursorPosition).toLowerCase();
    const newItems = computeItems(mode, partial);
    setItems(newItems);
    setSelectedIndex(0);
  }, [sql, cursorPosition, visible]);

  // Keyboard handler (attached at editor level, forwarded here)
  const handleKeyDown = useCallback((e: KeyboardEvent) => {
    if (!visible || items.length === 0) return false;

    switch (e.key) {
      case 'ArrowDown':
        e.preventDefault();
        setSelectedIndex(prev => Math.min(prev + 1, items.length - 1));
        return true;
      case 'ArrowUp':
        e.preventDefault();
        setSelectedIndex(prev => Math.max(prev - 1, 0));
        return true;
      case 'Tab':
      case 'Enter':
        e.preventDefault();
        onAccept(items[selectedIndex].label);
        return true;
      case 'Escape':
        e.preventDefault();
        onDismiss();
        return true;
      default:
        return false;
    }
  }, [visible, items, selectedIndex, onAccept, onDismiss]);

  // Expose handleKeyDown via ref for parent
  useEffect(() => {
    if (!visible) return;
    const handler = (e: KeyboardEvent) => handleKeyDown(e);
    window.addEventListener('keydown', handler, true);
    return () => window.removeEventListener('keydown', handler, true);
  }, [visible, handleKeyDown]);

  if (!visible || items.length === 0 || !caretRect) return null;

  return (
    <div
      ref={listRef}
      className="absolute z-50 rounded-lg border border-[var(--border)] bg-[var(--bg-surface)] shadow-lg overflow-hidden"
      style={{ top: caretRect.top + 24, left: caretRect.left }}
    >
      {items.slice(0, MAX_ITEMS).map((item, i) => (
        <button
          key={item.label}
          onClick={() => onAccept(item.label)}
          className={`w-full flex items-center justify-between px-3 py-1.5 text-xs font-mono ${
            i === selectedIndex
              ? 'bg-blue-500/15 text-blue-400'
              : 'text-[var(--text-primary)] hover:bg-[var(--bg-card)]'
          }`}
        >
          <span>{item.label}</span>
          <span className="text-[var(--text-muted)] ml-4 flex items-center gap-1">
            {item.detail}
            {item.badges?.map(b => (
              <span key={b} className="px-1 rounded bg-red-500/10 text-red-400 text-[9px]">{b}</span>
            ))}
          </span>
        </button>
      ))}
    </div>
  );
}

function computeItems(mode: AutocompleteMode, partial: string): AutocompleteItem[] {
  switch (mode.type) {
    case 'table': {
      const tables = schemaCache.getTableNames();
      return tables
        .filter(t => !partial || t.toLowerCase().includes(partial))
        .map(t => ({ label: t }));
    }
    case 'column': {
      const columns: CachedColumn[] | null = schemaCache.getColumns(mode.table);
      if (!columns) return [];
      return columns
        .filter(c => !partial || c.name.toLowerCase().includes(partial))
        .map(c => ({
          label: c.name,
          detail: c.data_type,
          badges: c.is_pii ? ['PII'] : undefined,
        }));
    }
    case 'join_condition':
      // Future: suggest join conditions from schemaCache
      return [];
    case 'none':
      return [];
  }
}
