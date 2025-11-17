# Context Curator Platform - MVP Specification
## Duplicate Model Prevention System

### Executive Summary

This MVP focuses exclusively on preventing duplicate data model creation - a narrow but high-value use case that can deliver immediate ROI while validating core platform concepts. By detecting when engineers are about to build models that already exist, we save development time, reduce technical debt, and improve data consistency.

**Target Users:** Data engineers and analytics engineers building dbt models, SQL views, or other transformations.

**Core Value Prop:** "Never build the same model twice."

---

## 1. Problem Statement

### Current Pain Points

1. **Wasted Effort**: Engineers spend days building models that already exist elsewhere
2. **Inconsistent Logic**: Multiple implementations of the same business concept with slight variations
3. **Technical Debt**: Maintaining duplicate models increases complexity and cost
4. **Discovery Friction**: No easy way to search existing models by concept or logic

### Quantifiable Impact

- Average dbt model takes 2-3 days to build and test
- Large organizations have 20-40% duplicate models (based on industry surveys)
- Each duplicate model costs ~$5,000 in development and ~$2,000/year in maintenance
- For a company with 1,000 models, preventing 10% duplication saves $500,000 initially and $200,000/year

---

## 2. MVP Scope Definition

### In Scope (Must Have)

1. **Metadata Import**
   - Import existing dbt models from a Git repository
   - Extract table schemas from database information schema
   - Parse basic SQL views (CREATE VIEW statements only)

2. **Similarity Detection**
   - Detect schema similarity (overlapping columns)
   - Identify naming pattern matches
   - Find source table overlap

3. **Search Interface**
   - Web UI for searching existing models
   - Search by table name, column names, or description
   - Browse by source dependencies

4. **Duplicate Alerts**
   - Proactive notification when creating similar models
   - IDE plugin or CLI tool for pre-commit checks
   - Similarity score with explanation

5. **Basic Documentation**
   - Display existing model documentation
   - Show lineage (source → transformation → target)
   - Link to source code in Git

### Out of Scope (Explicitly Not in MVP)

❌ NL2SQL query generation
❌ Personalization or user context
❌ Complex lineage with multiple hops
❌ Multiple modeling languages (LookML, Dataform, etc.)
❌ Automated classification or tagging
❌ Real-time updates (batch daily is fine)
❌ Query log analysis
❌ Performance optimization recommendations
❌ Cross-domain relationships
❌ LLM-powered features

### Technical Boundaries

- **Single data warehouse** (BigQuery, Snowflake, or Redshift - pick one)
- **Single Git repository** for dbt models
- **Read-only access** (no automated fixes or model generation)
- **English only** for search and documentation
- **Single tenant** (no multi-organization support)

---

## 3. User Journey

### Primary User Flow: Pre-Build Check

```
1. Data engineer receives request: "We need a monthly customer cohort analysis"

2. Engineer searches MVP tool:
   - Enters: "customer cohort monthly"
   - Gets results ranked by relevance

3. System shows existing similar models:
   - customer_cohorts_monthly (90% match)
     * Location: analytics/dbt/models/marketing/
     * Owner: @sarah.smith
     * Description: "Monthly cohort analysis for customer retention"
     * Schema overlap: 18/20 columns match your requirements

4. Engineer reviews existing model:
   - Views schema and documentation
   - Checks transformation logic
   - Sees sample data

5. Decision point:
   a) Use existing model as-is (saved 3 days)
   b) Extend existing model (saved 2 days)
   c) Build new model with justification (documented difference)
```

### Secondary Flow: CI/CD Integration

```
1. Engineer develops new model locally

2. Pre-commit hook runs duplicate check:
   $ dbt-duplicate-check models/new_customer_segments.sql

3. System responds:
   WARNING: Similar models detected:
   - customer_segmentation_v2 (85% similarity)
     * 12/15 columns overlap
     * Same source tables
     * Similar transformation pattern

   Continue with commit? (y/N/review)

4. Engineer can:
   - Review similar models
   - Add justification comment
   - Proceed with documentation of why this is different
```

---

## 4. Technical Architecture (Simplified)

### Component Design

