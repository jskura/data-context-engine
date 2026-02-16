# Phase 23.3 TDD: Benchmarks UI — Dashboard + Runs Tabs

**Version**: 1.0
**Date**: 2026-02-11
**Status**: Ready for Implementation
**Depends on**: Phase 23.2 (Results API — `GET /api/v1/eval/*` endpoints)
**Parent PRD**: `docs/design/BENCHMARKING_PRD.md`

---

## 1. Context

Phase 23.2 delivers a Results API router (`knowledge_extraction/api/routers/eval.py`) that serves evaluation data from the Neo4j `eval` database. Phase 23.3 adds a new `/benchmarks` page to the existing React UI with two tabs: **Dashboard** (hero KPIs, trend charts, category breakdown, role heatmap, regression alerts) and **Runs** (paginated run history with expandable detail rows). A persistent eval type selector at the top filters all data.

**What exists now**: 13 pages in `ui/src/pages/`, 17 API modules in `ui/src/api/`, 4 nav groups in `ui/src/lib/constants.ts`. The Health page (`Health.tsx`) is the closest reference pattern — it fetches multiple datasets via `Promise.allSettled`, uses KPI-style cards, and renders Recharts line charts. The Governance page (`Governance.tsx`) demonstrates the tab pattern used across the UI.

**What this TDD adds**: 1 page, 1 API module, 6 components, and minor edits to 3 existing files — totaling 8 new files and 3 modifications.

---

## 2. Component Architecture

```
Benchmarks.tsx (page)
├── EvalTypeSelector (inline)
├── Tab bar: [Dashboard] [Runs]
│
├── Dashboard tab:
│   ├── KPICard x4 (hero metrics strip)
│   ├── ScoreTrendChart (multi-line Recharts LineChart)
│   ├── CategoryBreakdown (horizontal stacked BarChart)
│   ├── RoleHeatmap (role x category grid)
│   └── RegressionAlerts (warning list)
│
└── Runs tab:
    └── RunsTable (paginated, sortable, expandable)
```

### Data Flow

```
eval.ts API module
  ├── getEvalTypes()      → EvalTypeSummary[]        → EvalTypeSelector badges
  ├── getEvalRuns()       → PaginatedEvalRuns         → RunsTable
  ├── getEvalRunDetail()  → EvalRunDetail             → RunsTable expanded row
  ├── getEvalTrends()     → TrendDataPoint[]          → ScoreTrendChart
  └── getEvalBaselines()  → Record<string, Baseline>  → ScoreTrendChart baseline lines + RegressionAlerts

Benchmarks.tsx
  ├── state: evalType, tab, runs, trends, baselines, latestRun, loading, errors
  ├── useEffect: fetch types, trends, baselines, latest runs on mount + evalType change
  ├── derives: heroMetrics from latestRun, regressions from latestRun + baselines
  └── passes data down to child components as props (no context needed)
```

---

## 3. TypeScript Interfaces

**File**: `ui/src/api/types.ts` — append these interfaces at the end of the file.

```typescript
// =====================================================
// Evaluation & Benchmarking Types (Phase 23.3)
// =====================================================

export type EvalType = 'nl2sql' | 'graph_traversal' | 'context_assembly';

export type EvalRunStatus = 'pass' | 'fail' | 'warning';

export interface EvalTypeSummary {
  eval_type: EvalType;
  display_name: string;
  total_runs: number;
  last_run_timestamp: string | null;
  last_run_status: EvalRunStatus | null;
}

export interface EvalRunSummary {
  run_id: string;
  eval_type: EvalType;
  timestamp: string;
  git_commit: string;
  git_branch: string;
  total_runs: number;
  questions: number;
  roles: number;
  success_rate: number;
  clarification_rate: number;
  error_rate: number;
  validation_pass_rate: number;
  table_match_rate: number;
  avg_confidence: number;
  avg_latency_ms: number;
  deltas: Record<string, number> | null;
}

export interface PaginatedEvalRuns {
  runs: EvalRunSummary[];
  total: number;
}

export interface CategoryStats {
  total: number;
  success_rate: number;
  clarification_rate: number;
  error_rate: number;
  avg_confidence: number;
}

export interface RoleStats {
  total: number;
  success_rate: number;
  avg_confidence: number;
}

export interface EvalResultItem {
  question_id: string;
  question_text: string;
  category: string;
  role: string;
  pipeline_status: 'SUCCESS' | 'CLARIFICATION_NEEDED' | 'LOW_CONFIDENCE' | 'ERROR';
  confidence: number | null;
  total_time_ms: number;
  concepts_extracted: string[];
  ambiguities_detected: string[];
  clarification_question: string | null;
  tables_selected: string[];
  join_paths_found: number;
  validation_pass: boolean | null;
  validation_errors: string[];
  table_match: boolean | null;
  disambiguation_correct: boolean | null;
  error_message: string | null;
}

export interface EvalRunDetail extends EvalRunSummary {
  by_category: Record<string, CategoryStats>;
  by_role: Record<string, RoleStats>;
  results: EvalResultItem[];
}

export interface TrendDataPoint {
  timestamp: string;
  git_commit: string;
  eval_type: EvalType;
  success_rate: number;
  avg_confidence: number;
  avg_latency_ms: number;
  validation_pass_rate: number;
  table_match_rate: number;
}

export interface BaselineScores {
  success_rate: number;
  avg_confidence: number;
  avg_latency_ms: number;
  validation_pass_rate: number;
  table_match_rate: number;
  established_at: string;
  run_id: string;
}
```

---

## 4. API Service Module

**File**: `ui/src/api/eval.ts`

This module follows the same pattern as `ui/src/api/health.ts` — import the shared axios client, export typed async functions.

```typescript
import client from './client.ts';
import type {
  EvalType,
  EvalTypeSummary,
  PaginatedEvalRuns,
  EvalRunDetail,
  TrendDataPoint,
  BaselineScores,
} from './types.ts';

/**
 * GET /api/v1/eval/types
 * Returns available eval types with run counts and last run status.
 */
export async function getEvalTypes(): Promise<EvalTypeSummary[]> {
  const { data } = await client.get<EvalTypeSummary[]>('/eval/types');
  return data;
}

/**
 * GET /api/v1/eval/runs?type=&limit=&offset=
 * Returns paginated eval run history.
 */
export async function getEvalRuns(params: {
  type?: EvalType | 'all';
  limit?: number;
  offset?: number;
}): Promise<PaginatedEvalRuns> {
  const queryParams: Record<string, string | number> = {};
  if (params.type && params.type !== 'all') queryParams.type = params.type;
  if (params.limit !== undefined) queryParams.limit = params.limit;
  if (params.offset !== undefined) queryParams.offset = params.offset;
  const { data } = await client.get<PaginatedEvalRuns>('/eval/runs', {
    params: queryParams,
  });
  return data;
}

/**
 * GET /api/v1/eval/runs/{run_id}
 * Returns full detail for a single run including by_category, by_role, and results.
 */
export async function getEvalRunDetail(runId: string): Promise<EvalRunDetail> {
  const { data } = await client.get<EvalRunDetail>(`/eval/runs/${encodeURIComponent(runId)}`);
  return data;
}

/**
 * GET /api/v1/eval/trends?type=&days=30
 * Returns time-series trend data points for charts.
 */
export async function getEvalTrends(params: {
  type?: EvalType | 'all';
  days?: number;
}): Promise<TrendDataPoint[]> {
  const queryParams: Record<string, string | number> = {};
  if (params.type && params.type !== 'all') queryParams.type = params.type;
  if (params.days !== undefined) queryParams.days = params.days;
  const { data } = await client.get<TrendDataPoint[]>('/eval/trends', {
    params: queryParams,
  });
  return data;
}

/**
 * GET /api/v1/eval/baselines
 * Returns baseline scores per eval type for regression detection.
 */
export async function getEvalBaselines(): Promise<Record<string, BaselineScores>> {
  const { data } = await client.get<Record<string, BaselineScores>>('/eval/baselines');
  return data;
}
```

---

## 5. Component Specifications

### 5.1 KPICard

**File**: `ui/src/components/benchmarks/KPICard.tsx`

Displays a single metric with its value, label, and optional delta from the previous run. Used 4 times in the hero metrics strip.

#### Props Interface

```typescript
interface KPICardProps {
  label: string;
  value: string;
  delta: number | null;      // Positive = improvement, negative = degradation
  deltaLabel?: string;        // e.g., "vs prev run"
  invertDelta?: boolean;      // true for latency (lower is better)
}
```

#### Full Component Code

```tsx
import { TrendingUp, TrendingDown, Minus } from 'lucide-react';

interface KPICardProps {
  label: string;
  value: string;
  delta: number | null;
  deltaLabel?: string;
  invertDelta?: boolean;
}

export default function KPICard({ label, value, delta, deltaLabel = 'vs prev', invertDelta = false }: KPICardProps) {
  const isPositive = delta !== null && delta !== 0
    ? invertDelta ? delta < 0 : delta > 0
    : null;

  return (
    <div className="rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] p-6">
      <div className="text-xs text-[var(--text-muted)] uppercase tracking-wide mb-1">{label}</div>
      <div className="text-3xl font-bold text-[var(--text-primary)] font-mono">{value}</div>
      {delta !== null && (
        <div className={`flex items-center gap-1 mt-2 text-xs font-medium ${
          delta === 0
            ? 'text-slate-400'
            : isPositive
              ? 'text-emerald-500'
              : 'text-red-500'
        }`}>
          {delta === 0 ? (
            <Minus size={14} />
          ) : isPositive ? (
            <TrendingUp size={14} />
          ) : (
            <TrendingDown size={14} />
          )}
          <span>
            {delta > 0 ? '+' : ''}{invertDelta && delta !== 0
              ? `${Math.abs(delta).toFixed(delta > 100 ? 0 : 2)}${label.includes('%') || label.includes('Rate') ? 'pp' : ''}`
              : `${delta.toFixed(delta > 100 ? 0 : 2)}${label.includes('%') || label.includes('Rate') ? 'pp' : ''}`
            }
          </span>
          <span className="text-[var(--text-muted)]">{deltaLabel}</span>
        </div>
      )}
    </div>
  );
}
```

