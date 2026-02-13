# PRD: Query Intent Reconstruction & Adaptive Concept Resolution

**Author:** Claude Code
**Date:** 2026-02-12
**Status:** Draft
**Phase:** 24 (post-Phase 23 eval framework)

---

## 1. Problem Statement

The platform's feedback and learning system has three structural problems that prevent it from actually improving over time:

### 1.1 The Query Record Gap

Every query interaction produces ephemeral artifacts scattered across services. The NL2SQL pipeline holds the natural language question in a request variable. The context assembly generates a `ContextPackage` with recommended tables, join paths, and semantic mappings. The SQL generator produces SQL. The feedback endpoint receives a score. But **nothing ties these together as a durable, traversable record in the graph**.

The `ReasoningEvent` nodes partially capture pipeline stages, but they lack structure: the NL question is buried in a `context_snapshot` JSON blob, entity references are flat ID lists with no role semantics, and there is no index from `request_id` to the event chain. When feedback arrives later via `POST /feedback` with `request_id` and `score`, the system cannot look up what question was asked, what tables were used, or what concepts were resolved.

**Impact:** The learning loop has no atomic unit to learn from. Every signal is disconnected from its context.

### 1.2 The PREFERRED_OVER Problem

The current approach to learning entity preferences creates pairwise `PREFERRED_OVER` edges between chosen and rejected entities. This model is wrong in multiple ways:

**Combinatorial explosion.** If a disambiguation presents 5 options and the user picks one, the system creates 4 edges (chosen→rejected for each). With 10 options, 9 edges. The graph fills with edges that don't carry useful ranking information.

**No ranking semantics.** Given entities A, B, C, and D — if the user chose A over {B, C, D}, we get `A→B`, `A→C`, `A→D`. But these edges say nothing about whether B is better or worse than C. To reconstruct a ranking, you'd need to count incoming vs outgoing PREFERRED_OVER edges across all pairs and hope transitivity holds. It doesn't — different users in different contexts make contradictory choices that partially cancel each other's occurrence counters.

**Role-blind.** The edges have `evidence_type` and `occurrence_count` but no user role segmentation. A Sales analyst preferring `revenue_summary` over `raw_revenue` and an Engineer preferring the opposite increment and decrement the same counter. The result is noise, not signal.

**Context-free.** "Revenue" in "quarterly revenue by region" should resolve differently from "revenue" in "revenue per transaction." The edge captures no surrounding context.

**Impact:** The learning system cannot answer "for concept X and role Y, what's the best entity?" — the exact question context assembly needs to answer.

### 1.3 The SQL Writer Black Box

The context assembly pipeline sends N recommended tables to the LLM for SQL generation. The LLM uses M of them (M <= N). We currently have no structured way to know:

- Which offered tables the LLM chose not to use, and why
- Whether the LLM wished it had tables that weren't offered
- What join paths the LLM selected vs alternatives
- How the LLM interpreted ambiguous concepts

The `rejected_entity_ids` field on `ReasoningEvent` is almost always empty in practice because nobody populates it.

**Impact:** The strongest learning signal — what an expert SQL writer decided was relevant and irrelevant — is lost on every query.

### 1.4 Historical SQL is Unlabeled

BigQuery audit logs, user-corrected SQL, and external agent outputs contain SQL without accompanying natural language questions. This SQL encodes intent (tables, columns, aggregations, filters) but we have no process to reconstruct the business question it answered, map it back to graph entities, or feed it into the learning loop.

**Impact:** The richest source of "what users actually query" is ignored.

---

## 2. Goals

### Primary Goals

1. **Every query interaction creates a durable, traversable `QueryRecord` in the graph** that links the NL question, SQL, tables used, concepts resolved, user, role, session, and outcome (accepted/corrected/abandoned).

2. **Replace PREFERRED_OVER with role-scoped, ranked `RESOLVES_TO` edges** from concept terms to entities, so context assembly can ask: "For concept X and role Y, what's the historically best entity?"

3. **Build an SQL→Intent reconstruction pipeline** (structural parse + graph enrichment + LLM fallback) that can produce a `QueryRecord` from SQL alone — enabling learning from audit logs, corrections, and external sources.

4. **Close the SQL writer gap** by extracting implicit rejection signals (offered minus used) and optionally asking the LLM to report its reasoning, so every pipeline run produces both positive and negative signals.

### Non-Goals

- Building a full SQL query store or data catalog (this is about learning, not warehousing)
- Changing the NL2SQL pipeline's request/response contract (we add instrumentation, not restructure)
- Real-time serving of RESOLVES_TO during context assembly in this phase (we build the data; integration into the traversal loop is a fast follow)
- Supporting SQL dialects other than BigQuery (the structural parser can be extended later)

---

## 3. Key Concepts

### 3.1 QueryRecord

A first-class Neo4j node representing a single query interaction — the unit of learning.

