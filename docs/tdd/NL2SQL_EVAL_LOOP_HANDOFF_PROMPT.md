# NL2SQL Evaluation Loop — Developer Agent Handoff Prompt

**Purpose**: This document provides all context needed for a developer agent to implement the NL2SQL Evaluation Loop without additional guidance.

---

## Project Context

You are building an evaluation harness that runs 75 business questions through the NL2SQL pipeline under 6 personas, evaluates results, ingests feedback into the knowledge graph, and triggers enrichment. The system lives in `knowledge_extraction/eval/` within a larger Python-based knowledge extraction and graph platform.

### Tech Stack
- **Python 3.11** (system-managed, use `pip install --break-system-packages` for new packages)
- **Pydantic v2** (models — already used throughout the codebase)
- **httpx** (async HTTP client — new dependency, install it)
- **Click** (CLI framework — new dependency, install it)
- **asyncio** (async execution — stdlib)

### What Already Exists

| Component | Location | Relevance |
|-----------|----------|-----------|
| 75 business questions | `demo/data/BUSINESS_QUESTIONS.md` | Input data — parse into structured EvalQuestions |
| NL2SQL pipeline endpoint | `nl2sql_service/api/routers/pipeline.py` | `POST /api/v1/pipeline` on port 8001 |
| Pipeline request model | `nl2sql_service/api/models/requests.py:229` | `PipelineRequest` — question, session_id, user_id, preferences |
| Pipeline response model | `nl2sql_service/api/models/responses.py:456` | `PipelineResponse` — all stage results, SQL, confidence |
| NL2SQL feedback endpoint | `nl2sql_service/api/routers/feedback.py` | `POST /api/v1/feedback` — score, comment, corrected_sql |
| NL2SQL feedback model | `nl2sql_service/api/models/requests.py:257` | `FeedbackRequest` — request_id, score (-1/0/1), comment |
| Graph API feedback endpoint | `knowledge_extraction/api/routers/feedback.py` | `POST /api/v1/feedback` on port 8000 |
| Graph API feedback model | `knowledge_extraction/api/models/requests.py:153` | `FeedbackRequest` — feedback_type, entity_ids, signal, source_service |
| Enrichment pipeline | `scripts/daily_intelligence.sh` | 7-step pipeline: resolve → discover → enrich → learn → snapshot |
| Reasoning event emitter | `nl2sql_service/api/reasoning_emitter.py` | Fire-and-forget events to Graph API (informational) |

### What Needs to Be Built

```
knowledge_extraction/eval/
├── __init__.py              # Package init
├── models.py                # Pydantic models: EvalQuestion, EvalRunResult, EvalReport
├── questions.py             # QuestionLoader: parse BUSINESS_QUESTIONS.md
├── runner.py                # EvalRunner: async HTTP calls to NL2SQL pipeline
├── evaluator.py             # Evaluator: score results against criteria
├── feedback.py              # FeedbackIngestor: submit to NL2SQL + Graph API
├── reporter.py              # ReportGenerator: JSON + Markdown reports
└── enrichment.py            # trigger_enrichment(): shell out to daily_intelligence.sh

scripts/
└── eval_loop.py             # CLI entry point (Click)

tests/unit/eval/
├── test_questions.py        # Question parser tests
├── test_evaluator.py        # Scoring logic tests
├── test_reporter.py         # Report generation tests
└── test_feedback.py         # Feedback mapping tests

reports/eval/                # Output directory (add to .gitignore)
```

~14 new files + 1 modified file (.gitignore).

---

## Key Reference File: Implementation TDD

**`docs/tdd/NL2SQL_EVAL_LOOP_TDD.md`** — This is your primary specification. It contains:
- Complete Pydantic model definitions
- Question parsing regex patterns
- Runner architecture with httpx
- Evaluation scoring rules
- Feedback payload shapes (both APIs)
- CLI command structure with Click
- Report generation templates

**Read this TDD thoroughly before starting any implementation.**

---

## Execution Instructions

### Implementation Order

Execute phases strictly in order: **Models → Questions → Runner → Evaluator → Reporter → Feedback → CLI**

Each phase depends on components from the previous phase (especially models.py which is used everywhere).

### Within Each Phase

Follow this order:
1. Create the module file in `knowledge_extraction/eval/`
2. Implement the class/functions as specified in the TDD
3. Write unit tests in `tests/unit/eval/`
4. Verify: `python3 -m pytest tests/unit/eval/ -v -o "addopts="`

### Before Starting

Install new dependencies:
```bash
pip install --break-system-packages httpx click
```

Create the output directory:
```bash
mkdir -p reports/eval
```

Add to `.gitignore`:
```
reports/eval/
```

