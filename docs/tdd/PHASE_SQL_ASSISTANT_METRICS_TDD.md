# SQL Assistant Metric Suggestions — Technical Design Document

**Author:** Claude Opus 4.6
**Date:** 2026-02-09
**Status:** Approved
**Phase:** SQL Assistant Enhancement

---

## 1. Overview

### Problem
The SQL Assistant currently suggests tables, joins, security fixes, performance warnings, and term disambiguations — but has no awareness of **business metrics** defined in the dbt semantic layer (MetricFlow). When a user writes `SELECT SUM(revenue)`, the assistant doesn't know that `total_mrr` is a defined metric with a canonical expression `SUM(mrr_amount)`, valid dimensions, and default filters.

### Solution
Add a **Metric Suggestions** component to the SQL Assistant that:
1. Queries the knowledge graph for relevant dbt metrics based on SQL context
2. Returns metric definitions with SQL snippets, dimensions, and filters
3. Allows users to apply metrics directly into their SQL SELECT clause

### Prerequisites
- **Graph population**: dbt extraction must include semantic layer entities (`dbt_metric`, `dbt_measure`, `dbt_dimension`)
- The `semantic_manifest.json` exists in the dbt fixtures with 25+ metric definitions

---

## 2. Architecture

### Data Flow

```
User types SQL → useReactiveAnalysis (800ms debounce, full tier)
                    → POST /api/v1/sql-assistant/analyze { include: [..., "metrics"] }
                        → SqlAssistantOrchestrator
                            → MetricSuggesterService.suggest()
                                → Graph query (or mock fallback)
                        → SqlAssistantResponse { metric_suggestions: [...] }
                    → Frontend maps BackendMetricSuggestion → MetricSuggestion
                → RecommendationStack renders MetricCard components
                    → User clicks "Apply" → insertMetric() → SQL updated
```

### Layers Modified

| Layer | Files | Change |
|-------|-------|--------|
| **Graph** | dbt extraction re-run | Populate dbt_metric, dbt_measure, dbt_dimension entities |
| **Backend Models** | `common.py`, `responses.py`, `requests.py`, `__init__.py` | Add `METRICS` enum, `MetricSuggestion` model |
| **Backend Service** | `metric_suggester.py` (new), `orchestrator.py`, `__init__.py` | New service + orchestrator wiring |
| **Backend Router** | `sql_assistant.py` | Response model already dynamic (no change needed) |
| **Frontend Types** | `types.ts` | Add `MetricSuggestion` interface, extend `SqlAnalysisResponse` |
| **Frontend API** | `sqlAssistant.ts` | Add backend mapping, `BackendMetricSuggestion` |
| **Frontend Hook** | `useReactiveAnalysis.ts` | Add `'metrics'` to `FULL_COMPONENTS` |
| **Frontend Component** | `MetricCard.tsx` (new) | Metric suggestion card with Apply action |
| **Frontend Stack** | `RecommendationStack.tsx` | Add metrics section |
| **Frontend Page** | `DemoSqlAssistant.tsx` | Add `handleAcceptMetric` handler |
| **Frontend Rewriter** | `queryRewriter.ts` | Add `insertMetric()` function |
| **E2E Tests** | `demo-sql-assistant.spec.ts` | Add metric mock data and tests |

---

## 3. Backend Design

### 3.1 Model Changes

**`common.py`** — Add to `AnalysisComponent` enum:
```python
class AnalysisComponent(str, Enum):
    TABLES = "tables"
    JOINS = "joins"
    SECURITY = "security"
    PERFORMANCE = "performance"
    DISAMBIGUATION = "disambiguation"
    METRICS = "metrics"  # NEW
```

