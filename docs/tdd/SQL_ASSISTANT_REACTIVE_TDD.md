# SQL Assistant Reactive Redesign — Technical Design Document

**Version**: 2.0
**Date**: 2026-02-09
**Status**: Draft v2 — Post-Critical Analysis
**PRD**: `docs/design/SQL_ASSISTANT_REACTIVE_PRD.md`
**Scope**: UI-only changes in `ui/src/`

---

## Context

The SQL Assistant (`ui/src/pages/DemoSqlAssistant.tsx`) currently uses a click-to-analyze model with tabbed results. This TDD specifies the implementation of a reactive, always-on assistant with stacked recommendations, schema autocomplete, and click-to-apply actions.

**Current state**: 7 components in `ui/src/components/demos/sql-assistant/`, 1 API module, manual "Analyze" button, 5-tab result panel.
**Target state**: Tiered debounced auto-analysis, stacked recommendation panel, autocomplete popup in editor, button-to-apply with preview on all recommendation types.

**Backend**: Unchanged. All existing endpoints (`/sql-assistant/analyze`, `/suggest/tables`, `/suggest/joins`, `/analyze/sql`) are sufficient.

---

## Implementation Sequence

Execute phases sequentially. Within each phase, follow this order:
1. Add TypeScript types to `ui/src/api/types.ts`
2. Create/modify utility modules in `ui/src/lib/`
3. Create/modify hooks in `ui/src/hooks/`
4. Build components (shared first, then page-specific)
5. Wire into page component
6. Verify with `npx tsc --noEmit && npx vite build`

### Phase Breakdown

| Phase | Name | Deliverables |
|-------|------|-------------|
| **P1** | Reactive Analysis Engine | `useReactiveAnalysis` hook, API module updates |
| **P2** | Stacked Recommendation Layout | `RecommendationStack`, `RecommendationSection`, page rewire |
| **P3** | Actionable Cards (Click/Double-Click) | `RecommendationCard` variants, `QueryRewriter` module |
| **P4** | Schema Autocomplete | `SchemaCache`, `SchemaAutocomplete`, editor integration |

---

# PHASE 1: Reactive Analysis Engine

## P1.1 — API Module Updates

**File**: `ui/src/api/sqlAssistant.ts`

Add `AbortSignal` support to the existing `analyzeSql` function and add a new `parseSql` function for lightweight mode.

```typescript
import client from './client.ts';
import type { SqlAnalysisResponse, TableSuggestion, JoinSuggestion } from './types.ts';

export type AnalysisComponent = 'tables' | 'joins' | 'security' | 'performance' | 'disambiguation';

export async function analyzeSql(
  sql: string,
  role?: string,
  include?: AnalysisComponent[],
  dialect?: string,
  signal?: AbortSignal,               // NEW: abort support
): Promise<SqlAnalysisResponse> {
  const { data } = await client.post('/sql-assistant/analyze', {
    sql,
    user_role: role,
    include: include ?? ['tables', 'joins', 'security', 'performance', 'disambiguation'],
    dialect: dialect ?? 'bigquery',
  }, { signal });                      // NEW: pass signal to axios
  return data;
}

/** Lightweight SQL parse — no suggestions, no security, just structure. */
export async function parseSql(
  sql: string,
  cursorPosition?: number,
  dialect?: string,
  signal?: AbortSignal,
): Promise<SqlParseResult> {
  const { data } = await client.post('/sql-assistant/analyze/sql', {
    sql,
    cursor_position: cursorPosition,
    dialect: dialect ?? 'bigquery',
  }, { signal });
  return data;
}

export async function suggestTables(
  sql: string,
  role?: string,
  signal?: AbortSignal,               // NEW
): Promise<TableSuggestion[]> {
  const { data } = await client.post('/sql-assistant/suggest/tables',
    { sql, user_role: role },
    { signal },
  );
  return data.tables ?? data;
}

export async function suggestJoins(
  sql: string,
  role?: string,
  signal?: AbortSignal,               // NEW
): Promise<JoinSuggestion[]> {
  const { data } = await client.post('/sql-assistant/suggest/joins',
    { sql, user_role: role },
    { signal },
  );
  return data.joins ?? data;
}
```

## P1.2 — New Types

**File**: `ui/src/api/types.ts` — append after the existing SQL Assistant types block:

```typescript
// --- SQL Parse Result (lightweight, from /analyze/sql) ---
export interface DetectedTable {
  name: string;
  alias?: string;
  fully_qualified?: string;
  schema?: string;
}

export interface DetectedColumn {
  name: string;
  table_ref?: string;
  resolved_table?: string;
}

export interface IncompleteClause {
  type: string;        // "SELECT" | "FROM" | "JOIN_ON" | "WHERE" | "GROUP_BY" etc.
  position: number;
  context: string;
}

export interface SqlSyntaxError {
  message: string;
  position?: number;
  line?: number;
  column?: number;
}

export interface SqlParseResult {
  detected_tables: DetectedTable[];
  detected_columns: DetectedColumn[];
  incomplete_clauses: IncompleteClause[];
  ambiguous_terms: string[];
  syntax_errors: SqlSyntaxError[];
  is_valid: boolean;
}
```

## P1.3 — Reactive Analysis Hook

**File**: `ui/src/hooks/useReactiveAnalysis.ts`