---

## Key Conventions

### HTTP Client Pattern
Use httpx (not requests) for async support:
```python
async with httpx.AsyncClient(base_url=url, timeout=30.0) as client:
    resp = await client.post("/pipeline", json=payload)
    resp.raise_for_status()
    data = resp.json()
```

### Pydantic Model Pattern
Follow existing codebase patterns (see `knowledge_extraction/api/models/requests.py`):
```python
class EvalQuestion(BaseModel):
    id: str = Field(description="Question ID")
    text: str = Field(description="Question text")
    category: QuestionCategory
```

### Error Handling Pattern
Never crash the eval loop on a single question failure:
```python
try:
    response = await client.post("/pipeline", json=payload)
    response.raise_for_status()
except Exception as e:
    return EvalRunResult(pipeline_status="ERROR", error_message=str(e))
```

### Test Pattern
Follow existing test patterns (see `tests/unit/discovery/test_models.py`):
```python
def test_question_parsing():
    loader = QuestionLoader()
    questions = loader.load_all()
    assert len(questions) == 75
    assert all(q.id for q in questions)
```

### CLI Pattern
Use Click for CLI (consistent with industry standard):
```python
@click.group()
def cli():
    """NL2SQL Evaluation Loop."""
    pass

@cli.command()
@click.option("--category", type=str, default=None)
def run(category):
    asyncio.run(_run_eval(category=category))
```

---

## Existing Code to Study

| File | Pattern to Learn |
|------|-----------------|
| `knowledge_extraction/discovery/models.py` | Pydantic models with enums, Field descriptions |
| `knowledge_extraction/api/models/requests.py:153` | Graph API FeedbackRequest exact shape |
| `nl2sql_service/api/models/requests.py:229` | PipelineRequest exact shape |
| `nl2sql_service/api/models/responses.py:456` | PipelineResponse exact shape |
| `nl2sql_service/api/routers/feedback.py` | How NL2SQL feedback endpoint works |
| `scripts/daily_intelligence.sh` | Enrichment pipeline steps and invocation |
| `demo/data/BUSINESS_QUESTIONS.md` | Question format, section structure |

---

## API Contracts

### NL2SQL Pipeline (POST http://localhost:8001/api/v1/pipeline)

**Request:**
```json
{
    "question": "What was our revenue last quarter?",
    "session_id": "eval_20260209_143000",
    "user_id": "eval_user_finance",
    "validate_sql": true,
    "include_trace": true,
    "preferences": {
        "user_role": "FINANCE"
    }
}
```

**Response (SUCCESS):**
```json
{
    "request_id": "pipeline_abc123",
    "status": "SUCCESS",
    "sql": "SELECT ...",
    "explanation": "This query...",
    "confidence": 0.82,
    "parse_result": {
        "concepts": [{"text": "revenue", "type": "METRIC", "confidence": 0.98}],
        "ambiguities": [],
        "clarification": null
    },
    "traverse_result": {
        "tables_found": [{"id": "table:fct_revenue", "name": "fct_revenue", "relevance_score": 0.9, "columns": [...]}],
        "join_paths": [...]
    },
    "validate_result": {
        "validation": {"syntax_valid": true, "tables_exist": true, "columns_exist": true, "errors": []}
    },
    "total_time_ms": 2100
}
```

**Response (CLARIFICATION_NEEDED):**
```json
{
    "request_id": "pipeline_def456",
    "status": "CLARIFICATION_NEEDED",
    "sql": null,
    "clarification": {
        "question": "Do you mean gross revenue, MRR, ARR, net revenue, or recognized revenue?",
        "options": [{"value": "gross", "label": "Gross Revenue", "description": "..."}],
        "round": 1,
        "max_rounds": 3
    },
    "parse_result": { ... },
    "total_time_ms": 450
}
```

### NL2SQL Feedback (POST http://localhost:8001/api/v1/feedback)

```json
{
    "request_id": "pipeline_abc123",
    "score": 1,
    "comment": "[eval_loop] category=revenue_disambiguation role=FINANCE status=SUCCESS"
}
```

### Graph API Feedback (POST http://localhost:8000/api/v1/feedback)

```json
{
    "feedback_type": "query_result",
    "entity_ids": ["table:fct_revenue", "table:fct_mrr"],
    "signal": "positive",
    "user_id": "eval_user_finance",
    "source_service": "eval_loop",
    "session_id": "eval_20260209_143000",
    "context": {
        "question": "What was our revenue last quarter?",
        "question_id": "Q1.1",
        "category": "revenue_disambiguation",
        "role": "FINANCE",
        "pipeline_status": "SUCCESS",
        "confidence": 0.82
    }
}
```