#### Styling

- Container: `rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] p-6` (matches Health page cards)
- Value: `text-3xl font-bold font-mono text-[var(--text-primary)]`
- Delta: emerald-500 for improvement, red-500 for degradation, slate-400 for no change
- Icons: `TrendingUp`, `TrendingDown`, `Minus` from lucide-react (14px)

---

### 5.2 ScoreTrendChart

**File**: `ui/src/components/benchmarks/ScoreTrendChart.tsx`

Multi-line Recharts `LineChart` showing trend data over time. Supports metric toggles, day-range selector, and optional baseline reference lines. Follows the pattern established in `ui/src/components/health/TrendChart.tsx`.

#### Props Interface

```typescript
interface ScoreTrendChartProps {
  data: TrendDataPoint[];
  baselines: BaselineScores | null;
  days: number;
  onDaysChange: (days: number) => void;
}
```

#### Full Component Code

```tsx
import { useState } from 'react';
import {
  LineChart, Line, XAxis, YAxis, Tooltip, ResponsiveContainer,
  ReferenceLine, CartesianGrid,
} from 'recharts';
import type { TrendDataPoint, BaselineScores } from '../../api/types.ts';

interface ScoreTrendChartProps {
  data: TrendDataPoint[];
  baselines: BaselineScores | null;
  days: number;
  onDaysChange: (days: number) => void;
}

const SERIES = [
  { key: 'success_rate', label: 'Success Rate', color: '#10B981', format: 'pct' },
  { key: 'avg_confidence', label: 'Confidence', color: '#3B82F6', format: 'dec' },
  { key: 'validation_pass_rate', label: 'Validation', color: '#8B5CF6', format: 'pct' },
  { key: 'table_match_rate', label: 'Table Match', color: '#F59E0B', format: 'pct' },
  { key: 'avg_latency_ms', label: 'Latency (ms)', color: '#EF4444', format: 'ms' },
] as const;

const DAY_OPTIONS = [30, 60, 90];

function formatValue(value: number, format: string): string {
  if (format === 'pct') return `${(value * 100).toFixed(1)}%`;
  if (format === 'ms') return `${value.toFixed(0)}ms`;
  return value.toFixed(2);
}

export default function ScoreTrendChart({ data, baselines, days, onDaysChange }: ScoreTrendChartProps) {
  const [enabled, setEnabled] = useState<Record<string, boolean>>(() =>
    Object.fromEntries(SERIES.map(s => [s.key, s.key !== 'avg_latency_ms']))
  );

  const toggle = (key: string) => {
    setEnabled(prev => ({ ...prev, [key]: !prev[key] }));
  };

  const chartData = data.map(d => ({
    date: d.timestamp.slice(5, 10),
    commit: d.git_commit.slice(0, 7),
    ...Object.fromEntries(
      SERIES.map(s => [s.key, s.format === 'pct' ? (d[s.key as keyof TrendDataPoint] as number) * 100 : d[s.key as keyof TrendDataPoint]])
    ),
  }));

  return (
    <div className="rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] p-4">
      <div className="flex items-center justify-between mb-3">
        <h3 className="text-sm font-medium text-[var(--text-muted)]">Score Trends</h3>
        <div className="flex gap-1">
          {DAY_OPTIONS.map(d => (
            <button
              key={d}
              onClick={() => onDaysChange(d)}
              className={`px-2 py-1 rounded text-xs font-medium transition-colors ${
                days === d
                  ? 'bg-blue-500/20 text-blue-500'
                  : 'text-[var(--text-muted)] hover:text-[var(--text-primary)]'
              }`}
            >
              {d}d
            </button>
          ))}
        </div>
      </div>

      <div className="flex flex-wrap gap-2 mb-3">
        {SERIES.map(s => (
          <button
            key={s.key}
            onClick={() => toggle(s.key)}
            className={`px-2 py-1 rounded text-xs font-medium transition-colors ${
              enabled[s.key] ? 'text-white' : 'opacity-40 text-[var(--text-muted)]'
            }`}
            style={{
              backgroundColor: enabled[s.key] ? s.color : 'transparent',
              borderColor: s.color,
              borderWidth: 1,
            }}
          >
            {s.label}
          </button>
        ))}
      </div>

      <ResponsiveContainer width="100%" height={280}>
        <LineChart data={chartData}>
          <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
          <XAxis
            dataKey="date"
            tick={{ fontSize: 10, fill: 'var(--text-muted)' }}
          />
          <YAxis
            tick={{ fontSize: 10, fill: 'var(--text-muted)' }}
          />
          <Tooltip
            contentStyle={{
              backgroundColor: 'var(--bg-surface)',
              border: '1px solid var(--border)',
              borderRadius: 8,
              fontSize: 12,
            }}
            labelFormatter={(label, payload) => {
              const commit = payload?.[0]?.payload?.commit;
              return commit ? `${label} (${commit})` : label;
            }}
            formatter={(value: number, name: string) => {
              const series = SERIES.find(s => s.key === name);
              if (!series) return [value, name];
              if (series.format === 'pct') return [`${value.toFixed(1)}%`, series.label];
              if (series.format === 'ms') return [`${value.toFixed(0)}ms`, series.label];
              return [value.toFixed(2), series.label];
            }}
          />

          {/* Baseline reference lines */}
          {baselines && SERIES.filter(s => enabled[s.key] && s.key !== 'avg_latency_ms').map(s => {
            const baselineValue = baselines[s.key as keyof BaselineScores];
            if (typeof baselineValue !== 'number') return null;
            const displayValue = s.format === 'pct' ? baselineValue * 100 : baselineValue;
            return (
              <ReferenceLine
                key={`baseline-${s.key}`}
                y={displayValue}
                stroke={s.color}
                strokeDasharray="5 5"
                strokeOpacity={0.5}
                label={{
                  value: `baseline`,
                  position: 'right',
                  fill: s.color,
                  fontSize: 9,
                  opacity: 0.7,
                }}
              />
            );
          })}

          {SERIES.filter(s => enabled[s.key]).map(s => (
            <Line
              key={s.key}
              type="monotone"
              dataKey={s.key}
              stroke={s.color}
              strokeWidth={2}
              dot={false}
              name={s.key}
              activeDot={{ r: 4 }}
            />
          ))}
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}
```

#### Styling

- Same toggle button pattern as `TrendChart.tsx` from Health page
- `CartesianGrid` with dashed lines at `var(--border)` color
- Baseline reference lines as dashed, 50% opacity, with "baseline" label right-aligned
- Day selector pills: active = `bg-blue-500/20 text-blue-500`, inactive = `text-[var(--text-muted)]`

---

### 5.3 CategoryBreakdown

**File**: `ui/src/components/benchmarks/CategoryBreakdown.tsx`

Horizontal stacked bar chart showing success/clarification/error distribution per category. Uses Recharts `BarChart` with horizontal layout.

#### Props Interface

```typescript
interface CategoryBreakdownProps {
  data: Record<string, CategoryStats>;
}
```

#### Full Component Code

```tsx
import {
  BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer,
  CartesianGrid, Legend,
} from 'recharts';
import type { CategoryStats } from '../../api/types.ts';

interface CategoryBreakdownProps {
  data: Record<string, CategoryStats>;
}

const STATUS_COLORS = {
  success: '#10B981',
  clarification: '#F59E0B',
  error: '#EF4444',
};

export default function CategoryBreakdown({ data }: CategoryBreakdownProps) {
  const chartData = Object.entries(data)
    .map(([category, stats]) => ({
      category: category.replace(/_/g, ' '),
      success: +(stats.success_rate * 100).toFixed(1),
      clarification: +(stats.clarification_rate * 100).toFixed(1),
      error: +(stats.error_rate * 100).toFixed(1),
      total: stats.total,
    }))
    .sort((a, b) => b.success - a.success);

  if (chartData.length === 0) {
    return (
      <div className="text-sm text-[var(--text-muted)] text-center py-8">
        No category data available
      </div>
    );
  }

  return (
    <div className="rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] p-4">
      <h3 className="text-sm font-medium text-[var(--text-muted)] mb-3">By Category</h3>
      <ResponsiveContainer width="100%" height={Math.max(200, chartData.length * 36 + 40)}>
        <BarChart data={chartData} layout="vertical" margin={{ left: 20, right: 20 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" horizontal={false} />
          <XAxis
            type="number"
            domain={[0, 100]}
            tick={{ fontSize: 10, fill: 'var(--text-muted)' }}
            tickFormatter={(v) => `${v}%`}
          />
          <YAxis
            dataKey="category"
            type="category"
            tick={{ fontSize: 11, fill: 'var(--text-secondary)' }}
            width={140}
          />
          <Tooltip
            contentStyle={{
              backgroundColor: 'var(--bg-surface)',
              border: '1px solid var(--border)',
              borderRadius: 8,
              fontSize: 12,
            }}
            formatter={(value: number, name: string) => [`${value.toFixed(1)}%`, name]}
          />
          <Legend
            wrapperStyle={{ fontSize: 11 }}
            iconType="square"
            iconSize={10}
          />
          <Bar dataKey="success" stackId="status" fill={STATUS_COLORS.success} name="Success" radius={[0, 0, 0, 0]} />
          <Bar dataKey="clarification" stackId="status" fill={STATUS_COLORS.clarification} name="Clarification" />
          <Bar dataKey="error" stackId="status" fill={STATUS_COLORS.error} name="Error" radius={[0, 4, 4, 0]} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}
```

