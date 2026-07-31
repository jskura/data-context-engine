# 10 Things I Wish My Data Catalog Could Do

Every data catalog I've used is good at telling me what exists and bad at telling me what to use.

It knows a table exists, who owns it, when it last refreshed, which 47 columns it has. What it can't do is answer the question I actually showed up with: which table, which join, which filter, for this question, for this person. So I close the tab and go ask a data engineer on Slack, which is precisely the workflow the catalog was supposed to kill.

I spent the winter building something to fix that, mostly as an experiment. Not in the data modelling sense, in the "can a coding agent build a real system if I stay disciplined about the architecture" sense. I set the direction, made the structural calls and reviewed what came back. The agent wrote effectively all of the code: six extraction plugins, a graph store, a REST API, a React explorer, a couple of thousand tests. I wanted to know how that way of working holds up on something with real moving parts rather than a weekend demo.

What came out isn't a new catalog. It sits on top of the ones I already had and connects them. BigQuery knows the schemas and the storage stats. dbt knows the transformations and the tests. Dataplex knows the glossary and the owners. All true, all useful, all in separate tools, and none of it much help on its own when I'm trying to answer one question.

Ten things it does that I always wanted from a catalog.

Everything below comes from one dbt project, `modern_saas_analytics`. A SaaS revenue warehouse with the usual sprawl: six tables with "revenue" in the name, a customer that exists three times in three systems, and a glossary nobody has opened in months.

---

## 1. Let me talk to my metadata

Everyone is building "talk to your data" right now. I wanted the same thing one level up, pointed at the metadata instead of the rows. Not "what was ARR last quarter" but "where does ARR live, what is it actually called, how do I compute it, and what's going to bite me".

Search can't do that. My project has six tables with "revenue" in the name and search lists all six in some order with no opinion. Meanwhile the glossary has an entry for ARR that says, in plain English, *"Always use fct_arr, NOT mrr × 12."* The catalog stores that sentence. It has no way to act on it.

So I built an agent that goes and collects metadata the way an analyst would. Search a bit, read the glossary, check what connects to what, look at what people actually query. What it hands back is a context package, which is the idea the whole system turns on. It isn't a search result and it isn't a document. It's the slice of the graph that answers one question, put together at the moment you ask it.

For the ARR question that's the right table, three columns out of 47, the join to `dim_customers`, the metric expression, and the warning that kept it off `fct_mrr`. Every one of those facts was already sitting in the catalog. Nothing had ever put them in the same place.

It has to be an agent rather than a scoring function, and the glossary line is why. A relevance threshold can't follow "NOT mrr × 12". It sees numbers, applies a cutoff, and quietly drops the correct table because "annual recurring revenue" appears nowhere in the string `fct_arr`. An agent reads the sentence and does what it says.

The follow-ups come for free, and that's the part I use daily. Which of these is fresher. How do I exclude refunds. Who owns this.

---

## 2. Turn my question into an actual query

Knowing the table is maybe half the job. I still have to write the SQL, and the part I get wrong is never the SELECT. It's the joins, and whatever definitional trap someone discovered eighteen months ago and wrote down nowhere.

The same context package gets projected into the shape a query generator needs: join conditions as real `ON` clauses, the metric expression, the filters that go with my role, a couple of historical queries to crib from.

The joins are the interesting part. They come out of query log analysis and get stored as edges with a frequency count, so `fct_arr.customer_id = dim_customers.customer_id` isn't a guess based on two columns sharing a name. It's the join people actually run, hundreds of times a quarter. Handing a generator the joins and the metric maths beats making it infer them from a schema dump, and that gap is most of the difference between SQL that runs and SQL that merely looks right.

---

## 3. Feed my conversational agents on the fly

This one came out of pointing Google's Conversational Analytics at the warehouse and watching it struggle for reasons that had nothing to do with the model.

