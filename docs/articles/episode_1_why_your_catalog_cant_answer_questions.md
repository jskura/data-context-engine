# Why Your Data Catalog Can't Answer Questions

A Finance analyst types: "What's our ARR by customer segment?"

Our data catalog knows what tables exist. It knows `fct_arr` has 8 columns, lives in the `analytics` dataset, was last refreshed Tuesday. It knows the glossary entry for "Annual Recurring Revenue" says **"Always use fct_arr, NOT mrr × 12."** It knows `dim_customers` has a `segment` column.

It knows all of this. It cannot put it together.

The catalog can't tell you that `fct_arr` is the right table for this question. It can't tell you that `fct_mrr` is wrong despite having "revenue" in its lineage. It can't tell you that `fct_arr.customer_id = dim_customers.customer_id` is the join you need — and that this specific join has been used 847 times in the last quarter. It definitely can't tell you that the Finance analyst should see `is_refunded = false` as a default filter while a Sales analyst asking the same question should get `is_closed_won = true` on a completely different table.

The catalog stores metadata. It doesn't assemble context.

## The gap

Every data team I've worked with has some version of the same complaint. You have a catalog with 400+ entities, documented, tagged, owned. An analyst still Slacks you: "which revenue table should I use?"

Our dbt project has six tables with "revenue" in the name: `fct_revenue`, `fct_mrr`, `fct_arr`, `fct_net_revenue`, `int_revenue__pivoted`, `rpt_revenue_waterfall`. Three of them can answer "what's our revenue?" and the correct one depends on who's asking and what they mean by "revenue."

The catalog lists all six. It has no opinion on which one you should use.

That gap has a name. Atlan calls it the "context graph" problem. Gartner brought back their Metadata Management Magic Quadrant in 2025 after a five-year pause — partly because the industry realized static catalogs aren't enough. Alation has been mining query logs for behavioral signals for years. Everyone's circling the same hole.

## What we built

We built a knowledge graph on top of our existing metadata. Not a replacement for the catalog — an enrichment layer that connects what the catalog already knows into something traversable.

### The graph

Six extraction plugins pull metadata from BigQuery, dbt, Dataform, and Dataplex (catalog entries, lineage, and glossary). Each plugin yields entities and relationships into a shared Neo4j graph. After extraction, three post-processing passes run:

1. **Entity resolution** — blocking (candidate pairs by dataset/table name) → matching (name similarity + structural overlap) → linking (SAME_AS edges with confidence scores). Link, not merge — each source system keeps its own entity. A `BigQueryDbtRule` matches BigQuery tables to dbt models. A `BigQueryDataplexRule` matches tables to Dataplex catalog entries. Column resolution runs as Cypher post-processing, matching columns by name across SAME_AS-linked parent tables.

2. **Relationship discovery** — structural analysis (foreign keys, naming conventions), co-occurrence from query logs (`QUERIED_TOGETHER`), materialized join paths (`JOINED_ON` with frequency and confidence), substitution patterns. This is where most of the density comes from — we end up with 40+ relationship types, not just `DEPENDS_ON` and `HAS_COLUMN`.

3. **Tag propagation** — transformation-aware rules that propagate governance tags along lineage edges. More on this in Episode 2.

Result: 417 entities, 900+ relationships, 117 SAME_AS links (91 column-level, 15 catalog-to-table, 11 dbt-source-to-table). The same `customer` entity that exists as three disconnected rows in three catalogs is now one traversable cluster.

### The search agent

A graph is useless if you can't search it for the right context. We built Context Search — a Gemini 2.5 Flash agent (via [Google ADK](https://google.github.io/adk-docs/)) with 10 graph tools:

```
search_tables          — keyword search over tables
search_entities        — search across all entity types (tables, columns, glossary terms, metrics)
find_similar_entities  — vector embedding similarity (DualEmbeddingEngine over Neo4j)
resolve_business_term  — glossary lookup with role-based disambiguation
get_table_columns      — full schema for a specific table
discover_joins         — JOINED_ON + QUERIED_TOGETHER edges from query history
find_graph_path        — shortest path between any two entities (PathDiscoveryEngine)
browse_glossary        — search business glossary
get_example_queries    — historical SQL using these tables
get_sql_guidance       — metric expressions, common WHERE patterns
```

The tools are HTTP calls to our Graph API. The agent doesn't touch Neo4j directly — it queries the same REST endpoints a human would use in the Explorer UI.

For "What's our ARR by customer segment?" the agent's first turn fires three calls in parallel:

- `search_tables("ARR")` — finds `fct_arr`, `fct_mrr`, `fct_net_revenue`
- `browse_glossary("ARR")` — returns "Annual Recurring Revenue: Always use fct_arr, NOT mrr × 12"
- `resolve_business_term("ARR", role="finance")` — resolves to `fct_arr` with Finance-specific context

The glossary says "Always use fct_arr." The agent reads that and picks `fct_arr`. Second turn: `get_table_columns("fct_arr")`, `discover_joins("fct_arr")`, and `get_sql_guidance("fct_arr")` in parallel. It finds the join to `dim_customers` on `customer_id`, the metric expression `SUM(arr_amount)`, and the Finance filter suggestion `is_refunded = false`. Third turn: structured output.

The agent returns structured JSON via ADK's `output_schema`:

```python
class ContextSearchResultSchema(BaseModel):
    tables: List[SearchTableSchema]        # entity_id, name, columns, relevance_reasoning
    joins: List[SearchJoinSchema]          # from_table, to_table, join_condition
    concepts: List[SearchConceptSchema]    # concept, resolved_entity_id, definition
    example_queries: List[ExampleQuerySchema]
    sql_guidance: Dict[str, str]
    confidence: float
    reasoning: str                         # agent explains its choices
```

Simple questions ("show me customers") take 2-3 tool calls. Complex ones ("what is the revenue impact of churn on enterprise accounts by region this quarter") take 10-15 with backtracking. The agent adapts its search depth to the question — something a static catalog fundamentally can't do.

### Why an agent and not an algorithm?

We considered building a fixed retrieval pipeline — extract concepts with regex, traverse the graph in a predetermined order, score results with numeric thresholds. The problem: that approach can't read.

When the glossary says "Always use fct_arr, NOT mrr × 12," a scoring threshold can't follow that instruction. It sees numbers, applies cutoffs, and might drop the right table because `"annual recurring revenue"` isn't a substring of `"fct_arr"`. An agent reads the glossary entry and does what it says.

When a question is vague — "How are we performing?" — an algorithm needs explicit concept matches to find anything. An agent can reason about role context: a Data team member probably wants usage metrics, an Executive wants ARR and churn.

The trade-off is latency and cost. The agent uses a fast Gemini model and we stream results via SSE, but it's still slower than a hardcoded lookup. For our use case — assembling context for downstream SQL generation or human consumption — a few seconds of reasoning beats a fast wrong answer.

## What "context" actually means

Not metadata. Not a semantic layer. Context is the subset of your knowledge graph that answers a particular question for a particular person.

For "What's our ARR by customer segment?" from a Finance analyst:

- **Tables:** `fct_arr` (primary), `dim_customers` (for segment)
- **Columns:** `arr_amount`, `customer_id`, `segment` — not all 47 columns across those tables
- **Joins:** `fct_arr.customer_id = dim_customers.customer_id` — materialized as a `JOINED_ON` edge with frequency from query log analysis
- **Metrics:** `total_arr: SUM(arr_amount)` — stored as a metric entity with the SQL expression
- **Business rules:** "Always use fct_arr, NOT mrr × 12" — from the glossary term's description
- **Filter suggestion:** `is_refunded = false` — because the user's role is Finance

The role-based part is worth explaining. We built a scorer with regex patterns per role:

```python
RoleType.FINANCE: [
    re.compile(r"(?i)(revenue|invoice|charge|billing|subscription|mrr|arr|...)")
]
# Boost: original_relevance * (1.0 + 0.5 * role_score)
```

When the agent calls `resolve_business_term("ARR", role="finance")`, Finance-relevant tables get boosted. A Sales analyst asking the same question gets different tables surfaced first. Same words, different context, different correct answer.

A static semantic layer (dbt metrics, LookML, Snowflake's Cortex Analyst YAML) can give you metrics and some joins. But it only covers what someone explicitly defined. The join frequency, the role-based filter, the glossary warning — those come from a graph that combines structural metadata with behavioral signals. And the semantic layer can live in the graph too — dbt metric definitions are extracted as entities just like everything else.

## What the industry calls this

I should be honest about what's new and what isn't.

**Not new:** Knowledge graphs for metadata. Every modern catalog does this — DataHub, Atlan, Collibra, data.world. Entity resolution across systems. Lineage graphs. Semantic search. All established.

**Not new but less common:** Materializing usage patterns as traversable graph edges. Alation computes popularity and join patterns from query logs, but stores them as scores and rankings. We store `JOINED_ON` and `QUERIED_TOGETHER` as first-class Neo4j relationship types with frequency and confidence. That makes them traversable — you can walk from a concept to a table through behavioral paths, not just structural ones.

**Genuinely less common:** Using an LLM agent to dynamically search a metadata graph instead of running a fixed retrieval pipeline. Most NL2SQL systems use static semantic layers or embedding-based retrieval. Academic benchmarks (Spider, BIRD) treat schemas as flat lists. Giving an agent 10 graph tools and letting it figure out the search strategy per question — that's a different approach.

**Novel (as far as I can tell):** Evaluating context quality independently of SQL accuracy. Every NL2SQL benchmark measures end-to-end: question in, SQL out, check the answer. Nobody measures whether the system selected the right tables, found the right joins, included the right definitions. We do — table F1, concept F1, column F1, join coverage, semantic coverage. More on that in Episode 3.

## The punchline

The catalog had all the metadata we needed. It had the glossary term, the table descriptions, the column types, the lineage. What it didn't have was a way to connect those pieces into an answer.

The graph gives us connections. The agent gives us search. Together they turn "What's our ARR by customer segment?" from a Slack message to the data team into a structured context package — right tables, right columns, right joins, right filters, right business rules — assembled in a few seconds.

The hard part wasn't any single component. It was getting them to work together: extraction plugins that yield into a shared graph, entity resolution that bridges systems without merging them, relationship discovery that materializes usage patterns, and an agent that can read what the graph contains and reason about what matters.

Next: what happens to PII after a hash, why "it's just regex" is sometimes the right answer, and how 117 SAME_AS links turn three disconnected catalogs into something useful.

---

*This is Episode 1 of a 3-part series on building a context graph for data infrastructure. The code is at [github.com/jskura/data-context-engine](https://github.com/jskura/data-context-engine).*
