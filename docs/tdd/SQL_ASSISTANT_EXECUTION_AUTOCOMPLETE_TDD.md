# SQL Assistant: SQL Execution & Live Autocomplete — Technical Design Document

**Version**: 1.0
**Date**: 2026-03-31
**Status**: Implementation
**PRD**: `docs/design/SQL_ASSISTANT_EXECUTION_AUTOCOMPLETE_PRD.md`
**Parent TDD**: `docs/tdd/SQL_ASSISTANT_REACTIVE_TDD.md`

---

## 1. Overview

This TDD covers two enhancements to the SQL Assistant demo:

1. **SQL Execution** — Run SQL against BigQuery from the editor, display results in a table
2. **Live Autocomplete** — Fetch table/column names from the Graph API instead of relying on analysis cache

---

## 2. Backend: SQL Execution Endpoint

### 2.1 BigQueryClient.execute()

Add `execute()` method to `nl2sql_service/clients/bigquery_client.py`:

```python
@dataclass
class QueryResult:
    columns: list[dict]     # [{"name": "col", "type": "STRING"}]
    rows: list[list]        # [[val1, val2], ...]
    total_rows: int
    truncated: bool
    bytes_processed: int
    estimated_cost_usd: float
    execution_time_ms: int
    warnings: list[str]
    is_mock: bool = False

async def execute(self, sql: str, max_rows: int = 1000, 
                  timeout_seconds: int = 30) -> QueryResult:
```

**Safety:**
- Reject non-SELECT statements (check after stripping comments/whitespace)
- Run dry_run first to estimate cost; reject if > $1.00
- Set `maximum_bytes_billed` on the job config
- Apply LIMIT if not present (append `LIMIT {max_rows}`)
- Use `job.result(timeout=timeout_seconds)`

**Mock mode:** When BigQuery is unavailable, return mock results based on SQL structure (table name → generate plausible column names and sample data).

### 2.2 Router: POST /api/v1/nl2sql/execute

New file: `nl2sql_service/api/routers/execute.py`

```python
router = APIRouter(prefix="/execute", tags=["execute"])

class ExecuteRequest(BaseModel):
    sql: str
    project_id: Optional[str] = None
    max_rows: int = Field(default=100, le=1000)
    timeout_seconds: int = Field(default=30, le=60)

class ColumnInfo(BaseModel):
    name: str
    type: str

class ExecuteResponse(BaseModel):
    status: str  # "success" | "error"
    columns: list[ColumnInfo] = []
    rows: list[list] = []
    total_rows: int = 0
    truncated: bool = False
    bytes_processed: int = 0
    estimated_cost_usd: float = 0.0
    execution_time_ms: int = 0
    warnings: list[str] = []
    error: Optional[str] = None
    error_type: Optional[str] = None

@router.post("", response_model=ExecuteResponse)
async def execute_sql(request: ExecuteRequest) -> ExecuteResponse:
```

Register in `nl2sql_service/api/main.py` or equivalent router registry.

---

## 3. Frontend: Live Autocomplete

### 3.1 SchemaCache Enhancement

Modify `ui/src/lib/schemaCache.ts`:

```typescript
// Add method to bulk-load tables from /fast/tables/list
ingestFromTableList(tables: { id: string; name: string; description?: string }[]): void

// Add method to load columns from API
async fetchColumns(tableName: string): Promise<CachedColumn[]>
```

### 3.2 Autocomplete Data Flow

```
Page Mount
    → GET /api/v1/fast/tables/list
    → schemaCache.ingestFromTableList(response.tables)
    → autocomplete now has all table names

User types "FROM cust"
    → detectAutocompleteContext() returns { type: 'table' }
    → SchemaAutocomplete filters cached tables by "cust"
    → Shows: dim_customers, fct_customer_health, ...

User types "c."
    → detectAutocompleteContext() returns { type: 'column', table: 'c' }
    → Resolve alias 'c' → 'dim_customers' using SQL parse
    → If columns not cached: GET /fast/tables/search?q=dim_customers
    → Then GET /fast/columns/suggest?context=<entity_id>
    → SchemaAutocomplete shows columns with types
```

### 3.3 Improved Context Detection

Update `ui/src/lib/autocompleteContext.ts`:

Add SELECT-context detection: when cursor is in SELECT clause and tables exist in FROM/JOIN, suggest columns from all referenced tables.

```typescript
export type AutocompleteMode =
  | { type: 'table' }
  | { type: 'column'; table: string }
  | { type: 'select_column'; tables: string[] }  // NEW
  | { type: 'join_condition'; left: string; right: string }
  | { type: 'none' };
```

### 3.4 Column Fetching

New API module: `ui/src/api/graphSchema.ts`

```typescript
export async function fetchAllTables(): Promise<TableListItem[]>
export async function fetchTableColumns(tableName: string): Promise<ColumnInfo[]>
```

Uses Graph API client (port 8000) via `/fast/tables/list` and `/fast/columns/suggest`.

---

## 4. Frontend: SQL Execution UI

### 4.1 New Components

| Component | File | Responsibility |
|-----------|------|---------------|
| `QueryResultsPanel` | `ui/src/components/demos/sql-assistant/QueryResultsPanel.tsx` | Data table + metadata bar |
| `useQueryExecution` | `ui/src/hooks/useQueryExecution.ts` | Execute SQL, manage loading/results/error state |

### 4.2 QueryResultsPanel

```
+------------------------------------------------------------+
| Results (3 rows, 245ms, 1.0 MB, $0.00)          [Collapse] |
+------------------------------------------------------------+
| segment      | count                                       |
|--------------|---------------------------------------------|
| Enterprise   | 142                                         |
| SMB          | 891                                         |
| Mid-Market   | 367                                         |
+------------------------------------------------------------+
```

- Sticky header row
- Scrollable body (max-height 300px)
- Metadata bar: row count, execution time, bytes processed, cost
- Error state: red banner with error message
- Loading state: skeleton rows

### 4.3 SqlEditor Changes

- Add Run button (play icon) top-right of editor
- Ctrl+Enter keyboard shortcut to execute
- Execution state indicator (spinner when running)

### 4.4 DemoSqlAssistant Page Changes

- Add `useQueryExecution` hook
- Wire Run button to execution
- Show `QueryResultsPanel` below editor
- Layout: editor + results in left column, recommendations in right column

---

## 5. Implementation Sequence

1. Backend: `BigQueryClient.execute()` + mock fallback
2. Backend: `POST /nl2sql/execute` router
3. Frontend: `graphSchema.ts` API module
4. Frontend: `schemaCache.ts` enhancements (bulk load, column fetch)
5. Frontend: `autocompleteContext.ts` improvements
6. Frontend: `SchemaAutocomplete.tsx` updates (live data, better UX)
7. Frontend: `useQueryExecution.ts` hook
8. Frontend: `QueryResultsPanel.tsx` component
9. Frontend: `SqlEditor.tsx` changes (run button, Ctrl+Enter)
10. Frontend: `DemoSqlAssistant.tsx` integration

---

## 6. Testing

- Unit test: `BigQueryClient.execute()` mock mode
- Unit test: `autocompleteContext.ts` new SELECT-context detection
- Integration: Execute endpoint returns mock results when BQ unavailable
- Manual: Autocomplete shows tables on fresh page load
- Manual: Tab acceptance works in all browsers