```
(:QueryRecord {
  query_id:             String,       -- UUID
  nl_question:          String,       -- original NL or reconstructed
  nl_source:            String,       -- "user_input" | "llm_reconstructed" | "template"
  sql:                  String,       -- generated or provided SQL
  sql_source:           String,       -- "pipeline" | "user_correction" | "audit_log" | "external"
  intent_type:          String,       -- "aggregate" | "filter" | "trend" | "lookup" | "rank" | ...
  user_id:              String?,
  user_role:            String?,      -- from the 6-role taxonomy
  session_id:           String?,
  request_id:           String?,      -- links to NL2SQL pipeline request
  timestamp:            DateTime,
  outcome:              String?,      -- "accepted" | "corrected" | "abandoned" | null
  outcome_timestamp:    DateTime?,
  confidence:           Float,        -- pipeline confidence at generation time
  reconstruction_confidence: Float?,  -- if nl_source = "llm_reconstructed"
  processing_time_ms:   Int?,
})
```

**Relationships from QueryRecord:**

```
(qr:QueryRecord)-[:USED_TABLE]->(t:Entity)           -- tables in the SQL
(qr:QueryRecord)-[:OFFERED_TABLE]->(t:Entity)         -- tables offered by context assembly
(qr:QueryRecord)-[:USED_COLUMN]->(c:Entity)           -- columns referenced in SQL
(qr:QueryRecord)-[:RESOLVED_CONCEPT {
  concept_text: String,
  resolution_method: String    -- "glossary_exact" | "glossary_fuzzy" | "embedding" | "learned"
}]->(term:Entity)                                     -- glossary terms / business concepts resolved
(qr:QueryRecord)-[:USED_JOIN {
  confidence: Float,
  source: String
}]->(jp:Entity)                                       -- join relationships traversed
(qr:QueryRecord)-[:IN_SESSION]->(s:Session)           -- session grouping
(qr:QueryRecord)-[:CORRECTED_BY]->(qr2:QueryRecord)  -- if user corrected, links to correction
```

**Key design decisions:**

- `USED_TABLE` vs `OFFERED_TABLE`: The set difference (`OFFERED_TABLE` minus `USED_TABLE`) gives implicit rejections without needing the LLM to report them.
- `RESOLVED_CONCEPT` links a concept string to the entity it resolved to. Over time, querying these edges by role gives you the RESOLVES_TO data.
- `CORRECTED_BY` creates a chain: original query → correction. The correction's `USED_TABLE` edges represent what the user *actually* wanted.

### 3.2 RESOLVES_TO (replacing PREFERRED_OVER)

A new edge type from a concept term to an entity, scoped by role:

```
(concept:BusinessTerm)-[:RESOLVES_TO {
  role:               String,       -- "sales" | "marketing" | "finance" | "engineering" | "data" | "executive" | "global"
  confidence:         Float,        -- Bayesian-updated, 0.0-1.0
  resolution_count:   Int,          -- total times this resolution was made
  success_count:      Int,          -- times outcome was "accepted"
  correction_count:   Int,          -- times user corrected away from this
  distinct_users:     Int,          -- distinct users who triggered this
  last_resolved:      DateTime,
  created_at:         DateTime,
  source:             String,       -- "query_record" | "disambiguation" | "migration"
}]->(entity:Entity)
```

**Scoping decision:** Role-only scoping (no `context_concepts`). Role alone provides ~80% of disambiguation signal. Context-scoped resolution (e.g., "revenue" resolving differently when paired with "customer" vs "transaction") can be added as a follow-up if role-only proves insufficient — the QueryRecord data will be available to analyze whether context scoping would help.

**How RESOLVES_TO is populated:**

1. **From QueryRecords:** After each pipeline run (or reconstruction), for each `RESOLVED_CONCEPT` edge on the `QueryRecord`, if the outcome is "accepted", increment `resolution_count` and `success_count` on the matching `RESOLVES_TO` edge (or create it). If "corrected", increment `correction_count`.

2. **From disambiguations:** When a user explicitly picks an entity from alternatives, create/update `RESOLVES_TO` for the chosen entity (boost) and for the rejected entities (no boost, but they exist as lower-confidence alternatives).

3. **Migration from PREFERRED_OVER:** Existing `PREFERRED_OVER` edges can be converted: the "chosen" side becomes a `RESOLVES_TO` with inherited confidence; the "rejected" side becomes a lower-confidence `RESOLVES_TO`. The migration is lossy because the original PREFERRED_OVER has no term or role, so migrated edges get `role: "global"` and `concept_text` inferred from event context where available.

**How RESOLVES_TO is consumed:**

During context assembly Step 2 (glossary matching), after the standard graph traversal finds candidate entities for a concept:

```
MATCH (bt:BusinessTerm)-[r:RESOLVES_TO]->(e:Entity)
WHERE bt.name = $concept_text
  AND (r.role = $user_role OR r.role = 'global')
  AND r.confidence > 0.3
RETURN e, r.confidence, r.resolution_count, r.success_count
ORDER BY
  CASE WHEN r.role = $user_role THEN 0 ELSE 1 END,
  r.confidence DESC
```

