import type { TableSuggestion } from '../api/types.ts';
import type { TableListItem } from '../api/graphSchema.ts';
import { fetchTableColumns } from '../api/graphSchema.ts';

export interface CachedColumn {
  name: string;
  data_type: string;
  description?: string;
  is_pii?: boolean;
}

export interface CachedTable {
  name: string;
  entity_id: string;
  columns: CachedColumn[];
  description?: string;
  fetchedAt: number;    // Date.now()
}

/** TTL for cached entries (10 minutes). */
const TTL_MS = 10 * 60 * 1000;

class SchemaCache {
  private tables = new Map<string, CachedTable>();
  /** Whether bulk table list has been loaded. */
  private _initialized = false;

  get initialized(): boolean { return this._initialized; }

  /** Bulk-load table names from /fast/tables/list response. */
  ingestFromTableList(tables: TableListItem[]): void {
    for (const t of tables) {
      if (!t.name) continue;
      const existing = this.tables.get(t.name);
      // Don't overwrite if we already have column data
      if (!existing || existing.columns.length === 0) {
        this.tables.set(t.name, {
          name: t.name,
          entity_id: t.id,
          columns: existing?.columns ?? [],
          description: t.description,
          fetchedAt: Date.now(),
        });
      }
    }
    this._initialized = true;
  }

  /** Ingest table schemas from an analysis response. */
  ingestFromSuggestions(suggestions: TableSuggestion[]): void {
    for (const s of suggestions) {
      // Only overwrite if we have more column data
      const existing = this.tables.get(s.name);
      if (!existing || s.relevant_columns.length > (existing.columns.length ?? 0)) {
        this.tables.set(s.name, {
          name: s.name,
          entity_id: s.entity_id,
          columns: s.relevant_columns.map(c => ({
            name: c.name,
            data_type: c.data_type,
            description: c.description,
          })),
          description: existing?.description,
          fetchedAt: Date.now(),
        });
      }
    }
  }

  /** Get all known table names (for FROM/JOIN autocomplete). */
  getTableNames(): string[] {
    this.evictStale();
    return Array.from(this.tables.keys()).sort();
  }

  /** Get table metadata by name. */
  getTable(tableName: string): CachedTable | null {
    this.evictStale();
    return this.tables.get(tableName) ?? null;
  }

  /** Get columns for a table (for dot-triggered autocomplete). */
  getColumns(tableName: string): CachedColumn[] | null {
    this.evictStale();
    const entry = this.tables.get(tableName);
    return entry && entry.columns.length > 0 ? entry.columns : null;
  }

  /**
   * Get columns for a table, fetching from API if not cached.
   * Returns cached columns immediately if available, otherwise fetches.
   * The backend accepts table name, entity ID, or canonical ID as context.
   */
  async getColumnsAsync(tableName: string): Promise<CachedColumn[]> {
    const cached = this.getColumns(tableName);
    if (cached) return cached;

    // The /fast/columns/suggest endpoint accepts table names directly,
    // so we can pass the name without needing to resolve entity_id first.
    const contextId = this.tables.get(tableName)?.entity_id || tableName;

    // Fetch columns from API
    const columns = await fetchTableColumns(contextId);
    if (columns.length === 0) return [];

    // Deduplicate by column name (same column may appear from multiple source entities)
    const seen = new Set<string>();
    const cachedColumns: CachedColumn[] = [];
    for (const c of columns) {
      if (!seen.has(c.name)) {
        seen.add(c.name);
        cachedColumns.push({
          name: c.name,
          data_type: c.data_type,
          description: c.description,
        });
      }
    }

    // Update cache
    const entry = this.tables.get(tableName);
    if (entry) {
      entry.columns = cachedColumns;
      entry.fetchedAt = Date.now();
    }

    return cachedColumns;
  }

  /** Resolve alias -> table name using detected_tables from parse result. */
  resolveAlias(alias: string, detectedTables: { name: string; alias?: string }[]): string | null {
    const match = detectedTables.find(t => t.alias === alias);
    return match ? match.name : null;
  }

  clear(): void {
    this.tables.clear();
    this._initialized = false;
  }

  private evictStale(): void {
    const now = Date.now();
    for (const [key, entry] of this.tables) {
      if (now - entry.fetchedAt > TTL_MS) {
        this.tables.delete(key);
      }
    }
  }
}

// Singleton — shared across the SQL Assistant session
export const schemaCache = new SchemaCache();