---

## Question Parsing Details

The `BUSINESS_QUESTIONS.md` file uses this consistent format:

```markdown
## N. Category Name

### N.M "Question text here?"

**Ambiguous Term:** `term`

| Interpretation | dbt Table | ... |
|----------------|-----------|-----|
| ... | `table_name` | ... |
```

**Parsing approach:**
1. Split by `## N.` headers to get 8 category sections
2. Within each section, find `### N.M "..."` patterns for questions
3. Extract ambiguous term from `**Ambiguous Term:**` lines
4. Extract expected tables from `| ... | \`table_name\` | ... |` rows
5. Map section number to `QuestionCategory` enum

**Edge cases:**
- Section 8 (Definition Ambiguity) uses `### 8.N "..."` format like others
- Some questions have `**Ambiguities:**` (plural) instead of `**Ambiguous Term:**`
- Some tables appear in `**Tables Involved:**` lists instead of interpretation tables
- Question Q3.8 references 4 systems — has highest `source_systems` count

---

## Verification

After each phase, verify:
```bash
# Tests pass
python3 -m pytest tests/unit/eval/ -v -o "addopts="

# No import errors
python3 -c "from knowledge_extraction.eval import models, questions, runner, evaluator, feedback, reporter"
```

After all phases:
```bash
# Full unit test suite
python3 -m pytest tests/unit/eval/ -v -o "addopts="

# Verify question parsing
python3 -c "
from knowledge_extraction.eval.questions import QuestionLoader
loader = QuestionLoader()
qs = loader.load_all()
print(f'Loaded {len(qs)} questions across {len(set(q.category for q in qs))} categories')
for cat in sorted(set(q.category.value for q in qs)):
    count = sum(1 for q in qs if q.category.value == cat)
    print(f'  {cat}: {count}')
"

# Dry run (skip feedback)
python3 scripts/eval_loop.py run --question Q1.1 --role FINANCE --skip-feedback -v
```

---

## Common Pitfalls

1. **`PipelineRequest.preferences` is a dict, not a typed model.** Pass `{"user_role": "FINANCE"}` as a plain dict. The pipeline reads `preferences.get("user_role")` internally. There is no `user_role` field on `PipelineRequest` itself.

2. **`ParseRequest.user_role` exists but `PipelineRequest` does not forward it.** The pipeline constructs `ParseRequest` internally from `PipelineRequest` fields. Role information must go through `preferences`.

3. **NL2SQL FeedbackRequest uses `score` (-1/0/1 integer).** Graph API FeedbackRequest uses `signal` ("positive"/"negative"/"correction" string). These are different APIs with different schemas.

4. **`tables_found[].name` vs `tables_found[].id`.** The traverse result returns both. `name` is the table name (e.g., "fct_revenue"), `id` is the entity ID (e.g., "table:fct_revenue"). Use `name` for display, `id` for entity references in feedback.

5. **BUSINESS_QUESTIONS.md has 75 questions, not 60.** The original plan mentioned 60, but the file actually contains 75 across 8 categories. Parse all of them.

6. **The pipeline may return `parse_result: null` if `include_trace: false`.** Always set `include_trace: true` in eval requests to get full stage results.

7. **`validation_pass` requires all three booleans.** Check `syntax_valid AND tables_exist AND columns_exist`. A query can be syntactically valid but reference non-existent tables.

8. **Graph API feedback `signal` must be one of: "positive", "negative", "correction".** Any other value returns HTTP 422.

9. **`pip install --break-system-packages`** is required on this system (externally managed Python environment).

10. **Existing tests use `python3 -m pytest tests/ -v -o "addopts="`.** The `-o "addopts="` override is necessary to suppress project-level pytest configuration.

---

## Final Deliverable

A working evaluation loop that:
- [ ] Parses all 75 questions from `BUSINESS_QUESTIONS.md`
- [ ] Runs each question under 6 personas via `POST /api/v1/pipeline`
- [ ] Evaluates results: pipeline status, table selection, validation, disambiguation
- [ ] Generates JSON + Markdown reports in `reports/eval/`
- [ ] Submits feedback to NL2SQL (`POST /feedback`, score) and Graph API (`POST /feedback`, signal)
- [ ] Optionally triggers enrichment via `scripts/daily_intelligence.sh`
- [ ] CLI supports: `--category`, `--question`, `--role`, `--concurrency`, `--skip-feedback`, `--enrich`
- [ ] Unit tests cover question parsing, evaluation logic, feedback mapping, report generation
- [ ] Single question dry run works: `python3 scripts/eval_loop.py run --question Q1.1 --role FINANCE --skip-feedback`
