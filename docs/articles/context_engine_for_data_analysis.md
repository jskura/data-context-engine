# A Context Engine for Data Analysis

*For data practitioners who have built an NL2SQL agent, watched it break in
production, and now want to hand it to business users.*

## Why

You built an NL2SQL agent. On your laptop, with the five tables you tested
against, it's magic. You open it up to the finance team on Monday. By Friday
someone has shipped a board deck with a number that's wrong by a factor of two.

You look at the trace. The agent picked `fct_mrr` and multiplied by 12. The
glossary — which you wrote — says *"Do not compute ARR as MRR × 12, use
fct_arr."* The glossary was in the prompt. The model ignored it because it was
buried on page 14 of a schema dump that also contained 380 other tables, 17 of
which had "revenue" in the name.

This is the shape of the problem. It is not a model problem. GPT, Claude,
Gemini — they all do this. It is not a prompt problem. You cannot write a
system prompt that says "be correct." It is a **retrieval** problem that looks
like a reasoning problem, and it gets catastrophically worse the moment a
non-technical user is driving.

Three things change when business users take the wheel:

1. **They don't know which table is right.** You do. You have `fct_arr` vs
   `fct_mrr` vs `int_revenue__pivoted` internalized. They type "revenue" and
   trust the machine to sort it out. The machine cannot sort it out from names
   alone.
2. **They don't phrase questions your way.** "How are we doing in EMEA?" is
   not a query. It is a request that presumes a shared context — which region
   hierarchy, which metric, which time window, filtered how — that an analyst
   would fill in silently. The agent fills it in wrongly, also silently.
3. **They don't verify.** An analyst reads generated SQL before trusting it.
   A business user reads the chart. If the chart has a plausible-looking
   number, it is treated as the answer. Wrong answers stop being caught
   downstream.

The naive fix — "give the LLM more schema" — makes it worse. Larger context
means more plausible wrong tables, more ways to join things that shouldn't be
joined, higher confidence in bad choices. RAG over table descriptions helps a
little and fails on exactly the cases that matter: when two tables are
lexically similar and semantically different (`fct_arr` vs `fct_mrr`),
embedding search retrieves both and the model picks the wrong one.

What's actually needed is a step *before* SQL generation whose only job is:
**given this question, this user, and what we know about the warehouse,
produce the minimal correct set of tables, columns, joins, metrics, filters
and rules that the question depends on.** Not a catalog. Not a semantic layer.
Not a glossary. A question-shaped package that combines the knowledge from all
of them.

That step is the context engine. Once the package is right, the model that
writes the SQL has a much easier job. The accuracy question moves upstream —
into how the package is built.

The rest of this piece is about what goes into that package, and why each
piece earns its spot.

## How — what to put in the package

Think of the context engine as a cook assembling a single plate from many pantries. Each pantry contributes one thing it's uniquely good at. If you try to stock the plate from one pantry alone, you fail predictably — warehouse alone gives you no rules, semantic layer alone gives you no usage, glossary alone gives you no schema. The package is the assembly.

Here's the menu, by pantry.

### From the warehouse — the table

The boring one. Table names, column names, column types, primary keys where you can get them. Every schema-to-SQL prompt you've ever seen starts here, and most of them end here too.

What matters is not what to include but what to *exclude*. A warehouse has thousands of tables; the LLM cannot reason over all of them — that's the whole premise of this article. The engine's job is to pick the handful of tables the question actually depends on and, for each one, hand over only the columns the question plausibly needs. `fct_orders` has 80 columns; an orders-by-region question needs four. Send four.

This is the one element everyone includes. It is also nowhere near enough on its own.

### From the semantic layer — the metric

If you have a semantic layer — dbt metrics, LookML, Cube, Cortex Analyst YAML — you have **the authoritative definition of the things your company actually measures**, expressed once, versioned, reviewed. `gross_margin = SUM(revenue - cogs) / SUM(revenue)` isn't a guess; it's the answer finance agreed on last quarter.

The moment you drop the metric definition, the LLM invents its own. Sometimes it gets it right. Sometimes it writes `SUM(price) - SUM(cost)` against the wrong table and produces a number that looks plausible and is off by enough to matter, not enough to be obvious. Including the metric isn't optional — it is the single highest-leverage thing you can add after the table itself.