This is the core engine. It debounces SQL changes, cancels in-flight requests, and manages the analysis lifecycle.

```typescript
import { useState, useRef, useCallback, useEffect } from 'react';
import { analyzeSql } from '../api/sqlAssistant.ts';
import type { AnalysisComponent } from '../api/sqlAssistant.ts';
import type { SqlAnalysisResponse } from '../api/types.ts';

/** Fast tier: tables + joins only. Fires quickly for most actionable suggestions. */
const FAST_DEBOUNCE_MS = 300;
const FAST_COMPONENTS: AnalysisComponent[] = ['tables', 'joins'];

/** Full tier: all 5 components. Fires after a longer pause. */
const FULL_DEBOUNCE_MS = 800;
const FULL_COMPONENTS: AnalysisComponent[] = ['tables', 'joins', 'security', 'performance', 'disambiguation'];

/** Hard timeout: abort requests that take longer than this. */
const TIMEOUT_MS = 3000;

/** Minimum SQL length before triggering analysis (avoid noise). */
const MIN_SQL_LENGTH = 8;

export interface ReactiveAnalysisState {
  /** Most recent successful analysis result. Persists across loading states. */
  result: SqlAnalysisResponse | null;
  /** True while a request is in-flight. */
  analyzing: boolean;
  /** Error message from most recent failed request. Clears on next success. */
  error: string | null;
  /** Number of analyses completed this session (for tracking). */
  analysisCount: number;
}

export interface UseReactiveAnalysisReturn extends ReactiveAnalysisState {
  /** Force an immediate full analysis (bypasses debounce). */
  analyzeNow: () => void;
}

export function useReactiveAnalysis(
  sql: string,
  role: string | undefined,
): UseReactiveAnalysisReturn {
  const [state, setState] = useState<ReactiveAnalysisState>({
    result: null,
    analyzing: false,
    error: null,
    analysisCount: 0,
  });

  const abortRef = useRef<AbortController | null>(null);
  const fastTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const fullTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const sqlRef = useRef(sql);
  sqlRef.current = sql;

  const fireAnalysis = useCallback(async (components: AnalysisComponent[]) => {
    const currentSql = sqlRef.current;

    // Don't analyze trivially short SQL
    if (currentSql.trim().length < MIN_SQL_LENGTH) {
      return;
    }

    // Abort any in-flight request
    if (abortRef.current) {
      abortRef.current.abort();
    }

    const controller = new AbortController();
    abortRef.current = controller;

    // Hard timeout safety
    const timeout = setTimeout(() => controller.abort(), TIMEOUT_MS);

    setState(prev => ({ ...prev, analyzing: true }));

    try {
      const data = await analyzeSql(currentSql, role, components, 'bigquery', controller.signal);

      // Only apply if this is still the latest request (sql hasn't changed)
      if (sqlRef.current === currentSql) {
        setState(prev => ({
          // Merge: fast-tier result keeps previous security/perf/terms,
          // full-tier result overwrites everything
          result: components.length < FULL_COMPONENTS.length
            ? { ...prev.result, ...data }   // Fast tier: merge into existing
            : data,                          // Full tier: replace all
          analyzing: false,
          error: null,
          analysisCount: prev.analysisCount + 1,
        }));
      }
    } catch (err: unknown) {
      // Ignore abort errors (expected when cancelled)
      if (err instanceof Error && err.name === 'AbortError') return;
      if (err instanceof Error && err.name === 'CanceledError') return;

      setState(prev => ({
        ...prev,
        analyzing: false,
        error: err instanceof Error ? err.message : 'Analysis failed',
        // Keep previous result visible on error
      }));
    } finally {
      clearTimeout(timeout);
      if (abortRef.current === controller) {
        abortRef.current = null;
      }
    }
  }, [role]);

  // Tiered debounce: reset both timers on every sql change
  useEffect(() => {
    // Clear existing timers
    if (fastTimerRef.current) clearTimeout(fastTimerRef.current);
    if (fullTimerRef.current) clearTimeout(fullTimerRef.current);

    // Fast tier (tables + joins) — fires after 300ms
    fastTimerRef.current = setTimeout(() => fireAnalysis(FAST_COMPONENTS), FAST_DEBOUNCE_MS);

    // Full tier (all components) — fires after 800ms
    fullTimerRef.current = setTimeout(() => fireAnalysis(FULL_COMPONENTS), FULL_DEBOUNCE_MS);

    return () => {
      if (fastTimerRef.current) clearTimeout(fastTimerRef.current);
      if (fullTimerRef.current) clearTimeout(fullTimerRef.current);
    };
  }, [sql, fireAnalysis]);

  // Cleanup on unmount
  useEffect(() => {
    return () => {
      if (abortRef.current) abortRef.current.abort();
      if (fastTimerRef.current) clearTimeout(fastTimerRef.current);
      if (fullTimerRef.current) clearTimeout(fullTimerRef.current);
    };
  }, []);

  const analyzeNow = useCallback(() => {
    if (fastTimerRef.current) clearTimeout(fastTimerRef.current);
    if (fullTimerRef.current) clearTimeout(fullTimerRef.current);
    fireAnalysis(FULL_COMPONENTS);
  }, [fireAnalysis]);

  return { ...state, analyzeNow };
}
```

### Design Decisions — P1

