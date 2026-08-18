# NL2Metadata Evaluation Framework — Product Requirements Document

**Version**: 1.0
**Date**: 2026-03-31
**Status**: Implemented (see revision note)
**Phase**: 23.7
**Author**: Phase 23.7 Planning Session

> **Revision note (2026-08-10):** This document describes the original
> architecture that targeted `POST /api/v1/nl2sql/model/chat`. The eval runner
> was since migrated to the LLM-driven agent
> (`knowledge_extraction/nl2metadata/`, see
> `docs/design/NL2METADATA_AGENT_PRD.md`) and now calls the Graph API directly.
> Sections describing the Model Chat request/response mapping, semaphore
> concurrency, and `has_visualization` are historical. The question set,
> scoring formula, and category taxonomy remain accurate.

---

## 1. Executive Summary

The Data Context Engine's **Model Chat** endpoint (`POST /api/v1/nl2sql/model/chat`) enables users to explore the knowledge graph using natural language. Questions like "What tables contain customer data?", "How does fct_revenue get populated?", and "What does MRR mean?" are answered with structured metadata responses including entities, lineage, graph visualizations, and citations.

This capability has **no evaluation framework**. We cannot measure:
- Does the model find the right entities for a given question?
- Are definitions returned accurately for ambiguous terms?
- Is lineage complete when asked about data flow?
- Does impact analysis identify all affected downstream entities?

**Phase 23.7 adds NL2Metadata evaluation** — a new eval type that tests the Model Chat endpoint across 11 intent categories with 35+ hand-curated questions, deterministic scoring, and full integration with the existing Benchmarking UI.

---

## 2. Problem Statement

### 2.1 Untested Core Capability

The Model Chat service answers metadata questions via graph traversal, intent parsing, and LLM-assisted response generation. Zero automated evaluation exists for this pipeline.

### 2.2 No Quality Baseline

Without evaluation, we cannot:
- Detect regressions when graph structure changes
- Measure improvement when adding new extractors or entity types
- Compare performance across query intents (schema discovery vs lineage vs definitions)

### 2.3 Missing from Benchmarking Dashboard

The Benchmarks page supports NL2SQL, Graph Traversal, and Context Assembly. NL2Metadata is the remaining gap.

---

## 3. Scope

### 3.1 In Scope

1. **Question set**: 35+ hand-curated questions across 11 intent categories
2. **Runner**: Async HTTP runner calling `POST /api/v1/nl2sql/model/chat`
3. **Evaluator**: Deterministic scoring (entity recall/precision, intent correctness, citation accuracy, response quality)
4. **CLI integration**: `eval_loop.py run --type nl2metadata`
5. **UI integration**: NL2Metadata tab in Benchmarks page with correct color/icon
6. **Neo4j storage**: Results stored via existing `EvalStorageAdapter`

### 3.2 Out of Scope

- Streaming endpoint evaluation (`/model/chat/stream`, WebSocket)
- Conversation follow-up evaluation (multi-turn)
- LLM-as-judge scoring (future enhancement)
- Rate limiter testing

---

## 4. Question Categories (11 Intent Types)

| Category | Intent | Example Question | Expected Output |
|----------|--------|-----------------|-----------------|
| Schema Discovery | `schema_discovery` | "What tables contain customer data?" | List of customer-related tables |
| Lineage Query | `lineage_query` | "Where does fct_revenue come from?" | Upstream source tables + lineage path |
| Relationship Query | `relationship_query` | "What joins to dim_customers?" | Tables with join relationships |
| Comparison | `comparison` | "Difference between fct_mrr and fct_revenue?" | Side-by-side comparison |
| Path Finding | `path_finding` | "How do orders and customers connect?" | Join path between entities |
| Impact Analysis | `impact_analysis` | "What breaks if I change stg_stripe__customers?" | Downstream dependent entities |
| Definition Lookup | `definition_lookup` | "What does MRR mean?" | Glossary definition + citations |
| Graph Stats | `graph_stats` | "How many tables do we have?" | Aggregate statistics |
| Negation | `negation` | "Which tables have no description?" | Filtered entity list |
| Column Context | `column_context` | "Tell me about the customer_id column" | Column details + usage |
| Owner Lookup | `owner_lookup` | "Who owns dim_customers?" | Owner attribution |

---

## 5. Evaluation Metrics

### 5.1 Deterministic Metrics

| Metric | Description | Computation |
|--------|-------------|-------------|
| **Entity Recall** | Fraction of expected entities found | `|found ∩ expected| / |expected|` |
| **Entity Precision** | Fraction of found entities that are expected | `|found ∩ expected| / |found|` |
| **Intent Correct** | Was the parsed intent correct? | Boolean match |
| **Response Type Correct** | Was the message type appropriate? | Boolean match |
| **Has Citations** | Does the response include citations? | Boolean check |
| **Confidence Calibrated** | Is confidence within expected range? | Range check |
| **Latency SLA** | Response time < threshold | `latency_ms < sla_ms` |

### 5.2 Composite Score

Weighted combination:
- 30% entity_recall
- 20% entity_precision
- 15% intent_correct
- 10% response_type_correct
- 10% has_citations
- 10% confidence_calibrated
- 5% latency_sla

### 5.3 Aggregation

Reports aggregate by:
- **By category** (11 intent types)
- **By difficulty** (easy, medium, hard)
- **Summary** (overall success_rate, avg_entity_recall, avg_entity_precision, avg_latency_ms)

---

## 6. Architecture

### 6.1 Module Structure

```
knowledge_extraction/eval/nl2metadata/
  __init__.py          # Public exports
  models.py            # NL2MetadataQuestion, NL2MetadataResult, NL2MetadataCategory
  runner.py            # NL2MetadataRunner(BaseRunner) — HTTP calls to Model Chat
  evaluator.py         # NL2MetadataEvaluator(BaseEvaluator) — deterministic scoring
  questions.py         # YAML question loader
```

### 6.2 Question File

```
knowledge_extraction/eval/questions/nl2metadata.yaml
```

### 6.3 Integration Points

- `knowledge_extraction/eval/models.py` — `EvalType.NL2METADATA` already defined
- `scripts/eval_loop.py` — Add `_run_nl2metadata_eval()` handler
- `ui/src/api/types.ts` — Add `'nl2metadata'` to `EvalType` union
- `ui/src/api/eval.ts` — Add display name mapping
- `ui/src/pages/Benchmarks.tsx` — Add NL2Metadata to type selector

---

## 7. Success Criteria

1. 35+ questions covering all 11 intent types
2. Runner successfully calls Model Chat endpoint and parses responses
3. Evaluator produces EvalReport compatible with existing storage/UI
4. `eval_loop.py run --type nl2metadata` runs end-to-end
5. Benchmarks UI displays NL2Metadata results alongside other eval types
6. All tests pass
