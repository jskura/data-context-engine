# Schema Vocabulary Enrichment — Product Requirements Document

**Status:** Implemented
**Last Updated:** 2026-03-08
**Scope:** Offline LLM-based enrichment of graph entities with searchable aliases, business names, and synthetic questions. Bridges the vocabulary gap between user queries and schema metadata.

### Resolved Design Decisions

| Decision | Resolution |
|----------|-----------|
| LLM model | **Gemini Flash Lite 3.1** (preview) — cheapest, sufficient for alias generation |
| Granularity | **Tables + columns** — combined calls (columns grouped by parent table) |
| Storage | **Node properties** (`search_aliases[]`, `business_questions[]`) — not separate entities |
| Trigger | **Offline batch** via `knowledge-extract enrich --strategy vocabulary` in daily pipeline |
| Incremental | **Yes** — skip entities where `vocabulary_enriched_at` >= `last_updated` |

---

## 1. Problem Statement

### 1.1 The Vocabulary Gap

The context assembly pipeline fails when users describe schema elements using vocabulary that doesn't match table/column names. This is the #1 cause of missing tables in context packages.

**Concrete example** (discovered 2026-03-08):

```
Question: "Do customers with high support volume churn more?"
Expected: fct_tickets, fct_churn, dim_customers
Actual:   dim_customers only
```

The regex concept extractor couldn't extract "support" or "churn" as concepts, and even after fixing that, the graph traversal couldn't bridge "support" → `fct_tickets` because the table is named after "tickets", not "support".

The current fix (CONCEPT_SYNONYMS dict in `extraction.py`) hardcodes ~10 domain mappings. This doesn't scale — every new table or domain concept requires a manual code change.

### 1.2 Root Cause Chain

```
User says "support volume"
    ↓
Concept extraction: "support volume" (METRIC)
    ↓
Graph traversal: WHERE toLower(t.name) CONTAINS 'support'
    ↓
Match: rpt_support_metrics ✓
Miss:  fct_tickets ✗ (name doesn't contain "support")
Miss:  int_ticket__metrics ✗
Miss:  int_csat__scores ✗
```

The gap: `fct_tickets` has a dbt description saying "Zendesk support tickets with resolution metrics" — the word "support" is right there in the description — but the traversal only searches `name`, not `description`. Even if we searched descriptions, we'd still miss paraphrases like "help desk", "customer issues", "service requests".

### 1.3 Why Not Fix at Query Time?

Approaches like LLM-based concept extraction (already implemented as `llm_hybrid` strategy) or embedding similarity (already implemented as `embedding` strategy) help but are insufficient:

| Approach | Latency | Problem |
|----------|---------|---------|
| **Regex** | <5ms | Fixed vocabulary, can't bridge "support" → "tickets" |
| **Embedding similarity** | 50-150ms | Matches semantic neighbors, but Neo4j embeddings are computed from raw names — `fct_tickets` embedding is close to "tickets", not "support" |
| **LLM hybrid** | 300-800ms | Can decompose questions, but grounding check still uses name matching |

The fundamental issue: **the searchable representation of schema elements is too thin**. Raw names and short descriptions don't capture the full vocabulary users might employ. This must be fixed at ingestion time, not query time.

### 1.4 Academic Context

This problem is well-studied in NL2SQL research under the name **schema linking**:

- **CHESS** (Stanford, 2024, SOTA on BIRD): Pre-builds LSH indexes over cell values and metadata for O(log n) retrieval
- **DBCopilot** (EDBT 2025, runner-up): Generates synthetic questions per schema element at ingestion time, then matches user questions against them
- **XiYan-DBDescGen** (2025): LLM-generated descriptions for columns improve SQL accuracy by +0.93% on BIRD benchmark; cost: ~$1-5 for 500 columns
- **TailorSQL** (VLDB 2025): Mines query workloads for co-occurrence patterns and stores as retrievable "query hint documents"

Our approach combines the DBCopilot insight (synthetic questions) with XiYan-DBDescGen (LLM-generated aliases) and stores results as enriched node properties searchable via the existing graph traversal.

