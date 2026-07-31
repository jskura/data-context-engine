# 10 Things I Wish My Data Catalog Could Do

Every data catalog I've used is good at telling me what exists and bad at telling me what to use.

It knows a table exists, who owns it, when it last refreshed, which 47 columns it has. It can't answer the question I actually arrived with: which table, which join, which filter, for this question, asked by this person. So I close the catalog tab and message a data engineer instead, which is the workflow the catalog was supposed to replace.

Over the winter I built a knowledge graph on top of that existing metadata to close the gap. It started as an experiment in vibe engineering. I set the direction, made the architectural calls and reviewed what came back, but a coding agent wrote essentially all of the code - 200-odd modules, six extraction plugins, a REST API, a React explorer and a couple of thousand tests. I wanted to see how far that way of working holds up on a system with real moving parts rather than a weekend toy.

What came out is not a new catalog. It's an enrichment layer that connects what BigQuery, dbt and Dataplex already know into something you can traverse. It joins four kinds of metadata that normally sit in four separate tools: technical (schemas, transformations), storage (size, partitioning, freshness), qualitative (tests, quality scores, popularity) and business (glossary terms, owners, domains).

Ten things it does that I always wanted from a catalog.

The examples come from one dbt project, `modern_saas_analytics`: a SaaS revenue warehouse with six tables that have "revenue" in the name, a customer entity that exists three times in three systems, and a glossary nobody reads.

---

## 1. Let me talk to my metadata

**The wish:** "Talk to your data" tools let you ask questions of rows. I want the same thing one level up, against the metadata. Not "what was ARR last quarter" but "where does ARR live, what is it called, how do I compute it, and what should I avoid".

**Why the catalog can't:** Search returns a ranked list of names. My project has six tables with "revenue" in the name and the catalog lists all six. It even stores a glossary entry for ARR that says *"Always use fct_arr, NOT mrr × 12."* It holds that sentence but can't act on it. The question sits in one box and the metadata in another.

**What I built:** An agent that collects metadata from the graph the way an analyst would. It searches, reads the glossary, checks how tables connect and looks at what people actually query. What it returns is a **context package**, which is the central idea of the whole system: not a search result and not a document, but the slice of the graph that answers one question, assembled at the moment you ask it.

For the ARR question the package comes back with the right table, the three columns that matter out of 47, the join to `dim_customers`, the metric expression, and the glossary warning that kept it off `fct_mrr`. Every one of those facts was already in the catalog. Nothing had ever assembled them.

The reason this needs an agent rather than a scoring function is that a threshold can't follow "NOT mrr × 12". It sees numbers, applies cutoffs, and drops the right table because "annual recurring revenue" isn't a substring of `fct_arr`. An agent reads the instruction and does what it says. And because it's a conversation, I can keep going: which of these is fresher, how do I exclude refunds, who owns this.

---

## 2. Turn my question into an actual query

**The wish:** Don't stop at which table. Hand me the SQL.

**Why the catalog can't:** A catalog gives you a schema and wishes you luck. You still guess which column joins to which and what ARR is supposed to sum. Every analyst re-derives the joins the last analyst already worked out, because that knowledge never goes back into the catalog.

**What I built:** A projection of the context package shaped for query generation: join conditions as literal `ON` clauses, metric expressions, role-appropriate filters like `is_refunded = false`, and a few historical queries to pattern-match against.

The joins are the part worth explaining. They come from query log analysis, stored as graph edges with a frequency count, so `fct_arr.customer_id = dim_customers.customer_id` isn't inferred from matching column names. It's the join people run, hundreds of times. Handing a generator the joins and the metric math instead of making it infer them from a schema dump is most of the difference between SQL that runs and SQL that looks plausible.

---

## 3. Feed my conversational agents on the fly

**The wish:** When I point Google Conversational Analytics, or any chat-with-your-data agent, at my warehouse, it should get exactly the context it needs for this question. Not the entire schema, and not a hand-written YAML that's three sprints stale.

