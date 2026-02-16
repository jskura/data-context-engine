# Phase 23.4 Implementation TDD: Questions & Compare Tabs

**Version**: 1.0
**Date**: 2026-02-11
**Status**: Ready for Implementation
**Depends on**: Phase 23.3 (Benchmarks page with Dashboard + Runs tabs)
**PRD**: `docs/design/BENCHMARKING_PRD.md` (Section 7.5 and 7.6)

---

## 1. Context

Phase 23.3 creates the `/benchmarks` page with four tabs (Dashboard, Runs, Questions, Compare) and implements Dashboard and Runs. Phase 23.4 completes the page by implementing the Questions and Compare tabs.

**Current state**: Benchmarks page exists with Dashboard and Runs tabs functional. Questions and Compare tabs are stubbed (empty or placeholder content). The `ui/src/api/eval.ts` module exists with endpoints for runs, trends, and results.

**Target state**: Questions tab provides drill-down into individual question results across all roles with filtering, expandable rows, and full detail view. Compare tab allows side-by-side comparison of two evaluation runs with summary metrics, per-category diffs, per-role diffs, and question-level status changes.

### Dependencies

- **Phase 23.3 deliverables**: `ui/src/pages/Benchmarks.tsx`, `ui/src/api/eval.ts`, all Dashboard/Runs components
- **Backend API endpoints** (from Phase 23.2):
  - `GET /api/v1/eval/runs/{run_id}/results?category=&role=&status=`
  - `GET /api/v1/eval/compare?run_a={id}&run_b={id}`
  - `GET /api/v1/eval/runs?type=&limit=`
- **Tech stack**: React 19.2, Vite 7.2, TypeScript 5.9, Tailwind CSS 4.1, Recharts 3.7, Axios 1.13, lucide-react

### API Response Shapes

These are the backend response shapes that the frontend must consume.

**GET /api/v1/eval/runs/{run_id}/results**:
```json
{
  "results": [
    {
      "question_id": "Q1.1",
      "question_text": "What was our revenue last quarter?",
      "category": "revenue_disambiguation",
      "role": "FINANCE",
      "pipeline_status": "SUCCESS",
      "confidence": 0.85,
      "total_time_ms": 1200,
      "concepts_extracted": ["revenue", "last quarter"],
      "ambiguities_detected": ["revenue"],
      "clarification_question": null,
      "tables_selected": ["fct_revenue_recognition"],
      "join_paths_found": 2,
      "validation_pass": true,
      "validation_errors": [],
      "table_match": true,
      "disambiguation_correct": true,
      "error_message": null
    }
  ],
  "total": 450
}
```

**GET /api/v1/eval/compare?run_a={id}&run_b={id}**:
```json
{
  "run_a": { /* EvalRunSummary */ },
  "run_b": { /* EvalRunSummary */ },
  "summary_deltas": {
    "success_rate": 0.031,
    "avg_confidence": 0.05,
    "avg_latency_ms": -300,
    "validation_pass_rate": 0.02,
    "table_match_rate": -0.01
  },
  "by_category": {
    "revenue_disambiguation": { "run_a": 0.80, "run_b": 0.85, "delta": 0.05 },
    "customer_metrics": { "run_a": 0.70, "run_b": 0.65, "delta": -0.05 }
  },
  "by_role": {
    "FINANCE": { "run_a": 0.82, "run_b": 0.88, "delta": 0.06 },
    "SALES": { "run_a": 0.75, "run_b": 0.72, "delta": -0.03 }
  },
  "changed_questions": [
    {
      "question_id": "Q1.1",
      "question_text": "What was our revenue last quarter?",
      "category": "revenue_disambiguation",
      "role": "FINANCE",
      "status_a": "ERROR",
      "status_b": "SUCCESS",
      "confidence_a": null,
      "confidence_b": 0.85
    }
  ]
}
```

---

## 2. Component Architecture

### File Inventory

**Files to create** (5 new components):

| File | Description | PRD Reqs |
|------|-------------|----------|
| `ui/src/components/benchmarks/QuestionsTable.tsx` | Filterable, expandable question results table | F18, F19, F20, F21 |
| `ui/src/components/benchmarks/QuestionDetail.tsx` | Full result detail for one question across all eval types | F22 |
| `ui/src/components/benchmarks/RoleResultGrid.tsx` | 6-column grid showing one result per role | F19, F21 |
| `ui/src/components/benchmarks/RunCompare.tsx` | Two-run selector with side-by-side metrics | F24, F25 |
| `ui/src/components/benchmarks/DiffTable.tsx` | Category/role diff visualization with delta highlighting | F26, F27 |

**Files to modify** (2 existing files):

| File | Changes |
|------|---------|
| `ui/src/pages/Benchmarks.tsx` | Wire Questions and Compare tab content to new components |
| `ui/src/api/eval.ts` | Add `compareRuns()` and `getRunResults()` functions |

### Component Dependency Tree

```
Benchmarks.tsx (page)
  |-- Questions tab
  |     |-- QuestionsTable
  |     |     |-- RoleResultGrid (expandable row content)
  |     |-- QuestionDetail (overlay/modal for full detail)
  |
  |-- Compare tab
        |-- RunCompare
              |-- DiffTable (used twice: by-category, by-role)
```

### Data Flow

```
Benchmarks.tsx
  |-- state: evalType, selectedRunId (from Dashboard/Runs tabs or latest run)
  |
  |-- Questions tab:
  |     getRunResults(runId, { category, role, status }) -> results[]
  |     Group results by question_id -> questionMap
  |     QuestionsTable renders questionMap with filters
  |     Expand row -> RoleResultGrid with per-role results
  |     Click question -> QuestionDetail with full result
  |
  |-- Compare tab:
        getRuns(evalType) -> runsList (for dropdowns)
        compareRuns(runA, runB) -> CompareResult
        RunCompare renders summary deltas + DiffTable x2
```

---

## 3. TypeScript Interfaces

### Add to `ui/src/api/types.ts`

```typescript
// --- Eval Types (Phase 23.3 should have added these; verify they exist) ---

export type EvalType = 'nl2sql' | 'graph_traversal' | 'context_assembly';

export type PipelineStatus = 'SUCCESS' | 'CLARIFICATION_NEEDED' | 'LOW_CONFIDENCE' | 'ERROR';
export type GraphTraversalStatus = 'SUCCESS' | 'NOT_FOUND' | 'ERROR';
export type ContextAssemblyStatus = 'SUCCESS' | 'ERROR';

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

export interface EvalResultItem {
  question_id: string;
  question_text: string;
  category: string;
  role: string;
  pipeline_status: PipelineStatus;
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

export interface GraphTraversalResult {
  question_id: string;
  question_text: string;
  category: string;
  entities_expected: string[];
  entities_found: string[];
  entity_recall: number;
  entity_precision: number;
  path_expected: string[] | null;
  path_found: string[] | null;
  path_correct: boolean | null;
  same_as_expected: boolean | null;
  same_as_found: boolean | null;
  latency_ms: number;
  status: GraphTraversalStatus;
  error_message: string | null;
}

export interface ContextAssemblyResult {
  question_id: string;
  question_text: string;
  role: string;
  tables_in_context: string[];
  tables_expected: string[];
  table_coverage: number;
  terms_resolved: Record<string, string>;
  term_resolution_accuracy: number;
  token_count: number;
  keyword_discoveries: number;
  embedding_discoveries: number;
  pipeline_latency_ms: number;
  status: ContextAssemblyStatus;
  error_message: string | null;
}

// Union type for results across all eval types
export type AnyEvalResult = EvalResultItem | GraphTraversalResult | ContextAssemblyResult;

// --- Compare Types ---

export interface CategoryDiff {
  run_a: number;
  run_b: number;
  delta: number;
}

export interface RoleDiff {
  run_a: number;
  run_b: number;
  delta: number;
}

export interface ChangedQuestion {
  question_id: string;
  question_text: string;
  category: string;
  role: string;
  status_a: string;
  status_b: string;
  confidence_a: number | null;
  confidence_b: number | null;
}

export interface CompareResult {
  run_a: EvalRunSummary;
  run_b: EvalRunSummary;
  summary_deltas: Record<string, number>;
  by_category: Record<string, CategoryDiff>;
  by_role: Record<string, RoleDiff>;
  changed_questions: ChangedQuestion[];
}

export interface EvalResultsResponse {
  results: EvalResultItem[];
  total: number;
}

export interface EvalRunsResponse {
  runs: EvalRunSummary[];
  total: number;
}
```

---

## 4. API Service Additions

### Modify `ui/src/api/eval.ts`

Phase 23.3 should have created this file with `getRuns()`, `getRunDetail()`, `getTrends()`, etc. Phase 23.4 adds two functions.

Add these exports to the existing `ui/src/api/eval.ts`:

```typescript
import client from './client.ts';
import type {
  EvalResultsResponse,
  CompareResult,
  EvalType,
} from './types.ts';

// --- Phase 23.4 additions ---

export interface ResultFilters {
  category?: string;
  role?: string;
  status?: string;
}

export async function getRunResults(
  runId: string,
  filters?: ResultFilters
): Promise<EvalResultsResponse> {
  const params: Record<string, string> = {};
  if (filters?.category) params.category = filters.category;
  if (filters?.role) params.role = filters.role;
  if (filters?.status) params.status = filters.status;
  const { data } = await client.get(`/eval/runs/${runId}/results`, { params });
  return data;
}

export async function compareRuns(
  runA: string,
  runB: string
): Promise<CompareResult> {
  const { data } = await client.get('/eval/compare', {
    params: { run_a: runA, run_b: runB },
  });
  return data;
}
```

