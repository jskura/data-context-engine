import type {
  TableSuggestion,
  JoinSuggestion,
  SecurityWarning,
  TermDisambiguation,
  MetricSuggestion,
} from '../api/types.ts';

export interface RewriteResult {
  /** The rewritten SQL, or null if no change was made. */
  sql: string | null;
  /** Human-readable description of what changed (for toast/tracking). */
  description: string;
}

/**
 * Preview helper: returns the proposed SQL without modifying any state.
 * Used by expanded cards to show a before/after diff.
 */
export function previewRewrite(currentSql: string, rewrite: RewriteResult): { before: string; after: string } | null {
  if (!rewrite.sql) return null;
  return { before: currentSql, after: rewrite.sql };
}

/** Insert a table as FROM or JOIN clause. */
export function insertTable(sql: string, suggestion: TableSuggestion): RewriteResult {
  const table = suggestion.name;

  // No-op if table already referenced
  if (tableExistsInSql(sql, table)) {
    return { sql: null, description: `${table} is already in the query` };
  }

  const hasFrom = /\bFROM\b/i.test(sql);

  if (!hasFrom) {
    // Append FROM clause
    const trimmed = sql.trimEnd();
    return {
      sql: `${trimmed}\nFROM ${table}`,
      description: `Added FROM ${table}`,
    };
  }

  // Insert JOIN after the last FROM/JOIN block
  const insertPos = findLastFromJoinEnd(sql);
  const before = sql.slice(0, insertPos);
  const after = sql.slice(insertPos);
  return {
    sql: `${before}\nJOIN ${table}${after}`,
    description: `Added JOIN ${table}`,
  };
}

/** Insert a join condition. */
export function insertJoin(sql: string, suggestion: JoinSuggestion): RewriteResult {
  const snippet = suggestion.sql_snippet.trim();

  // Check if the right table already has this join condition
  if (sql.includes(suggestion.join_condition)) {
    return { sql: null, description: 'Join condition already exists' };
  }

  // If the right table exists as a bare JOIN (no ON), append ON condition
  const bareJoinPattern = new RegExp(
    `(JOIN\\s+${escapeRegex(suggestion.right_table)}\\s*(?:AS\\s+\\w+\\s*)?)(?!.*\\bON\\b)`,
    'i',
  );
  const bareMatch = sql.match(bareJoinPattern);
  if (bareMatch && bareMatch.index != null) {
    const end = bareMatch.index + bareMatch[0].length;
    const before = sql.slice(0, end);
    const after = sql.slice(end);
    return {
      sql: `${before} ON ${suggestion.join_condition}${after}`,
      description: `Added ON ${suggestion.join_condition}`,
    };
  }

  // Otherwise append the full snippet
  const insertPos = findLastFromJoinEnd(sql);
  const before = sql.slice(0, insertPos);
  const after = sql.slice(insertPos);
  return {
    sql: `${before}\n${snippet}${after}`,
    description: `Added join: ${suggestion.left_table} → ${suggestion.right_table}`,
  };
}

/** Apply a security auto-fix (column replacement). */
export function applySecurityFix(sql: string, warning: SecurityWarning): RewriteResult {
  if (!warning.auto_fix_sql) {
    return { sql: null, description: 'No auto-fix available' };
  }

  // Replace column references (word-boundary match)
  const pattern = new RegExp(`\\b${escapeRegex(warning.column)}\\b`, 'g');
  const newSql = sql.replace(pattern, warning.auto_fix_sql);

  if (newSql === sql) {
    return { sql: null, description: `Column ${warning.column} not found in query` };
  }

  return {
    sql: newSql,
    description: `Masked ${warning.column} (${warning.tag})`,
  };
}

/** Apply a term disambiguation replacement. */
export function applyTermReplacement(
  sql: string,
  term: string,
  interpretation: TermDisambiguation['interpretations'][0],
): RewriteResult {
  // Look for the term as a column reference
  const pattern = new RegExp(`\\b${escapeRegex(term)}\\b`);
  const match = sql.match(pattern);

  if (!match) {
    return { sql: null, description: `Term "${term}" not found in query` };
  }

  // Replace first occurrence only
  const newSql = sql.replace(pattern, `${interpretation.label} /* ${term} */`);
  return {
    sql: newSql,
    description: `Resolved "${term}" → ${interpretation.label}`,
  };
}

/** Insert a metric expression into the SELECT clause. */
export function insertMetric(sql: string, metric: MetricSuggestion): RewriteResult {
  const expr = `${metric.sql_snippet} AS ${metric.name}`;

  // Check if metric is already in the query
  if (sql.toLowerCase().includes(metric.sql_snippet.toLowerCase())) {
    return { sql: null, description: `${metric.label} is already in the query` };
  }

  // Find SELECT clause
  const selectMatch = sql.match(/\bSELECT\b/i);
  if (!selectMatch || selectMatch.index == null) {
    // No SELECT — prepend one
    return {
      sql: `SELECT\n  ${expr}\n${sql}`,
      description: `Added ${metric.label}`,
    };
  }

  // If SELECT *, replace it
  const selectStarMatch = sql.match(/\bSELECT\s+\*/i);
  if (selectStarMatch && selectStarMatch.index != null) {
    const newSql = sql.replace(/\bSELECT\s+\*/i, `SELECT\n  ${expr}`);
    return {
      sql: newSql,
      description: `Replaced SELECT * with ${metric.label}`,
    };
  }

  // Find where to insert: after SELECT keyword, before FROM
  const fromMatch = sql.match(/\bFROM\b/i);
  if (fromMatch && fromMatch.index != null) {
    // Insert before FROM, after the last column
    const beforeFrom = sql.slice(0, fromMatch.index).trimEnd();
    const afterFrom = sql.slice(fromMatch.index);
    return {
      sql: `${beforeFrom},\n  ${expr}\n${afterFrom}`,
      description: `Added ${metric.label} to SELECT`,
    };
  }

  // No FROM clause — append after SELECT columns
  const trimmed = sql.trimEnd();
  return {
    sql: `${trimmed},\n  ${expr}`,
    description: `Added ${metric.label} to SELECT`,
  };
}

// --- Helpers ---

function tableExistsInSql(sql: string, table: string): boolean {
  const pattern = new RegExp(`\\b${escapeRegex(table)}\\b`, 'i');
  return pattern.test(sql);
}

/**
 * Find the character position where the FROM/JOIN block ends.
 * This is the position right before WHERE, GROUP BY, HAVING, ORDER BY, LIMIT, UNION,
 * or end of string — whichever comes first.
 */
function findLastFromJoinEnd(sql: string): number {
  const clauses = /\b(WHERE|GROUP\s+BY|HAVING|ORDER\s+BY|LIMIT|UNION|EXCEPT|INTERSECT)\b/i;
  const match = sql.match(clauses);
  if (match && match.index != null) {
    return match.index;
  }
  return sql.length;
}

function escapeRegex(str: string): string {
  return str.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
}
