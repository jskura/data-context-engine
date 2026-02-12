# Multi-Strategy Concept Extraction — Product Requirements Document

**Status:** Proposed (Decisions Resolved 2026-02-11)
**Last Updated:** 2026-02-11
**Scope:** Expand Step 1 (Concept Extraction) of the context assembly pipeline with three switchable strategies: Regex, Embedding, and LLM+Embedding Hybrid. Includes entity vocabulary management for LLM prompt grounding.

### Resolved Design Decisions

| Decision | Resolution |
|----------|-----------|
| Default strategy | **`regex`** — backward compatible, callers opt-in per-request |
| Entity embedding lifecycle | **Both** — batch pre-compute via daily_intelligence.sh + on-demand fallback for new entities |
| LLM vocabulary columns | **Include top 20-30 columns** by usage, adds ~500 tokens |
| LLM provider support | **Multi-provider** via existing `BaseLLMClient` factory (Google, OpenAI, Anthropic) |
| Ungrounded concepts | **Keep with low confidence + flag** — penalize (×0.4) AND add warning to metadata |
| Neo4j vector index | **Yes** — create vector index for O(log n) similarity search |
| API surface | **Per-request parameter** on `ContextGenerateRequest`, service default is `regex` |

---

## 1. Executive Summary

Today, concept extraction is a single regex-based system: 43 compiled patterns that run in ~1ms but can only recognize concepts matching predefined vocabulary. This works well for known SaaS terms but fails on paraphrases ("how are we performing" → revenue), novel terminology, and ambiguous references ("conversion" — marketing or currency?).

This PRD adds two new extraction strategies alongside the existing regex approach, creating a three-tier system the caller can select per-request:

| Strategy | Latency | Accuracy | Cost | When to Use |
|----------|---------|----------|------|-------------|
| **`regex`** | <5ms | Good for known vocabulary | Free | Interactive autocomplete, high-throughput batch, fallback |
| **`embedding`** | 50-150ms | Better — catches synonyms and paraphrases | ~$0.0001/call | Default for most queries, balanced speed/accuracy |
| **`llm_hybrid`** | 300-800ms | Best — understands context and decomposes compound concepts | ~$0.002/call | Complex/ambiguous questions, deep context generation |

All three strategies produce the same `List[BusinessConcept]` output and integrate transparently with Steps 2-7 of the existing pipeline. The system includes automatic fallback: if the selected strategy fails, it degrades to the next faster strategy.

---

## 2. Problem Statement

### 2.1 What Regex Gets Wrong

The current regex extractor has three blind spots:

**1. Vocabulary coverage.** It only recognizes concepts hard-coded in its 43 patterns. "What is our ARR?" works (abbreviation list). "How much recurring revenue do we generate annually?" fails — there's no pattern for that phrasing, even though the glossary contains "Annual Recurring Revenue" with a definition and SQL expression.

**2. Question decomposition.** "Show me our worst-performing enterprise accounts in EMEA by deal close rate this quarter" contains 5 concepts: a metric (deal close rate), an entity (accounts), two filters (enterprise, EMEA), and a temporal reference (this quarter). The regex extractor will catch "enterprise", "accounts", and "this quarter" but miss "worst-performing" as a ranking intent on "deal close rate" and "EMEA" as a geographic filter — because neither phrase matches a compiled pattern.

**3. Disambiguation.** When a question mentions "conversion", the regex extractor produces `BusinessConcept(concept="conversion", type=METRIC, confidence=0.85)`. But the graph may contain three glossary terms: "Marketing Conversion Rate", "Currency Conversion", and "Data Type Conversion". Regex can't distinguish which one the user means. An LLM can, using the surrounding question context.

### 2.2 Why Not Just Replace Regex?

Regex should stay as the baseline because:
- Zero latency, zero cost, zero external dependencies
- Deterministic — same input always yields same output (important for caching, testing, debugging)
- Works offline — no API calls needed
- Reliable for well-known terms that match the patterns

The goal is **additive**: keep regex and add smarter strategies on top.

---

## 3. Three-Strategy Architecture

### 3.1 Strategy Pattern

```python
class ExtractionStrategy(ABC):
    """Base class for all extraction strategies."""

    @abstractmethod
    async def extract(
        self,
        question: str,
        graph_vocabulary: Optional[GraphVocabulary] = None,
        user_context: Optional[Dict[str, Any]] = None,
    ) -> ExtractionResult:
        """Extract concepts from a question."""
        ...

@dataclass
class ExtractionResult:
    """Output from any extraction strategy."""
    concepts: List[BusinessConcept]
    intents: List[IntentType]
    extraction_strategy: str            # "regex" | "embedding" | "llm_hybrid"
    extraction_time_ms: float
    metadata: Dict[str, Any]            # Strategy-specific metadata
```

### 3.2 Strategy Selection

```python
class ConceptExtractor:
    """
    Orchestrates concept extraction with configurable strategy.

    Supports three strategies with automatic fallback:
        llm_hybrid → embedding → regex
    """

    def __init__(
        self,
        strategy: str = "regex",
        storage: Optional[GraphStorageAdapter] = None,
        embedding_engine: Optional[DualEmbeddingEngine] = None,
        llm_client: Optional[BaseLLMClient] = None,
        vocabulary_config: Optional[VocabularyConfig] = None,
    ):
        self._strategies = {}
        # Regex is always available
        self._strategies["regex"] = RegexExtractionStrategy()

        # Embedding requires storage + embedding engine
        if storage and embedding_engine:
            self._strategies["embedding"] = EmbeddingExtractionStrategy(
                storage=storage,
                embedding_engine=embedding_engine,
            )

        # LLM hybrid requires all three
        if storage and embedding_engine and llm_client:
            self._strategies["llm_hybrid"] = LLMHybridExtractionStrategy(
                storage=storage,
                embedding_engine=embedding_engine,
                llm_client=llm_client,
                vocabulary_config=vocabulary_config,
            )

        self._default_strategy = strategy

    async def extract(
        self,
        question: str,
        strategy: Optional[str] = None,
        user_context: Optional[Dict[str, Any]] = None,
    ) -> ExtractionResult:
        """
        Extract concepts using the specified (or default) strategy.
        Falls back to simpler strategies on failure.
        """
        ...
```

