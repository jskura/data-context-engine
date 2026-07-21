# 10 Things I Wish My Data Catalog Could Do

Every data catalog I've used is a very good librarian and a very bad research assistant.

It can tell me a table exists, who owns it, when it last refreshed, and which 47 columns it has. What it can't do is answer the question I actually walked up with: *which* table, *which* join, *which* filter, for *this* question, asked by *this* person. So I close the catalog tab and Slack a data engineer instead — which is the exact workflow the catalog was supposed to replace.

We spent the last few months building a knowledge graph on top of our existing metadata to close that gap. Not a new catalog — an enrichment layer that connects what BigQuery, dbt, and Dataplex already know into something you can traverse and reason over. It stitches four kinds of metadata that normally live in four different tools — **technical** (schemas, transformations), **storage** (size, partitioning, freshness), **qualitative** (tests, quality scores, popularity), and **business** (glossary terms, owners, domains) — into one graph you can walk across. Along the way it grew into ten capabilities that, every time I use them, make me think *this is what I always wanted the catalog to do.*

The examples all come from one dbt project — `modern_saas_analytics`, a SaaS revenue warehouse with the usual sprawl: six tables with "revenue" in the name, a customer entity that exists three times in three systems, and a glossary nobody reads.

---

## 1. Let me *talk to* my metadata

**The wish:** I want to ask my catalog a question in plain English — "what's our ARR by customer segment?" — and get an answer, not a search result. I want to talk to my metadata the way I'd talk to the data engineer who built it.

**Why the catalog can't:** Our project has six tables with "revenue" in the name — `fct_revenue`, `fct_mrr`, `fct_arr`, `fct_net_revenue`, `int_revenue__pivoted`, `rpt_revenue_waterfall`. The catalog lists all six. It even has a glossary term for ARR that says, in plain English, **"Always use fct_arr, NOT mrr × 12."** It stores that sentence. It just can't *act* on it. Metadata sits in one box, the question sits in another, and nothing connects them.

**What we built:** A context-assembly agent (Gemini 2.5 Flash) with ten graph tools — `search_tables`, `resolve_business_term`, `discover_joins`, `find_graph_path`, `get_sql_guidance`, and friends. Ask it "what's our ARR by customer segment?" and its first turn fires three lookups in parallel: search the tables, read the glossary, resolve the business term for the Finance role. The glossary says "always use fct_arr" — so it picks `fct_arr`, not `fct_mrr`. Second turn: it pulls the columns it actually needs (`arr_amount`, `customer_id`, `segment` — not all 47), finds the join to `dim_customers`, and grabs the metric expression `SUM(arr_amount)`.

What comes back isn't a list of tables. It's a **context package**: the right table, the three columns that matter, the join, the metric SQL, and the glossary warning that kept it off `fct_mrr`. The catalog had every one of those facts already. It just never assembled them into an answer.

The key move is that an *agent reads the glossary and does what it says.* A fixed retrieval pipeline with similarity thresholds can't follow "NOT mrr × 12" — it sees numbers and cutoffs, and `"annual recurring revenue"` isn't a substring of `"fct_arr"`, so the right table gets dropped. And because it's a conversation, not a search box, I can keep going — "which of these is fresher?", "how do I filter out refunds?", "who owns it?" The catalog stops being a place I look things up and becomes something I *interrogate*.

---

## 2. Turn my question into an actual SQL query

**The wish:** Don't just tell me *which* table — hand me the query. The `SELECT`, the `JOIN ... ON`, the `WHERE`, the metric expression, ready to run.

**Why the catalog can't:** A catalog gives you a schema and wishes you luck. You still hand-write the SQL, guessing which column joins to which, whether to filter refunds, and what "ARR" is supposed to sum. Every analyst re-derives the same joins the last analyst already figured out, because that knowledge never made it back into the catalog.

**What we built:** A dedicated NL2SQL context service (`kg_nl2sql_server`, with `generate_sql_context` and `batch_table_context`) that takes the context package from #1 and shapes it into everything a query generator needs: join conditions as literal `ON` clauses, metric expressions (`SUM(arr_amount)`), role-appropriate filters (`is_refunded = false`), and a handful of historical example queries to pattern-match against. The join keys come from `JOINED_ON` edges mined from real query logs, so `fct_arr.customer_id = dim_customers.customer_id` isn't a guess — it's the join people actually run, hundreds of times.