**`responses.py`** — New response model:
```python
class MetricMeasure(BaseModel):
    """A measure used by a metric."""
    name: str
    agg: str          # sum, count, count_distinct, average, min, max
    expr: str          # SQL expression
    description: str = ""

class MetricSuggestion(BaseModel):
    """A suggested metric from the semantic layer."""
    metric_id: str
    name: str
    label: str
    description: str
    metric_type: str   # simple, derived, cumulative, ratio
    sql_snippet: str   # Ready-to-use SQL expression (e.g. "SUM(mrr_amount)")
    confidence: int = Field(ge=0, le=100)
    reasons: List[str]
    measures: List[MetricMeasure]
    dimensions: List[str]        # Valid GROUP BY dimensions
    filters: List[str]           # Default WHERE filters
    group_name: Optional[str] = None  # finance, customers, product
```

**`SqlAssistantResponse`** — Add field:
```python
metric_suggestions: Optional[List[MetricSuggestion]] = None
```

**`requests.py`** — Add option:
```python
class SqlAssistantOptions(BaseModel):
    max_metric_suggestions: int = Field(default=5, ge=1, le=20)
```

### 3.2 MetricSuggesterService

New file: `nl2sql_service/api/services/sql_assistant/metric_suggester.py`

**Responsibilities:**
1. Extract column/term references from parsed SQL
2. Query knowledge graph for matching dbt_metric entities
3. Score and rank metrics by relevance to the SQL context
4. Fall back to mock data when graph client is unavailable

**Scoring factors:**
- **Column match (40 pts)**: Metric references columns in the query
- **Term match (30 pts)**: Metric name matches a term in the SQL (e.g., "revenue" matches `total_mrr`)
- **Table match (20 pts)**: Metric's source table is referenced in the query
- **Role preference (10 pts)**: Metric's group matches user role (finance→FINANCE, product→PRODUCT)

**Mock fallback**: Returns a curated set of metrics from the semantic manifest when graph is unavailable — ensures the demo UI works without Neo4j.

### 3.3 Orchestrator Changes

In `orchestrator.py`:
```python
if AnalysisComponent.METRICS in request.include:
    tasks["metrics"] = self._metric_suggester.suggest(
        sql_analysis=sql_analysis,
        role=role,
        options=request.options,
    )
```

Response assembly:
```python
metric_suggestions=results.get("metrics"),
```

---

## 4. Frontend Design

### 4.1 Type Changes

**`types.ts`** — New interface:
```typescript
export interface MetricSuggestion {
  metric_id: string;
  name: string;
  label: string;
  description: string;
  metric_type: string;
  sql_snippet: string;
  confidence: number;        // 0-1 (mapped from 0-100)
  reasons: string[];
  measures: { name: string; agg: string; expr: string; description?: string }[];
  dimensions: string[];
  filters: string[];
  group_name?: string;
}
```

**`SqlAnalysisResponse`** — Add field:
```typescript
metrics?: MetricSuggestion[];
```

### 4.2 API Mapping (`sqlAssistant.ts`)

Backend sends `metric_suggestions` with confidence 0-100. Frontend maps:
```typescript
function mapMetric(b: BackendMetricSuggestion): MetricSuggestion {
  return {
    metric_id: b.metric_id,
    name: b.name,
    label: b.label,
    description: b.description,
    metric_type: b.metric_type,
    sql_snippet: b.sql_snippet,
    confidence: b.confidence / 100,
    reasons: b.reasons ?? [],
    measures: (b.measures ?? []).map(m => ({
      name: m.name, agg: m.agg, expr: m.expr, description: m.description,
    })),
    dimensions: b.dimensions ?? [],
    filters: b.filters ?? [],
    group_name: b.group_name,
  };
}
```

### 4.3 MetricCard Component

**File:** `ui/src/components/demos/sql-assistant/cards/MetricCard.tsx`

**Visual design:**
- Purple accent color (distinct from blue tables, amber security, teal terms)
- Shows: `label` (e.g. "Total MRR"), `metric_type` badge, confidence score
- Expanded view: description, SQL snippet, measures list, valid dimensions
- "Apply" button inserts `sql_snippet AS name` into SELECT clause

