# SaaS Source Data Generators — Technical Design Document

**Version**: 1.0
**Date**: 2026-02-09
**Status**: Ready for Implementation

---

## 1. Context & Problem

The dbt project at `tests/fixtures/dbt/modern_saas_analytics/` defines a 50-model SaaS analytics pipeline across 4 source systems (Salesforce, Stripe, Segment, Zendesk) with 15 source tables. However:

- **No data in BigQuery** — the 15 source tables exist as empty schemas only (created by `scripts/setup_bigquery_tables.py`)
- **Existing generators don't match** — `demo/scripts/demo_data/` produces 6 tables for a `demo_raw.*` schema (customers, products, orders, etc.) that has no relationship to the 4-system SaaS schema
- **Schema types are wrong** — `setup_bigquery_tables.py` uses all-STRING types, but dbt models do arithmetic (`amount_due / 100.0`) that fails on STRING columns

**Result**: The dbt models can't run, NL2SQL demos return no results, and the knowledge graph misses column-level statistics and actual usage patterns.

## 2. Goal

Build generators that produce ~180K rows across all 15 source tables with:
1. **Referential consistency** across all 4 systems (same companies/people appear everywhere)
2. **Data patterns** matching dbt staging model expectations (event names, page paths, amount formats)
3. **Proper BigQuery types** so dbt models run end-to-end
4. **Dry-run mode** for local testing without BigQuery

## 3. Critical Constraints from dbt Models

These are the exact patterns found by reading every staging and intermediate model:

### 3a. Stripe amounts must be in cents (integers)
- `stg_stripe__invoices.sql:30-32`: `amount_due / 100.0`, `amount_paid / 100.0`, `amount_remaining / 100.0`
- `stg_stripe__charges.sql:30`: `amount / 100.0`
- Generate amounts as integers: `$99.99` → `9999`

### 3b. Stripe plan_id must contain "monthly" or "annual"
- `int_customer__spine.sql:43-44`: `WHEN s.plan_id LIKE '%monthly%'` and `WHEN s.plan_id LIKE '%annual%'`
- Valid plan_ids: `starter_monthly`, `starter_annual`, `professional_monthly`, `professional_annual`, `enterprise_monthly`, `enterprise_annual`

### 3c. Segment user_id must equal Stripe customer_id
- `int_customer__daily_usage.sql:26`: `user_id AS customer_id`
- `int_customer__spine.sql:54`: `c.stripe_customer_id AS customer_id`
- These join in downstream models — if they don't match, all cross-system analytics break

### 3d. Segment event names must match CASE patterns
- `stg_segment__tracks.sql:44-48`:
  - `LIKE '%api%'` → 'API Usage' — use: `api_call_made`
  - `LIKE '%report%'` → 'Reporting' — use: `report_generated`, `report_viewed`
  - `LIKE '%time%track%'` → 'Time Tracking' — use: `time_tracking_started`, `time_tracking_stopped`
  - `IN ('task_created', 'project_created', 'comment_added')` → 'Core Features'
  - Also: `feature_used`, `invite_sent`, `file_uploaded`

### 3e. Segment page paths must match CASE patterns
- `stg_segment__pages.sql:36-41`:
  - `LIKE '/dashboard%'` → use: `/dashboard`, `/dashboard/overview`, `/dashboard/analytics`
  - `LIKE '/projects%'` → use: `/projects`, `/projects/123`, `/projects/456/settings`
  - `LIKE '/tasks%'` → use: `/tasks`, `/tasks/list`, `/tasks/789`
  - `LIKE '/reports%'` → use: `/reports`, `/reports/weekly`, `/reports/monthly`
  - `LIKE '/settings%'` → use: `/settings`, `/settings/profile`, `/settings/billing`

### 3f. Zendesk satisfaction score must be exactly 'good' or 'bad'
- `stg_zendesk__satisfaction.sql`: `CASE WHEN score = 'good' THEN 1 WHEN score = 'bad' THEN 0`

