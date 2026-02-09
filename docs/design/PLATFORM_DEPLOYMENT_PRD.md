# Platform Deployment PRD

## Document Status

| Field | Value |
|-------|-------|
| Status | Approved |
| Author | Platform Team |
| Date | 2026-02-09 |
| Phase | Deployment |

---

## 1. Business Context

The Data Context Engine has reached feature completeness across its core pipeline:
- **6 extraction plugins** (BigQuery, dbt, Dataform, Dataplex x3)
- **Graph intelligence** (confidence scoring, tag propagation, entity resolution, personalization)
- **Graph Explorer UI** (10 pages, 38+ components)
- **417 entities, 900+ relationships** in the knowledge graph

However, the platform currently operates against **dbt fixtures and Dataplex demo data only**. The 4 SaaS source datasets (Salesforce, Stripe, Segment, Zendesk) exist as generators but have never been materialized in BigQuery or extracted into the graph.

**This deployment bridges the gap:** generate real source data in BigQuery, extract it into the knowledge graph alongside the existing dbt/Dataplex metadata, and verify the full 4-system SaaS analytics pipeline end-to-end.

---

## 2. Objectives

1. **Materialize SaaS source data** — Generate and load ~180K rows across 15 BigQuery tables in 4 datasets (salesforce, stripe, segment, zendesk)
2. **Extract BigQuery metadata** — Run BigQueryExtractor against the 4 SaaS datasets to pull table/column entities into Neo4j
3. **Full graph build** — Run the complete pipeline: dbt extraction → Dataplex glossary/catalog → BigQuery extraction → entity resolution → relationship discovery → tag enrichment → health snapshot
4. **Validate business questions** — Confirm the 60 business questions in `BUSINESS_QUESTIONS.md` reference tables and columns that exist in the materialized graph
5. **Single-command deployment** — Create `scripts/deploy_platform.sh` so the entire pipeline is reproducible

---

## 3. User Stories

### US-1: Platform Operator
> As a platform operator, I want a single script that deploys the entire platform from scratch so that I can set up or reset the demo environment in minutes.

**Acceptance Criteria:**
- `./scripts/deploy_platform.sh` executes all steps in order
- Script is idempotent (safe to re-run)
- Clear logging with step numbers and timing
- Fails fast on critical errors, continues on non-critical ones

### US-2: Demo Presenter
> As a demo presenter, I want real data flowing through the full 4-system SaaS pipeline so that I can demonstrate cross-system entity resolution and graph traversal.

**Acceptance Criteria:**
- 15 BigQuery tables materialized with referentially consistent data
- BigQuery entities appear in Neo4j alongside dbt models
- SAME_AS links connect BigQuery tables ↔ dbt sources ↔ catalog entries
- Business questions can be explored through the Graph Explorer UI

### US-3: Developer
> As a developer, I want the dbt profiles.yml to point to the real GCP project so that dbt models reference actual BigQuery tables.

**Acceptance Criteria:**
- `profiles.yml` uses `jsk-dataplex-demo-380508` (not `mock-project`)
- `config/plugins.yaml` has BigQueryExtractor enabled with 4 SaaS datasets

---

## 4. Success Criteria

| Metric | Target |
|--------|--------|
| BigQuery tables created | 15 (4 datasets × 3-4 tables each) |
| BigQuery rows loaded | ~180,000 |
| Neo4j entities (post-deployment) | 500+ (up from 417) |
| Neo4j relationships (post-deployment) | 1,000+ (up from 900) |
| SAME_AS cross-system links | 130+ |
| Graph health quality score | 60+ |
| Deployment script exit code | 0 |

---

## 5. Scope

### In Scope
- Update `profiles.yml` to use real GCP project
- Update `config/plugins.yaml` to enable BigQueryExtractor with 4 datasets
- Create `scripts/deploy_platform.sh` master deployment script
- Generate and load SaaS source data to BigQuery
- Run BigQuery metadata extraction
- Run full graph intelligence pipeline (resolution, discovery, tags, health)
- Verification checks

### Out of Scope
- Running dbt models (the dbt project is a fixture — models are SQL templates, not runnable against BQ)
- Dataform extraction (no Dataform repository configured)
- Dataplex Lineage extraction (requires active lineage events)
- UI E2E testing (separate effort)
- Security fixes (Phase 18 — separate priority)

---

## 6. Dependencies

| Dependency | Status | Notes |
|------------|--------|-------|
| Neo4j running | Required | `./scripts/start_neo4j.sh` |
| GCP ADC configured | Required | `gcloud auth application-default login` |
| GCP project access | Required | `jsk-dataplex-demo-380508` |
| Python packages | Required | pandas, faker, google-cloud-bigquery |
| SaaS source generators | Ready | `demo/scripts/demo_data/create_saas_sources.py` |
| Dataplex demo fixtures | Ready | `tests/fixtures/dataplex/` |
| dbt fixtures | Ready | `tests/fixtures/dbt/modern_saas_analytics/` |

---

## 7. Risks & Mitigations

| Risk | Impact | Mitigation |
|------|--------|------------|
| BigQuery API quota limits | Data generation fails | Use batch loading, WRITE_TRUNCATE for idempotency |
| SaaS data generator bugs | Referential integrity issues | Run `--verify` flag after generation |
| BigQueryExtractor timeout | Extraction incomplete | Set batch_size=100, extract_column_metadata=true |
| Entity resolution mismatches | Low SAME_AS count | dbt sources already reference jsk-dataplex-demo-380508 datasets |
| Neo4j memory | Graph build fails | Keep graph manageable (~1000 entities) |