#### Styling

- Horizontal layout (`layout="vertical"` in Recharts means horizontal bars)
- Stacked bars: green (success), amber (clarification), red (error)
- Y-axis labels show category names with underscores replaced by spaces
- Dynamic height based on number of categories: `max(200, categories * 36 + 40)`

---

### 5.4 RoleHeatmap

**File**: `ui/src/components/benchmarks/RoleHeatmap.tsx`

Grid with roles as rows and categories as columns, cells colored by success rate using the heatmap color scale from the PRD.

#### Props Interface

```typescript
interface RoleHeatmapProps {
  byRole: Record<string, RoleStats>;
  byCategory: Record<string, CategoryStats>;
  runDetail: EvalRunDetail | null;
}
```

#### Full Component Code

```tsx
import { useMemo } from 'react';
import type { EvalRunDetail } from '../../api/types.ts';

interface RoleHeatmapProps {
  runDetail: EvalRunDetail | null;
}

function getHeatmapColor(rate: number): string {
  const pct = rate * 100;
  if (pct >= 90) return '#10B981';  // emerald-500
  if (pct >= 70) return '#6EE7B7';  // emerald-300
  if (pct >= 50) return '#FBBF24';  // amber-400
  if (pct >= 30) return '#FB923C';  // orange-400
  return '#EF4444';                  // red-500
}

function getTextColor(rate: number): string {
  const pct = rate * 100;
  if (pct >= 70) return '#064E3B';   // dark text on light green
  if (pct >= 50) return '#78350F';   // dark text on amber
  return '#FFFFFF';                   // white text on dark bg
}

export default function RoleHeatmap({ runDetail }: RoleHeatmapProps) {
  const { roles, categories, matrix } = useMemo(() => {
    if (!runDetail?.results || runDetail.results.length === 0) {
      return { roles: [], categories: [], matrix: {} as Record<string, Record<string, { success: number; total: number }>> };
    }

    const roleSet = new Set<string>();
    const catSet = new Set<string>();
    const m: Record<string, Record<string, { success: number; total: number }>> = {};

    for (const r of runDetail.results) {
      roleSet.add(r.role);
      catSet.add(r.category);
      if (!m[r.role]) m[r.role] = {};
      if (!m[r.role][r.category]) m[r.role][r.category] = { success: 0, total: 0 };
      m[r.role][r.category].total++;
      if (r.pipeline_status === 'SUCCESS') m[r.role][r.category].success++;
    }

    return {
      roles: Array.from(roleSet).sort(),
      categories: Array.from(catSet).sort(),
      matrix: m,
    };
  }, [runDetail]);

  if (roles.length === 0 || categories.length === 0) {
    return (
      <div className="rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] p-4">
        <h3 className="text-sm font-medium text-[var(--text-muted)] mb-3">By Role</h3>
        <div className="text-sm text-[var(--text-muted)] text-center py-8">
          No role breakdown data available. Run detail needed.
        </div>
      </div>
    );
  }

  return (
    <div className="rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] p-4">
      <div className="flex items-center justify-between mb-3">
        <h3 className="text-sm font-medium text-[var(--text-muted)]">By Role (Heatmap)</h3>
        <div className="flex items-center gap-2 text-[10px] text-[var(--text-muted)]">
          <span>0%</span>
          <div className="flex h-3">
            {['#EF4444', '#FB923C', '#FBBF24', '#6EE7B7', '#10B981'].map(c => (
              <div key={c} className="w-5 h-3" style={{ backgroundColor: c }} />
            ))}
          </div>
          <span>100%</span>
        </div>
      </div>

      <div className="overflow-x-auto">
        <table className="w-full text-xs">
          <thead>
            <tr>
              <th className="text-left px-2 py-1 text-[var(--text-muted)] font-medium sticky left-0 bg-[var(--bg-surface)]">
                Role
              </th>
              {categories.map(cat => (
                <th
                  key={cat}
                  className="text-center px-2 py-1 text-[var(--text-muted)] font-medium"
                  title={cat}
                >
                  {cat.replace(/_/g, ' ').slice(0, 12)}
                </th>
              ))}
              <th className="text-center px-2 py-1 text-[var(--text-muted)] font-medium">Avg</th>
            </tr>
          </thead>
          <tbody>
            {roles.map(role => {
              const cells = categories.map(cat => {
                const cell = matrix[role]?.[cat];
                if (!cell || cell.total === 0) return null;
                return cell.success / cell.total;
              });
              const validCells = cells.filter((c): c is number => c !== null);
              const avg = validCells.length > 0
                ? validCells.reduce((a, b) => a + b, 0) / validCells.length
                : 0;

              return (
                <tr key={role}>
                  <td className="px-2 py-1 text-[var(--text-primary)] font-medium capitalize sticky left-0 bg-[var(--bg-surface)]">
                    {role.toLowerCase()}
                  </td>
                  {cells.map((rate, i) => (
                    <td key={categories[i]} className="px-1 py-1 text-center">
                      {rate !== null ? (
                        <div
                          className="rounded px-2 py-1 font-mono font-medium"
                          style={{
                            backgroundColor: getHeatmapColor(rate),
                            color: getTextColor(rate),
                          }}
                          title={`${role} / ${categories[i]}: ${(rate * 100).toFixed(0)}%`}
                        >
                          {(rate * 100).toFixed(0)}%
                        </div>
                      ) : (
                        <div className="text-[var(--text-muted)]">-</div>
                      )}
                    </td>
                  ))}
                  <td className="px-1 py-1 text-center">
                    <div
                      className="rounded px-2 py-1 font-mono font-bold"
                      style={{
                        backgroundColor: getHeatmapColor(avg),
                        color: getTextColor(avg),
                      }}
                    >
                      {(avg * 100).toFixed(0)}%
                    </div>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}
```

#### Styling

- Table cells with rounded colored backgrounds
- Five-step heatmap: emerald-500 (90-100%), emerald-300 (70-89%), amber-400 (50-69%), orange-400 (30-49%), red-500 (0-29%)
- Color legend strip in top-right corner
- Sticky first column for role names on horizontal scroll
- Role names lowercase with `capitalize` class

---

### 5.5 RunsTable

**File**: `ui/src/components/benchmarks/RunsTable.tsx`

Paginated table of eval runs with sortable columns, expandable rows showing category/role breakdowns, and delta badges.

#### Props Interface

```typescript
interface RunsTableProps {
  runs: EvalRunSummary[];
  total: number;
  page: number;
  pageSize: number;
  onPageChange: (page: number) => void;
  sortColumn: string;
  sortDirection: 'asc' | 'desc';
  onSort: (column: string) => void;
}
```

#### Full Component Code