Those agents are only as good as the context you hand them. Give them all 400 tables and they drown. Hand-write a semantic layer and you're maintaining a second catalog by hand, one that starts rotting the day the warehouse changes. The material is all there in the catalog. There's just no way to get the right subset of it into a context window at the moment of the question.

So: one endpoint that returns the context package, and a projector so each consumer takes only the parts it wants. Conversational Analytics asks for schema, semantic layer and sample queries. Something else asks for join paths and filters. Same graph, different cuts, nobody's prompt clogged with metadata it can't use.

Assembly runs the graph traversal and the embedding search at the same time and merges the two, which picks up tables a keyword walk misses. Each entry records how it got there, so when something strange turns up in a package I can see why.

What I like about it is that the semantic model is generated per question from live metadata. There's no file for anyone to forget to update.

---

## 4. Plug into any AI tool without writing glue

Small one, and the one I underestimated.

Catalogs ship a UI and a REST API. Getting either into an LLM agent means writing glue: turning endpoints into tool schemas, handling auth, reshaping responses. Then writing it again for the next agent.

Three MCP servers now cover context assembly, lineage and query context, so anything that speaks MCP picks them up as native tools. There's a playground in the explorer UI listing every tool with a live executor, which exists mainly so I can fire one at the real graph and look at the response before wiring it into anything.

---

## 5. Stop me before I build something that already exists

Before I write a new dbt model I'd like to be told that somebody already built it.

Keyword search won't do it. Searching "churn" finds tables with "churn" in the name and misses `customer_retention_monthly`, which is the model I was about to rebuild under a different name. Duplicate work hides behind vocabulary. Two engineers, two words for the same idea, and now a third person has to work out which one is correct.