| Decision | Rationale |
|----------|-----------|
| **Tiered debounce (300ms fast / 800ms full)** | Tables+joins appear within ~500ms (most useful). Security/perf/terms arrive within ~1s. User never waits for the slowest component. |
| **Fast-tier merges, full-tier replaces** | Fast response preserves previous security/perf/terms results (stale-while-revalidate). Full response overwrites everything with fresh data. |
| **Cancel-and-replace** (single in-flight) | Simplest model. Only the most recent SQL matters. Avoids out-of-order response bugs. Note: fast-tier request is aborted when full-tier fires — this is intentional (full tier is a superset). |
| **TIMEOUT_MS = 3000** | 3s is the hard limit. If backend takes longer, something is wrong. Original 5s was too generous. |
| **Keep last result on error** | User sees stale-but-useful results rather than empty panel during transient failures. |
| **MIN_SQL_LENGTH = 8** | Avoids firing on `SELECT`, `SEL`, etc. — meaningless analysis. `SELECT *` (8 chars) is the threshold. |
| **AbortController per request** | Native browser API. Axios respects `signal` option. No library dependency. |
| **sqlRef + staleness check** | Prevents a slow response from overwriting a newer analysis. The `sqlRef.current === currentSql` guard handles this. |

---

# PHASE 2: Stacked Recommendation Layout

## P2.1 — RecommendationSection Component

A generic collapsible section wrapper used by the stack.

**File**: `ui/src/components/demos/sql-assistant/RecommendationSection.tsx`

```typescript
import { useState, useEffect, useRef } from 'react';
import { ChevronDown } from 'lucide-react';

/**
 * Static class lookup — avoids Tailwind JIT purging dynamic classes.
 * Tailwind cannot detect `border-l-${var}` at build time.
 * Every class string here is a full literal that Tailwind can see.
 */
const ACCENT_CLASSES = {
  security:    { border: 'border-l-red-500',    text: 'text-red-500',    bg: 'bg-red-500/10' },
  tables:      { border: 'border-l-blue-500',   text: 'text-blue-500',   bg: 'bg-blue-500/10' },
  joins:       { border: 'border-l-purple-500', text: 'text-purple-500', bg: 'bg-purple-500/10' },
  performance: { border: 'border-l-amber-500',  text: 'text-amber-500',  bg: 'bg-amber-500/10' },
  terms:       { border: 'border-l-teal-500',   text: 'text-teal-500',   bg: 'bg-teal-500/10' },
} as const;

type SectionId = keyof typeof ACCENT_CLASSES;

interface RecommendationSectionProps {
  id: SectionId;
  title: string;
  count: number;
  icon: React.ReactNode;
  children: React.ReactNode;
  defaultExpanded?: boolean;
}

export default function RecommendationSection({
  id,
  title,
  count,
  icon,
  children,
  defaultExpanded = true,
}: RecommendationSectionProps) {
  const [expanded, setExpanded] = useState(defaultExpanded);
  const prevCountRef = useRef(count);
  const accent = ACCENT_CLASSES[id];

  // Auto-expand when new results arrive (0 → N transition)
  useEffect(() => {
    if (prevCountRef.current === 0 && count > 0) {
      setExpanded(true);
    }
    prevCountRef.current = count;
  }, [count]);

  return (
    <div
      className={`rounded-lg border border-[var(--border)] overflow-hidden transition-all duration-200 ${
        count > 0 ? `border-l-2 ${accent.border}` : ''
      }`}
    >
      {/* Header (always visible) */}
      <button
        onClick={() => setExpanded(!expanded)}
        className="w-full flex items-center justify-between px-3 py-2 bg-[var(--bg-surface)] hover:bg-[var(--bg-card)] transition-colors"
      >
        <div className="flex items-center gap-2">
          <span className={accent.text}>{icon}</span>
          <span className="text-sm font-medium text-[var(--text-primary)]">{title}</span>
          <span className={`px-1.5 py-0.5 rounded-full ${accent.bg} ${accent.text} text-[10px] font-mono`}>
            {count}
          </span>
        </div>
        <ChevronDown
          size={14}
          className={`text-[var(--text-muted)] transition-transform duration-200 ${expanded ? '' : '-rotate-90'}`}
        />
      </button>

      {/* Content (collapsible) */}
      {expanded && (
        <div className="px-3 pb-3 pt-1 space-y-2">
          {children}
        </div>
      )}
    </div>
  );
}
```

## P2.2 — RecommendationStack Component

Orchestrates the 5 sections in priority order. Hides empty sections.

**File**: `ui/src/components/demos/sql-assistant/RecommendationStack.tsx`

