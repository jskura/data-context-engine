# ContextEngine Documentation

This directory contains comprehensive documentation for the ContextEngine knowledge extraction platform.

## Directory Structure

```
docs/
├── README.md                  # This file
├── adr/                       # Architecture Decision Records
│   ├── README.md
│   ├── ADR-001-...           # Individual ADRs
│   └── template.md
├── tdd/                       # Technical Design Documents
│   ├── README.md
│   ├── E2E_TESTING_TDD.md
│   └── ...
└── guides/                    # User guides and tutorials
    └── ...
```

## Documentation Categories

### Architecture Decision Records (ADRs)

**Location**: `docs/adr/`

Records of significant architectural decisions made during development. Each ADR documents:
- Context and problem statement
- Decision drivers
- Considered options
- Decision made and rationale
- Consequences

**Current ADRs**:
- ADR-001: [Topic]
- ADR-002: Dataplex Catalog Extractor Architecture
- ADR-003: Dataplex Asset Organization Strategy
- ADR-004: Dataplex to BigQuery Entity Mapping
- ADR-005: Dataplex Metadata Extraction Scope
- **ADR-006**: Hybrid GCP Testing Approach
- **ADR-007**: TestDataManager Pattern
- **ADR-008**: Custom dbt Test Project
- **ADR-009**: Transaction-Based Test Isolation
- **ADR-010**: pytest Fixture Architecture

See `adr/README.md` for more details on ADRs.

### Technical Design Documents (TDDs)

**Location**: `docs/tdd/`

Detailed technical specifications created before implementation. TDDs include:
- Requirements and objectives
- Architecture and design
- Implementation details
- Testing strategies
- Success criteria

**Current TDDs**:
- **E2E_TESTING_TDD.md**: Complete specification for Phase 10 E2E testing (11,000+ lines)
- **E2E_TESTING_CRITICAL_ANALYSIS.md**: Risk analysis and mitigation strategies (5,000+ lines)

See `tdd/README.md` for more details on TDDs.

### User Guides

**Location**: `docs/guides/`

Step-by-step guides for using ContextEngine features.

### API Documentation

**Location**: `docs/api/`

Auto-generated API documentation for the codebase.

## Documentation Standards

### Writing Style

- **Clear and Concise**: Use simple language
- **Structured**: Use headings, lists, and code blocks
- **Examples**: Provide concrete examples
- **Complete**: Document all decisions and rationale

### Markdown Format

All documentation uses GitHub-Flavored Markdown:
- Headers: `#`, `##`, `###`
- Code blocks: ````python` ... ````
- Links: `[text](url)`
- Tables: Standard markdown tables
- Admonitions: Use blockquotes for warnings/notes

### Code Examples

Always provide complete, runnable code examples:

```python
# Good: Complete example
from context_engine.extractors import BigQueryExtractor

extractor = BigQueryExtractor(
    project_id="my-project",
    datasets=["analytics"]
)
entities = list(extractor.extract_entities())
```

### Diagrams

Use ASCII art for simple diagrams:

```
┌─────────────┐
│  Extractor  │
└──────┬──────┘
       │
       ▼
┌─────────────┐
│   Storage   │
└─────────────┘
```

For complex diagrams, consider:
- Mermaid (if supported by viewer)
- ASCII art (universally supported)
- External tools (link to images)

## Documentation Workflow

### Creating New Documentation

1. **Determine Type**:
   - Significant decision? → Create ADR
   - Implementation plan? → Create TDD
   - User-facing guide? → Create guide

2. **Use Template**:
   - ADRs: `docs/adr/template.md`
   - TDDs: Follow existing structure

3. **Write Draft**:
   - Follow documentation standards
   - Include all required sections
   - Add code examples

4. **Review**:
   - Check for clarity
   - Verify code examples work
   - Ensure completeness

5. **Commit**:
   - Use descriptive commit message
   - Link to related issues/PRs

### Updating Documentation

- Keep documentation in sync with code
- Update ADRs if decisions change (add "Superseded by" section)
- Version TDDs if implementation differs significantly
- Add "Last Updated" date to evolving documents

## Finding Documentation

### By Topic

- **Testing**: `tdd/E2E_TESTING_*.md`, `adr/ADR-006 through ADR-010`
- **Extractors**: `adr/ADR-002 through ADR-005`
- **Architecture**: All ADRs
- **Setup**: See main `README.md` and `tests/e2e/README.md`

### By Phase

- **Phase 10 (E2E Testing)**:
  - TDD: `tdd/E2E_TESTING_TDD.md`
  - Analysis: `tdd/E2E_TESTING_CRITICAL_ANALYSIS.md`
  - ADRs: ADR-006 through ADR-010
  - Tests: `../tests/e2e/README.md`

### By Component

- **BigQuery**: ADR-006, ADR-007, E2E_TESTING_TDD.md
- **dbt**: ADR-008, E2E_TESTING_TDD.md
- **Neo4j**: ADR-009, E2E_TESTING_TDD.md
- **pytest**: ADR-010

## Contributing to Documentation

### Documentation is Code

- Documentation is as important as code
- Changes to features require documentation updates
- Undocumented features don't exist

### Excessive Documentation Philosophy

From `CLAUDE.md`:
> "Always use excessive documentation. Document the files what they are for. Document methods. Keep precise documentation of progress and the plan."

We believe in:
- **Over-documenting**: Better too much than too little
- **Explaining Why**: Not just what, but why decisions were made
- **Context**: Provide historical context for decisions
- **Examples**: Show, don't just tell
- **Maintenance**: Keep docs up to date

### PR Requirements

Pull requests must include:
- Updated documentation for changed features
- New ADRs for significant decisions
- Updated README files if structure changes
- Code comments for complex logic

## Documentation Tools

### Local Viewing

View markdown locally:
```bash
# VS Code with Markdown Preview
code README.md

# Browser-based viewers
grip README.md
```

### Generating API Docs

```bash
# Generate API documentation
python -m pdoc context_engine --html --output-dir docs/api/
```

### Linting

```bash
# Check markdown formatting
markdownlint docs/**/*.md

# Check links
markdown-link-check docs/**/*.md
```

## Related Resources

### External Documentation

- **pytest**: https://docs.pytest.org/
- **Neo4j**: https://neo4j.com/docs/
- **BigQuery**: https://cloud.google.com/bigquery/docs
- **dbt**: https://docs.getdbt.com/

### Project Documentation

- **Main README**: `../README.md`
- **Implementation Plan**: `../IMPLEMENTATION_PLAN.md`
- **Directory Structure**: `../DIRECTORY_STRUCTURE.md`
- **Test README**: `../tests/e2e/README.md`

## Support

For questions about documentation:
1. Check this README and category READMEs
2. Search ADRs for related decisions
3. Check TDDs for detailed specifications
4. Review code comments
5. Ask the team

---

**Last Updated**: 2024-01-23
**Maintained By**: ContextEngine Team