---

## 2. Solution: Schema Vocabulary Enrichment

### 2.1 Overview

A new offline enrichment step that uses Gemini Flash Lite to generate searchable metadata for every table and column in the graph. Runs after extraction, before embedding generation. Produces two new properties per entity:

| Property | Type | Example (for `fct_tickets`) |
|----------|------|----------------------------|
| `search_aliases` | `string[]` | `["support tickets", "support cases", "help desk tickets", "customer issues", "zendesk tickets", "support volume", "service requests"]` |
| `business_questions` | `string[]` | `["How many support tickets were opened?", "What is our average resolution time?", "Do high-support customers churn more?", "What is our CSAT score?"]` |

### 2.2 Architecture

```
Extraction (existing plugins)
    ↓
    ↓ entities with: name, description, columns, tags, sample_values
    ↓
┌─────────────────────────────────────┐
│  Schema Vocabulary Enrichment (NEW) │
│                                     │
│  For each table (+ its columns):    │
│    1. Collect context window         │
│    2. LLM call → aliases + questions │
│    3. Write properties to Neo4j      │
│    4. Mark entity as enriched        │
└─────────────────────────────────────┘
    ↓
Embedding Generation (existing, now embeds enriched text)
    ↓ embed: name + description + search_aliases (concatenated)
    ↓
Context Assembly (existing, searches enriched properties)
```

### 2.3 What Changes Downstream

**Embedding generation** (`scripts/daily_intelligence.sh` step 6): The text used to compute `semantic_embedding` changes from `name + description` to `name + description + search_aliases.join(' ')`. This makes the vector index semantically richer — "support" will now be close to `fct_tickets` in embedding space.

**Context traversal** (`traversal.py:_query_tables_by_concepts`): The Cypher query expands to also search `search_aliases`:

```cypher
WHERE toLower(t.name) CONTAINS name
   OR any(alias IN t.search_aliases WHERE toLower(alias) CONTAINS name)
```

**Full-text index** (new): A Neo4j full-text index over `name + description + search_aliases` enables fuzzy matching:

```cypher
CREATE FULLTEXT INDEX entity_vocabulary FOR (n:Entity)
ON EACH [n.name, n.description, n.search_aliases]
```

---

## 3. LLM Prompt Design

### 3.1 Combined Table + Column Call

One LLM call per table, including all its columns. This minimizes API calls while giving the LLM full table context.

**Input context per call:**

```
Table: fct_tickets
Description: "Zendesk support ticket fact table with resolution and satisfaction metrics"
Tags: [zendesk, support, fact]
Columns:
  - ticket_id (STRING): Primary key
  - customer_id (STRING): Foreign key to dim_customers
  - ticket_subject (STRING): Subject line of ticket
  - ticket_priority (STRING): Priority level (low, normal, high, urgent)
  - ticket_status (STRING): Current status
  - ticket_created_at (TIMESTAMP): When ticket was created
  - first_response_hours (FLOAT): Hours to first response
  - resolution_hours (FLOAT): Hours to resolution
  - satisfaction_rating (INTEGER): CSAT rating 1-5
  - met_response_sla (BOOLEAN): Whether response SLA was met
Parent dataset: analytics
Source system: zendesk
```

**Prompt:**

```
You are a data catalog enrichment assistant. Given a database table and its columns, generate searchable metadata.

For THE TABLE, generate:
1. search_aliases: 5-8 alternative names or phrases a business user might use to refer to this table. Include domain synonyms, abbreviations, and natural language descriptions.
2. business_questions: 3-5 natural language questions that this table would help answer.

For EACH COLUMN, generate:
1. search_aliases: 2-4 alternative names a business user might use. Include the business concept the column represents.

Rules:
- Aliases should be lowercase, no underscores
- Include both technical and business terminology
- Include the domain area (e.g., "support", "billing", "product usage")
- Questions should be realistic business questions, not technical queries
- Keep aliases concise (1-4 words each)

Respond in JSON:
{
  "table_aliases": ["..."],
  "table_questions": ["..."],
  "columns": {
    "column_name": ["alias1", "alias2"],
    ...
  }
}
```