Role-specific resolutions take priority over global. Within a role, confidence (which incorporates success rate and volume) determines ranking.

**Role attribution:** Use whatever role is set in the request. If no role is specified, fall back to `"global"`. No inference, no guessing, no per-user role history. This keeps the system simple and explicit.

**Confidence update formula:**

```
On "accepted" outcome:
  success_count += 1
  resolution_count += 1
  confidence = (prior_confidence * prior_weight + 1.0 * evidence_weight) / (prior_weight + evidence_weight)

On "corrected" outcome (user corrected away from this resolution):
  correction_count += 1
  resolution_count += 1
  confidence = (prior_confidence * prior_weight + 0.0 * evidence_weight) / (prior_weight + evidence_weight)

Where:
  prior_weight = max(5, resolution_count)
  evidence_weight = sqrt(distinct_users)  -- more users = stronger signal
```

This is the same Bayesian formula already in `ConfidenceAdjuster._compute_adjustment()`, reused for consistency.

**Why not a ConceptResolution intermediate node?**

An earlier design considered a `:ConceptResolution` node that groups all alternatives. This was rejected because:
- It adds a node for every concept×role×context combination — graph inflation
- The query pattern `MATCH (bt)-[:RESOLVES_TO]->(e) ORDER BY r.confidence DESC` is simpler and faster than traversing through an intermediate node
- Neo4j edge properties are sufficient for the per-role, per-context scoping we need

### 3.3 BusinessTerm Nodes

The graph currently has `:Entity` nodes with `type: "glossary_term"`. These are formal glossary entries. But users use informal terms that don't match glossary entries exactly — "revenue" might not exist as a glossary term but resolves to `GlossaryTerm:Total Revenue` or to `Table:revenue_summary` depending on context.

`BusinessTerm` is a lightweight **internal** node for user-facing concept strings. These are **not visible in the graph explorer or standard graph queries** — they are raw signals stored for a future graph curation and learning process.

```
(:BusinessTerm {
  name:             String,       -- normalized (lowercase, trimmed)
  canonical_form:   String,       -- display form
  first_seen:       DateTime,
  last_seen:        DateTime,
  total_usage:      Int,
  roles_used:       [String],     -- which roles have used this term
  status:           String,       -- "internal" (default) | "curated"
})
```

**Visibility rules:**

- `status: "internal"` (default) — created automatically from user queries. Not returned by graph explorer, search, or entity listing APIs. Only visible to the learning subsystem and RESOLVES_TO queries.
- `status: "curated"` — promoted by a future curation process (manual review or automated quality gate). At that point they become visible graph entities.
- Standard graph API queries should filter with `WHERE NOT n:BusinessTerm OR n.status = 'curated'` to exclude internal terms.

BusinessTerm nodes are created eagerly: when a concept extracted from a user question doesn't match an existing BusinessTerm, one is created immediately. This captures the full vocabulary of user-facing terms as raw signal. RESOLVES_TO edges are also created immediately (they're the learning mechanism), but the BusinessTerm nodes themselves remain hidden until curated.

They are linked to glossary terms via:

```
(bt:BusinessTerm)-[:ALIAS_OF {confidence: Float}]->(gt:Entity {type: "glossary_term"})
```

This separates the user-facing vocabulary from the curated glossary. The glossary is authoritative; BusinessTerms are observed usage patterns that feed into a future curation pipeline.

### 3.4 SQL→Intent Reconstruction Pipeline

Three layers that combine to reconstruct intent from SQL:

**Layer A — Structural Parse:**

```
Input:  SQL string
Output: StructuredQuery {
  tables:       [{name, alias, schema, fqn}],
  columns:      [{name, table_alias, in_select, in_where, in_group_by, in_order_by, in_join}],
  aggregations: [{function, column, alias}],      -- SUM(revenue) AS total_rev
  filters:      [{column, operator, value, is_temporal}],  -- WHERE region = 'US'
  joins:        [{left_table, right_table, left_col, right_col, join_type}],
  order_by:     [{column, direction}],
  limit:        Int?,
  has_subquery: Bool,
  cte_names:    [String],
}
```

Implementation: `sqlglot` library (already a Python package, supports BigQuery dialect). Parse → walk AST → extract structured components.

The structural parse is deterministic and fast. It handles 80%+ of typical analytics queries.

**Layer D — Graph Enrichment:**

```
Input:  StructuredQuery
Output: EnrichedQuery {
  ...StructuredQuery,
  resolved_tables:    [{canonical_id, entity_type, tags, domain}],
  resolved_columns:   [{canonical_id, business_terms, role}],
  glossary_terms:     [{term_id, term_name, definition}],
  metrics:            [{metric_id, name, expression}],
  intent_type:        IntentType,            -- inferred from aggregations + structure
  domain:             String,                -- inferred from table tags/domains
  reconstructed_nl:   String?,               -- template-based NL if patterns match
  enrichment_confidence: Float,              -- how well the SQL maps to graph entities
}
```