### 3g. Stripe subscription quantity is used as seat_count
- `stg_stripe__subscriptions.sql:31`: `quantity AS seat_count`
- Must be a positive integer (1-100 range is realistic)

### 3h. Boolean fields
- `stg_stripe__customers.sql`: `delinquent AS is_delinquent`
- `stg_stripe__charges.sql`: `paid AS is_paid`, `refunded AS is_refunded`
- `stg_stripe__subscriptions.sql`: `cancel_at_period_end AS will_cancel_at_period_end`
- These need BOOL type in BigQuery (not STRING "true"/"false")

## 4. Cross-System Identity Design

The **SharedIdentityPool** is the foundation. It pre-generates a canonical set of companies and people, then distributes them to each system with consistent linking attributes.

```
SharedIdentityPool
├── 500 Companies
│   ├── canonical_name, domain, industry, employee_count, annual_revenue
│   ├── sfdc_account_id: "ACCT-{uuid[:12]}"
│   ├── stripe_customer_id: "cus_{random_14_chars}"  ← ALSO used as segment user_id
│   └── zendesk_org_name: canonical_name
│
├── 2,000 People (distributed across companies)
│   ├── email (THE golden join key — same across all systems)
│   ├── first_name, last_name, title
│   ├── company: reference to a Company
│   ├── sfdc_contact_id: "CONT-{uuid[:12]}"
│   ├── segment_user_id: company.stripe_customer_id  ← critical!
│   └── zendesk_user_id: sequential integer
│
└── 200 Support Agents (Zendesk only)
    ├── email, name, role="agent"
    └── zendesk_user_id: sequential integer (starting after end-users)
```

**Join paths this enables**:
- Salesforce → Stripe: via email (`sfdc.contacts.email` = `stripe.customers.email`)
- Stripe → Segment: via ID (`stripe.customers.id` = `segment.users.id`)
- Segment → Zendesk: via email (`segment.users.email` = `zendesk.users.email`)
- Cross-system entity resolution: SAME_AS links created by matching email across systems

## 5. File Structure

### New files (9):

```
demo/scripts/demo_data/
├── saas_sources_config.yaml               # Config: row counts, GCP settings, value lists
├── create_saas_sources.py                 # Orchestrator (--dry-run, --load, --verify)
└── generators/
    └── saas_sources/
        ├── __init__.py                    # Package exports
        ├── shared_identity.py             # SharedIdentityPool
        ├── base.py                        # SaasSourceGenerator abstract base
        ├── salesforce.py                  # SfdcAccountGen, SfdcContactGen, SfdcOpportunityGen, SfdcActivityGen
        ├── stripe.py                      # StripeCustomerGen, StripeSubscriptionGen, StripeInvoiceGen, StripeChargeGen
        ├── segment.py                     # SegmentUserGen, SegmentIdentifyGen, SegmentTrackGen, SegmentPageGen
        └── zendesk.py                     # ZendeskUserGen, ZendeskTicketGen, ZendeskSatisfactionGen
```

### Files to modify (2):

| File | Change |
|------|--------|
| `scripts/setup_bigquery_tables.py` | Change STRING types to NUMERIC/TIMESTAMP/BOOL/INT64 where dbt models do arithmetic or boolean logic |
| `scripts/load_demo_data.sh` | Add step to run `create_saas_sources.py` between table creation and BigQuery extraction |

## 6. Row Count Distribution (~180K total)

| Dataset | Table | Rows | FK Dependencies |
|---------|-------|------|----------------|
| salesforce | accounts | 500 | none (from identity pool companies) |
| salesforce | contacts | 2,000 | → accounts.id |
| salesforce | opportunities | 3,000 | → accounts.id |
| salesforce | activities | 10,000 | → accounts.id, contacts.id |
| stripe | customers | 10,000 | none (500 from pool + 9,500 individual) |
| stripe | subscriptions | 12,000 | → customers.id |
| stripe | invoices | 30,000 | → customers.id, subscriptions.id |
| stripe | charges | 25,000 | → customers.id, invoices.id |
| segment | users | 10,000 | user.id = stripe.customers.id |
| segment | identifies | 15,000 | → users.id |
| segment | tracks | 30,000 | → users.id |
| segment | pages | 20,000 | → users.id |
| zendesk | users | 2,200 | 2,000 end-users (pool) + 200 agents |
| zendesk | tickets | 8,000 | → users.id (requester, assignee) |
| zendesk | satisfaction_ratings | 3,000 | → tickets.id (solved only) |