### 3.2 Expected Output

```json
{
  "table_aliases": [
    "support tickets",
    "help desk tickets",
    "customer support cases",
    "zendesk tickets",
    "service requests",
    "support volume",
    "ticket metrics"
  ],
  "table_questions": [
    "How many support tickets were opened this month?",
    "What is our average ticket resolution time?",
    "Do customers with high support volume churn more?",
    "Are we meeting our support SLA targets?",
    "What is our customer satisfaction score?"
  ],
  "columns": {
    "ticket_id": ["support ticket id", "case number"],
    "customer_id": ["customer", "requester"],
    "ticket_subject": ["ticket title", "issue description", "subject line"],
    "ticket_priority": ["priority level", "urgency", "severity"],
    "ticket_status": ["status", "ticket state", "resolution status"],
    "ticket_created_at": ["created date", "opened date", "submission date"],
    "first_response_hours": ["first response time", "initial reply time", "frt"],
    "resolution_hours": ["resolution time", "time to resolve", "handle time"],
    "satisfaction_rating": ["csat score", "satisfaction score", "customer rating"],
    "met_response_sla": ["sla compliance", "response sla met", "within sla"]
  }
}
```

### 3.3 Model Selection

**Gemini Flash Lite 3.1** (preview):
- Cheapest available option — this is a classification/generation task, not reasoning
- JSON mode output for structured responses
- Input: ~200-500 tokens per table (context window). Output: ~100-300 tokens
- Estimated cost: < $0.50 for full graph (120 tables × ~300 output tokens)

Fallback: Gemini 2.5 Flash if Lite quality is insufficient on initial testing.

---

## 4. Implementation Design

### 4.1 New Module

```
knowledge_extraction/
  enrichment/
    __init__.py
    vocabulary_enricher.py    # Main enrichment logic
    prompts.py                # LLM prompt templates
```

### 4.2 Core Class

```python
class VocabularyEnricher:
    """
    Generates searchable aliases and business questions for graph entities
    using LLM-based metadata expansion.
    """

    def __init__(
        self,
        storage: Neo4jAdapter,
        llm_client: BaseLLMClient,
        model: LLMModel = LLMModel.GEMINI_FLASH_LITE,
        batch_size: int = 5,           # tables per batch (for rate limiting)
        skip_if_fresh: bool = True,    # skip if vocabulary_enriched_at >= last_updated
    ): ...

    async def enrich_all(self, dry_run: bool = False) -> EnrichmentResult:
        """Enrich all tables and columns in the graph."""

    async def enrich_table(self, table_id: str) -> TableVocabulary:
        """Enrich a single table and its columns."""

    def _build_context(self, table: dict, columns: list[dict]) -> str:
        """Build LLM input context from table + column metadata."""

    def _parse_response(self, response: str) -> TableVocabulary:
        """Parse LLM JSON response into structured vocabulary."""

    async def _write_to_graph(self, table_id: str, vocab: TableVocabulary) -> None:
        """Write search_aliases and business_questions to Neo4j node properties."""
```

### 4.3 Data Model

```python
@dataclass
class TableVocabulary:
    """Generated vocabulary for a table and its columns."""
    table_id: str
    table_aliases: list[str]           # 5-8 aliases
    table_questions: list[str]         # 3-5 business questions
    column_aliases: dict[str, list[str]]  # column_name → [aliases]
    model_used: str                    # which LLM model generated this
    generated_at: str                  # ISO timestamp

@dataclass
class EnrichmentResult:
    """Result of a vocabulary enrichment run."""
    tables_enriched: int
    tables_skipped: int                # already fresh
    columns_enriched: int
    total_aliases_generated: int
    total_questions_generated: int
    llm_calls: int
    total_cost_usd: float
    duration_seconds: float
    errors: list[str]
```

### 4.4 Neo4j Properties Written