---

## 5. QuestionsTable Component

### Props Interface

```typescript
import type { EvalResultItem, EvalType } from '../../api/types.ts';

interface QuestionsTableProps {
  results: EvalResultItem[];
  evalType: EvalType;
  loading: boolean;
  onQuestionClick: (questionId: string) => void;
}
```

### Full TSX Code

**File**: `ui/src/components/benchmarks/QuestionsTable.tsx`

```tsx
import { useState, useMemo } from 'react';
import { ChevronDown, ChevronRight, Search, Filter } from 'lucide-react';
import RoleResultGrid from './RoleResultGrid.tsx';
import type { EvalResultItem, EvalType, PipelineStatus } from '../../api/types.ts';

// --- Status color helpers ---

const STATUS_COLORS: Record<string, { bg: string; text: string; label: string }> = {
  SUCCESS: { bg: 'bg-emerald-500/10', text: 'text-emerald-400', label: 'Success' },
  CLARIFICATION_NEEDED: { bg: 'bg-amber-500/10', text: 'text-amber-400', label: 'Clarification' },
  LOW_CONFIDENCE: { bg: 'bg-amber-500/10', text: 'text-amber-400', label: 'Low Confidence' },
  ERROR: { bg: 'bg-red-500/10', text: 'text-red-400', label: 'Error' },
  NOT_FOUND: { bg: 'bg-red-500/10', text: 'text-red-400', label: 'Not Found' },
};

function StatusBadge({ status }: { status: string }) {
  const colors = STATUS_COLORS[status] ?? { bg: 'bg-slate-500/10', text: 'text-slate-400', label: status };
  return (
    <span className={`inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium ${colors.bg} ${colors.text}`}>
      {colors.label}
    </span>
  );
}

// --- Grouped question type ---

interface QuestionGroup {
  questionId: string;
  questionText: string;
  category: string;
  results: EvalResultItem[];
  latestStatus: PipelineStatus;
  latestConfidence: number | null;
  successCount: number;
  errorCount: number;
}

// --- Props ---

interface QuestionsTableProps {
  results: EvalResultItem[];
  evalType: EvalType;
  loading: boolean;
  onQuestionClick: (questionId: string) => void;
}

// --- Unique values extractor ---

function uniqueValues(items: EvalResultItem[], key: keyof EvalResultItem): string[] {
  const set = new Set<string>();
  for (const item of items) {
    const val = item[key];
    if (typeof val === 'string') set.add(val);
  }
  return Array.from(set).sort();
}

// --- Component ---

export default function QuestionsTable({ results, evalType, loading, onQuestionClick }: QuestionsTableProps) {
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [filterCategory, setFilterCategory] = useState<string>('');
  const [filterStatus, setFilterStatus] = useState<string>('');
  const [searchText, setSearchText] = useState<string>('');
  const [sortField, setSortField] = useState<'questionId' | 'category' | 'latestStatus' | 'latestConfidence'>('questionId');
  const [sortDir, setSortDir] = useState<'asc' | 'desc'>('asc');

  // Available filter values
  const categories = useMemo(() => uniqueValues(results, 'category'), [results]);
  const statuses = useMemo(() => uniqueValues(results, 'pipeline_status'), [results]);

  // Group results by question_id
  const questionGroups = useMemo<QuestionGroup[]>(() => {
    const map = new Map<string, EvalResultItem[]>();
    for (const r of results) {
      const existing = map.get(r.question_id) ?? [];
      existing.push(r);
      map.set(r.question_id, existing);
    }

    return Array.from(map.entries()).map(([questionId, items]) => {
      const first = items[0];
      const successCount = items.filter(i => i.pipeline_status === 'SUCCESS').length;
      const errorCount = items.filter(i => i.pipeline_status === 'ERROR').length;

      // Latest status: pick the most informative single status
      // Priority: ERROR > CLARIFICATION_NEEDED > LOW_CONFIDENCE > SUCCESS
      let latestStatus: PipelineStatus = 'SUCCESS';
      if (errorCount > 0) latestStatus = 'ERROR';
      else if (items.some(i => i.pipeline_status === 'CLARIFICATION_NEEDED')) latestStatus = 'CLARIFICATION_NEEDED';
      else if (items.some(i => i.pipeline_status === 'LOW_CONFIDENCE')) latestStatus = 'LOW_CONFIDENCE';

      // Latest confidence: average across non-null
      const confs = items.map(i => i.confidence).filter((c): c is number => c !== null);
      const latestConfidence = confs.length > 0 ? confs.reduce((a, b) => a + b, 0) / confs.length : null;

      return {
        questionId,
        questionText: first.question_text,
        category: first.category,
        results: items,
        latestStatus,
        latestConfidence,
        successCount,
        errorCount,
      };
    });
  }, [results]);

  // Filter
  const filtered = useMemo(() => {
    return questionGroups.filter(q => {
      if (filterCategory && q.category !== filterCategory) return false;
      if (filterStatus && q.latestStatus !== filterStatus) return false;
      if (searchText) {
        const lower = searchText.toLowerCase();
        if (
          !q.questionId.toLowerCase().includes(lower) &&
          !q.questionText.toLowerCase().includes(lower)
        ) {
          return false;
        }
      }
      return true;
    });
  }, [questionGroups, filterCategory, filterStatus, searchText]);

  // Sort
  const sorted = useMemo(() => {
    return [...filtered].sort((a, b) => {
      let cmp = 0;
      switch (sortField) {
        case 'questionId':
          cmp = a.questionId.localeCompare(b.questionId, undefined, { numeric: true });
          break;
        case 'category':
          cmp = a.category.localeCompare(b.category);
          break;
        case 'latestStatus':
          cmp = a.latestStatus.localeCompare(b.latestStatus);
          break;
        case 'latestConfidence': {
          const aConf = a.latestConfidence ?? -1;
          const bConf = b.latestConfidence ?? -1;
          cmp = aConf - bConf;
          break;
        }
      }
      return sortDir === 'asc' ? cmp : -cmp;
    });
  }, [filtered, sortField, sortDir]);

  const handleSort = (field: typeof sortField) => {
    if (sortField === field) {
      setSortDir(d => (d === 'asc' ? 'desc' : 'asc'));
    } else {
      setSortField(field);
      setSortDir('asc');
    }
  };

  const toggleExpand = (id: string) => {
    setExpandedId(prev => (prev === id ? null : id));
  };

  const SortIcon = ({ field }: { field: typeof sortField }) => {
    if (sortField !== field) return null;
    return <span className="ml-1 text-xs">{sortDir === 'asc' ? '\u2191' : '\u2193'}</span>;
  };

  if (loading) {
    return (
      <div className="space-y-3">
        {[1, 2, 3, 4, 5].map(i => (
          <div key={i} className="h-12 bg-[var(--bg-card)] animate-pulse rounded-lg" />
        ))}
      </div>
    );
  }

  if (results.length === 0) {
    return (
      <div className="rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] p-8 text-center">
        <p className="text-sm text-[var(--text-muted)]">No results found. Run an evaluation first.</p>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      {/* Filter bar */}
      <div className="flex flex-wrap items-center gap-3">
        {/* Search */}
        <div className="relative flex-1 min-w-[200px]">
          <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-[var(--text-muted)]" />
          <input
            type="text"
            placeholder="Search questions..."
            value={searchText}
            onChange={e => setSearchText(e.target.value)}
            className="w-full pl-9 pr-3 py-2 text-sm rounded-lg border border-[var(--border)] bg-[var(--bg-surface)] text-[var(--text-primary)] placeholder:text-[var(--text-muted)] focus:outline-none focus:ring-1 focus:ring-blue-500"
          />
        </div>

        {/* Category filter */}
        <div className="flex items-center gap-1">
          <Filter size={14} className="text-[var(--text-muted)]" />
          <select
            value={filterCategory}
            onChange={e => setFilterCategory(e.target.value)}
            className="text-sm rounded-lg border border-[var(--border)] bg-[var(--bg-surface)] text-[var(--text-primary)] px-2 py-2 focus:outline-none focus:ring-1 focus:ring-blue-500"
          >
            <option value="">All Categories</option>
            {categories.map(c => (
              <option key={c} value={c}>{c.replace(/_/g, ' ')}</option>
            ))}
          </select>
        </div>

        {/* Status filter */}
        <select
          value={filterStatus}
          onChange={e => setFilterStatus(e.target.value)}
          className="text-sm rounded-lg border border-[var(--border)] bg-[var(--bg-surface)] text-[var(--text-primary)] px-2 py-2 focus:outline-none focus:ring-1 focus:ring-blue-500"
        >
          <option value="">All Statuses</option>
          {statuses.map(s => (
            <option key={s} value={s}>{s.replace(/_/g, ' ')}</option>
          ))}
        </select>

        {/* Count */}
        <span className="text-xs text-[var(--text-muted)]">
          {sorted.length} of {questionGroups.length} questions
        </span>
      </div>

      {/* Table */}
      <div className="rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] overflow-hidden">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-[var(--border)] bg-[var(--bg-card)]">
              <th className="w-8 px-3 py-3" />
              <th
                className="px-3 py-3 text-left text-xs font-medium text-[var(--text-muted)] uppercase tracking-wide cursor-pointer hover:text-[var(--text-primary)]"
                onClick={() => handleSort('questionId')}
              >
                ID <SortIcon field="questionId" />
              </th>
              <th className="px-3 py-3 text-left text-xs font-medium text-[var(--text-muted)] uppercase tracking-wide">
                Question
              </th>
              <th
                className="px-3 py-3 text-left text-xs font-medium text-[var(--text-muted)] uppercase tracking-wide cursor-pointer hover:text-[var(--text-primary)]"
                onClick={() => handleSort('category')}
              >
                Category <SortIcon field="category" />
              </th>
              <th
                className="px-3 py-3 text-left text-xs font-medium text-[var(--text-muted)] uppercase tracking-wide cursor-pointer hover:text-[var(--text-primary)]"
                onClick={() => handleSort('latestStatus')}
              >
                Status <SortIcon field="latestStatus" />
              </th>
              <th
                className="px-3 py-3 text-right text-xs font-medium text-[var(--text-muted)] uppercase tracking-wide cursor-pointer hover:text-[var(--text-primary)]"
                onClick={() => handleSort('latestConfidence')}
              >
                Confidence <SortIcon field="latestConfidence" />
              </th>
              <th className="px-3 py-3 text-right text-xs font-medium text-[var(--text-muted)] uppercase tracking-wide">
                Pass / Total
              </th>
            </tr>
          </thead>
          <tbody>
            {sorted.map(q => (
              <>
                <tr
                  key={q.questionId}
                  className="border-b border-[var(--border)] hover:bg-[var(--bg-card)] cursor-pointer transition-colors"
                  onClick={() => toggleExpand(q.questionId)}
                >
                  <td className="px-3 py-3">
                    {expandedId === q.questionId
                      ? <ChevronDown size={14} className="text-[var(--text-muted)]" />
                      : <ChevronRight size={14} className="text-[var(--text-muted)]" />
                    }
                  </td>
                  <td className="px-3 py-3 font-mono text-xs text-[var(--text-muted)]">
                    {q.questionId}
                  </td>
                  <td className="px-3 py-3 text-[var(--text-primary)] max-w-md">
                    <button
                      className="text-left hover:text-blue-400 transition-colors"
                      onClick={e => { e.stopPropagation(); onQuestionClick(q.questionId); }}
                    >
                      {q.questionText}
                    </button>
                  </td>
                  <td className="px-3 py-3">
                    <span className="inline-flex items-center px-2 py-0.5 rounded text-xs bg-[var(--bg-card)] text-[var(--text-muted)]">
                      {q.category.replace(/_/g, ' ')}
                    </span>
                  </td>
                  <td className="px-3 py-3">
                    <StatusBadge status={q.latestStatus} />
                  </td>
                  <td className="px-3 py-3 text-right font-mono text-xs text-[var(--text-primary)]">
                    {q.latestConfidence !== null ? q.latestConfidence.toFixed(2) : '--'}
                  </td>
                  <td className="px-3 py-3 text-right font-mono text-xs">
                    <span className="text-emerald-400">{q.successCount}</span>
                    <span className="text-[var(--text-muted)]"> / {q.results.length}</span>
                  </td>
                </tr>
                {expandedId === q.questionId && (
                  <tr key={`${q.questionId}-expanded`} className="border-b border-[var(--border)]">
                    <td colSpan={7} className="px-6 py-4 bg-[var(--bg-card)]">
                      <RoleResultGrid
                        results={q.results}
                        evalType={evalType}
                        onDetailClick={(questionId) => onQuestionClick(questionId)}
                      />
                    </td>
                  </tr>
                )}
              </>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
```

