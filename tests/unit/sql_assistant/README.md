# SQL Assistant Unit Tests

This directory contains unit tests for the SQL Assistant services.

## Test Files

| File | Description |
|------|-------------|
| `test_sql_parser.py` | Tests for SQL parsing, table/column extraction, incomplete clause detection |
| `test_orchestrator.py` | Tests for the main orchestration service |

## Running Tests

```bash
# Run all SQL Assistant tests
pytest tests/unit/sql_assistant/ -v

# Run specific test file
pytest tests/unit/sql_assistant/test_sql_parser.py -v

# Run with coverage
pytest tests/unit/sql_assistant/ --cov=nl2sql_service.api.services.sql_assistant
```

## Test Categories

### SQL Parser Tests
- Simple SELECT parsing
- JOIN query parsing
- Table alias handling
- Column reference resolution
- Incomplete clause detection
- Ambiguous term identification
- Syntax error handling

### Orchestrator Tests
- Component coordination
- Parallel execution
- Error handling
- Role propagation
- Convenience methods

## Mocking Strategy

Tests use mocks for external dependencies:
- `mock_sql_parser` - Mock SQL parser service
- `mock_table_scorer` - Mock table suggestion service
- `mock_join_finder` - Mock join discovery service
- `mock_security_checker` - Mock security analysis service
- `mock_perf_analyzer` - Mock performance analysis service
- `mock_disambiguator` - Mock disambiguation service

This allows testing the orchestrator logic without requiring real graph connections.
