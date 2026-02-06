# Architecture Decision Records (ADRs)

This directory contains Architecture Decision Records for significant technical decisions made during the development of ContextEngine.

## What is an ADR?

An Architecture Decision Record (ADR) is a document that captures an important architectural decision made along with its context and consequences.

### Why ADRs?

- **Historical Context**: Understand why decisions were made
- **Prevent Revisiting**: Avoid rehashing settled decisions
- **Onboarding**: Help new team members understand the system
- **Knowledge Sharing**: Distribute knowledge across the team
- **Decision Tracking**: See evolution of architecture over time

## ADR Format

Each ADR follows this structure:

```markdown
# ADR-XXX: Title

**Status**: Accepted | Proposed | Deprecated | Superseded

**Date**: YYYY-MM-DD

**Context**: [Phase/Feature]

## Context and Problem Statement
[What is the issue we're trying to address?]

## Decision Drivers
[What factors influence this decision?]

## Considered Options
### Option 1: [Name]
**Pros**: ...
**Cons**: ...

### Option 2: [Name] ✅ SELECTED
**Pros**: ...
**Cons**: ...

## Decision
[What was decided and why?]

## Consequences
### Positive
### Negative

## Related Decisions
[Links to related ADRs]

## References
[Links to code, docs, etc.]

## Notes
[Additional context, lessons learned]
```

## Current ADRs

### Phase 10: End-to-End Testing

**ADR-006**: [Hybrid GCP Testing Approach](./ADR-006-hybrid-gcp-testing-approach.md)
- **Decision**: Use real BigQuery for main tests, mocks for CI/CD
- **Rationale**: Balance thorough validation with developer productivity
- **Status**: Accepted
- **Impact**: Test execution strategy, fixture design

**ADR-007**: [TestDataManager Pattern](./ADR-007-testdatamanager-pattern.md)
- **Decision**: Use Python class for idempotent test data management
- **Rationale**: Reliability, known counts, maintainability
- **Status**: Accepted
- **Impact**: Test data setup, BigQuery usage

**ADR-008**: [Custom dbt Test Project](./ADR-008-custom-dbt-test-project.md)
- **Decision**: Create custom minimal dbt project, not use jaffle_shop
- **Rationale**: Avoid version drift, full control, targeted testing
- **Status**: Accepted
- **Impact**: Test project structure, maintenance burden

**ADR-009**: [Transaction-Based Test Isolation](./ADR-009-transaction-based-test-isolation.md)
- **Decision**: Use fixture-based cleanup before/after each test
- **Rationale**: Reliability, simplicity, pytest integration
- **Status**: Accepted
- **Impact**: Neo4j fixture design, test independence

**ADR-010**: [pytest Fixture Architecture](./ADR-010-pytest-fixture-architecture.md)
- **Decision**: Hierarchical fixture structure with appropriate scopes
- **Rationale**: Clarity, reusability, performance
- **Status**: Accepted
- **Impact**: Test organization, fixture dependencies

### Phase 20: SQL Assistant API

**ADR-012**: [SQL Assistant API Architecture](./ADR-012-sql-assistant-api-architecture.md)
- **Decision**: Multiple architectural decisions for SQL Assistant API
- **Rationale**: Document deployment location, API design, parsing strategy, LLM usage, role management
- **Status**: Proposed
- **Impact**: NL2SQL service extension, new API endpoints

Key decisions documented:
1. Extend NL2SQL Service (not new microservice)
2. Both individual + unified endpoints
3. sqlglot for SQL parsing with regex fallback
4. Hybrid LLM strategy (rules default, LLM opt-in)
5. Session-scoped role management
6. 200-500ms response time target
7. Assume data exists + validation warnings

### Earlier Phases

**ADR-002**: Dataplex Catalog Extractor Architecture
- **Decision**: Direct API integration with schema validation
- **Status**: Accepted

**ADR-003**: Dataplex Asset Organization Strategy
- **Decision**: Hierarchical organization by location and type
- **Status**: Accepted

**ADR-004**: Dataplex to BigQuery Entity Mapping
- **Decision**: Bidirectional sync with SAME_AS relationships
- **Status**: Accepted

**ADR-005**: Dataplex Metadata Extraction Scope
- **Decision**: Extract core metadata, defer advanced features
- **Status**: Accepted

## ADR Statuses

- **Proposed**: Under consideration, not yet decided
- **Accepted**: Decision made and implemented
- **Deprecated**: No longer relevant
- **Superseded**: Replaced by newer ADR

## When to Create an ADR

Create an ADR when making decisions about:

### Architecture
- Major component design
- Technology selection
- Integration patterns
- Data models

### Process
- Testing strategies
- Deployment approaches
- Development workflows
- Quality standards

### Not ADR-Worthy
- Minor implementation details
- Temporary workarounds
- Routine bug fixes
- Straightforward features

## ADR Workflow

### 1. Identify Decision

When facing a significant choice:
- Multiple viable options exist
- Decision has lasting impact
- Team needs to align
- Future developers will ask "why?"

### 2. Research Options

