# Context Package Building — Product Requirements Document

**Status:** Superseded — replaced by Context Search agent (SUPER_SEARCH_PRD.md)
**Last Updated:** 2026-02-11
**Scope:** Documents the complete process of building a `ContextPackage` from a natural language question, covering concept extraction, graph traversal, packaging, formatting, and delivery via API. Covers all files in `knowledge_extraction/context/`.

---

## 1. Executive Summary

The Context Package Building system transforms a natural language question into a structured, LLM-ready context package containing everything needed to generate accurate SQL. It implements a 7-step pipeline that progressively resolves business concepts through four graph layers (Business → Semantic → Logical → Physical), assembles join paths, applies role-based personalization, and packages the result with multi-format output support.

The system produces a `ContextPackage` — a ~128K token structured artifact containing recommended tables with typed columns, metric definitions with SQL snippets, join conditions, example queries, business glossary mappings, and a pre-formatted prompt string. Three provider-specific formatters (Google CA, OpenAI, Anthropic) reshape this package for different LLM consumption patterns.

---

## 2. Architecture Overview

### 2.1 Module Structure

```
knowledge_extraction/context/
├── __init__.py              # Public exports
├── generator.py             # ContextGenerator (orchestrator), ContextGeneratorFactory
├── extraction.py            # ConceptExtractor, KeywordExtractor
├── traversal.py             # GraphTraverser, TraversalResult, ExampleQueryFinder
├── packaging.py             # ContextPackager, PromptFormatter, PackagingConfig
├── subgraph.py              # SubgraphExtractor, ContextSubgraph, triple rendering
├── models.py                # All data models (17 dataclasses, 7 enums, 6 Pydantic models)
└── formatters/
    ├── __init__.py
    ├── google_ca.py         # GoogleCAFormatter
    ├── openai.py            # OpenAIFormatter
    └── anthropic.py         # AnthropicFormatter
```

### 2.2 Component Relationships

```
Natural Language Question
         │
         ▼
┌─────────────────────────────────────────────────────────────────┐
│                     ContextGenerator                            │
│  (orchestrator — coordinates all steps, manages cache & config) │
└────┬──────────┬────────────┬──────────────┬─────────────────────┘
     │          │            │              │
     ▼          ▼            ▼              ▼
 Step 1     Steps 2-6    Step 6.5        Step 7
 Concept    Graph        Role-Based      Packaging
 Extraction Traversal    Personalization
     │          │            │              │
     ▼          ▼            ▼              ▼
┌─────────┐ ┌──────────┐ ┌──────────┐ ┌──────────────┐
│ Concept │ │  Graph   │ │  Role    │ │  Context     │
│Extractor│ │Traverser │ │ Scorer   │ │  Packager    │
│         │ │          │ │          │ │              │
│ Keywords│ │ Neo4j    │ │ 6 roles  │ │ Subgraph     │
│ Intents │ │ Queries  │ │ scoring  │ │ Extractor    │
└─────────┘ └──────────┘ └──────────┘ │              │
                                       │ Prompt       │
                                       │ Formatter    │
                                       └──────┬───────┘
                                              │
                              ┌────────────────┼────────────────┐
                              ▼                ▼                ▼
                        ┌──────────┐    ┌──────────┐    ┌──────────┐
                        │ Google   │    │ OpenAI   │    │Anthropic │
                        │   CA     │    │Formatter │    │Formatter │
                        │Formatter │    │          │    │          │
                        └──────────┘    └──────────┘    └──────────┘
```

---

## 3. Step 1: Concept Extraction (`extraction.py`)

### 3.1 `ConceptExtractor`

Parses a natural language question into structured `BusinessConcept` objects using compiled regex patterns. No LLM calls — purely rule-based for deterministic, fast extraction.

**Extraction Pipeline:**
1. Run all pattern categories against the question in sequence
2. Track matched positions to prevent overlapping matches
3. Normalize extracted text (expand abbreviations, lowercase)
4. Deduplicate by concept name, keeping highest confidence
5. Sort by position in original question

### 3.2 Pattern Categories

| Category | Pattern Count | Confidence Range | Examples |
|----------|--------------|-----------------|----------|
| **Metrics** | 12 patterns | 0.80 – 0.95 | `revenue`, `SUM(amount)`, `mrr`, `win rate`, `churn rate` |
| **Dimensions** | 7 patterns | 0.75 – 0.85 | `by region`, `per customer`, `segment`, `industry` |
| **Filters** | 9 patterns | 0.70 – 0.90 | `active customers`, `enterprise`, `top 10`, `closed won` |
| **Temporal** | 7 patterns | 0.85 – 0.95 | `last month`, `in 2025`, `ytd`, `Q3`, `January` |
| **Entities** | 8 patterns | 0.75 – 0.80 | `customers`, `accounts`, `tickets`, `subscriptions` |

### 3.3 Abbreviation Expansion

18 SaaS-specific abbreviations are automatically expanded to full forms with synonym generation:

| Abbreviation | Expansion | Synonyms Generated |
|-------------|-----------|-------------------|
| `mrr` | monthly recurring revenue | mrr, monthly recurring revenue, monthly, recurring, revenue |
| `ndr` | net dollar retention | ndr, net dollar retention, dollar, retention |
| `csat` | customer satisfaction score | csat, customer satisfaction score, customer, satisfaction, score |
| `frt` | first response time | frt, first response time, first, response, time |