Implementation: For each table/column in `StructuredQuery`, query Neo4j for canonical_id matches. Traverse from resolved entities to find glossary terms, metrics, and business concepts. Infer intent type from structural signals:

| Structural Signal | Intent Type |
|---|---|
| SUM/COUNT/AVG + GROUP BY | aggregate |
| WHERE with value filter | filter |
| ORDER BY + LIMIT | rank |
| date/time column in GROUP BY | trend |
| Two GROUP BY dimensions + aggregation | compare |
| No aggregation, no GROUP BY | lookup |
| Self-join or LAG/LEAD | compare (temporal) |

For common patterns, generate a template-based NL reconstruction:
- `SUM(revenue) GROUP BY region ORDER BY DESC LIMIT 10` → "Top 10 regions by total revenue"
- `COUNT(*) WHERE date >= X GROUP BY month` → "Monthly count since [date]"
- `AVG(score) GROUP BY category` → "Average score by category"

**Layer B — LLM Fallback:**

When `enrichment_confidence < 0.6` (too many unmapped entities, complex subqueries, or ambiguous intent), call the LLM:

```
Input:  SQL + EnrichedQuery (partial)
Prompt: "Given this SQL and these resolved business terms, what business
         question was the user asking? Return a concise natural language
         question (one sentence)."
Output: reconstructed_nl: String, confidence: Float
```

Use the existing `LLMAnalyzer` infrastructure (supports Vertex AI, OpenAI, Anthropic). The LLM call is optional and should be rate-limited for batch processing of audit logs.

**Decision flow:**

```
SQL → [A] structural parse
        → [D] graph enrichment
            → enrichment_confidence >= 0.6?
                YES → use template-based NL reconstruction
                NO  → [B] LLM reconstruction
                        → combine with graph enrichment
        → create QueryRecord
```

---

## 4. Architecture Changes

### 4.1 New Module: `knowledge_extraction/learning/query_records.py`

**QueryRecordManager** — creates, updates, and queries `QueryRecord` nodes.

Core methods:
- `create_from_pipeline(question, sql, context_package, user, session)` → creates QueryRecord with USED_TABLE, OFFERED_TABLE, RESOLVED_CONCEPT edges
- `create_from_reconstruction(sql, structured_query, enriched_query)` → creates QueryRecord from SQL→Intent pipeline
- `record_outcome(query_id, outcome, corrected_sql?)` → updates outcome, optionally creates correction QueryRecord
- `get_records_for_session(session_id)` → retrieves session's query chain
- `get_records_by_concept(concept_text, role?)` → finds historical resolutions

### 4.2 New Module: `knowledge_extraction/learning/sql_intent.py`

**SQLIntentReconstructor** — the three-layer reconstruction pipeline.

Core methods:
- `parse_sql(sql)` → `StructuredQuery` (Layer A)
- `enrich_from_graph(structured_query)` → `EnrichedQuery` (Layer D)
- `reconstruct_intent(sql)` → full pipeline, returns `QueryRecord`-ready data
- `batch_reconstruct(sql_list)` → batch processing for audit logs

### 4.3 New Module: `knowledge_extraction/learning/resolution_learner.py`

**ResolutionLearner** — manages RESOLVES_TO edges.

Core methods:
- `update_from_query_record(query_record)` → creates/updates RESOLVES_TO edges based on a completed QueryRecord
- `get_resolutions(concept_text, role, limit)` → ranked entity resolutions for a concept+role
- `migrate_preferred_over()` → one-time migration from PREFERRED_OVER to RESOLVES_TO

### 4.4 Changes to Existing Modules

**`knowledge_extraction/context/generator.py` (ContextGenerator.generate):**

After Step 2 (glossary matching), add Step 2.5: consult RESOLVES_TO edges for learned resolutions. Boost or inject candidates based on historical success for the user's role.

This is a **read-only integration** — the generator consults RESOLVES_TO but does not write to it. Writing happens post-pipeline when the QueryRecord is created and its outcome is recorded.

**`nl2sql_service/api/routers/pipeline.py` (run_pipeline):**

After SQL generation, add:
1. Diff `context_package.recommended_tables` (offered) against tables extracted from generated SQL (used) → these are the implicit rejections
2. Create `QueryRecord` via the Graph API with USED_TABLE and OFFERED_TABLE edges
3. Pass `request_id` and `query_id` in the response so feedback can reference both

**`nl2sql_service/api/routers/feedback.py` (submit_feedback):**

When feedback arrives with `request_id`:
1. Look up the `QueryRecord` by `request_id`
2. Update its `outcome` field
3. If `corrected_sql` is provided, run SQL→Intent reconstruction on the correction and create a linked correction `QueryRecord`
4. Trigger `ResolutionLearner.update_from_query_record()` for both the original and correction

**`nl2sql_service/api/reasoning_emitter.py`:**

Add optional structured reasoning request to the SQL generation prompt. Append to the generate prompt:

```
After generating the SQL, also provide a brief JSON object listing:
- "tables_used": tables you included and why
- "tables_skipped": tables from the context you chose not to use and why
- "ambiguous_terms": any business terms you found ambiguous
```

