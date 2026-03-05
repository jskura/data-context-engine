// Regex-based SQL table extraction from partial/in-progress SQL

// Matches: FROM `project.dataset.table` alias
//          JOIN project.dataset.table AS alias
//          FROM table_name
const TABLE_REF =
  /(?:FROM|JOIN)\s+`?([a-zA-Z0-9_](?:[a-zA-Z0-9_.-]*[a-zA-Z0-9_])?)`?\s*(?:AS\s+)?([a-zA-Z_]\w*)?/gi;

/**
 * Extract table names from (possibly incomplete) SQL.
 * Returns full references (e.g., "project.dataset.customers").
 */
export function parseTables(sql: string): string[] {
  const tables: string[] = [];
  let match: RegExpExecArray | null;

  TABLE_REF.lastIndex = 0;
  while ((match = TABLE_REF.exec(sql)) !== null) {
    const fullRef = match[1];
    tables.push(fullRef);
  }

  return [...new Set(tables)];
}

/**
 * Extract the short table name (last segment).
 * "project.dataset.customers" -> "customers"
 */
export function shortName(tableRef: string): string {
  const parts = tableRef.split(".");
  return parts[parts.length - 1];
}

/**
 * Extract table aliases from SQL.
 * Returns Map<alias, fullTableRef>.
 */
export function parseAliases(sql: string): Map<string, string> {
  const aliases = new Map<string, string>();
  let match: RegExpExecArray | null;

  TABLE_REF.lastIndex = 0;
  while ((match = TABLE_REF.exec(sql)) !== null) {
    const fullRef = match[1];
    const alias = match[2];
    if (alias) {
      aliases.set(alias, fullRef);
    }
  }

  return aliases;
}