Synonyms enable broader matching in subsequent graph traversal steps — each form is searched independently.

### 3.4 Intent Detection

Detects 8 query intent types from keyword indicators:

| Intent | Indicators | Example Question |
|--------|-----------|-----------------|
| `AGGREGATE` | total, sum, count, average, how many | "How many customers do we have?" |
| `RANK` | top, bottom, highest, lowest, best, worst | "Top 10 customers by revenue" |
| `COMPARE` | compare, versus, vs, difference, growth | "Revenue growth year over year" |
| `TREND` | trend, over time, monthly, daily | "Monthly revenue trend" |
| `GROUP` | by, per, for each, breakdown | "Revenue by region" |
| `FILTER` | where, only, just, for, excluding | "Only active customers" |
| `JOIN` | (detected from multiple entity references) | — |
| `LOOKUP` | (default when no other intent detected) | "What is customer X?" |

### 3.5 `KeywordExtractor`

Fallback keyword extractor for cases where concept patterns don't match. Tokenizes text, removes 130+ English stop words, deduplicates while preserving order.

### 3.6 Output: `BusinessConcept`

```python
@dataclass
class BusinessConcept:
    concept: str           # Normalized concept text (e.g., "monthly recurring revenue")
    original_text: str     # Original text from question (e.g., "MRR")
    position: int          # Character position in question
    type: ConceptType      # METRIC | DIMENSION | ENTITY | FILTER | TEMPORAL
    synonyms: List[str]    # All searchable forms
    confidence: float      # 0.0 – 1.0
```

---

## 4. Steps 2-6: Graph Traversal (`traversal.py`)

The `GraphTraverser` executes steps 2 through 6, progressively traversing from Business Layer down to Physical Layer. Each step's output feeds the next. Full details are in the companion [Graph Traversal PRD](./GRAPH_TRAVERSAL_PRD.md); this section documents the traversal from the packaging perspective.

### 4.1 `TraversalResult`

The intermediate data structure that carries all traversal output into packaging:

```python
@dataclass
class TraversalResult:
    glossary_matches: List[GlossaryTermMatch]         # Step 2 output
    semantic_mappings: List[SemanticMapping]           # Step 3 output
    recommended_tables: List[TableRecommendation]      # Step 5 output
    join_paths: List[JoinPath]                         # Step 6 output
    metric_definitions: List[MetricDefinition]         # Step 3.5 output
    saved_queries: List[SavedQueryInfo]                # Step 3.5 output
    layers_traversed: List[str]                        # ["business", "semantic", "logical", "physical"]
    total_nodes_visited: int
    traversal_time_ms: float
    embedding_discovery: Optional[Dict[str, Any]]      # Populated by ContextGenerator
```

### 4.2 Step Output Summary

| Step | Layer | Output Type | Key Fields |
|------|-------|-------------|------------|
| 2 | Business | `GlossaryTermMatch` | term_id, term_name, definition, match_type (exact/synonym/fuzzy), match_confidence, sql_expression, discovery_source |
| 3 | Semantic | `SemanticMapping` | concept→glossary_term→sql_expression→column_references→model_references, confidence, discovery_source |
| 3.5 | Semantic | `MetricDefinition` | measures (with agg, expr, column_id), dimensions, filters, sql_snippet, metric_type |
| 3.5 | Semantic | `SavedQueryInfo` | metrics, group_by, where clauses |
| 4-5 | Logical→Physical | `TableRecommendation` | canonical_id, name, columns (with roles), relevance_score, relevance_reason, discovery_source |
| 5.5 | Physical | Column roles | DIMENSION, MEASURE, KEY, TEMPORAL, ATTRIBUTE |
| 6 | Cross-table | `JoinPath` | tables, conditions (left_column, right_column, join_type, confidence, source) |

---

## 5. Step 6.5: Role-Based Personalization (`generator.py`)

Applied by `ContextGenerator` between traversal and packaging. Uses `RoleScorer` from the personalization module.

### 5.1 Personalization Operations

| Operation | Method | Effect |
|-----------|--------|--------|
| **Table relevance adjustment** | `RoleScorer.adjust_relevance()` | Adjusts table relevance scores based on role scoring; re-sorts table list |
| **Metric scoring** | `_score_metrics_by_role()` | Boosts metrics matching role name patterns (e.g., Sales role → revenue metrics) |
| **Join path boosting** | `_boost_join_paths_by_role()` | Paths connecting role-relevant tables get 15% confidence boost |
| **Role-specific filters** | `_populate_role_filters()` | Injects default WHERE clauses based on role |

### 5.2 Role-Default Filters

| Role | Table Pattern | Default Filter |
|------|--------------|----------------|
| Sales | order, deal, opportunity | `is_closed_won = true`, `stage != 'Lost'` |
| Finance | order, invoice, payment, transaction | `is_refunded = false`, `status = 'paid'` |
| Executive | customer, account | `segment = 'Enterprise'` |
| Marketing | campaign, lead | `status = 'active'`, `is_qualified = true` |

### 5.3 Six Supported Roles

Sales, Marketing, Finance, Engineering, Data, Executive. Role is parsed from the `user_context.role` field via `RoleType.from_string()`.

