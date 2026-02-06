# Technical Design Documents (TDDs)

This directory contains Technical Design Documents created before major feature implementation. TDDs provide comprehensive technical specifications that guide development.

## What is a TDD?

A Technical Design Document (TDD) is a detailed specification written BEFORE implementation that describes:
- **Requirements**: What needs to be built and why
- **Architecture**: How components fit together
- **Design**: Detailed technical approach
- **Testing**: How to validate the implementation
- **Success Criteria**: How to know when it's done

## TDD vs ADR

| Aspect | TDD | ADR |
|--------|-----|-----|
| **When** | Before implementation | During decision-making |
| **Scope** | Entire feature/phase | Single decision |
| **Length** | 1,000-10,000+ lines | 200-1,000 lines |
| **Purpose** | Implementation guide | Decision record |
| **Audience** | Implementers | Future maintainers |
| **Updates** | Rarely (captures original plan) | Sometimes (consequences section) |

## Current TDDs

### Phase 2: Neo4j Adapter

**NEO4J_ADAPTER_TDD.md**
- **Purpose**: Complete specification for Neo4j graph storage adapter
- **Scope**: Connection management, CRUD operations, batch processing, transactions
- **Status**: Implemented ✅
- **Phase**: 2

### Phase 3: BigQuery Extractor

**BIGQUERY_EXTRACTOR_TDD.md**
- **Purpose**: Technical specification for BigQuery metadata extraction
- **Scope**: Dataset/table/view/column extraction, PII detection, relationships
- **Status**: Implemented ✅
- **Phase**: 3

### Phase 4: Dataplex Catalog Extractor

**DATAPLEX_CATALOG_EXTRACTOR_TDD.md**
- **Purpose**: Specification for Dataplex Universal Catalog extraction
- **Scope**: EntryGroups, Entries, AspectTypes, Aspects, Tags extraction
- **Status**: Implemented ✅
- **Phase**: 4

**DATAPLEX_CATALOG_EXTRACTOR_TDD_ADDENDUM.md**
- **Purpose**: Additional specifications and clarifications
- **Status**: Implemented ✅

**DATAPLEX_CATALOG_EXTRACTOR_CRITICAL_ANALYSIS.md**
- **Purpose**: Risk analysis and implementation considerations
- **Status**: Completed ✅

### Phase 5: dbt Extractor

**DBT_EXTRACTOR_TDD.md**
- **Purpose**: Technical specification for dbt project extraction
- **Scope**: Models, sources, tests, macros, dependencies, lineage
- **Status**: Implemented ✅
- **Phase**: 5

### Phase 6: Dataform Extractor

**DATAFORM_EXTRACTOR_TDD.md**
- **Purpose**: Technical specification for Dataform extraction
- **Scope**: Repositories, workflows, tables, assertions, operations
- **Status**: Implemented ✅
- **Phase**: 6

### Phase 7: Dataplex Lineage Extractor

**DATAPLEX_LINEAGE_EXTRACTOR_TDD.md**
- **Purpose**: Specification for Dataplex Data Lineage API extraction
- **Scope**: Processes, Runs, LineageEvents, asset resolution
- **Status**: Implemented ✅
- **Phase**: 7

### Phase 8: Dataplex Glossary Extractor

**DATAPLEX_GLOSSARY_EXTRACTOR_TDD.md**
- **Purpose**: Specification for Dataplex Business Glossary extraction
- **Scope**: Glossaries, categories, terms, synonyms, related terms, definition links
- **Status**: Implemented ✅
- **Phase**: 8

**Key Features**:
- BusinessGlossaryServiceClient API integration
- Hierarchical category extraction (up to 3 levels)
- Synonym and related term relationships
- Cross-plugin definition link resolution

### Phase 10: End-to-End Testing

**E2E_TESTING_TDD.md** (11,000+ lines)
- **Purpose**: Complete specification for E2E testing infrastructure
- **Scope**: Full test suite, test data, fixtures, validation
- **Status**: Implemented ✅
- **Created**: 2024-01-23

**Contents**:
1. **Overview and Objectives** (200 lines)
   - Testing philosophy
   - Test categories
   - Success criteria

