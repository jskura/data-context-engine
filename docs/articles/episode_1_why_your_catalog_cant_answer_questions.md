# Why Your Data Catalog Can't Answer Questions

A few weeks ago I watched our context pipeline confidently return the wrong tables for "What's our ARR by customer segment?"

We have a table called `fct_arr`. The glossary entry for "Annual Recurring Revenue" says — in bold — **"Always use fct_arr, NOT mrr × 12."** The pipeline found that glossary entry. Matched it with confidence 1.0. It also found `fct_arr` through semantic discovery, through column search, through a Cypher synonym query.

Five separate signals, all pointing at the same table.

Then the scoring loop checked if `"annual recurring revenue"` is a substring of `"fct_arr"`. It's not. Score: 0.65. Below the cutoff. Dropped.

The system returned `fct_customer_health`, `fct_mrr`, and `fct_expansion` instead. All real tables. All wrong for this question.

I'm starting with this story because it captures everything I want to talk about in this series: building a metadata graph that assembles context for data questions, hitting the wall with a hardcoded pipeline, and replacing it with an agent that can actually reason.

## The problem isn't metadata. It's context.

Every data team I've worked with has some version of the same complaint. You have a catalog. It has 400+ entities, documented, tagged, owned. An analyst still Slacks you: "which revenue table should I use?"

The catalog can tell you what tables exist. It can tell you who owns them, when they were last updated, what columns they have. It cannot tell you which ones answer *this specific question* for *this specific person*.

That gap has a name. Atlan calls it the "context graph" problem. Gartner brought back their Metadata Management Magic Quadrant in 2025 after a five-year pause — partly because the industry realized static catalogs aren't enough. Alation has been mining query logs for behavioral signals for years. Everyone's circling the same hole.

## What breaks without context

Three things I've seen break. All from our own codebase, running against a real dbt project with 51 models across 4 source systems (BigQuery, dbt, Dataform, Dataplex).

### The search that picks wrong

Our original pipeline was a fixed 7-step algorithm: extract concepts → match glossary → find semantic definitions → resolve logical models → map physical tables → discover joins → package context. Every question ran all 7 steps in the same order with the same thresholds.

The table discovery step runs this Cypher:

```cypher
MATCH (t:Entity)
WHERE t.type IN ['table', 'view']
  AND any(name IN $names WHERE
      toLower(t.name) CONTAINS name
      OR any(tag IN t.tags WHERE toLower(tag) CONTAINS name)
      OR any(alias IN coalesce(t.search_aliases, []) WHERE alias CONTAINS name)
  )
OPTIONAL MATCH (t)-[r_col]->(c:Entity)
WHERE type(r_col) CONTAINS 'HAS_COLUMN' AND c.type = 'column'
RETURN t.id, t.name, t.description, collect({id: c.id, name: c.name, ...}) as columns
```

The `$names` parameter includes synonyms — `["annual recurring revenue", "arr", "customer", "segment"]`. So Cypher finds `fct_arr` via the "arr" synonym. Good. But then the Python scoring loop only checked the canonical concept name:

```python
for c in concepts:
    cword = c.concept.lower()  # "annual recurring revenue"
    if cword not in table_name_lower:  # not in "fct_arr" → True
        continue  # fct_arr never scored as metric table
```

The Cypher used synonyms to find. The Python used only the canonical name to score. `fct_arr` got a default 0.65 instead of the 0.90 it deserved as a metric table match.

Then packaging applied three sequential cutoffs:

1. **`max_tables = 5`** — hard limit, top 5 only
2. **Noise cut** — drop anything below 60% of top score
3. **Gap cut** — if consecutive scores drop by >18% (`curr / prev < 0.82`), cut there
4. **Relative-to-top** — drop anything below 85% of top score (with a `dim_*` exemption for bridge tables)

At 0.65, `fct_arr` fell below the gap cut. Gone.

Here's the full trace:

| Step | What happened | Result |
|------|--------------|--------|
| Concept extraction | Regex patterns match "ARR" | 3 concepts: "annual recurring revenue" (0.95), "customer" (0.85), "segment" (0.80) |
| Glossary matching | Exact match on "Annual Recurring Revenue" | Confidence 1.0, DEFINES → `fct_arr` |
| Semantic discovery | SAME_AS bridge from dbt model | `fct_arr` found via semantic_model |
| Column search | Looking for "arr" in column names | Skipped — `min_len=4`, "arr" is 3 characters |
| Table scoring | `"annual recurring revenue" in "fct_arr"` | `False`. Score: 0.65 |
| Reranking (5-component) | base=0.65, semantic=0.0, multi_source=0.3, coverage=0.33, join=0.4 | Composite: 0.39 — still low |
| Packaging | Gap cut at 0.82 ratio | `fct_arr` pruned, final: `fct_customer_health`, `fct_mrr`, `fct_expansion`, `dim_customers`, `dim_accounts` |