The result (you can watch it in the `demo-nl2sql` walkthrough) is that the SQL comes out right on the first try, because the graph handed the generator the joins, the metric math, and the gotchas instead of making it infer them from column names. The catalog stops being a schema reference and becomes a query co-author.

---

## 3. Feed my conversational agents the right context — on the fly

**The wish:** When I point Google Conversational Analytics (or any chat-with-your-data agent) at my warehouse, it should get exactly the context it needs for *this* question — not the entire schema, and not a hand-maintained YAML that's three sprints out of date.

**Why the catalog can't:** Modern conversational agents are only as good as the context you feed them. Dump all 400 tables into the prompt and the model drowns; hand-write a static semantic layer and you're back to maintaining a second catalog by hand, one that rots the moment the warehouse changes. The catalog has the raw material — schemas, joins, definitions, sample queries — but no way to *project* the right subset into an agent's context window at query time.

**What we built:** The graph is the context layer. A conversational agent sends the user's question to one endpoint (`POST /deep/context/generate`) and gets back a context package assembled fresh — relevant tables, the columns that matter, join paths, metric expressions, business rules, example queries. Two things make it work for real agents:

- **Projection, not a data dump.** A projector lets each consumer request only the components it wants — Conversational Analytics takes schema + semantic layer + sample queries; another agent takes just join paths + filters. Same graph, consumer-specific slices, so nobody's prompt gets buried under metadata it can't use.
- **Semantic discovery, in parallel.** Context assembly runs graph traversal *and* embedding similarity at the same time, then merges and de-dupes — so the package includes tables a keyword walk would miss, each tagged with how it was found (keyword / embedding / both) for provenance.

The payoff: the semantic model your agent reasons over is generated *per question*, from live metadata, instead of frozen into a file someone has to remember to update. Point a new agent at it and it inherits the whole graph's intelligence through one HTTP call.

---

## 4. Plug my catalog into any AI tool — without building glue every time

**The wish:** I want to connect the graph to whatever agent I'm already using — Claude, Cursor, an internal copilot — as *native tools it can call*, not a bespoke integration I write from scratch each time.

**Why the catalog can't:** Catalogs ship a web UI and a REST API. Wiring either into an LLM agent means custom glue — translating endpoints into tool schemas, handling auth, shaping responses — redone for every new agent and every new catalog. The knowledge is reachable, but only by code someone has to write.