Every entity carries an embedding, so "customer churn model with monthly cohorts" matches `customer_retention_monthly` at around 85% with no shared keywords. What comes back is the near-duplicate, who owns it, how it differs (that one's weekly, you want monthly) and the obvious suggestion to extend it rather than fork it.

Of everything here this has the clearest payback. A duplicate model you don't build is maintenance you never take on.

---

## 6. Find the join path, even across systems

"How do I connect orders to support tickets" should return a join, not a lineage diagram I have to read like a subway map.

Lineage gives you A to B to C. It doesn't give you the key, doesn't say whether anyone actually travels that route, and comes apart as soon as the two tables live in different systems. Which they do: a dbt model here, a BigQuery table there, the same customer sitting in three catalogs under three different IDs.

Two things fix it. Joins mined from query logs and kept as first-class edges with frequency and confidence, so the graph knows which joins are real rather than merely possible. And entity resolution that links the same thing across systems without merging the records, so each source keeps its own copy while the customer becomes one cluster you can walk through.

The pathfinder also had to learn to skip structural noise, containment edges and the like. That was the change that made the output readable. Before it, the shortest path between two tables would cheerfully route through "this table contains this column" and report it as a finding.

---

## 7. Tell me where a business term actually lives

Someone asks for Annual Recurring Revenue. Where is that, concretely, in a warehouse with six revenue tables?

The glossary lives in one tool and the tables in another. The glossary tells you what ARR means and never tells you which column implements it. Business metadata and technical metadata are two islands, and the bridge is a person who happens to know.

Terms now have edges down to the columns that implement them, so resolving "ARR" walks from the glossary entry to `fct_arr.arr_amount`, with disambiguation when a term means different tables to different teams. Synonym extraction means "recurring revenue" and "ARR" and the full phrase all land in the same place, none of which appear in the table name.

It runs in both directions, which I didn't expect to care about as much as I do. Going from an unfamiliar column back to the business concept is how I use it most.

---

## 8. Rank tables by quality and cost, not by name

Don't just list six tables with "revenue" in the name. Tell me which one is fresh, tested and cheap to query, and steer me off the one that looks right and isn't.

Catalog search ranks on name match. It has no view on the fact that one candidate hasn't refreshed since Tuesday, another has two failing tests, and querying the raw fact table scans 2 TB when a partitioned daily aggregate answers the same question for pennies. All of that is recorded somewhere. None of it reaches the ranking.

Scoring now reads the lot at once: freshness, partitioning and size from storage; test status and how many people depend on it from the quality side; ownership from the business side; and whether the schema covers the dimensions I asked about. For "daily revenue by product and region" that lands on the pre-aggregated partitioned table other people already use, and flags the obvious keyword match as stale.

No single source of metadata supports that judgement. That's the whole argument for putting them in one graph.

---

## 9. Write its own descriptions, and publish them

Nobody is going to document the 200 tables a pipeline created last month. I'm certainly not.

Every catalog has a description field and a standing guilt trip about how empty it is. It can't fill the field itself because it doesn't know what the table means, only what columns it has.

Descriptions now get drafted from cross-layer context: the lineage, the glossary terms attached to it, how it gets used, the columns it shares with its resolved siblings. Right-click a node, generate, read the draft along with a breakdown of what it was based on, accept in bulk.

Then it publishes back into BigQuery and Dataplex, and that's the part that matters. Generated documentation that lands in a fourth tool nobody opens is worse than none.

---

## 10. Answer differently for Finance and for Sales

"Top performing products last month" should mean revenue to a Finance director and units in their own region to a Sales manager, without either of them having to say so.

A catalog has one description per table for everybody. But revenue means net margin to Finance, closed-won pipeline to Sales, campaign ROI to Marketing. One canonical answer is wrong for most of the company.

So the assembly step is role-aware. Six roles, each with its own vocabulary, boosting what matters to them. Ask about ARR as Finance and the revenue tables come first with `is_refunded = false` attached. Ask the same words as Sales and you get a different table and a different default filter.

Because the conversation, the SQL and the agent context all come out of that same assembly step, this threads through everything above rather than being a feature of its own.

---

## Where it falls down

The graph I've been describing has a few hundred entities and a few thousand relationships. That's a real dbt project rather than a toy, but it isn't a Fortune 500 warehouse either, and I don't yet know which of this holds up at a hundred thousand tables. Entity resolution especially: name collisions get much worse as the space fills up.

The agent is slower than a lookup. Seconds, not milliseconds. For assembling context that's a fine trade. For anything interactive it isn't, and I've ended up keeping a fast keyword path alongside the smart one.

And it inherits whatever your metadata already is. If the glossary is empty, nothing is tested and nobody owns anything, a graph over that is a nicer way to look at the gaps. It rewards teams who have already done some of the work, which is an awkward thing to admit about a tool meant to reduce work.

---

## Where this is heading

The pattern in all ten is the same. The catalog already had both halves and no way to relate them. The glossary warning and the table. The business term and the column implementing it. The two tables and the join nobody wrote down. The stale table and the fresh one that should have outranked it. The question and the person asking it.

A catalog stores metadata in separate boxes. What I wanted was something that joins across them and assembles context: the slice that answers a specific question for a specific person, built fresh each time instead of frozen into a semantic layer someone has to maintain.

None of the parts are exotic. Knowledge graphs, entity resolution, embeddings and MCP servers are all well established. The work was in making them agree with each other, and that turned out to be a fair test of the experiment. A coding agent will write you an extraction plugin or a traversal algorithm to spec, quickly and well. What stayed mine were the calls underneath: link entities instead of merging them, put usage patterns in the graph as edges rather than scores, return a context package instead of a ranked list. Get those wrong and you get a system that works and is useless. The agent wrote it. The architecture is where the leverage was.

Next is closing the loop, so the graph learns from which answers people actually use. That's the eleventh thing I wish my data catalog could do, and it's the one I'm on now.

---

*The code is at [github.com/jskura/data-context-engine](https://github.com/jskura/data-context-engine). For more on how the context assembly agent works, see [Episode 1: Why Your Data Catalog Can't Answer Questions](./episode_1_why_your_catalog_cant_answer_questions.md).*