```tsx
import { useState, useCallback } from 'react';
import { ChevronDown, ChevronRight, ChevronLeft, ArrowUpDown, ExternalLink } from 'lucide-react';
import { getEvalRunDetail } from '../../api/eval.ts';
import type { EvalRunSummary, EvalRunDetail } from '../../api/types.ts';

interface RunsTableProps {
  runs: EvalRunSummary[];
  total: number;
  page: number;
  pageSize: number;
  onPageChange: (page: number) => void;
  sortColumn: string;
  sortDirection: 'asc' | 'desc';
  onSort: (column: string) => void;
}

function DeltaBadge({ value, invert = false }: { value: number | undefined; invert?: boolean }) {
  if (value === undefined || value === 0) return null;
  const isGood = invert ? value < 0 : value > 0;
  return (
    <span className={`ml-1 inline-flex items-center text-[10px] font-medium px-1 rounded ${
      isGood ? 'bg-emerald-500/15 text-emerald-500' : 'bg-red-500/15 text-red-500'
    }`}>
      {value > 0 ? '+' : ''}{(value * 100).toFixed(1)}
    </span>
  );
}

function formatTimestamp(ts: string): string {
  const d = new Date(ts);
  const now = new Date();
  const diffMs = now.getTime() - d.getTime();
  const diffHrs = Math.floor(diffMs / (1000 * 60 * 60));
  if (diffHrs < 1) return `${Math.floor(diffMs / (1000 * 60))}m ago`;
  if (diffHrs < 24) return `${diffHrs}h ago`;
  if (diffHrs < 48) return 'Yesterday';
  return d.toLocaleDateString('en-US', { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' });
}

const COLUMNS = [
  { key: 'timestamp', label: 'Time', sortable: true },
  { key: 'git_commit', label: 'Commit', sortable: true },
  { key: 'eval_type', label: 'Type', sortable: true },
  { key: 'total_runs', label: 'Runs', sortable: true },
  { key: 'success_rate', label: 'Success', sortable: true },
  { key: 'avg_confidence', label: 'Confidence', sortable: true },
  { key: 'avg_latency_ms', label: 'Latency', sortable: true },
];

const EVAL_TYPE_COLORS: Record<string, string> = {
  nl2sql: '#3B82F6',
  graph_traversal: '#10B981',
  context_assembly: '#8B5CF6',
};

export default function RunsTable({
  runs, total, page, pageSize, onPageChange, sortColumn, sortDirection, onSort,
}: RunsTableProps) {
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [detail, setDetail] = useState<EvalRunDetail | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);

  const toggleExpand = useCallback(async (runId: string) => {
    if (expandedId === runId) {
      setExpandedId(null);
      setDetail(null);
      return;
    }
    setExpandedId(runId);
    setDetailLoading(true);
    try {
      const d = await getEvalRunDetail(runId);
      setDetail(d);
    } catch {
      setDetail(null);
    } finally {
      setDetailLoading(false);
    }
  }, [expandedId]);

  const totalPages = Math.ceil(total / pageSize);

  return (
    <div className="rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] overflow-hidden">
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-[var(--border)] bg-[var(--bg-card)]">
              <th className="w-8 px-2 py-3" />
              {COLUMNS.map(col => (
                <th
                  key={col.key}
                  className={`text-left px-3 py-3 text-[var(--text-muted)] font-medium ${
                    col.sortable ? 'cursor-pointer hover:text-[var(--text-primary)] select-none' : ''
                  }`}
                  onClick={() => col.sortable && onSort(col.key)}
                >
                  <div className="flex items-center gap-1">
                    {col.label}
                    {col.sortable && sortColumn === col.key && (
                      <ArrowUpDown size={12} className={sortDirection === 'desc' ? 'rotate-180' : ''} />
                    )}
                  </div>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {runs.map(run => (
              <>
                <tr
                  key={run.run_id}
                  className="border-b border-[var(--border)] hover:bg-[var(--bg-card)] cursor-pointer transition-colors"
                  onClick={() => toggleExpand(run.run_id)}
                >
                  <td className="px-2 py-3 text-[var(--text-muted)]">
                    {expandedId === run.run_id ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
                  </td>
                  <td className="px-3 py-3 text-[var(--text-primary)]">
                    {formatTimestamp(run.timestamp)}
                  </td>
                  <td className="px-3 py-3 font-mono text-xs text-[var(--text-secondary)]">
                    {run.git_commit.slice(0, 7)}
                  </td>
                  <td className="px-3 py-3">
                    <span
                      className="inline-flex px-2 py-0.5 rounded-full text-xs font-medium text-white"
                      style={{ backgroundColor: EVAL_TYPE_COLORS[run.eval_type] || '#64748B' }}
                    >
                      {run.eval_type.replace(/_/g, ' ')}
                    </span>
                  </td>
                  <td className="px-3 py-3 font-mono text-[var(--text-secondary)]">
                    {run.total_runs}
                  </td>
                  <td className="px-3 py-3 font-mono text-[var(--text-primary)]">
                    {(run.success_rate * 100).toFixed(1)}%
                    <DeltaBadge value={run.deltas?.success_rate} />
                  </td>
                  <td className="px-3 py-3 font-mono text-[var(--text-secondary)]">
                    {run.avg_confidence.toFixed(2)}
                    <DeltaBadge value={run.deltas?.avg_confidence} />
                  </td>
                  <td className="px-3 py-3 font-mono text-[var(--text-secondary)]">
                    {run.avg_latency_ms.toFixed(0)}ms
                    <DeltaBadge value={run.deltas?.avg_latency_ms} invert />
                  </td>
                </tr>

                {expandedId === run.run_id && (
                  <tr key={`${run.run_id}-detail`} className="border-b border-[var(--border)]">
                    <td colSpan={8} className="p-4 bg-[var(--bg-card)]">
                      {detailLoading ? (
                        <div className="animate-pulse space-y-3">
                          <div className="h-4 bg-[var(--bg-surface)] rounded w-1/3" />
                          <div className="h-20 bg-[var(--bg-surface)] rounded" />
                        </div>
                      ) : detail ? (
                        <div className="space-y-4">
                          {/* Summary */}
                          <div className="grid grid-cols-2 md:grid-cols-4 gap-3 text-xs">
                            <div>
                              <div className="text-[var(--text-muted)]">Questions</div>
                              <div className="font-mono text-[var(--text-primary)]">{detail.questions}</div>
                            </div>
                            <div>
                              <div className="text-[var(--text-muted)]">Roles</div>
                              <div className="font-mono text-[var(--text-primary)]">{detail.roles}</div>
                            </div>
                            <div>
                              <div className="text-[var(--text-muted)]">Validation Pass</div>
                              <div className="font-mono text-[var(--text-primary)]">{(detail.validation_pass_rate * 100).toFixed(1)}%</div>
                            </div>
                            <div>
                              <div className="text-[var(--text-muted)]">Table Match</div>
                              <div className="font-mono text-[var(--text-primary)]">{(detail.table_match_rate * 100).toFixed(1)}%</div>
                            </div>
                          </div>

                          {/* By Category */}
                          {Object.keys(detail.by_category).length > 0 && (
                            <div>
                              <h4 className="text-xs font-medium text-[var(--text-muted)] mb-2">By Category</h4>
                              <div className="overflow-x-auto">
                                <table className="w-full text-xs">
                                  <thead>
                                    <tr className="border-b border-[var(--border)]">
                                      <th className="text-left px-2 py-1 text-[var(--text-muted)]">Category</th>
                                      <th className="text-right px-2 py-1 text-[var(--text-muted)]">Total</th>
                                      <th className="text-right px-2 py-1 text-[var(--text-muted)]">Success</th>
                                      <th className="text-right px-2 py-1 text-[var(--text-muted)]">Clarify</th>
                                      <th className="text-right px-2 py-1 text-[var(--text-muted)]">Error</th>
                                      <th className="text-right px-2 py-1 text-[var(--text-muted)]">Confidence</th>
                                    </tr>
                                  </thead>
                                  <tbody>
                                    {Object.entries(detail.by_category).map(([cat, stats]) => (
                                      <tr key={cat} className="border-b border-[var(--border)]">
                                        <td className="px-2 py-1 text-[var(--text-primary)] capitalize">{cat.replace(/_/g, ' ')}</td>
                                        <td className="px-2 py-1 text-right font-mono text-[var(--text-secondary)]">{stats.total}</td>
                                        <td className="px-2 py-1 text-right font-mono text-emerald-500">{(stats.success_rate * 100).toFixed(0)}%</td>
                                        <td className="px-2 py-1 text-right font-mono text-amber-500">{(stats.clarification_rate * 100).toFixed(0)}%</td>
                                        <td className="px-2 py-1 text-right font-mono text-red-500">{(stats.error_rate * 100).toFixed(0)}%</td>
                                        <td className="px-2 py-1 text-right font-mono text-[var(--text-secondary)]">{stats.avg_confidence.toFixed(2)}</td>
                                      </tr>
                                    ))}
                                  </tbody>
                                </table>
                              </div>
                            </div>
                          )}

                          {/* By Role */}
                          {Object.keys(detail.by_role).length > 0 && (
                            <div>
                              <h4 className="text-xs font-medium text-[var(--text-muted)] mb-2">By Role</h4>
                              <div className="flex flex-wrap gap-2">
                                {Object.entries(detail.by_role).map(([role, stats]) => (
                                  <div key={role} className="rounded-lg border border-[var(--border)] px-3 py-2 text-xs">
                                    <div className="font-medium text-[var(--text-primary)] capitalize">{role.toLowerCase()}</div>
                                    <div className="font-mono text-[var(--text-secondary)]">
                                      {(stats.success_rate * 100).toFixed(0)}% success / {stats.avg_confidence.toFixed(2)} conf
                                    </div>
                                  </div>
                                ))}
                              </div>
                            </div>
                          )}
                        </div>
                      ) : (
                        <div className="text-sm text-red-400">Failed to load run detail</div>
                      )}
                    </td>
                  </tr>
                )}
              </>
            ))}
          </tbody>
        </table>
      </div>

      {/* Pagination */}
      <div className="flex items-center justify-between px-4 py-3 border-t border-[var(--border)]">
        <div className="text-xs text-[var(--text-muted)]">
          Showing {page * pageSize + 1}-{Math.min((page + 1) * pageSize, total)} of {total} runs
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={() => onPageChange(page - 1)}
            disabled={page === 0}
            className="p-1 rounded hover:bg-[var(--bg-card)] disabled:opacity-30 disabled:cursor-not-allowed text-[var(--text-secondary)]"
          >
            <ChevronLeft size={16} />
          </button>
          <span className="text-xs text-[var(--text-secondary)]">
            {page + 1} / {totalPages}
          </span>
          <button
            onClick={() => onPageChange(page + 1)}
            disabled={page >= totalPages - 1}
            className="p-1 rounded hover:bg-[var(--bg-card)] disabled:opacity-30 disabled:cursor-not-allowed text-[var(--text-secondary)]"
          >
            <ChevronRight size={16} />
          </button>
        </div>
      </div>
    </div>
  );
}
```

#### Styling

- Header row with `bg-[var(--bg-card)]` background
- Hover rows with `hover:bg-[var(--bg-card)]` transition
- Expanded row with `bg-[var(--bg-card)]` background, indented content
- Eval type badge: pill with type-specific color (blue=NL2SQL, emerald=Graph, purple=Context)
- Delta badges: small inline pills with subtle colored backgrounds
- Pagination bar at bottom with arrow buttons, page indicator

---

### 5.6 RegressionAlerts

**File**: `ui/src/components/benchmarks/RegressionAlerts.tsx`

Displays a list of metrics that declined more than 5% from the established baseline, with severity indicators.

#### Props Interface

```typescript
interface RegressionAlertsProps {
  latestRun: EvalRunSummary | null;
  baselines: BaselineScores | null;
}
```

#### Full Component Code