## 7. Schema Type Changes for `setup_bigquery_tables.py`

Current: all STRING. Required changes:

| Dataset.Table | Column | Current | Required | Reason |
|--------------|--------|---------|----------|--------|
| salesforce.accounts | annual_revenue | STRING | FLOAT64 | Numeric field |
| salesforce.accounts | employee_count | STRING | INT64 | Integer field |
| salesforce.accounts | created_date | STRING | DATE | Date field |
| salesforce.accounts | updated_at | STRING | TIMESTAMP | Timestamp field |
| salesforce.contacts | created_date | STRING | DATE | Date field |
| salesforce.contacts | updated_at | STRING | TIMESTAMP | Timestamp field |
| salesforce.opportunities | amount | STRING | FLOAT64 | `amount` used in analytics |
| salesforce.opportunities | close_date | STRING | DATE | Date field |
| salesforce.opportunities | is_won | STRING | BOOL | Boolean flag |
| salesforce.opportunities | created_date | STRING | DATE | |
| salesforce.opportunities | updated_at | STRING | TIMESTAMP | |
| salesforce.activities | activity_date | STRING | DATE | |
| salesforce.activities | created_at | STRING | TIMESTAMP | |
| stripe.customers | created | STRING | TIMESTAMP | |
| stripe.customers | updated | STRING | TIMESTAMP | |
| stripe.customers | delinquent | STRING | BOOL | Used as `is_delinquent` |
| stripe.subscriptions | quantity | STRING | INT64 | Used as `seat_count` in `int_customer__spine` |
| stripe.subscriptions | current_period_start | STRING | TIMESTAMP | |
| stripe.subscriptions | current_period_end | STRING | TIMESTAMP | |
| stripe.subscriptions | cancel_at_period_end | STRING | BOOL | Used as `will_cancel_at_period_end` |
| stripe.subscriptions | canceled_at | STRING | TIMESTAMP | |
| stripe.subscriptions | created | STRING | TIMESTAMP | |
| stripe.subscriptions | updated | STRING | TIMESTAMP | |
| stripe.invoices | amount_due | STRING | INT64 | Divided by 100.0 in staging |
| stripe.invoices | amount_paid | STRING | INT64 | Divided by 100.0 in staging |
| stripe.invoices | amount_remaining | STRING | INT64 | Divided by 100.0 in staging |
| stripe.invoices | invoice_date | STRING | DATE | |
| stripe.invoices | due_date | STRING | DATE | |
| stripe.invoices | paid_at | STRING | TIMESTAMP | |
| stripe.invoices | created | STRING | TIMESTAMP | |
| stripe.invoices | updated | STRING | TIMESTAMP | |
| stripe.charges | amount | STRING | INT64 | Divided by 100.0 in staging |
| stripe.charges | paid | STRING | BOOL | Used as `is_paid` |
| stripe.charges | refunded | STRING | BOOL | Used as `is_refunded` |
| stripe.charges | created | STRING | TIMESTAMP | |
| segment.identifies | timestamp | STRING | TIMESTAMP | |
| segment.identifies | received_at | STRING | TIMESTAMP | |
| segment.tracks | timestamp | STRING | TIMESTAMP | |
| segment.tracks | received_at | STRING | TIMESTAMP | |
| segment.pages | timestamp | STRING | TIMESTAMP | |
| segment.pages | received_at | STRING | TIMESTAMP | |
| segment.users | created_at | STRING | TIMESTAMP | |
| segment.users | updated_at | STRING | TIMESTAMP | |
| zendesk.tickets | created_at | STRING | TIMESTAMP | |
| zendesk.tickets | updated_at | STRING | TIMESTAMP | |
| zendesk.tickets | solved_at | STRING | TIMESTAMP | |
| zendesk.tickets | closed_at | STRING | TIMESTAMP | |
| zendesk.users | created_at | STRING | TIMESTAMP | |
| zendesk.users | updated_at | STRING | TIMESTAMP | |
| zendesk.satisfaction_ratings | created_at | STRING | TIMESTAMP | |