---

## 6. Parallel Embedding Discovery (`generator.py`)

### 6.1 Execution Model

When an embedding engine is configured, graph traversal and embedding search run in parallel:

```python
traversal_result, embedding_result = await asyncio.gather(
    self._traverser.traverse(concepts=concepts, user_context=user_context),
    self._discover_via_embeddings(question),
)
```

### 6.2 Embedding Discovery Pipeline

1. `DualEmbeddingEngine.find_similar_by_text(question, min_similarity=0.4, limit=20)`
2. Categorize matches by entity type:
   - `glossary_term` → `GlossaryTermMatch` with `DiscoverySource.EMBEDDING`
   - `table`, `view`, `dbt_model`, `catalog_entry` → `TableRecommendation` with `DiscoverySource.EMBEDDING`
3. Hydrate embedding tables: fetch column details via `HAS_COLUMN` Cypher query
4. Merge with graph traversal results via `_merge_results()`

### 6.3 Merge Logic

| Scenario | Result |
|----------|--------|
| Entity found by graph traversal only | `DiscoverySource.KEYWORD` (unchanged) |
| Entity found by embeddings only | `DiscoverySource.EMBEDDING` (added to results) |
| Entity found by both | `DiscoverySource.HYBRID` + 10% confidence boost (`min(1.0, score * 1.1)`) |

After merging, tables are re-sorted by relevance score descending.

### 6.4 `EmbeddingDiscoveryResult`

```python
@dataclass
class EmbeddingDiscoveryResult:
    glossary_matches: List[GlossaryTermMatch]
    table_matches: List[TableRecommendation]
    raw_matches: List[Dict[str, Any]]
    search_time_ms: float
    total_candidates: int
    min_similarity_used: float  # Default 0.4
```

### 6.5 Graceful Degradation

- `embedding_engine` is `Optional` — pipeline works identically without it
- Embedding failures are caught and logged as warnings, never crash the pipeline
- Embedding metadata stored in `context_package.metadata` to avoid API breakage

---

## 7. Step 7: Context Packaging (`packaging.py`)

### 7.1 `ContextPackager`

Assembles the final `ContextPackage` from traversal results, example queries, and user context. This is the core output transformation step.

**Packaging Pipeline:**

```
TraversalResult + concepts + intents + examples + user_context
         │
         ▼
1. _prioritize_tables()        → Sort by relevance, limit to max_tables,
                                  limit columns per table, cap sample values
         │
         ▼
2. _process_examples()         → Convert example dicts to ExampleQuery objects,
                                  limit to max_examples
         │
         ▼
3. _calculate_confidence()     → Weighted confidence score from 4 factors
         │
         ▼
4. _generate_warnings()        → Detect issues: unmapped concepts, missing joins,
                                  low quality tables, low confidence
         │
         ▼
5. _generate_alternatives()    → Extract alternative join paths
         │
         ▼
6. _build_sql_guidance()       → Assemble structured SQL generation hints:
                                  metric_expressions, recommended_aggregations,
                                  recommended_filters, business_rules, grain_hints
         │
         ▼
7. _mark_relevant_columns()    → Two-tier column classification (Phase B)
         │
         ▼
8. SubgraphExtractor.extract() → Build ContextSubgraph (Phase C)
   + render_triples()          → Human-readable graph triples
         │
         ▼
9. _generate_prompt_context()  → Formatted multi-section prompt string
         │
         ▼
10. Build metadata dict        → Processing time, layers traversed, nodes visited
         │
         ▼
ContextPackage assembled
```

### 7.2 Table Prioritization

`_prioritize_tables()` sorts and limits tables:

1. Sort by `(relevance_score, usage_frequency)` descending
2. Limit to `max_tables` (default 5)
3. For each table, limit columns to `max_columns_per_table` (default 30)
4. Column prioritization: PKs first, then FKs, then remaining columns
5. Cap sample values to `max_sample_values` (default 5) or strip entirely if `include_sample_values=False`

### 7.3 Confidence Calculation

Overall confidence is a weighted average of four factors:

| Factor | Weight | Calculation |
|--------|--------|-------------|
| **Concept extraction** | 20% | Average confidence of extracted concepts |
| **Semantic mapping** | 30% | `(mapped_concepts / total_concepts) × avg_mapping_confidence` |
| **Table relevance** | 30% | Average relevance score of recommended tables |
| **Join paths** | 20% | Average join path confidence; 1.0 if ≤1 table; 0.3 if multiple tables but no joins found |

**Confidence Levels:**
| Level | Range |
|-------|-------|
| `HIGH` | > 0.85 |
| `MEDIUM` | 0.60 – 0.85 |
| `LOW` | 0.40 – 0.60 |
| `UNCERTAIN` | < 0.40 |

### 7.4 Warning Generation

Up to 10 warnings generated from 4 categories:

| Category | Trigger | Example |
|----------|---------|---------|
| Low confidence | Overall confidence < 0.6 | "Low confidence (45%). Results may be unreliable." |
| Unmapped concepts | Concepts with no column_references | "Could not find columns for: revenue, churn" |
| Missing joins | Multiple tables but no join paths | "No join paths found between: fct_orders, dim_customers" |
| Low quality tables | table.quality_score < 0.7 | "Low quality tables: stg_raw_events" |