### 4.4 Query Rewriter (`queryRewriter.ts`)

New function: `insertMetric(sql, metric) → RewriteResult`
- Finds the SELECT clause
- Appends `metric.sql_snippet AS metric.name` after the last SELECT column
- If SELECT * is present, replaces it with the metric expression

### 4.5 RecommendationStack

Insert metrics section between **Tables** and **Joins** (semantic priority):
```
Security → Tables → Metrics → Joins → Performance → Disambiguation
```

Icon: `BarChart3` from lucide-react (chart icon for aggregation/metrics).

### 4.6 useReactiveAnalysis

Add `'metrics'` to `FULL_COMPONENTS` array (800ms debounce tier — not fast tier since metrics are less latency-sensitive than table/join suggestions).

---

## 5. Graph Population

### 5.1 Re-extract dbt with semantic layer

The `DbtExtractor` already has full `_extract_metrics()`, `_extract_semantic_models()`, and `_extract_semantic_relationships()` methods. The semantic manifest exists at `tests/fixtures/dbt/modern_saas_analytics/target/semantic_manifest.json`.

**Expected entities after extraction:**
- ~25 `dbt_metric` entities (total_mrr, total_arr, net_new_mrr, NRR, GRR, etc.)
- ~20 `dbt_measure` entities (mrr_amount, customer_count, etc.)
- ~15 `dbt_dimension` entities (date_month, mrr_type, plan_tier, etc.)
- 3 `dbt_saved_query` entities (executive_dashboard, product_engagement, revenue_waterfall)

**Expected relationships:**
- `USES_MEASURE`: metric → measure
- `USES_METRIC`: derived metric → input metric
- `GROUPS_BY`: metric → dimension
- `DERIVED_FROM`: measure → column
- `HAS_MEASURE`, `HAS_DIMENSION`: semantic model → measure/dimension

---

## 6. E2E Test Plan

### 6.1 Mock Data Addition

Add `metric_suggestions` to the `MOCK_ANALYSIS` constant in `demo-sql-assistant.spec.ts`:
```typescript
metric_suggestions: [
  {
    metric_id: 'dbt_metric:modern_saas.total_mrr',
    name: 'total_mrr',
    label: 'Total MRR',
    description: 'Total Monthly Recurring Revenue across all active subscriptions',
    metric_type: 'simple',
    sql_snippet: 'SUM(mrr_amount)',
    confidence: 90,
    reasons: ['Matches revenue-related columns in query'],
    measures: [{ name: 'mrr_amount', agg: 'sum', expr: 'mrr_amount' }],
    dimensions: ['date_month', 'customer_segment', 'plan_tier'],
    filters: [],
    group_name: 'finance',
  },
]
```

### 6.2 New Tests

1. **Metric section visible**: After typing SQL with revenue-related terms, "Metric Suggestions" section appears
2. **Metric card details**: Card shows label, metric_type, confidence, and SQL snippet
3. **Apply metric**: Clicking "Apply" inserts `SUM(mrr_amount) AS total_mrr` into SELECT clause

---

## 7. Risk Assessment

| Risk | Mitigation |
|------|-----------|
| No metrics in graph | Mock fallback in MetricSuggesterService |
| Graph query too slow | Metrics only in full tier (800ms debounce) |
| Metric SQL snippet invalid | Backend assembles snippet from verified measure definitions |
| Too many metric suggestions | Capped at `max_metric_suggestions` (default 5) |
| Frontend type mismatch | `mapMetric()` normalizes backend → frontend types |

---

## 8. Implementation Order

1. Write TDD (this document)
2. Re-run dbt extraction to populate graph with semantic layer entities
3. Backend: Add models, service, orchestrator wiring
4. Frontend: Add types, mapping, hook update
5. Frontend: Create MetricCard, wire into RecommendationStack and page
6. E2E tests: Update mocks and add metric tests
7. Run all tests, commit, push