## 8. Implementation Sequence

### Step 1: SharedIdentityPool (blocks everything)
- `shared_identity.py`
- Use `Faker` with seed for reproducible names/domains
- Generate 500 companies, 2000 people, 200 agents
- Enforce: `segment_user_id == stripe_customer_id`
- Enforce: same email appears in all systems for the same person

### Step 2: Base class
- `base.py`
- Abstract base with: `generate()` iterator, `generate_all()`, `get_schema()`, `dataset_name()`, `table_name()`
- Match pattern from existing `CustomerGenerator` in `demo/scripts/demo_data/generators/customers.py`

### Step 3: Salesforce generators
- `salesforce.py` — 4 classes
- Accounts from identity pool companies (500 rows)
- Contacts from identity pool people (2000 rows), FK to accounts
- Opportunities with stages: Prospecting, Qualification, Proposal, Negotiation, Closed Won, Closed Lost
- Activities linked to contacts/accounts, types: call, email, meeting, demo, task

### Step 4: Stripe generators
- `stripe.py` — 4 classes
- Customers: 500 company billing accounts (from pool) + 9,500 individual users
- Subscriptions: FK to customers, plan_id containing "monthly" or "annual", quantity as integer
- Invoices: FK to customers + subscriptions, amounts in CENTS (integer), status: draft/open/paid/void/uncollectible
- Charges: FK to customers + invoices, amount in CENTS (integer), paid/refunded as bool

### Step 5: Segment generators
- `segment.py` — 4 classes
- Users: `id = stripe_customer_id` (THE critical link), email from pool
- Identifies: user_id references, traits as JSON string
- Tracks: event names MUST include: task_created, project_created, comment_added, api_call_made, report_generated, report_viewed, time_tracking_started, feature_used, invite_sent, file_uploaded
- Pages: paths MUST start with: /dashboard, /projects, /tasks, /reports, /settings

### Step 6: Zendesk generators
- `zendesk.py` — 3 classes
- Users: 2000 end-users (from pool, role=end-user) + 200 agents (role=agent)
- Tickets: requester_id from end-users, assignee_id from agents, realistic lifecycle
- Satisfaction: ONLY for solved tickets, score ONLY 'good' or 'bad'

### Step 7: Orchestrator
- `create_saas_sources.py`
- CLI: `--dry-run` (CSVs), `--project-id` (BigQuery load), `--verify` (FK checks)
- Generation order respects FK chains
- Config via `saas_sources_config.yaml`

### Step 8: Pipeline integration
- Update `setup_bigquery_tables.py` types
- Add generation step to `load_demo_data.sh`

## 9. Verification Plan

1. **Dry-run test**: `python3 demo/scripts/demo_data/create_saas_sources.py --dry-run --verify`
   - Produces 15 CSV files in `output/saas_sources/`
   - Verify row counts match config
   - Verify FK integrity (all foreign keys reference existing parents)

2. **Cross-system consistency check**:
   - Same email in sfdc.contacts, stripe.customers, segment.users, zendesk.users
   - `segment.users.id == stripe.customers.id` for identity pool entries

3. **Data pattern check**:
   - All Stripe amounts are integers (cents)
   - All plan_ids contain "monthly" or "annual"
   - Segment event names match staging CASE patterns
   - Segment page paths match staging CASE patterns
   - Zendesk satisfaction scores are only 'good' or 'bad'

4. **BigQuery load + dbt test** (requires GCP):
   - Run `./scripts/load_demo_data.sh`
   - Verify dbt staging views query successfully
   - Verify `amount_due / 100.0` works (NUMERIC type)
   - Verify knowledge graph grows from ~417 to ~600+ entities