Five discovery paths found the right table. A string comparison, a character-length minimum, and three cascading cutoffs dropped it.

### The duplicate nobody catches

Our dbt project has six tables with "revenue" in the name: `fct_revenue`, `fct_mrr`, `fct_arr`, `fct_net_revenue`, `int_revenue__pivoted`, `rpt_revenue_waterfall`. Three of them can answer "what's our revenue?" and the correct one depends entirely on context.

Without entity resolution across systems, you don't even know that `bigquery:stripe.customers`, `dbt:stg_stripe__customers`, and `dataplex:entries/stripe_customers` are the same thing. Our graph has 117 SAME_AS links — 91 at column level, 15 catalog-to-table, 11 dbt-source-to-table. Each one is a bridge between systems that would otherwise be disconnected silos.

Entity resolution runs as a post-extraction pipeline: blocking (candidate pairs by dataset/table name) → matching (name similarity + structural overlap) → linking (SAME_AS edges with confidence scores). We chose link-not-merge — each source system keeps its own entity, connected by typed edges. A `BigQueryDbtRule` matches BigQuery tables to dbt models. A `BigQueryDataplexRule` matches tables to Dataplex catalog entries. Column resolution runs separately as Cypher-based post-processing, matching columns by name across SAME_AS-linked parent tables.

Two teams can build equivalent models from the same sources without realizing the other exists. A catalog shows both as separate entries. A graph connected by SAME_AS links shows they share lineage.

### PII that survives a hash

`customer_email` gets tagged as PII. It flows through a staging model that hashes it. Downstream, your catalog either copies the PII tag (over-restricting access to anonymized data) or doesn't propagate at all (under-governing a column that still carries indirect identifiers). Most tools do one or the other. Neither is correct.

This isn't a metadata problem. It's a *transformation-aware governance* problem, and it requires understanding what the pipeline did to the data — not just that data flowed from A to B. More on this in Episode 2.

## What "context" actually means

Not metadata. Not a semantic layer. Context is the subset of your knowledge graph that answers a particular question for a particular person.

For "What's our ARR by customer segment?" from a Finance analyst, context is:

- **Tables:** `fct_arr` (primary), `dim_customers` (for segment), maybe `fct_mrr` (related)
- **Columns:** `arr_amount`, `customer_id`, `segment` — not all 47 columns across those tables
- **Joins:** `fct_arr.customer_id = dim_customers.customer_id` — materialized as a `JOINED_ON` edge with frequency and confidence from query log analysis
- **Metrics:** `total_arr: SUM(arr_amount)` — stored as a metric entity with SQL expression
- **Business rules:** "Always use fct_arr, NOT mrr × 12" — from the glossary term's description
- **Filter suggestion:** `is_refunded = false` — injected because the user's role is Finance

That last point matters. A Sales analyst asking the same question gets `gross_bookings` from `fct_orders` with `is_closed_won = true`. The role scorer applies a 50% relevance boost via regex pattern matching:

```python
RoleType.FINANCE: [
    re.compile(r"(?i)(revenue|invoice|charge|billing|subscription|mrr|arr|...)")
]
# Boost: original_relevance * (1.0 + 0.5 * role_score)
# fct_arr for Finance: 0.85 * 1.5 = 1.27 → capped at 1.0
```

