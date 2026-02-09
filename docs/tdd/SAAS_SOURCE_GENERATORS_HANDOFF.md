# Developer Agent Handoff: SaaS Source Data Generators

**Purpose**: This document provides all context needed for a developer agent to implement data generators for the 15 BigQuery source tables expected by the dbt project, without additional guidance.

---

## Project Context

You are building Python data generators that produce realistic, cross-system-consistent demo data for a SaaS analytics platform. The data feeds into:
1. **BigQuery** (15 tables across 4 datasets) — for running dbt models and NL2SQL queries
2. **Neo4j Knowledge Graph** (via BigQuery extractor) — for graph exploration

The generators live alongside an existing generator system. You'll follow the established patterns.

### What Already Exists

| What | Location | Relevance |
|------|----------|-----------|
| Existing generators (different schema) | `demo/scripts/demo_data/generators/` | **Pattern to follow** — class structure, batch generation, BigQuery loading |
| Existing orchestrator | `demo/scripts/demo_data/create_bigquery_demo.py` | **Pattern to follow** — CLI, dry-run, config loading, `_load_to_bigquery()` |
| BigQuery table creation | `scripts/setup_bigquery_tables.py` | **Must modify** — change STRING types to proper types |
| Demo loading pipeline | `scripts/load_demo_data.sh` | **Must modify** — add data generation step |
| dbt project (50 models) | `tests/fixtures/dbt/modern_saas_analytics/` | **Source of truth** — column schemas, FK relationships, CASE patterns |
| Source definitions | `tests/fixtures/dbt/modern_saas_analytics/models/staging/_sources.yml` | **Source of truth** — exact column names for all 15 tables |

### What Needs to Be Built

9 new files + 2 modified files. See TDD (`docs/tdd/SAAS_SOURCE_GENERATORS_TDD.md`) for complete specification.

---

## Execution Instructions

### Phase Order

Execute strictly in order: **Step 1 → 2 → 3 → 4 → 5 → 6 → 7 → 8**

Each step depends on the previous (SharedIdentityPool blocks all generators; generators block orchestrator).

### Before Starting

Read these files to understand established patterns:

| File | What to Learn |
|------|---------------|
| `demo/scripts/demo_data/generators/customers.py` | Generator class structure: `__init__`, `_generate_customer()`, `generate()` iterator, `generate_all()`, `get_schema()`, `get_table_options()` |
| `demo/scripts/demo_data/create_bigquery_demo.py` | Orchestrator pattern: `DemoDataOrchestrator`, config loading, `_save_csv()`, `_load_to_bigquery()`, `_ensure_dataset_exists()`, FK passing between generators, CLI args |
| `demo/scripts/demo_data/bigquery_config.yaml` | Config structure |
| `tests/fixtures/dbt/modern_saas_analytics/models/staging/_sources.yml` | All 15 source table schemas (column names, types, descriptions) |
| `scripts/setup_bigquery_tables.py` | Current BigQuery schema definitions (all STRING — needs updating) |

### Critical dbt Constraints

**You MUST match these patterns exactly or the dbt models will break:**

1. **Stripe amounts in cents**: `amount_due`, `amount_paid`, `amount_remaining` (invoices) and `amount` (charges) must be integers representing cents. dbt does `/ 100.0`.

2. **Stripe plan_id values**: Must contain "monthly" or "annual" substring. `int_customer__spine.sql` uses `LIKE '%monthly%'` and `LIKE '%annual%'`. Use: `starter_monthly`, `starter_annual`, `professional_monthly`, `professional_annual`, `enterprise_monthly`, `enterprise_annual`.

3. **Segment user_id = Stripe customer_id**: This is the most critical FK. `int_customer__daily_usage.sql` aliases `user_id AS customer_id` and joins against `int_customer__spine` which uses `stripe_customer_id AS customer_id`. If these don't match, all cross-system analytics produce zero rows.

4. **Segment event names**: `stg_segment__tracks.sql` categorizes using:
   - `LIKE '%api%'` → use: `api_call_made`
   - `LIKE '%report%'` → use: `report_generated`, `report_viewed`
   - `LIKE '%time%track%'` → use: `time_tracking_started`, `time_tracking_stopped`
   - `IN ('task_created', 'project_created', 'comment_added')` → use those exact strings
   - Also: `feature_used`, `invite_sent`, `file_uploaded`

