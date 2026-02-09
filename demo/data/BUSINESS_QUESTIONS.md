# SaaS Analytics Business Questions

Business questions designed to exercise the Knowledge Graph's ability to disambiguate terms,
navigate cross-system joins, apply role-based context, and discover paths across the 4-system
SaaS analytics pipeline (Salesforce, Stripe, Segment, Zendesk).

**Target Schema:** `modern_saas_analytics` dbt project (50 models, 23 mart tables)
**Source Systems:** Salesforce CRM, Stripe Billing, Segment Product Analytics, Zendesk Support

---

## Table of Contents

1. [Revenue Disambiguation](#1-revenue-disambiguation-questions) (10)
2. [Churn & Retention](#2-churn--retention-questions) (8)
3. [Cross-System Join Questions](#3-cross-system-join-questions) (12)
4. [Role-Dependent Questions](#4-role-dependent-questions) (10)
5. [Temporal Ambiguity](#5-temporal-ambiguity-questions) (6)
6. [Aggregation Ambiguity](#6-aggregation-ambiguity-questions) (8)
7. [Customer Identity Questions](#7-customer-identity-questions) (6)
8. [Definition Ambiguity Questions](#8-definition-ambiguity-questions) (15)

**Total: 75 questions**

---

## 1. Revenue Disambiguation Questions

The dbt project produces **5 different revenue tables**. "Revenue" is the most ambiguous term.

### 1.1 "What was our revenue last quarter?"

**Ambiguous Term:** `revenue`

| Interpretation | dbt Table | Metric | Who Uses It |
|----------------|-----------|--------|-------------|
| Gross Revenue | `fct_revenue` | `gross_amount` | Product team |
| MRR | `fct_mrr` | `mrr_amount` | Sales team |
| ARR | `fct_arr` | `arr_value` | Board/Investors |
| Net Revenue | `fct_net_revenue` | `net_amount` | Finance team |
| Recognized Revenue | `fct_revenue_recognition` | `recognized_amount` | CFO/Accounting |

**Graph Navigation:**
```
glossary:revenue → RESOLVES_TO → [5 interpretations]
                 → PREFERRED_BY_ROLE → role context
                 → MAPS_TO_COLUMN → fct_revenue.gross_amount | fct_mrr.mrr_amount | ...
```

**Disambiguation Prompt:** "Do you mean gross revenue (top-line), MRR (monthly recurring), ARR (annualized), net revenue (after refunds), or recognized revenue (GAAP-compliant)?"

**Source Path:** Stripe invoices + charges → `stg_stripe__invoices` → `int_revenue__daily` → `fct_revenue`

---

### 1.2 "How much ARR did we add this month?"

**Ambiguous Term:** `add` — New ARR vs. Expansion ARR vs. Both

| Interpretation | dbt Table | Column | Meaning |
|----------------|-----------|--------|---------|
| New Customer ARR | `rpt_revenue_waterfall` | `new_arr` | First-time customers |
| Expansion ARR | `rpt_revenue_waterfall` | `expansion_arr` | Upsells from existing |
| Gross New ARR | `rpt_revenue_waterfall` | `gross_new_arr` | New + Expansion |
| Net New ARR | `rpt_revenue_waterfall` | `net_new_arr` | New + Expansion - Churn - Contraction |

**Source Path:** Stripe subscriptions → `int_customer__mrr_history` → `int_arr__movements` → `rpt_revenue_waterfall`

---

### 1.3 "What's our revenue run rate?"

**Ambiguities:**
- Current month MRR × 12? (`fct_mrr` → annualize)
- Last 3 months average × 4? (quarterly extrapolation)
- Trailing 12 months? (actual, not projected)
- Including or excluding churned revenue?

**Tables Involved:** `fct_mrr`, `fct_arr`, `rpt_revenue_waterfall`

---

### 1.4 "Show me revenue by segment"

**Ambiguities:**
- Which revenue? (gross / MRR / ARR / net)
- Which segment definition? (`dim_customers.segment` is MRR-based: SMB < $100, Mid-Market $100-$999, Enterprise $1000+)
- Current segment or segment-at-time-of-revenue? (SCD Type 2 in `dim_customers`)

**Cross-System:** Segment is derived from Stripe MRR in `int_customer__spine`, not from Salesforce

---

### 1.5 "How much deferred revenue do we have?"

**Direct Answer:** `fct_revenue_recognition.deferred_amount`
**Calculation:** Annual contracts billed upfront, recognized monthly
**Source:** Stripe subscriptions with annual billing → `fct_revenue_recognition`

---

### 1.6 "What's our ARPU?"

**Ambiguities:**
- Revenue per user (Segment users) or per customer (Stripe customers)?
- Which revenue metric? (gross / MRR / ARR)
- Active users only or all users?
- `dim_users` (Segment, 10K) vs `dim_customers` (Stripe, 10K) — different entities!

**Tables:** `fct_revenue` + `dim_users` OR `fct_mrr` + `dim_customers`

---

### 1.7 "Revenue trend by plan tier"

**Direct Path:** `fct_revenue` joins to `dim_customers` on `customer_key` (point-in-time via SCD)
**Plan Tiers:** Free, Basic, Pro, Enterprise (derived from Stripe `plan_id` in `dim_plans`)
**Ambiguity:** Gross or net revenue? Monthly or daily grain?

---

### 1.8 "What's the revenue impact of our pricing change?"

**Requires:**
1. `rpt_revenue_waterfall` — expansion vs. contraction movements
2. `fct_arr` — `movement_type` shows New/Expansion/Contraction/Churn
3. Time filter around pricing change date
4. Compare before/after cohorts

**Cross-System:** Stripe subscription plan changes → ARR movements

---

### 1.9 "How much revenue is at risk?"

**Interpretations:**
| Interpretation | Source | Calculation |
|----------------|--------|-------------|
| Churning customer ARR | `fct_customer_health` | SUM(mrr_amount * 12) WHERE risk_category IN ('At Risk', 'Critical') |
| Delinquent customer ARR | `dim_customers` + Stripe | WHERE delinquent = true |
| Declining usage ARR | `fct_customer_health` | WHERE usage_declining = true |
| Past-due invoice amount | `stg_stripe__invoices` | WHERE status = 'open' AND due_date < today |

**Cross-System:** Health score combines Stripe billing + Segment usage + Zendesk support signals

---

### 1.10 "Compare our billing vs. recognized revenue"

**Direct:** `fct_revenue_recognition` has both `billing_amount` and `recognized_amount`
**Also:** `recognition_vs_billing_variance` column
**Source:** Stripe invoices → revenue recognition rules for annual vs. monthly contracts

---

## 2. Churn & Retention Questions

The dbt project has **3 different churn concepts** and multiple retention metrics.

### 2.1 "What's our churn rate?"

| Interpretation | dbt Table | Metric | Definition |
|----------------|-----------|--------|------------|
| Logo Churn | `fct_churn` | count of events | Customers who canceled |
| Revenue Churn (Gross) | `fct_revenue_churn` | `gross_revenue_churn_rate` | MRR lost from cancellations |
| Revenue Churn (Net) | `fct_revenue_churn` | `net_revenue_churn_rate` | Churn + Contraction - Expansion |
| User Churn | `dim_users` | `is_active_30d = false` | Users inactive 30+ days |

**Disambiguation Prompt:** "Do you mean logo churn (customer count), gross revenue churn (ARR lost), net revenue churn (including expansion offset), or user inactivity?"

---

### 2.2 "What's our retention rate?"

**Interpretations:**
- Logo retention: 100% - logo churn rate (`fct_revenue_churn.logo_churn_rate`)
- Net Dollar Retention (NDR): (`fct_revenue_churn.net_dollar_retention`) — THE key SaaS metric
- User retention: active users month-over-month (`rpt_product_engagement`)
- Cohort retention: `rpt_customer_journey.months_with_revenue`

**Critical:** NDR > 100% means expansion exceeds churn (healthy SaaS). NDR < 100% means net contraction.

---

### 2.3 "Which customers are about to churn?"

**Direct Answer:** `fct_customer_health` WHERE `risk_category` IN ('At Risk', 'Critical')

**Health Score Components (0-100):**
- Usage signals: `usage_last_30d`, `usage_trend_pct`, `days_since_last_activity`
- Risk flags: `inactive_2_weeks`, `inactive_30_days`, `low_engagement`, `usage_declining`

**Cross-System:** Health score combines Stripe billing data + Segment product usage

---

### 2.4 "What's driving churn?"

**Multi-table Analysis:**
1. `fct_churn` — churn events with `segment_at_churn`, `plan_at_churn`
2. `fct_customer_health` — health signals before churn
3. `rpt_support_metrics` — support quality correlation
4. `fct_adoption` — feature adoption depth before churn

**Cross-System Path:** SFDC opportunity → Stripe subscription → Segment usage decline → Zendesk tickets → Churn event

---

### 2.5 "Show me the churn waterfall"

**Direct:** `rpt_revenue_waterfall` — Beginning ARR → +New +Expansion -Contraction -Churn → Ending ARR
**Columns:** `beginning_arr`, `new_arr`, `expansion_arr`, `contraction_arr`, `churn_arr`, `ending_arr`

---

### 2.6 "How does churn vary by segment?"

**Path:** `fct_churn` → join `dim_customers` on `customer_key` → group by `segment`
**SCD Note:** Uses `segment_at_churn` (point-in-time) not current segment

---

### 2.7 "What's the average time to churn?"

**Calculation:** `rpt_customer_journey.customer_lifetime_days` WHERE `has_churned = true`
**Segment by:** Plan tier, segment, cohort month
**Source:** Stripe subscription dates → `rpt_customer_journey`

---

### 2.8 "Are we losing more small or large customers?"

**Path:** `fct_churn` has `churned_arr` and `churn_size` (Small <$1K, Medium $1K-$5K, Large >$5K)
**Also:** `segment_at_churn` for segment-level view
**Ambiguity:** "Losing" = by count (logo) or by revenue (ARR)?

---

## 3. Cross-System Join Questions

Questions that require traversing multiple source systems via the dbt mart layer.

### 3.1 "Do customers with high support volume churn more?" (Zendesk + Stripe)

**Required Path:**
```
fct_tickets (Zendesk) → requester mapping → dim_customers (Stripe)
    ↓                                           ↓
ticket_count per customer              fct_churn / fct_customer_health
```

**Tables:** `fct_tickets` + `dim_customers` + `fct_churn`
**Join:** Customer email across Zendesk users and Stripe customers

---

### 3.2 "Does product engagement predict churn?" (Segment + Stripe)

**Required Path:**
```
fct_usage (Segment tracks/pages) → user_id = customer_id → fct_customer_health (Stripe-based)
                                                             ↓
                                                       risk_category correlation
```

**Tables:** `fct_usage` + `fct_customer_health`
**Critical Join:** `segment.users.id == stripe.customers.id`

---

### 3.3 "Which features are used most by our highest-value customers?" (Segment + Stripe)

**Required Path:**
```
fct_feature_usage (Segment) → user mapping → dim_customers (Stripe)
         ↓                                        ↓
   feature_name, adoption_rate               segment = 'Enterprise'
```

**Tables:** `fct_feature_usage` + `fct_adoption` + `dim_customers`

---

### 3.4 "What's the CSAT score for our Enterprise customers?" (Zendesk + Stripe)

**Required Path:**
```
int_csat__scores (Zendesk satisfaction) → customer mapping → dim_customers (Stripe)
           ↓                                                       ↓
    csat_score by segment                                  segment = 'Enterprise'
```

**No direct FK** — requires email-based resolution across Zendesk and Stripe

---

### 3.5 "How does deal size in CRM correlate with subscription value?" (SFDC + Stripe)

**Required Path:**
```
dim_accounts (SFDC opportunities) → account mapping → dim_customers (Stripe subscriptions)
          ↓                                                    ↓
  total_won_amount                                      current_arr (fct_arr)
```

**Tables:** `dim_accounts` + `dim_customers` + `fct_arr`
**Join:** SFDC account → Stripe customer via email domain or organization name

---

### 3.6 "Which sales opportunities led to the highest expansion revenue?" (SFDC + Stripe)

**Path:** `dim_accounts.total_won_amount` → customer mapping → `fct_expansion.expansion_arr`
**Analysis:** Correlation between initial deal size and subsequent expansion

---

### 3.7 "Do customers who adopt more features submit fewer support tickets?" (Segment + Zendesk)

**Path:**
```
fct_adoption (Segment) → features_adopted_count → customer mapping → fct_tickets (Zendesk)
                                                                           ↓
                                                                    ticket count per customer
```

**Hypothesis:** Feature adoption → self-service → fewer tickets

---

### 3.8 "What's the customer journey from first touch to expansion?" (All 4 systems)

**Full cross-system path:**
```
SFDC opportunity (created_date) → Stripe subscription (created) → Segment usage (first events)
     → Zendesk tickets (created_at) → Stripe expansion (fct_expansion.expansion_date)
```

**Tables:** `dim_accounts` + `dim_customers` + `fct_usage` + `fct_tickets` + `fct_expansion` + `rpt_customer_journey`

---

### 3.9 "Support SLA compliance vs. customer health" (Zendesk + Stripe + Segment)

**Path:** `rpt_support_metrics.response_sla_compliance_rate` → per-customer view → `fct_customer_health.health_score`
**Question:** Do SLA misses predict health score decline?

---

### 3.10 "Which industries generate the most revenue?" (SFDC + Stripe)

**Path:** `dim_accounts.industry` (SFDC) → customer mapping → `fct_revenue` or `fct_arr` (Stripe)
**Ambiguity:** Revenue = gross, MRR, or ARR?

---

### 3.11 "API usage patterns vs. plan tier" (Segment + Stripe)

**Path:** `fct_usage.api_calls` (Segment tracks WHERE event LIKE '%api%') → `dim_customers.plan_tier` (Stripe)
**Use Case:** Are API-heavy users on the right plan? Upsell opportunity?

---

### 3.12 "Time from account creation to first support ticket" (SFDC + Zendesk)

**Path:** `dim_accounts.created_date` (SFDC) → customer mapping → `fct_tickets.ticket_created_at` (Zendesk)
**Metric:** MIN(ticket_created_at) - account_created_date per customer

---

## 4. Role-Dependent Questions

Same question, fundamentally different answers based on who's asking.

### 4.1 "What's our conversion rate?"

| Role | Interpretation | Tables |
|------|----------------|--------|
| **Sales** | Opportunity win rate | `dim_accounts`: won_opportunities / total_opportunities |
| **Product** | Trial to paid | `dim_customers`: paid_subscriptions / total_signups |
| **Marketing** | Lead to customer | SFDC contacts → Stripe customers |
| **Finance** | Invoice to payment | `stg_stripe__invoices` paid / total |

---

### 4.2 "Show me our top customers"

| Role | Metric | Table |
|------|--------|-------|
| **Sales** | Largest deals | `dim_accounts.total_won_amount` |
| **Finance** | Highest ARR | `fct_arr.arr_value` |
| **Product** | Most engaged | `fct_usage.total_events` |
| **Support** | Most tickets | `fct_tickets` count by customer |
| **Success** | Healthiest | `fct_customer_health.health_score` |

---

### 4.3 "What needs attention?"

| Role | Signal | Table |
|------|--------|-------|
| **Sales** | Stale opportunities | `dim_accounts`: no recent wins |
| **Finance** | Delinquent accounts | `dim_customers`: delinquent = true |
| **Product** | Declining engagement | `fct_customer_health`: usage_declining = true |
| **Support** | SLA breaches | `fct_tickets`: met_response_sla = false |
| **Success** | At-risk customers | `fct_customer_health`: risk_category = 'Critical' |

---

### 4.4 "What's driving growth?"

| Role | Focus | Tables |
|------|-------|--------|
| **Sales** | New logos + upsells | `rpt_revenue_waterfall`: new_arr + expansion_arr |
| **Product** | Feature adoption | `fct_feature_usage`: adoption_rate trends |
| **Finance** | NDR + net new ARR | `fct_revenue_churn`: net_dollar_retention |
| **Marketing** | Lead sources | SFDC pipeline → conversion |
| **Executive** | ARR growth rate | `rpt_revenue_waterfall`: growth_rate |

---

### 4.5 "How are we performing this quarter?"

| Role | KPIs | Tables |
|------|------|--------|
| **Sales** | Pipeline, win rate, deal size | `dim_accounts` |
| **Finance** | Revenue, margins, ARR | `fct_arr`, `fct_net_revenue`, `rpt_revenue_waterfall` |
| **Product** | DAU/MAU, stickiness, adoption | `rpt_product_engagement`, `fct_feature_usage` |
| **Support** | CSAT, SLA compliance, volume | `rpt_support_metrics` |
| **Success** | Health scores, churn, expansion | `fct_customer_health`, `fct_churn`, `fct_expansion` |

---

### 4.6 "Show me the dashboard"

Each role expects a completely different default view — demonstrates personalization engine.

---

### 4.7 "Which accounts are expanding?"

| Role | Interpretation | Table |
|------|----------------|-------|
| **Sales** | Upsell opportunities | `fct_expansion` + `dim_accounts` |
| **Finance** | ARR expansion amount | `fct_expansion.expansion_arr` |
| **Product** | Feature breadth growth | `fct_adoption.features_adopted_count` |
| **Success** | Health score improving | `fct_customer_health` trend |

---

### 4.8 "What's our risk exposure?"

| Role | Risk Type | Source |
|------|-----------|--------|
| **Finance** | Revenue concentration | Top 10% customer ARR share |
| **Sales** | Pipeline at risk | Stale SFDC opportunities |
| **Support** | SLA breach rate | `rpt_support_metrics` compliance |
| **Product** | Low adoption features | `fct_feature_usage` low adoption |
| **Success** | Critical health customers | `fct_customer_health` critical count |

---

### 4.9 "How efficient are we?"

| Role | Metric | Calculation |
|------|--------|-------------|
| **Sales** | Win rate | `dim_accounts`: won / total opportunities |
| **Support** | Resolution time | `rpt_support_metrics.avg_resolution_hours` |
| **Product** | Time to value | `fct_adoption`: days to feature adoption |
| **Finance** | Revenue per employee | ARR / headcount |

---

### 4.10 "What should we focus on next quarter?"

Strategic question — each role prioritizes different metrics and actions based on the same underlying data.

---

## 5. Temporal Ambiguity Questions

### 5.1 "What were sales last month?"

**Date Ambiguities:**
- Calendar month or 30-day rolling?
- `fct_revenue.revenue_date` vs `fct_mrr.month_date` vs invoice date?
- `dim_dates` supports fiscal year (starts Feb 1) vs calendar year

---

### 5.2 "Show me YTD performance"

**Ambiguities:**
- Fiscal YTD (Feb 1 start) or calendar YTD (Jan 1)?
- `dim_dates.fiscal_year` vs `dim_dates.year`
- Include current month (incomplete) or completed months only?

---

### 5.3 "Compare to same period last year"

**Ambiguities:**
- Same calendar dates or same fiscal period?
- Account for different number of business days?
- `dim_dates.days_from_today` enables relative comparisons

---

### 5.4 "What's our growth rate?"

| Period | Calculation | Table |
|--------|-------------|-------|
| MoM | This month / last month - 1 | `fct_mrr` |
| QoQ | This quarter / last quarter - 1 | `fct_arr` |
| YoY | This year / last year - 1 | `rpt_revenue_waterfall` |
| CAGR | (end/start)^(1/years) - 1 | `rpt_customer_journey` |

---

### 5.5 "When did churn spike?"

**Time grain ambiguity:** Daily? Weekly? Monthly?
**Table:** `fct_revenue_churn` (monthly grain) or `fct_churn` (event-level, aggregatable)

---

### 5.6 "Show me the trend"

**Which trend?** Revenue, churn, engagement, support volume, health scores?
**What timeframe?** Last 30 days, quarter, year, all-time?
**What grain?** Daily, weekly, monthly?

---

## 6. Aggregation Ambiguity Questions

### 6.1 "What's our average deal size?"

| Interpretation | Table | Calculation |
|----------------|-------|-------------|
| SFDC opportunity amount | `dim_accounts` | AVG(total_won_amount / won_opportunities) |
| Stripe subscription ARR | `fct_arr` | AVG(arr_value) |
| First invoice amount | `stg_stripe__invoices` | AVG(amount_due) for first invoice |

---

### 6.2 "How many customers do we have?"

| Interpretation | Table | Count |
|----------------|-------|-------|
| Stripe billing accounts | `dim_customers` | ~10,000 |
| SFDC organizations | `dim_accounts` | ~500 |
| Segment product users | `dim_users` | ~10,000 |
| Active subscribers | `dim_customers` WHERE is_active | Subset |
| Current period only | `dim_customers` WHERE is_current | SCD filter |

**"Customer" means 3 different things depending on context.**

---

### 6.3 "What's our engagement score?"

| Metric | Table | Definition |
|--------|-------|------------|
| Event count | `fct_usage.total_events` | Raw activity volume |
| DAU/MAU ratio | `rpt_product_engagement.dau_mau_ratio` | Stickiness |
| Features adopted | `fct_adoption.features_adopted_count` | Breadth |
| Session duration | `rpt_product_engagement.avg_session_duration_minutes` | Depth |
| Composite score | `fct_customer_health.health_score` | Weighted combination |

---

### 6.4 "What's our support performance?"

| Metric | Table | Column |
|--------|-------|--------|
| CSAT score | `rpt_support_metrics` | `csat_score` |
| First response time | `rpt_support_metrics` | `avg_first_response_hours` |
| Resolution time | `rpt_support_metrics` | `avg_resolution_hours` |
| SLA compliance | `rpt_support_metrics` | `response_sla_compliance_rate` |
| Composite health | `rpt_support_metrics` | `support_health_score` |

---

### 6.5 "Show me customer distribution"

**By what dimension?**
- Segment (SMB / Mid-Market / Enterprise)
- Plan tier (Free / Basic / Pro / Enterprise)
- Health score (Healthy / Moderate / At Risk / Critical)
- Industry (from SFDC)
- Monthly spend tier
- Cohort month

---

### 6.6 "What's our best feature?"

| Metric | Table | Ranking |
|--------|-------|---------|
| Highest adoption | `fct_feature_usage` | `adoption_rate` |
| Most used | `fct_feature_usage` | `feature_usage_count` |
| Stickiest (retains users) | Correlation analysis | Feature use vs. churn |
| Highest revenue correlation | Feature use vs. expansion | Cross-table |

---

### 6.7 "How are tickets trending?"

**Ambiguities:**
- Total volume or by priority/type?
- Open tickets or all tickets?
- `rpt_support_metrics` (monthly aggregate) vs `fct_tickets` (individual)

---

### 6.8 "What's our expansion rate?"

| Interpretation | Table | Calculation |
|----------------|-------|-------------|
| Expansion ARR / Total ARR | `rpt_revenue_waterfall` | `expansion_arr / beginning_arr` |
| Customers expanding | `fct_expansion` | COUNT(DISTINCT customer_id) |
| Average expansion amount | `fct_expansion` | AVG(expansion_arr) |
| NDR (includes expansion) | `fct_revenue_churn` | `net_dollar_retention` |

---

## 7. Customer Identity Questions

The system has 3 different "customer" entities that must be resolved.

### 7.1 "Give me a 360 view of this customer"

**Requires joining across all 4 systems:**
```
SFDC Account (org details, opportunities, activities)
    + Stripe Customer (billing, subscriptions, invoices)
    + Segment User (product usage, feature adoption)
    + Zendesk User (tickets, CSAT ratings)
    = rpt_customer_journey (unified lifecycle)
```

---

### 7.2 "Which organizations have the most users?"

**Cross-System:** SFDC accounts (organizations) → employee_count OR Segment users (actual product users)
**Ambiguity:** "Users" = SFDC contacts? Segment active users? Stripe subscription seats?

---

### 7.3 "Match our CRM accounts to billing customers"

**Entity Resolution:** `dim_accounts` (SFDC) ↔ `dim_customers` (Stripe) via email domain
**Graph Relationship:** SAME_AS links between SFDC account and Stripe customer entities

---

### 7.4 "How many seats are we selling vs. active?"

**Sold seats:** `stg_stripe__subscriptions.quantity` (seat count)
**Active seats:** `dim_users` WHERE `is_active_30d = true` per customer
**Utilization:** active / sold — low utilization = churn risk

---

### 7.5 "Show me users who aren't in our CRM"

**Set difference:** Segment users NOT matched to any SFDC contact
**Implication:** Shadow IT / ungoverned users, or missing CRM data

---

### 7.6 "Which support requesters are our highest-ARR customers?"

**Cross-System:** Zendesk requesters → email match → Stripe customers → `fct_arr`
**Priority:** High-ARR customers with support issues need immediate attention

---

## 8. Definition Ambiguity Questions

Questions where a seemingly simple business term has multiple valid definitions across systems and teams.
These are designed to exercise the glossary disambiguation capability of the context package generator.

### 8.1 "How many active customers do we have?"

**The quintessential ambiguous question.** "Active customer" has 5+ definitions:

| Interpretation | dbt Table | Column / Filter | Count Behavior |
|----------------|-----------|-----------------|----------------|
| Subscription-active | `dim_customers` | `is_active = TRUE AND is_current = TRUE` | Has active Stripe subscription |
| Product-active (30d) | `dim_users` | `is_active_30d = TRUE` | Logged in within 30 days (Segment) |
| Product-active (90d) | `dim_users` | `is_active_90d = TRUE` | Logged in within 90 days (Segment) |
| Health-active | `fct_customer_health` | `risk_category != 'Churned'` | Not churned per composite score |
| Usage-active | `fct_customer_health` | `active_days_last_30d > 0` | Had at least one activity day |

**Graph Navigation:**
```
glossary:active_customer → RESOLVES_TO → [5 interpretations]
                         → PREFERRED_BY_ROLE → sales=subscription, product=30d, CS=health
                         → MAPS_TO_COLUMN → dim_customers.is_active | dim_users.is_active_30d | ...
```

**Disambiguation Prompt:** "Do you mean subscription-active (has Stripe subscription), product-active within 30 days, product-active within 90 days, health-active (not churned), or usage-active (recent events)?"

**Cross-System:** Stripe tracks billing status. Segment tracks product usage. A customer can be subscription-active but product-inactive (paying but not using the product) — a critical churn signal.

---

### 8.2 "How many paying customers do we have?"

**Ambiguities:**

| Interpretation | dbt Table | Filter | Nuance |
|----------------|-----------|--------|--------|
| Active paid subscribers | `dim_customers` | `is_active AND plan_tier != 'Free'` | Excludes free tier |
| Non-zero MRR | `fct_mrr` | `mrr_amount > 0` | Current month only |
| Ever paid | `dim_customers` | `has_churned = FALSE OR has_churned = TRUE` (all with any invoice) | Historical |
| Currently paying invoice | `stg_stripe__invoices` | `status = 'paid' AND period = current` | Invoice-level |

**Key Distinction:** Free tier users have `is_active = TRUE` but are NOT paying customers. This is the most common source of confusion.

---

### 8.3 "What's our new customer count this month?"

**Ambiguities:**

| Interpretation | dbt Table | Column | Date Source |
|----------------|-----------|--------|-------------|
| First subscription month | `int_arr__movements` | `is_new_customer = TRUE` | Stripe subscription start |
| Account creation | `dim_customers` | `customer_created_at` in period | Stripe account creation |
| First product login | `dim_users` | `user_first_seen_at` in period | Segment first event |
| Won opportunity | `dim_accounts` | New won opportunities in period | SFDC close date |
| New ARR contributors | `rpt_revenue_waterfall` | `new_customers` | First MRR month |

**Cross-System Gap:** A customer may appear in SFDC (won deal) weeks before their Stripe subscription starts, and their Segment first login may be days later still. "New this month" depends entirely on which timestamp you use.

**Source Path:** SFDC won_date → Stripe subscription_created → Segment first_seen (often 1-4 week gap)

---

### 8.4 "Show me our power users"

**Ambiguities:**

| Interpretation | dbt Table | Criteria |
|----------------|-----------|----------|
| Feature breadth | `fct_adoption` | `features_adopted_count >= 4` (4+ of 5 features) |
| Activity volume | `dim_users` | `lifetime_events` in top 10% |
| Daily frequency | `dim_users` | `total_active_days / tenure > 0.6` (active 60%+ of days) |
| Engagement composite | `rpt_product_engagement` | `engagement_score` in top quartile |
| Session depth | `rpt_product_engagement` | `avg_events_per_session` > threshold |

**No single "power user" column exists.** The definition must be assembled from multiple tables and thresholds.

---

### 8.5 "What's our activation rate?"

**Ambiguities:**

| Interpretation | dbt Table | Calculation |
|----------------|-----------|-------------|
| First login rate | `dim_users` | Users with `user_first_seen_at` / total signups |
| First feature use | `fct_adoption` | Users with any `*_first_used` / total users |
| Multi-feature threshold | `fct_adoption` | `features_adopted_count >= 2` / total users |
| Time-bounded activation | `fct_adoption` + `dim_users` | Features adopted within 14 days of signup |
| Value milestone | `fct_adoption` | First report generated OR first API call |

**Critical Distinction:** "Activation" is a one-time milestone (did the user achieve value?), NOT the same as "active" (is the user currently using the product?).

---

### 8.6 "What's our seat utilization?"

**Cross-System Required:** Stripe (seats purchased) + Segment (users actually active)

**Calculation:** `COUNT(dim_users WHERE is_active_30d AND customer_id = X) / SUM(stg_stripe__subscriptions.quantity WHERE customer_id = X)`

**Ambiguities:**
- Active = 30-day or 90-day window?
- Seats = current subscription quantity or max historical?
- Per-customer or aggregate across all customers?
- Include free tier users in the count?

**Business Impact:** Low seat utilization (< 50%) is a top-3 churn predictor. High utilization (> 90%) signals upsell opportunity.

---

### 8.7 "What's our contraction rate?"

**Ambiguities:**

| Interpretation | dbt Table | Metric |
|----------------|-----------|--------|
| Contraction ARR | `rpt_revenue_waterfall` | `contraction_arr` (downgrades only) |
| Contraction customers | `rpt_revenue_waterfall` | `contraction_customers` (count) |
| Gross churn (contraction + churn) | `rpt_revenue_waterfall` | `gross_churn_arr` |
| Contraction rate | Calculated | `contraction_arr / beginning_arr` |

**Key Distinction:** Contraction (downgrade, still paying less) vs. Churn (stopped paying entirely). Finance often combines them as "gross churn." CS team separates them because the intervention strategy differs.

---

### 8.8 "How many total customers do we have?"

**The entity identity problem:**

| Entity | dbt Table | Approx Count | What It Represents |
|--------|-----------|-------------|---------------------|
| Stripe customers | `dim_customers` | ~10,000 | Billing accounts (individuals) |
| Active Stripe customers | `dim_customers WHERE is_active` | Subset | Currently paying or on free plan |
| Current SCD records | `dim_customers WHERE is_current` | Subset | Latest version (SCD Type 2) |
| SFDC organizations | `dim_accounts` | ~500 | Companies (not individuals) |
| Segment users | `dim_users` | ~10,000 | Product users (individuals) |

**Board reports** use active Stripe customers. **Sales** uses SFDC accounts. **Product** uses Segment users. The numbers can differ by 20x (500 vs 10,000).

---

### 8.9 "Is this customer healthy?"

**Ambiguities:**

| Dimension | dbt Table | Column | Scale |
|-----------|-----------|--------|-------|
| Overall health score | `fct_customer_health` | `health_score` | 0-100 |
| Risk category | `fct_customer_health` | `risk_category` | Healthy/Moderate/At Risk/Critical/Churned |
| Usage trend | `fct_customer_health` | `usage_trend_pct` | Positive = growing, negative = declining |
| Billing health | `dim_customers` | `delinquent` | Boolean (missed payment) |
| Support health | `rpt_support_metrics` | `support_health_score` | 0-100 composite |
| Feature depth | `fct_adoption` | `features_adopted_count` | 0-5 |

**"Healthy" combines signals from ALL 4 systems.** A customer can be billing-healthy (paying on time) but usage-unhealthy (declining engagement) — a dangerous combination.

---

### 8.10 "What's our customer lifetime value?"

**Ambiguities:**

| Interpretation | dbt Table | Column | Definition |
|----------------|-----------|--------|------------|
| Actual LTV (historical) | `rpt_customer_journey` | `ltv_actual` | Total revenue received to date |
| Projected LTV | `rpt_customer_journey` | `ltv_projected` | Actual + (current_mrr * 12) for active |
| Average LTV | Calculated | `AVG(ltv_projected)` | Across all customers |
| LTV by segment | `rpt_customer_journey` + `dim_customers` | Grouped | Enterprise vs SMB LTV |
| LTV:CAC ratio | Calculated | `ltv / acquisition_cost` | Unit economics metric |

**Source Path:** Stripe charges → `fct_revenue` → cumulative revenue per customer → `rpt_customer_journey.ltv_actual`

---

### 8.11 "Which customers are declining?"

**Ambiguities:**

| Signal | dbt Table | Column | Threshold |
|--------|-----------|--------|-----------|
| Usage declining | `fct_customer_health` | `usage_declining` | `usage_last_30d < usage_prev_30d * 0.5` |
| MRR declining | `int_arr__movements` | `movement_type = 'Contraction'` | Current MRR < prior MRR |
| Health declining | `fct_customer_health` | `health_score` trend | Score dropping over time |
| Engagement declining | `fct_customer_health` | `low_engagement` | `active_days_last_30d < 5` |
| Inactive | `fct_customer_health` | `inactive_30_days` | No activity in 30+ days |

**Disambiguation Prompt:** "Do you mean declining in product usage (Segment), declining in revenue (Stripe), declining health score, or going inactive?"

---

### 8.12 "What does 'engagement' mean for our product?"

**Meta-ambiguity question — forces the system to enumerate all engagement definitions:**

| Metric | dbt Table | Column | What It Measures |
|--------|-----------|--------|------------------|
| Event count | `fct_usage` | `total_events` | Raw activity volume |
| DAU/MAU ratio | `rpt_product_engagement` | `dau_mau_ratio` | Return frequency (stickiness) |
| Features adopted | `fct_adoption` | `features_adopted_count` | Product breadth |
| Session duration | `rpt_product_engagement` | `avg_session_duration_minutes` | Time depth |
| Composite score | `rpt_product_engagement` | `engagement_score` | Weighted combination |
| Customer health | `fct_customer_health` | `health_score` | Cross-system composite |

**This question tests whether the graph can enumerate all possible engagement metrics and explain the differences.**

---

### 8.13 "How long does onboarding take?"

**Ambiguities:**

| Interpretation | dbt Table | Calculation |
|----------------|-----------|-------------|
| Time to first login | `dim_users` | `user_first_seen_at - customer_created_at` |
| Time to first feature | `fct_adoption` | `MIN(days_to_*_adoption)` (first feature adopted) |
| Time to full adoption | `fct_adoption` | `MAX(days_to_*_adoption)` (last feature adopted) |
| Time to "activated" | `fct_adoption` | Days until `features_adopted_count >= 2` |
| Time to first support ticket | `fct_tickets` + `dim_customers` | First ticket creation - account creation |

**Cross-System:** Account creation is in Stripe. First login is in Segment. Support contact is in Zendesk. Each "onboarding milestone" comes from a different system.

---

### 8.14 "What's our subscription status breakdown?"

**Ambiguities:**

| Level | dbt Table | Grouping | Values |
|-------|-----------|----------|--------|
| Stripe status | `stg_stripe__subscriptions` | `subscription_status` | active, canceled, unpaid, past_due |
| Customer active flag | `dim_customers` | `is_active` / `has_churned` | Boolean |
| Plan tier | `dim_customers` | `plan_tier` | Free, Basic, Pro, Enterprise |
| Customer segment | `dim_customers` | `segment` | SMB, Mid-Market, Enterprise |
| Health risk | `fct_customer_health` | `risk_category` | Healthy to Churned |
| SCD status | `dim_customers` | `is_current` | Current vs historical records |

**"Status" could mean any of these groupings.** A Stripe subscription can be "active" while the customer health is "Critical" (paying but about to churn).

---

### 8.15 "Compare our Enterprise and SMB customers"

**Multi-dimensional ambiguity:**

| Dimension | Enterprise Source | SMB Source | Notes |
|-----------|------------------|------------|-------|
| Definition | `dim_customers.segment = 'Enterprise'` | `dim_customers.segment = 'SMB'` | MRR-based segments from Stripe |
| Revenue | `fct_arr` grouped by segment | Same | Enterprise higher per-customer |
| Health | `fct_customer_health` grouped | Same | Enterprise typically healthier |
| Support | `fct_tickets` grouped | Same | Enterprise fewer tickets per $ |
| Engagement | `fct_usage` grouped | Same | Enterprise more API-heavy |
| Churn | `fct_churn` grouped | Same | SMB higher logo churn |

**SCD Consideration:** Customer segment changes over time (they can upgrade from SMB to Enterprise). Use `dim_customers.segment` with point-in-time join or current value?

**Cross-System:** Segment is MRR-based (from Stripe), NOT from SFDC. SFDC has its own account size concept that may disagree.

---

## Question Complexity Matrix

| ID | Disambiguation | Systems | Role-Dep | Temporal | Difficulty |
|----|----------------|---------|----------|----------|------------|
| 1.1 | 5 interpretations | Stripe | Yes | Yes | High |
| 1.2 | 4 interpretations | Stripe | Partial | Yes | Medium |
| 2.1 | 4 interpretations | Stripe+Segment | Yes | No | High |
| 3.1 | No | Zendesk+Stripe | No | No | High |
| 3.2 | No | Segment+Stripe | No | No | High |
| 3.5 | No | SFDC+Stripe | No | No | Very High |
| 3.8 | No | All 4 systems | No | Yes | Very High |
| 4.1 | Yes (by role) | Variable | Yes | No | High |
| 6.2 | 5 interpretations | All systems | Partial | No | High |
| 7.1 | No | All 4 systems | No | No | Very High |
| 8.1 | 5 interpretations | Stripe+Segment | Yes | No | **Very High** |
| 8.2 | 4 interpretations | Stripe | Partial | No | High |
| 8.3 | 5 interpretations | All systems | Yes | Yes | Very High |
| 8.4 | 5 interpretations | Segment | Partial | No | High |
| 8.5 | 5 interpretations | Segment | No | Yes | High |
| 8.6 | Cross-system calc | Stripe+Segment | No | No | Very High |
| 8.7 | 4 interpretations | Stripe | Partial | No | High |
| 8.8 | 5 interpretations | All systems | Yes | No | **Very High** |
| 8.9 | 6 interpretations | All systems | Yes | No | Very High |
| 8.12 | 6 interpretations | Segment+Stripe | Yes | No | **Very High** |
| 8.15 | Multi-dimensional | All systems | Partial | Yes | Very High |

---

## Graph Relationship Types Needed

### Cross-System Entity Links
```
SFDC_ACCOUNT --SAME_AS--> STRIPE_CUSTOMER    (via email domain)
STRIPE_CUSTOMER --SAME_AS--> SEGMENT_USER    (via customer_id = user_id)
SEGMENT_USER --SAME_AS--> ZENDESK_USER       (via email)
SFDC_CONTACT --SAME_AS--> ZENDESK_USER       (via email)
```

### Semantic Relationships
```
GLOSSARY_TERM:revenue --RESOLVES_TO--> [5 dbt tables]
GLOSSARY_TERM:churn --RESOLVES_TO--> [4 definitions: logo, gross revenue, net revenue, user]
GLOSSARY_TERM:customer --RESOLVES_TO--> [3 entity types: Stripe, SFDC, Segment]
GLOSSARY_TERM:active_customer --RESOLVES_TO--> [5 definitions: subscription, 30d, 90d, health, usage]
GLOSSARY_TERM:engagement --RESOLVES_TO--> [6 metrics: events, DAU/MAU, features, sessions, composite, health]
GLOSSARY_TERM:new_customer --RESOLVES_TO--> [5 dates: Stripe subscription, Stripe account, Segment first-seen, SFDC won, first MRR]
METRIC --PREFERRED_BY_ROLE--> ROLE
METRIC --CALCULATED_FROM--> [source columns]
```

### dbt Lineage
```
stg_stripe__invoices --TRANSFORMS_TO--> int_revenue__daily --TRANSFORMS_TO--> fct_revenue
stg_segment__tracks --TRANSFORMS_TO--> int_customer__daily_usage --TRANSFORMS_TO--> fct_usage
stg_zendesk__tickets --TRANSFORMS_TO--> int_ticket__metrics --TRANSFORMS_TO--> fct_tickets
```

---

## Using These Questions

### For Testing NL2SQL
1. Input raw question without context
2. Verify system identifies ambiguity (especially revenue, churn, customer)
3. Check disambiguation prompt offers correct interpretations
4. Verify correct cross-system join path is selected
5. Validate generated SQL uses correct dbt mart tables

### For Demonstrating Graph Value
1. Show how SAME_AS links connect entities across 4 systems
2. Demonstrate role-based interpretation switching (Q4.1-4.10)
3. Highlight cross-system paths the graph reveals (Q3.1-3.12)
4. Compare with naive approach (would need manual 4-system joins)

### For Evaluating Accuracy
| Category | Target |
|----------|--------|
| Ambiguity Detection | 95% |
| Correct Disambiguation | 85% |
| Cross-System Path Selection | 80% |
| Role Context Application | 90% |
| Full Query Correctness | 70% |

---

**Questions Count:** 75
**Source Systems:** 4 (Salesforce, Stripe, Segment, Zendesk)
**dbt Tables Referenced:** 23 mart tables
**Glossary Terms Exercised:** 56 terms (48 original + 8 new ambiguous terms)
**Complexity Distribution:** Medium (25%), High (40%), Very High (35%)