2. **Test Environment Architecture** (500 lines)
   - Infrastructure components
   - Component interactions
   - Setup requirements

3. **Test Data Specification** (2,000 lines)
   - BigQuery test data (6 tables, DDL, sample data)
   - dbt test project (5 models)
   - Expected entity counts

4. **Test Scenarios** (4,000 lines)
   - 5 test categories
   - 20+ test scenarios
   - Expected outcomes

5. **Neo4j Validation Queries** (2,000 lines)
   - 20 validation queries
   - Expected results
   - Performance expectations

6. **Data Quality Checklist** (1,000 lines)
   - Completeness checks
   - Accuracy checks
   - Consistency checks

7. **Success Criteria** (500 lines)
   - Coverage targets
   - Performance targets
   - Quality metrics

8. **Implementation Plan** (1,000 lines)
   - Phase breakdown
   - Time estimates
   - Deliverables

**E2E_TESTING_CRITICAL_ANALYSIS.md** (5,000+ lines)
- **Purpose**: Risk analysis and mitigation strategies
- **Scope**: Challenges, risks, and trade-offs
- **Status**: Completed
- **Created**: 2024-01-23

**Contents**:
1. **Critical Issues Analysis** (1,500 lines)
   - GCP dependency challenges
   - Test data consistency
   - dbt project selection
   - Test isolation strategies

2. **Risk Assessment** (1,000 lines)
   - Risk matrix
   - Probability and impact
   - Mitigation strategies

3. **Architectural Decisions** (1,500 lines)
   - Hybrid GCP testing
   - TestDataManager pattern
   - Custom dbt project
   - Transaction-based isolation

4. **Implementation Approach** (1,000 lines)
   - Recommended strategies
   - Alternatives considered
   - Decision rationale

5. **Recommendations** (500 lines)
   - Overall recommendation
   - Conditions for success
   - Warning signs

## TDD Format

### Standard Structure

```markdown
# [Feature Name] Technical Design Document

## 1. Overview
- Purpose
- Scope
- Objectives

## 2. Requirements
- Functional requirements
- Non-functional requirements
- Constraints

## 3. Architecture
- Component diagram
- Component descriptions
- Interactions

## 4. Detailed Design
- Data models
- Algorithms
- APIs
- Interfaces

## 5. Testing Strategy
- Test approach
- Test scenarios
- Test data
- Validation

## 6. Success Criteria
- Metrics
- Thresholds
- Acceptance criteria

## 7. Implementation Plan
- Phases
- Timeline
- Deliverables

## 8. Appendices
- References
- Examples
- Diagrams
```

### Sections Explained

**1. Overview**
- High-level summary
- Why this work is needed
- What will be built

**2. Requirements**
- What the system must do
- Performance requirements
- Quality requirements

**3. Architecture**
- How components fit together
- Technology choices
- Integration points

**4. Detailed Design**
- Specific implementation details
- Data structures
- Algorithms
- Code patterns

**5. Testing Strategy**
- How to validate
- Test scenarios
- Test data requirements

**6. Success Criteria**
- How to know it's done
- Measurable metrics
- Acceptance criteria

**7. Implementation Plan**
- Work breakdown
- Time estimates
- Dependencies

## When to Create a TDD

Create a TDD for:

### Large Features
- Multiple weeks of work
- Multiple components
- Significant complexity

### New Systems
- New extractors
- New storage backends
- New APIs

### Critical Features
- Core functionality
- High risk
- Many dependencies

### Complex Integrations
- Multiple systems
- External APIs
- Data pipelines

### Not TDD-Worthy
- Simple bug fixes
- Straightforward features (<1 week)
- Well-understood patterns
- Minor enhancements

## TDD Workflow

### 1. Identify Need

When starting a major feature:
- Complexity is high
- Team needs alignment
- Multiple approaches exist
- Requirements are complex

### 2. Create Draft TDD

```bash
# Create new TDD
touch docs/tdd/FEATURE_NAME_TDD.md

# Start with template
# - Overview section
# - Requirements
# - High-level architecture
```

