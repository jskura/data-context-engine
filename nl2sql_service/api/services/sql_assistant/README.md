# SQL Assistant Services

This directory contains the service layer for the SQL Assistant API.

## Overview

The SQL Assistant provides real-time SQL analysis, suggestions, and warnings to help users write better SQL queries. It integrates with the Knowledge Graph for metadata lookups and supports role-based disambiguation.

## Services

### SqlParserService (`sql_parser.py`)
Parses SQL queries using sqlglot to extract structural information:
- Table names and aliases
- Column references
- Incomplete clauses (for autocomplete)
- Ambiguous business terms
- Syntax errors

### TableScorerService (`table_scorer.py`)
Generates ranked table suggestions based on:
- Name match (40 pts)
- Column match (10 pts each)
- Query frequency (15 pts)
- Already in query (30 pts)
- Role preference (15 pts)
- Co-occurrence (10 pts)

### JoinFinderService (`join_finder.py`)
Discovers join conditions between tables:
- Foreign key relationships
- Usage patterns from query logs
- Inferred joins via shared columns

### SecurityCheckerService (`security_checker.py`)
Detects PII and security issues:
- PII column detection
- Sensitive data warnings
- Compliance tag checking
- Auto-fix SQL generation

### PerfAnalyzerService (`perf_analyzer.py`)
Analyzes query performance implications:
- Large table scan detection
- Missing partition filter warnings
- SELECT * warnings
- Cost estimation

### DisambiguatorService (`disambiguator.py`)
Resolves ambiguous business terms:
- Ontology term lookups
- Role-based defaults
- Optional LLM-enhanced selection
- SQL expression mapping

### OntologyGlossaryAdapter (`ontology_adapter.py`)
Bridges the Ontology Editor API to SQL Assistant:
- Transforms OntologyTerm to interpretations
- Follows DEFINES relationships
- Infers SQL expressions
- Manages role preferences

### SqlAssistantOrchestrator (`orchestrator.py`)
Main orchestration service that:
- Coordinates all analysis components
- Runs components in parallel
- Assembles unified response
- Handles errors gracefully

## Usage

```python
from nl2sql_service.api.services.sql_assistant import (
    SqlAssistantOrchestrator,
    SqlParserService,
    TableScorerService,
    # ... other services
)

# Create orchestrator with services
orchestrator = SqlAssistantOrchestrator(
    sql_parser=SqlParserService(),
    table_scorer=TableScorerService(graph_client, usage_client),
    # ... other services
)

# Analyze SQL
response = await orchestrator.analyze(request)
```

## Dependencies

- `sqlglot`: SQL parsing library
- Knowledge Graph API client (for metadata lookups)
- Usage statistics client (for query patterns)
- Ontology API client (for term disambiguation)
- Optional: Gemini client (for LLM disambiguation)

## Configuration

The services support the following configuration:
- `max_table_suggestions`: Maximum table suggestions (default: 10)
- `max_join_suggestions`: Maximum join suggestions (default: 5)
- `include_columns`: Include column info in suggestions (default: true)
- `use_llm_disambiguation`: Use LLM for disambiguation (default: false)
- `perf_warning_row_threshold`: Row threshold for warnings (default: 100,000)