Same words, different context, different correct answer. A static semantic layer (dbt metrics, LookML, Snowflake's Cortex Analyst YAML) can give you metrics and some joins. But it only covers what someone explicitly defined. The join frequency, the role-based filter, the glossary warning — those come from a graph that combines structural metadata with behavioral signals.

## From pipeline to agent

The ARR bug was the last straw. We had a 7-step pipeline that found the right answer five different ways and still dropped it. We patched the synonym gap, tuned the reranking weights (`base: 0.40, semantic: 0.25, multi_source: 0.10, coverage: 0.15, join: 0.10`), adjusted the gap cut from 0.75 to 0.82, added a dimension-table exemption. Composite score reached 0.875 across our 40-question eval set. Then it stopped improving.

The problem was structural. Three things a fixed pipeline can't do:

1. **Backtrack.** If table scoring drops `fct_arr`, there's no way to re-evaluate using the glossary evidence from step 2. The pipeline is forward-only.
2. **Adapt depth to complexity.** "Show me customers" and "what is the revenue impact of churn on enterprise accounts by region this quarter" both run the same 7 steps.
3. **Read and reason.** When the glossary says "Always use fct_arr," a scoring threshold can't follow that instruction. It just sees numbers.

So we replaced it. Context Search is a Gemini 2.5 Flash agent (via [Google ADK](https://google.github.io/adk-docs/)) with 10 graph tools:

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

Same graph. Same Neo4j. Same 417 entities and 900+ relationships. The tools are HTTP calls to the existing Graph API — the agent doesn't touch the database directly.

The runner uses an async Task + Queue pattern for SSE streaming:

```python
async def run_stream(self, question, user_role, ...):
    queue: asyncio.Queue[SSEEvent | None] = asyncio.Queue()

    async def _run_agent():
        async for event in search_runner.run_async(
            user_id="context_search_user",
            session_id=session.id,
            new_message=user_msg,
        ):
            # Extract tool calls, results, reasoning → push to queue
            ...
        await queue.put(None)  # sentinel

    task = asyncio.create_task(_run_agent())
    while True:
        event = await asyncio.wait_for(queue.get(), timeout=timeout)
        if event is None:
            break
        yield event  # SSE to client
```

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

For "What's our ARR by customer segment?" the agent's first turn fires `search_tables("ARR")`, `browse_glossary("ARR")`, and `resolve_business_term("ARR", role="finance")` in parallel. The glossary comes back saying "Always use fct_arr." The agent reads that, picks `fct_arr`, and moves on. No string comparison. No scoring cutoff. No synonym gap.

The old pipeline ran 7 steps for "show me customers" and the same 7 steps for a multi-domain question. The agent adapts: 2-3 tool calls for simple lookups, 10-15 with backtracking for complex ones. Rate limiting is handled with exponential backoff (5s, 10s) and session refresh on retry.

Early eval: 1.0 Table F1 on single-metric lookups. The exact scenario that broke the pipeline works on the first try — because the agent can read a glossary entry and follow its instructions.

## What the industry calls this

I should be honest about what's new and what isn't.

**Not new:** Knowledge graphs for metadata. Every modern catalog does this — DataHub, Atlan, Collibra, data.world. Entity resolution across systems. Lineage graphs. Semantic search. All established.

**Not new but less common:** Materializing usage patterns as traversable graph edges. Alation computes popularity and join patterns from query logs, but stores them as scores and rankings. We store `JOINED_ON` and `QUERIED_TOGETHER` as first-class Neo4j relationship types with frequency and confidence. That makes them traversable — you can walk from a concept to a table through behavioral paths, not just structural ones.

**Genuinely less common:** Using an LLM agent to dynamically search a metadata graph instead of running a fixed retrieval pipeline. Most NL2SQL systems use static semantic layers or embedding-based retrieval. Academic benchmarks (Spider, BIRD) treat schemas as flat lists. Giving an agent 10 graph tools and letting it figure out the search strategy per question — that's a different approach.

**Novel (as far as I can tell):** Evaluating context quality independently of SQL accuracy. Every NL2SQL benchmark measures end-to-end: question in, SQL out, check the answer. Nobody measures whether the system selected the right tables, found the right joins, included the right definitions. We do — table F1, concept F1, column F1, join coverage, semantic coverage. More on that in Episode 3.

## The punchline

We found the ARR bug because we measured table F1 — did the system recommend the right tables? For revenue questions, table F1 was 0.6 when it should have been 1.0. That told us exactly where to look.

If we'd only measured SQL accuracy, we'd have seen a wrong query and no idea which of the 7 pipeline steps failed. Was it concept extraction? Glossary matching? Table scoring? Join inference? SQL generation?

It was table scoring. Specifically, one string comparison that didn't check synonyms. We fixed it:

```python
# Before: only canonical concept name
cword = c.concept.lower()
if cword not in table_name_lower:
    continue

# After: check synonyms too
all_names = [cword] + [s.lower() for s in (c.synonyms or [])]
if not any(name in table_name_lower for name in all_names):
    continue
```

That helped. Then we hit the next bug. And the next threshold edge case. Composite score crawled from 0.82 to 0.875 and stopped. Every fix created a new crack for the right answer to fall through.

The agent doesn't have this problem. Not because it's smarter — because it can read. When the glossary says "use this table," it uses that table. No threshold required.

Building a context graph is not the hard part. Every catalog vendor is building one. *Searching* that graph — adapting to the question, following instructions in the metadata, knowing when you have enough — that's where the work is.

Next: what happens to PII after a hash, why "it's just regex" is sometimes the right answer, and how 117 SAME_AS links turn three disconnected catalogs into something useful.

---

*This is Episode 1 of a 3-part series on building a context graph for data infrastructure. The code is at [github.com/jskura/data-context-engine](https://github.com/jskura/data-context-engine). The bugs are real.*