Per-table warnings are also included (max 2 per table).

### 7.5 SQL Guidance Assembly

`_build_sql_guidance()` creates structured SQL generation hints:

```python
{
    "metric_expressions": {"total_revenue": "SUM(amount)"},
    "recommended_aggregations": [
        {"column": "fct_orders.amount", "agg": "SUM", "alias": "sum_amount"}
    ],
    "recommended_filters": [
        {"table": "fct_orders", "condition": "is_closed_won = true"},
        {"metric": "revenue", "condition": "status = 'active'", "reason": "Default filter for revenue"}
    ],
    "business_rules": ["revenue = SUM(amount) WHERE status = 'active'"],
    "grain_hints": [
        {"table": "fct_orders", "grain": "One row per order line item"}
    ]
}
```

**Sources:**
- `metric_expressions` — from `MetricDefinition.sql_snippet`
- `recommended_aggregations` — from columns with `role=MEASURE` and `measure_agg`
- `recommended_filters` — from table `recommended_filters` + metric `filters` + role defaults
- `business_rules` — from glossary terms that have both `definition` and `sql_expression`
- `grain_hints` — from table descriptions containing "grain" or "one row per"

### 7.6 Column Relevance Marking (Phase B)

`_mark_relevant_columns()` implements two-tier column rendering to reduce prompt clutter. Each column is marked `is_relevant=True` if any of these rules match:

| Rule | Priority | Logic |
|------|----------|-------|
| 1. Concept match | Highest | Column name contains a concept term (or vice versa) |
| 2. Semantic role | High | Column has role other than ATTRIBUTE (MEASURE, DIMENSION, KEY, TEMPORAL) |
| 3. PK/FK | High | Column is marked as primary key or foreign key |
| 4. Join column | High | Column name appears in a join condition (ending in `_id`, `_key`, `_code`) |
| 5. Glossary match | Medium | Column name matches a glossary term name |

**Rendering:**
- Relevant columns → full detail (name, type, role annotation, description, sample values)
- Background columns → compact one-line list: `"Other columns: col1 (STRING), col2 (INT64), ..."`

Max relevant columns per table: 15 (configurable via `max_relevant_columns`).

---

## 8. Subgraph Extraction (Phase C) (`subgraph.py`)

### 8.1 Purpose

Captures relational structure (joins, column roles, metric computation paths) that would be lost in a flat table listing. Produces both a structured `ContextSubgraph` (for the API response) and human-readable graph triples (for the prompt).

### 8.2 `SubgraphExtractor.extract()`

Builds a subgraph from traversal results in 6 steps:

| Step | Action | Node Type | Edge Type |
|------|--------|-----------|-----------|
| 1 | Add table nodes | `table` | — |
| 2 | Add relevant column nodes (is_relevant=True only) | `column` | — |
| 3 | Add HAS_COLUMN edges | — | `HAS_COLUMN` |
| 4 | Add JOIN edges from join paths | — | `JOIN` |
| 5 | Add metric nodes | `metric` | — |
| 6 | Add COMPUTED_FROM edges (metric → measure columns) | — | `COMPUTED_FROM` |

Focus nodes: tables with `relevance_score >= 0.8`.

### 8.3 `ContextSubgraph` Model

```python
@dataclass
class ContextSubgraph:
    nodes: List[SubgraphNode]    # id, label, node_type, properties
    edges: List[SubgraphEdge]    # source_id, target_id, edge_type, label, confidence
    focus_node_ids: Set[str]     # High-relevance table IDs
```

### 8.4 Triple Rendering

`render_triples()` converts the subgraph to human-readable format for LLM prompts:

```
fct_orders --[HAS_COLUMN]--> customer_id [KEY]
fct_orders --[HAS_COLUMN]--> amount [MEASURE: SUM]
fct_orders --[JOIN: customer_id = customer_id]--> dim_customers
total_revenue (metric) --[COMPUTED_FROM]--> fct_orders.amount [SUM]
dim_customers --[HAS_COLUMN]--> segment [DIMENSION]
```

Edges are grouped by source node for readability. Node labels include role annotations (e.g., `[MEASURE: SUM]`, `[KEY]`, `[DIMENSION]`).

---

## 9. Prompt Context Generation (`packaging.py`)

### 9.1 Prompt Structure

`_generate_prompt_context()` assembles a multi-section markdown document. Sections are included only when data is available:

```markdown
# Question
What are our top customers by revenue?

# Detected Intents
aggregate, rank

# User Context
Role: Sales Analyst
Department: Sales

# Business Concepts
- revenue (metric): "revenue"
- customers (entity): "customers"

# Semantic Mappings
- revenue -> Total Revenue: Sum of all order amounts
  SQL: SUM(amount)

# Glossary Terms
- Total Revenue: Sum of all closed-won order amounts (SQL: SUM(amount))

# Metric Definitions
## total_revenue (simple metric)
Description: Total revenue from closed deals
SQL: SUM(amount)
Valid dimensions: order_date, customer_id, segment
Default filter: is_closed_won = true

# Schema Graph
fct_orders --[HAS_COLUMN]--> amount [MEASURE: SUM]
fct_orders --[JOIN: customer_id = customer_id]--> dim_customers
...

# Available Tables
## fct_orders
Description: One row per order line item
Relevance: 90% (via semantic model)
Quality: 95%
Discovered via: hybrid

Columns:
- customer_id (STRING) [KEY] — Foreign key to dim_customers
  Examples: CUST001, CUST002, CUST003
- amount (NUMERIC) [MEASURE: SUM] — Order amount in USD
- order_date (DATE) [TEMPORAL] — Date order was placed

Other columns: status (STRING), region (STRING), ...

## dim_customers
...

# Join Paths
## fct_orders <-> dim_customers
Confidence: 95%
- INNER JOIN ON customer_id = customer_id

# SQL Generation Guidance
## Aggregations
- For "total_revenue": use SUM(amount)
## Business Rules
- Total Revenue = SUM(amount)
## Filters
- fct_orders: is_closed_won = true
## Table Grain
- fct_orders: One row per order line item

# Warnings
- Low quality tables: stg_raw_events

# Similar Queries
## Example 1
Question: What is total revenue by customer segment?
```sql
SELECT segment, SUM(amount) as total_revenue
FROM fct_orders o JOIN dim_customers c ON o.customer_id = c.customer_id
WHERE is_closed_won = true
GROUP BY segment
ORDER BY total_revenue DESC
```
(Verified)

# Query Templates
## revenue_by_segment
Description: Revenue broken down by customer segment
Metrics: total_revenue
Group by: segment
Filter: is_closed_won = true
```

### 9.2 Section Order

1. Question
2. Detected Intents
3. User Context (role, department, implicit filters)
4. Business Concepts (type, original text)
5. Semantic Mappings (concept → term → SQL)
6. Glossary Terms (definition + SQL expression)
7. Metric Definitions (type, SQL snippet, dimensions, filters, expression)
8. Schema Graph (triples — Phase C, before tables)
9. Available Tables (two-tier columns with role annotations)
10. Join Paths (conditions, confidence)
11. SQL Generation Guidance (aggregations, business rules, filters, grain)
12. Warnings
13. Similar Queries (verified examples with SQL)
14. Query Templates (saved queries)

---

## 10. The `ContextPackage` — Final Output

### 10.1 Data Structure

```python
@dataclass
class ContextPackage:
    # Core
    question: str                                    # Original NL question
    confidence: float                                # 0.0 – 1.0 overall
    confidence_level: ConfidenceLevel                # HIGH / MEDIUM / LOW / UNCERTAIN

    # From extraction (Step 1)
    business_concepts: List[BusinessConcept]          # Extracted concepts with types
    intents: List[IntentType]                         # Detected query intents

    # From traversal (Steps 2-6)
    semantic_mappings: List[SemanticMapping]           # Concept → column/model mappings
    recommended_tables: List[TableRecommendation]      # Tables with typed columns
    join_paths: List[JoinPath]                         # Join conditions between tables
    metric_definitions: List[MetricDefinition]         # Resolved metrics with SQL
    saved_queries: List[SavedQueryInfo]                # Pre-built query templates

    # From packaging (Step 7)
    prompt_context: str                                # Formatted prompt string (primary output)
    example_queries: List[ExampleQuery]                # Similar past queries
    sql_guidance: Dict[str, Any]                       # Structured SQL hints
    warnings: List[str]                                # Quality/confidence warnings
    alternatives: List[Dict[str, Any]]                 # Alternative interpretations
    subgraph: Optional[Dict[str, Any]]                 # {nodes, edges, focus_node_ids}

    # Context
    user_context: Optional[UserContext]                # Role, department, filters
    metadata: Dict[str, Any]                           # Processing time, discovery stats
```

### 10.2 Serialization

- `to_dict()` — Recursive conversion to plain dicts (all nested dataclasses also converted)
- `to_json()` — JSON string with `indent=2` and `default=str` for datetime handling

### 10.3 Key Nested Models

**`TableRecommendation`:**
- `canonical_id`, `name`, `description`, `relevance_score`, `relevance_reason`
- `columns: List[ColumnInfo]` — each with `canonical_id`, `name`, `data_type`, `description`, `sample_values`, `role` (ColumnRole), `is_primary_key`, `is_foreign_key`, `measure_agg`, `measure_expr`, `is_relevant`
- `row_count`, `quality_score`, `usage_frequency`, `recommended_filters`, `warnings`
- `discovery_source: DiscoverySource` (KEYWORD / EMBEDDING / HYBRID)

**`MetricDefinition`:**
- `id`, `name`, `label`, `description`, `metric_type` (simple/derived/cumulative/ratio)
- `measures: List[MeasureInfo]` — each with `id`, `name`, `agg`, `expr`, `semantic_model`, `column_id`
- `dimensions: List[str]`, `filters: List[str]`
- `expression` (for derived metrics), `sql_snippet` (assembled SQL)
- `relevance_score`

**`JoinPath`:**
- `tables: List[str]` (canonical IDs), `table_names: List[str]`
- `conditions: List[JoinCondition]` — each with `left_column`, `right_column`, `left_column_name`, `right_column_name`, `join_type`, `confidence`, `source`
- `path_confidence`, `path_length`, `estimated_fanout`
- `alternative_paths`, `recommended`