### State Management

- **`expandedId`**: Tracks which question row is expanded (single expansion model). Clicking a row toggles expansion. Only one row expanded at a time.
- **`filterCategory`**, **`filterStatus`**, **`searchText`**: Filter controls. All applied together (AND logic).
- **`sortField`**, **`sortDir`**: Column-header-click sorting. Clicking the same header toggles direction.
- **Question grouping**: Results are grouped by `question_id` using a `Map`. Each group computes an aggregate `latestStatus` (worst-case priority: ERROR > CLARIFICATION_NEEDED > LOW_CONFIDENCE > SUCCESS) and `latestConfidence` (mean of non-null values).

### Filtering/Sorting Logic

1. **Filter** (applied in order):
   - `filterCategory !== ''` -> exact match on `category`
   - `filterStatus !== ''` -> exact match on `latestStatus`
   - `searchText !== ''` -> case-insensitive substring match on `questionId` or `questionText`
2. **Sort**: Alphanumeric for ID/category/status, numeric for confidence. Null confidence sorts to bottom (treated as -1).

---

## 6. QuestionDetail Component

Shows the full result detail for a single question. Displays different sections based on eval type (NL2SQL, Graph Traversal, Context Assembly).

### Props Interface

```typescript
interface QuestionDetailProps {
  questionId: string;
  results: EvalResultItem[];
  evalType: EvalType;
  onClose: () => void;
}
```

### Full TSX Code

**File**: `ui/src/components/benchmarks/QuestionDetail.tsx`

