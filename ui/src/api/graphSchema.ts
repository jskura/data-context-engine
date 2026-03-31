/**
 * Graph API schema module — fetches table and column metadata
 * from the Knowledge Graph API for autocomplete.
 */

import client from './client.ts';

export interface TableListItem {
  id: string;
  name: string;
  description?: string;
}

export interface ColumnInfo {
  canonical_id: string;
  name: string;
  table_name: string;
  data_type: string;
  description?: string;
  relevance_score: number;
  sample_values?: string[];
}

/**
 * Fetch all table names from the graph for autocomplete.
 * Uses GET /fast/tables/list which returns the full table catalog.
 */
export async function fetchAllTables(): Promise<TableListItem[]> {
  try {
    const { data } = await client.get('/fast/tables/list');
    return (data.tables ?? []).map((t: Record<string, string>) => ({
      id: t.id ?? '',
      name: t.name ?? '',
      description: t.description ?? undefined,
    }));
  } catch {
    console.warn('Failed to fetch table list for autocomplete');
    return [];
  }
}

/**
 * Fetch columns for a specific table from the graph.
 * Uses GET /fast/columns/suggest with the table entity ID.
 */
export async function fetchTableColumns(
  tableEntityId: string,
  filterKeyword?: string,
): Promise<ColumnInfo[]> {
  try {
    const params: Record<string, string> = { context: tableEntityId };
    if (filterKeyword) params.filter_keyword = filterKeyword;
    const { data } = await client.get('/fast/columns/suggest', { params });
    return (data.suggestions ?? []).map((c: Record<string, unknown>) => ({
      canonical_id: c.canonical_id ?? '',
      name: c.name ?? '',
      table_name: c.table_name ?? '',
      data_type: c.data_type ?? 'STRING',
      description: c.description ?? undefined,
      relevance_score: (c.relevance_score as number) ?? 0.5,
      sample_values: c.sample_values as string[] | undefined,
    }));
  } catch {
    console.warn(`Failed to fetch columns for ${tableEntityId}`);
    return [];
  }
}

/**
 * Search tables by name fragment. Returns matching tables with entity IDs.
 * Uses GET /fast/tables/search?q=...
 */
export async function searchTables(query: string): Promise<TableListItem[]> {
  try {
    const { data } = await client.get('/fast/tables/search', {
      params: { q: query, limit: 10 },
    });
    return (data.results ?? []).map((r: Record<string, string>) => ({
      id: r.entity_id ?? '',
      name: r.name ?? '',
      description: r.description ?? undefined,
    }));
  } catch {
    return [];
  }
}
