# PRD: Eval Loop Feedback 404 Bugfix

**Status:** Implemented

## Problem Statement

When running `scripts/eval_loop.py` for NL2SQL evaluation, the feedback submission step produces repeated `POST /api/v1/feedback HTTP/1.1 404 Not Found` errors. This prevents evaluation results from being fed back into the learning loop, degrading the system's ability to improve over time.

## Root Cause Analysis

Two URL routing bugs in `knowledge_extraction/eval/feedback.py` (`FeedbackIngestor`):

### Bug 1: NL2SQL Feedback URL Mismatch (Primary — causes 404)

- **What happens**: `FeedbackIngestor._submit_nl2sql()` posts to `{nl2sql_url}/feedback` which resolves to `http://localhost:8001/api/v1/feedback`.
- **Why it fails**: The NL2SQL service mounts all routers under `API_PREFIX = "/api/v1/nl2sql"` (`nl2sql_service/main.py:233`). The feedback endpoint is therefore at `/api/v1/nl2sql/feedback`, not `/api/v1/feedback`.
- **Evidence**: The eval runner (`knowledge_extraction/eval/runner.py:74`) correctly uses `/nl2sql/pipeline` for pipeline calls, but the feedback ingestor omits the `/nl2sql` segment.

### Bug 2: Graph API Feedback Trailing Slash (Secondary — silent failure)

- **What happens**: `FeedbackIngestor._submit_graph()` posts to `{graph_url}/feedback` which resolves to `http://localhost:8000/api/v1/feedback`.
- **Why it fails**: The Graph API feedback router (`knowledge_extraction/api/routers/feedback.py:29`) defines the POST endpoint as `@router.post("/", ...)`, creating the route at `/api/v1/feedback/` (with trailing slash). FastAPI returns a 307 redirect for the non-trailing-slash variant, but `httpx.AsyncClient` does not follow redirects by default (`follow_redirects=False`).
- **Impact**: Graph feedback submissions silently fail (return `False`) since the 307 status code ≠ 200.

## Scope

### In Scope
- Fix the NL2SQL feedback URL in `FeedbackIngestor._submit_nl2sql()`
- Fix the Graph API feedback router trailing slash inconsistency
- Update/add unit tests for feedback submission

### Out of Scope
- Changes to feedback processing logic
- Changes to eval runner pipeline calls (already working)
- NL2SQL service router restructuring

## Success Criteria

1. `python3 scripts/eval_loop.py run` completes without 404 errors on feedback submission
2. Both NL2SQL and Graph API feedback counts are non-zero after a run
3. Existing unit tests continue to pass