```tsx
import { X, CheckCircle, XCircle, AlertTriangle, Clock, Database, GitBranch } from 'lucide-react';
import type { EvalResultItem, EvalType } from '../../api/types.ts';

// --- Status helpers ---

const STATUS_CONFIG: Record<string, { icon: typeof CheckCircle; color: string }> = {
  SUCCESS: { icon: CheckCircle, color: 'text-emerald-400' },
  CLARIFICATION_NEEDED: { icon: AlertTriangle, color: 'text-amber-400' },
  LOW_CONFIDENCE: { icon: AlertTriangle, color: 'text-amber-400' },
  ERROR: { icon: XCircle, color: 'text-red-400' },
  NOT_FOUND: { icon: XCircle, color: 'text-red-400' },
};

function StatusIcon({ status }: { status: string }) {
  const config = STATUS_CONFIG[status] ?? STATUS_CONFIG.ERROR;
  const Icon = config.icon;
  return <Icon size={16} className={config.color} />;
}

// --- Section component ---

function DetailSection({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="space-y-2">
      <h4 className="text-xs font-medium text-[var(--text-muted)] uppercase tracking-wide">{title}</h4>
      <div className="rounded-lg border border-[var(--border)] bg-[var(--bg-card)] p-3">
        {children}
      </div>
    </div>
  );
}

// --- Tag list ---

function TagList({ items, color = 'blue' }: { items: string[]; color?: string }) {
  if (items.length === 0) return <span className="text-xs text-[var(--text-muted)] italic">None</span>;
  const colorClasses: Record<string, string> = {
    blue: 'bg-blue-500/10 text-blue-400',
    emerald: 'bg-emerald-500/10 text-emerald-400',
    amber: 'bg-amber-500/10 text-amber-400',
    red: 'bg-red-500/10 text-red-400',
  };
  const cls = colorClasses[color] ?? colorClasses.blue;
  return (
    <div className="flex flex-wrap gap-1">
      {items.map(item => (
        <span key={item} className={`inline-flex items-center px-2 py-0.5 rounded text-xs ${cls}`}>
          {item}
        </span>
      ))}
    </div>
  );
}

// --- NL2SQL detail view ---

function NL2SQLDetail({ result }: { result: EvalResultItem }) {
  return (
    <div className="space-y-4">
      {/* Parse Stage */}
      <DetailSection title="Parse Stage - Concepts Extracted">
        <TagList items={result.concepts_extracted} color="blue" />
      </DetailSection>

      {result.ambiguities_detected.length > 0 && (
        <DetailSection title="Ambiguities Detected">
          <TagList items={result.ambiguities_detected} color="amber" />
          {result.clarification_question && (
            <p className="mt-2 text-xs text-[var(--text-muted)] italic">
              Clarification: "{result.clarification_question}"
            </p>
          )}
        </DetailSection>
      )}

      {/* Traverse Stage */}
      <DetailSection title="Traverse Stage - Tables Selected">
        <TagList items={result.tables_selected} color="emerald" />
        <div className="mt-2 flex items-center gap-4 text-xs text-[var(--text-muted)]">
          <span className="flex items-center gap-1">
            <GitBranch size={12} />
            {result.join_paths_found} join path{result.join_paths_found !== 1 ? 's' : ''} found
          </span>
        </div>
      </DetailSection>

      {/* Validate Stage */}
      <DetailSection title="Validation">
        <div className="space-y-2">
          <div className="flex items-center gap-2">
            {result.validation_pass === true ? (
              <CheckCircle size={14} className="text-emerald-400" />
            ) : result.validation_pass === false ? (
              <XCircle size={14} className="text-red-400" />
            ) : (
              <AlertTriangle size={14} className="text-slate-400" />
            )}
            <span className="text-sm text-[var(--text-primary)]">
              {result.validation_pass === true ? 'Passed' : result.validation_pass === false ? 'Failed' : 'Not run'}
            </span>
          </div>
          {result.validation_errors.length > 0 && (
            <div className="space-y-1">
              {result.validation_errors.map((err, i) => (
                <p key={i} className="text-xs text-red-400 font-mono">{err}</p>
              ))}
            </div>
          )}
        </div>
      </DetailSection>

      {/* Evaluation Checks */}
      <DetailSection title="Evaluation Checks">
        <div className="grid grid-cols-2 gap-3 text-sm">
          <div className="flex items-center gap-2">
            {result.table_match === true ? (
              <CheckCircle size={14} className="text-emerald-400" />
            ) : result.table_match === false ? (
              <XCircle size={14} className="text-red-400" />
            ) : (
              <span className="w-3.5 h-3.5 rounded-full bg-slate-600" />
            )}
            <span className="text-[var(--text-primary)]">Table Match</span>
          </div>
          <div className="flex items-center gap-2">
            {result.disambiguation_correct === true ? (
              <CheckCircle size={14} className="text-emerald-400" />
            ) : result.disambiguation_correct === false ? (
              <XCircle size={14} className="text-red-400" />
            ) : (
              <span className="w-3.5 h-3.5 rounded-full bg-slate-600" />
            )}
            <span className="text-[var(--text-primary)]">Disambiguation Correct</span>
          </div>
        </div>
      </DetailSection>

      {/* Error */}
      {result.error_message && (
        <DetailSection title="Error">
          <p className="text-xs text-red-400 font-mono whitespace-pre-wrap">{result.error_message}</p>
        </DetailSection>
      )}
    </div>
  );
}

// --- Graph Traversal detail view (placeholder for Phase 23.5 data) ---

function GraphTraversalDetail({ result }: { result: EvalResultItem }) {
  // Graph traversal results may have different fields once Phase 23.5 is done.
  // For now, render what we have from the generic EvalResultItem shape.
  // When GraphTraversalResult type is used, this component will be updated.
  return (
    <div className="space-y-4">
      <DetailSection title="Search Results">
        <div className="grid grid-cols-2 gap-4 text-sm">
          <div>
            <span className="text-xs text-[var(--text-muted)]">Tables/Entities Selected</span>
            <TagList items={result.tables_selected} color="emerald" />
          </div>
          <div>
            <span className="text-xs text-[var(--text-muted)]">Concepts Extracted</span>
            <TagList items={result.concepts_extracted} color="blue" />
          </div>
        </div>
      </DetailSection>

      <DetailSection title="Status">
        <div className="flex items-center gap-2">
          <StatusIcon status={result.pipeline_status} />
          <span className="text-sm text-[var(--text-primary)]">{result.pipeline_status}</span>
          {result.confidence !== null && (
            <span className="ml-4 text-xs text-[var(--text-muted)]">
              Confidence: {result.confidence.toFixed(2)}
            </span>
          )}
        </div>
      </DetailSection>

      {result.error_message && (
        <DetailSection title="Error">
          <p className="text-xs text-red-400 font-mono whitespace-pre-wrap">{result.error_message}</p>
        </DetailSection>
      )}
    </div>
  );
}

// --- Context Assembly detail view (placeholder for Phase 23.6 data) ---

function ContextAssemblyDetail({ result }: { result: EvalResultItem }) {
  return (
    <div className="space-y-4">
      <DetailSection title="Context Package">
        <div className="space-y-3">
          <div>
            <span className="text-xs text-[var(--text-muted)]">Tables in Context</span>
            <TagList items={result.tables_selected} color="emerald" />
          </div>
          <div>
            <span className="text-xs text-[var(--text-muted)]">Concepts</span>
            <TagList items={result.concepts_extracted} color="blue" />
          </div>
        </div>
      </DetailSection>

      <DetailSection title="Timing">
        <div className="flex items-center gap-2 text-sm text-[var(--text-primary)]">
          <Clock size={14} className="text-[var(--text-muted)]" />
          {result.total_time_ms}ms
        </div>
      </DetailSection>

      {result.error_message && (
        <DetailSection title="Error">
          <p className="text-xs text-red-400 font-mono whitespace-pre-wrap">{result.error_message}</p>
        </DetailSection>
      )}
    </div>
  );
}

// --- Main Component ---

interface QuestionDetailProps {
  questionId: string;
  results: EvalResultItem[];
  evalType: EvalType;
  onClose: () => void;
}

export default function QuestionDetail({ questionId, results, evalType, onClose }: QuestionDetailProps) {
  const questionResults = results.filter(r => r.question_id === questionId);

  if (questionResults.length === 0) {
    return (
      <div className="rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] p-6">
        <p className="text-sm text-[var(--text-muted)]">No results found for question {questionId}.</p>
      </div>
    );
  }

  const first = questionResults[0];

  // Choose detail renderer based on eval type
  const renderDetail = (result: EvalResultItem) => {
    switch (evalType) {
      case 'graph_traversal':
        return <GraphTraversalDetail result={result} />;
      case 'context_assembly':
        return <ContextAssemblyDetail result={result} />;
      default:
        return <NL2SQLDetail result={result} />;
    }
  };

  return (
    <div className="rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] p-6 space-y-6">
      {/* Header */}
      <div className="flex items-start justify-between">
        <div>
          <div className="flex items-center gap-2">
            <span className="font-mono text-xs text-[var(--text-muted)]">{first.question_id}</span>
            <span className="inline-flex items-center px-2 py-0.5 rounded text-xs bg-[var(--bg-card)] text-[var(--text-muted)]">
              {first.category.replace(/_/g, ' ')}
            </span>
          </div>
          <h3 className="text-lg font-semibold text-[var(--text-primary)] mt-1">
            "{first.question_text}"
          </h3>
        </div>
        <button
          onClick={onClose}
          className="p-1 rounded-lg hover:bg-[var(--bg-card)] text-[var(--text-muted)] hover:text-[var(--text-primary)] transition-colors"
        >
          <X size={18} />
        </button>
      </div>

      {/* Summary stats */}
      <div className="grid grid-cols-4 gap-3">
        <div className="rounded-lg border border-[var(--border)] bg-[var(--bg-card)] p-3 text-center">
          <div className="text-lg font-bold font-mono text-emerald-400">
            {questionResults.filter(r => r.pipeline_status === 'SUCCESS').length}
          </div>
          <div className="text-xs text-[var(--text-muted)]">Success</div>
        </div>
        <div className="rounded-lg border border-[var(--border)] bg-[var(--bg-card)] p-3 text-center">
          <div className="text-lg font-bold font-mono text-amber-400">
            {questionResults.filter(r => r.pipeline_status === 'CLARIFICATION_NEEDED' || r.pipeline_status === 'LOW_CONFIDENCE').length}
          </div>
          <div className="text-xs text-[var(--text-muted)]">Clarification</div>
        </div>
        <div className="rounded-lg border border-[var(--border)] bg-[var(--bg-card)] p-3 text-center">
          <div className="text-lg font-bold font-mono text-red-400">
            {questionResults.filter(r => r.pipeline_status === 'ERROR').length}
          </div>
          <div className="text-xs text-[var(--text-muted)]">Errors</div>
        </div>
        <div className="rounded-lg border border-[var(--border)] bg-[var(--bg-card)] p-3 text-center">
          <div className="text-lg font-bold font-mono text-[var(--text-primary)]">
            {(() => {
              const confs = questionResults.map(r => r.confidence).filter((c): c is number => c !== null);
              return confs.length > 0 ? (confs.reduce((a, b) => a + b, 0) / confs.length).toFixed(2) : '--';
            })()}
          </div>
          <div className="text-xs text-[var(--text-muted)]">Avg Confidence</div>
        </div>
      </div>

      {/* Per-role detail */}
      <div className="space-y-4">
        <h4 className="text-sm font-medium text-[var(--text-muted)]">Results by Role</h4>
        {questionResults.map(result => (
          <div key={`${result.question_id}-${result.role}`} className="space-y-3">
            <div className="flex items-center gap-3">
              <span className="text-sm font-medium text-[var(--text-primary)] w-24">{result.role}</span>
              <StatusIcon status={result.pipeline_status} />
              <span className="text-xs text-[var(--text-muted)]">{result.pipeline_status}</span>
              {result.confidence !== null && (
                <span className="ml-auto text-xs font-mono text-[var(--text-muted)]">
                  conf: {result.confidence.toFixed(2)}
                </span>
              )}
              <span className="text-xs font-mono text-[var(--text-muted)]">
                {result.total_time_ms}ms
              </span>
            </div>
            {renderDetail(result)}
            <hr className="border-[var(--border)]" />
          </div>
        ))}
      </div>
    </div>
  );
}
```

### Multi-Eval-Type Support

The `QuestionDetail` component uses a switch on `evalType` to render different detail sections:

- **`nl2sql`** (default): Shows Parse Stage (concepts, ambiguities, clarification), Traverse Stage (tables, join paths), Validation (pass/fail, errors), Evaluation Checks (table match, disambiguation correct), and Error message.
- **`graph_traversal`**: Shows Search Results (entities found), Status with confidence. When Phase 23.5 is implemented and `GraphTraversalResult` data flows through the API, the `GraphTraversalDetail` sub-component can be extended to show entity recall/precision, path correctness, SAME_AS accuracy, and latency without changing the parent component.
- **`context_assembly`**: Shows Context Package (tables, concepts), Timing. When Phase 23.6 is implemented and `ContextAssemblyResult` data flows through the API, this can be extended to show table coverage, term resolution, token count, and discovery provenance.

---

## 7. RoleResultGrid Component

Displays a 6-column grid where each column shows the result for one of the 6 roles (Sales, Marketing, Finance, Engineering, Data, Executive). Cells are color-coded by status.

### Props Interface

```typescript
interface RoleResultGridProps {
  results: EvalResultItem[];
  evalType: EvalType;
  onDetailClick: (questionId: string) => void;
}
```

### Full TSX Code

**File**: `ui/src/components/benchmarks/RoleResultGrid.tsx`