For each option:
- Document pros and cons
- Consider consequences
- Evaluate against decision drivers
- Gather team input

### 3. Create Draft ADR

```bash
# Copy template
cp docs/adr/template.md docs/adr/ADR-XXX-descriptive-title.md

# Fill in sections
# - Context and problem statement
# - Decision drivers
# - All considered options
# - Leave "Decision" section empty initially
```

### 4. Discuss with Team

- Share draft ADR
- Discuss trade-offs
- Consider additional options
- Build consensus

### 5. Make Decision

- Document chosen option
- Explain rationale
- Note dissenting views
- Update status to "Accepted"

### 6. Implement

- Make decision visible in code
- Reference ADR in PRs
- Update related documentation

### 7. Review and Update

- Periodically review ADRs
- Update if context changes
- Mark as "Deprecated" or "Superseded" if invalidated

## ADR Guidelines

### DO

✅ **Be Specific**: Clear problem statement and solution
✅ **Show Trade-offs**: Document pros/cons of each option
✅ **Explain Rationale**: Why this option over others
✅ **Include Consequences**: Both positive and negative
✅ **Link to Code**: Reference implementations
✅ **Date Decisions**: Record when decision was made
✅ **Update Status**: Keep status current

### DON'T

❌ **Avoid Bikeshedding**: Focus on significant decisions
❌ **Skip Options**: Show you considered alternatives
❌ **Hide Downsides**: Be honest about negative consequences
❌ **Assume Context**: Future readers won't have your context
❌ **Leave Incomplete**: Finish the ADR before implementing
❌ **Forget to Update**: Keep ADRs current

## ADR Numbering

ADRs are numbered sequentially:
- **ADR-001** through **ADR-999**: Main ADRs
- Numbers are never reused
- Gaps in sequence are ok (deleted ADRs)

When creating a new ADR:
```bash
# Find highest number
ls docs/adr/ADR-*.md | sort -V | tail -1

# Use next number
# e.g., if last is ADR-010, create ADR-011
```

## ADR Templates

### Standard Template

For most decisions, use `template.md`:
```bash
cp docs/adr/template.md docs/adr/ADR-XXX-title.md
```

### Quick Template

For straightforward decisions:
```markdown
# ADR-XXX: Title

**Status**: Accepted
**Date**: YYYY-MM-DD

## Problem
[Brief problem statement]

## Decision
[What we decided]

## Rationale
[Why we decided this]

## Consequences
[What this means]
```

## Maintaining ADRs

### When Code Changes

If implementation changes significantly:
1. Update "Consequences" section
2. Add "Notes" about what changed
3. Consider if decision still holds
4. If decision invalidated, create new ADR

### When Requirements Change

If requirements make decision obsolete:
1. Mark ADR as "Deprecated"
2. Add note explaining why
3. Create new ADR if needed

### When Superseded

If a new ADR replaces an old one:
1. Mark old ADR as "Superseded"
2. Reference new ADR: "Superseded by ADR-XXX"
3. In new ADR, reference old: "Supersedes ADR-YYY"

## Finding ADRs

### By Topic

- **Testing**: ADR-006 through ADR-010
- **Data Sources**: ADR-002 through ADR-005
- **SQL Assistant**: ADR-012
- **Architecture**: All ADRs

### By Phase

- **Phase 20 (SQL Assistant)**: ADR-012
- **Phase 10 (E2E Testing)**: ADR-006 through ADR-010
- **Earlier Phases**: ADR-001 through ADR-005

### By Status

```bash
# List all accepted ADRs
grep -l "Status.*Accepted" docs/adr/ADR-*.md

# List all superseded ADRs
grep -l "Status.*Superseded" docs/adr/ADR-*.md
```

## Related Documentation

- **TDDs**: `../tdd/` - Detailed technical designs
- **Guides**: `../guides/` - Implementation guides
- **Code**: Reference implementations in codebase

## Examples of Good ADRs

From this project:

- **ADR-007 (TestDataManager)**: Excellent option comparison, clear rationale
- **ADR-008 (Custom dbt Project)**: Great "cons" of alternatives, version drift example
- **ADR-010 (Fixture Architecture)**: Good diagrams, clear hierarchy

## Tools

### Generating ADR Index

```bash
# List all ADRs with status
for file in docs/adr/ADR-*.md; do
  title=$(grep "^# ADR-" "$file")
  status=$(grep "Status:" "$file" | head -1)
  echo "$title - $status"
done
```

### Checking ADR Format

```bash
# Check all ADRs have required sections
for file in docs/adr/ADR-*.md; do
  echo "Checking $file"
  grep -q "## Context and Problem Statement" "$file" || echo "  Missing: Context"
  grep -q "## Decision" "$file" || echo "  Missing: Decision"
  grep -q "## Consequences" "$file" || echo "  Missing: Consequences"
done
```

## References

- ADR concept: https://adr.github.io/
- Michael Nygard's post: http://thinkrelevance.com/blog/2011/11/15/documenting-architecture-decisions

---

**Last Updated**: 2026-01-29
**Total ADRs**: 12 (ADR-001 through ADR-012)