```typescript
import { ShieldAlert, Table2, GitBranch, Gauge, HelpCircle } from 'lucide-react';
import RecommendationSection from './RecommendationSection.tsx';
import type {
  SqlAnalysisResponse,
  TableSuggestion,
  JoinSuggestion,
  SecurityWarning,
  PerformanceWarning,
  TermDisambiguation,
} from '../../../api/types.ts';

interface RecommendationStackProps {
  result: SqlAnalysisResponse | null;
  analyzing: boolean;
  /** Current SQL text — passed to cards for preview diffs. */
  currentSql: string;
  onAcceptTable: (suggestion: TableSuggestion) => void;
  onAcceptJoin: (suggestion: JoinSuggestion) => void;
  onApplySecurityFix: (warning: SecurityWarning) => void;
  onApplyPerfFix: (warning: PerformanceWarning) => void;
  onSelectTerm: (term: string, interpretation: TermDisambiguation['interpretations'][0]) => void;
}

export default function RecommendationStack({
  result,
  analyzing,
  onAcceptTable,
  onAcceptJoin,
  onApplySecurityFix,
  onApplyPerfFix,
  onSelectTerm,
}: RecommendationStackProps) {
  const security = result?.security ?? [];
  const tables = result?.tables ?? [];
  const joins = result?.joins ?? [];
  const performance = result?.performance ?? [];
  const terms = result?.disambiguation ?? [];

  const hasAnyResults = security.length + tables.length + joins.length + performance.length + terms.length > 0;

  return (
    <div className="h-full flex flex-col">
      {/* Subtle analyzing indicator */}
      <div className="h-0.5 bg-[var(--bg-card)]">
        {analyzing && (
          <div className="h-full bg-blue-500/60 animate-pulse" />
        )}
      </div>

      <div className="flex-1 overflow-y-auto p-3 space-y-3">
        {!hasAnyResults && !analyzing && (
          <div className="text-center py-12 text-[var(--text-muted)]">
            <p className="text-sm">Start typing to see suggestions</p>
          </div>
        )}

        {/* Priority order: Security → Tables → Joins → Performance → Terms */}
        {/* Empty sections are not rendered */}

        {security.length > 0 && (
          <RecommendationSection id="security" title="Security Warnings" count={security.length} icon={<ShieldAlert size={14} />}>
            {security.map((w, i) => (
              <SecurityCard key={i} warning={w} onApply={onApplySecurityFix} />
            ))}
          </RecommendationSection>
        )}

        {tables.length > 0 && (
          <RecommendationSection id="tables" title="Table Suggestions" count={tables.length} icon={<Table2 size={14} />}>
            {tables.map((s, i) => (
              <TableCard key={i} suggestion={s} onAccept={onAcceptTable} />
            ))}
          </RecommendationSection>
        )}

        {joins.length > 0 && (
          <RecommendationSection id="joins" title="Join Paths" count={joins.length} icon={<GitBranch size={14} />}>
            {joins.map((j, i) => (
              <JoinCard key={i} suggestion={j} onAccept={onAcceptJoin} />
            ))}
          </RecommendationSection>
        )}

        {performance.length > 0 && (
          <RecommendationSection id="performance" title="Performance" count={performance.length} icon={<Gauge size={14} />}>
            {performance.map((p, i) => (
              <PerformanceCard key={i} warning={p} onApply={onApplyPerfFix} />
            ))}
          </RecommendationSection>
        )}

        {terms.length > 0 && (
          <RecommendationSection id="terms" title="Disambiguation" count={terms.length} icon={<HelpCircle size={14} />}>
            {terms.map((d, i) => (
              <TermCard key={i} disambiguation={d} onSelect={onSelectTerm} />
            ))}
          </RecommendationSection>
        )}
      </div>
    </div>
  );
}
```

**Note**: `SecurityCard`, `TableCard`, `JoinCard`, `PerformanceCard`, `TermCard` are defined in Phase 3 (P3.1). During Phase 2 implementation, use the existing components as inline placeholders.

## P2.3 — Page Rewire

**File**: `ui/src/pages/DemoSqlAssistant.tsx`

Replace the tabbed layout and manual analyze button with the reactive engine and stacked layout.

Key changes:
1. **Remove**: `activeTab` state, `tabs` array, tab bar JSX, `AnalysisControls` import and usage.
2. **Remove**: `handleAnalyze` callback (replaced by reactive hook).
3. **Add**: `useReactiveAnalysis(sql, role)` hook call.
4. **Replace**: Right-column tab panel with `<RecommendationStack>`.
5. **Keep**: All `handleAccept*` callbacks, `FeedbackBar`, example chips, `SqlEditor`.

Skeleton of the new page:

```typescript
export default function DemoSqlAssistant() {
  const { role } = useRole();
  const sessionId = useRef(crypto.randomUUID());
  const [sql, setSql] = useState('');

  // Reactive analysis replaces manual handleAnalyze (tiered: 300ms fast, 800ms full)
  const { result, analyzing, error } = useReactiveAnalysis(sql, role);

  // ... existing handleAcceptTable, handleAcceptJoin, handleApplySecurityFix, handleDisambiguationSelect ...

  return (
    <div className="p-6 max-w-7xl mx-auto space-y-6">
      <h1 className="text-2xl font-bold text-[var(--text-primary)]">SQL Assistant</h1>

      {/* Example chips (unchanged) */}

      {/* Split pane: editor + stacked recommendations */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div>
          <SqlEditor value={sql} onChange={setSql} placeholder="Write your SQL query here..." />
        </div>

        <div className="rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] overflow-hidden max-h-[600px]">
          <RecommendationStack
            result={filteredResult}
            analyzing={analyzing}
            currentSql={sql}
            onAcceptTable={handleAcceptTable}
            onAcceptJoin={handleAcceptJoin}
            onApplySecurityFix={handleApplySecurityFix}
            onApplyPerfFix={handleApplyPerfFix}
            onSelectTerm={handleDisambiguationSelect}
          />
        </div>
      </div>

      {error && (
        <div className="rounded-lg border border-red-500/30 bg-red-500/5 p-2 text-xs text-red-400">
          {error}
        </div>
      )}

      {result && <FeedbackBar ... />}
    </div>
  );
}
```

