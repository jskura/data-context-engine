# Platform Deployment TDD

## Document Status

| Field | Value |
|-------|-------|
| Status | Approved |
| PRD | `docs/design/PLATFORM_DEPLOYMENT_PRD.md` |
| Date | 2026-02-09 |

---

## 1. Architecture Overview

The deployment pipeline executes 6 sequential stages:

```
┌─────────────────────────────────────────────────────────────────────┐
│                    deploy_platform.sh                                │
├─────────────────────────────────────────────────────────────────────┤
│                                                                     │
│  Stage 1: Preflight Checks                                          │
│    ├── Neo4j reachable (bolt://localhost:7687)                      │
│    ├── GCP ADC valid (gcloud auth print-access-token)               │
│    └── Python packages present (pandas, faker, google-cloud-bq)     │
│                                                                     │
│  Stage 2: Generate & Load SaaS Source Data                          │
│    └── python3 demo/scripts/demo_data/create_saas_sources.py        │
│        ├── 4 datasets: salesforce, stripe, segment, zendesk         │
│        ├── 15 tables, ~180K rows                                    │
│        └── SharedIdentityPool for cross-system consistency           │
│                                                                     │
│  Stage 3: Extract BigQuery Metadata                                 │
│    └── knowledge-extract -c config/plugins.yaml extract              │
│        └── BigQueryExtractor → Neo4j entities                       │
│                                                                     │
│  Stage 4: Load dbt + Dataplex Data                                  │
│    └── python3 scripts/load_dataplex_demo.py --skip-enrich          │
│        ├── DbtExtractor → models, sources, columns, lineage         │
│        ├── Dataplex glossary → terms, categories, relationships     │
│        └── Dataplex catalog → entries, aspects, SAME_AS links       │
│                                                                     │
│  Stage 5: Graph Intelligence Pipeline                               │
│    └── scripts/daily_intelligence.sh                                │
│        ├── Entity resolution (table + column level)                 │
│        ├── Usage ingestion (BigQuery INFORMATION_SCHEMA)             │
│        ├── Relationship discovery (structural, pattern, co-occur)    │
│        ├── Tag enrichment (seed + propagate)                        │
│        ├── Learning (feedback + patterns)                           │
│        └── Health snapshot                                          │
│                                                                     │
│  Stage 6: Verification                                              │
│    ├── Neo4j entity/relationship counts                             │
│    ├── BigQuery dataset verification                                │
│    ├── SAME_AS link count                                           │
│    └── Graph health score                                           │
│                                                                     │
└─────────────────────────────────────────────────────────────────────┘
```

---

## 2. Files Modified

### 2.1 `tests/fixtures/dbt/modern_saas_analytics/profiles.yml`

**Change:** Replace `mock-project` / `mock_dataset` with real GCP project and dataset.

```yaml
# BEFORE
modern_saas:
  target: dev
  outputs:
    dev:
      type: bigquery
      method: oauth
      project: mock-project
      dataset: mock_dataset
      location: US
      threads: 4
      timeout_seconds: 300

# AFTER
modern_saas:
  target: dev
  outputs:
    dev:
      type: bigquery
      method: oauth
      project: jsk-dataplex-demo-380508
      dataset: analytics
      location: US
      threads: 4
      timeout_seconds: 300
```

**Rationale:** The dbt `_sources.yml` already references `jsk-dataplex-demo-380508` as the database for all 4 source schemas. The profiles.yml target dataset is where dbt would materialize *models* (staging, intermediate, marts). Setting it to `analytics` matches the `dbt_project.yml` schema config.

### 2.2 `config/plugins.yaml`

**Change:** Ensure BigQueryExtractor is enabled with 4 SaaS datasets.

The file already has BigQueryExtractor enabled with the 4 datasets (salesforce, stripe, segment, zendesk). No change needed — the current configuration is correct.

---

## 3. Files Created

### 3.1 `scripts/deploy_platform.sh`

**Purpose:** Master deployment script — single command to deploy the full platform.