### 3.3 Fallback Chain

When the selected strategy fails (exception, timeout, or empty results), the system falls back:

```
llm_hybrid ──fail──> embedding ──fail──> regex ──fail──> empty result
```

Fallback is silent — the caller gets results from whichever strategy succeeded, with `extraction_strategy` indicating which one actually ran. The `metadata` dict includes `fallback_reason` if a fallback occurred.

**Fallback triggers:**
- Exception from external API (LLM or embedding)
- Timeout exceeded (configurable per strategy)
- Empty concept list returned (only triggers fallback if question has >3 non-stop words)

---

## 4. Strategy 1: Regex (Existing — `RegexExtractionStrategy`)

No changes to the existing `ConceptExtractor` logic. Wrapped in the strategy interface:

```python
class RegexExtractionStrategy(ExtractionStrategy):
    async def extract(self, question, graph_vocabulary=None, user_context=None):
        concepts = self._regex_extractor.extract(question)
        intents = self._regex_extractor.detect_intents(question)
        return ExtractionResult(
            concepts=concepts,
            intents=intents,
            extraction_strategy="regex",
            extraction_time_ms=...,
            metadata={},
        )
```

- **Latency:** <5ms
- **Vocabulary:** 43 fixed patterns + 18 abbreviation expansions
- **Intent detection:** Keyword indicator lists (6 intent types)
- **Strengths:** Fast, deterministic, zero cost
- **Weaknesses:** Fixed vocabulary, no disambiguation, no paraphrase handling

---

## 5. Strategy 2: Embedding-Based Extraction (`EmbeddingExtractionStrategy`)

### 5.1 Core Idea

Extract keywords/phrases from the question, embed each one, and find the closest graph entities via vector similarity. The matched entity's `entity_type` determines the concept type.

### 5.2 Algorithm

```
Input: "What is our MRR by customer segment for enterprise accounts last quarter?"

Step 1: Phrase extraction
    ├── KeywordExtractor (existing) → ["mrr", "customer", "segment", "enterprise", "accounts", "quarter"]
    ├── Bigram extraction → ["customer segment", "enterprise accounts", "last quarter"]
    └── Full question → "What is our MRR by customer segment for enterprise accounts last quarter?"

Step 2: Embed all phrases + full question
    └── GeminiEmbeddingAdapter.generate_batch_embeddings(
            texts=[full_question, "mrr", "customer segment", "enterprise accounts", "last quarter", ...],
            task_type="RETRIEVAL_QUERY"
        )

Step 3: For each phrase embedding, find top-K similar graph entities
    └── For each phrase:
            cosine_similarity(phrase_embedding, entity_embedding) for all pre-computed entities
            → Keep matches above min_similarity threshold (default 0.5)
            → Take top-3 per phrase

Step 4: Classify matches into BusinessConcept objects
    └── Entity type mapping:
            glossary_term, glossary_category → ConceptType from glossary definition
            metric, dbt_metric, dbt_measure → METRIC
            dbt_dimension, dimension → DIMENSION
            table, view, dbt_model, dbt_source → ENTITY
            column → inferred from column role (MEASURE/DIMENSION/KEY/TEMPORAL)

Step 5: Intent detection
    └── Use existing regex-based intent detection (fast, accurate enough)
        + Supplement: if a matched entity has type "metric" → add AGGREGATE intent
                      if multiple tables matched → add JOIN intent

Step 6: Deduplicate and rank
    └── Dedup by entity canonical_id (keep highest similarity)
    └── Sort by confidence (similarity score) descending
```

### 5.3 Phrase Extraction Details

The phrase extraction step is critical — embedding the full question finds broadly similar entities, but individual phrases find precise matches.

**Three extraction levels run in parallel:**

| Level | Method | Example Input | Output |
|-------|--------|---------------|--------|
| **Keywords** | Existing `KeywordExtractor` (stop word removal) | "What is our MRR by customer segment?" | ["mrr", "customer", "segment"] |
| **Bigrams** | Adjacent non-stop-word pairs | same | ["customer segment"] |
| **Full question** | Raw question string | same | ["What is our MRR by customer segment?"] |

Deduplication: if a bigram fully contains a keyword, only the bigram is embedded (more contextual). The full question embedding is always included as a broad context signal.

**Maximum phrases to embed per question:** 15 (configurable). If more phrases are extracted, prioritize: bigrams > keywords > full question, sorted by position in question.

### 5.4 Entity Embedding Lifecycle (Batch + On-Demand)

This strategy requires entity embeddings to exist in the graph. The system uses a **dual approach**: batch pre-computation as the primary path, with on-demand generation as fallback for new/unembedded entities.

#### 5.4.1 Batch Pre-Computation (Primary)

Run as part of `scripts/daily_intelligence.sh`, after extraction and resolution:

```bash
# In daily_intelligence.sh, add after resolve/discover/enrich:
python -m knowledge_extraction.cli embed --all --store
```

**Entities to pre-embed:**
- All glossary terms and categories
- All metrics and semantic models
- All tables and views
- Top-N columns by relationship count (columns without descriptions provide low embedding value)

**Embedding storage:** Already implemented — `semantic_embedding` vector stored on each Neo4j `Entity` node via `DualEmbeddingEngine.generate_embeddings(entity_ids, store=True)`.

#### 5.4.2 On-Demand Fallback

