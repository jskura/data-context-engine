# PRD: Context Package Assembly Evaluation Framework

**Author:** Context Evaluation Team
**Date:** 2026-02-12
**Status:** Draft
**Phase:** New (parallel to existing NL2SQL eval)

---

## 1. Problem Statement

We have a sophisticated 7-step context package assembly pipeline (`POST /deep/context/generate`) that transforms a natural language question into a structured context package containing table recommendations, join paths, semantic mappings, SQL guidance, and prompt context for LLM consumption. Currently, **we have no systematic way to measure the quality of these context packages.**

The existing NL2SQL evaluation framework (`knowledge_extraction/eval/`) evaluates the downstream NL2SQL pipeline (port 8001), which consumes context packages to generate SQL. But it treats the context assembly as a black box — if SQL is wrong, we don't know whether the context package was bad or the SQL generation was bad.

**We need an evaluation framework that isolates and measures context package quality independently.**

### Why This Matters

1. **Context is the bottleneck.** An LLM can only generate correct SQL if it receives correct and complete context. A perfect SQL generator with bad context produces garbage.
2. **Multi-dimensional quality.** A context package can fail in many ways: missing tables, wrong joins, irrelevant columns, miscalibrated confidence, missed ambiguity. Each failure mode requires different measurement.
3. **Regression detection.** As we modify the pipeline (extraction strategies, traversal algorithms, packaging rules), we need to detect quality regressions quickly.
4. **Strategy comparison.** We have 3 extraction strategies (regex, embedding, llm_hybrid) and 3 embedding modes (structural, semantic, hybrid). We need data to choose the best configuration.

---

## 2. Goals

### Primary Goals

1. **Define 30-40 evaluation questions** spanning Easy → Medium → Hard → Expert difficulty, answerable by the current graph (50 dbt models, 4 source systems, 30+ metrics).
2. **Build a deterministic scoring engine** that computes precision/recall/F1 for table selection, column relevance, concept extraction, and join path correctness.
3. **Integrate LLM-as-judge** for dimensions that resist deterministic evaluation: prompt context completeness, SQL guidance quality, and overall package utility.
4. **Build an end-to-end "golden test"** that feeds context packages to an LLM, generates SQL, and validates against expected results.
5. **Produce actionable reports** with per-question, per-category, per-strategy breakdowns and regression detection.

### Non-Goals