**What we built:** Three [Model Context Protocol](https://modelcontextprotocol.io) servers that expose the graph's capabilities as standard tools any MCP-speaking client picks up automatically — a context server (`generate_context`, `resolve_business_term`, `traverse_graph`), a lineage server (`trace_lineage`, `analyze_impact`, `find_paths`, `find_duplicates`), and an NL2SQL server (`generate_sql_context`, `discover_joins`, `suggest_columns`). Drop them into Claude Desktop or any agent runtime and the model can call your metadata graph the way it calls any other tool.

There's also an **MCP Playground** built into the Explorer UI — a live catalog of every tool with an executor, so you can fire `analyze_impact` or `discover_joins` against the real graph, watch the JSON come back, and confirm the shape before you wire it into production. The catalog stops being a destination a human visits and becomes a set of tools any AI can hold.

---

## 5. Stop me before I build a table that already exists

**The wish:** Before I write a new dbt model, warn me that someone already built it.

**Why the catalog can't:** A keyword search for "churn" finds tables with "churn" in the name. It does not find `customer_retention_monthly` — which is exactly the model I was about to rebuild under a different name. Duplicate work hides behind vocabulary. Two engineers, two words for the same idea, two models, and now a third analyst has to figure out which one is right.

**What we built:** Semantic duplicate detection over the graph (`find_duplicates`, `find_similar_entities`). Every entity carries a vector embedding (real Vertex AI `text-embedding-005`), so "I need a customer churn model with monthly cohorts" matches `customer_retention_monthly` at 85% even with zero shared keywords. The similarity view (see the `demo-similarity` demo) surfaces the near-duplicate, its owner, its grain ("this one is weekly, you want monthly"), and a recommendation: *extend the existing model instead of forking it.*

This is the use case that pays for the whole system. Every duplicate model you *don't* build is a maintenance burden you never take on and a "which one is correct?" Slack thread that never happens.

---

## 6. Find me the join path between two tables — even across systems

**The wish:** "How do I connect orders to support tickets?" and get the actual join, not a lineage diagram I have to read like a subway map.

**Why the catalog can't:** Lineage graphs show you `A → B → C`. They don't tell you the *join key*, they don't rank paths by whether anyone actually uses them, and they fall apart the moment the two tables live in different systems — a dbt model here, a BigQuery table there, the "same" customer entity split across three catalogs with three different IDs.

**What we built two things for:**

First, **join paths materialized from real usage.** We mine the query logs and store `JOINED_ON` and `QUERIED_TOGETHER` as first-class graph relationships, each carrying frequency and confidence. So the graph doesn't just know a join is *possible* — it knows it's been run hundreds of times, a far stronger signal than "these columns share a name."

Second, **cross-system pathfinding.** Entity resolution links the same real-world thing across sources with `SAME_AS` edges (link, not merge — each system keeps its own record). The customer that appears as a BigQuery table, a dbt model, and a Dataplex catalog entry becomes one traversable cluster. The pathfinder expands through those links and skips the noise (containment, `HAS_COLUMN`), so you get a *meaningful* path — `dim_customers → glossary:customer → RELATED_TO → glossary:account → dim_accounts` — instead of a walk through structural plumbing.

A lineage diagram shows you the pipes. This shows you the route — ranked by what people really query, complete with join keys.

---

## 7. Tell me where a business term actually lives

**The wish:** Someone says "pull the Annual Recurring Revenue." Where *is* that? Which table, which column, in a warehouse with six revenue tables and forty-some columns?

**Why the catalog can't:** The glossary lives in one tool (Dataplex, Collibra, a wiki) and the tables live in another. The glossary entry tells you what ARR *means* — it never tells you which physical column *implements* it. Business metadata and technical metadata are two islands with no bridge, so "where does this concept live?" is still a Slack question.

**What we built:** The graph connects business terms straight to physical data with `DEFINES` and `APPLIES_TO` edges. Call `resolve_business_term("ARR")` and it walks from the glossary term down to `fct_arr.arr_amount` — the actual column — with role-based disambiguation when a term maps to different tables for different teams. Synonym extraction means "recurring revenue," "ARR," and "annual recurring revenue" all resolve to the same place, even though none of them is a substring of the table name.

This is the bridge between the business layer and the physical layer, and it runs both directions: from a term to its columns, and from a mystery column back to the business concept it represents. The glossary stops being a dictionary nobody opens and becomes a map *into* the warehouse.

---

## 8. Recommend the right table on quality and cost — not just name

**The wish:** Don't just list the six tables with "revenue" in the name. Tell me which one is fresh, tested, trustworthy, and cheap to query — and warn me off the one that looks right but isn't.

**Why the catalog can't:** Catalog search ranks by name match. It has no opinion on the fact that `fct_revenue` hasn't refreshed since Tuesday, `int_revenue__pivoted` has two failing tests, and querying the raw fact table scans 2 TB when a partitioned daily aggregate would answer the same question for a fraction of the cost. All of that metadata exists — in four different places — and none of it touches the ranking.

**What we built:** A recommender that scores tables across all four metadata layers at once:

- **Storage:** `freshness` / `last_modified`, `size_bytes`, `partition` and `clustering` — is it current, and is it cheap to scan?
- **Qualitative:** test and assertion status, quality score, `usage_count` — is it trustworthy, and does anyone actually rely on it?
- **Business:** does it carry an owner and a glossary term, or is it an orphan nobody vouches for?
- **Technical:** does its schema actually cover the dimensions you asked for?

So for "daily revenue by product and region," it prefers the pre-aggregated, partitioned, well-tested, frequently-queried table — and flags when the obvious keyword match is stale or untested (surfaced on the Health page). This is the "smart" in *smart catalog*: a ranking that knows the difference between a table that matches your keyword and a table you should actually build on. No single metadata layer can make that call. Joining all four can.

---

## 9. Generate good descriptions — and publish them

**The wish:** Stop asking me to document the 200 tables an automated pipeline just created. Draft the descriptions yourself, from what you already know, and let me approve them.

**Why the catalog can't:** Every catalog has a "description" field and a permanent guilt trip about how empty it is. It can't fill the field because it has no idea what the table *means* — only what columns it has. So documentation is forever a manual backlog, and the backlog always loses to shipping.

**What we built:** A Metadata Wizard that generates descriptions *from cross-layer graph context* — the table's lineage (technical), the glossary terms it connects to (business), its usage patterns (qualitative), and the columns it shares with resolved siblings. Right-click a node in the graph explorer → "Generate description," and the wizard assembles that context and drafts a description an LLM grounds in real relationships, not hallucinated guesses. You review the draft (with a confidence breakdown showing *why* it said what it said), accept in bulk, and it **publishes straight back to BigQuery and Dataplex.**

That last step is the one that matters. The documentation doesn't live in a fourth silo nobody checks — it flows back into the systems your team already uses. The graph reads context out of your catalog and writes documentation back into it. The catalog gets better by being *used*, which is the only kind of documentation effort that ever survives contact with a deadline.

---

## 10. Answer the same question differently for Finance and for Sales

**The wish:** "Top performing products last month" should return *revenue* to a Finance director and *units sold in the Northeast* to a regional Sales manager — without either of them having to spell it out.

**Why the catalog can't:** A catalog has one description per table for everyone. But "revenue" means net margin to Finance, closed-won pipeline to Sales, and campaign ROI to Marketing. A single canonical answer is wrong for five of your six teams. Personalization isn't a nice-to-have here; it's the difference between a right answer and a plausible wrong one.

**What we built:** A role-aware scorer wired into context assembly. Six roles (Sales, Marketing, Finance, Engineering, Data, Executive), each with its own vocabulary, boost the entities that matter to them. Ask about ARR as Finance and the revenue tables surface first, along with a Finance-specific default filter (`is_refunded = false`). Ask the same words as Sales and you get a different primary table and `is_closed_won = true`. Same question, same graph, different context, different correct answer — decided by who's asking.

And it threads through everything above: the conversation in #1, the SQL in #2, the agent context in #3 — all of it bends to the role of whoever's asking. This is the capability that most clearly separates a *catalog* (a map everyone shares) from a *context engine* (directions personalized to where you're standing).

---

## Where this is heading

Notice the through-line: every one of these is the catalog *connecting things it already stored but couldn't relate.* The glossary warning and the table. The business term and the column that implements it. The two tables and the join nobody documented. The stale table and the fresh one that should outrank it. The question and the person asking it — and the question and the AI tool that needs feeding.

That's the whole thesis. A catalog stores metadata in four separate boxes — technical, storage, qualitative, business. What we actually needed was something that *joins across all four* to assemble **context** — the specific slice of the graph that answers a specific question for a specific person, built fresh each time instead of frozen into a static semantic layer.

None of the ten pieces is exotic on its own. Knowledge graphs, entity resolution, embeddings, MCP servers — all established. The wish that took real work was getting them to operate *together*: extraction plugins that yield into a shared graph, resolution that bridges systems without merging them, usage patterns materialized as traversable edges, and an agent that can read what the graph holds and reason about what matters — so a human can talk to it and any AI tool can be fed by it, from the same source of truth.

Where we're heading next is closing the loop — the graph learns from which answers people actually use, so the context it assembles tomorrow is sharper than the context it assembled today. A catalog that gets smarter every time someone asks it a question. That's the eleventh thing I wish my data catalog could do, and it's the one we're building now.

---

*The code is at [github.com/jskura/data-context-engine](https://github.com/jskura/data-context-engine). For a deeper dive on how the context-assembly agent actually works, see [Episode 1: Why Your Data Catalog Can't Answer Questions](./episode_1_why_your_catalog_cant_answer_questions.md).*