Most teams don't have a full semantic layer. That's fine. You still have *some* canonical expressions — inside dbt model SQL, in a BI tool's calculated fields, in a `metrics.yml` someone started. Harvest them. A metric definition found anywhere outranks one the model invents.

### From the glossary — the term

A business glossary maps the language a user speaks to the entities your warehouse holds. "ARR" → `fct_arr`. "EMEA" → a specific region list. "Active customer" → a specific filter. Without this step, an NL2SQL agent is guessing translations on every question.

The term is also where the *"do not"* rules live. *"Do not compute ARR as MRR × 12."* *"Active customer excludes trial accounts."* *"Revenue means recognized revenue unless the user is in Sales."* These rules are not metadata decorations — they are the difference between a chart that's right and a chart that's off by 20%.

And these rules fail RAG specifically. A term description stuffed into a 50-table prompt gets lost. A term description surfaced *because the engine recognized "ARR" in the question and resolved it to this term* is much harder to ignore. Resolution before generation is the whole game.

### From lineage — the shared ancestor

Two tables that trace back to the same upstream model are almost certainly joinable, and the join key is usually whatever that upstream produced. `fct_orders` and `dim_customers` both depend on `stg_customers` — they share a customer-id lineage, so `customer_id = customer_id` isn't a guess, it's inherited.

This is the join the query log can't tell you about: the one nobody has tried yet. A newly-created mart table has no query history. Its lineage is already there the moment dbt runs. Shared-ancestor analysis can surface joinable pairs on day one.

It also prunes the opposite mistake. Two tables with a `customer_id` column that mean different things — a user-facing customer vs an internal account ID — won't share a lineage ancestor, and the engine shouldn't propose the join regardless of name match.

Lineage is the structural signal that says "these two columns are the same column, renamed." The query log is the behavioral signal that says "and people actually join on it." Together they cover both halves of the join problem.

### From the query log — the join

This is the pantry most teams leave untouched.

Your query history contains, for free, the answer to "which two tables actually get joined, on which keys, in which direction, how often." That answer can be materialized as a first-class edge — `fct_orders` to `dim_customers` on `customer_id`, annotated with a frequency count and a last-seen timestamp — and kept alongside the structural metadata.

Assembling the package for "orders by customer tier" then doesn't require *guessing* that `customer_id = customer_id` is the join. It's reading an edge that already carries the answer: exactly this pair of tables, exactly these keys, used many times, recently. The join is not inferred from primary-key metadata (often absent) or from column-name matching (often wrong). It's recovered from what the data team actually does.

The query log gives you one more thing for free: **example queries**. The most reused SQL template for "orders by customer tier" is worth more to the model than any prose description. Include the top one or two as exemplars — the LLM is very good at pattern-matching a new question to a known-good template, and very bad at inventing one from scratch.

### From the user — the role

Same question, different correct answer, depending on who is asking.

A finance user asking "what's our revenue?" wants `fct_arr` with `is_refunded = false` and `currency = 'USD'`. A sales user asking the same question wants `fct_opportunities` with `is_closed_won = true` and `close_date` in the current quarter. If the engine hands both users the same package, one of them is getting a wrong answer dressed as a right one.

Role also resolves vocabulary. "Revenue" means recognized revenue to finance, booked revenue to sales, and gross revenue before discounts to product. One word, three different expressions, sometimes three different tables. Without knowing who's asking, the engine has no basis to pick one — and the LLM downstream has no way to recover from the wrong choice.

Role context doesn't have to be sophisticated. Even a coarse tag — which team the user sits on — should be enough to boost the right tables and inject the right default filters. The point is that role is *part of the package*, not a filter applied after the SQL exists. Once the SQL exists, it's too late to steer.

---

A good package is small — a few hundred tokens — and every token in it earns its place. That's the win. Not more context for the model, but the *right* context, assembled per question. The LLM you already have gets dramatically better not because you fed it more, but because you finally fed it exactly what it needed.

How you actually assemble the package, and how you know it's correct, is a separate problem — and a separate article.