```tsx
import { AlertTriangle, CheckCircle } from 'lucide-react';
import type { EvalRunSummary, BaselineScores } from '../../api/types.ts';

interface RegressionAlertsProps {
  latestRun: EvalRunSummary | null;
  baselines: BaselineScores | null;
}

interface Regression {
  metric: string;
  label: string;
  baseline: number;
  current: number;
  delta: number;       // Negative = regression
  severity: 'critical' | 'warning';
  isLatency: boolean;
}

const METRIC_LABELS: Record<string, string> = {
  success_rate: 'Success Rate',
  avg_confidence: 'Avg Confidence',
  validation_pass_rate: 'Validation Pass Rate',
  table_match_rate: 'Table Match Rate',
  avg_latency_ms: 'Avg Latency',
};

const REGRESSION_THRESHOLD = 0.05; // 5%
const CRITICAL_THRESHOLD = 0.10;   // 10%

function detectRegressions(run: EvalRunSummary, baselines: BaselineScores): Regression[] {
  const regressions: Regression[] = [];

  const metrics: { key: string; isLatency: boolean }[] = [
    { key: 'success_rate', isLatency: false },
    { key: 'avg_confidence', isLatency: false },
    { key: 'validation_pass_rate', isLatency: false },
    { key: 'table_match_rate', isLatency: false },
    { key: 'avg_latency_ms', isLatency: true },
  ];

  for (const { key, isLatency } of metrics) {
    const baselineVal = baselines[key as keyof BaselineScores];
    const currentVal = run[key as keyof EvalRunSummary];
    if (typeof baselineVal !== 'number' || typeof currentVal !== 'number') continue;

    let delta: number;
    if (isLatency) {
      // For latency, regression = current > baseline
      delta = baselineVal !== 0 ? (currentVal - baselineVal) / baselineVal : 0;
      if (delta <= REGRESSION_THRESHOLD) continue;
    } else {
      // For rates, regression = current < baseline
      delta = baselineVal !== 0 ? (currentVal - baselineVal) / baselineVal : 0;
      if (delta >= -REGRESSION_THRESHOLD) continue;
    }

    regressions.push({
      metric: key,
      label: METRIC_LABELS[key] || key,
      baseline: baselineVal,
      current: currentVal,
      delta,
      severity: Math.abs(delta) >= CRITICAL_THRESHOLD ? 'critical' : 'warning',
      isLatency,
    });
  }

  return regressions.sort((a, b) => Math.abs(b.delta) - Math.abs(a.delta));
}

function formatMetricValue(value: number, isLatency: boolean): string {
  if (isLatency) return `${value.toFixed(0)}ms`;
  return value > 1 ? value.toFixed(0) : `${(value * 100).toFixed(1)}%`;
}

export default function RegressionAlerts({ latestRun, baselines }: RegressionAlertsProps) {
  if (!latestRun || !baselines) {
    return (
      <div className="rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] p-4">
        <h3 className="text-sm font-medium text-[var(--text-muted)] mb-3">Regression Alerts</h3>
        <div className="text-sm text-[var(--text-muted)] text-center py-4">
          No baseline established. Run `eval_loop.py set-baseline` to set one.
        </div>
      </div>
    );
  }

  const regressions = detectRegressions(latestRun, baselines);

  return (
    <div className="rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] p-4">
      <h3 className="text-sm font-medium text-[var(--text-muted)] mb-3">Regression Alerts</h3>

      {regressions.length === 0 ? (
        <div className="flex items-center gap-2 text-sm text-emerald-500 py-4 justify-center">
          <CheckCircle size={16} />
          <span>All metrics within baseline thresholds</span>
        </div>
      ) : (
        <div className="space-y-2">
          {regressions.map(r => (
            <div
              key={r.metric}
              className={`flex items-start gap-3 rounded-lg border p-3 ${
                r.severity === 'critical'
                  ? 'border-red-500/30 bg-red-500/5'
                  : 'border-amber-500/30 bg-amber-500/5'
              }`}
            >
              <AlertTriangle
                size={16}
                className={`mt-0.5 flex-shrink-0 ${
                  r.severity === 'critical' ? 'text-red-500' : 'text-amber-500'
                }`}
              />
              <div className="flex-1 min-w-0">
                <div className="flex items-center justify-between">
                  <span className={`text-sm font-medium ${
                    r.severity === 'critical' ? 'text-red-400' : 'text-amber-400'
                  }`}>
                    {r.label}
                  </span>
                  <span className={`text-xs font-mono px-1.5 py-0.5 rounded ${
                    r.severity === 'critical' ? 'bg-red-500/20 text-red-400' : 'bg-amber-500/20 text-amber-400'
                  }`}>
                    {r.severity === 'critical' ? 'CRITICAL' : 'WARNING'}
                  </span>
                </div>
                <div className="text-xs text-[var(--text-muted)] mt-1">
                  Baseline: <span className="font-mono">{formatMetricValue(r.baseline, r.isLatency)}</span>
                  {' '} → Current: <span className="font-mono">{formatMetricValue(r.current, r.isLatency)}</span>
                  {' '} ({(r.delta * 100).toFixed(1)}%)
                </div>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
```

#### Styling

- No regressions: green `CheckCircle` icon with positive message
- Critical: red border/bg (`border-red-500/30 bg-red-500/5`), red triangle icon, "CRITICAL" badge
- Warning: amber border/bg (`border-amber-500/30 bg-amber-500/5`), amber triangle icon, "WARNING" badge
- Threshold: 5% = warning, 10% = critical
- Sorted by severity (largest delta first)

---

## 6. Page Component

**File**: `ui/src/pages/Benchmarks.tsx`

Main page component with tab management, eval type selector, and data fetching.

