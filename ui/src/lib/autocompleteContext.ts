export type AutocompleteMode =
  | { type: 'table' }                               // After FROM/JOIN — suggest table names
  | { type: 'column'; table: string }               // After "alias." — suggest columns
  | { type: 'join_condition'; left: string; right: string }  // After ON — suggest join conditions
  | { type: 'none' };                               // No autocomplete context

/**
 * Determine autocomplete mode from SQL text and cursor position.
 * Looks backward from cursor to find the most recent trigger keyword.
 */
export function detectAutocompleteContext(sql: string, cursorPos: number): AutocompleteMode {
  const before = sql.slice(0, cursorPos);

  // Check for dot-trigger: "alias." -> column suggestions
  const dotMatch = before.match(/(\w+)\.\s*$/);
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