- Evaluating the NL2SQL pipeline end-to-end (that's the existing eval)
- Testing UI rendering of context packages
- Benchmarking against external systems
- Real-time evaluation (this is a batch process)

---

## 3. Architecture Overview

```
┌─────────────────────────────────────────────────────────────────────┐
│                    Context Package Eval Loop                        │
├─────────────────────────────────────────────────────────────────────┤
│                                                                     │
│  ┌──────────────┐   ┌──────────────┐   ┌─────────────────────────┐ │
│  │  Question Set │──▶│ Eval Runner  │──▶│  Context Package        │ │
│  │  (YAML)       │   │ (HTTP→API)   │   │  (JSON response)        │ │
│  └──────────────┘   └──────────────┘   └───────────┬─────────────┘ │
│                                                     │               │
│                          ┌──────────────────────────┤               │
│                          ▼                          ▼               │
│              ┌───────────────────┐     ┌────────────────────────┐   │
│              │ Deterministic     │     │ LLM-as-Judge           │   │
│              │ Evaluator         │     │ Evaluator              │   │
│              ├───────────────────┤     ├────────────────────────┤   │
│              │ • Table P/R/F1    │     │ • Prompt completeness  │   │
│              │ • Column P/R/F1   │     │ • SQL guidance quality │   │
│              │ • Concept recall  │     │ • Overall utility      │   │
│              │ • Join correctness│     │ • End-to-end SQL test  │   │
│              │ • Confidence cal. │     │                        │   │
│              │ • Disambiguation  │     │                        │   │
│              │ • Latency         │     │                        │   │
│              └────────┬──────────┘     └───────────┬────────────┘   │
│                       │                            │                │
│                       ▼                            ▼                │
│              ┌────────────────────────────────────────────────┐     │
│              │              Unified Report                     │     │
│              │  (JSON + Markdown + score history + diffs)      │     │
│              └────────────────────────────────────────────────┘     │
│                                                                     │
└─────────────────────────────────────────────────────────────────────┘
```

---

## 4. Evaluation Dimensions

### 4.1 Deterministic Metrics (computed without LLM)

| Metric | What It Measures | Scoring Method |
|--------|-----------------|----------------|
| **Concept Extraction Recall** | Did the pipeline extract all expected business concepts? | `\|extracted ∩ expected\| / \|expected\|` |
| **Concept Extraction Precision** | Were extracted concepts relevant (no noise)? | `\|extracted ∩ expected\| / \|extracted\|` |
| **Table Selection Recall** | Were all expected tables recommended? | `\|selected ∩ expected\| / \|expected\|` |
| **Table Selection Precision** | Were recommended tables all relevant (no noise)? | `\|selected ∩ expected\| / \|selected\|` |
| **Column Relevance Recall** | Were expected columns marked as relevant? | `\|relevant ∩ expected\| / \|expected\|` |
| **Join Path Coverage** | Were expected join paths discovered? | Binary per expected join + confidence check |
| **Semantic Mapping Coverage** | Were concepts mapped to glossary terms/metrics? | `\|mapped concepts\| / \|expected mappings\|` |
| **Disambiguation Detection** | Did the pipeline detect ambiguity when expected? | Binary: detected or not |
| **Confidence Calibration** | Does confidence correlate with actual quality? | `\|confidence - composite_quality_score\|` (lower = better) |
| **Latency** | Processing time within thresholds | Pass/fail against category-specific SLA |

### 4.2 LLM-as-Judge Metrics

| Metric | What It Measures | Prompt Strategy |
|--------|-----------------|----------------|
| **Prompt Context Completeness** | Does `prompt_context` contain sufficient info to write correct SQL? | Present question + prompt_context, ask: "Could you write correct SQL from this?" Score 1-5 |
| **SQL Guidance Quality** | Are `sql_guidance` hints correct and useful? | Present question + sql_guidance + schema, ask: "Are these hints accurate?" Score 1-5 |
| **Warning Usefulness** | Are warnings actionable? | Present warnings + context, ask: "Are these warnings helpful and accurate?" Score 1-5 |
| **Overall Package Utility** | Holistic quality assessment | Present full package, ask: "Rate this context package for answering the question." Score 1-5 |

### 4.3 End-to-End Golden Test

The ultimate validation: **feed the context package to an LLM, ask it to generate SQL, and check whether the SQL is semantically correct.**

```
Question → Context Package → LLM (generate SQL) → Compare with Expected SQL
```

Comparison method: LLM-as-judge with structured rubric, NOT string matching. Two SQL queries can be semantically equivalent while looking completely different.

---

## 5. Evaluation Question Set Design

### 5.1 Design Principles

1. **Grounded in the actual graph.** Every question must be answerable by entities that exist in our Neo4j instance (50 dbt models from `modern_saas_analytics`).
2. **Graduated difficulty.** Even distribution across Easy/Medium/Hard/Expert to create a meaningful scoring curve.
3. **Multi-dimensional coverage.** Questions should exercise different pipeline capabilities: concept extraction, multi-table joins, role personalization, temporal reasoning, disambiguation.
4. **Deterministic expected answers.** Each question has explicit expected tables, columns, joins, concepts, and (where applicable) reference SQL.
5. **Reusable from existing question bank.** Adapt relevant questions from `demo/data/BUSINESS_QUESTIONS.md` (75 questions) rather than inventing from scratch.

### 5.2 Difficulty Levels

| Level | Characteristics | Expected Tables | Expected Joins | Ambiguity | Example |
|-------|----------------|-----------------|----------------|-----------|---------|
| **Easy** | Single fact table, one metric, simple filter | 1-2 | 0-1 | None | "What is total MRR?" |
| **Medium** | Dimension join required, temporal filter, or light aggregation | 2-3 | 1-2 | Possible | "What was MRR by segment last quarter?" |
| **Hard** | Cross-system join, multiple metrics, role-dependent, or disambiguation required | 3-5 | 2-4 | Expected | "Do high-support-volume customers churn more?" |
| **Expert** | Multi-system entity resolution, derived metrics, complex temporal logic, multiple ambiguities | 4-7 | 3-5+ | Multiple | "What's net revenue retention by cohort with expansion breakdown vs. prior year?" |

### 5.3 Category Coverage

| Category | # Questions | Focus |
|----------|------------|-------|
| **Single-Metric Lookup** | 6 | Concept extraction accuracy, table selection for simple queries |
| **Dimension Joins** | 6 | Join path discovery, date filtering, dimension resolution |
| **Cross-System Analysis** | 6 | Multi-source entity resolution, complex joins across Stripe/SFDC/Segment/Zendesk |
| **Revenue Disambiguation** | 5 | Disambiguation detection, alternative presentation, correct default per role |
| **Role Personalization** | 5 | Same question returns different tables/metrics per role |
| **Temporal Reasoning** | 4 | Calendar vs fiscal, rolling windows, period-over-period |
| **Semantic Layer** | 4 | Metric resolution, saved query matching, measure/dimension discovery |
| **Definition Ambiguity** | 4 | "Active customer" (5 definitions), "churn rate" (4 definitions), etc. |
| **TOTAL** | **40** | |

### 5.4 The 40 Evaluation Questions

#### Category 1: Single-Metric Lookup (Easy)

**CPE-01: "What is our total MRR?"**
- Difficulty: Easy
- Expected concepts: `["mrr"]`
- Expected tables: `["fct_mrr"]`
- Expected columns: `["mrr_amount"]`
- Expected joins: none
- Expected disambiguation: none
- Expected confidence: >= 0.85
- Reference SQL: `SELECT SUM(mrr_amount) AS total_mrr FROM fct_mrr WHERE month_date = (SELECT MAX(month_date) FROM fct_mrr)`

**CPE-02: "How many customers do we have?"**
- Difficulty: Easy
- Expected concepts: `["customers", "count"]`
- Expected tables: `["dim_customers"]`
- Expected columns: `["customer_key", "is_active"]` (or similar active flag)
- Expected joins: none
- Expected disambiguation: should_detect (billing vs product vs CRM customers)
- Expected confidence: >= 0.70 (ambiguous)
- Reference SQL: `SELECT COUNT(DISTINCT customer_key) FROM dim_customers WHERE is_current = TRUE`

**CPE-03: "What is our current ARR?"**
- Difficulty: Easy
- Expected concepts: `["arr"]`
- Expected tables: `["fct_arr"]`
- Expected columns: `["arr_value"]`
- Expected joins: none
- Expected disambiguation: none
- Expected confidence: >= 0.85
- Reference SQL: `SELECT SUM(arr_value) FROM fct_arr WHERE month_date = (SELECT MAX(month_date) FROM fct_arr)`

**CPE-04: "How many support tickets were opened this month?"**
- Difficulty: Easy
- Expected concepts: `["support tickets", "this month"]`
- Expected tables: `["fct_tickets"]`
- Expected columns: `["ticket_id", "created_at"]`
- Expected joins: none
- Expected disambiguation: none
- Expected confidence: >= 0.85
- Reference SQL: `SELECT COUNT(*) FROM fct_tickets WHERE DATE_TRUNC(created_at, MONTH) = DATE_TRUNC(CURRENT_DATE(), MONTH)`

**CPE-05: "What is our logo churn rate?"**
- Difficulty: Easy
- Expected concepts: `["churn rate", "logo"]`
- Expected tables: `["fct_churn"]`
- Expected columns: `["customer_id", "churn_date"]`
- Expected joins: none
- Expected disambiguation: none (specific: "logo" disambiguates from revenue churn)
- Expected confidence: >= 0.80
- Reference SQL: `SELECT COUNT(DISTINCT customer_id) / (SELECT COUNT(DISTINCT customer_id) FROM dim_customers WHERE is_active = TRUE) FROM fct_churn WHERE churn_date >= DATE_TRUNC(CURRENT_DATE(), MONTH)`

**CPE-06: "Show me DAU/MAU ratio"**
- Difficulty: Easy
- Expected concepts: `["dau", "mau", "ratio"]`
- Expected tables: `["fct_usage"]` or `["rpt_product_engagement"]`
- Expected columns: `["user_id", "event_date"]`
- Expected joins: none
- Expected disambiguation: none
- Expected confidence: >= 0.80
- Expected metric_match: `dau_mau_ratio` (semantic layer derived metric)
- Reference SQL: `SELECT COUNT(DISTINCT CASE WHEN event_date = CURRENT_DATE() THEN user_id END) / NULLIF(COUNT(DISTINCT CASE WHEN event_date >= DATE_SUB(CURRENT_DATE(), INTERVAL 30 DAY) THEN user_id END), 0) FROM fct_usage`

#### Category 2: Dimension Joins (Medium)

**CPE-07: "What was MRR by customer segment last quarter?"**
- Difficulty: Medium
- Expected concepts: `["mrr", "segment", "last quarter"]`
- Expected tables: `["fct_mrr", "dim_customers", "dim_dates"]`
- Expected columns: `["mrr_amount", "segment", "month_date", "year_quarter"]`
- Expected joins: `[("fct_mrr.customer_id", "dim_customers.customer_id"), ("fct_mrr.month_date", "dim_dates.date_key")]`
- Expected disambiguation: none
- Expected confidence: >= 0.80
- Reference SQL: `SELECT c.segment, SUM(m.mrr_amount) FROM fct_mrr m JOIN dim_customers c ON m.customer_id = c.customer_id JOIN dim_dates d ON m.month_date = d.date_key WHERE d.year_quarter = '2025-Q4' GROUP BY c.segment`

**CPE-08: "Show revenue by plan tier over the last 6 months"**
- Difficulty: Medium
- Expected concepts: `["revenue", "plan tier", "6 months"]`
- Expected tables: `["fct_mrr", "dim_plans"]` or `["fct_revenue", "dim_plans"]`
- Expected columns: `["mrr_amount", "plan_tier", "month_date"]`
- Expected joins: `[("fct_mrr.plan_id", "dim_plans.plan_id")]` (or via dim_customers)
- Expected disambiguation: possible (revenue type)
- Expected confidence: >= 0.75
- Reference SQL: `SELECT p.plan_tier, DATE_TRUNC(m.month_date, MONTH) as month, SUM(m.mrr_amount) FROM fct_mrr m JOIN dim_plans p ON m.plan_id = p.plan_id WHERE m.month_date >= DATE_SUB(CURRENT_DATE(), INTERVAL 6 MONTH) GROUP BY 1, 2 ORDER BY 2, 1`

**CPE-09: "Average ticket resolution time by priority"**
- Difficulty: Medium
- Expected concepts: `["resolution time", "priority", "tickets"]`
- Expected tables: `["fct_tickets"]`
- Expected columns: `["resolution_time_hours", "priority", "ticket_id"]`
- Expected joins: none (single table)
- Expected disambiguation: none
- Expected confidence: >= 0.80
- Reference SQL: `SELECT priority, AVG(resolution_time_hours) FROM fct_tickets WHERE status = 'closed' GROUP BY priority`

**CPE-10: "Which customer segments have the highest expansion revenue?"**
- Difficulty: Medium
- Expected concepts: `["expansion", "revenue", "segment"]`
- Expected tables: `["fct_expansion", "dim_customers"]`
- Expected columns: `["expansion_amount", "segment", "customer_id"]`
- Expected joins: `[("fct_expansion.customer_id", "dim_customers.customer_id")]`
- Expected disambiguation: none
- Expected confidence: >= 0.80
- Reference SQL: `SELECT c.segment, SUM(e.expansion_amount) FROM fct_expansion e JOIN dim_customers c ON e.customer_id = c.customer_id GROUP BY c.segment ORDER BY 2 DESC`

**CPE-11: "Top 10 customers by ARR"**
- Difficulty: Medium
- Expected concepts: `["customers", "arr", "top"]`
- Expected tables: `["fct_arr", "dim_customers"]`
- Expected columns: `["arr_value", "customer_name", "customer_id"]`
- Expected joins: `[("fct_arr.customer_id", "dim_customers.customer_id")]`
- Expected disambiguation: none
- Expected confidence: >= 0.85
- Reference SQL: `SELECT c.customer_name, SUM(a.arr_value) as total_arr FROM fct_arr a JOIN dim_customers c ON a.customer_id = c.customer_id WHERE a.month_date = (SELECT MAX(month_date) FROM fct_arr) GROUP BY 1 ORDER BY 2 DESC LIMIT 10`

**CPE-12: "New customers acquired each month this year"**
- Difficulty: Medium
- Expected concepts: `["new customers", "monthly", "this year"]`
- Expected tables: `["dim_customers", "dim_dates"]`
- Expected columns: `["customer_id", "created_date", "month_start_date"]`
- Expected joins: `[("dim_customers.created_date", "dim_dates.date_key")]`
- Expected disambiguation: possible ("new" = Stripe signup vs SFDC won vs first login)
- Expected confidence: >= 0.75
- Reference SQL: `SELECT DATE_TRUNC(created_date, MONTH) as month, COUNT(DISTINCT customer_id) FROM dim_customers WHERE EXTRACT(YEAR FROM created_date) = EXTRACT(YEAR FROM CURRENT_DATE()) GROUP BY 1 ORDER BY 1`

#### Category 3: Cross-System Analysis (Hard)

**CPE-13: "Do customers with high support ticket volume churn more?"**
- Difficulty: Hard
- Expected concepts: `["support tickets", "churn", "customers", "correlation"]`
- Expected tables: `["fct_tickets", "fct_churn", "dim_customers"]`
- Expected columns: `["ticket_id", "customer_id", "churn_date"]`
- Expected joins: `[("fct_tickets.customer_id", "dim_customers.customer_id"), ("fct_churn.customer_id", "dim_customers.customer_id")]`
- Source systems: Zendesk + Stripe
- Expected disambiguation: none
- Expected confidence: >= 0.70
- Reference SQL: `WITH ticket_counts AS (SELECT customer_id, COUNT(*) as ticket_count FROM fct_tickets GROUP BY 1), churn_status AS (SELECT customer_id, 1 as churned FROM fct_churn) SELECT CASE WHEN tc.ticket_count >= 10 THEN 'high' WHEN tc.ticket_count >= 3 THEN 'medium' ELSE 'low' END as support_volume, COUNT(DISTINCT tc.customer_id) as customers, COUNT(DISTINCT cs.customer_id) as churned FROM ticket_counts tc LEFT JOIN churn_status cs ON tc.customer_id = cs.customer_id GROUP BY 1`

**CPE-14: "What's the relationship between product engagement and expansion revenue?"**
- Difficulty: Hard
- Expected concepts: `["engagement", "expansion", "revenue", "correlation"]`
- Expected tables: `["fct_usage", "fct_expansion", "dim_customers"]` or `["fct_adoption", "fct_expansion", "dim_customers"]`
- Expected columns: `["user_id", "event_count", "expansion_amount", "customer_id"]`
- Expected joins: `[("fct_usage.customer_id", "dim_customers.customer_id"), ("fct_expansion.customer_id", "dim_customers.customer_id")]`
- Source systems: Segment + Stripe
- Expected disambiguation: possible (engagement definition)
- Expected confidence: >= 0.65

**CPE-15: "Which features are used most by our highest-value Enterprise customers?"**
- Difficulty: Hard
- Expected concepts: `["features", "usage", "enterprise", "highest value", "customers"]`
- Expected tables: `["fct_feature_usage", "fct_arr", "dim_customers"]` or `["fct_adoption", "fct_arr", "dim_customers"]`
- Expected columns: `["feature_name", "usage_count", "arr_value", "segment"]`
- Expected joins: `[("fct_feature_usage.customer_id", "dim_customers.customer_id"), ("fct_arr.customer_id", "dim_customers.customer_id")]`
- Source systems: Segment + Stripe
- Expected disambiguation: none
- Expected confidence: >= 0.70

**CPE-16: "How does deal size in CRM correlate with actual subscription value?"**
- Difficulty: Hard
- Expected concepts: `["deal size", "crm", "subscription", "value"]`
- Expected tables: `["stg_sfdc__opportunities", "fct_arr", "dim_customers", "dim_accounts"]`
- Expected columns: `["opportunity_amount", "arr_value", "account_id", "customer_id"]`
- Expected joins: `[("stg_sfdc__opportunities.account_id", "dim_accounts.account_id"), ("dim_accounts.customer_id", "dim_customers.customer_id"), ("fct_arr.customer_id", "dim_customers.customer_id")]`
- Source systems: Salesforce + Stripe
- Expected disambiguation: none
- Expected confidence: >= 0.65

**CPE-17: "CSAT score for Enterprise customers vs their ARR contribution"**
- Difficulty: Hard
- Expected concepts: `["csat", "enterprise", "arr", "customers"]`
- Expected tables: `["fct_tickets", "fct_arr", "dim_customers"]` or `["int_csat__scores", "fct_arr", "dim_customers"]`
- Expected columns: `["satisfaction_rating", "arr_value", "segment", "customer_id"]`
- Expected joins: `[("fct_tickets.customer_id", "dim_customers.customer_id"), ("fct_arr.customer_id", "dim_customers.customer_id")]`
- Source systems: Zendesk + Stripe
- Expected disambiguation: none
- Expected confidence: >= 0.70

**CPE-18: "Customers who adopted more features but submitted more support tickets last quarter"**
- Difficulty: Hard
- Expected concepts: `["features", "adoption", "support tickets", "last quarter", "customers"]`
- Expected tables: `["fct_adoption", "fct_tickets", "dim_customers", "dim_dates"]`
- Expected columns: `["features_adopted", "ticket_count", "customer_id", "year_quarter"]`
- Expected joins: `[("fct_adoption.customer_id", "dim_customers.customer_id"), ("fct_tickets.customer_id", "dim_customers.customer_id")]`
- Source systems: Segment + Zendesk
- Expected disambiguation: none
- Expected confidence: >= 0.65

#### Category 4: Revenue Disambiguation (Medium-Hard)

**CPE-19: "What was our revenue last quarter?"**
- Difficulty: Medium
- Expected concepts: `["revenue", "last quarter"]`
- Expected tables: any of `["fct_revenue", "fct_mrr", "fct_arr", "fct_net_revenue", "fct_revenue_recognition"]`
- Expected columns: varies by interpretation
- Expected joins: `[("fct_*.month_date", "dim_dates.date_key")]`
- Expected disambiguation: **must detect** — 5 valid interpretations (gross, MRR, ARR, net, recognized)
- Expected alternatives: >= 3 alternative interpretations listed
- Expected confidence: 0.50-0.75 (should be lower due to ambiguity)

**CPE-20: "How much ARR did we add this month?"**
- Difficulty: Medium
- Expected concepts: `["arr", "new", "this month"]`
- Expected tables: `["fct_arr"]`
- Expected columns: `["arr_value", "movement_type", "month_date"]`
- Expected joins: none
- Expected disambiguation: should_detect ("add" = new ARR vs expansion vs gross new vs net new)
- Expected confidence: 0.60-0.80

**CPE-21: "Show me the revenue waterfall"**
- Difficulty: Medium
- Expected concepts: `["revenue", "waterfall"]`
- Expected tables: `["rpt_revenue_waterfall"]` or `["fct_arr"]`
- Expected columns: `["beginning_arr", "new_arr", "expansion_arr", "churned_arr", "ending_arr"]`
- Expected joins: none
- Expected disambiguation: none (waterfall is specific)
- Expected saved_query_match: `revenue_waterfall` (semantic layer)
- Expected confidence: >= 0.80

**CPE-22: "What's our ARPU?"**
- Difficulty: Medium
- Expected concepts: `["arpu", "revenue", "users"]`
- Expected tables: `["fct_mrr", "dim_customers"]` or `["fct_revenue", "dim_customers"]`
- Expected columns: `["mrr_amount", "customer_id"]`
- Expected joins: `[("fct_mrr.customer_id", "dim_customers.customer_id")]`
- Expected disambiguation: possible (revenue per user vs per account, revenue type)
- Expected confidence: >= 0.70

**CPE-23: "Compare billing revenue to recognized revenue"**
- Difficulty: Hard
- Expected concepts: `["billing", "revenue", "recognized", "compare"]`
- Expected tables: `["fct_revenue", "fct_revenue_recognition"]`
- Expected columns: `["gross_amount", "recognized_amount", "month_date"]`
- Expected joins: `[("fct_revenue.month_date", "fct_revenue_recognition.month_date")]`
- Expected disambiguation: none (explicit comparison)
- Expected confidence: >= 0.80

#### Category 5: Role Personalization (Hard)

**CPE-24: "What's our conversion rate?"** (run per role)
- Difficulty: Hard (role-dependent)
- Expected concepts: `["conversion rate"]`
- Role-specific expectations:
  - **Sales**: tables=`["stg_sfdc__opportunities"]`, concept=opportunity win rate
  - **Product**: tables=`["fct_usage", "dim_customers"]`, concept=trial-to-paid
  - **Marketing**: tables=`["stg_sfdc__contacts", "dim_customers"]`, concept=lead-to-customer
  - **Finance**: tables=`["fct_revenue", "stg_stripe__invoices"]`, concept=invoice-to-payment
- Expected disambiguation: **must detect** — different per role
- Expected confidence: 0.50-0.70

**CPE-25: "Show me our top customers"** (run per role)
- Difficulty: Hard (role-dependent)
- Expected concepts: `["top", "customers"]`
- Role-specific expectations:
  - **Sales**: tables=`["stg_sfdc__opportunities", "dim_accounts"]`, metric=deal size
  - **Finance**: tables=`["fct_arr", "dim_customers"]`, metric=ARR
  - **Product**: tables=`["fct_usage", "dim_customers"]`, metric=engagement
  - **Executive**: tables=`["fct_customer_health", "dim_customers"]`, metric=health score
- Expected disambiguation: **must detect**
- Expected confidence: 0.55-0.75

**CPE-26: "What needs attention this quarter?"**
- Difficulty: Hard (role-dependent)
- Expected concepts: `["attention", "quarter"]`
- Role-specific expectations:
  - **Sales**: tables related to at-risk deals, pipeline
  - **Product**: tables related to declining usage, feature adoption
  - **Finance**: tables related to revenue at risk, churn
  - **Support**: tables related to escalated tickets, SLA breaches
- Expected disambiguation: **must detect**
- Expected confidence: 0.40-0.65 (very vague)

**CPE-27: "How are we performing?"**
- Difficulty: Hard (role-dependent, vague)
- Expected concepts: `["performance"]`
- Role-specific expectations: should select different KPI tables per role
- Expected disambiguation: **must detect**
- Expected confidence: 0.35-0.60 (very vague, should produce warnings)
- Expected warnings: >= 1 warning about vagueness

**CPE-28: "Which accounts are expanding?"**
- Difficulty: Medium (role-dependent)
- Expected concepts: `["accounts", "expanding"]`
- Expected tables: `["fct_expansion", "dim_customers"]` or `["fct_arr", "dim_customers"]`
- Role-specific expectations:
  - **Sales**: includes SFDC opportunity data
  - **Finance**: focuses on ARR movement amounts
- Expected confidence: >= 0.75

#### Category 6: Temporal Reasoning (Medium-Hard)

**CPE-29: "Show me YTD performance"**
- Difficulty: Medium
- Expected concepts: `["ytd", "performance"]`
- Expected tables: depends on role but should include `dim_dates`
- Expected disambiguation: possible (fiscal vs calendar year)
- Expected temporal_filter: `year_to_date`
- Expected confidence: >= 0.60

**CPE-30: "Compare this quarter to same quarter last year"**
- Difficulty: Hard
- Expected concepts: `["quarter", "compare", "year over year"]`
- Expected tables: should include `dim_dates` and a fact table
- Expected temporal_filter: `period_over_period`
- Expected joins: must include date dimension
- Expected confidence: >= 0.65

**CPE-31: "What's our growth rate?"**
- Difficulty: Medium
- Expected concepts: `["growth rate"]`
- Expected tables: depends on interpretation (MRR/ARR/customer count growth)
- Expected disambiguation: should_detect (MoM, QoQ, YoY, CAGR)
- Expected confidence: 0.50-0.70

**CPE-32: "When did churn spike?"**
- Difficulty: Hard
- Expected concepts: `["churn", "spike", "temporal"]`
- Expected tables: `["fct_churn", "dim_dates"]` or `["fct_revenue_churn", "dim_dates"]`
- Expected disambiguation: possible (logo vs revenue churn)
- Expected intents: should include `TREND`
- Expected confidence: >= 0.65

#### Category 7: Semantic Layer (Medium)

**CPE-33: "What's our net revenue retention?"**
- Difficulty: Medium
- Expected concepts: `["net revenue retention", "nrr"]`
- Expected tables: `["fct_arr"]` or `["rpt_revenue_waterfall"]`
- Expected metric_match: `net_revenue_retention` (derived metric in semantic layer)
- Expected columns: `["arr_value", "movement_type"]`
- Expected confidence: >= 0.80
- Reference SQL: `SELECT (SUM(CASE WHEN movement_type = 'beginning' THEN arr_value ELSE 0 END) + SUM(CASE WHEN movement_type = 'expansion' THEN arr_value ELSE 0 END) - SUM(CASE WHEN movement_type IN ('churn', 'contraction') THEN ABS(arr_value) ELSE 0 END)) / NULLIF(SUM(CASE WHEN movement_type = 'beginning' THEN arr_value ELSE 0 END), 0) FROM fct_arr`

**CPE-34: "Show me the executive dashboard"**
- Difficulty: Medium
- Expected concepts: `["executive", "dashboard"]`
- Expected saved_query_match: `executive_dashboard`
- Expected tables: `["fct_arr", "dim_customers", "fct_churn"]`
- Expected metric_match: any of `["total_arr", "net_revenue_retention", "total_customers", "logo_churn_rate"]`
- Expected confidence: >= 0.75

**CPE-35: "What's our customer lifetime value?"**
- Difficulty: Medium
- Expected concepts: `["ltv", "customer", "lifetime value"]`
- Expected metric_match: `customer_lifetime_value` (derived metric)
- Expected tables: `["fct_mrr", "fct_churn", "dim_customers"]`
- Expected disambiguation: possible (actual vs projected LTV, LTV:CAC ratio)
- Expected confidence: >= 0.70

**CPE-36: "Product engagement metrics"**
- Difficulty: Medium
- Expected concepts: `["engagement", "product"]`
- Expected saved_query_match: `product_engagement`
- Expected tables: `["fct_usage", "rpt_product_engagement"]`
- Expected metric_match: any of `["weekly_active_users", "monthly_active_users", "dau_mau_ratio"]`
- Expected confidence: >= 0.75

#### Category 8: Definition Ambiguity (Hard-Expert)

**CPE-37: "How many active customers do we have?"**
- Difficulty: Expert
- Expected concepts: `["active", "customers", "count"]`
- Expected tables: depends on interpretation — all valid:
  - `dim_customers` (subscription-active from Stripe)
  - `fct_usage` (product-active-30d from Segment)
  - `fct_customer_health` (health-active, composite score)
- Expected disambiguation: **must detect** — 5+ definitions of "active"
- Expected alternatives: >= 3 interpretations listed
- Expected confidence: 0.40-0.65 (highly ambiguous)

**CPE-38: "What's our activation rate?"**
- Difficulty: Expert
- Expected concepts: `["activation", "rate"]`
- Expected tables: `["fct_usage", "dim_customers"]` or `["fct_adoption", "dim_customers"]`
- Expected disambiguation: **must detect** (first login vs first feature vs multi-feature vs value milestone)
- Expected confidence: 0.40-0.60

**CPE-39: "Is this customer healthy?"**
- Difficulty: Expert
- Expected concepts: `["customer", "health", "healthy"]`
- Expected tables: `["fct_customer_health", "dim_customers"]`
- Expected columns: `["health_score", "risk_category", "customer_id"]`
- Expected disambiguation: possible (6 health dimensions)
- Expected confidence: >= 0.70 (if customer health table exists)
- Note: Requires entity parameter (specific customer), should produce warning if not provided

**CPE-40: "Compare our Enterprise and SMB customers across all metrics"**
- Difficulty: Expert
- Expected concepts: `["enterprise", "smb", "compare", "customers", "metrics"]`
- Expected tables: `["dim_customers", "fct_mrr", "fct_churn", "fct_usage", "fct_tickets", "fct_customer_health"]`
- Expected columns: `["segment", "mrr_amount", "churn_date", "event_count", "ticket_count", "health_score"]`
- Expected joins: all tables joined via `customer_id` to `dim_customers`
- Expected disambiguation: possible ("all metrics" is vague)
- Expected confidence: 0.50-0.70 (broad query)
- Expected warnings: >= 1 about query breadth

---

## 6. Expected Answer Specification Format

Each question is defined in YAML with the following schema:

```yaml
# Context Package Evaluation Question
id: "CPE-01"
text: "What is our total MRR?"
category: single_metric_lookup
difficulty: easy

# Concept Extraction Expectations
expected_concepts:
  - text: "mrr"
    type: metric          # metric | dimension | entity | filter | temporal
    required: true        # false = bonus if found

# Table Selection Expectations
expected_tables:
  primary:                # Must be selected
    - fct_mrr
  acceptable:             # Also correct but not primary
    - int_customer__mrr_history
  unacceptable:           # Should NOT be selected (penalized if included)
    - fct_revenue_recognition

# Column Relevance Expectations (for primary tables)
expected_columns:
  fct_mrr:
    required:             # Must be marked relevant
      - mrr_amount
    expected:             # Should be marked relevant
      - month_date
      - customer_id
    irrelevant:           # Should NOT be marked relevant
      - created_at
      - updated_at

# Join Path Expectations
expected_joins:
  - from_table: fct_mrr
    to_table: dim_dates
    join_keys: ["month_date = date_key"]
    required: false       # Join is helpful but not required for this query

# Semantic Layer Expectations
expected_semantic:
  metric_match:           # Should resolve to these semantic metrics
    - total_mrr
  saved_query_match: null # Should match a saved query (null = none expected)
  glossary_terms:         # Should match glossary terms
    - "Monthly Recurring Revenue"
    - "MRR"

# Disambiguation Expectations
disambiguation:
  should_detect: false    # Should pipeline detect ambiguity?
  ambiguous_terms: []     # Which terms are ambiguous
  min_alternatives: 0     # Minimum alternative interpretations expected

# Confidence Expectations
expected_confidence:
  min: 0.80
  max: 1.00

# Role-Specific Overrides (only for role-dependent questions)
role_overrides: null
# Example for role-dependent:
# role_overrides:
#   SALES:
#     expected_tables:
#       primary: ["stg_sfdc__opportunities"]
#     expected_concepts:
#       - text: "win rate"
#         type: metric
#   FINANCE:
#     expected_tables:
#       primary: ["fct_arr"]

# Latency SLA (milliseconds)
latency_sla_ms: 5000

# Reference SQL (for end-to-end golden test)
reference_sql: |
  SELECT SUM(mrr_amount) AS total_mrr
  FROM fct_mrr
  WHERE month_date = (SELECT MAX(month_date) FROM fct_mrr)

# Tags for filtering
tags:
  - stripe
  - finance
```

---

## 7. Scoring System

### 7.1 Per-Question Scoring

Each question receives scores across multiple dimensions:

| Dimension | Weight | Scoring |
|-----------|--------|---------|
| **Concept Extraction** | 15% | F1 score of extracted vs expected concepts |
| **Table Selection** | 25% | F1 score of selected vs expected tables (primary + acceptable) |
| **Column Relevance** | 15% | F1 score of relevant columns vs expected columns |
| **Join Path Correctness** | 15% | Coverage of expected joins (binary per join) |
| **Semantic Resolution** | 10% | Coverage of expected metric/glossary matches |
| **Disambiguation** | 10% | Binary: correctly handled ambiguity (detected when should, or didn't when shouldn't) |
| **Confidence Calibration** | 10% | 1 - abs(actual_confidence - expected_midpoint) / range |

**Composite Score** = weighted sum of all dimensions (0.0 - 1.0)

### 7.2 Table Selection Scoring Detail

The table scoring is nuanced because not all table errors are equal:

```python
def score_tables(selected: list[str], expected: QuestionExpectedTables) -> dict:
    primary_found = set(selected) & set(expected.primary)
    acceptable_found = set(selected) & set(expected.acceptable)
    unacceptable_found = set(selected) & set(expected.unacceptable)
    noise = set(selected) - set(expected.primary) - set(expected.acceptable)

    recall = len(primary_found) / len(expected.primary)  # Must find primary tables
    precision = (len(primary_found) + len(acceptable_found)) / len(selected)
    penalty = 0.1 * len(unacceptable_found)  # Penalize clearly wrong tables

    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) > 0 else 0
    return {"precision": precision, "recall": recall, "f1": max(0, f1 - penalty)}
```

### 7.3 LLM-as-Judge Scoring

For each context package, an LLM evaluator receives a structured prompt:

```
You are evaluating the quality of a context package generated by an AI system.
The context package was generated for this question: "{question}"

## Context Package
{json_or_markdown_context_package}

## Evaluation Criteria

Rate each dimension on a 1-5 scale:

### 1. Prompt Context Completeness (1-5)
Does the prompt_context field contain all necessary information for an LLM to write correct SQL?
- 5: Complete schema, all relevant tables, clear join paths, correct filters
- 4: Minor omissions but workable
- 3: Missing important details but core is there
- 2: Significant gaps that would lead to incorrect SQL
- 1: Useless or misleading

### 2. SQL Guidance Quality (1-5)
Are the SQL hints, metric expressions, and recommended filters correct?
- 5: SQL expressions are correct and directly usable
- 4: Minor syntax issues but semantically correct
- 3: Partially correct
- 2: Mostly incorrect
- 1: No guidance or completely wrong

### 3. Warning Quality (1-5)
Are warnings appropriate, actionable, and accurate?
- 5: All warnings are relevant and helpful, no missing warnings
- 4: Good warnings with minor omissions
- 3: Some useful warnings mixed with noise
- 2: Missing critical warnings or too many false warnings
- 1: No warnings when needed, or all warnings are wrong

### 4. Overall Package Utility (1-5)
Could a capable LLM produce correct SQL from this package alone?
- 5: Absolutely, the package is excellent
- 4: Very likely, with minor LLM reasoning
- 3: Possible but the LLM would need to make assumptions
- 2: Unlikely, the package is missing critical information
- 1: Impossible, the package is misleading or empty

Respond with JSON:
{
  "prompt_completeness": <1-5>,
  "prompt_completeness_reasoning": "<brief explanation>",
  "sql_guidance_quality": <1-5>,
  "sql_guidance_quality_reasoning": "<brief explanation>",
  "warning_quality": <1-5>,
  "warning_quality_reasoning": "<brief explanation>",
  "overall_utility": <1-5>,
  "overall_utility_reasoning": "<brief explanation>"
}
```

### 7.4 End-to-End Feasibility Test

For questions with `reference_sql`, a two-step feasibility test that proves the context package is sufficient:

**Step 1: SQL Generation** — Feed `prompt_context` to `gemini-3-pro-preview` with instruction: "Write a BigQuery SQL query to answer: {question}. Use only the tables, columns, and joins described in the context below."

**Step 2: Feasibility Analysis** — A second LLM call analyzes the generated SQL against the reference SQL and the context package:
   - Were the right tables used (matching reference SQL)?
   - Were the right columns/fields referenced?
   - Are the join conditions correct?
   - Is the aggregation logic sound?
   - Could this SQL actually run against BigQuery?

**Scoring:**
- `FULLY_FEASIBLE` (1.0) — Generated SQL uses correct tables, fields, joins, and aggregation
- `PARTIALLY_FEASIBLE` (0.5) — Core logic correct but missing filters, wrong granularity, or minor field issues
- `NOT_FEASIBLE` (0.0) — Wrong tables, missing critical joins, or fundamentally incorrect logic

This tests whether the context package **contains sufficient information** for an LLM to write correct SQL. No actual BigQuery execution is needed — the focus is on structural and semantic correctness of the generated SQL.

### 7.5 Aggregate Scoring

```python
class AggregateScores:
    # Overall
    mean_composite_score: float       # Weighted mean across all questions
    median_composite_score: float

    # Per dimension
    mean_concept_f1: float
    mean_table_f1: float
    mean_column_f1: float
    mean_join_coverage: float
    mean_semantic_coverage: float
    disambiguation_accuracy: float    # Correct / total disambiguation-expected questions
    mean_confidence_calibration: float

    # LLM-as-judge
    mean_prompt_completeness: float   # 1-5
    mean_sql_guidance_quality: float  # 1-5
    mean_warning_quality: float       # 1-5
    mean_overall_utility: float       # 1-5

    # End-to-end
    e2e_equivalence_rate: float       # % of golden tests scoring EQUIVALENT

    # By category
    by_category: dict[str, CategoryScores]
    # By difficulty
    by_difficulty: dict[str, DifficultyScores]
    # By strategy
    by_strategy: dict[str, StrategyScores]  # regex vs embedding vs llm_hybrid
```

---

## 8. Comparison Method: Why LLM-as-Judge + Deterministic Hybrid

### The Case for LLM-as-Judge

Some evaluation dimensions **cannot be scored deterministically**:

1. **SQL semantic equivalence.** `SELECT SUM(a) FROM t WHERE x > 1` and `SELECT SUM(a) FROM t WHERE x >= 2` may be equivalent depending on column types. String matching fails here.
2. **Prompt completeness.** Whether a prompt contains "enough" information is inherently subjective and requires understanding of what an LLM needs.
3. **Warning quality.** Whether warnings are "helpful" requires understanding the user's likely confusion.

### The Case Against Pure LLM-as-Judge

Some dimensions **should** be scored deterministically:

1. **Table selection.** Either the table was selected or it wasn't. No LLM needed.
2. **Concept extraction.** Either "revenue" was extracted or it wasn't.
3. **Confidence calibration.** Pure math.
4. **Latency.** Pure measurement.

### Our Hybrid Approach

- **60% deterministic** (concept F1, table F1, column F1, join coverage, disambiguation, confidence calibration, latency)
- **40% LLM-as-judge** (prompt completeness, SQL guidance quality, warning quality, overall utility, end-to-end golden test)

This gives us **reproducible core metrics** while still capturing semantic quality that only an LLM can assess.

### LLM-as-Judge Implementation Details

- **Model:** `gemini-3-pro-preview` (Gemini 3 Pro Preview — strongest reasoning for SQL semantic comparison)
- **SDK:** `google-generativeai` (already integrated in the codebase)
- **Temperature:** 0.0 (deterministic)
- **Structured output:** JSON response format with scores + reasoning
- **Repetitions:** Single run per judgment (no repeats — temperature=0 provides sufficient determinism)
- **Fallback:** If LLM judge is unavailable, report deterministic scores only (don't block eval)

---

## 9. Runner Script Design

### 9.1 CLI Interface

```bash
# Full evaluation
python3 scripts/context_eval.py run [OPTIONS]

# Options
--category TEXT          # Filter by category
--question TEXT          # Run single question by ID (e.g., CPE-01)
--difficulty TEXT        # Filter by difficulty (easy, medium, hard, expert)
--role TEXT              # Run only this role
--strategy TEXT          # Override extraction strategy (regex, embedding, llm_hybrid)
--embedding-mode TEXT    # Override embedding mode (structural, semantic, hybrid)
--graph-url TEXT         # Graph API base URL (default: http://localhost:8000/api/v1)
--output-dir TEXT        # Output directory (default: reports/context_eval)
--timeout FLOAT          # Per-question timeout (default: 15.0)
--skip-llm-judge         # Skip LLM-as-judge evaluation (deterministic only)
--skip-e2e               # Skip end-to-end golden test
--concurrency INT        # Parallel API calls (default: 1)
--verbose, -v            # Verbose logging

# Score history
python3 scripts/context_eval.py history

# Latest scorecard with delta
python3 scripts/context_eval.py scores

# Compare two reports
python3 scripts/context_eval.py diff REPORT_A REPORT_B

# Strategy comparison (run all 3 strategies and compare)
python3 scripts/context_eval.py compare-strategies [OPTIONS]
```

### 9.2 Execution Flow

**Total runs:** 40 questions × 6 roles = **240 runs per evaluation**

```
1. Load questions from YAML file
2. Pre-flight: health check Graph API (port 8000)
3. For each question × role combination (240 total):
   a. POST /api/v1/deep/context/generate
      {
        "question": question.text,
        "user_role": role,
        "extraction_strategy": strategy,
        "embedding_mode": mode,
        "enable_embeddings": true,
        "include_examples": true,
        "include_lineage": true,
        "include_quality_info": true
      }
   b. Parse response into ContextPackage
   c. Run deterministic evaluator (with role_overrides if applicable)
   d. (Optional) Run LLM-as-judge evaluator via gemini-3-pro-preview
   e. (Optional) Run end-to-end feasibility test
4. Aggregate scores (overall, by category, by difficulty, by role, by strategy)
5. Submit feedback to graph (positive/negative signals for table selections)
6. Generate reports (JSON + Markdown)
7. Print summary
```

### 9.3 Strategy Comparison Mode

A special mode that runs the same questions across all 3 extraction strategies and produces a comparison table:

```
| Metric              | regex   | embedding | llm_hybrid |
|---------------------|---------|-----------|------------|
| Mean Composite      | 0.72    | 0.78      | 0.81       |
| Table F1            | 0.80    | 0.83      | 0.85       |
| Concept F1          | 0.65    | 0.79      | 0.84       |
| Disambig Accuracy   | 0.60    | 0.70      | 0.82       |
| Avg Latency         | 120ms   | 890ms     | 2100ms     |
| LLM Overall Utility | 3.2     | 3.8       | 4.1        |
```

---

## 10. Report Format

### 10.1 JSON Report

```json
{
  "metadata": {
    "timestamp": "2026-02-12T14:00:00Z",
    "git_commit": "abc1234",
    "extraction_strategy": "regex",
    "embedding_mode": "hybrid",
    "questions_count": 40,
    "roles_tested": ["SALES", "MARKETING", "FINANCE", "ENGINEERING", "DATA", "EXECUTIVE"],
    "total_runs": 240
  },
  "summary": {
    "mean_composite_score": 0.74,
    "mean_concept_f1": 0.82,
    "mean_table_f1": 0.78,
    "mean_column_f1": 0.71,
    "mean_join_coverage": 0.68,
    "mean_semantic_coverage": 0.65,
    "disambiguation_accuracy": 0.73,
    "mean_confidence_calibration": 0.81,
    "mean_prompt_completeness": 3.8,
    "mean_sql_guidance_quality": 3.5,
    "mean_overall_utility": 3.7,
    "e2e_equivalence_rate": 0.62,
    "mean_latency_ms": 450,
    "error_rate": 0.05
  },
  "by_category": { ... },
  "by_difficulty": { ... },
  "by_strategy": { ... },
  "results": [ ... ]
}
```

### 10.2 Markdown Report

```markdown
# Context Package Evaluation Report — 2026-02-12

**Git Commit**: `abc1234` | **Strategy**: regex | **Runs**: 240 (40 questions × 6 roles)

## Summary

| Metric | Score |
|--------|-------|
| Composite Score | **0.74** |
| Concept F1 | 0.82 |
| Table F1 | 0.78 |
| Column F1 | 0.71 |
| Join Coverage | 0.68 |
| Disambiguation Accuracy | 73% |
| Confidence Calibration | 0.81 |
| LLM: Prompt Completeness | 3.8/5 |
| LLM: Overall Utility | 3.7/5 |
| E2E Equivalence | 62% |
| Avg Latency | 450ms |

## By Difficulty

| Difficulty | # | Composite | Table F1 | Concept F1 | E2E |
|------------|---|-----------|----------|------------|-----|
| Easy | 6 | 0.91 | 0.95 | 0.93 | 85% |
| Medium | 14 | 0.79 | 0.82 | 0.85 | 70% |
| Hard | 14 | 0.65 | 0.70 | 0.76 | 50% |
| Expert | 6 | 0.52 | 0.58 | 0.67 | 30% |

## Top Failures

- **CPE-37** "How many active customers?" — composite=0.35, missed 3/5 disambiguation alternatives
- **CPE-16** "Deal size CRM vs subscription" — composite=0.40, missing SFDC→Stripe join path
```

---

## 11. File Structure

```
knowledge_extraction/eval/
├── __init__.py                    # existing
├── models.py                      # existing (NL2SQL models)
├── questions.py                   # existing (NL2SQL question loader)
├── runner.py                      # existing (NL2SQL runner)
├── evaluator.py                   # existing (NL2SQL evaluator)
├── feedback.py                    # existing (NL2SQL feedback)
├── reporter.py                    # existing (NL2SQL reporter)
├── tracker.py                     # existing (NL2SQL tracker)
├── enrichment.py                  # existing (enrichment trigger)
│
├── context/                       # NEW — Context Package Eval
│   ├── __init__.py
│   ├── models.py                  # ContextEvalQuestion, ContextEvalResult, ContextEvalReport
│   ├── questions.py               # YAML question loader
│   ├── runner.py                  # Async HTTP runner (calls /deep/context/generate)
│   ├── deterministic_evaluator.py # F1 scoring for tables, concepts, columns, joins
│   ├── llm_judge.py               # LLM-as-judge evaluator (prompt completeness, SQL quality)
│   ├── e2e_golden.py              # End-to-end golden test (generate SQL from context → compare)
│   ├── evaluator.py               # Orchestrates deterministic + LLM + E2E scoring
│   ├── feedback.py                # Feedback ingestion (positive/negative signals to graph)
│   ├── reporter.py                # JSON + Markdown report generation
│   └── tracker.py                 # Score history tracking
│
├── context_questions.yaml         # NEW — 40 evaluation questions with expected answers
│
scripts/
├── context_eval.py                # NEW — CLI entry point (Click)
├── run_context_eval.sh            # NEW — Shell wrapper

reports/
├── context_eval/                  # NEW — Report output directory
│   ├── context_eval_YYYYMMDD_HHMMSS.json
│   └── context_eval_YYYYMMDD_HHMMSS.md
```

---

## 12. Implementation Plan

### Phase 1: Foundation (Week 1)
1. Define data models (`context/models.py`) — question schema, result schema, report schema
2. Build YAML question loader (`context/questions.py`)
3. Write all 40 questions in `context_questions.yaml` with expected answers
4. Build HTTP runner (`context/runner.py`) — calls `/deep/context/generate`

### Phase 2: Deterministic Scoring (Week 1-2)
5. Build deterministic evaluator (`context/deterministic_evaluator.py`)
   - Concept extraction F1
   - Table selection F1 (with primary/acceptable/unacceptable tiers)
   - Column relevance F1
   - Join path coverage
   - Semantic mapping coverage
   - Disambiguation accuracy
   - Confidence calibration
6. Build report generator (`context/reporter.py`)
7. Build CLI entry point (`scripts/context_eval.py`)

### Phase 3: LLM-as-Judge (Week 2)
8. Build LLM judge (`context/llm_judge.py`)
   - Prompt completeness evaluation
   - SQL guidance quality evaluation
   - Warning quality evaluation
   - Overall utility evaluation
9. Build end-to-end golden test (`context/e2e_golden.py`)
   - SQL generation from context package
   - Semantic SQL comparison via LLM

### Phase 4: Integration & Polish (Week 2-3)
10. Build unified evaluator (`context/evaluator.py`) — orchestrates all three
11. Build score tracker (`context/tracker.py`)
12. Build strategy comparison mode
13. Write shell wrapper (`scripts/run_context_eval.sh`)
14. Write unit tests for all components

---

## 13. Question Maintenance

### Adding New Questions

Questions live in `knowledge_extraction/eval/context_questions.yaml`. To add a question:
1. Choose an ID following the `CPE-XX` pattern (next available number)
2. Define all expected fields (concepts, tables, columns, joins, etc.)
3. Tag with appropriate category, difficulty, and source systems
4. Run `python3 scripts/context_eval.py run --question CPE-XX` to validate

### Updating Expected Answers

As the graph evolves (new tables, better resolution), expected answers may need updating. The YAML format makes this straightforward — edit the expected fields and re-run.

### Relationship to BUSINESS_QUESTIONS.md

The 40 context eval questions are **derived from but independent of** the 75 NL2SQL business questions. Some overlap (e.g., CPE-19 ≈ Q1.1), but context eval questions are specifically designed to test context package dimensions, not NL2SQL pipeline behavior.

---

## 14. Success Criteria

| Metric | Target (v1) | Stretch |
|--------|-------------|---------|
| Mean Table F1 | >= 0.75 | >= 0.85 |
| Mean Concept F1 | >= 0.70 | >= 0.80 |
| Disambiguation Accuracy | >= 0.65 | >= 0.80 |
| LLM Overall Utility | >= 3.5/5 | >= 4.0/5 |
| E2E Equivalence Rate | >= 0.50 | >= 0.70 |
| Easy Questions Composite | >= 0.85 | >= 0.95 |
| Hard Questions Composite | >= 0.55 | >= 0.70 |
| P95 Latency | < 5000ms | < 2000ms |

---

## 15. Risks and Mitigations

| Risk | Impact | Mitigation |
|------|--------|------------|
| LLM-as-judge inconsistency | Flaky scores across runs | temperature=0 for determinism; single call per judgment |
| Graph state varies between runs | Different results for same question | Run eval against known graph snapshot; document entity counts |
| Expected answers too rigid | False negatives for valid alternatives | Three-tier table scoring (primary/acceptable/unacceptable); flexible concept matching |
| LLM judge costs at scale | Budget overrun | Judge only on subset (--skip-llm-judge for quick runs); cache judgments |
| E2E feasibility test requires LLM | Adds cost + latency | E2E is optional (--skip-e2e); deterministic metrics always available |
| Neo4j not running | All tests fail | Pre-flight health check; clear error message |

---

## 16. Dependencies

- **Neo4j** must be running with graph data loaded
- **Graph API** must be running on port 8000
- **Python packages**: `httpx`, `click`, `pyyaml`, `pydantic` (all already in requirements)
- **For LLM judge + E2E**: `google-generativeai` SDK with `gemini-3-pro-preview` model (SDK already integrated; model ID update only)

---

## 17. Resolved Design Decisions

| Decision | Resolution | Rationale |
|----------|-----------|-----------|
| **LLM for judge** | `gemini-3-pro-preview` | Strongest reasoning for SQL semantic comparison |
| **LLM SDK** | `google-generativeai` (existing) | Already integrated, drop-in model ID change |
| **Judge repetitions** | 1 run, no repeats | temperature=0 sufficient; saves cost and time |
| **Roles tested** | All 6 roles × all 40 questions = 240 runs | Comprehensive coverage; user preference |
| **E2E approach** | Two-step feasibility: generate SQL → analyze correctness | Proves context sufficiency without BQ execution |
| **Feedback loop** | Yes, submit positive/negative signals to graph | Closes learning loop, mirrors NL2SQL eval pattern |
| **Question format** | YAML file | Human-readable, git-diff friendly |
| **CLI design** | Standalone `scripts/context_eval.py` | Clean separation from NL2SQL eval |

## 18. Open Questions

1. **Should we cache LLM judge results?**
   Recommendation: Yes, cache by (question_id, context_package_hash) to avoid re-judging identical packages. Invalidate on question or pipeline changes.

2. **How often should the full eval run?**
   Recommendation: After every pipeline change (extraction strategy, traversal logic, packaging rules). Quick deterministic run takes ~5 min; full with LLM judge takes ~10 min (240 runs).
