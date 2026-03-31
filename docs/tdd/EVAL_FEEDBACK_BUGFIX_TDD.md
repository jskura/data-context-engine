# TDD: Eval Loop Feedback 404 Bugfix

**PRD**: `docs/design/EVAL_FEEDBACK_BUGFIX_PRD.md`

## Changes Required

### Change 1: Fix NL2SQL Feedback URL

**File**: `knowledge_extraction/eval/feedback.py`
**Method**: `FeedbackIngestor._submit_nl2sql()`
**Line**: 72

```python
# Before (broken):
resp = await client.post(f"{self.nl2sql_url}/feedback", json=payload)

# After (fixed):
resp = await client.post(f"{self.nl2sql_url}/nl2sql/feedback", json=payload)
```

**Rationale**: The NL2SQL service uses `API_PREFIX = "/api/v1/nl2sql"` for all routers. The eval runner already uses `/nl2sql/pipeline` correctly — the feedback ingestor must follow the same pattern.

### Change 2: Fix Graph API Feedback Router Trailing Slash

**File**: `knowledge_extraction/api/routers/feedback.py`
**Line**: 29

```python
# Before (creates /api/v1/feedback/ — requires trailing slash):
@router.post("/", response_model=FeedbackResponse, ...)

# After (creates /api/v1/feedback — matches client expectation):
@router.post("", response_model=FeedbackResponse, ...)
```

**Rationale**: The NL2SQL feedback router already uses `@router.post("")` (line 61 of `nl2sql_service/api/routers/feedback.py`). This makes the Graph API consistent and eliminates the trailing slash redirect that httpx doesn't follow.

## Test Plan

1. Run existing unit tests: `python3 -m pytest tests/unit/test_feedback_api.py -v`
2. Run eval feedback tests: `python3 -m pytest tests/unit/ -k feedback -v`
3. Verify Graph API feedback endpoint responds at `/api/v1/feedback` (no trailing slash)

## Risk Assessment

- **Low risk**: Both changes are URL path corrections with no logic changes
- **Backward compatibility**: The trailing slash variant (`/api/v1/feedback/`) will still work via FastAPI's `redirect_slashes` for any other clients
