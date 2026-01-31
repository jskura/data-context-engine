# API End-to-End Tests

This directory contains end-to-end tests for the Knowledge Extraction and NL2SQL APIs that use a **real Neo4j database** instead of mocks.

## Purpose

These tests verify the complete API stack works correctly with real data:
- FastAPI endpoints respond correctly
- Neo4j queries return expected data
- Response models serialize properly
- Pagination and filtering work as expected

## Prerequisites

1. **Neo4j Database Running**
   - **Option A (Recommended):** Start Neo4j Desktop and run your database
   - **Option B:** Docker: `docker compose up -d neo4j`
   - Default connection: `bolt://localhost:7687`

2. **Environment Configuration**
   - Copy `.env.test.example` to `.env.test`
   - Set Neo4j credentials:
     ```
     NEO4J_URI=bolt://localhost:7687
     NEO4J_USER=neo4j
     NEO4J_PASSWORD=your_password
     NEO4J_DATABASE=neo4j
     ```

## Running Tests

```bash
# Run all API E2E tests
pytest tests/e2e/api/ -v -m e2e

# Run specific test file
pytest tests/e2e/api/test_knowledge_extraction_api.py -v

# Run tests with output
pytest tests/e2e/api/ -v -s
```

## Test Structure

### conftest.py

Provides fixtures for:
- **api_test_config**: Configuration from environment
- **api_neo4j_driver**: Session-scoped Neo4j driver
- **api_neo4j_storage**: Neo4j storage adapter
- **test_data_loaded**: Loads test entities and relationships into Neo4j
- **api_client**: FastAPI TestClient with dependency overrides

### test_knowledge_extraction_api.py

Tests for the Knowledge Extraction API:
- **TestHealthEndpoint**: Health check verification
- **TestEntityEndpoints**: CRUD operations for entities
- **TestSearchEndpoints**: Full-text and advanced search
- **TestLineageEndpoints**: Upstream/downstream lineage
- **TestStatisticsEndpoint**: Graph statistics
- **TestColumnEndpoints**: Column-level queries
- **TestCrossSourceQueries**: Multi-source system queries
- **TestIntegrationScenarios**: Real-world use case scenarios

### test_nl2sql_api.py

Tests for the NL2SQL Service API (Phase 17 & 19):
- **TestNL2SQLHealthEndpoint**: Service health checks
- **TestModelChatEndpoint**: Model chat (Phase 19) - metadata exploration
- **TestModelChatVisualization**: Graph visualization in responses
- **TestModelChatPhase17Handoff**: Data query detection and handoff
- **TestModelChatEdgeCases**: Error handling and edge cases
- **TestModelChatIntegration**: Realistic conversation workflows

### test_full_pipeline.py

Full pipeline tests (Extract → Store → API):
- **TestFullPipeline**: Complete workflow from extraction to API query
- **TestPipelineDataIntegrity**: Verify data integrity through the pipeline

## Test Data

The `test_data_loaded` fixture creates a realistic data model:

```
Datasets:
  - bigquery:test-project.analytics
  - bigquery:test-project.raw

Tables:
  - dim_customers (analytics) -> with columns
  - fct_orders (analytics) -> with columns
  - raw_customers (raw)
  - raw_orders (raw)

dbt Models:
  - stg_customers
  - dim_customers

Relationships:
  - CONTAINS (Dataset -> Table)
  - HAS_COLUMN (Table -> Column)
  - DERIVED_FROM (lineage)
  - MATERIALIZES (dbt -> BigQuery)
  - DEPENDS_ON (dbt lineage)
  - JOINS_TO (foreign key)
```

## Cleanup

Tests automatically clean up:
- Data is cleared before loading fixtures
- Data is cleared after all tests complete
- Module-scoped fixtures ensure efficient test runs

## Troubleshooting

### Connection Failed
```
Could not connect to Neo4j at bolt://localhost:7687
```
- Ensure Neo4j is running
- Check credentials in `.env.test`

### Tests Hang
- Neo4j may have too many open connections
- Restart Neo4j Desktop
- Check connection pool settings

### Import Errors
- Ensure virtual environment is activated
- Run `pip install -e .` from project root