```tsx
import { CheckCircle, XCircle, AlertTriangle, ExternalLink } from 'lucide-react';
import type { EvalResultItem, EvalType } from '../../api/types.ts';

const ROLES = ['SALES', 'MARKETING', 'FINANCE', 'ENGINEERING', 'DATA', 'EXECUTIVE'];

const STATUS_CELL_COLORS: Record<string, string> = {
  SUCCESS: 'border-emerald-500/30 bg-emerald-500/5',
  CLARIFICATION_NEEDED: 'border-amber-500/30 bg-amber-500/5',
  LOW_CONFIDENCE: 'border-amber-500/30 bg-amber-500/5',
  ERROR: 'border-red-500/30 bg-red-500/5',
  NOT_FOUND: 'border-red-500/30 bg-red-500/5',
};

const STATUS_ICONS: Record<string, { icon: typeof CheckCircle; color: string }> = {
  SUCCESS: { icon: CheckCircle, color: 'text-emerald-400' },
  CLARIFICATION_NEEDED: { icon: AlertTriangle, color: 'text-amber-400' },
  LOW_CONFIDENCE: { icon: AlertTriangle, color: 'text-amber-400' },
  ERROR: { icon: XCircle, color: 'text-red-400' },
  NOT_FOUND: { icon: XCircle, color: 'text-red-400' },
};

interface RoleResultGridProps {
  results: EvalResultItem[];
  evalType: EvalType;
  onDetailClick: (questionId: string) => void;
}

export default function RoleResultGrid({ results, evalType, onDetailClick }: RoleResultGridProps) {
  const resultByRole = new Map<string, EvalResultItem>();
  for (const r of results) {
    resultByRole.set(r.role.toUpperCase(), r);
  }

  const questionId = results[0]?.question_id;

  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between">
        <span className="text-xs text-[var(--text-muted)]">Results by Role</span>
        {questionId && (
          <button
            onClick={() => onDetailClick(questionId)}
            className="flex items-center gap-1 text-xs text-blue-400 hover:text-blue-300 transition-colors"
          >
            <ExternalLink size={12} />
            Full Detail
          </button>
        )}
      </div>

      <div className="grid grid-cols-6 gap-2">
        {ROLES.map(role => {
          const result = resultByRole.get(role);

          if (!result) {
            return (
              <div
                key={role}
                className="rounded-lg border border-[var(--border)] bg-[var(--bg-surface)] p-3 text-center"
              >
                <div className="text-xs font-medium text-[var(--text-muted)] mb-1">{role}</div>
                <div className="text-xs text-[var(--text-muted)] italic">No data</div>
              </div>
            );
          }

          const cellColor = STATUS_CELL_COLORS[result.pipeline_status] ?? 'border-slate-500/30 bg-slate-500/5';
          const iconConfig = STATUS_ICONS[result.pipeline_status] ?? STATUS_ICONS.ERROR;
          const Icon = iconConfig.icon;

          return (
            <div
              key={role}
              className={`rounded-lg border ${cellColor} p-3 text-center`}
            >
              <div className="text-xs font-medium text-[var(--text-muted)] mb-2">{role}</div>
              <div className="flex justify-center mb-1">
                <Icon size={18} className={iconConfig.color} />
              </div>
              <div className="text-xs text-[var(--text-primary)] font-mono">
                {result.confidence !== null ? result.confidence.toFixed(2) : '--'}
              </div>
              <div className="text-[10px] text-[var(--text-muted)] mt-1">
                {result.total_time_ms}ms
              </div>

              {/* Eval-type-specific summary */}
              {evalType === 'nl2sql' && (
                <div className="mt-2 space-y-0.5">
                  {result.table_match !== null && (
                    <div className="text-[10px]">
                      <span className={result.table_match ? 'text-emerald-400' : 'text-red-400'}>
                        {result.table_match ? 'Table match' : 'No table match'}
                      </span>
                    </div>
                  )}
                  {result.validation_pass !== null && (
                    <div className="text-[10px]">
                      <span className={result.validation_pass ? 'text-emerald-400' : 'text-red-400'}>
                        {result.validation_pass ? 'Validated' : 'Validation fail'}
                      </span>
                    </div>
                  )}
                </div>
              )}

              {evalType === 'graph_traversal' && result.tables_selected.length > 0 && (
                <div className="mt-2 text-[10px] text-[var(--text-muted)]">
                  {result.tables_selected.length} entities
                </div>
              )}

              {evalType === 'context_assembly' && (
                <div className="mt-2 text-[10px] text-[var(--text-muted)]">
                  {result.tables_selected.length} tables
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}
```

### Design Decisions

- **Fixed 6 columns**: The grid always shows 6 columns matching the 6 roles defined in `ui/src/lib/constants.ts`. If a role has no result, the cell shows "No data".
- **Color coding** (F21): Cell border and background use status colors. Green for SUCCESS, amber for CLARIFICATION_NEEDED/LOW_CONFIDENCE, red for ERROR/NOT_FOUND.
- **Compact display**: Each cell shows role name, status icon, confidence, and latency. Eval-type-specific summary lines are added below (table match for NL2SQL, entity count for graph traversal, table count for context assembly).
- **Full Detail link**: A button in the grid header navigates to the `QuestionDetail` overlay.

---

## 8. RunCompare Component

The main Compare tab component. Provides two dropdowns for selecting runs, then displays side-by-side summary metrics with delta highlights, and two `DiffTable` instances for category and role breakdowns.

### Props Interface

```typescript
interface RunCompareProps {
  evalType: EvalType;
  runs: EvalRunSummary[];
  runsLoading: boolean;
}
```

### Full TSX Code

**File**: `ui/src/components/benchmarks/RunCompare.tsx`

