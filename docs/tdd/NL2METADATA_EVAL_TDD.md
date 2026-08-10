# NL2Metadata Evaluation — Technical Design Document

**Version**: 1.0
**Date**: 2026-03-31
**Status**: Implemented (see revision note)
**Phase**: 23.7
**PRD**: `docs/design/NL2METADATA_EVAL_PRD.md`

> **Revision note (2026-08-10):** This document describes the original
> architecture that targeted `POST /api/v1/nl2sql/model/chat`. The eval runner
> was since migrated to the LLM-driven agent
> (`knowledge_extraction/nl2metadata/`, see
> `docs/design/NL2METADATA_AGENT_PRD.md`) and now calls the Graph API directly.
> Sections describing the Model Chat request/response mapping, semaphore
> concurrency, and `has_visualization` are historical. The question set,
> scoring formula, and category taxonomy remain accurate.

---

## 1. Overview

This TDD specifies the implementation of the NL2Metadata evaluation module — a new eval type that tests the Model Chat endpoint (`POST /api/v1/nl2sql/model/chat`) using the existing pluggable evaluation framework.

## 2. Module Structure

```
knowledge_extraction/eval/nl2metadata/
├── __init__.py          # Public API exports
├── models.py            # NL2MetadataCategory, NL2MetadataQuestion, NL2MetadataResult
├── runner.py            # NL2MetadataRunner(BaseRunner)
├── evaluator.py         # NL2MetadataEvaluator(BaseEvaluator)
└── questions.py         # NL2MetadataQuestionLoader (YAML)
```

## 3. Data Models (`models.py`)

### 3.1 NL2MetadataCategory

```python
class NL2MetadataCategory(str, Enum):
    SCHEMA_DISCOVERY = "schema_discovery"
    LINEAGE_QUERY = "lineage_query"
    RELATIONSHIP_QUERY = "relationship_query"
    COMPARISON = "comparison"
    PATH_FINDING = "path_finding"
    IMPACT_ANALYSIS = "impact_analysis"
    DEFINITION_LOOKUP = "definition_lookup"
    GRAPH_STATS = "graph_stats"
    NEGATION = "negation"
    COLUMN_CONTEXT = "column_context"
    OWNER_LOOKUP = "owner_lookup"
```

### 3.2 NL2MetadataQuestion

Fields: id, text, category, difficulty, expected_intent, expected_response_type, expected_entity_names, acceptable_entity_names, unexpected_entity_names, expected_min_entities, expected_has_definition, expected_definition_contains, expected_has_lineage, expected_has_path, expected_has_stats, expected_confidence_min, expected_confidence_max, latency_sla_ms, tags.

### 3.3 NL2MetadataResult

Fields: question_id, description (question text), category, status (SUCCESS/ERROR/NOT_FOUND), entity_names_found, entity_ids_found, intent_detected, response_type, has_citations, has_visualization, has_lineage, has_path, has_stats, response_content, confidence, latency_ms, error_message.

Evaluation scores (filled by evaluator): entity_recall, entity_precision, intent_correct, response_type_correct, confidence_calibrated, latency_within_sla, composite_score.

## 4. Runner (`runner.py`)

### 4.1 HTTP Client

- Uses `httpx.AsyncClient` with configurable base URL and timeout
- Targets `POST /api/v1/nl2sql/model/chat`
- Request: `{ "message": question.text, "user_role": "data_engineer", "detail_level": "summary" }`
- Parses `ModelChatResponse` JSON

### 4.2 Response Parsing

Extracts from `response.message.graph_result`:
- `entities[].name` → `entity_names_found`
- `entities[].id` → `entity_ids_found`
- `intent` → `intent_detected`
- `visualization` presence → `has_visualization`
- `lineage` presence → `has_lineage`
- `citations` presence → `has_citations`

Falls back to text content for stats/definition responses.

### 4.3 Concurrency

- Semaphore-based concurrency control (default 3)
- Progress callback support

## 5. Evaluator (`evaluator.py`)

### 5.1 Per-Question Scoring

| Metric | Logic |
|--------|-------|
| entity_recall | `len(expected ∩ found) / len(expected)` (1.0 if no expected) |
| entity_precision | `len((expected ∪ acceptable) ∩ found) / len(found)` (1.0 if no found) |
| intent_correct | `result.intent_detected == question.expected_intent` |
| response_type_correct | `result.response_type == question.expected_response_type` |
| confidence_calibrated | `min <= result.confidence <= max` |
| latency_within_sla | `result.latency_ms <= question.latency_sla_ms` |

### 5.2 Composite Score

```
0.30 * entity_recall +
0.20 * entity_precision +
0.15 * float(intent_correct) +
0.10 * float(response_type_correct) +
0.10 * float(has_citations) +
0.10 * float(confidence_calibrated) +
0.05 * float(latency_within_sla)
```

### 5.3 Report Generation

Produces `EvalReport` with:
- `summary`: success_rate, avg_entity_recall, avg_entity_precision, intent_accuracy, avg_latency_ms, avg_confidence, avg_composite_score
- `by_category`: Per-NL2MetadataCategory breakdown
- `by_role`: Empty dict (NL2Metadata doesn't vary by role)
- `results`: List of `EvalRunResult` mapped from `NL2MetadataResult`

## 6. Question Loader (`questions.py`)

Standard YAML loader pattern matching `GraphTraversalQuestionLoader`:
- Default path: `knowledge_extraction/eval/questions/nl2metadata.yaml`
- Methods: `load_all()`, `load_by_category()`, `load_by_id()`, `load_by_tags()`

## 7. Integration Changes

### 7.1 `scripts/eval_loop.py`
- Remove `NL2METADATA` from exclusion list
- Add `_run_nl2metadata_eval()` async function
- Wire to NL2SQL service URL (Model Chat runs on NL2SQL service port 8001)

### 7.2 `ui/src/api/types.ts`
- Add `'nl2metadata'` to `EvalType` union

### 7.3 `ui/src/api/eval.ts`
- Add `'nl2metadata': 'NL2Metadata'` to `DISPLAY_NAMES`

### 7.4 `ui/src/pages/Benchmarks.tsx`
- Add `{ value: 'nl2metadata', label: 'NL2Metadata', color: '#F59E0B' }` to `EVAL_TYPE_OPTIONS`

## 8. Test Plan

- `test_nl2metadata_models.py`: Model validation, enum values, default fields
- `test_nl2metadata_evaluator.py`: Scoring logic (recall, precision, intent, composite)
- `test_nl2metadata_runner.py`: HTTP mock tests, response parsing, error handling
- `test_nl2metadata_questions.py`: YAML loading, filtering by category/tag
