import client from './client.ts';
import type { SqlAnalysisResponse, TableSuggestion, JoinSuggestion } from './types.ts';

export type AnalysisComponent = 'tables' | 'joins' | 'security' | 'performance' | 'disambiguation';

export async function analyzeSql(
  sql: string,
  role?: string,
  include?: AnalysisComponent[],
  dialect?: string,
): Promise<SqlAnalysisResponse> {
  const { data } = await client.post('/sql-assistant/analyze', {
    sql,
    user_role: role,
    include: include ?? ['tables', 'joins', 'security', 'performance', 'disambiguation'],
    dialect: dialect ?? 'bigquery',
  });
  return data;
}

export async function suggestTables(
  sql: string,
  role?: string,
): Promise<TableSuggestion[]> {
  const { data } = await client.post('/sql-assistant/suggest/tables', { sql, user_role: role });
  return data.tables ?? data;
}

export async function suggestJoins(
  sql: string,
  role?: string,
): Promise<JoinSuggestion[]> {
  const { data } = await client.post('/sql-assistant/suggest/joins', { sql, user_role: role });
  return data.joins ?? data;
}