---

# PHASE 3: Actionable Recommendation Cards

## P3.1 — Query Rewrite Engine

**File**: `ui/src/lib/queryRewriter.ts`

Pure functions, no React. Every function takes the current SQL string and returns a `RewriteResult` (proposed SQL or null for no-op). All functions are usable in **preview mode** — the caller decides whether to apply the result to state.

**Known limitations (flat query only):** The rewriter uses regex on raw SQL strings. It will produce incorrect results on subqueries, CTEs, and string literals containing SQL keywords. Phase 1 accepts this — the preview step catches errors before the user commits. Phase 2+ should use the backend's `SqlParseResult.incomplete_clauses[].position` for insertion points.

```typescript
import type {
  TableSuggestion,
  JoinSuggestion,
  SecurityWarning,
  PerformanceWarning,
  TermDisambiguation,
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

  const upper = sql.toUpperCase();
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

  // Replace first occurrence only (in SELECT context, the ambiguous column name)
  // For now, simple replacement. entity_id carries the resolved info.
  const newSql = sql.replace(pattern, `${interpretation.label} /* ${term} */`);
  return {
    sql: newSql,
    description: `Resolved "${term}" → ${interpretation.label}`,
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
```

## P3.2 — Recommendation Card Components

Each card type is a separate component that handles collapsed (summary) and expanded (detail + preview) states. The `[Add]`/`[Apply]` button is the primary apply action. Double-click on the card body is an optional shortcut that calls the same handler.

### TableCard

**File**: `ui/src/components/demos/sql-assistant/cards/TableCard.tsx`

```typescript
import { useState, useMemo } from 'react';
import { Plus, Check } from 'lucide-react';
import { insertTable, previewRewrite } from '../../../../lib/queryRewriter.ts';
import type { TableSuggestion } from '../../../../api/types.ts';

interface TableCardProps {
  suggestion: TableSuggestion;
  /** Current SQL text — needed for preview diff. */
  currentSql: string;
  onAccept: (suggestion: TableSuggestion) => void;
}

export default function TableCard({ suggestion, currentSql, onAccept }: TableCardProps) {
  const [expanded, setExpanded] = useState(false);
  const [applied, setApplied] = useState(false);

  const confColor = suggestion.confidence >= 0.8 ? 'text-green-400'
    : suggestion.confidence >= 0.5 ? 'text-amber-400' : 'text-red-400';

  // Compute preview lazily when expanded
  const preview = useMemo(() => {
    if (!expanded) return null;
    const rewrite = insertTable(currentSql, suggestion);
    return previewRewrite(currentSql, rewrite);
  }, [expanded, currentSql, suggestion]);

  const handleApply = () => {
    if (applied) return;
    onAccept(suggestion);
    setApplied(true);
    setTimeout(() => setApplied(false), 5000); // Match suppression TTL
  };

  return (
    <div
      className={`rounded-lg border border-[var(--border)] bg-[var(--bg-card)] p-2.5 cursor-pointer transition-all duration-150 hover:border-blue-500/30 ${
        applied ? 'opacity-50' : ''
      }`}
      onClick={() => setExpanded(!expanded)}
      onDoubleClick={(e) => { e.stopPropagation(); handleApply(); }}
    >
      {/* Summary row (always visible) */}
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <span className="font-mono text-sm font-medium text-[var(--text-primary)]">
            {suggestion.name}
          </span>
          <span className={`text-xs font-mono ${confColor}`}>
            {suggestion.confidence.toFixed(2)}
          </span>
        </div>
        {/* PRIMARY apply action — the button */}
        <button
          onClick={(e) => { e.stopPropagation(); handleApply(); }}
          className="flex items-center gap-1 px-2 py-0.5 rounded text-xs bg-blue-500/10 text-blue-400 hover:bg-blue-500/20"
        >
          {applied ? <Check size={12} /> : <Plus size={12} />}
          {applied ? 'Added' : 'Add'}
        </button>
      </div>

      {/* Expanded detail (on click) */}
      {expanded && (
        <div className="mt-2 pt-2 border-t border-[var(--border)] space-y-1.5">
          {suggestion.reasons.length > 0 && (
            <p className="text-xs text-[var(--text-muted)]">
              Why: {suggestion.reasons.join(', ')}
            </p>
          )}
          {suggestion.relevant_columns.length > 0 && (
            <div className="space-y-0.5">
              <p className="text-[10px] text-[var(--text-muted)] uppercase tracking-wider">Columns</p>
              <div className="flex flex-wrap gap-1">
                {suggestion.relevant_columns.map((col, i) => (
                  <span key={i} className="px-1.5 py-0.5 rounded bg-[var(--bg-surface)] text-[10px] text-[var(--text-muted)] font-mono">
                    {col.name}: {col.data_type}
                  </span>
                ))}
              </div>
            </div>
          )}
          {/* Preview diff — shows proposed SQL change */}
          {preview && (
            <div className="mt-1.5 rounded bg-[var(--bg-surface)] p-2 font-mono text-[10px] leading-relaxed">
              <p className="text-[var(--text-muted)] line-through">{preview.before.split('\n').slice(-2).join('\n')}</p>
              <p className="text-green-400">{preview.after.split('\n').slice(-2).join('\n')}</p>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
```