```tsx
import { useState, useEffect } from 'react';
import { ArrowRight, GitCommit, TrendingUp, TrendingDown, Minus, ExternalLink } from 'lucide-react';
import { compareRuns } from '../../api/eval.ts';
import DiffTable from './DiffTable.tsx';
import type { EvalRunSummary, CompareResult, EvalType, ChangedQuestion } from '../../api/types.ts';

// --- Delta display helper ---

function DeltaValue({ value, format = 'percent', invertColors = false }: {
  value: number;
  format?: 'percent' | 'ms' | 'number';
  invertColors?: boolean;
}) {
  const isPositive = value > 0;
  const isNegative = value < 0;
  const isNeutral = value === 0;

  // For latency, lower is better (invert colors)
  const isImprovement = invertColors ? isNegative : isPositive;
  const isDegradation = invertColors ? isPositive : isNegative;

  let display: string;
  switch (format) {
    case 'percent':
      display = `${isPositive ? '+' : ''}${(value * 100).toFixed(1)}%`;
      break;
    case 'ms':
      display = `${isPositive ? '+' : ''}${value.toFixed(0)}ms`;
      break;
    default:
      display = `${isPositive ? '+' : ''}${value.toFixed(2)}`;
      break;
  }

  return (
    <span className={`inline-flex items-center gap-1 text-xs font-mono ${
      isImprovement ? 'text-blue-400' :
      isDegradation ? 'text-red-400' :
      'text-slate-400'
    }`}>
      {isImprovement && <TrendingUp size={12} />}
      {isDegradation && <TrendingDown size={12} />}
      {isNeutral && <Minus size={12} />}
      {display}
    </span>
  );
}

// --- Metric card for side-by-side ---

function MetricComparison({ label, valueA, valueB, delta, format = 'percent', invertColors = false }: {
  label: string;
  valueA: number;
  valueB: number;
  delta: number;
  format?: 'percent' | 'ms' | 'number';
  invertColors?: boolean;
}) {
  const formatValue = (v: number): string => {
    switch (format) {
      case 'percent': return `${(v * 100).toFixed(1)}%`;
      case 'ms': return `${v.toFixed(0)}ms`;
      default: return v.toFixed(2);
    }
  };

  return (
    <div className="rounded-lg border border-[var(--border)] bg-[var(--bg-card)] p-3">
      <div className="text-xs text-[var(--text-muted)] mb-2">{label}</div>
      <div className="flex items-end justify-between">
        <div className="text-sm font-mono text-[var(--text-muted)]">{formatValue(valueA)}</div>
        <ArrowRight size={14} className="text-[var(--text-muted)] mx-2" />
        <div className="text-sm font-mono text-[var(--text-primary)]">{formatValue(valueB)}</div>
      </div>
      <div className="mt-1 text-right">
        <DeltaValue value={delta} format={format} invertColors={invertColors} />
      </div>
    </div>
  );
}

// --- Changed questions list ---

function ChangedQuestionsList({ questions }: { questions: ChangedQuestion[] }) {
  if (questions.length === 0) {
    return (
      <p className="text-sm text-[var(--text-muted)] italic">No questions changed status between runs.</p>
    );
  }

  const statusColor = (status: string): string => {
    if (status === 'SUCCESS') return 'text-emerald-400';
    if (status === 'CLARIFICATION_NEEDED' || status === 'LOW_CONFIDENCE') return 'text-amber-400';
    return 'text-red-400';
  };

  return (
    <div className="space-y-2">
      {questions.map(q => (
        <div
          key={`${q.question_id}-${q.role}`}
          className="flex items-center gap-3 rounded-lg border border-[var(--border)] bg-[var(--bg-card)] px-3 py-2"
        >
          <span className="font-mono text-xs text-[var(--text-muted)] w-12 shrink-0">{q.question_id}</span>
          <span className="text-sm text-[var(--text-primary)] flex-1 truncate">{q.question_text}</span>
          <span className="text-xs text-[var(--text-muted)] w-20 shrink-0">{q.role}</span>
          <span className={`text-xs font-mono w-24 shrink-0 text-right ${statusColor(q.status_a)}`}>
            {q.status_a.replace(/_/g, ' ')}
          </span>
          <ArrowRight size={12} className="text-[var(--text-muted)] shrink-0" />
          <span className={`text-xs font-mono w-24 shrink-0 ${statusColor(q.status_b)}`}>
            {q.status_b.replace(/_/g, ' ')}
          </span>
        </div>
      ))}
    </div>
  );
}

// --- Run selector dropdown ---

function RunSelector({ label, runs, value, onChange }: {
  label: string;
  runs: EvalRunSummary[];
  value: string;
  onChange: (runId: string) => void;
}) {
  return (
    <div className="flex-1">
      <label className="block text-xs text-[var(--text-muted)] mb-1">{label}</label>
      <select
        value={value}
        onChange={e => onChange(e.target.value)}
        className="w-full text-sm rounded-lg border border-[var(--border)] bg-[var(--bg-surface)] text-[var(--text-primary)] px-3 py-2 focus:outline-none focus:ring-1 focus:ring-blue-500"
      >
        <option value="">Select a run...</option>
        {runs.map(run => (
          <option key={run.run_id} value={run.run_id}>
            {new Date(run.timestamp).toLocaleString()} - {run.git_commit.slice(0, 7)} ({(run.success_rate * 100).toFixed(1)}%)
          </option>
        ))}
      </select>
    </div>
  );
}

// --- Main Component ---

interface RunCompareProps {
  evalType: EvalType;
  runs: EvalRunSummary[];
  runsLoading: boolean;
}

export default function RunCompare({ evalType, runs, runsLoading }: RunCompareProps) {
  const [runAId, setRunAId] = useState<string>('');
  const [runBId, setRunBId] = useState<string>('');
  const [compareResult, setCompareResult] = useState<CompareResult | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Auto-select last two runs when runs load
  useEffect(() => {
    if (runs.length >= 2 && !runAId && !runBId) {
      setRunAId(runs[1].run_id); // second-to-last
      setRunBId(runs[0].run_id); // latest
    }
  }, [runs, runAId, runBId]);

  // Fetch comparison when both runs selected
  useEffect(() => {
    if (!runAId || !runBId || runAId === runBId) {
      setCompareResult(null);
      return;
    }

    setLoading(true);
    setError(null);
    compareRuns(runAId, runBId)
      .then(setCompareResult)
      .catch(err => setError(err instanceof Error ? err.message : 'Failed to compare runs'))
      .finally(() => setLoading(false));
  }, [runAId, runBId]);

  if (runsLoading) {
    return (
      <div className="space-y-4">
        <div className="h-12 bg-[var(--bg-card)] animate-pulse rounded-lg" />
        <div className="h-64 bg-[var(--bg-card)] animate-pulse rounded-lg" />
      </div>
    );
  }

  if (runs.length < 2) {
    return (
      <div className="rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] p-8 text-center">
        <p className="text-sm text-[var(--text-muted)]">
          At least 2 evaluation runs are required for comparison. Run more evaluations first.
        </p>
      </div>
    );
  }

  // Build git diff link if commits differ
  const gitDiffUrl = compareResult &&
    compareResult.run_a.git_commit !== compareResult.run_b.git_commit
    ? `https://github.com/jskura/data-context-engine/compare/${compareResult.run_a.git_commit}...${compareResult.run_b.git_commit}`
    : null;

  return (
    <div className="space-y-6">
      {/* Run selectors */}
      <div className="rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] p-4">
        <div className="flex items-end gap-4">
          <RunSelector label="Run A (baseline)" runs={runs} value={runAId} onChange={setRunAId} />
          <ArrowRight size={20} className="text-[var(--text-muted)] mb-2" />
          <RunSelector label="Run B (current)" runs={runs} value={runBId} onChange={setRunBId} />
        </div>
        {runAId === runBId && runAId !== '' && (
          <p className="mt-2 text-xs text-amber-400">Select two different runs to compare.</p>
        )}
      </div>

      {/* Error */}
      {error && (
        <div className="rounded-xl border border-red-500/30 bg-red-500/5 p-4 text-sm text-red-400">{error}</div>
      )}

      {/* Loading */}
      {loading && (
        <div className="space-y-4">
          <div className="h-32 bg-[var(--bg-card)] animate-pulse rounded-xl" />
          <div className="h-48 bg-[var(--bg-card)] animate-pulse rounded-xl" />
        </div>
      )}

      {/* Results */}
      {compareResult && !loading && (
        <>
          {/* Git info */}
          <div className="flex items-center gap-4 text-xs text-[var(--text-muted)]">
            <span className="flex items-center gap-1">
              <GitCommit size={12} />
              Run A: {compareResult.run_a.git_commit.slice(0, 7)} ({compareResult.run_a.git_branch})
            </span>
            <ArrowRight size={12} />
            <span className="flex items-center gap-1">
              <GitCommit size={12} />
              Run B: {compareResult.run_b.git_commit.slice(0, 7)} ({compareResult.run_b.git_branch})
            </span>
            {gitDiffUrl && (
              <a
                href={gitDiffUrl}
                target="_blank"
                rel="noopener noreferrer"
                className="flex items-center gap-1 text-blue-400 hover:text-blue-300 transition-colors"
              >
                <ExternalLink size={12} />
                View diff
              </a>
            )}
          </div>

          {/* Summary deltas */}
          <div className="rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] p-4">
            <h3 className="text-sm font-medium text-[var(--text-muted)] mb-3">Summary Metrics</h3>
            <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-5 gap-3">
              <MetricComparison
                label="Success Rate"
                valueA={compareResult.run_a.success_rate}
                valueB={compareResult.run_b.success_rate}
                delta={compareResult.summary_deltas.success_rate ?? 0}
                format="percent"
              />
              <MetricComparison
                label="Avg Confidence"
                valueA={compareResult.run_a.avg_confidence}
                valueB={compareResult.run_b.avg_confidence}
                delta={compareResult.summary_deltas.avg_confidence ?? 0}
                format="number"
              />
              <MetricComparison
                label="Avg Latency"
                valueA={compareResult.run_a.avg_latency_ms}
                valueB={compareResult.run_b.avg_latency_ms}
                delta={compareResult.summary_deltas.avg_latency_ms ?? 0}
                format="ms"
                invertColors
              />
              <MetricComparison
                label="Validation Pass Rate"
                valueA={compareResult.run_a.validation_pass_rate}
                valueB={compareResult.run_b.validation_pass_rate}
                delta={compareResult.summary_deltas.validation_pass_rate ?? 0}
                format="percent"
              />
              <MetricComparison
                label="Table Match Rate"
                valueA={compareResult.run_a.table_match_rate}
                valueB={compareResult.run_b.table_match_rate}
                delta={compareResult.summary_deltas.table_match_rate ?? 0}
                format="percent"
              />
            </div>
          </div>

          {/* Category diff */}
          <div className="rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] p-4">
            <h3 className="text-sm font-medium text-[var(--text-muted)] mb-3">By Category</h3>
            <DiffTable
              data={compareResult.by_category}
              labelHeader="Category"
              formatLabel={(key) => key.replace(/_/g, ' ')}
            />
          </div>

          {/* Role diff */}
          <div className="rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] p-4">
            <h3 className="text-sm font-medium text-[var(--text-muted)] mb-3">By Role</h3>
            <DiffTable
              data={compareResult.by_role}
              labelHeader="Role"
              formatLabel={(key) => key}
            />
          </div>

          {/* Changed questions (F28) */}
          {compareResult.changed_questions && compareResult.changed_questions.length > 0 && (
            <div className="rounded-xl border border-[var(--border)] bg-[var(--bg-surface)] p-4">
              <h3 className="text-sm font-medium text-[var(--text-muted)] mb-3">
                Questions That Changed Status
                <span className="ml-2 text-xs text-[var(--text-muted)]">
                  ({compareResult.changed_questions.length})
                </span>
              </h3>
              <ChangedQuestionsList questions={compareResult.changed_questions} />
            </div>
          )}
        </>
      )}
    </div>
  );
}
```

### State Management

- **`runAId`**, **`runBId`**: Selected run IDs from dropdowns. Auto-populated with the two most recent runs on load.
- **`compareResult`**: API response from `compareRuns()`. Fetched automatically via `useEffect` when both run IDs are set and differ.
- **Auto-select**: When runs load and no selection has been made, the component auto-selects the second-to-last run as Run A (baseline) and the latest run as Run B (current).
- **Git diff link** (F29): Constructed from the two git commits. Links to GitHub compare view if commits differ.

---

## 9. DiffTable Component

Reusable table for displaying category or role diffs with delta highlighting. Used twice in `RunCompare` (once for by-category, once for by-role).

### Props Interface

```typescript
interface DiffTableProps {
  data: Record<string, { run_a: number; run_b: number; delta: number }>;
  labelHeader: string;
  formatLabel?: (key: string) => string;
}
```

### Full TSX Code

**File**: `ui/src/components/benchmarks/DiffTable.tsx`

```tsx
import { useState, useMemo } from 'react';
import { TrendingUp, TrendingDown, Minus } from 'lucide-react';

// --- Delta bar for visual representation ---

function DeltaBar({ delta }: { delta: number }) {
  const absPercent = Math.min(Math.abs(delta * 100), 30); // Cap at 30% for visual
  const width = `${(absPercent / 30) * 100}%`;

  if (Math.abs(delta) < 0.001) {
    return <Minus size={12} className="text-slate-400" />;
  }

  return (
    <div className="flex items-center gap-2 min-w-[120px]">
      {delta > 0 ? (
        <>
          <div className="flex-1 h-2 rounded-full bg-[var(--bg-card)] overflow-hidden">
            <div className="h-full rounded-full bg-blue-500" style={{ width }} />
          </div>
          <TrendingUp size={12} className="text-blue-400 shrink-0" />
        </>
      ) : (
        <>
          <div className="flex-1 h-2 rounded-full bg-[var(--bg-card)] overflow-hidden flex justify-end">
            <div className="h-full rounded-full bg-red-500" style={{ width }} />
          </div>
          <TrendingDown size={12} className="text-red-400 shrink-0" />
        </>
      )}
    </div>
  );
}