For each **table** entity:
```cypher
SET t.search_aliases = $aliases,           // string[]
    t.business_questions = $questions,     // string[]
    t.vocabulary_enriched_at = datetime(), // timestamp for incremental
    t.vocabulary_model = $model            // model used
```

For each **column** entity:
```cypher
SET c.search_aliases = $aliases,
    c.vocabulary_enriched_at = datetime(),
    c.vocabulary_model = $model
```

### 4.5 Full-Text Index

Created once, automatically covers new properties:

```cypher
CREATE FULLTEXT INDEX entity_vocabulary IF NOT EXISTS
FOR (n:Entity)
ON EACH [n.name, n.description, n.search_aliases]
OPTIONS { indexConfig: {
  `fulltext.analyzer`: 'standard-no-stop-words',
  `fulltext.eventually_consistent`: true
}}
```

Query at traversal time:

```cypher
CALL db.index.fulltext.queryNodes('entity_vocabulary', $search_term)
YIELD node, score
WHERE node.type IN ['table', 'view', 'column']
RETURN node, score
ORDER BY score DESC
LIMIT 20
```

### 4.6 Traversal Integration

New parallel discovery channel in `_map_physical_columns()`:

```python
# Strategy D: Full-text vocabulary search
if self._config.enable_vocabulary_search and concept_names:
    seen_ids = {t.canonical_id for t in tables}
    vocab_tables = await self._query_tables_by_vocabulary(concept_names)
    for t in vocab_tables:
        if t.canonical_id not in seen_ids:
            t.relevance_reason = f"Vocabulary match: '{t.matched_alias}'"
            tables.append(t)
            seen_ids.add(t.canonical_id)
```

### 4.7 CLI Integration

```bash
# Run vocabulary enrichment
knowledge-extract enrich --strategy vocabulary

# Run all enrichment (tags + vocabulary)
knowledge-extract enrich --strategy all

# Dry run — show what would be enriched without LLM calls
knowledge-extract enrich --strategy vocabulary --dry-run

# Force re-enrichment of all entities (ignore freshness check)
knowledge-extract enrich --strategy vocabulary --force
```

### 4.8 Daily Pipeline Integration

In `scripts/daily_intelligence.sh`, after tag enrichment (step 5), before embeddings (step 6):

```bash
# Step 5b: Schema vocabulary enrichment
echo "Step 5b: Vocabulary enrichment..."
knowledge-extract enrich --strategy vocabulary
```

---

## 5. Incremental Processing

### 5.1 Freshness Check

Each entity gets a `vocabulary_enriched_at` timestamp. On subsequent runs:

```python
# Skip if vocabulary is already fresh
if entity.vocabulary_enriched_at and entity.vocabulary_enriched_at >= entity.last_updated:
    skip_count += 1
    continue
```

### 5.2 When Re-enrichment Triggers

- New entity extracted (no `vocabulary_enriched_at`)
- Entity metadata updated (`last_updated` > `vocabulary_enriched_at`)
- Description or tags changed
- `--force` flag on CLI
- Model version change (e.g., upgrading from Lite to Flash)

### 5.3 Expected Run Profiles

| Scenario | Tables | Columns | LLM Calls | Cost | Time |
|----------|--------|---------|-----------|------|------|
| **First run** (full graph) | 120 | ~1500 | ~120 (1 per table) | ~$0.50 | ~3 min |
| **Incremental** (5 new tables) | 5 | ~60 | ~5 | ~$0.02 | ~15 sec |
| **No changes** | 0 | 0 | 0 | $0 | <1 sec |

---

## 6. Quality & Validation

### 6.1 Alias Quality Checks