```
┌─────────────────────────────────────────┐
│           Frontend (React)              │
│   - Search interface                    │
│   - Model browser                       │
│   - Similarity results                  │
└────────────────┬────────────────────────┘
                 │ REST API
┌────────────────┴────────────────────────┐
│         API Server (Python/FastAPI)     │
│   - Search endpoint                     │
│   - Similarity computation              │
│   - Metadata serving                    │
└────────────────┬────────────────────────┘
                 │
┌────────────────┴────────────────────────┐
│        Metadata Store (PostgreSQL)      │
│   - Model definitions                   │
│   - Schemas                            │
│   - Documentation                      │
│   - Similarity indices                 │
└────────────────┬────────────────────────┘
                 │
┌────────────────┴────────────────────────┐
│      Ingestion Pipeline (Python)        │
│   - dbt manifest parser                │
│   - SQL parser (basic)                 │
│   - Information schema reader          │
└─────────────────────────────────────────┘
```

### Data Model (Simplified)

```sql
-- Core tables only, no complex relationships

CREATE TABLE models (
    id UUID PRIMARY KEY,
    name VARCHAR(255),
    type VARCHAR(50), -- 'dbt_model', 'sql_view', 'table'
    path VARCHAR(500),
    description TEXT,
    owner VARCHAR(255),
    created_at TIMESTAMP,
    updated_at TIMESTAMP
);

CREATE TABLE model_schemas (
    model_id UUID REFERENCES models(id),
    column_name VARCHAR(255),
    data_type VARCHAR(100),
    description TEXT,
    PRIMARY KEY (model_id, column_name)
);

CREATE TABLE model_sources (
    model_id UUID REFERENCES models(id),
    source_table VARCHAR(500),
    PRIMARY KEY (model_id, source_table)
);

CREATE TABLE model_similarity (
    model_id_1 UUID REFERENCES models(id),
    model_id_2 UUID REFERENCES models(id),
    schema_similarity FLOAT, -- 0.0 to 1.0
    source_similarity FLOAT,
    name_similarity FLOAT,
    overall_similarity FLOAT,
    PRIMARY KEY (model_id_1, model_id_2)
);
```

### Similarity Algorithm (Simple)

```python
def calculate_similarity(model1, model2):
    """
    Simple similarity calculation for MVP.
    """
    # Schema similarity (Jaccard index)
    columns1 = set(model1.columns)
    columns2 = set(model2.columns)
    schema_sim = len(columns1 & columns2) / len(columns1 | columns2)

    # Source similarity
    sources1 = set(model1.sources)
    sources2 = set(model2.sources)
    source_sim = len(sources1 & sources2) / max(len(sources1 | sources2), 1)

    # Name similarity (basic)
    name_sim = string_similarity(model1.name, model2.name)

    # Weighted combination
    overall = (
        schema_sim * 0.5 +
        source_sim * 0.3 +
        name_sim * 0.2
    )

    return {
        'schema_similarity': schema_sim,
        'source_similarity': source_sim,
        'name_similarity': name_sim,
        'overall_similarity': overall
    }
```

---

## 5. Implementation Plan

### Week 1-2: Foundation
- Set up development environment
- Create database schema
- Build basic dbt manifest parser
- Implement similarity algorithm

### Week 3-4: Data Ingestion
- Build dbt model importer
- Add information schema reader
- Create simple SQL view parser
- Run initial import of existing models

### Week 5-6: Search & API
- Build search API endpoints
- Implement similarity search
- Create basic ranking algorithm
- Add filtering and sorting

### Week 7-8: Frontend
- Create search interface
- Build model detail view
- Add similarity explanation
- Implement browse functionality

### Week 9-10: CLI & Integration
- Build CLI tool for pre-commit checks
- Create CI/CD integration guide
- Add IDE plugin (VS Code extension)
- Write deployment documentation

### Week 11-12: Testing & Polish
- User acceptance testing with data team
- Performance optimization
- Bug fixes and refinements
- Documentation and training materials

---

## 6. Success Metrics

### Primary KPIs (Must Achieve)

| Metric | Target | Measurement |
|--------|--------|-------------|
| Duplicate models prevented | 3+ in first 3 months | Track when users choose existing model instead of building new |
| Active users | 5+ data engineers | Weekly active users running searches |
| Search accuracy | 80%+ relevant results | User feedback on search quality |
| Time to value | <1 minute to find similar model | Average search and review time |

### Secondary KPIs (Nice to Have)