### SecurityCard, JoinCard, PerformanceCard, TermCard

Follow identical pattern — summary row + expanded detail with preview diff + button apply. Each uses the corresponding `queryRewriter` function and receives `currentSql` as a prop. Full code omitted for brevity but follows the same structure:

| Card | Summary | Expanded Detail | Double-Click Action |
|------|---------|----------------|-------------------|
| `SecurityCard` | `table.column` + severity badge | Description, remediation, auto-fix preview diff | `applySecurityFix()` |
| `JoinCard` | `left → right` + source badge (FK/Usage/Inferred) | SQL snippet, confidence, explanation | `insertJoin()` |
| `PerformanceCard` | Warning type + severity | Description, suggestion, estimated cost | Apply suggestion (where applicable) |
| `TermCard` | `"term" → N interpretations` | List of interpretations with confidence, role-default badge | `applyTermReplacement()` for selected interpretation |

### Card file locations

```
ui/src/components/demos/sql-assistant/cards/
  TableCard.tsx
  JoinCard.tsx
  SecurityCard.tsx
  PerformanceCard.tsx
  TermCard.tsx
  index.ts            // barrel export
```

## P3.3 — Wiring Apply Actions in the Page

The page adds three new pieces of state to support undo, suppression, and preview:

```typescript
export default function DemoSqlAssistant() {
  const [sql, setSql] = useState('');

  // Undo stack: push pre-rewrite SQL before every apply action
  const [undoStack, setUndoStack] = useState<string[]>([]);

  // Applied ID suppression: entity IDs with timestamps
  const [suppressedIds, setSuppressedIds] = useState<Map<string, number>>(new Map());

  const SUPPRESSION_TTL_MS = 5000;

  /** Apply a rewrite with undo tracking + suppression. */
  const applyRewrite = useCallback((
    rewrite: RewriteResult,
    entityId?: string,
  ) => {
    if (!rewrite.sql) return;

    // Push current SQL onto undo stack
    setUndoStack(prev => [...prev, sql]);
    setSql(rewrite.sql);

    // Suppress this entity for 5 seconds
    if (entityId) {
      setSuppressedIds(prev => {
        const next = new Map(prev);
        next.set(entityId, Date.now());
        return next;
      });
      setTimeout(() => {
        setSuppressedIds(prev => {
          const next = new Map(prev);
          next.delete(entityId);
          return next;
        });
      }, SUPPRESSION_TTL_MS);
    }
  }, [sql]);

  // Ctrl+Z undo handler
  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key === 'z' && undoStack.length > 0) {
        e.preventDefault();
        const prev = undoStack[undoStack.length - 1];
        setUndoStack(stack => stack.slice(0, -1));
        setSql(prev);
      }
    };
    window.addEventListener('keydown', handler);
    return () => window.removeEventListener('keydown', handler);
  }, [undoStack]);

  // Filter suppressed IDs from results before passing to RecommendationStack
  const filteredResult = useMemo(() => {
    if (!result) return null;
    const now = Date.now();
    const isActive = (id: string) => {
      const ts = suppressedIds.get(id);
      return ts != null && now - ts < SUPPRESSION_TTL_MS;
    };
    return {
      ...result,
      tables: result.tables?.filter(t => !isActive(t.entity_id)),
      // joins, security, etc. filtered similarly where entity IDs are available
    };
  }, [result, suppressedIds]);

  const handleAcceptTable = useCallback((suggestion: TableSuggestion) => {
    const rewrite = insertTable(sql, suggestion);
    applyRewrite(rewrite, suggestion.entity_id);
    emitEvents([ /* reasoning event, unchanged */ ]);
  }, [sql, applyRewrite]);

  // Same pattern for handleAcceptJoin, handleApplySecurityFix, etc.
  // ...
}
```

The `currentSql` prop is passed down to all card components so they can compute previews:

```typescript
<TableCard suggestion={s} currentSql={sql} onAccept={handleAcceptTable} />
```

---

# PHASE 4: Schema Autocomplete

## P4.1 — Schema Cache

**File**: `ui/src/lib/schemaCache.ts`

In-memory cache that accumulates table schemas from analysis responses and explicit fetches.

```typescript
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

  /** Resolve alias → table name using detected_tables from parse result. */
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
```

## P4.2 — Autocomplete Context Detection

**File**: `ui/src/lib/autocompleteContext.ts`

Determines what kind of autocomplete to show based on the cursor position in the SQL text.

```typescript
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

  // Check for dot-trigger: "alias." → column suggestions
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
 * E.g., "FROM fct_" → "fct_"
 */
export function extractPartialInput(sql: string, cursorPos: number): string {
  const before = sql.slice(0, cursorPos);
  const match = before.match(/(\w*)$/);
  return match ? match[1] : '';
}
```

## P4.3 — SchemaAutocomplete Component

**File**: `ui/src/components/demos/sql-assistant/SchemaAutocomplete.tsx`

Positioned popup overlay anchored below the cursor in the editor.

```typescript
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

  // Expose handleKeyDown for parent to call
  // (in practice, attach via ref or context)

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
      const columns = schemaCache.getColumns(mode.table);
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
```