### 3. Research and Design

- Investigate existing solutions
- Design architecture
- Document options
- Create diagrams

### 4. Write Complete Specification

- Fill in all sections
- Add code examples
- Create test scenarios
- Define success criteria

### 5. Review with Team

- Share TDD
- Discuss design
- Refine approach
- Build consensus

### 6. Finalize

- Incorporate feedback
- Add appendices
- Commit to repo
- Mark as "Ready for Implementation"

### 7. Implementation

- Use TDD as guide
- Reference TDD in PRs
- Create ADRs for decisions
- Track deviations in notes

### 8. Post-Implementation

- Compare actual vs planned
- Document lessons learned
- Update if major deviations
- Archive as historical record

## TDD Guidelines

### DO

✅ **Be Comprehensive**: Cover all aspects
✅ **Show Examples**: Concrete code examples
✅ **Include Diagrams**: Visual aids help
✅ **Define Success**: Clear acceptance criteria
✅ **Plan Testing**: How to validate
✅ **Estimate Effort**: Realistic timeline
✅ **Consider Risks**: What could go wrong

### DON'T

❌ **Skip Research**: Investigate before designing
❌ **Assume Knowledge**: Explain context
❌ **Ignore Alternatives**: Show you considered options
❌ **Over-specify**: Leave room for implementation choices
❌ **Forget Maintenance**: Plan for long-term
❌ **Rush**: Take time to think through design

## TDD Best Practices

### Start with Why

```markdown
## 1. Overview

### Why This Work?
The current system lacks E2E testing, leading to:
- Bugs caught in production
- Fear of refactoring
- Slow validation process

### What We'll Build
Comprehensive E2E test suite that validates...

### How It Helps
Developers can confidently change code knowing...
```

### Show, Don't Just Tell

```markdown
## 4. Detailed Design

### TestDataManager Usage

❌ **Bad**: "Create a class to manage test data"

✅ **Good**:
```python
class TestDataManager:
    def setup_test_environment(self, row_count: int = 20) -> TestDataCounts:
        self._cleanup_test_datasets()
        self._create_dataset("test_analytics")
        # ... creates 6 tables with known counts
        return self._verify_test_data()
```
```

### Define Success Clearly

```markdown
## 6. Success Criteria

### Test Coverage
- ✅ 90%+ line coverage for extractors
- ✅ 100% of critical paths tested
- ✅ All error scenarios have tests

### Performance
- ✅ BigQuery extraction < 60 seconds
- ✅ dbt extraction < 60 seconds
- ✅ Total test suite < 5 minutes

### Quality
- ✅ Zero flaky tests
- ✅ All tests pass consistently
- ✅ Clear failure messages
```

### Plan for Testing

```markdown
## 5. Testing Strategy

### Test Data
- BigQuery: 2 datasets, 6 tables, ~200 rows
- Known counts: 48 entities, 48 relationships

### Test Scenarios
1. **Full Workflow**: BigQuery → Neo4j
2. **Error Handling**: Missing tables
3. **Performance**: <60s extraction

### Validation
For each test:
- Assert entity counts
- Validate relationships
- Check metadata accuracy
```

## TDD Templates

### Standard Template

```markdown
# [Feature] Technical Design Document

**Status**: Draft | Ready | Implemented
**Created**: YYYY-MM-DD
**Phase**: [Phase Number]

## 1. Overview
[Summary, purpose, objectives]

## 2. Requirements
[What needs to be built]

## 3. Architecture
[How components fit together]

## 4. Detailed Design
[Implementation details]

## 5. Testing Strategy
[How to validate]

## 6. Success Criteria
[When it's done]

## 7. Implementation Plan
[Work breakdown]

## 8. Appendices
[References, examples]
```

## Maintaining TDDs

### During Implementation