5. **Segment page paths**: `stg_segment__pages.sql` categorizes using:
   - `LIKE '/dashboard%'`, `LIKE '/projects%'`, `LIKE '/tasks%'`, `LIKE '/reports%'`, `LIKE '/settings%'`

6. **Zendesk satisfaction score**: Only `'good'` or `'bad'` (string). `stg_zendesk__satisfaction.sql` uses `CASE WHEN score = 'good' THEN 1`.

7. **Boolean fields**: `delinquent`, `paid`, `refunded`, `cancel_at_period_end`, `is_won` must be actual BOOL in BigQuery (not STRING).

### Cross-System Identity

Create `SharedIdentityPool` FIRST. It pre-generates:
- 500 companies with IDs for each system
- 2,000 people with email as the golden join key
- 200 Zendesk support agents

**Critical**: `company.stripe_customer_id` is reused as `segment.users.id` and `segment.tracks.user_id`. This is what makes the dbt cross-system joins work.

---

## Key Conventions to Follow

### Generator Class Pattern

Follow the existing `CustomerGenerator` pattern exactly:

```python
class SfdcAccountGenerator:
    def __init__(self, seed: int = 42, identity_pool: SharedIdentityPool, config: Optional[Dict] = None):
        self.fake = Faker()
        Faker.seed(seed)
        random.seed(seed)
        self.identity_pool = identity_pool
        self.config = config or {}

    def _generate_record(self, company: Company) -> Dict:
        """Generate a single account record from an identity pool company."""
        return { ... }

    def generate(self, batch_size: int = 1000) -> Iterator[pd.DataFrame]:
        """Generate in batches."""
        ...

    def generate_all(self) -> pd.DataFrame:
        """Generate all at once."""
        return pd.concat(list(self.generate()), ignore_index=True)

    @staticmethod
    def get_schema() -> List[Dict]:
        """BigQuery schema."""
        return [ {"name": "id", "type": "STRING", "mode": "REQUIRED", "description": "..."}, ... ]

    @staticmethod
    def get_table_options() -> Dict:
        """Table metadata."""
        return { "description": "...", "labels": {...} }
```

### Orchestrator Pattern

Follow `create_bigquery_demo.py`:
- `DemoDataOrchestrator.__init__()` loads config, creates identity pool
- Each `generate_*()` method creates one table, stores in `self.generated_data`
- FK IDs passed from parent to child generators
- `--dry-run` saves CSVs, otherwise loads to BigQuery
- `--verify` checks FK integrity and row counts

### Config YAML

Follow `bigquery_config.yaml` structure with row_counts, GCP settings, and value lists.

---

## Files to Create (in order)

### 1. `demo/scripts/demo_data/generators/saas_sources/__init__.py`
Export all generator classes.

### 2. `demo/scripts/demo_data/generators/saas_sources/shared_identity.py`
`SharedIdentityPool` class with `Company` and `Person` dataclasses. 500 companies, 2000 people, 200 agents. Uses Faker with seed. Each entity has system-specific IDs. Email is the golden join key.

### 3. `demo/scripts/demo_data/generators/saas_sources/base.py`
Abstract `SaasSourceGenerator` base class.

### 4. `demo/scripts/demo_data/generators/saas_sources/salesforce.py`
4 generators:
- `SfdcAccountGenerator` — 500 rows from pool companies
- `SfdcContactGenerator` — 2,000 rows from pool people, FK → accounts
- `SfdcOpportunityGenerator` — 3,000 rows, FK → accounts, stages: Prospecting/Qualification/Proposal/Negotiation/Closed Won/Closed Lost
- `SfdcActivityGenerator` — 10,000 rows, FK → accounts + contacts, types: call/email/meeting/demo/task

### 5. `demo/scripts/demo_data/generators/saas_sources/stripe.py`
4 generators:
- `StripeCustomerGenerator` — 10,000 rows (500 company + 9,500 individual)
- `StripeSubscriptionGenerator` — 12,000 rows, FK → customers, plan_id with "monthly"/"annual"
- `StripeInvoiceGenerator` — 30,000 rows, FK → customers + subscriptions, amounts in CENTS
- `StripeChargeGenerator` — 25,000 rows, FK → customers + invoices, amount in CENTS