Parse this from the LLM response (best-effort, graceful degradation if the LLM doesn't comply). Feed `tables_skipped` as explicit rejection signals into the QueryRecord.

---

## 5. Data Flow

### 5.1 Pipeline Run (Happy Path)

```
User asks: "Top 10 customers by revenue this quarter"
  │
  ├─ [Context Assembly]
  │    Step 1: Extract concepts: ["customer", "revenue", "quarter", "top"]
  │    Step 2: Glossary match: customer→GlossaryTerm:Customer, revenue→GlossaryTerm:Revenue
  │    Step 2.5 (NEW): Check RESOLVES_TO for role=sales:
  │         "customer" → Entity:dim_customers (confidence 0.91, 14 resolutions, 12 successes)
  │         "revenue"  → Entity:fct_revenue (confidence 0.88, 11 resolutions, 9 successes)
  │         → boost these tables in recommended list
  │    Steps 3-7: traverse, discover, package
  │    Output: ContextPackage with 8 recommended_tables
  │
  ├─ [SQL Generation]
  │    LLM receives 8 tables, generates SQL using 3 of them
  │    Optional: LLM reports tables_skipped with reasons
  │
  ├─ [QueryRecord Creation] (NEW)
  │    Create (:QueryRecord) with:
  │      nl_question: "Top 10 customers by revenue this quarter"
  │      sql: "SELECT ... FROM dim_customers JOIN fct_revenue ..."
  │      intent_type: "rank"
  │    Create edges:
  │      -[:OFFERED_TABLE]-> all 8 recommended tables
  │      -[:USED_TABLE]-> the 3 tables in SQL (parsed via sqlglot)
  │      -[:RESOLVED_CONCEPT {concept_text: "customer"}]-> GlossaryTerm:Customer
  │      -[:RESOLVED_CONCEPT {concept_text: "revenue"}]-> GlossaryTerm:Revenue
  │      -[:USED_COLUMN]-> columns referenced in SQL
  │
  ├─ [Response to user]
  │    PipelineResponse includes query_id and request_id
  │
  └─ [User provides feedback: score=1 (thumbs up)]
       Update QueryRecord: outcome = "accepted"
       ResolutionLearner:
         For each RESOLVED_CONCEPT on this QueryRecord:
           Update RESOLVES_TO edge: resolution_count++, success_count++, recalc confidence
```

### 5.2 Correction Flow

```
User provides feedback: score=-1, corrected_sql="SELECT ... FROM raw_revenue ..."
  │
  ├─ Update original QueryRecord: outcome = "corrected"
  │
  ├─ Run SQL→Intent on corrected_sql:
  │    [A] Parse: tables=[raw_revenue, dim_customers], agg=SUM, group=region, order=DESC, limit=10
  │    [D] Enrich: raw_revenue → Entity:bigquery:raw.raw_revenue, tagged "Engineering"
  │    Template NL: "Top 10 regions by total raw revenue"
  │
  ├─ Create correction QueryRecord:
  │    nl_question: "Top 10 regions by total raw revenue" (reconstructed)
  │    sql: corrected SQL
  │    -[:CORRECTED_BY]-> original QueryRecord (reverse direction)
  │    -[:USED_TABLE]-> raw_revenue, dim_customers
  │
  └─ ResolutionLearner:
       Original QueryRecord (corrected):
         "revenue" → fct_revenue: resolution_count++, correction_count++, confidence DOWN
       Correction QueryRecord (accepted implicitly):
         "revenue" → raw_revenue: resolution_count++, success_count++, confidence UP
         (for this user's role)
```

### 5.3 Audit Log Reconstruction

```
Daily batch job processes BigQuery INFORMATION_SCHEMA.JOBS:
  │
  For each SQL statement:
  │
  ├─ [A] Structural parse: extract tables, columns, aggregations
  ├─ [D] Graph enrichment: map to canonical_ids, find glossary terms
  ├─ Confidence check:
  │    >= 0.6: use template NL reconstruction
  │    <  0.6: queue for LLM reconstruction (batch)
  │
  ├─ Create QueryRecord:
  │    nl_question: reconstructed NL
  │    nl_source: "llm_reconstructed" or "template"
  │    sql_source: "audit_log"
  │    user_id: from BigQuery job metadata
  │    user_role: from request role or "global" if unknown
  │
  └─ ResolutionLearner: update RESOLVES_TO edges
       (outcome defaults to "accepted" for audit log queries since there's no user to correct them;
        evidence_weight is lower: 0.5x vs 1.0x for user-confirmed pipeline queries)
```

---

## 6. API Changes

### 6.1 New Endpoint: `POST /api/v1/learning/query-records`

Create a QueryRecord from pipeline data. Called by the NL2SQL service after SQL generation.

```json
// Request
{
  "nl_question": "Top 10 customers by revenue this quarter",
  "sql": "SELECT ... FROM dim_customers JOIN fct_revenue ...",
  "sql_source": "pipeline",
  "request_id": "pipeline_abc123",
  "user_id": "alice@example.com",
  "user_role": "sales",
  "session_id": "sess_123",
  "confidence": 0.87,
  "offered_tables": ["bigquery:project.analytics.dim_customers", "bigquery:project.analytics.fct_revenue", ...],
  "concepts": [{"text": "customer", "resolved_to": "glossary:customer"}, ...],
  "processing_time_ms": 450
}

// Response
{
  "query_record_id": "qr_def456",
  "tables_used": ["bigquery:project.analytics.dim_customers", "bigquery:project.analytics.fct_revenue"],
  "tables_offered_not_used": ["bigquery:project.analytics.dim_products", ...],
  "concepts_resolved": 3,
  "created_at": "2026-02-12T10:30:00Z"
}
```

### 6.2 New Endpoint: `PATCH /api/v1/learning/query-records/{query_record_id}/outcome`

Update a QueryRecord's outcome when feedback arrives.

```json
// Request
{
  "outcome": "corrected",
  "corrected_sql": "SELECT ... FROM raw_revenue ...",
  "score": -1
}

// Response
{
  "query_record_id": "qr_def456",
  "outcome": "corrected",
  "correction_record_id": "qr_ghi789",
  "resolutions_updated": 3
}
```

### 6.3 New Endpoint: `POST /api/v1/learning/reconstruct`

Reconstruct intent from SQL.

```json
// Request
{
  "sql": "SELECT SUM(revenue) FROM analytics.sales GROUP BY region",
  "user_id": "alice@example.com",        // optional
  "user_role": "sales",                   // optional
  "persist": true                         // create QueryRecord in graph
}

// Response
{
  "reconstructed_question": "Total revenue by region",
  "confidence": 0.82,
  "reconstruction_method": "template",    // "template" | "llm"
  "intent_type": "aggregate",
  "resolved_entities": {
    "tables": [
      {"sql_name": "analytics.sales", "canonical_id": "bigquery:project.analytics.sales", "entity_type": "table"}
    ],
    "columns": [
      {"sql_name": "revenue", "canonical_id": "bigquery:project.analytics.sales.revenue", "glossary_terms": ["Total Revenue"]}
    ],
    "concepts": ["revenue", "region"],
    "glossary_matches": [
      {"concept": "revenue", "term_id": "glossary:total_revenue", "term_name": "Total Revenue", "confidence": 0.9}
    ]
  },
  "structural_parse": {
    "tables": [{"name": "sales", "schema": "analytics"}],
    "aggregations": [{"function": "SUM", "column": "revenue"}],
    "group_by": ["region"],
    "filters": [],
    "intent_signals": ["aggregate", "group"]
  },
  "query_record_id": "qr_abc123"          // if persist=true
}
```

### 6.4 New Endpoint: `GET /api/v1/learning/resolutions`

Query learned concept resolutions.

```json
// GET /api/v1/learning/resolutions?concept=revenue&role=sales&limit=5

// Response
{
  "concept": "revenue",
  "role": "sales",
  "resolutions": [
    {
      "entity_id": "bigquery:project.analytics.revenue_summary",
      "entity_name": "revenue_summary",
      "entity_type": "table",
      "confidence": 0.92,
      "resolution_count": 14,
      "success_count": 12,
      "correction_count": 1,
      "distinct_users": 5,
      "last_resolved": "2026-02-11T14:30:00Z"
    },
    {
      "entity_id": "bigquery:project.raw.raw_revenue",
      "entity_name": "raw_revenue",
      "entity_type": "table",
      "confidence": 0.41,
      "resolution_count": 3,
      "success_count": 1,
      "correction_count": 2,
      "distinct_users": 2,
      "last_resolved": "2026-02-10T09:15:00Z"
    }
  ],
  "total": 2
}
```

### 6.5 Modified Endpoint: `POST /api/v1/pipeline` (NL2SQL)

No response changes. QueryRecord creation happens asynchronously in a background task after the response is sent. The `request_id` (already present in the response) serves as the lookup key to find the QueryRecord later during feedback.

**Background task added:** After generating SQL, the pipeline fires a background HTTP call to `POST /api/v1/learning/query-records` with the question, SQL, offered tables, concepts, and user context. This adds no latency to the pipeline response.

### 6.6 Modified Endpoint: `POST /api/v1/feedback` (NL2SQL)

Now resolves `request_id` → `QueryRecord` (via Graph API lookup) and triggers learning:

```json
// Request (unchanged)
{
  "request_id": "pipeline_abc123",
  "score": -1,
  "corrected_sql": "SELECT ..."
}

// Response (enhanced)
{
  "feedback_id": "fb_xyz",
  "request_id": "pipeline_abc123",
  "received_at": "...",
  "impact": "Correction recorded. Resolution confidence for 'revenue'→raw_revenue boosted for role=engineering.",
  "resolutions_updated": 3                // NEW: how many RESOLVES_TO edges were updated
}
```

---

## 7. What This Enables (and What It Replaces)

### Replaced Components

| Current | Replacement | Why |
|---|---|---|
| `PREFERRED_OVER` edges | `RESOLVES_TO` edges | Ranked, role-scoped, context-aware vs pairwise, role-blind |
| In-memory `_user_term_preferences` in `FeedbackProcessor` | `RESOLVES_TO` edges in Neo4j | Durable, survives restarts, queryable |
| `DisambiguationFeedback` nodes | `QueryRecord` with `RESOLVED_CONCEPT` edges | Richer context, linked to full interaction |
| `QueryCorrectionFeedback` nodes | `QueryRecord` chains via `CORRECTED_BY` | Preserves original + correction as first-class records |
| Implicit feedback loss at `POST /feedback` | `QueryRecord` lookup by `request_id` | Feedback is connected to its full context |

### Components That Stay

| Component | Status | Notes |
|---|---|---|
| `ConfidenceAdjuster` | Kept, reused | Same Bayesian formula, applied to RESOLVES_TO confidence |
| `PatternDetector` | Kept | FOLLOWED_BY and IMPLICIT_FILTER still useful, now fed by QueryRecords |
| `SessionAnalyzer` | Kept | TOPICALLY_RELATED detection works on QueryRecords too |
| `LLMAnalyzer` | Kept, extended | Gets a new mode for SQL→Intent reconstruction |
| `RoleScorer` | Kept, enhanced | Consults RESOLVES_TO for user preference signal (replaces PREFERS lookup) |
| `FeedbackProcessor.record_api_feedback` | Kept | Still creates Feedback nodes for backward compat; QueryRecord is the new primary |
| `ReasoningEvent` infrastructure | Kept | Coexists — events are pipeline telemetry, QueryRecords are learning units |

### New Capabilities Unlocked

1. **"What do Sales users mean by revenue?"** — query RESOLVES_TO edges filtered by role=sales, get a ranked list of entities with confidence scores.

2. **"What was this SQL trying to answer?"** — run SQL→Intent reconstruction, get a natural language question + concept mappings.

3. **"Which tables does context assembly recommend but users never use?"** — aggregate OFFERED_TABLE minus USED_TABLE across QueryRecords.

4. **"How often do users correct this resolution?"** — `correction_count / resolution_count` on RESOLVES_TO edges.

5. **"What concepts does this user care about?"** — aggregate RESOLVED_CONCEPT edges from their QueryRecords.

6. **"Show me the learning trajectory for a concept"** — time-series of RESOLVES_TO confidence for a concept×role pair.

---

## 8. Success Metrics

### Leading Indicators (measurable during development)

| Metric | Target | How to Measure |
|---|---|---|
| QueryRecord creation rate | 100% of pipeline runs | Count QueryRecords with `sql_source = "pipeline"` vs pipeline request count |
| RESOLVES_TO edge coverage | >= 80% of concepts used in pipeline queries have RESOLVES_TO edges within 30 days of launch | `MATCH (bt:BusinessTerm)-[:RESOLVES_TO]->() RETURN count(DISTINCT bt)` vs total BusinessTerms |
| SQL→Intent reconstruction accuracy | >= 0.7 enrichment_confidence on audit log SQL | Average `reconstruction_confidence` on QueryRecords with `sql_source = "audit_log"` |
| Implicit rejection capture rate | >= 90% of pipeline runs have at least one OFFERED_TABLE without matching USED_TABLE | `MATCH (qr:QueryRecord)-[:OFFERED_TABLE]->(t) WHERE NOT (qr)-[:USED_TABLE]->(t) RETURN count(DISTINCT qr)` |

### Lagging Indicators (measurable after integration with context assembly)

| Metric | Target | How to Measure |
|---|---|---|
| Context assembly hit rate | Improvement in tables_used / tables_offered ratio | Compare before/after RESOLVES_TO integration |
| Correction rate | Decrease in feedback with `score = -1` | Track over time |
| Disambiguation frequency | Decrease in CLARIFICATION_NEEDED responses | Compare before/after |
| Role-specific accuracy | Per-role improvement in accepted outcomes | Segment QueryRecord outcomes by role |

---

## 9. Implementation Sequence

### Phase 24.1: QueryRecord Foundation

- Define QueryRecord node schema and relationship types
- Implement `QueryRecordManager` with `create_from_pipeline` and `record_outcome`
- Wire into NL2SQL pipeline (create QueryRecord after SQL generation)
- Wire into NL2SQL feedback (update QueryRecord outcome)
- Add `query_record_id` to pipeline response
- Tests: unit tests for QueryRecordManager, integration test for pipeline→QueryRecord→feedback flow

### Phase 24.2: SQL→Intent Reconstruction

- Implement structural SQL parser (Layer A) using `sqlglot`
- Implement graph enrichment (Layer D) — entity lookup, glossary term traversal, intent inference
- Implement template-based NL reconstruction for common patterns
- Implement LLM fallback (Layer B) for complex queries
- Add `POST /api/v1/learning/reconstruct` endpoint
- Implement `create_from_reconstruction` on QueryRecordManager
- Tests: parser tests with BigQuery SQL samples, enrichment tests against graph fixtures

### Phase 24.3: RESOLVES_TO & Resolution Learning

- Define RESOLVES_TO edge schema
- Define BusinessTerm node schema
- Implement `ResolutionLearner` with confidence updates
- Wire `ResolutionLearner` to QueryRecord outcomes (both pipeline and reconstruction)
- Migrate existing PREFERRED_OVER edges (one-time script)
- Add `GET /api/v1/learning/resolutions` endpoint
- Tests: resolution learning tests, migration tests, confidence update math tests

### Phase 24.4: SQL Writer Instrumentation

- Add implicit rejection detection (diff offered vs used tables)
- Add optional LLM reasoning request to SQL generation prompt
- Parse LLM reasoning response (tables_skipped, ambiguous_terms)
- Feed both signals into QueryRecord as explicit data
- Tests: diff logic tests, LLM response parsing tests

### Phase 24.5: Context Assembly Integration

- Add Step 2.5 to ContextGenerator: consult RESOLVES_TO for learned resolutions
- Update RoleScorer to use RESOLVES_TO as a preference signal
- Add RESOLVES_TO confidence to context package metadata (for transparency)
- Tests: end-to-end test showing RESOLVES_TO boosting correct tables for a role

### Phase 24.6: Audit Log Batch Processing

- Build batch reconstruction pipeline for BigQuery INFORMATION_SCHEMA.JOBS
- Rate-limited LLM calls for low-confidence reconstructions
- Add to `scripts/daily_intelligence.sh`
- Tests: batch processing tests with sample audit log data

---

## 10. Risks and Mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| `sqlglot` can't parse all BigQuery SQL | Some audit log queries fail reconstruction | Graceful degradation: log unparseable SQL, skip, report coverage rate. BigQuery dialect is well-supported in sqlglot. |
| LLM reconstruction is expensive for batch processing | High API costs for audit log backfill | Rate limiting (100 queries/hour), only invoke LLM when structural+graph confidence < 0.6, use cheapest model (Gemini Flash). |
| RESOLVES_TO edges grow unbounded | Graph bloat | Cap at 20 resolutions per concept×role pair. Prune edges with `resolution_count < 2` and `last_resolved` > 90 days via periodic maintenance. QueryRecords are retained indefinitely but RESOLVES_TO edges can be pruned safely since they're aggregated from QueryRecords and can be recomputed. |
| Cold start: no RESOLVES_TO data initially | No improvement until enough queries flow | Seed from existing PREFERRED_OVER edges (migration). Run batch reconstruction on available audit logs. The system degrades gracefully to current behavior when no RESOLVES_TO data exists. |
| QueryRecord volume over time | Neo4j storage growth | QueryRecords are small (properties + edges). At 1,000 queries/day, ~365K records/year — well within Neo4j capacity. Monitor and add indexing on `timestamp`, `request_id`, `user_role` as needed. |
| LLM doesn't comply with reasoning reporting | `tables_skipped` empty | This is optional instrumentation. The diff-based implicit rejection (offered minus used) works without LLM cooperation and captures 90%+ of the signal. |
| Breaking change to PREFERRED_OVER consumers | Existing code references PREFERRED_OVER | Migration script converts PREFERRED_OVER→RESOLVES_TO. Keep PREFERRED_OVER edges read-only for 1 release cycle, then drop. No external API exposes PREFERRED_OVER today. |

---

## 11. Dependencies

- **sqlglot** Python package — BSD-licensed, well-maintained, supports BigQuery dialect. Install via `pip install sqlglot`.
- **Neo4j 5+** — already running, no version change needed
- **LLM API access** — already configured via `LLM_PROVIDER` / `LLM_API_KEY` environment variables for `LLMAnalyzer`
- **BigQuery INFORMATION_SCHEMA access** — for audit log reconstruction (Phase 24.6), requires appropriate IAM permissions on the BigQuery project

---

## 12. Design Decisions (Resolved)

1. **BusinessTerm visibility:** BusinessTerm nodes are auto-created eagerly from every user query but marked `status: "internal"`. They are **not visible** in graph explorer, search, or entity listing APIs. They serve as raw signals for a future graph curation and learning process. A future curation pipeline can promote terms to `status: "curated"` to make them visible. RESOLVES_TO edges are created immediately regardless of BusinessTerm visibility.

2. **RESOLVES_TO scoping:** Role-only. No `context_concepts` property. Role alone provides ~80% of disambiguation signal. The QueryRecord data is retained indefinitely, so context-scoped resolution can be analyzed and added later if needed.

3. **Multi-role users:** Use the role specified in the request. If none, fall back to `"global"`. No inference, no per-user role history. Simple and explicit.

4. **QueryRecord retention:** Keep all QueryRecords indefinitely. They are the atomic learning signal and their volume is bounded by query throughput (not unbounded like log data). RESOLVES_TO edges aggregate the signal, but the raw records enable future re-analysis and auditing.