| Metric | Target | Measurement |
|--------|--------|-------------|
| Models documented | 50%+ have descriptions | Percentage of imported models with documentation |
| User satisfaction | 4+/5 rating | Monthly survey |
| Development time saved | 20+ hours/month | User reported time savings |
| False positive rate | <20% | Similarity alerts that users dismiss |

### Exit Criteria (When to Pivot or Stop)

- **Failure Signals:**
  - <2 prevented duplicates in 3 months
  - <3 active users after 2 months
  - Search accuracy <60%
  - Users bypass system consistently

- **Success Signals:**
  - 5+ prevented duplicates with clear ROI
  - Organic adoption by other teams
  - Feature requests for expansion
  - Users report "can't live without it"

---

## 7. Technical Requirements

### Infrastructure

- **Database:** PostgreSQL 13+ (for metadata storage)
- **Backend:** Python 3.9+ with FastAPI
- **Frontend:** React with TypeScript
- **Search:** PostgreSQL full-text search (good enough for MVP)
- **Deployment:** Docker containers on Kubernetes or simple EC2

### Integrations

- **Required:**
  - Git repository access (read-only)
  - Data warehouse connection (read-only)
  - dbt project structure

- **Optional:**
  - Slack notifications
  - JIRA integration
  - GitHub/GitLab webhooks

### Performance Targets

- Search response: <500ms for 10,000 models
- Import pipeline: <5 minutes for 1,000 models
- Similarity computation: <10 minutes for 1,000 x 1,000 comparisons
- UI responsiveness: <100ms for all interactions

---

## 8. Risks & Mitigation

### Technical Risks

| Risk | Probability | Impact | Mitigation |
|------|-------------|--------|------------|
| dbt parsing fails on complex Jinja | High | Medium | Parse YAML manifest only, ignore complex SQL |
| Similarity algorithm too simple | Medium | Medium | Allow manual marking of duplicates to improve |
| Scale issues with similarity matrix | Low | High | Pre-compute and cache, limit to recent models |

### Adoption Risks

| Risk | Probability | Impact | Mitigation |
|------|-------------|--------|------------|
| Engineers don't trust results | Medium | High | Show explanation for similarity scores |
| Too many false positives | Medium | Medium | Allow threshold configuration |
| Integration friction | Low | High | Provide multiple integration options |

---

## 9. Future Expansion (Post-MVP)

Once MVP proves value, consider:

### Phase 2 Enhancements (Months 4-6)
- Add LookML and Dataform support
- Implement transformation logic similarity
- Add automated documentation generation
- Include data quality signals

### Phase 3 Expansion (Months 7-12)
- Multi-repository support
- Cross-team model marketplace
- Suggested model refactoring
- Performance optimization recommendations

### Phase 4 Platform (Year 2)
- Natural language search
- Automated lineage extraction
- Impact analysis
- Full Context Curator vision

---

## 10. Go/No-Go Decision Criteria

### Green Light Indicators (Proceed)
✅ Data team commits to using for 3 months
✅ 100+ existing dbt models to import
✅ Clear executive sponsorship
✅ Budget for 2 developers for 3 months

### Yellow Light (Proceed with Caution)
⚠️ Only 50-100 existing models
⚠️ Skeptical data team needs convincing
⚠️ Limited to 1 developer

### Red Light (Don't Proceed)
🛑 Fewer than 50 existing models
🛑 No dbt or structured modeling
🛑 Data team actively resistant
🛑 No dedicated developer time

---

## Conclusion

This MVP represents the absolute minimum viable product that can deliver real value. By focusing solely on duplicate prevention, we:

1. **Solve a real, painful problem** that every data team faces
2. **Validate core technical concepts** (metadata extraction, similarity detection, search)
3. **Build foundation for expansion** without over-engineering
4. **Deliver measurable ROI** within 3 months
5. **Learn from actual usage** before building complex features

**Success looks like:** 5 engineers actively using the tool, preventing 1-2 duplicate models per month, and asking for more features.

**Failure looks like:** Tool sits unused after initial excitement, engineers find it easier to just build duplicates anyway.

**The key insight:** Start by making existing work visible and searchable. Everything else can come later.

---

*Document Version: 1.0*
*Last Updated: November 2024*
*Status: Ready for Review*
*Decision Date: [TBD]*
*Owner: [TBD]*