// --- Props ---

interface DiffTableProps {
  data: Record<string, { run_a: number; run_b: number; delta: number }>;
  labelHeader: string;
  formatLabel?: (key: string) => string;
}

export default function DiffTable({ data, labelHeader, formatLabel }: DiffTableProps) {
  const [sortField, setSortField] = useState<'label' | 'run_a' | 'run_b' | 'delta'>('label');
  const [sortDir, setSortDir] = useState<'asc' | 'desc'>('asc');

  const entries = useMemo(() => {
    const items = Object.entries(data).map(([key, val]) => ({
      key,
      label: formatLabel ? formatLabel(key) : key,
      ...val,
    }));

    return items.sort((a, b) => {
      let cmp = 0;
      switch (sortField) {
        case 'label': cmp = a.label.localeCompare(b.label); break;
        case 'run_a': cmp = a.run_a - b.run_a; break;
        case 'run_b': cmp = a.run_b - b.run_b; break;
        case 'delta': cmp = a.delta - b.delta; break;
      }
      return sortDir === 'asc' ? cmp : -cmp;
    });
  }, [data, formatLabel, sortField, sortDir]);

  const handleSort = (field: typeof sortField) => {
    if (sortField === field) {
      setSortDir(d => (d === 'asc' ? 'desc' : 'asc'));
    } else {
      setSortField(field);
      setSortDir(field === 'delta' ? 'desc' : 'asc');
    }
  };

  const SortIcon = ({ field }: { field: typeof sortField }) => {
    if (sortField !== field) return null;
    return <span className="ml-1">{sortDir === 'asc' ? '\u2191' : '\u2193'}</span>;
  };

  if (entries.length === 0) {
    return <p className="text-sm text-[var(--text-muted)] italic">No data available.</p>;
  }

  return (
    <table className="w-full text-sm">
      <thead>
        <tr className="border-b border-[var(--border)]">
          <th
            className="px-3 py-2 text-left text-xs font-medium text-[var(--text-muted)] uppercase tracking-wide cursor-pointer hover:text-[var(--text-primary)]"
            onClick={() => handleSort('label')}
          >
            {labelHeader} <SortIcon field="label" />
          </th>
          <th
            className="px-3 py-2 text-right text-xs font-medium text-[var(--text-muted)] uppercase tracking-wide cursor-pointer hover:text-[var(--text-primary)]"
            onClick={() => handleSort('run_a')}
          >
            Run A <SortIcon field="run_a" />
          </th>
          <th
            className="px-3 py-2 text-right text-xs font-medium text-[var(--text-muted)] uppercase tracking-wide cursor-pointer hover:text-[var(--text-primary)]"
            onClick={() => handleSort('run_b')}
          >
            Run B <SortIcon field="run_b" />
          </th>
          <th
            className="px-3 py-2 text-right text-xs font-medium text-[var(--text-muted)] uppercase tracking-wide cursor-pointer hover:text-[var(--text-primary)]"
            onClick={() => handleSort('delta')}
          >
            Delta <SortIcon field="delta" />
          </th>
          <th className="px-3 py-2 text-xs font-medium text-[var(--text-muted)] uppercase tracking-wide w-36">
            Change
          </th>
        </tr>
      </thead>
      <tbody>
        {entries.map(entry => (
          <tr
            key={entry.key}
            className="border-b border-[var(--border)] hover:bg-[var(--bg-card)] transition-colors"
          >
            <td className="px-3 py-2 text-[var(--text-primary)] capitalize">{entry.label}</td>
            <td className="px-3 py-2 text-right font-mono text-[var(--text-muted)]">
              {(entry.run_a * 100).toFixed(1)}%
            </td>
            <td className="px-3 py-2 text-right font-mono text-[var(--text-primary)]">
              {(entry.run_b * 100).toFixed(1)}%
            </td>
            <td className={`px-3 py-2 text-right font-mono ${
              entry.delta > 0 ? 'text-blue-400' : entry.delta < 0 ? 'text-red-400' : 'text-slate-400'
            }`}>
              {entry.delta > 0 ? '+' : ''}{(entry.delta * 100).toFixed(1)}%
            </td>
            <td className="px-3 py-2">
              <DeltaBar delta={entry.delta} />
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
```

### Design Decisions

- **Delta bar visualization**: A small horizontal bar chart in the rightmost column provides visual impact. Blue bars for improvement, red bars for degradation. Capped at 30% width for visual consistency.
- **Sortable columns**: All 4 data columns are sortable. Default sort by delta descending on delta column click (biggest changes first).
- **Percentage formatting**: All values displayed as percentages (multiplied by 100) since the API returns 0.0-1.0 floats.
- **Color coding** (F26, F27): Positive deltas in blue (`#3B82F6`), negative deltas in red (`#EF4444`), neutral in slate (`#94A3B8`).

---

## 10. Integration with Benchmarks.tsx

### Modifications to `ui/src/pages/Benchmarks.tsx`

Phase 23.3 creates this page with 4 tabs and implements Dashboard and Runs. Phase 23.4 replaces the Questions and Compare tab placeholders with the new components.

#### Imports to Add

```typescript
import QuestionsTable from '../components/benchmarks/QuestionsTable.tsx';
import QuestionDetail from '../components/benchmarks/QuestionDetail.tsx';
import RunCompare from '../components/benchmarks/RunCompare.tsx';
import { getRunResults } from '../api/eval.ts';
import type { EvalResultItem } from '../api/types.ts';
```

#### State to Add

Add to the existing page state:

```typescript
// Questions tab state
const [questionResults, setQuestionResults] = useState<EvalResultItem[]>([]);
const [questionsLoading, setQuestionsLoading] = useState(false);
const [questionsError, setQuestionsError] = useState<string | null>(null);
const [selectedQuestionId, setSelectedQuestionId] = useState<string | null>(null);
```

#### Data Loading for Questions Tab

Add a `useEffect` that loads results when the Questions tab is active and a run is available. The run ID should come from the latest run (which the Dashboard/Runs tabs already fetch):

```typescript
// Load question results when Questions tab is selected
useEffect(() => {
  if (activeTab !== 'questions') return;
  if (!latestRunId) return;

  setQuestionsLoading(true);
  setQuestionsError(null);
  getRunResults(latestRunId)
    .then(data => setQuestionResults(data.results))
    .catch(err => setQuestionsError(err instanceof Error ? err.message : 'Failed to load results'))
    .finally(() => setQuestionsLoading(false));
}, [activeTab, latestRunId]);
```

Where `latestRunId` is derived from the runs list already fetched by Phase 23.3:

```typescript
const latestRunId = runs.length > 0 ? runs[0].run_id : null;
```

#### Questions Tab Content

Replace the Questions tab placeholder with:

```tsx
{activeTab === 'questions' && (
  <div>
    {selectedQuestionId ? (
      <QuestionDetail
        questionId={selectedQuestionId}
        results={questionResults}
        evalType={evalType}
        onClose={() => setSelectedQuestionId(null)}
      />
    ) : (
      <>
        {questionsError && (
          <div className="rounded-xl border border-red-500/30 bg-red-500/5 p-4 text-sm text-red-400 mb-4">
            {questionsError}
          </div>
        )}
        <QuestionsTable
          results={questionResults}
          evalType={evalType}
          loading={questionsLoading}
          onQuestionClick={(qid) => setSelectedQuestionId(qid)}
        />
      </>
    )}
  </div>
)}
```

#### Compare Tab Content

Replace the Compare tab placeholder with:

```tsx
{activeTab === 'compare' && (
  <RunCompare
    evalType={evalType}
    runs={runs}
    runsLoading={runsLoading}
  />
)}
```

Where `runs` and `runsLoading` are already managed by Phase 23.3's Runs tab state.

#### Key Integration Points

1. **`evalType`**: The page-level eval type selector (from Phase 23.3) is passed to all Phase 23.4 components. When evalType changes, Question results should be re-fetched.
2. **`runs`**: The runs list (fetched by Phase 23.3 for the Runs tab) is reused by `RunCompare` for the dropdown selectors.
3. **`latestRunId`**: Derived from `runs[0]`. Used to fetch question-level results. If no runs exist, the Questions tab shows an empty state.
4. **Navigation**: Clicking a question in QuestionsTable opens QuestionDetail (state-driven, not route-based). The QuestionDetail has a close button that returns to the table.

---

## 11. Testing Strategy

### Unit Tests

**File**: `ui/src/test/components/benchmarks/QuestionsTable.test.tsx`

Test cases:
- Renders loading skeleton when `loading=true`
- Renders empty state when `results=[]`
- Groups results by `question_id` correctly
- Shows correct aggregate status (ERROR > CLARIFICATION > SUCCESS)
- Computes average confidence across roles
- Filters by category
- Filters by status
- Filters by search text (question ID and text)
- Sorts by all sortable columns (ID, category, status, confidence)
- Expands/collapses row on click
- Calls `onQuestionClick` when question text is clicked

**File**: `ui/src/test/components/benchmarks/QuestionDetail.test.tsx`

Test cases:
- Renders NL2SQL detail view with all sections
- Renders Graph Traversal detail view
- Renders Context Assembly detail view
- Shows correct summary stats (success/clarification/error counts)
- Calls `onClose` when X button clicked
- Handles results with null confidence

**File**: `ui/src/test/components/benchmarks/RoleResultGrid.test.tsx`

Test cases:
- Renders 6 columns for all roles
- Shows "No data" for missing roles
- Color-codes cells by status
- Shows eval-type-specific summary (table match for NL2SQL)
- Calls `onDetailClick` when Full Detail link clicked

**File**: `ui/src/test/components/benchmarks/RunCompare.test.tsx`

Test cases:
- Shows empty state when fewer than 2 runs
- Auto-selects last two runs
- Fetches comparison on run selection
- Shows error state on API failure
- Renders summary metric comparisons
- Renders category and role diff tables
- Renders changed questions list
- Shows git diff link when commits differ
- Does not fetch when same run selected for both

**File**: `ui/src/test/components/benchmarks/DiffTable.test.tsx`

Test cases:
- Renders all entries with correct values
- Formats labels with `formatLabel` prop
- Sorts by all columns
- Shows delta bars with correct colors (blue positive, red negative)
- Shows empty state when no data

### Test Fixtures

```typescript
// fixtures/evalResults.ts

import type { EvalResultItem } from '../../api/types.ts';

export const mockEvalResults: EvalResultItem[] = [
  {
    question_id: 'Q1.1',
    question_text: 'What was our revenue last quarter?',
    category: 'revenue_disambiguation',
    role: 'FINANCE',
    pipeline_status: 'SUCCESS',
    confidence: 0.85,
    total_time_ms: 1200,
    concepts_extracted: ['revenue', 'last quarter'],
    ambiguities_detected: ['revenue'],
    clarification_question: null,
    tables_selected: ['fct_revenue_recognition'],
    join_paths_found: 2,
    validation_pass: true,
    validation_errors: [],
    table_match: true,
    disambiguation_correct: true,
    error_message: null,
  },
  {
    question_id: 'Q1.1',
    question_text: 'What was our revenue last quarter?',
    category: 'revenue_disambiguation',
    role: 'EXECUTIVE',
    pipeline_status: 'ERROR',
    confidence: null,
    total_time_ms: 3500,
    concepts_extracted: ['revenue'],
    ambiguities_detected: ['revenue'],
    clarification_question: null,
    tables_selected: [],
    join_paths_found: 0,
    validation_pass: null,
    validation_errors: [],
    table_match: false,
    disambiguation_correct: null,
    error_message: 'No tables found for traverse',
  },
  {
    question_id: 'Q2.1',
    question_text: 'How many active customers do we have?',
    category: 'customer_metrics',
    role: 'SALES',
    pipeline_status: 'CLARIFICATION_NEEDED',
    confidence: 0.42,
    total_time_ms: 800,
    concepts_extracted: ['active customers', 'count'],
    ambiguities_detected: ['active'],
    clarification_question: 'What does "active" mean? Last 30 days, last 90 days, or has active subscription?',
    tables_selected: ['dim_customers'],
    join_paths_found: 1,
    validation_pass: null,
    validation_errors: [],
    table_match: true,
    disambiguation_correct: null,
    error_message: null,
  },
];
```

### Testing Commands

```bash
cd ui
npx vitest run src/test/components/benchmarks/ --reporter=verbose
```

### Type Verification

After implementing all components, run:

```bash
cd ui
npx tsc --noEmit
```

This catches type mismatches between the component props and the API response shapes.

---

## 12. Implementation Sequence

Execute in this order. Each step should be verified before proceeding.

### Step 1: TypeScript Types

**Action**: Append eval-related types to `ui/src/api/types.ts` (if not already added by Phase 23.3).

**Verify**: `npx tsc --noEmit` passes.

### Step 2: API Service Functions

**Action**: Add `getRunResults()` and `compareRuns()` to `ui/src/api/eval.ts`.

**Verify**: `npx tsc --noEmit` passes.

### Step 3: DiffTable Component

**Action**: Create `ui/src/components/benchmarks/DiffTable.tsx`.

**Verify**: `npx tsc --noEmit` passes. Component has no external dependencies beyond types.

### Step 4: RoleResultGrid Component

**Action**: Create `ui/src/components/benchmarks/RoleResultGrid.tsx`.

**Verify**: `npx tsc --noEmit` passes.

### Step 5: QuestionsTable Component

**Action**: Create `ui/src/components/benchmarks/QuestionsTable.tsx` (imports RoleResultGrid).

**Verify**: `npx tsc --noEmit` passes.

### Step 6: QuestionDetail Component

**Action**: Create `ui/src/components/benchmarks/QuestionDetail.tsx`.

**Verify**: `npx tsc --noEmit` passes.

### Step 7: RunCompare Component

**Action**: Create `ui/src/components/benchmarks/RunCompare.tsx` (imports DiffTable).

**Verify**: `npx tsc --noEmit` passes.

### Step 8: Wire into Benchmarks Page

**Action**: Modify `ui/src/pages/Benchmarks.tsx` to import and render the new components in the Questions and Compare tabs.

**Verify**: `npx tsc --noEmit && npx vite build` both pass.

### Step 9: Tests

**Action**: Create test files under `ui/src/test/components/benchmarks/`.

**Verify**: `npx vitest run src/test/components/benchmarks/` passes.

---

## 13. Common Pitfalls

### 1. Phase 23.3 Type Conflicts

Phase 23.3 may have already defined some of the eval types in `types.ts`. Before adding types in Step 1, check what Phase 23.3 has already added. Do not duplicate interfaces. The types listed in Section 3 are the complete set needed; skip any that already exist.

### 2. Result Grouping by question_id

Results from the API are flat (one entry per question-role pair). The QuestionsTable must group them by `question_id`. With 75 questions and 6 roles, expect up to 450 result items grouped into 75 question groups. The grouping uses a `Map` for O(n) performance.

### 3. Status Priority for Aggregate Display

When showing one status badge per question (aggregated across roles), use worst-case priority: ERROR > CLARIFICATION_NEEDED > LOW_CONFIDENCE > SUCCESS. This ensures a question with even one ERROR role result shows as ERROR in the table, which is the correct behavior for regression detection.

### 4. Null Confidence Handling

Many results will have `null` confidence (e.g., ERROR results where the pipeline failed before scoring). The components must handle this:
- Display `--` for null confidence values
- Treat null as -1 when sorting (sort to bottom)
- Exclude null values when computing averages

### 5. Role Name Casing

The backend returns roles in UPPERCASE (`FINANCE`, `SALES`, etc.) while `ui/src/lib/constants.ts` uses lowercase (`finance`, `sales`). The `RoleResultGrid` normalizes with `toUpperCase()` when matching. Do not change the ROLES constant.

### 6. Eval Type Switching

When `evalType` changes (user selects a different eval type from the page dropdown), the Questions tab must clear its results and re-fetch. The `useEffect` dependency on `evalType` handles this automatically, but the `latestRunId` must also update (it comes from the filtered runs list which changes by eval type).

### 7. Run Comparison Same-Run Guard

The compare endpoint should not be called with the same run ID for both A and B. The UI guards against this by checking `runAId === runBId` and showing a warning message instead of making the API call.

### 8. DiffTable Reusability

`DiffTable` is designed to be generic. It accepts any `Record<string, { run_a: number; run_b: number; delta: number }>` structure. The `by_category` and `by_role` data from the compare API both match this shape. The `formatLabel` prop allows customizing how keys are displayed (e.g., replacing underscores with spaces for category names).

### 9. Fragment Keys in QuestionsTable

The expanded rows use React fragments (`<>...</>`) wrapping two `<tr>` elements per question. Each `<tr>` must have a unique `key`. The main row uses `questionId` and the expanded row uses `${questionId}-expanded`.

### 10. Import Path Extensions

This codebase uses explicit `.tsx`/`.ts` extensions in imports (e.g., `import Foo from './Foo.tsx'`). Always include the extension. Vite resolves these correctly, but omitting them may cause TypeScript errors depending on config.

---

## 14. Acceptance Criteria

Mapped to PRD requirements:

| PRD ID | Requirement | Component | Verification |
|--------|-------------|-----------|-------------|
| F18 | Table of all questions with latest result | QuestionsTable | Table renders with ID, text, category, status, confidence columns |
| F19 | Expand row to see all role results | QuestionsTable + RoleResultGrid | Clicking row expands to show 6-column role grid |
| F20 | Filter by category, complexity, status | QuestionsTable | Three filter controls work independently and together |
| F21 | Color-coded cells | RoleResultGrid + QuestionsTable | Green/amber/red colors match status |
| F22 | Click question for full detail | QuestionsTable + QuestionDetail | Clicking question text opens detail view with concepts, tables, SQL, validation |
| F23 | Historical trend per question (Should) | *Deferred* | Requires multiple runs; can be added as sparkline in QuestionsTable later |
| F24 | Two-run selector | RunCompare | Two dropdowns listing recent runs |
| F25 | Side-by-side summary metrics with deltas | RunCompare | 5 metric comparison cards with delta highlights |
| F26 | Per-category diff table | RunCompare + DiffTable | Category diff table with run A, run B, delta, visual bar |
| F27 | Per-role diff table | RunCompare + DiffTable | Role diff table with same structure |
| F28 | Question-level diff (Should) | RunCompare | Changed questions list shown when available |
| F29 | Git commit diff link (Should) | RunCompare | GitHub compare link shown when commits differ |

### Deferred Items

- **F23 (Historical trend per question)**: Requires sparkline component and per-question trend data across multiple runs. The backend would need a new endpoint like `GET /api/v1/eval/trends/question/{question_id}`. This is a "Should" priority and can be added in a follow-up without architectural changes -- add a `Sparkline` column to `QuestionsTable` that fetches and renders a small line chart per question.

---

*Created: 2026-02-11*
*For: Phase 23.4 Implementation Agent*
*Inputs: BENCHMARKING_PRD.md (Phase 23.4), existing UI codebase patterns*