**Why the catalog can't:** These agents are only as good as the context you give them. Dump 400 tables into the prompt and the model drowns. Hand-maintain a semantic layer and you're keeping a second catalog by hand, one that rots as soon as the warehouse moves. The raw material is all in the catalog, but there's no way to project the right subset into a context window at query time.

**What I built:** One endpoint that returns the context package for a question, plus a projector so each consumer takes only the parts it needs. Conversational Analytics asks for schema, semantic layer and sample queries. A different agent asks for join paths and filters. Same graph, different slices, so nobody's prompt fills up with metadata they can't use.

Assembly runs graph traversal and embedding similarity at the same time and merges the results, which catches tables a keyword walk would miss. Each entry records how it was found, so you can see why something ended up in the package.

The point is that the semantic model the agent reasons over is generated per question from live metadata, rather than frozen in a file someone has to remember to update.

---

## 4. Plug into any AI tool without writing glue

**The wish:** Connect the graph to whatever agent I'm already using, as tools it can call natively.

**Why the catalog can't:** Catalogs ship a UI and a REST API. Wiring either into an LLM agent means custom glue - translating endpoints into tool schemas, handling auth, reshaping responses - rewritten for every new agent.

**What I built:** Three MCP servers covering context assembly, lineage and query context. Any MCP-speaking client picks them up as standard tools, so the model can call the metadata graph the way it calls anything else.

There's also a playground in the explorer UI that lists every tool with a live executor, so I can fire one against the real graph and see the response before wiring it into anything. The catalog stops being a place a human visits and becomes a set of tools an agent can hold.

---

## 5. Stop me before I build something that exists

**The wish:** Before I write a new dbt model, tell me somebody already built it.

**Why the catalog can't:** Keyword search for "churn" finds tables with "churn" in the name. It doesn't find `customer_retention_monthly`, which is the model I was about to rebuild under a different name. Duplicate work hides behind vocabulary.

**What I built:** Every entity carries a vector embedding, so "customer churn model with monthly cohorts" matches `customer_retention_monthly` at 85% with no shared keywords. The result shows the near-duplicate, its owner and how it differs, along with the obvious recommendation: extend it rather than fork it.

Each duplicate model not built is a maintenance burden not taken on, and a "which of these is correct" thread that never happens.

---

## 6. Find the join path, even across systems

**The wish:** "How do I connect orders to support tickets" should return the join, not a lineage diagram I read like a subway map.

**Why the catalog can't:** Lineage shows you A to B to C. It doesn't give you the join key, doesn't rank paths by whether anyone uses them, and falls apart when the two tables live in different systems - a dbt model here, a BigQuery table there, the same customer split across three catalogs under three IDs.

**What I built:** Two things. Joins mined from query logs and stored as first-class edges with frequency and confidence, so the graph knows not just that a join is possible but that it's the one people run.

And cross-system pathfinding. Entity resolution links the same real thing across sources without merging the records, so each system keeps its own. The customer that appears as a BigQuery table, a dbt model and a Dataplex entry becomes one cluster you can walk through. The pathfinder expands through those links and skips structural noise like containment, so you get a path with meaning in it - `dim_customers` to the customer term to the account term to `dim_accounts` - instead of a walk through plumbing.

---

## 7. Tell me where a business term actually lives

**The wish:** Someone asks for Annual Recurring Revenue. Where is that, exactly, in a warehouse with six revenue tables?

**Why the catalog can't:** The glossary lives in one tool and the tables in another. The glossary says what ARR means. It never says which column implements it. Business and technical metadata are two islands with no bridge.

**What I built:** Edges from glossary terms down to the physical columns that implement them. Resolving "ARR" walks from the term to `fct_arr.arr_amount`, with disambiguation when a term maps to different tables for different teams. Synonym extraction means "recurring revenue", "ARR" and the full phrase all land in the same place even though none of them appears in the table name.

It runs both directions: from a term to its columns, and from an unfamiliar column back to the concept it represents. The glossary stops being a dictionary and becomes a map into the warehouse.

---