**`SemanticMapping`:**
- `concept: BusinessConcept`, `glossary_term: Optional[GlossaryTermMatch]`
- `sql_expression`, `column_references: List[str]`, `model_references: List[str]`
- `calculation_notes`, `confidence`, `disambiguation: Dict[str, float]`
- `discovery_source: DiscoverySource`

---

## 11. Output Formatters (`formatters/`)

### 11.1 Formatter Registry

Formatters are registered on the `ContextGenerator` via `register_formatter(name, formatter)` and selected by the `output_format` request parameter. All formatters extend `PromptFormatter`.

| Name | Class | Output Shape |
|------|-------|-------------|
| `standard` | `PromptFormatter` | `{prompt, metadata}` |
| `google_ca` | `GoogleCAFormatter` | `{dataSource, semanticModel, conversationalSamples, businessRules, metadata}` |
| `openai` | `OpenAIFormatter` | `{system_prompt, tools, context_message, metadata}` |
| `anthropic` | `AnthropicFormatter` | `{system_prompt, user_prompt, tools, metadata}` |

### 11.2 Standard Formatter (`PromptFormatter`)

Base formatter with three output methods:

| Method | Output |
|--------|--------|
| `format(context)` | `{prompt: str, metadata: {confidence, tables, warnings}}` |
| `format_schema_only(context)` | `{tables: [{name, description, columns}]}` — minimal schema |
| `format_for_sql_generation(context)` | Single prompt string optimized for SQL generation |

### 11.3 Google Conversational Analytics (`GoogleCAFormatter`)

Produces the structure required by Google's Conversational Analytics API:

```json
{
    "dataSource": {
        "tables": [
            {
                "name": "fct_orders",
                "description": "...",
                "columns": [{"name": "amount", "dataType": "FLOAT", "description": "..."}],
                "primaryKey": ["order_id"],
                "foreignKeys": [{"column": "customer_id", "references": "dim_customers.id"}],
                "approximateRowCount": 1500000
            }
        ],
        "relationships": [
            {
                "type": "foreignKey",
                "from": {"table": "fct_orders", "column": "customer_id"},
                "to": {"table": "dim_customers", "column": "customer_id"},
                "joinType": "INNER",
                "confidence": 0.95
            }
        ]
    },
    "semanticModel": {
        "metrics": [{"name": "revenue", "displayName": "Revenue", "expression": "SUM(amount)"}],
        "dimensions": [{"name": "region", "columnReferences": ["..."]}],
        "businessTerms": [{"term": "Revenue", "definition": "...", "sqlExpression": "SUM(amount)"}]
    },
    "conversationalSamples": [
        {"question": "...", "query": "SELECT ...", "tables": [...], "verified": true}
    ],
    "businessRules": {
        "implicitFilters": [{"column": "region", "condition": "= 'US'", "reason": "User default"}],
        "accessRestrictions": [],
        "warnings": [{"type": "warning", "message": "..."}]
    }
}
```

**Data type mapping:** Maps 20+ SQL types to Google CA types (e.g., `INT64` → `INTEGER`, `FLOAT64` → `FLOAT`, `STRUCT` → `RECORD`).

### 11.4 OpenAI Formatter (`OpenAIFormatter`)

Produces output optimized for OpenAI's function calling and chat completion APIs:

- **System prompt:** Expert SQL analyst instructions + available table summary + business definitions + user context
- **Tools:** Two function definitions — `generate_sql` (with sql, explanation, tables_used, confidence) and `explore_schema` (with enum of available table names)
- **Context message:** Markdown-formatted schema with column tables, join paths, and examples
- **Additional methods:**
  - `format_as_messages()` → `List[Dict]` for chat completion API
  - `format_for_sql_generation()` → Condensed single prompt

### 11.5 Anthropic Formatter (`AnthropicFormatter`)

Produces XML-structured output optimized for Claude:

- **System prompt:** Expert SQL analyst instructions with numbered responsibilities
- **User prompt:** Full context in XML tags (`<question>`, `<database_schema>`, `<join_paths>`, `<business_definitions>`, `<example_queries>`, `<warnings>`, `<instructions>`)
- **Tools:** Single `generate_sql` tool with `input_schema` including `reasoning` field (leverages Claude's chain-of-thought)
- **Additional methods:**
  - `format_as_messages()` → Messages for Anthropic API
  - `get_system_prompt()` → System prompt separately (for Anthropic API system parameter)
  - `format_with_prefill()` → Messages with assistant prefill (e.g., "Let me analyze this step by step:")

---

## 12. API Interface (`generator.py`)

### 12.1 `ContextGenerator.generate()`

Primary entry point for programmatic use:

```python
async def generate(
    question: str,
    user_context: Optional[Dict[str, Any]] = None,
    max_tables: int = 10,
    max_examples: int = 5,
    include_sample_values: bool = True,
    output_format: str = "standard",
) -> ContextPackage
```

### 12.2 `ContextGenerator.generate_from_request()`

API entry point that wraps `generate()` with Pydantic request/response models:

**Request (`ContextGenerateRequest`):**

| Field | Type | Default | Description |
|-------|------|---------|-------------|
| `question` | str (3-2000 chars) | required | Natural language question |
| `user_context` | Dict | None | Role, department, permissions |
| `max_tables` | int (1-50) | 10 | Maximum recommended tables |
| `max_examples` | int (0-20) | 5 | Maximum example queries |
| `include_sample_values` | bool | True | Include column samples |
| `output_format` | str | "standard" | Formatter name |
| `enable_embeddings` | bool | True | Enable embedding discovery |

**Response (`ContextGenerateResponse`):**

| Field | Type | Description |
|-------|------|-------------|
| `success` | bool | Whether generation succeeded |
| `context` | Dict | Full ContextPackage as dict |
| `formatted_output` | Dict | Formatter-specific output |
| `errors` | List[str] | Error messages if failed |
| `processing_time_ms` | float | Total processing time |

### 12.3 Additional API Methods

| Method | Description |
|--------|-------------|
| `lookup_term(term, include_related, include_mappings)` | Glossary term lookup with related terms and column mappings |
| `validate_sql(sql, expected_tables, question)` | Validate SQL against graph — checks table existence, expected table usage, basic syntax |
| `get_example_queries(category, limit)` | Retrieve example queries grouped by category |
| `clear_cache()` | Clear the in-memory context cache |

### 12.4 Caching

Simple in-memory dict cache keyed by `MD5(question.lower().strip() + role + department + user_id)`. TTL controlled by `cache_ttl_seconds` (default 3600). No eviction policy beyond manual `clear_cache()`.

---

## 13. Factory Methods (`ContextGeneratorFactory`)

Pre-configured factory methods for common deployment targets:

| Method | Output Format | max_tables | max_examples | Special Config |
|--------|--------------|-----------|-------------|----------------|
| `create_default()` | standard | 5 | 5 | — |
| `create_for_google_ca()` | google_ca | 15 | 10 | Registers GoogleCAFormatter |
| `create_for_openai()` | openai | 10 | 5 | Registers OpenAIFormatter |
| `create_for_anthropic()` | anthropic | 10 | 5 | Registers AnthropicFormatter, detailed_prompt=True |

---

## 14. Configuration Summary

### 14.1 `ContextGeneratorConfig`

| Parameter | Default | Description |
|-----------|---------|-------------|
| `traversal_config` | TraversalConfig() | Traversal settings (see below) |
| `packaging_config` | PackagingConfig() | Packaging settings (see below) |
| `enable_caching` | True | Enable in-memory cache |
| `cache_ttl_seconds` | 3600 | Cache TTL |
| `max_processing_time` | 30.0s | Safety timeout |
| `default_output_format` | "standard" | Default formatter |
| `enable_embedding_discovery` | True | Enable parallel embedding search |
| `embedding_min_similarity` | 0.4 | Minimum cosine similarity |
| `embedding_max_results` | 20 | Max embedding matches |

### 14.2 `TraversalConfig`

| Parameter | Default | Description |
|-----------|---------|-------------|
| `fuzzy_match_threshold` | 0.6 | Minimum Levenshtein similarity |
| `max_results_per_layer` | 20 | Max entities per layer |
| `max_join_depth` | 5 | Max join path depth |
| `include_sample_values` | True | Include column samples |
| `max_sample_values` | 5 | Max samples per column |
| `min_relationship_confidence` | 0.5 | Min edge confidence |

### 14.3 `PackagingConfig`

| Parameter | Default | Description |
|-----------|---------|-------------|
| `max_tables` | 5 | Max tables in package |
| `max_columns_per_table` | 30 | Max columns per table |
| `max_examples` | 5 | Max example queries |
| `include_sample_values` | True | Include samples in output |
| `max_sample_values` | 5 | Max samples per column |
| `prune_columns` | True | Enable two-tier column rendering |
| `max_relevant_columns` | 15 | Max relevant columns per table |
| `show_background_columns` | True | Show compact list of non-relevant |
| `include_statistics` | True | Include column stats |
| `low_confidence_threshold` | 0.6 | Warning threshold |
| `detailed_prompt` | True | Generate detailed prompt |

---

## 15. End-to-End Data Flow

```
"What is our MRR by customer segment?"
         │
    ┌────▼─────────────────────────────────────────────────────┐
    │  Step 1: ConceptExtractor.extract()                      │
    │  → BusinessConcept("monthly recurring revenue", METRIC,  │
    │    synonyms=["mrr","monthly","recurring","revenue"], 0.95)│
    │  → BusinessConcept("customer", ENTITY, 0.8)              │
    │  → BusinessConcept("segment", DIMENSION, 0.8)            │
    │  → Intents: [AGGREGATE, GROUP]                           │
    └────┬─────────────────────────────────────────────────────┘
         │
    ┌────▼─────────────────────────────────────────────────────┐
    │  Steps 2-6: GraphTraverser.traverse()                    │
    │  ┌─ Step 2: Match glossary                               │
    │  │  "mrr" → exact match → GlossaryTermMatch              │
    │  │  "monthly recurring revenue" → synonym → same term     │
    │  │                                                        │
    │  ├─ Step 3: Semantic discovery                            │
    │  │  MRR term → DEFINES → semantic_model:revenue           │
    │  │  → child metrics, measures, dimensions                 │
    │  │                                                        │
    │  ├─ Step 3.5: Metric resolution                          │
    │  │  mrr metric → USES_MEASURE → mrr_amount (SUM, amount) │
    │  │  → sql_snippet: "SUM(amount)"                         │
    │  │  → dimensions: [month, customer_id, segment]          │
    │  │                                                        │
    │  ├─ Step 4-5: Logical → Physical                         │
    │  │  semantic_model:revenue → BASED_ON → dbt_model        │
    │  │  → MATERIALIZES_TO → bigquery:fct_subscriptions       │
    │  │  + HAS_COLUMN → all columns + SAME_AS merge           │
    │  │                                                        │
    │  ├─ Step 5.5: Column classification                      │
    │  │  subscription_id → KEY, amount → MEASURE: SUM         │
    │  │  month → TEMPORAL, segment → DIMENSION                │
    │  │                                                        │
    │  └─ Step 6: Join discovery                               │
    │     fct_subscriptions.customer_id = dim_customers.id      │
    │     (source: semantic_entity, confidence: 0.95)           │
    └────┬─────────────────────────────────────────────────────┘
         │  ║ PARALLEL
    ┌────▼──╨──────────────────────────────────────────────────┐
    │  Embedding Discovery (if enabled)                        │
    │  find_similar_by_text("What is our MRR by segment?")     │
    │  → fct_subscriptions (0.82) — already found → HYBRID     │
    │  → dim_products (0.51) — new, added with EMBEDDING       │
    │  Merge: fct_subscriptions gets 10% boost                 │
    └────┬─────────────────────────────────────────────────────┘
         │
    ┌────▼─────────────────────────────────────────────────────┐
    │  Step 6.5: Role Personalization (if role provided)        │
    │  Sales role → boost fct_subscriptions                    │
    │  → inject filter: is_closed_won = true                   │
    │  → boost join path confidence by 15%                     │
    └────┬─────────────────────────────────────────────────────┘
         │
    ┌────▼─────────────────────────────────────────────────────┐
    │  ExampleQueryFinder.find_similar_queries()               │
    │  → 3 similar past queries using those tables             │
    └────┬─────────────────────────────────────────────────────┘
         │
    ┌────▼─────────────────────────────────────────────────────┐
    │  Step 7: ContextPackager.package()                        │
    │  1. Prioritize tables (sort, limit)                      │
    │  2. Process examples                                      │
    │  3. Calculate confidence (0.87 → HIGH)                   │
    │  4. Generate warnings (none)                              │
    │  5. Build SQL guidance (SUM(amount), is_closed_won=true) │
    │  6. Mark relevant columns (8 of 25 columns)              │
    │  7. Extract subgraph + render triples                    │
    │  8. Generate prompt context (14 sections, ~2K tokens)    │
    │  9. Build metadata                                        │
    └────┬─────────────────────────────────────────────────────┘
         │
         ▼
    ContextPackage {
        question: "What is our MRR by customer segment?"
        confidence: 0.87
        confidence_level: HIGH
        business_concepts: [3 concepts]
        intents: [AGGREGATE, GROUP]
        semantic_mappings: [2 mappings]
        recommended_tables: [2 tables, 33 columns total, 8 relevant]
        join_paths: [1 path, 1 condition]
        metric_definitions: [1 metric with SQL snippet]
        sql_guidance: {metric_expressions, aggregations, filters, grain}
        subgraph: {5 nodes, 4 edges}
        prompt_context: "# Question\nWhat is our MRR by..."
        metadata: {processing_time_ms: 245, layers: 4, nodes: 47}
    }
```

---

## 16. Key Design Decisions

1. **Rule-based concept extraction** — No LLM calls in the extraction step. Regex patterns are deterministic, fast (~1ms), and tuned for SaaS analytics vocabulary. Abbreviation expansion with synonym generation ensures broad graph matching.

2. **Two-tier column rendering** (Phase B) — Only relevant columns get full detail; background columns get a compact one-line summary. Reduces prompt size by 40-60% without losing important context.

3. **Subgraph + triple rendering** (Phase C) — Graph structure (joins, metric computation, column roles) rendered as human-readable triples in the prompt, placed before the table listing so the LLM sees relational context first.

4. **Weighted confidence calculation** — Four-factor weighted average (concepts 20%, mappings 30%, tables 30%, joins 20%) provides a single confidence number that reflects overall context quality. The 30% weighting on semantic mapping catches unmapped concepts early.

5. **Provider-specific formatters** — Same `ContextPackage` reshaped for different LLM APIs. Google CA gets structured JSON with typed schemas. OpenAI gets function calling tools. Anthropic gets XML-structured prompts with a reasoning-first tool definition.

6. **Parallel embedding discovery** — Zero added latency via `asyncio.gather()`. Graceful degradation if embeddings unavailable. HYBRID marking with 10% boost rewards entities confirmed by both paths.

7. **SQL guidance assembly** — Structured hints extracted from metrics, column roles, glossary terms, and table descriptions. Provides aggregation expressions, business rules, default filters, and grain hints without the LLM needing to infer them.

8. **In-memory caching** — Simple dict cache keyed on question + user context hash. No distributed cache — appropriate for single-process deployment. Cache cleared on config changes or explicit `clear_cache()`.

9. **Formatter registry pattern** — Formatters registered by name, selected at request time. New formatters can be added without modifying the generator. Factory methods provide pre-configured instances for common targets.

10. **Separation of traversal and packaging** — `TraversalResult` is a clean intermediate between graph traversal and context packaging. This allows traversal logic to evolve independently from output formatting.