## P4.4 — SqlEditor Integration

### Prerequisites (Phase 4)

```bash
cd ui
npm install textarea-caret
```

The `textarea-caret` package (~2KB) handles the mirror-div technique for computing caret pixel coordinates in a textarea. It's battle-tested and handles cross-browser/zoom-level quirks.

**File**: `ui/src/components/demos/sql-assistant/SqlEditor.tsx`

Changes required to the existing editor:

1. **Track cursor position** — new `onCursorChange` prop.
2. **Compute caret pixel coordinates** — using `textarea-caret` for autocomplete popup positioning.
3. **Forward keyboard events** to autocomplete when popup is visible.
4. **Accept autocomplete** — replace partial text at cursor with selected item.

```typescript
import getCaretCoordinates from 'textarea-caret';

interface SqlEditorProps {
  value: string;
  onChange: (value: string) => void;
  placeholder?: string;
  // NEW props for autocomplete integration:
  onCursorChange?: (position: number) => void;
  autocompleteVisible?: boolean;
  onAutocompleteKeyDown?: (e: KeyboardEvent) => boolean;
}
```

Key additions:
- `onSelect` / `onKeyUp` on textarea to fire `onCursorChange(textarea.selectionStart)`.
- `getCaretCoordinates(textarea, selectionStart)` returns `{ top, left, height }` — passed to `SchemaAutocomplete` as `caretRect`.
- `onKeyDown` intercept: if `autocompleteVisible && onAutocompleteKeyDown(e)`, prevent default textarea behavior.

**Fallback positioning**: If `textarea-caret` proves unreliable in any environment, fall back to **fixed positioning** — place the popup at the bottom-left of the editor, aligned to the current line number. Less precise but 100% reliable. The autocomplete doesn't need pixel-perfect placement — "near the cursor" is sufficient.

---

## File Inventory

### New Files (10)

| File | Phase | Type |
|------|-------|------|
| `ui/src/hooks/useReactiveAnalysis.ts` | P1 | Hook |
| `ui/src/lib/queryRewriter.ts` | P3 | Utility |
| `ui/src/lib/schemaCache.ts` | P4 | Utility |
| `ui/src/lib/autocompleteContext.ts` | P4 | Utility |
| `ui/src/components/demos/sql-assistant/RecommendationSection.tsx` | P2 | Component |
| `ui/src/components/demos/sql-assistant/RecommendationStack.tsx` | P2 | Component |
| `ui/src/components/demos/sql-assistant/SchemaAutocomplete.tsx` | P4 | Component |
| `ui/src/components/demos/sql-assistant/cards/TableCard.tsx` | P3 | Component |
| `ui/src/components/demos/sql-assistant/cards/JoinCard.tsx` | P3 | Component |
| `ui/src/components/demos/sql-assistant/cards/SecurityCard.tsx` | P3 | Component |
| `ui/src/components/demos/sql-assistant/cards/PerformanceCard.tsx` | P3 | Component |
| `ui/src/components/demos/sql-assistant/cards/TermCard.tsx` | P3 | Component |
| `ui/src/components/demos/sql-assistant/cards/index.ts` | P3 | Barrel |

### Modified Files (3)

| File | Phase | Changes |
|------|-------|---------|
| `ui/src/api/sqlAssistant.ts` | P1 | Add `signal` param, add `parseSql()` |
| `ui/src/api/types.ts` | P1 | Add `SqlParseResult`, `DetectedTable`, etc. |
| `ui/src/pages/DemoSqlAssistant.tsx` | P2 | Remove tabs, wire reactive hook + stack |
| `ui/src/components/demos/sql-assistant/SqlEditor.tsx` | P4 | Cursor tracking, autocomplete integration |

### Removed/Deprecated Files (1)

| File | Phase | Reason |
|------|-------|--------|
| `ui/src/components/demos/sql-assistant/AnalysisControls.tsx` | P2 | Manual analyze button replaced by reactive engine |

### Preserved Files (5, no changes)

| File | Reason |
|------|--------|
| `TableSuggestions.tsx` | Kept as reference; logic moves to `TableCard.tsx` |
| `JoinSuggestions.tsx` | Kept as reference; logic moves to `JoinCard.tsx` |
| `SecurityWarnings.tsx` | Kept as reference; logic moves to `SecurityCard.tsx` |
| `PerformanceWarnings.tsx` | Kept as reference; logic moves to `PerformanceCard.tsx` |
| `DisambiguationPanel.tsx` | Kept as reference; logic moves to `TermCard.tsx` |

Old components remain in the tree (no imports will reference them) until cleanup.

---

## Testing Strategy

### Unit Tests

| Module | Test File | Key Cases |
|--------|-----------|-----------|
| `queryRewriter.ts` | `ui/src/test/lib/queryRewriter.test.ts` | Table insert (FROM/JOIN), join ON append, security fix regex, term replacement, no-op on duplicate, edge cases (empty SQL, SQL with WHERE/GROUP BY), **preview returns before/after without side effects**, **known failure: subquery produces incorrect insertion point** |
| `autocompleteContext.ts` | `ui/src/test/lib/autocompleteContext.test.ts` | FROM trigger, JOIN trigger, dot trigger, ON trigger, partial input extraction, no-trigger |
| `schemaCache.ts` | `ui/src/test/lib/schemaCache.test.ts` | Ingest, get, TTL eviction, alias resolution |