```tsx
import { useState, useEffect, useCallback, useMemo } from 'react';
import { getEvalTypes, getEvalRuns, getEvalTrends, getEvalBaselines, getEvalRunDetail } from '../api/eval.ts';
import KPICard from '../components/benchmarks/KPICard.tsx';
import ScoreTrendChart from '../components/benchmarks/ScoreTrendChart.tsx';
import CategoryBreakdown from '../components/benchmarks/CategoryBreakdown.tsx';
import RoleHeatmap from '../components/benchmarks/RoleHeatmap.tsx';
import RunsTable from '../components/benchmarks/RunsTable.tsx';
import RegressionAlerts from '../components/benchmarks/RegressionAlerts.tsx';
import type {
  EvalType,
  EvalTypeSummary,
  EvalRunSummary,
  EvalRunDetail,
  TrendDataPoint,
  BaselineScores,
  PaginatedEvalRuns,
} from '../api/types.ts';

type Tab = 'dashboard' | 'runs';

const EVAL_TYPE_OPTIONS: { value: EvalType | 'all'; label: string; color: string }[] = [
  { value: 'all', label: 'All Types', color: '#64748B' },
  { value: 'nl2sql', label: 'NL2SQL', color: '#3B82F6' },
  { value: 'graph_traversal', label: 'Graph Traversal', color: '#10B981' },
  { value: 'context_assembly', label: 'Context Assembly', color: '#8B5CF6' },
];

function formatRelativeTime(iso: string): string {
  const d = new Date(iso);
  const now = new Date();
  const diffMs = now.getTime() - d.getTime();
  const mins = Math.floor(diffMs / (1000 * 60));
  if (mins < 1) return 'just now';
  if (mins < 60) return `${mins}m ago`;
  const hrs = Math.floor(mins / 60);
  if (hrs < 24) return `${hrs}h ago`;
  const days = Math.floor(hrs / 24);
  if (days < 7) return `${days}d ago`;
  return d.toLocaleDateString('en-US', { month: 'short', day: 'numeric' });
}

export default function Benchmarks() {
  // --- State ---
  const [tab, setTab] = useState<Tab>('dashboard');
  const [evalType, setEvalType] = useState<EvalType | 'all'>('all');
  const [trendDays, setTrendDays] = useState(30);

  // Data
  const [evalTypes, setEvalTypes] = useState<EvalTypeSummary[]>([]);
  const [trends, setTrends] = useState<TrendDataPoint[]>([]);
  const [baselines, setBaselines] = useState<Record<string, BaselineScores>>({});
  const [latestRunDetail, setLatestRunDetail] = useState<EvalRunDetail | null>(null);

  // Runs tab
  const [runs, setRuns] = useState<EvalRunSummary[]>([]);
  const [runsTotal, setRunsTotal] = useState(0);
  const [runsPage, setRunsPage] = useState(0);
  const [runsSortCol, setRunsSortCol] = useState('timestamp');
  const [runsSortDir, setRunsSortDir] = useState<'asc' | 'desc'>('desc');

  // Loading & errors
  const [loading, setLoading] = useState(true);
  const [errors, setErrors] = useState<Record<string, string>>({});

  // --- Fetch dashboard data ---
  useEffect(() => {
    setLoading(true);
    const errs: Record<string, string> = {};

    Promise.allSettled([
      getEvalTypes(),
      getEvalTrends({ type: evalType, days: trendDays }),
      getEvalBaselines(),
      getEvalRuns({ type: evalType, limit: 1, offset: 0 }),
    ]).then(async ([typesR, trendsR, baselinesR, latestR]) => {
      if (typesR.status === 'fulfilled') setEvalTypes(typesR.value);
      else errs.types = typesR.reason?.message || 'Failed to load eval types';

      if (trendsR.status === 'fulfilled') setTrends(trendsR.value);
      else errs.trends = trendsR.reason?.message || 'Failed to load trends';

      if (baselinesR.status === 'fulfilled') setBaselines(baselinesR.value);
      else errs.baselines = baselinesR.reason?.message || 'Failed to load baselines';

      if (latestR.status === 'fulfilled' && latestR.value.runs.length > 0) {
        try {
          const detail = await getEvalRunDetail(latestR.value.runs[0].run_id);
          setLatestRunDetail(detail);
        } catch (e) {
          errs.latestDetail = e instanceof Error ? e.message : 'Failed to load latest run detail';
        }
      }

      setErrors(errs);
      setLoading(false);
    });
  }, [evalType, trendDays]);

  // --- Fetch runs data ---
  const fetchRuns = useCallback(async () => {
    try {
      const data = await getEvalRuns({
        type: evalType,
        limit: 20,
        offset: runsPage * 20,
      });
      setRuns(data.runs);
      setRunsTotal(data.total);
    } catch (e) {
      setErrors(prev => ({ ...prev, runs: e instanceof Error ? e.message : 'Failed to load runs' }));
    }
  }, [evalType, runsPage]);

  useEffect(() => {
    if (tab === 'runs') fetchRuns();
  }, [tab, fetchRuns]);

  // --- Sort runs client-side ---
  const sortedRuns = useMemo(() => {
    const sorted = [...runs].sort((a, b) => {
      const aVal = a[runsSortCol as keyof EvalRunSummary];
      const bVal = b[runsSortCol as keyof EvalRunSummary];
      if (typeof aVal === 'number' && typeof bVal === 'number') {
        return runsSortDir === 'asc' ? aVal - bVal : bVal - aVal;
      }
      const aStr = String(aVal ?? '');
      const bStr = String(bVal ?? '');
      return runsSortDir === 'asc' ? aStr.localeCompare(bStr) : bStr.localeCompare(aStr);
    });
    return sorted;
  }, [runs, runsSortCol, runsSortDir]);

  const handleSort = (col: string) => {
    if (runsSortCol === col) {
      setRunsSortDir(d => d === 'asc' ? 'desc' : 'asc');
    } else {
      setRunsSortCol(col);
      setRunsSortDir('desc');
    }
  };

  // --- Derive hero metrics from latest run ---
  const latestRun = latestRunDetail as EvalRunSummary | null;
  const currentBaseline = evalType !== 'all' ? baselines[evalType] ?? null : null;

  // --- Eval type status badges ---
  const typeStatusMap = useMemo(() => {
    const m: Record<string, EvalTypeSummary> = {};
    for (const t of evalTypes) m[t.eval_type] = t;
    return m;
  }, [evalTypes]);

  // --- Tab definitions ---
  const tabs: { key: Tab; label: string }[] = [
    { key: 'dashboard', label: 'Dashboard' },
    { key: 'runs', label: 'Runs' },
  ];

  return (
    <div className="p-6 max-w-7xl mx-auto space-y-6">
      {/* Header row */}
      <div className="flex items-center justify-between flex-wrap gap-4">
        <h1 className="text-2xl font-bold text-[var(--text-primary)]">Benchmarks</h1>

        {/* Eval Type Selector */}
        <div className="flex items-center gap-2">
          {EVAL_TYPE_OPTIONS.map(opt => {
            const status = opt.value !== 'all' ? typeStatusMap[opt.value] : null;
            const active = evalType === opt.value;
            return (
              <button
                key={opt.value}
                onClick={() => { setEvalType(opt.value); setRunsPage(0); }}
                className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-sm font-medium transition-colors ${
                  active
                    ? 'text-white'
                    : 'text-[var(--text-muted)] hover:text-[var(--text-primary)] bg-[var(--bg-surface)] border border-[var(--border)]'
                }`}
                style={active ? { backgroundColor: opt.color } : undefined}
              >
                {opt.label}
                {status?.last_run_status && (
                  <span className={`inline-block w-2 h-2 rounded-full ${
                    status.last_run_status === 'pass' ? 'bg-emerald-400'
                      : status.last_run_status === 'warning' ? 'bg-amber-400'
                      : 'bg-red-400'
                  }`} />
                )}
              </button>
            );
          })}
        </div>
      </div>

      {/* Tab bar */}
      <div className="flex gap-1 border-b border-[var(--border)]">
        {tabs.map(t => (
          <button
            key={t.key}
            onClick={() => setTab(t.key)}
            className={`px-4 py-2 text-sm font-medium border-b-2 transition-colors ${
              tab === t.key
                ? 'border-blue-500 text-blue-500'
                : 'border-transparent text-[var(--text-muted)] hover:text-[var(--text-primary)]'
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      {/* ===== Dashboard Tab ===== */}
      {tab === 'dashboard' && (
        <div className="space-y-6">
          {/* Hero KPI Cards */}
          {loading ? (
            <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
              {[1, 2, 3, 4].map(i => (
                <div key={i} className="h-28 bg-[var(--bg-surface)] animate-pulse rounded-xl border border-[var(--border)]" />
              ))}
            </div>
          ) : latestRun ? (
            <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
              <KPICard
                label="Success Rate"
                value={`${(latestRun.success_rate * 100).toFixed(1)}%`}
                delta={latestRun.deltas?.success_rate ?? null}
              />
              <KPICard
                label="Avg Confidence"
                value={latestRun.avg_confidence.toFixed(2)}
                delta={latestRun.deltas?.avg_confidence ?? null}
              />
              <KPICard
                label="Avg Latency"
                value={`${latestRun.avg_latency_ms.toFixed(0)}ms`}
                delta={latestRun.deltas?.avg_latency_ms ?? null}
                invertDelta
              />
              <KPICard
                label="Last Run"
                value={formatRelativeTime(latestRun.timestamp)}
                delta={null}
              />
            </div>
          ) : (
            <div className="rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] p-6 text-center text-[var(--text-muted)]">
              No eval runs found. Run <code className="px-1 py-0.5 bg-[var(--bg-card)] rounded text-xs">eval_loop.py run</code> to create one.
            </div>
          )}

          {/* Score Trend Chart */}
          {loading ? (
            <div className="h-80 bg-[var(--bg-surface)] animate-pulse rounded-xl border border-[var(--border)]" />
          ) : errors.trends ? (
            <div className="rounded-xl border border-red-500/30 bg-red-500/5 p-4 text-sm text-red-400">{errors.trends}</div>
          ) : trends.length > 0 ? (
            <ScoreTrendChart
              data={trends}
              baselines={currentBaseline}
              days={trendDays}
              onDaysChange={setTrendDays}
            />
          ) : null}

          {/* Category + Role Row */}
          <div className="grid lg:grid-cols-2 gap-6">
            {/* By Category */}
            {loading ? (
              <div className="h-64 bg-[var(--bg-surface)] animate-pulse rounded-xl border border-[var(--border)]" />
            ) : latestRunDetail?.by_category ? (
              <CategoryBreakdown data={latestRunDetail.by_category} />
            ) : null}

            {/* By Role Heatmap */}
            {loading ? (
              <div className="h-64 bg-[var(--bg-surface)] animate-pulse rounded-xl border border-[var(--border)]" />
            ) : (
              <RoleHeatmap runDetail={latestRunDetail} />
            )}
          </div>

          {/* Regression Alerts */}
          {loading ? (
            <div className="h-24 bg-[var(--bg-surface)] animate-pulse rounded-xl border border-[var(--border)]" />
          ) : (
            <RegressionAlerts latestRun={latestRun} baselines={currentBaseline} />
          )}
        </div>
      )}

      {/* ===== Runs Tab ===== */}
      {tab === 'runs' && (
        <div className="space-y-4">
          {errors.runs && (
            <div className="rounded-xl border border-red-500/30 bg-red-500/5 p-4 text-sm text-red-400">{errors.runs}</div>
          )}
          <RunsTable
            runs={sortedRuns}
            total={runsTotal}
            page={runsPage}
            pageSize={20}
            onPageChange={setRunsPage}
            sortColumn={runsSortCol}
            sortDirection={runsSortDir}
            onSort={handleSort}
          />
        </div>
      )}
    </div>
  );
}
```

---

## 7. Navigation Changes

### 7.1 constants.ts

**File**: `ui/src/lib/constants.ts`

Add a new "Evaluation" nav group between "Context" and "Demo Clients":

```typescript
// ADD after the 'Context' group, before 'Demo Clients':
{ group: 'Evaluation', items: [
  { path: '/benchmarks', label: 'Benchmarks', icon: 'BarChart3', shortcut: '', enabled: true },
]},
```

The full `NAV_ITEMS` array becomes:

```typescript
export const NAV_ITEMS: NavGroup[] = [
  { group: 'Explore', items: [
    { path: '/',         label: 'Overview',   icon: 'LayoutDashboard', shortcut: '1', enabled: true },
    { path: '/explore',  label: 'Explore',    icon: 'Search',          shortcut: '2', enabled: true },
    { path: '/graph',    label: 'Graph',      icon: 'Network',         shortcut: '3', enabled: true },
    { path: '/lineage',  label: 'Lineage',    icon: 'GitBranch',       shortcut: '4', enabled: true },
    { path: '/glossary', label: 'Glossary',   icon: 'BookOpen',        shortcut: '5', enabled: true },
  ]},
  { group: 'Intelligence', items: [
    { path: '/paths',      label: 'Paths',      icon: 'Route',       shortcut: '6', enabled: true },
    { path: '/governance', label: 'Governance', icon: 'Shield',       shortcut: '7', enabled: true },
    { path: '/patterns',   label: 'Patterns',   icon: 'Layers',      shortcut: '8', enabled: true },
    { path: '/health',     label: 'Health',     icon: 'HeartPulse',   shortcut: '9', enabled: true },
  ]},
  { group: 'Context', items: [
    { path: '/context', label: 'Context', icon: 'Brain', shortcut: '0', enabled: true },
  ]},
  { group: 'Evaluation', items: [
    { path: '/benchmarks', label: 'Benchmarks', icon: 'BarChart3', shortcut: '', enabled: true },
  ]},
  { group: 'Demo Clients', items: [
    { path: '/demo/nl2sql',        label: 'NL2SQL',        icon: 'MessageSquare', shortcut: '', enabled: true },
    { path: '/demo/sql-assistant', label: 'SQL Assistant',  icon: 'Code',          shortcut: '', enabled: true },
    { path: '/demo/nl2metadata',   label: 'NL2 Metadata',  icon: 'Database',      shortcut: '', enabled: true },
  ]},
];
```

### 7.2 App.tsx

**File**: `ui/src/App.tsx`

Add the import and route:

```typescript
// Add import (after the Context import):
import Benchmarks from './pages/Benchmarks.tsx';

// Add route (after /context, before /demo/nl2sql):
<Route path="/benchmarks" element={<Benchmarks />} />
```

### 7.3 WorkspaceRail.tsx

**File**: `ui/src/components/shell/WorkspaceRail.tsx`

Add `BarChart3` to the lucide-react import and the `ICON_MAP`:

```typescript
// Update import:
import {
  LayoutDashboard, Search, Network, GitBranch, BookOpen,
  Route, Shield, Layers, HeartPulse, Brain,
  MessageSquare, Code, Database,
  Sun, Moon,
  BarChart3,
} from 'lucide-react';

// Update ICON_MAP:
const ICON_MAP: Record<string, React.ComponentType<{ size?: number }>> = {
  LayoutDashboard, Search, Network, GitBranch, BookOpen,
  Route, Shield, Layers, HeartPulse, Brain,
  MessageSquare, Code, Database,
  BarChart3,
};
```

---

## 8. Loading States and Error Handling

### Loading Pattern

Every data section uses `animate-pulse` skeleton placeholders that match the expected layout dimensions:

| Section | Skeleton |
|---------|----------|
| KPI cards | 4x `h-28 rounded-xl` divs in a 4-column grid |
| Trend chart | 1x `h-80 rounded-xl` div |
| Category breakdown | 1x `h-64 rounded-xl` div |
| Role heatmap | 1x `h-64 rounded-xl` div |
| Regression alerts | 1x `h-24 rounded-xl` div |
| Run detail expand | 2x divs (`h-4 w-1/3` + `h-20`) |

### Error Pattern

Follows the existing pattern from `Health.tsx`:

1. **API-level errors**: Caught in `Promise.allSettled`, stored in `errors` state map keyed by data source
2. **Display**: Red-tinted banner (`border-red-500/30 bg-red-500/5 text-red-400`) when a specific dataset fails
3. **Partial failure**: Other sections still render; only the failed section shows an error
4. **No data**: Informational message with CLI instructions (e.g., "Run `eval_loop.py run` to create one")

### Error Resilience Rules

1. The page always renders even if all API calls fail.
2. Each section independently handles its own error state.
3. The eval type selector and tab bar always render regardless of data state.
4. Null/undefined checks before accessing nested properties (e.g., `latestRun?.deltas?.success_rate ?? null`).
5. `getEvalRunDetail` failure in `RunsTable` shows "Failed to load run detail" inline, does not break the table.

---

## 9. Testing Strategy

### Unit Tests

**File**: `ui/src/test/benchmarks/KPICard.test.tsx`

```typescript
import { render, screen } from '@testing-library/react';
import KPICard from '../../components/benchmarks/KPICard';

describe('KPICard', () => {
  it('renders label and value', () => {
    render(<KPICard label="Success Rate" value="72.3%" delta={null} />);
    expect(screen.getByText('Success Rate')).toBeInTheDocument();
    expect(screen.getByText('72.3%')).toBeInTheDocument();
  });

  it('shows positive delta in green', () => {
    render(<KPICard label="Success Rate" value="72.3%" delta={0.031} />);
    const delta = screen.getByText(/\+0\.03/);
    expect(delta.closest('div')).toHaveClass('text-emerald-500');
  });

  it('shows negative delta in red', () => {
    render(<KPICard label="Success Rate" value="69.2%" delta={-0.031} />);
    const delta = screen.getByText(/-0\.03/);
    expect(delta.closest('div')).toHaveClass('text-red-500');
  });

  it('inverts delta color for latency', () => {
    render(<KPICard label="Avg Latency" value="2100ms" delta={-300} invertDelta />);
    // Negative latency delta = improvement = green
    const delta = screen.getByText(/300/);
    expect(delta.closest('div')).toHaveClass('text-emerald-500');
  });

  it('renders no delta when null', () => {
    render(<KPICard label="Last Run" value="2h ago" delta={null} />);
    expect(screen.queryByText(/\+/)).not.toBeInTheDocument();
  });
});
```

**File**: `ui/src/test/benchmarks/RegressionAlerts.test.tsx`

```typescript
import { render, screen } from '@testing-library/react';
import RegressionAlerts from '../../components/benchmarks/RegressionAlerts';
import type { EvalRunSummary, BaselineScores } from '../../api/types';

const makeRun = (overrides: Partial<EvalRunSummary> = {}): EvalRunSummary => ({
  run_id: 'run1',
  eval_type: 'nl2sql',
  timestamp: new Date().toISOString(),
  git_commit: 'abc1234',
  git_branch: 'main',
  total_runs: 450,
  questions: 75,
  roles: 6,
  success_rate: 0.65,
  clarification_rate: 0.15,
  error_rate: 0.20,
  validation_pass_rate: 0.60,
  table_match_rate: 0.75,
  avg_confidence: 0.60,
  avg_latency_ms: 2500,
  deltas: null,
  ...overrides,
});

const makeBaseline = (overrides: Partial<BaselineScores> = {}): BaselineScores => ({
  success_rate: 0.72,
  avg_confidence: 0.67,
  avg_latency_ms: 2100,
  validation_pass_rate: 0.69,
  table_match_rate: 0.81,
  established_at: '2026-02-01T00:00:00Z',
  run_id: 'baseline1',
  ...overrides,
});

describe('RegressionAlerts', () => {
  it('shows green checkmark when no regressions', () => {
    const run = makeRun({ success_rate: 0.75, avg_confidence: 0.70, validation_pass_rate: 0.72, table_match_rate: 0.83 });
    render(<RegressionAlerts latestRun={run} baselines={makeBaseline()} />);
    expect(screen.getByText('All metrics within baseline thresholds')).toBeInTheDocument();
  });

  it('shows regression when success rate drops >5%', () => {
    const run = makeRun({ success_rate: 0.65 }); // 0.65 vs baseline 0.72 = -9.7%
    render(<RegressionAlerts latestRun={run} baselines={makeBaseline()} />);
    expect(screen.getByText('Success Rate')).toBeInTheDocument();
  });

  it('shows no baseline message when baselines null', () => {
    render(<RegressionAlerts latestRun={makeRun()} baselines={null} />);
    expect(screen.getByText(/No baseline established/)).toBeInTheDocument();
  });
});
```

**File**: `ui/src/test/benchmarks/RoleHeatmap.test.tsx`

```typescript
import { render, screen } from '@testing-library/react';
import RoleHeatmap from '../../components/benchmarks/RoleHeatmap';
import type { EvalRunDetail } from '../../api/types';

describe('RoleHeatmap', () => {
  it('renders empty state when no data', () => {
    render(<RoleHeatmap runDetail={null} />);
    expect(screen.getByText(/No role breakdown data/)).toBeInTheDocument();
  });

  it('renders grid with roles and categories', () => {
    const detail: EvalRunDetail = {
      run_id: 'run1', eval_type: 'nl2sql', timestamp: '', git_commit: '', git_branch: '',
      total_runs: 6, questions: 1, roles: 2,
      success_rate: 0.5, clarification_rate: 0.25, error_rate: 0.25,
      validation_pass_rate: 0.5, table_match_rate: 0.5, avg_confidence: 0.5, avg_latency_ms: 1000,
      deltas: null,
      by_category: {},
      by_role: {},
      results: [
        { question_id: 'Q1', question_text: 'test', category: 'revenue', role: 'FINANCE',
          pipeline_status: 'SUCCESS', confidence: 0.8, total_time_ms: 100,
          concepts_extracted: [], ambiguities_detected: [], clarification_question: null,
          tables_selected: [], join_paths_found: 0, validation_pass: true, validation_errors: [],
          table_match: true, disambiguation_correct: true, error_message: null },
        { question_id: 'Q1', question_text: 'test', category: 'revenue', role: 'SALES',
          pipeline_status: 'ERROR', confidence: null, total_time_ms: 200,
          concepts_extracted: [], ambiguities_detected: [], clarification_question: null,
          tables_selected: [], join_paths_found: 0, validation_pass: false, validation_errors: [],
          table_match: false, disambiguation_correct: null, error_message: 'fail' },
      ],
    };

    render(<RoleHeatmap runDetail={detail} />);
    expect(screen.getByText('finance')).toBeInTheDocument();
    expect(screen.getByText('sales')).toBeInTheDocument();
    expect(screen.getByText('100%')).toBeInTheDocument(); // FINANCE success
    expect(screen.getByText('0%')).toBeInTheDocument();   // SALES error
  });
});
```

### API Module Tests

**File**: `ui/src/test/api/eval.test.ts`

```typescript
import { vi, describe, it, expect, beforeEach } from 'vitest';
import client from '../../api/client';
import { getEvalTypes, getEvalRuns, getEvalRunDetail, getEvalTrends, getEvalBaselines } from '../../api/eval';

vi.mock('../../api/client');

const mockGet = vi.mocked(client.get);

describe('eval API module', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('getEvalTypes calls /eval/types', async () => {
    mockGet.mockResolvedValueOnce({ data: [{ eval_type: 'nl2sql', display_name: 'NL2SQL', total_runs: 5, last_run_timestamp: null, last_run_status: null }] });
    const result = await getEvalTypes();
    expect(mockGet).toHaveBeenCalledWith('/eval/types');
    expect(result).toHaveLength(1);
  });

  it('getEvalRuns passes type filter', async () => {
    mockGet.mockResolvedValueOnce({ data: { runs: [], total: 0 } });
    await getEvalRuns({ type: 'nl2sql', limit: 20, offset: 0 });
    expect(mockGet).toHaveBeenCalledWith('/eval/runs', { params: { type: 'nl2sql', limit: 20, offset: 0 } });
  });

  it('getEvalRuns omits type for "all"', async () => {
    mockGet.mockResolvedValueOnce({ data: { runs: [], total: 0 } });
    await getEvalRuns({ type: 'all', limit: 10, offset: 0 });
    expect(mockGet).toHaveBeenCalledWith('/eval/runs', { params: { limit: 10, offset: 0 } });
  });

  it('getEvalRunDetail calls /eval/runs/{id}', async () => {
    mockGet.mockResolvedValueOnce({ data: { run_id: 'r1' } });
    await getEvalRunDetail('r1');
    expect(mockGet).toHaveBeenCalledWith('/eval/runs/r1');
  });

  it('getEvalTrends calls /eval/trends with params', async () => {
    mockGet.mockResolvedValueOnce({ data: [] });
    await getEvalTrends({ type: 'graph_traversal', days: 60 });
    expect(mockGet).toHaveBeenCalledWith('/eval/trends', { params: { type: 'graph_traversal', days: 60 } });
  });

  it('getEvalBaselines calls /eval/baselines', async () => {
    mockGet.mockResolvedValueOnce({ data: {} });
    await getEvalBaselines();
    expect(mockGet).toHaveBeenCalledWith('/eval/baselines');
  });
});
```

### Integration Tests (Manual)

These require the Graph API running on port 8000 with the eval router mounted:

1. Navigate to `/benchmarks` -- page loads without errors
2. Select each eval type -- all sections update, no console errors
3. Switch between Dashboard and Runs tabs -- data loads correctly
4. Click a run row to expand -- detail loads and renders category/role tables
5. Change trend days (30/60/90) -- chart re-fetches and renders
6. Toggle trend series on/off -- lines appear/disappear
7. Verify responsive layout at 768px, 1024px, 1440px breakpoints

---

## 10. Implementation Sequence

Execute in this order. After each step, verify with `npx tsc --noEmit && npx vite build`.

### Step 1: TypeScript Types
Add all eval-related interfaces to `ui/src/api/types.ts` (Section 3).

### Step 2: API Service Module
Create `ui/src/api/eval.ts` (Section 4).

### Step 3: KPICard Component
Create `ui/src/components/benchmarks/KPICard.tsx` (Section 5.1).

### Step 4: ScoreTrendChart Component
Create `ui/src/components/benchmarks/ScoreTrendChart.tsx` (Section 5.2).

### Step 5: CategoryBreakdown Component
Create `ui/src/components/benchmarks/CategoryBreakdown.tsx` (Section 5.3).

### Step 6: RoleHeatmap Component
Create `ui/src/components/benchmarks/RoleHeatmap.tsx` (Section 5.4).

### Step 7: RegressionAlerts Component
Create `ui/src/components/benchmarks/RegressionAlerts.tsx` (Section 5.6).

### Step 8: RunsTable Component
Create `ui/src/components/benchmarks/RunsTable.tsx` (Section 5.5).

### Step 9: Benchmarks Page
Create `ui/src/pages/Benchmarks.tsx` (Section 6).

### Step 10: Navigation Wiring
1. Edit `ui/src/lib/constants.ts` -- add "Evaluation" nav group (Section 7.1)
2. Edit `ui/src/components/shell/WorkspaceRail.tsx` -- add `BarChart3` icon (Section 7.3)
3. Edit `ui/src/App.tsx` -- add import and route (Section 7.2)

### Step 11: Tests
Create test files (Section 9). Run `cd ui && npx vitest run`.

### Step 12: Verification
1. `cd ui && npx tsc --noEmit` -- TypeScript compiles clean
2. `cd ui && npx vite build` -- production build succeeds
3. Start API + UI, navigate to `/benchmarks`, verify all sections render

---

## 11. File Inventory

### New Files (8)

| File | Purpose | Lines (est.) |
|------|---------|-------------|
| `ui/src/api/eval.ts` | API service module for eval endpoints | 65 |
| `ui/src/components/benchmarks/KPICard.tsx` | Hero metric card with delta indicator | 50 |
| `ui/src/components/benchmarks/ScoreTrendChart.tsx` | Multi-line trend chart with baselines | 120 |
| `ui/src/components/benchmarks/CategoryBreakdown.tsx` | Horizontal stacked bar chart | 75 |
| `ui/src/components/benchmarks/RoleHeatmap.tsx` | Role x category heatmap grid | 135 |
| `ui/src/components/benchmarks/RunsTable.tsx` | Paginated run history with expandable rows | 225 |
| `ui/src/components/benchmarks/RegressionAlerts.tsx` | Regression warning list | 130 |
| `ui/src/pages/Benchmarks.tsx` | Main page with tabs, eval selector, data fetching | 260 |

### Modified Files (3)

| File | Change |
|------|--------|
| `ui/src/api/types.ts` | Append ~90 lines of eval type interfaces |
| `ui/src/lib/constants.ts` | Add "Evaluation" nav group (3 lines) |
| `ui/src/components/shell/WorkspaceRail.tsx` | Add `BarChart3` to import + ICON_MAP (2 lines) |
| `ui/src/App.tsx` | Add import + route (2 lines) |

### Test Files (4)

| File | Purpose |
|------|---------|
| `ui/src/test/benchmarks/KPICard.test.tsx` | KPICard rendering + delta logic |
| `ui/src/test/benchmarks/RegressionAlerts.test.tsx` | Regression detection + display |
| `ui/src/test/benchmarks/RoleHeatmap.test.tsx` | Heatmap grid rendering |
| `ui/src/test/api/eval.test.ts` | API module URL construction |

---

## 12. Design Decisions

| # | Decision | Rationale |
|---|----------|-----------|
| 1 | Derive heatmap from `results[]` array rather than pre-aggregated `by_role_by_category` | API returns individual results; computing the cross-tabulation client-side avoids a new backend endpoint and keeps the API schema simpler |
| 2 | Client-side sort for RunsTable (current page only) | Server-side sort would require adding `sort_by` + `sort_dir` query params to the API. Client-side is adequate for 20-row pages. If the API adds sort support later, switching is trivial |
| 3 | Trend chart shows percentages (0-100) not decimals (0-1) | More intuitive for humans; multiply API values by 100 in chart data transform |
| 4 | Latency excluded from trend chart by default | Latency is on a different scale (ms vs percentage); showing it by default makes the y-axis unreadable. Users can toggle it on |
| 5 | No keyboard shortcut for Benchmarks | All 0-9 shortcuts are taken. PRD F5 confirms "none" |
| 6 | RegressionAlerts computes regressions client-side | Keeps the component self-contained. If the API returns regressions in the future, the component can switch to consuming that data |
| 7 | `EvalTypeSelector` is inline in Benchmarks.tsx, not a separate component | Used only on this page; extracting would add a file for ~20 lines of JSX. If Phase 23.4 reuses it, extract then |
| 8 | RunsTable fetches detail on expand (lazy load) | Avoids loading 20 full run details on page load. Detail includes `results[]` which can be hundreds of items |

---

## 13. Acceptance Criteria

| ID | Criterion | Verification |
|----|-----------|-------------|
| AC1 | "Evaluation" group appears in nav rail below "Context", above "Demo Clients" | Visual inspection |
| AC2 | "Benchmarks" nav item with BarChart3 icon navigates to `/benchmarks` | Click navigation |
| AC3 | Eval type selector shows All Types / NL2SQL / Graph Traversal / Context Assembly | Visual inspection |
| AC4 | Selecting an eval type re-fetches all dashboard and runs data | Network tab inspection |
| AC5 | Dashboard tab shows 4 KPI cards with values and deltas | Visual inspection with API data |
| AC6 | Score trend chart renders with toggleable series and day range selector | Interact with toggles |
| AC7 | Baseline reference lines appear on trend chart when baselines exist | Visual inspection |
| AC8 | Category breakdown shows horizontal stacked bars | Visual inspection |
| AC9 | Role heatmap shows colored grid with correct color scale | Visual inspection |
| AC10 | Regression alerts show green checkmark when no regressions | Set baseline equal to current |
| AC11 | Regression alerts show warnings/criticals when metrics regress | Set baseline higher than current |
| AC12 | Runs tab shows paginated table with all columns | Visual inspection |
| AC13 | Clicking a run row expands to show category and role breakdown | Click and inspect |
| AC14 | Delta badges on run rows show green/red appropriately | Visual inspection |
| AC15 | Pagination controls work (prev/next) | Click through pages |
| AC16 | Column sort toggles direction on click | Click column headers |
| AC17 | Loading skeletons display during data fetch | Throttle network in DevTools |
| AC18 | API errors show red error banners, other sections still render | Block API endpoint |
| AC19 | `npx tsc --noEmit` passes with zero errors | Terminal |
| AC20 | `npx vite build` succeeds | Terminal |
| AC21 | All unit tests pass: `npx vitest run` | Terminal |

---

## 14. Risks and Mitigations

| Risk | Likelihood | Impact | Mitigation |
|------|-----------|--------|------------|
| Phase 23.2 API not yet implemented when Phase 23.3 starts | Medium | Components render with no data | All components handle null/empty states gracefully. API module is type-safe and ready to connect. Develop against mock data if needed |
| Recharts version incompatibility with `ReferenceLine` label prop | Low | Build error | Pin to Recharts 3.7 (already installed). Tested API is stable |
| Large number of categories (8+) makes heatmap hard to read | Medium | Truncated labels | Category headers truncated to 12 chars with title tooltip. Horizontal scroll enabled on container |
| Eval type selector badges flash on first load | Low | Visual jank | `evalTypes` state initialized to empty array; badges only render when `status` is present |
| `RunsTable` expanded row `Fragment` key warning | Low | React console warning | Both `<tr>` elements have unique `key` props (`run.run_id` and `${run.run_id}-detail`) |

---

## 15. Future Considerations (Phase 23.4)

Phase 23.4 adds two more tabs: **Questions** and **Compare**. This TDD ensures the tab infrastructure supports adding new tabs by:

1. The `Tab` union type can be extended: `type Tab = 'dashboard' | 'runs' | 'questions' | 'compare'`
2. The `tabs` array is declarative and new entries render automatically
3. Data fetching is per-tab (lazy), so new tabs add their own `useEffect` blocks
4. The eval type selector state is page-level, so all tabs automatically filter by it
5. The API module (`eval.ts`) can be extended with `getEvalResults()` and `compareRuns()` functions

No architectural changes are needed for Phase 23.4; only new components and tab entries.