### 6. `demo/scripts/demo_data/generators/saas_sources/segment.py`
4 generators:
- `SegmentUserGenerator` — 10,000 rows, `id = stripe.customers.id`
- `SegmentIdentifyGenerator` — 15,000 rows, FK → users
- `SegmentTrackGenerator` — 30,000 rows, FK → users, events matching dbt CASE patterns
- `SegmentPageGenerator` — 20,000 rows, FK → users, paths matching dbt CASE patterns

### 7. `demo/scripts/demo_data/generators/saas_sources/zendesk.py`
3 generators:
- `ZendeskUserGenerator` — 2,200 rows (2,000 end-users + 200 agents)
- `ZendeskTicketGenerator` — 8,000 rows, FK → users (requester + assignee)
- `ZendeskSatisfactionGenerator` — 3,000 rows, FK → tickets (solved only), score: 'good'/'bad'

### 8. `demo/scripts/demo_data/saas_sources_config.yaml`
Row counts, GCP settings, event/path/plan value lists.

### 9. `demo/scripts/demo_data/create_saas_sources.py`
Orchestrator with `--dry-run`, `--project-id`, `--verify`, `--seed` flags.

## Files to Modify

### 10. `scripts/setup_bigquery_tables.py`
Update the `TABLES` dict: change STRING → FLOAT64/INT64/BOOL/DATE/TIMESTAMP where needed. See the type change table in the TDD (Section 7) for exact column-by-column mapping.

### 11. `scripts/load_demo_data.sh`
Add between existing Step 1a and Step 1b:
```bash
echo "=== Step 1a-2: Generate and load SaaS source data ==="
python3 demo/scripts/demo_data/create_saas_sources.py \
    --project-id "$GCP_PROJECT_ID" \
    --seed 42 || echo "  (skipped — run with --dry-run for local testing)"
```

---

## Verification After Implementation

```bash
# 1. Dry-run test (no GCP needed)
python3 demo/scripts/demo_data/create_saas_sources.py --dry-run --verify

# 2. Check CSV outputs
ls -la output/saas_sources/*/
wc -l output/saas_sources/*/*.csv

# 3. Spot-check cross-system consistency
# Same email should appear in multiple CSVs:
head -5 output/saas_sources/salesforce/contacts.csv | cut -d',' -f3  # email column
grep "that-email" output/saas_sources/stripe/customers.csv
grep "that-email" output/saas_sources/segment/users.csv

# 4. Check Stripe amounts are cents (integers, not decimals)
head -5 output/saas_sources/stripe/invoices.csv | cut -d',' -f4  # amount_due

# 5. Check segment user_id matches stripe customer_id
diff <(cut -d',' -f1 output/saas_sources/segment/users.csv | sort) \
     <(cut -d',' -f1 output/saas_sources/stripe/customers.csv | sort)

# 6. Full pipeline test (requires GCP + Neo4j)
./scripts/start_neo4j.sh
./scripts/load_demo_data.sh
./scripts/start_api.sh --bg
curl -s http://localhost:8000/api/v1/graph/health/ | python3 -m json.tool
```

---

## Common Pitfalls

1. **Don't use `random.seed()` globally** — each generator should use `seed + offset` to avoid generating identical names across systems
2. **Stripe amounts are cents, not dollars** — `9999` not `99.99`
3. **Segment user_id = Stripe customer_id** — this is the most important FK in the entire system
4. **JSON fields must be valid JSON strings** — `json.dumps(dict)` for `traits` and `properties` columns
5. **Faker must use seed** — `Faker.seed(seed)` AND `random.seed(seed)` for reproducibility
6. **Don't forget `--break-system-packages`** — if you need to install Python packages on this system
7. **BigQuery types matter** — dbt does arithmetic on amount columns; STRING types will cause division errors
8. **Zendesk satisfaction only for solved tickets** — don't generate ratings for open/pending tickets
9. **Identity pool people must be distributed across companies** — weighted by company size (bigger companies get more people)
10. **Date ranges should be realistic** — 2020-2026 for account creation, more recent for events