- TDDs are historical records of ORIGINAL plan
- Small deviations: Note in code comments
- Major deviations: Add "Implementation Notes" section
- Decisions: Create ADRs (don't update TDD)

### After Implementation

Add a section:
```markdown
## Implementation Notes

### What Changed
- Used fixture-based cleanup instead of transactions (see ADR-009)
- Added 2 additional test scenarios based on early findings

### Lessons Learned
- TestDataManager pattern worked perfectly
- Underestimated setup time (12h → 16h)
- Custom dbt project decision validated

### Metrics Achieved
- Coverage: 92% (target: 90%) ✅
- Performance: 45s average (target: 60s) ✅
- Test count: 50+ (target: 30+) ✅
```

## Finding TDDs

### By Feature

- **E2E Testing**: `E2E_TESTING_TDD.md`, `E2E_TESTING_CRITICAL_ANALYSIS.md`
- **Future features**: Will be added here

### By Phase

- **Phase 10**: E2E Testing TDDs
- **Future phases**: TBD

### By Status

```bash
# List all TDDs
ls docs/tdd/*.md

# Check status
grep -h "Status:" docs/tdd/*.md
```

## TDD Checklist

Before marking TDD as "Ready for Implementation":

- [ ] Overview clearly explains why and what
- [ ] Requirements are complete and testable
- [ ] Architecture diagram included
- [ ] All components described
- [ ] Data models defined
- [ ] APIs/interfaces specified
- [ ] Test strategy comprehensive
- [ ] Test scenarios defined
- [ ] Success criteria measurable
- [ ] Implementation plan realistic
- [ ] Code examples provided
- [ ] Risks identified
- [ ] Team has reviewed and approved

## Related Documentation

- **ADRs**: `../adr/` - Decisions made during implementation
- **Code**: Implementations reference TDDs
- **Tests**: Test suites implement TDD test strategies

## Tools

### Generating TDD Table of Contents

```bash
# Extract all headers from TDD
grep -h "^#" docs/tdd/E2E_TESTING_TDD.md | sed 's/^#//'
```

### Checking TDD Completeness

```bash
# Check for required sections
sections=("Overview" "Requirements" "Architecture" "Design" "Testing" "Success" "Implementation")
for section in "${sections[@]}"; do
  grep -q "## .*$section" "$file" || echo "Missing: $section"
done
```

### Estimating Reading Time

```bash
# Rough estimate: 200 words/minute
wc -w docs/tdd/E2E_TESTING_TDD.md
# 11,000 lines ≈ 3,000 words ≈ 15 minutes reading
```

## Examples of Good TDDs

From this project:

**E2E_TESTING_TDD.md**:
- ✅ Comprehensive (covers everything)
- ✅ Concrete (specific data structures, counts)
- ✅ Testable (clear success criteria)
- ✅ Detailed (20+ test scenarios)
- ✅ Complete (nothing left ambiguous)

**E2E_TESTING_CRITICAL_ANALYSIS.md**:
- ✅ Honest (doesn't hide risks)
- ✅ Thorough (considers all issues)
- ✅ Actionable (provides mitigations)
- ✅ Decision-focused (recommends approach)

## References

- TDD concept: Software engineering best practices
- Related: RFCs (Request for Comments)
- Similar: Design docs at Google, Amazon, etc.

### Phase 11: Graph Exploration API

**GRAPH_EXPLORATION_API_TDD.md**
- **Purpose**: Specification for graph querying and exploration APIs
- **Scope**: REST API endpoints for entities, lineage, search, statistics
- **Status**: Ready for Implementation ✅
- **Phase**: 11

**GRAPH_EXPLORATION_API_CRITICAL_ANALYSIS.md**
- **Purpose**: Risk analysis for API implementation
- **Status**: Completed ✅

**GRAPH_EXPLORATION_API_IMPLEMENTATION_ADDENDUM.md** (NEW)
- **Purpose**: Implementation planning post-Phase 8
- **Scope**: Updated entity/relationship types, async strategy, glossary endpoints
- **Status**: Completed ✅
- **Created**: 2025-11-30

**Key Updates in Addendum**:
- Added all 26 entity types from models.py
- Added all 23 relationship types including Phase 8 additions
- Decided on async wrapper pattern (run_in_executor)
- Added glossary-specific API endpoints
- Updated effort estimate: 50 hours total

### Phase 14: NL2SQL Context API (Intelligence Layer) - CORE FEATURE

**NL2SQL_CONTEXT_API_TDD.md** (NEW)
- **Purpose**: CORE feature - generating context packages for LLM query generation
- **Scope**: Concept extraction, graph traversal, semantic mapping, context assembly
- **Status**: Design Phase
- **Phase**: 14
- **Created**: 2026-01-10
- **Estimated Effort**: 120 hours (~3 weeks)

**Key Features**:
- Graph traversal from business terms to physical columns (7-step process)
- Multi-layer resolution (Business -> Semantic -> Logical -> Physical)
- ContextPackage schema with confidence scoring
- Integration formats: Google CA, OpenAI function calling, Anthropic tool use
- Join path discovery and recommendation
- LLM-optimized prompt generation
- Personalization support via UserContext
- Full API: POST /context/generate, GET /context/terms/{term}, POST /context/sql/validate

**Context Package Contents**:
- BusinessConcept extraction (metrics, dimensions, filters)
- SemanticMapping (glossary terms to SQL expressions)
- TableRecommendation with column details
- JoinPath with conditions and confidence
- ExampleQuery from historical patterns
- Pre-formatted prompt_context for LLM consumption

**Use Cases**:
- NL2SQL query generation with high accuracy
- Personalized context based on user role
- Business term disambiguation
- Optimal table and join path selection

---

### Phase 14.5: Query Path Discovery

**QUERY_PATH_DISCOVERY_TDD.md** (NEW)
- **Purpose**: Specification for finding optimal join paths between entities
- **Scope**: Path finding algorithms, path scoring, path recommendation APIs
- **Status**: Design Phase
- **Phase**: 14.5
- **Created**: 2026-01-10
- **Estimated Effort**: 60 hours

**Key Features**:
- Shortest path discovery (BFS/Dijkstra)
- All paths enumeration up to N hops
- Weighted path finding with quality metrics
- Path scoring system with 5 factors (hops, quality, freshness, usage, tests)
- Reachability analysis (entities within N hops)
- Multi-table join path recommendations
- REST API endpoints (`/api/v1/paths/`)
- Neo4j Cypher queries for path operations
- UI wireframes for path finder interface

**Use Cases**:
- Query optimization
- NL2SQL context generation
- Self-service analytics
- Impact analysis

### Phase 15: Entity Similarity Engine

**ENTITY_SIMILARITY_ENGINE_TDD.md** (NEW)
- **Purpose**: Specification for finding structurally similar entities in the graph
- **Scope**: Similarity algorithms, duplicate detection, comparison APIs, caching
- **Status**: Draft
- **Phase**: 15
- **Created**: 2026-01-10
- **Estimated Effort**: 40 hours

**Key Features**:
- Column overlap similarity (Jaccard index)
- Name similarity (Levenshtein, Jaro-Winkler, token-based)
- Schema structure comparison (type distributions, nullable patterns)
- Statistical profile similarity (row counts, sizes)
- Composite similarity with configurable weights
- SIMILAR_TO relationship creation with confidence scores
- Caching layer for performance
- REST API endpoints (`/api/v1/similarity/`)
- Neo4j Cypher queries for similarity operations
- UI wireframes for similarity exploration

**Use Cases**:
- Duplicate model prevention
- Asset discovery
- Data consolidation
- Migration planning
- Impact analysis for similar entities

---

### Phase 2: Real Data & LLM Integration (NEW)

**PHASE_2_REAL_DATA_CRITICAL_ANALYSIS.md** (NEW)
- **Purpose**: Critical examination of Phase 2 enhancement proposals
- **Scope**: Risk assessment, recommendations, implementation order
- **Status**: Complete ✅
- **Created**: 2026-01-11

**Key Analysis**:
- LLM integration feasibility and cost controls
- Complex demo data design approach
- Usage statistics permission tiers
- Lineage strength weighting complexity

---

**LLM_INTEGRATION_TDD.md** (NEW)
- **Purpose**: Specification for integrating real LLM calls into NL2SQL pipeline
- **Scope**: Multi-provider support (OpenAI, Anthropic, Google), cost controls, caching, SQL validation
- **Status**: Ready for Implementation
- **Phase**: 2.2
- **Created**: 2026-01-11
- **Estimated Effort**: 25-30 hours

**Key Features**:
- LLM client abstraction with provider factory
- Rate limiting and cost tracking
- Query caching (24h TTL)
- SQL validation with sqlglot
- Demo mode fallback
- Streaming response support

---

**COMPLEX_DEMO_DATA_TDD.md** (NEW)
- **Purpose**: Specification for realistic demo data with long path traversals
- **Scope**: 18+ BigQuery tables, 29+ dbt models, 5 demo scenarios
- **Status**: Ready for Implementation
- **Phase**: 2.1
- **Created**: 2026-01-11
- **Estimated Effort**: 20-25 hours

**Key Features**:
- Long path traversals (5+ hops)
- Non-obvious naming conventions (20% of tables)
- Bridge/crossref tables for complex joins
- Red herring tables for disambiguation testing
- 5 documented demo scenarios with expected paths

---

**BIGQUERY_USAGE_STATS_EXTRACTOR_TDD.md** (NEW)
- **Purpose**: Specification for extracting usage statistics from BigQuery INFORMATION_SCHEMA
- **Scope**: Query log analysis, column usage tracking, co-occurrence patterns
- **Status**: Ready for Implementation
- **Phase**: 2.3
- **Created**: 2026-01-11
- **Estimated Effort**: 30-35 hours

**Key Features**:
- Permission tier detection (basic/standard/advanced)
- Query parsing with sqlglot for column extraction
- TableUsageStats and ColumnUsageStats entities
- QUERIED_TOGETHER relationship discovery
- Configurable time windows and sampling

---

**USAGE_BASED_LINEAGE_STRENGTH_TDD.md** (NEW)
- **Purpose**: Specification for weighting lineage based on usage patterns
- **Scope**: Strength calculation, implicit lineage discovery, explainability
- **Status**: Ready for Implementation (P2 - after 2.3)
- **Phase**: 2.4
- **Created**: 2026-01-11
- **Estimated Effort**: 20-25 hours
- **Dependencies**: BigQuery Usage Stats Extractor (Phase 2.3)

**Key Features**:
- Usage-based strength scoring (0.1 to 1.0)
- Time decay with 30-day half-life
- USAGE_CORRELATION relationship discovery
- Human-readable strength explanations
- Path finder integration

---

### Phase 20: SQL Assistant API (Intelligence Layer)

**SQL_ASSISTANT_API_TDD.md** (NEW)
- **Purpose**: Real-time SQL assistance with intelligent suggestions, warnings, and disambiguation
- **Scope**: 7 API gaps identified in demo analysis - SQL parsing, table suggestions, join suggestions, PII warnings, performance warnings, role-aware disambiguation, unified endpoint
- **Status**: Draft
- **Phase**: 20
- **Created**: 2026-01-29
- **Estimated Effort**: 15 days (~120 hours)

**Key Features**:
- Real-time SQL parsing with sqlglot
- Context-aware table suggestions with scoring
- Intelligent join path discovery
- PII/security warning generation with auto-fix SQL
- Performance warning with cost estimation
- Role-aware business term disambiguation
- Unified `/api/v1/sql-assistant/analyze` endpoint
- 200-500ms response time target

**SQL_ASSISTANT_API_CRITICAL_ANALYSIS.md** (NEW)
- **Purpose**: Risk analysis and mitigation strategies for SQL Assistant API
- **Status**: Complete
- **Created**: 2026-01-29

**Key Findings**:
- 3 high-risk issues identified (data dependencies, N+1 queries, incomplete SQL handling)
- Recommended mitigations: data readiness validation, batched graph queries, cursor context specification
- Overall risk: MEDIUM (manageable with mitigations)

**Related ADR**: ADR-012-sql-assistant-api-architecture.md

---

**Last Updated**: 2026-01-29
**Total TDDs**: 24 documents (10 implemented, 4 ready for implementation, 4 design phase, 6 Phase 2+ new)
**Next**: SQL Assistant API implementation or Phase 2 parallel tasks