Post-generation validation:
- Reject aliases that are identical to the entity name (no value added)
- Reject aliases longer than 5 words (too specific, won't match queries)
- Reject aliases that duplicate existing aliases on other entities (ambiguity)
- Warn on aliases that are single characters or purely numeric

### 6.2 Evaluation: Before/After Comparison

Run the context package eval suite (`knowledge_extraction/eval/context_questions.yaml`) before and after enrichment. Measure:

| Metric | Target |
|--------|--------|
| **Table recall** (expected primary tables found) | +15% improvement |
| **Column recall** (expected required columns found) | +10% improvement |
| **False positive rate** (unacceptable tables included) | No increase |
| **Latency** | No increase (enrichment is offline) |

### 6.3 Manual Spot Checks (POC)

Three test queries to validate manually (from eval suite):

1. `"What is our total MRR?"` — should find `fct_mrr` (baseline, already works)
2. `"Do customers with high support volume churn more?"` — should find `fct_tickets` (currently fails without CONCEPT_SYNONYMS hack)
3. `"What was our revenue last quarter?"` — should surface all 5 revenue tables with disambiguation

---

## 7. Risks & Mitigations

| Risk | Impact | Mitigation |
|------|--------|------------|
| LLM generates incorrect aliases | Wrong tables surface in context | Post-generation validation + human review of first run |
| Alias overlap across tables creates ambiguity | "revenue" matches 15 tables | Relevance scoring already handles this; aliases add signal, don't replace it |
| Gemini Flash Lite quality too low | Poor aliases, wasted tokens | Fall back to Gemini 2.5 Flash (configurable) |
| Cost growth with schema growth | 1000 tables = $5/run | Incremental processing; only re-enrich changed entities |
| Full-text index degrades traversal perf | Slower context generation | Index is O(log n); benchmark before/after |

---

## 8. Future Extensions (Out of Scope for POC)

1. **Synthetic question embedding index** — Embed `business_questions` as a separate vector index. At query time, embed the user question and find the most similar pre-generated questions. Their parent tables become candidates. (DBCopilot approach)

2. **Query log mining** — Extract actual user questions from BigQuery INFORMATION_SCHEMA.JOBS, cluster them, and use as training data for alias generation. (TailorSQL approach)

3. **Cross-entity synonym propagation** — If `fct_tickets.customer_id` gets alias "requester", propagate "requester" up to the table level as a searchable term. (Follows existing tag propagation pattern)

4. **User-corrected aliases** — When a user manually selects a table the system didn't recommend, learn a new alias mapping. (Extends existing feedback/learning loop)

5. **Separate Alias entities** — If provenance tracking becomes important, migrate from node properties to `(Entity)-[:HAS_ALIAS]->(Alias)` relationships with confidence scores and source tracking.

---

## 9. Success Criteria

The POC is successful if:

1. `"Do customers with high support volume churn more?"` returns `fct_tickets` in the top 10 recommended tables **without** the hardcoded `CONCEPT_SYNONYMS` dict
2. Table recall on the 40-question eval suite improves by >= 10%
3. No increase in false positive rate (unacceptable tables)
4. Full enrichment run completes in < 5 minutes for current graph size
5. Incremental run (no changes) completes in < 2 seconds
6. Total cost per full run < $1.00

---

## 10. Implementation Sequence

| Step | What | Files | Effort |
|------|------|-------|--------|
| 1 | Add `GEMINI_FLASH_LITE` to LLM models | `llm/models.py`, `llm/providers/google.py` | Small |
| 2 | Create `enrichment/vocabulary_enricher.py` | New file | Medium |
| 3 | Create `enrichment/prompts.py` | New file | Small |
| 4 | Add `--strategy vocabulary` to CLI `enrich` command | `cli.py` | Small |
| 5 | Create full-text index in Neo4j setup | `storage/neo4j_adapter.py` | Small |
| 6 | Add vocabulary search to traversal | `context/traversal.py` | Small |
| 7 | Update embedding text to include aliases | `embeddings/dual_engine.py` | Small |
| 8 | Add step to `daily_intelligence.sh` | `scripts/daily_intelligence.sh` | Tiny |
| 9 | Run eval suite, compare before/after | `scripts/eval_loop.py` | Medium |
| 10 | Remove hardcoded `CONCEPT_SYNONYMS` | `context/extraction.py` | Tiny |