## 8. Rank tables by quality and cost, not by name

**The wish:** Don't just list the six tables with "revenue" in the name. Tell me which is fresh, tested and cheap to query, and warn me off the one that looks right but isn't.

**Why the catalog can't:** Catalog search ranks by name match. It has no opinion on the fact that one candidate hasn't refreshed since Tuesday, another has two failing tests, and querying the raw fact table scans 2 TB when a partitioned daily aggregate answers the same question for a fraction of the cost. That metadata exists, in four different places, and none of it reaches the ranking.

**What I built:** Scoring that reads all four metadata types at once. Storage gives freshness, size, partitioning and clustering. Quality signals give test status and how many people rely on the table. Business metadata says whether anyone owns it or it's an orphan. Technical metadata says whether the schema actually covers the dimensions asked for.

So for "daily revenue by product and region" it prefers the pre-aggregated, partitioned, well-tested table that other people already query, and flags when the obvious keyword match is stale. No single metadata layer supports that judgement. Joining all four does.

---

## 9. Write its own descriptions, and publish them

**The wish:** Stop asking me to document the 200 tables a pipeline just created. Draft them from what you already know and let me approve.

**Why the catalog can't:** Every catalog has a description field and a standing guilt trip about how empty it is. It can't fill the field because it doesn't know what the table means, only what columns it has. Documentation stays a manual backlog, and the backlog loses to shipping.

**What I built:** Description generation from cross-layer context: the table's lineage, the glossary terms it connects to, how it gets used, and the columns it shares with its resolved siblings. Right-click a node in the graph, generate, review the draft with a breakdown of what it was based on, accept in bulk.

Then it publishes back to BigQuery and Dataplex. That last step is the one that matters. The documentation doesn't land in a fourth silo nobody reads, it flows back into the systems the team already uses. The graph reads context out of the catalog and writes documentation back into it.

---

## 10. Answer differently for Finance and for Sales

**The wish:** "Top performing products last month" should return revenue to a Finance director and units sold in their region to a Sales manager, without either having to spell it out.

**Why the catalog can't:** A catalog has one description per table for everyone. But revenue means net margin to Finance, closed-won pipeline to Sales and campaign ROI to Marketing. One canonical answer is wrong for most of your teams.

**What I built:** Role-aware scoring inside context assembly. Six roles, each with its own vocabulary, boost the entities that matter to them. Ask about ARR as Finance and the revenue tables surface first with `is_refunded = false` attached. Ask the same words as Sales and you get a different primary table and a different default filter.

It threads through everything above, since the conversation, the SQL and the agent context all come from the same assembly step. Same question, same graph, different package, decided by who's asking.

---

## Where this is heading

The through-line is that each of these is the catalog connecting something it already stored but couldn't relate. The glossary warning and the table. The business term and the column implementing it. The two tables and the join nobody wrote down. The stale table and the fresh one that should outrank it. The question and the person asking it.

A catalog stores metadata in four separate boxes. What I wanted was something that joins across all four and assembles context: the slice of the graph that answers a specific question for a specific person, built fresh each time instead of frozen into a static semantic layer.

None of the individual pieces is exotic. Knowledge graphs, entity resolution, embeddings, MCP servers are all established. The work was in getting them to operate together, and that's also what made it a decent test of vibe engineering. A coding agent is very good at writing an extraction plugin or a traversal algorithm to spec. The part that stayed mine was deciding that entities should be linked rather than merged, that usage patterns belong in the graph as edges rather than scores, and that the output should be a context package rather than a ranked list. The agent wrote the system. The architecture is where the leverage was.

Next is closing the loop, so the graph learns from which answers people actually use and assembles sharper context tomorrow than it did today. That's the eleventh thing I wish my data catalog could do, and it's the one I'm building now.

---

*The code is at [github.com/jskura/data-context-engine](https://github.com/jskura/data-context-engine). For more on how the context assembly agent works, see [Episode 1: Why Your Data Catalog Can't Answer Questions](./episode_1_why_your_catalog_cant_answer_questions.md).*