### Component Tests

| Component | Test File | Key Cases |
|-----------|-----------|-----------|
| `RecommendationSection` | `ui/src/test/components/RecommendationSection.test.tsx` | Collapse/expand, auto-expand on 0→N, count badge, **uses static ACCENT_CLASSES (no dynamic Tailwind)** |
| `RecommendationStack` | `ui/src/test/components/RecommendationStack.test.tsx` | Priority ordering, empty sections hidden, analyzing indicator, **suppressed IDs filtered out** |
| `TableCard` | `ui/src/test/components/TableCard.test.tsx` | Click to expand, **button click fires onAccept (primary)**, double-click fires onAccept (shortcut), applied state dims card, **preview diff shown when expanded** |

### Integration Tests

| Scenario | File | Setup |
|----------|------|-------|
| Tiered analysis: fast then full | `ui/src/test/hooks/useReactiveAnalysis.test.ts` | Mock `analyzeSql`, fake timers. Verify fast tier fires at 300ms with `['tables','joins']`, full tier at 800ms with all 5. |
| Fast tier merges, full tier replaces | Same | Fire fast tier, verify result merged. Fire full tier, verify result replaced. |
| Abort on rapid typing | Same | Fire multiple rapid changes, verify only final request resolves. |
| Undo stack | `ui/src/test/pages/DemoSqlAssistant.test.tsx` | Apply a rewrite, verify undo stack has pre-rewrite SQL. Simulate Ctrl+Z, verify SQL reverts. |
| Applied ID suppression | Same | Apply table suggestion, verify it disappears from stack for 5s, then reappears. |
| Full flow: type → see suggestions → preview → accept | Same | Mock API, render page, simulate typing, verify stack renders, expand card, verify preview diff, click Apply, verify SQL updated. |

---

## Verification Checklist

After each phase:

```bash
cd ui
npx tsc --noEmit          # TypeScript compiles clean
npx vite build            # Production build succeeds
npm run test              # All tests pass
```

---

# CRITICAL ANALYSIS — INCORPORATED

All 7 risks from the initial critical analysis have been incorporated into the design above. This section documents the original findings and where each mitigation landed.

## Risk Resolution Summary

| # | Risk | Severity | Status | Where Incorporated |
|---|------|----------|--------|-------------------|
| 1 | Double-click vs. single-click ambiguity | HIGH | **RESOLVED** | PRD 4.4 rewritten: button is primary, double-click is optional shortcut. TDD P3.2: `handleApply` on button click, `onDoubleClick` on card body as convenience. |
| 2 | Debounce timing too aggressive for backend latency | MEDIUM | **RESOLVED** | PRD 4.1 + TDD P1.3: Tiered analysis (300ms fast / 800ms full). `TIMEOUT_MS` reduced from 5000 to 3000. Fast tier merges into existing results (stale-while-revalidate). |
| 3 | Autocomplete caret position fragile in textarea | HIGH | **RESOLVED** | PRD 4.3 + TDD P4.4: `textarea-caret` npm package as primary. Fixed-position fallback if unreliable. |
| 4 | Race condition on apply + re-analyze | MEDIUM | **RESOLVED** | PRD 4.4 + TDD P3.3: `suppressedIds` Map with 5s TTL. Applied entity IDs filtered from `RecommendationStack` results. |
| 5 | Query rewriter fails on subqueries/CTEs | MEDIUM | **MITIGATED** | PRD 4.5 + TDD P3.1: Known limitations documented. Preview diff shown before apply. Phase 2+ will use backend `SqlParseResult.position` fields instead of regex. |
| 6 | Tailwind dynamic class purging | LOW | **RESOLVED** | TDD P2.1: `ACCENT_CLASSES` static lookup map with full class string literals. No dynamic class interpolation. |
| 7 | AnalysisControls removal loses user control | LOW | **ACCEPTED** | PRD 4.2: Collapse/expand covers the visual use case. Future settings gear can disable components from the `include` array. Not needed for Phase 1. |

## Remaining Unknowns

| # | Unknown | When to Resolve | How |
|---|---------|----------------|-----|
| 1 | Actual backend p95 latency under reactive load | Before Phase 1 deployment | Run 100 `/analyze` requests with representative SQL, record p95. If >500ms, adjust tier thresholds. |
| 2 | `textarea-caret` reliability across browsers/zoom | During Phase 4 development | Manual testing on Chrome, Firefox, Safari at 100%, 125%, 150% zoom. Fall back to fixed position if broken. |
| 3 | User perception of tiered loading (fast results appearing, then full results replacing them) | After Phase 1 deployment | User feedback. If the "results shifting" is disorienting, consider only showing full-tier results. |

---

## Implementation Estimate

| Phase | Files | Approximate LoC | Dependency |
|-------|-------|-----------------|------------|
| P1: Reactive Engine | 3 | ~150 | None |
| P2: Stacked Layout | 3 | ~200 | P1 |
| P3: Cards + Rewriter | 8 | ~450 | P2 |
| P4: Autocomplete | 4 | ~350 | P1, P3 |
| **Total** | **18** | **~1150** | Sequential |

Each phase is independently deployable. P1+P2 deliver the core value (reactive + stacked). P3 adds interactivity. P4 adds autocomplete.