**Structure:**
```bash
#!/usr/bin/env bash
# deploy_platform.sh - Full platform deployment
set -euo pipefail

# Stage 1: Preflight checks
# Stage 2: Generate & load SaaS source data to BigQuery
# Stage 3: Extract BigQuery metadata into Neo4j
# Stage 4: Load dbt + Dataplex data into Neo4j
# Stage 5: Run graph intelligence pipeline
# Stage 6: Verification
```

**Key Design Decisions:**
- Uses `set -euo pipefail` for strict error handling
- Each stage logs with timestamps
- Stages 2-4 are critical (abort on failure)
- Stage 5 uses existing `daily_intelligence.sh` (continues on non-critical failures)
- Stage 6 verification is informational (warns but doesn't fail)

---

## 4. Data Flow

### 4.1 BigQuery Datasets (Stage 2)

| Dataset | Tables | Rows | Description |
|---------|--------|------|-------------|
| `salesforce` | accounts, contacts, opportunities, activities | ~15,500 | CRM data |
| `stripe` | customers, subscriptions, invoices, charges | ~77,000 | Billing data |
| `segment` | users, identifies, tracks, pages | ~75,000 | Product analytics |
| `zendesk` | users, tickets, satisfaction_ratings | ~13,200 | Support data |
| **Total** | **15 tables** | **~180,700** | |

### 4.2 Neo4j Entity Flow (Stages 3-5)

```
Stage 3 (BigQuery):
  BigQueryExtractor → table entities, column entities
  ~15 tables × ~5-10 columns each = ~100-150 entities

Stage 4 (dbt + Dataplex):
  DbtExtractor → 50 dbt_model entities + sources + columns + relationships
  Dataplex Glossary → glossary terms, categories
  Dataplex Catalog → catalog entries, aspects

Stage 5 (Intelligence):
  Entity Resolution → SAME_AS links (BQ↔dbt, BQ↔catalog)
  Column Resolution → SAME_AS links (dbt_source columns ↔ BQ columns)
  Discovery → structural similarity, co-occurrence, pattern relationships
  Tags → column pattern tagging + lineage propagation
```

### 4.3 Cross-System Entity Resolution

| Rule | Source Entity | Target Entity | Match Criteria |
|------|-------------|---------------|----------------|
| BigQueryDbtRule | BigQuery table | dbt_model | Dataset.table name match |
| BigQueryDataplexRule | BigQuery table | catalog_entry | Table FQN match |
| GlossaryRule | glossary_term | BigQuery table | DEFINES relationship |
| Column Resolution | dbt_source column | BigQuery column | Parent SAME_AS + column name |

---

## 5. Verification Plan

### 5.1 Automated Checks (in deploy_platform.sh)

```bash
# BigQuery verification
bq ls --project_id $PROJECT_ID salesforce    # Expect 4 tables
bq ls --project_id $PROJECT_ID stripe        # Expect 4 tables
bq ls --project_id $PROJECT_ID segment       # Expect 4 tables
bq ls --project_id $PROJECT_ID zendesk       # Expect 3 tables

# Neo4j entity count
MATCH (n:Entity) RETURN count(n)             # Expect 500+

# Neo4j relationship count
MATCH ()-[r]->() RETURN count(r)             # Expect 1000+

# SAME_AS link count
MATCH ()-[r]->() WHERE type(r) CONTAINS 'SAME_AS' RETURN count(r)  # Expect 130+

# Graph health
GET /api/v1/graph/health                     # Expect quality_score > 60
```

### 5.2 Manual Verification

1. Open Graph Explorer UI at `http://localhost:5173`
2. Navigate to Explore page, search for "revenue"
3. Verify cross-system entities appear (BigQuery tables, dbt models, glossary terms)
4. Check Lineage page for dbt model lineage
5. Check Glossary page for business terms

---

## 6. Rollback Plan

The deployment is fully idempotent:

1. **BigQuery:** Generator uses `WRITE_TRUNCATE` — re-running overwrites data
2. **Neo4j dbt data:** `load_dataplex_demo.py` clears existing dbt/Dataplex entities before loading
3. **Neo4j BigQuery data:** BigQueryExtractor creates new entities (idempotent by entity ID)
4. **Full reset:** `docker compose down -v` to wipe Neo4j, `bq rm -r -f` to delete BQ datasets
