import type { TableSuggestion } from '../api/types.ts';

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
  fetchedAt: number;    // Date.now()
}

/** TTL for cached entries (10 minutes). */
const TTL_MS = 10 * 60 * 1000;

class SchemaCache {
  private tables = new Map<string, CachedTable>();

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

  /** Get columns for a table (for dot-triggered autocomplete). */
  getColumns(tableName: string): CachedColumn[] | null {
    this.evictStale();
    const entry = this.tables.get(tableName);
    return entry ? entry.columns : null;
  }

  /** Resolve alias -> table name using detected_tables from parse result. */
  resolveAlias(alias: string, detectedTables: { name: string; alias?: string }[]): string | null {
    const match = detectedTables.find(t => t.alias === alias);
    return match ? match.name : null;
  }

  clear(): void {
    this.tables.clear();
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