When the embedding strategy encounters entities without pre-computed embeddings (e.g., newly extracted entities that haven't been through the batch job yet), it generates embeddings on the fly and caches them in Neo4j:

```python
# During vector index search, if some candidates lack embeddings:
missing_ids = [eid for eid in candidate_ids if not has_embedding(eid)]
if missing_ids:
    await embedding_engine.generate_embeddings(missing_ids, store=True)
```

On-demand embedding adds ~50-200ms for the first query involving new entities. Subsequent queries use the stored embeddings. This ensures the embedding strategy never silently fails due to missing embeddings — it self-heals.

#### 5.4.3 Neo4j Vector Index

Create a vector index for O(log n) similarity search instead of brute-force cosine:

```cypher
CREATE VECTOR INDEX semantic_embedding_index IF NOT EXISTS
FOR (n:Entity)
ON (n.semantic_embedding)
OPTIONS {indexConfig: {`vector.dimensions`: 768, `vector.similarity_function`: 'cosine'}}
```

At query time:
```cypher
CALL db.index.vector.queryNodes('semantic_embedding_index', $top_k, $query_vector)
YIELD node, score
WHERE score >= $min_similarity
RETURN node.id AS id, node.name AS name, node.type AS entity_type, score
```

This replaces the brute-force loop in `find_similar_by_embedding()`. Required for scaling beyond ~1,000 entities. The index is created as part of the batch embedding job (idempotent — `IF NOT EXISTS`).

### 5.5 Entity Type → Concept Type Mapping

| Graph Entity Type | ConceptType | Confidence Modifier |
|-------------------|-------------|-------------------|
| `glossary_term` | Infer from definition keywords: "metric"/"measure" → METRIC, "dimension"/"category" → DIMENSION, else ENTITY | ×1.0 (glossary is the authority) |
| `metric`, `dbt_metric` | METRIC | ×1.0 |
| `dbt_measure` | METRIC | ×0.95 |
| `semantic_model`, `dbt_semantic_model` | ENTITY | ×0.9 |
| `dbt_dimension`, `dimension` | DIMENSION | ×1.0 |
| `table`, `view`, `dataset` | ENTITY | ×0.85 |
| `dbt_model`, `dbt_source`, `dataform_table` | ENTITY | ×0.8 |
| `column` | Infer from `ColumnRole` if available, else DIMENSION | ×0.75 |
| `glossary_category`, `glossary` | DIMENSION (typically grouping categories) | ×0.9 |

Confidence = `similarity_score × confidence_modifier`.

### 5.6 Performance Characteristics

| Operation | Latency | Notes |
|-----------|---------|-------|
| Phrase extraction | <2ms | Regex-based, in-memory |
| Batch embedding (5-10 phrases) | 30-80ms | Single Vertex AI API call |
| Vector index search (per phrase) | 1-5ms | Neo4j vector index |
| Total end-to-end | **50-150ms** | Dominated by embedding API call |

**Optimization: phrase embedding cache.** Common phrases ("revenue", "customers", "last month") can be cached. LRU cache with 1000-entry capacity, keyed on normalized phrase text. Cache hit avoids the embedding API call entirely. Expected hit rate: 40-60% for production workloads.

---

## 6. Strategy 3: LLM + Embedding Hybrid (`LLMHybridExtractionStrategy`)

### 6.1 Core Idea

Use the LLM to understand and decompose the question into structured concepts with reasoning, then verify each extracted concept exists in the graph via embedding similarity. The LLM gets a curated vocabulary from the graph to ground its extraction.

### 6.2 Algorithm

```
Input: "Show me our worst-performing enterprise accounts in EMEA by deal close rate this quarter"

Step 1: Build grounding vocabulary
    └── GraphVocabularyCache.get_vocabulary(user_role=user_context.role)
        → VocabularyPrompt with ranked entities (see Section 7)

Step 2: LLM structured extraction
    └── Send to Gemini Flash:
        System: "You are a concept extractor for a data analytics knowledge graph..."
        User:   [vocabulary] + [question]
        Output: JSON array of extracted concepts

Step 3: Parse LLM response
    └── [
          {
            "concept": "deal close rate",
            "type": "metric",
            "confidence": 0.92,
            "matched_vocabulary_item": "Deal Close Rate",    ← from vocabulary
            "synonyms": ["win rate", "close rate"],
            "reasoning": "User asks about performance metric for closing deals"
          },
          {
            "concept": "enterprise",
            "type": "filter",
            "confidence": 0.95,
            "matched_vocabulary_item": null,                 ← not in vocabulary
            "synonyms": ["enterprise segment", "enterprise tier"],
            "reasoning": "Filtering accounts by segment"
          },
          {
            "concept": "EMEA",
            "type": "filter",
            "confidence": 0.90,
            "matched_vocabulary_item": null,
            "synonyms": ["Europe Middle East Africa"],
            "reasoning": "Geographic region filter"
          },
          {
            "concept": "accounts",
            "type": "entity",
            "confidence": 0.88,
            "matched_vocabulary_item": "Account",
            "synonyms": ["customers", "organizations"],
            "reasoning": "Primary business entity"
          },
          {
            "concept": "this quarter",
            "type": "temporal",
            "confidence": 0.98,
            "matched_vocabulary_item": null,
            "synonyms": ["current quarter", "Q1 2026"],
            "reasoning": "Time filter for current quarter"
          }
        ]
        Intents: ["rank", "filter", "aggregate"]

Step 4: Embedding verification (grounding)
    └── For each concept where matched_vocabulary_item is null:
            Embed concept text → find closest graph entity via vector similarity
            If similarity >= 0.6 → grounded (concept maps to real entity)
            If similarity 0.4-0.6 → weakly grounded (include with reduced confidence)
            If similarity < 0.4 → ungrounded (mark as unverified, keep but flag)

        For each concept where matched_vocabulary_item is not null:
            Verify the vocabulary item exists → high confidence

Step 5: Confidence fusion
    └── final_confidence = 0.6 × llm_confidence + 0.4 × embedding_similarity
        (For vocabulary-matched concepts: embedding_similarity = 1.0)

Step 6: Supplemental embedding discovery
    └── Run embedding strategy (Strategy 2) in background
        Find entities the LLM missed
        Add any new entities not already in LLM results with source="embedding_supplement"

Step 7: Merge, deduplicate, rank
    └── Combine LLM + supplemental results
        Dedup by concept name (keep higher confidence)
        Sort by confidence descending
```

### 6.3 LLM Prompt Design

The prompt has three parts: system instruction, graph vocabulary, and the question.

**System instruction:**

```
You are a concept extractor for a data analytics knowledge graph. Your job is to
decompose a natural language question into structured business concepts that can
be mapped to entities in the graph.

For each concept you extract, provide:
- concept: The normalized concept name (lowercase, singular)
- type: One of "metric", "dimension", "entity", "filter", "temporal"
- confidence: Your confidence (0.0-1.0) that this is a real concept in the question
- matched_vocabulary_item: If the concept matches an item from the VOCABULARY section,
  put the exact vocabulary item name here. Otherwise null.
- synonyms: 2-3 alternative names for this concept
- reasoning: One sentence explaining why you classified it this way

Also identify query intents from: aggregate, filter, group, compare, trend, lookup, join, rank

Classification rules:
- "metric": Something that should be measured/aggregated (revenue, count, rate, score)
- "dimension": Something to group by (region, segment, category, department)
- "entity": A business object (customer, account, order, product, ticket)
- "filter": A condition to restrict results (active, enterprise, EMEA, closed won)
- "temporal": A time reference (this quarter, last 30 days, 2025, YTD)

When a concept could be multiple types, choose the most likely one and note
alternatives in reasoning. Prefer vocabulary matches over free-form extraction.

Respond with valid JSON only. No markdown, no explanation outside the JSON.
```

**Output schema:**

```json
{
  "concepts": [
    {
      "concept": "string",
      "type": "metric|dimension|entity|filter|temporal",
      "confidence": 0.0-1.0,
      "matched_vocabulary_item": "string|null",
      "synonyms": ["string"],
      "reasoning": "string"
    }
  ],
  "intents": ["string"],
  "question_complexity": "simple|moderate|complex",
  "ambiguities": ["string"]
}
```

### 6.4 Model Selection (Multi-Provider)

The LLM call uses the existing `knowledge_extraction/llm/` infrastructure (`BaseLLMClient` factory pattern). This supports all three registered providers: Google (Gemini), OpenAI (GPT-4), and Anthropic (Claude).

A new `extract_concepts()` method is added to `BaseLLMClient`:

```python
class BaseLLMClient(ABC):
    # Existing methods unchanged...

    async def extract_concepts(
        self,
        question: str,
        vocabulary_prompt: str,
        system_prompt: str,
    ) -> Dict[str, Any]:
        """
        Extract structured concepts from a question using the LLM.

        Args:
            question: Natural language question
            vocabulary_prompt: Graph vocabulary text (see Section 7)
            system_prompt: Extraction system prompt

        Returns:
            Parsed JSON dict with concepts, intents, ambiguities
        """
        ...
```

Each provider implements this method using its native structured output / JSON mode capabilities. The prompt and output schema (Section 6.3) are provider-agnostic.

**Available models by provider:**

| Provider | Model | Latency | Cost/call | Accuracy | Notes |
|----------|-------|---------|-----------|----------|-------|
| **Google** | `gemini-2.5-flash` | 200-400ms | ~$0.001 | Good | **Default** — best speed/cost, only requires `google-cloud-aiplatform` (installed) |
| **Google** | `gemini-1.5-pro` | 500-1000ms | ~$0.005 | Best | Complex/ambiguous questions |
| **Anthropic** | `claude-3-5-sonnet` | 300-600ms | ~$0.005 | Best | Excellent at structured extraction, requires `anthropic` package |
| **Anthropic** | `claude-3-haiku` | 150-300ms | ~$0.001 | Good | Fast and cheap, requires `anthropic` package |
| **OpenAI** | `gpt-4o` | 300-600ms | ~$0.005 | Best | Strong JSON mode, requires `openai` package |
| **OpenAI** | `gpt-4o-mini` | 150-300ms | ~$0.001 | Good | Fast and cheap, requires `openai` package |

The model and provider are configurable via `LLMHybridConfig.provider` and `LLMHybridConfig.model`. Provider availability is checked at startup via `LLMClientFactory.is_available()`.

**Token budget for the full prompt:**
- System instruction: ~350 tokens (fixed)
- Graph vocabulary: 1,500-4,500 tokens (variable, see Section 7 — includes top columns)
- Question: 10-200 tokens
- Output: 200-500 tokens
- **Total: ~2,000-5,500 tokens** per extraction call

At Gemini Flash pricing (~$0.075/1M input, $0.30/1M output), this is approximately **$0.0005-0.002 per call**.

### 6.5 Grounding Verification

The embedding verification step prevents LLM hallucination — the LLM might extract "customer satisfaction index" as a concept, but if no similar entity exists in the graph (embedding similarity < 0.4), it's flagged as ungrounded.

**Grounding tiers:**

| Embedding Similarity | Status | Confidence Impact | Metadata |
|---------------------|--------|-------------------|----------|
| ≥ 0.7 | **Strongly grounded** | Confidence unchanged | `grounding: "strong"` |
| 0.5 – 0.7 | **Grounded** | Confidence × 0.9 | `grounding: "grounded"` |
| 0.4 – 0.5 | **Weakly grounded** | Confidence × 0.7 | `grounding: "weak"`, warning added |
| < 0.4 | **Ungrounded** | Confidence × 0.4 | `grounding: "ungrounded"`, warning added |

**Decision: Keep with low confidence + flag.** Ungrounded concepts are kept in the concept list (not dropped) with a ×0.4 confidence penalty AND a warning in the extraction metadata: `"Concept 'X' not found in graph (grounding_score=0.28)"`. This serves two purposes:

1. **Recall preservation** — Steps 2-7 may still match the concept via glossary fuzzy matching or direct table name search. A concept the LLM correctly identified but that has no embedding (e.g., a column value like "EMEA") would be lost if dropped.
2. **Observability** — The warning in metadata allows monitoring how often concepts go ungrounded, signaling vocabulary gaps or LLM hallucination patterns. This feedback loop helps tune the system over time.

The low confidence (×0.4) ensures ungrounded concepts don't dominate table ranking or join path discovery in downstream steps.

### 6.6 Supplemental Embedding Discovery

After LLM extraction, a lightweight embedding pass runs to catch entities the LLM missed. This uses the same embedding strategy from Strategy 2, but only for the full question text (no phrase decomposition — the LLM already decomposed).

Supplemental results are merged with LLM results. If an entity was found by both the LLM and embeddings, confidence gets a 10% boost (same HYBRID logic used in the existing context generator).

### 6.7 Performance Characteristics

| Operation | Latency | Notes |
|-----------|---------|-------|
| Vocabulary fetch | <5ms | Cached in memory |
| LLM call (Gemini Flash) | 200-400ms | Dominates total time |
| JSON parsing | <1ms | — |
| Embedding verification (5-8 concepts) | 30-80ms | Batch embed + vector search |
| Supplemental embedding | 30-50ms | Full question only |
| **Total end-to-end** | **300-600ms** | LLM + embedding in series |

**Optimization: parallel LLM + supplemental embedding.** The supplemental embedding search doesn't depend on LLM output — it searches for the full question text. So it can run in parallel with the LLM call:

```python
llm_result, supplemental = await asyncio.gather(
    self._llm_extract(question, vocabulary),
    self._embedding_discover(question),
)
# Then: verify llm_result via embeddings + merge supplemental
```

This reduces total latency to `max(LLM, embedding) + verification ≈ 300-500ms`.

---

## 7. Graph Vocabulary Management

### 7.1 The Problem

The LLM needs to know what entities exist in the graph to ground its extraction. With 417 entities today this is manageable; with 10,000+ entities tomorrow, we need to select the most useful subset.

### 7.2 Vocabulary Budget

**Target: ~2,000 tokens** for the vocabulary section of the prompt. This accommodates:
- ~100 entities with name + type + short description (20 tokens each)
- ~200 entities with name + type only (10 tokens each)

### 7.3 Tiered Entity Selection

Entities are selected in priority tiers. Each tier is included in full until the token budget is exhausted, at which point remaining tiers are truncated by popularity score.

| Tier | Entity Types | Selection | Format | Rationale |
|------|-------------|-----------|--------|-----------|
| **1. Glossary terms** | `glossary_term`, `glossary_category` | ALL (always included) | name, definition (truncated to 60 chars), sql_expression | These ARE the business vocabulary. Without them, the LLM can't disambiguate business terms. Typically <100 entities. |
| **2. Metrics** | `metric`, `dbt_metric`, `dbt_measure` | ALL (always included) | name, metric_type, description (truncated) | Critical for metric extraction — the LLM needs to know which metrics exist. Typically <50 entities. |
| **3. Tables** | `table`, `view`, `dbt_model` | Top-N by popularity score | name, description (truncated to 40 chars) | Enables the LLM to recognize entity references that map to specific tables. |
| **4. Dimensions** | `dbt_dimension`, `dimension` | Top-N by popularity score | name, parent semantic model | Helps classify dimension references. |
| **5. Columns** | `column` | Top-N by popularity score, only if budget remains | name, parent table, data_type | Low priority — columns are numerous and less useful for concept extraction. |

### 7.4 Entity Popularity Score

Each entity gets a popularity score used to rank within Tiers 3-5. The score combines four signals available in the current codebase:

```
popularity_score =
    0.35 × normalized_usage_frequency     (from PREFERS relationships, usage_count)
  + 0.30 × normalized_relationship_count  (relationship density in graph)
  + 0.20 × normalized_recency             (days since last update/query, inverted)
  + 0.15 × normalized_quality_score       (entity quality_score property)
```

**Normalization:** Each signal is min-max normalized to [0, 1] across all entities of the same type.

**Data sources for each signal:**

| Signal | Source | Cypher |
|--------|--------|--------|
| Usage frequency | `PREFERS` relationships from personalization module | `MATCH (u)-[r:PREFERS]->(e) RETURN e.id, SUM(r.usage_count)` |
| Relationship count | Count of all relationships on the entity | `MATCH (e)-[r]-() RETURN e.id, COUNT(r)` |
| Recency | `updated_at` or `last_accessed` property | `RETURN e.id, e.updated_at` |
| Quality score | `quality_score` property (from graph health) | `RETURN e.id, e.quality_score` |

**Fallback when usage data is sparse:** If fewer than 10 entities have usage data, fall back to relationship count as the sole ranking signal. This ensures new deployments with no query history still produce a reasonable vocabulary.

### 7.5 Role-Boosted Vocabulary

When a user role is provided, entities relevant to that role get a score boost:

```
boosted_score = popularity_score × (1.0 + 0.3 × role_affinity)
```

Where `role_affinity` is computed by checking if the entity's domain/tags/name overlap with the role's known interests (reusing logic from `RoleScorer._score_name_patterns()`).

This ensures a Sales user's vocabulary emphasizes revenue, pipeline, and opportunity entities, while a Finance user's vocabulary emphasizes invoicing, payment, and reconciliation entities.

### 7.6 `GraphVocabularyCache`

The vocabulary is expensive to compute (requires multiple Neo4j queries) but changes infrequently. Cache it in memory with configurable TTL.

```python
class GraphVocabularyCache:
    """
    Builds and caches the entity vocabulary for LLM prompt grounding.
    """

    def __init__(
        self,
        storage: GraphStorageAdapter,
        config: Optional[VocabularyConfig] = None,
    ):
        ...

    async def get_vocabulary(
        self,
        user_role: Optional[str] = None,
        token_budget: int = 2000,
    ) -> GraphVocabulary:
        """
        Get the vocabulary, building from cache or fresh.

        Args:
            user_role: Optional role for score boosting.
            token_budget: Max tokens for vocabulary text.

        Returns:
            GraphVocabulary with ranked entities and formatted prompt text.
        """
        ...

    async def refresh(self) -> None:
        """Force refresh the vocabulary cache."""
        ...
```

**Cache key:** `(token_budget, user_role or "default")`.
**Cache TTL:** 1 hour (configurable). Invalidated on extraction pipeline run.
**Cache storage:** In-memory dict. No external cache needed at current scale.

### 7.7 Vocabulary Prompt Format

The vocabulary is rendered as a compact, structured text block:

```
## VOCABULARY

### Business Terms
- Total Revenue: Sum of all closed-won order amounts | SQL: SUM(amount)
- MRR: Monthly Recurring Revenue | SQL: SUM(mrr_amount)
- Deal Close Rate: Percentage of deals closed won | SQL: COUNT(won)/COUNT(*)
- Customer Lifetime Value: Predicted total revenue per customer
- Churn Rate: Percentage of customers lost in period
... (all glossary terms)

### Metrics
- total_revenue (simple) — Total revenue from all sources
- mrr (simple) — Monthly recurring revenue
- win_rate (ratio) — Deal win rate
... (all metrics)

### Tables
- fct_orders — One row per order line item
- dim_customers — Customer dimension table
- fct_subscriptions — Subscription events
- dim_products — Product catalog
... (top-N by popularity)

### Dimensions
- segment (revenue model) — Customer segment
- region (revenue model) — Geographic region
- plan_tier (subscription model) — Subscription tier
... (top-N by popularity)
```

This format is dense but readable. Each entity fits in 10-25 tokens. The LLM can scan it quickly and reference items by name in its extraction output.

---

## 8. Confidence Calibration

### 8.1 The Problem

Each strategy produces confidence scores on different scales:
- Regex: 0.7-0.95 (from pattern definitions, tightly clustered)
- Embedding: 0.3-0.95 (cosine similarity, widely distributed)
- LLM: 0.5-0.99 (model self-assessment, tends to be overconfident)

Downstream steps (glossary matching, table prioritization) use concept confidence to weight results. Uncalibrated scores would make LLM-extracted concepts dominate over regex-extracted ones simply because the LLM tends to assign higher confidence.

### 8.2 Calibration Approach

Apply a per-strategy calibration function that maps raw confidence to a normalized range:

| Strategy | Raw Range | Calibration | Normalized Range |
|----------|-----------|-------------|-----------------|
| **Regex** | 0.70-0.95 | `calibrated = raw` (no change — these are well-tuned) | 0.70-0.95 |
| **Embedding** | 0.30-0.95 | `calibrated = 0.5 + 0.45 × (raw - 0.3) / 0.65` (linear map to 0.5-0.95) | 0.50-0.95 |
| **LLM Hybrid** | 0.50-0.99 | `calibrated = 0.5 + 0.45 × (fused - 0.3) / 0.7` where `fused = 0.6×llm + 0.4×embedding` | 0.50-0.95 |

The embedding similarity is the natural moderator — it brings LLM overconfidence back to earth. A concept the LLM rates at 0.95 but embeddings rate at 0.45 (weak grounding) gets a fused score of `0.6×0.95 + 0.4×0.45 = 0.75`.

### 8.3 Cross-Strategy Consistency

After calibration, a concept extracted with 0.85 confidence should mean roughly the same thing regardless of strategy:
- Regex 0.85 = strong pattern match on a well-known term
- Embedding 0.85 = high cosine similarity to a graph entity
- LLM Hybrid 0.85 = LLM is confident AND the concept is well-grounded in the graph

---

## 9. `BusinessConcept` Enhancements

The existing `BusinessConcept` dataclass gets three new optional fields to carry strategy-specific metadata:

```python
@dataclass
class BusinessConcept:
    # Existing fields (unchanged)
    concept: str
    original_text: str
    position: int
    type: ConceptType
    synonyms: List[str] = field(default_factory=list)
    confidence: float = 1.0

    # New fields
    extraction_source: str = "regex"                      # "regex" | "embedding" | "llm_hybrid"
    matched_entity_id: Optional[str] = None               # Graph entity this concept maps to
    grounding_score: Optional[float] = None               # Embedding similarity to nearest entity
    reasoning: Optional[str] = None                       # LLM reasoning (llm_hybrid only)
```

These fields are optional and backward-compatible. Steps 2-7 don't need to change — they already use `concept`, `type`, `confidence`, and `synonyms` for their matching logic. The new fields are informational/diagnostic.

The `extraction_source` field enables downstream analytics: which strategy found which concepts, how often does the LLM find concepts regex misses, etc.

---

## 10. Integration with Existing Pipeline

### 10.1 Changes to `ContextGenerator`

The `ContextGenerator.__init__()` gains a strategy parameter:

```python
class ContextGenerator:
    def __init__(
        self,
        storage: GraphStorageAdapter,
        pathfinder: Optional[PathDiscoveryEngine] = None,
        ...,
        extraction_strategy: str = "regex",               # NEW
    ):
```

And `generate()` passes it through:

```python
async def generate(self, question, user_context=None, ..., extraction_strategy=None):
    strategy = extraction_strategy or self._default_extraction_strategy

    # Step 1: Extract concepts using selected strategy
    extraction_result = await self._concept_extractor.extract(
        question=question,
        strategy=strategy,
        user_context=user_context,
    )
    concepts = extraction_result.concepts
    intents = extraction_result.intents

    # Steps 2-7: unchanged
    ...
```

### 10.2 Changes to API Request

The `ContextGenerateRequest` Pydantic model gains one new field:

```python
class ContextGenerateRequest(BaseModel):
    ...
    extraction_strategy: Optional[str] = Field(
        default=None,
        description="Concept extraction strategy: regex, embedding, llm_hybrid. "
                    "Default set at service level."
    )
```

### 10.3 Changes to API Response / Metadata

The context package metadata includes extraction diagnostics:

```python
context.metadata["extraction"] = {
    "strategy_requested": "llm_hybrid",
    "strategy_used": "llm_hybrid",       # May differ if fallback occurred
    "fallback_reason": None,             # Or "LLM timeout after 5000ms"
    "extraction_time_ms": 342.5,
    "concepts_extracted": 5,
    "concepts_grounded": 4,              # Embedding-verified (llm_hybrid only)
    "concepts_ungrounded": 1,
    "vocabulary_entities_sent": 127,     # (llm_hybrid only)
    "vocabulary_token_count": 1850,      # (llm_hybrid only)
}
```

### 10.4 No Changes Required

The following components require **zero changes**:
- `GraphTraverser` (Steps 2-6) — receives `List[BusinessConcept]`, doesn't care how they were extracted
- `ContextPackager` (Step 7) — receives `TraversalResult`, doesn't touch extraction
- All formatters (Google CA, OpenAI, Anthropic) — format the final `ContextPackage`
- `SubgraphExtractor` — builds subgraph from traversal results
- `ExampleQueryFinder` — searches by concept terms and table IDs

---

## 11. Configuration

### 11.1 `ExtractionConfig`

New top-level config for the extraction subsystem:

```python
@dataclass
class ExtractionConfig:
    """Configuration for multi-strategy concept extraction."""

    # Default strategy
    default_strategy: str = "regex"         # "regex" | "embedding" | "llm_hybrid"

    # Strategy-specific configs
    embedding: EmbeddingExtractionConfig = field(default_factory=EmbeddingExtractionConfig)
    llm_hybrid: LLMHybridConfig = field(default_factory=LLMHybridConfig)
    vocabulary: VocabularyConfig = field(default_factory=VocabularyConfig)

    # Fallback settings
    enable_fallback: bool = True
    fallback_on_empty: bool = True          # Fall back if strategy returns 0 concepts
    min_concepts_before_fallback: int = 0   # Fall back if fewer than N concepts extracted

    # Timeout per strategy (ms)
    regex_timeout_ms: int = 100
    embedding_timeout_ms: int = 3000
    llm_hybrid_timeout_ms: int = 5000
```

### 11.2 `EmbeddingExtractionConfig`

```python
@dataclass
class EmbeddingExtractionConfig:
    """Configuration for embedding-based extraction."""

    min_similarity: float = 0.5             # Minimum cosine similarity to include
    max_matches_per_phrase: int = 3         # Top-K matches per phrase
    max_phrases: int = 15                   # Max phrases to embed
    include_bigrams: bool = True            # Extract bigrams
    include_full_question: bool = True      # Also embed full question
    phrase_cache_size: int = 1000           # LRU cache entries for phrase embeddings
    use_vector_index: bool = True           # Use Neo4j vector index vs brute-force
```

### 11.3 `LLMHybridConfig`

```python
@dataclass
class LLMHybridConfig:
    """Configuration for LLM+Embedding hybrid extraction."""

    # LLM settings
    model: str = "gemini-2.5-flash"         # LLM model for extraction
    temperature: float = 0.1                # Low temperature for deterministic output
    max_output_tokens: int = 1024           # Max tokens in LLM response

    # Grounding settings
    grounding_threshold_strong: float = 0.7
    grounding_threshold_weak: float = 0.4
    ungrounded_confidence_penalty: float = 0.4

    # Confidence fusion weights
    llm_confidence_weight: float = 0.6
    embedding_confidence_weight: float = 0.4

    # Supplemental embedding discovery
    enable_supplemental: bool = True
    supplemental_min_similarity: float = 0.5

    # Parallel execution
    parallel_supplemental: bool = True      # Run supplemental in parallel with LLM
```

### 11.4 `VocabularyConfig`

```python
@dataclass
class VocabularyConfig:
    """Configuration for graph vocabulary management."""

    # Token budget
    token_budget: int = 2000                # Max tokens for vocabulary prompt

    # Cache settings
    cache_ttl_seconds: int = 3600           # 1 hour
    cache_max_entries: int = 10             # Max cached vocabularies (per role)

    # Popularity scoring weights
    usage_weight: float = 0.35
    relationship_weight: float = 0.30
    recency_weight: float = 0.20
    quality_weight: float = 0.15

    # Role boosting
    role_boost_factor: float = 0.3          # Max boost from role affinity

    # Tier limits (max entities per tier, 0 = unlimited)
    tier1_glossary_limit: int = 0           # Include all glossary terms
    tier2_metrics_limit: int = 0            # Include all metrics
    tier3_tables_limit: int = 50            # Top-50 tables
    tier4_dimensions_limit: int = 30        # Top-30 dimensions
    tier5_columns_limit: int = 20           # Top-20 columns
```

---

## 12. Performance Requirements

| Requirement | Regex | Embedding | LLM Hybrid |
|-------------|-------|-----------|------------|
| **P95 latency** | <10ms | <200ms | <800ms |
| **P99 latency** | <20ms | <500ms | <2000ms |
| **Timeout** | 100ms | 3000ms | 5000ms |
| **Cost per call** | $0 | ~$0.0001 | ~$0.002 |
| **External API calls** | 0 | 1 (embedding) | 2 (LLM + embedding) |
| **Min concepts per question** | 1 | 1 | 2 |
| **Max concepts per question** | 20 | 20 | 15 |

**Throughput targets:**
- Regex: 10,000+ extractions/second (CPU-bound)
- Embedding: 20-50 extractions/second (API-bound, parallelizable)
- LLM Hybrid: 5-10 extractions/second (API-bound, parallelizable)

---

## 13. New Files and Module Structure

```
knowledge_extraction/context/
├── extraction.py                   # MODIFIED — ConceptExtractor gains strategy param
├── extraction_strategies/          # NEW directory
│   ├── __init__.py
│   ├── base.py                     # ExtractionStrategy ABC, ExtractionResult
│   ├── regex_strategy.py           # RegexExtractionStrategy (wraps existing logic)
│   ├── embedding_strategy.py       # EmbeddingExtractionStrategy
│   ├── llm_hybrid_strategy.py      # LLMHybridExtractionStrategy
│   └── vocabulary.py               # GraphVocabularyCache, VocabularyConfig, popularity scoring
├── models.py                       # MODIFIED — BusinessConcept gets 4 new optional fields
├── generator.py                    # MODIFIED — passes extraction_strategy through
└── ...                             # All other files unchanged
```

---

## 14. End-to-End Example: All Three Strategies

**Question:** "How is our net dollar retention trending for enterprise customers?"

### 14.1 Regex Result

```python
[
    BusinessConcept(concept="net dollar retention", type=METRIC, confidence=0.95,
                    synonyms=["ndr", "net dollar retention", "dollar", "retention"],
                    extraction_source="regex"),
    BusinessConcept(concept="enterprise", type=FILTER, confidence=0.85,
                    synonyms=["enterprise"],
                    extraction_source="regex"),
    BusinessConcept(concept="customers", type=ENTITY, confidence=0.80,
                    synonyms=["customers"],
                    extraction_source="regex"),
]
# Intents: [TREND, FILTER]
# Time: 1.2ms
# Note: Caught "ndr" abbreviation expansion, found "enterprise" and "customers"
#        But missed "trending" → TREND (actually it DID catch this via intent detection)
#        Correct result, but limited synonyms for downstream matching
```

### 14.2 Embedding Result

```python
[
    BusinessConcept(concept="net dollar retention", type=METRIC, confidence=0.91,
                    matched_entity_id="glossary:net_dollar_retention",
                    grounding_score=0.94,
                    synonyms=["ndr", "dollar retention"],
                    extraction_source="embedding"),
    BusinessConcept(concept="retention rate", type=METRIC, confidence=0.78,
                    matched_entity_id="metric:retention_rate",
                    grounding_score=0.82,
                    synonyms=[],
                    extraction_source="embedding"),
    BusinessConcept(concept="customer", type=ENTITY, confidence=0.72,
                    matched_entity_id="semantic_model:customers",
                    grounding_score=0.76,
                    synonyms=[],
                    extraction_source="embedding"),
    BusinessConcept(concept="enterprise segment", type=DIMENSION, confidence=0.68,
                    matched_entity_id="dbt_dimension:segment",
                    grounding_score=0.71,
                    synonyms=[],
                    extraction_source="embedding"),
]
# Intents: [TREND, FILTER, AGGREGATE]  (regex-based intent detection + entity type inference)
# Time: 112ms
# Note: Found "retention_rate" metric via semantic similarity — regex missed this.
#        Also found the actual dbt_dimension for "segment" — more precise than regex.
#        But classified "enterprise segment" as DIMENSION not FILTER.
```

### 14.3 LLM Hybrid Result

```python
[
    BusinessConcept(concept="net dollar retention", type=METRIC, confidence=0.96,
                    matched_entity_id="glossary:net_dollar_retention",
                    grounding_score=0.94,
                    reasoning="NDR is a key SaaS metric measuring revenue retention from existing customers",
                    synonyms=["ndr", "dollar retention", "revenue retention"],
                    extraction_source="llm_hybrid"),
    BusinessConcept(concept="enterprise", type=FILTER, confidence=0.93,
                    matched_entity_id=None,
                    grounding_score=0.65,
                    reasoning="Filtering to enterprise-segment customers only, not a dimension to group by",
                    synonyms=["enterprise segment", "enterprise tier", "large accounts"],
                    extraction_source="llm_hybrid"),
    BusinessConcept(concept="customers", type=ENTITY, confidence=0.88,
                    matched_entity_id="semantic_model:customers",
                    grounding_score=0.82,
                    reasoning="Primary business entity — the 'who' in this question",
                    synonyms=["accounts", "clients", "subscribers"],
                    extraction_source="llm_hybrid"),
    BusinessConcept(concept="trending", type=TEMPORAL, confidence=0.85,
                    matched_entity_id=None,
                    grounding_score=0.35,
                    reasoning="'Trending' implies time-series analysis, not a specific time period. "
                              "Maps to a TREND intent, not a temporal filter.",
                    synonyms=["over time", "time series", "historical"],
                    extraction_source="llm_hybrid"),
]
# Intents: [TREND, FILTER, AGGREGATE]
# Time: 387ms
# Note: Correctly classified "enterprise" as FILTER (not DIMENSION) with reasoning.
#        Identified "trending" as intent rather than a concept.
#        Rich synonyms for downstream matching.
#        "enterprise" is weakly grounded (0.65) — not a named entity in graph,
#        but correctly identified as a filter value.
```

---

## 15. Key Design Decisions

1. **Strategy pattern, not a replacement.** Regex stays as the baseline and fallback. New strategies add capability without removing the proven fast path.

2. **Same output type.** All strategies produce `List[BusinessConcept]` + `List[IntentType]`. Steps 2-7 don't know or care which strategy ran. This is the critical constraint that keeps the change contained.

3. **Phrase-level embedding, not just full-question.** Embedding the full question alone finds broadly similar entities but misses specific concept decomposition. Individual phrase embeddings (keywords + bigrams) find precise matches. Both are needed.

4. **Vocabulary is tiered by entity type, ranked by popularity within tiers.** Glossary terms and metrics are always included (they're the business vocabulary, typically <150 entities). Tables, dimensions, and columns are ranked by usage frequency and relationship density, with role-based boosting. This handles growth from 417 to 10,000+ entities gracefully.

5. **LLM grounding via embedding verification.** The LLM's extraction is verified against the graph using embedding similarity. High similarity = concept exists in graph. Low similarity = potential hallucination. This is the key insight that makes LLM extraction reliable for a structured domain.

6. **Confidence fusion, not max/min.** `0.6×LLM + 0.4×embedding` gives the LLM's semantic understanding more weight while letting the graph verification moderate overconfidence. The weights are configurable.

7. **Parallel execution where possible.** LLM call and supplemental embedding search run in parallel via `asyncio.gather()`. Embedding verification runs after LLM output (it needs the concepts to verify). Total latency is dominated by the LLM call, not the sum of all steps.

8. **Silent fallback with diagnostics.** The caller doesn't need to handle fallback logic — it's internal. But the response metadata documents exactly which strategy ran and why, enabling monitoring and tuning.

9. **Neo4j vector index for production.** Brute-force cosine similarity works for 417 entities but won't scale. The Neo4j vector index provides O(log n) approximate nearest neighbor search. The embedding strategy should use the vector index when available, falling back to brute-force when not.

10. **Vocabulary cache is role-aware.** A Sales user and a Finance user get different vocabularies (same glossary terms but differently ranked tables and dimensions). Cache key includes role. With 6 roles × 1 budget = 6 cache entries — trivial memory cost.
