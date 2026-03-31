export type AutocompleteMode =
  | { type: 'table' }                               // After FROM/JOIN — suggest table names
  | { type: 'column'; table: string }               // After "alias." — suggest columns
  | { type: 'select_column'; tables: string[] }     // In SELECT clause — suggest columns from all tables
  | { type: 'join_condition'; left: string; right: string }  // After ON — suggest join conditions
  | { type: 'none' };                               // No autocomplete context

/**
 * Extract table names and aliases referenced in FROM/JOIN clauses.
 */
export function extractReferencedTables(sql: string): { name: string; alias?: string }[] {
  const tables: { name: string; alias?: string }[] = [];
  // Match FROM table [alias] and JOIN table [alias]
  const pattern = /\b(?:FROM|JOIN)\s+(\w+)(?:\s+(?:AS\s+)?(\w+))?/gi;
  let m;
  while ((m = pattern.exec(sql)) !== null) {
    const name = m[1];
    const alias = m[2];
    // Skip SQL keywords that might be mismatched
    if (/^(ON|WHERE|AND|OR|SET|LEFT|RIGHT|INNER|OUTER|FULL|CROSS|NATURAL|USING|SELECT)$/i.test(alias ?? '')) {
      tables.push({ name });
    } else {
      tables.push({ name, alias: alias || undefined });
    }
  }
  return tables;
}

/**
 * Determine autocomplete mode from SQL text and cursor position.
 * Looks backward from cursor to find the most recent trigger keyword.
 */
export function detectAutocompleteContext(sql: string, cursorPos: number): AutocompleteMode {
  const before = sql.slice(0, cursorPos);

  // Check for dot-trigger: "alias." -> column suggestions
  const dotMatch = before.match(/(\w+)\.\s*(\w*)$/);
  if (dotMatch) {
    return { type: 'column', table: dotMatch[1] };
  }

  // Check for FROM/JOIN trigger (with optional partial table name)
  const fromJoinMatch = before.match(/\b(?:FROM|JOIN)\s+(\w*)$/i);
  if (fromJoinMatch) {
    return { type: 'table' };
  }

  // Check for ON trigger
  const onMatch = before.match(/\bJOIN\s+(\w+)\s+.*?\bON\s+$/i);
  if (onMatch) {
    // Need to find the left table — look for FROM or previous JOIN
    const leftMatch = before.match(/\bFROM\s+(\w+)/i);
    return {
      type: 'join_condition',
      left: leftMatch ? leftMatch[1] : '',
      right: onMatch[1],
    };
  }

  // Check for SELECT-context: cursor is in SELECT clause with tables in FROM
  // Detect if we're between SELECT and FROM with a partial word
  const selectMatch = before.match(/\bSELECT\b/i);
  const fromMatch = before.match(/\bFROM\b/i);
  if (selectMatch && !fromMatch) {
    // We're in the SELECT clause — check if there are tables in the full SQL
    const tables = extractReferencedTables(sql);
    if (tables.length > 0) {
      // Only trigger if user is typing a word (not after a comma or space only)
      const partialMatch = before.match(/(?:,\s*|\bSELECT\s+)(\w+)$/i);
      if (partialMatch && partialMatch[1].length >= 1) {
        return { type: 'select_column', tables: tables.map(t => t.name) };
      }
    }
  }

  return { type: 'none' };
}

/**
 * Extract the partial text the user has typed after the trigger.
 * Used for client-side fuzzy filtering.
 * E.g., "FROM fct_" -> "fct_"
 */
export function extractPartialInput(sql: string, cursorPos: number): string {
  const before = sql.slice(0, cursorPos);
  const match = before.match(/(\w*)$/);
  return match ? match[1] : '';
}
