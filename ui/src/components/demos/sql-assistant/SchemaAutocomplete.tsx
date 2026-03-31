import { useState, useEffect, useCallback, useRef } from 'react';
import { schemaCache } from '../../../lib/schemaCache.ts';
import { detectAutocompleteContext, extractPartialInput, extractReferencedTables } from '../../../lib/autocompleteContext.ts';
import type { AutocompleteMode } from '../../../lib/autocompleteContext.ts';
import type { CachedColumn } from '../../../lib/schemaCache.ts';

interface AutocompleteItem {
  label: string;           // What gets inserted
  detail?: string;         // Shown to the right (data type, badge)
  description?: string;    // Tooltip / secondary text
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

    // For column modes, try async fetch if not cached
    if (mode.type === 'column') {
      const tableName = resolveTableRef(mode.table, sql);
      const cached = schemaCache.getColumns(tableName);
      if (cached) {
        setItems(columnsToItems(cached, partial));
        setSelectedIndex(0);
      } else {
        // Async fetch
        schemaCache.getColumnsAsync(tableName).then(cols => {
          setItems(columnsToItems(cols, partial));
          setSelectedIndex(0);
        });
      }
    } else if (mode.type === 'select_column') {
      // Gather columns from all referenced tables
      loadSelectColumns(mode.tables, partial).then(newItems => {
        setItems(newItems);
        setSelectedIndex(0);
      });
    } else {
      const newItems = computeItems(mode, partial);
      setItems(newItems);
      setSelectedIndex(0);
    }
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
      className="absolute z-50 rounded-lg border border-[var(--border)] bg-[var(--bg-surface)] shadow-lg overflow-hidden min-w-[200px] max-w-[400px]"
      style={{ top: caretRect.top + 24, left: caretRect.left }}
    >
      {items.slice(0, MAX_ITEMS).map((item, i) => (
        <button
          key={`${item.label}-${i}`}
          onClick={() => onAccept(item.label)}
          className={`w-full flex items-center justify-between px-3 py-1.5 text-xs font-mono gap-3 ${
            i === selectedIndex
              ? 'bg-blue-500/15 text-blue-400'
              : 'text-[var(--text-primary)] hover:bg-[var(--bg-card)]'
          }`}
        >
          <span className="truncate">{item.label}</span>
          <span className="text-[var(--text-muted)] flex items-center gap-1 shrink-0">
            {item.detail && <span className="text-[10px] opacity-70">{item.detail}</span>}
            {item.badges?.map(b => (
              <span key={b} className="px-1 rounded bg-red-500/10 text-red-400 text-[9px]">{b}</span>
            ))}
          </span>
        </button>
      ))}
      <div className="px-3 py-1 text-[9px] text-[var(--text-muted)] border-t border-[var(--border)] bg-[var(--bg-card)]">
        Tab to accept &middot; Esc to dismiss
      </div>
    </div>
  );
}

/** Resolve an alias or table ref to its actual table name. */
function resolveTableRef(ref: string, sql: string): string {
  const tables = extractReferencedTables(sql);
  // Check if ref matches an alias
  const byAlias = tables.find(t => t.alias?.toLowerCase() === ref.toLowerCase());
  if (byAlias) return byAlias.name;
  // Check if ref matches a table name
  const byName = tables.find(t => t.name.toLowerCase() === ref.toLowerCase());
  if (byName) return byName.name;
  // Return as-is (might be a table name not in FROM yet)
  return ref;
}

function columnsToItems(columns: CachedColumn[], partial: string): AutocompleteItem[] {
  return columns
    .filter(c => !partial || c.name.toLowerCase().includes(partial))
    .map(c => ({
      label: c.name,
      detail: c.data_type,
      description: c.description,
      badges: c.is_pii ? ['PII'] : undefined,
    }));
}

async function loadSelectColumns(tableNames: string[], partial: string): Promise<AutocompleteItem[]> {
  const allItems: AutocompleteItem[] = [];
  for (const tableName of tableNames) {
    const cols = await schemaCache.getColumnsAsync(tableName);
    for (const c of cols) {
      if (!partial || c.name.toLowerCase().includes(partial)) {
        const prefix = tableNames.length > 1 ? `${tableName}.` : '';
        allItems.push({
          label: `${prefix}${c.name}`,
          detail: c.data_type,
          description: c.description,
          badges: c.is_pii ? ['PII'] : undefined,
        });
      }
    }
  }
  return allItems;
}

function computeItems(mode: AutocompleteMode, partial: string): AutocompleteItem[] {
  switch (mode.type) {
    case 'table': {
      const tables = schemaCache.getTableNames();
      const tableData = tables
        .filter(t => !partial || t.toLowerCase().includes(partial))
        .map(t => {
          const meta = schemaCache.getTable(t);
          return {
            label: t,
            description: meta?.description,
          };
        });
      return tableData;
    }
    case 'column':
    case 'select_column':
      // Handled in useEffect with async
      return [];
    case 'join_condition':
      // Future: suggest join conditions from schemaCache
      return [];
    case 'none':
      return [];
  }
}
