# Knowledge Extraction Platform - Implementation

A modular, plugin-based platform for extracting knowledge from multiple sources and building a comprehensive knowledge graph in Neo4j.

## Features

- **Plugin Architecture**: Extensible design for adding new knowledge sources
- **Multiple Extractors**: BigQuery, dbt, and Google Cloud Dataplex lineage
- **Neo4j Storage**: Robust graph database backend
- **Comprehensive Testing**: Unit and integration tests for all components
- **Type Safety**: Full type hints and mypy validation

## Architecture

```
┌─────────────────────────────────────────────┐
│         Knowledge Sources                    │
│  ┌──────────┐ ┌──────┐ ┌──────────────┐   │
│  │ BigQuery │ │ dbt  │ │   Dataplex   │   │
│  └────┬─────┘ └──┬───┘ └──────┬───────┘   │
└───────┼──────────┼─────────────┼───────────┘
        │          │              │
        ▼          ▼              ▼
┌─────────────────────────────────────────────┐
│           Plugin Layer                       │
│  ┌────────────────┐  ┌────────────────┐   │
│  │ BQ Extractor   │  │ dbt Extractor  │   │
│  │    Plugin      │  │    Plugin      │   │
│  └────────────────┘  └────────────────┘   │
└───────────────────┬─────────────────────────┘
                    │
                    ▼
┌─────────────────────────────────────────────┐
│         Plugin Manager                       │
│   • Discovery  • Loading  • Orchestration   │
└───────────────────┬─────────────────────────┘
                    │
                    ▼
┌─────────────────────────────────────────────┐
│       Neo4j Storage Adapter                  │
│   • Nodes  • Relationships  • Queries       │
└───────────────────┬─────────────────────────┘
                    │
                    ▼
              ┌──────────┐
              │  Neo4j   │
              │ Database │
              └──────────┘
```

## Installation

### Prerequisites

- Python 3.9+
- Neo4j 5.0+
- Google Cloud SDK (for GCP extractors)
- Service account with appropriate permissions

### Development Setup

```bash
# Clone the repository
git clone <repository-url>
cd ContextEngine

# Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install in development mode
pip install -e ".[dev]"

# Copy environment template
cp .env.example .env

# Edit .env with your credentials
nano .env
```

### Docker Setup

```bash
# Start Neo4j database
docker-compose up -d

# Verify Neo4j is running
docker-compose ps

# Access Neo4j Browser
open http://localhost:7474
```

## Configuration

### Environment Variables

Create a `.env` file with the following variables:

```bash
# Neo4j Configuration
NEO4J_URI=bolt://localhost:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=your-password

# Google Cloud Configuration
GCP_PROJECT_ID=your-project-id
GOOGLE_APPLICATION_CREDENTIALS=/path/to/service-account.json

# Logging
LOG_LEVEL=INFO
LOG_FORMAT=json
```

### Plugin Configuration

Edit `config/plugins.yaml`:

```yaml
plugins:
  - name: BigQueryExtractor
    enabled: true
    config:
      project_id: "${GCP_PROJECT_ID}"
      dataset_filter: ["analytics", "raw_data"]
      credentials_path: "${GOOGLE_APPLICATION_CREDENTIALS}"

  - name: DBTExtractor
    enabled: true
    config:
      project_path: "/path/to/dbt/project"
      manifest_path: "target/manifest.json"
      catalog_path: "target/catalog.json"

  - name: DataplexExtractor
    enabled: true
    config:
      project_id: "${GCP_PROJECT_ID}"
      location: "us-central1"
      credentials_path: "${GOOGLE_APPLICATION_CREDENTIALS}"
```

## Usage

### Command Line Interface

```bash
# List available plugins
knowledge-extract list-plugins

# Validate configuration
knowledge-extract validate-config

# Run extraction for specific plugin
knowledge-extract extract --plugin BigQueryExtractor

# Run extraction for all enabled plugins
knowledge-extract extract --all

# Export graph data
knowledge-extract export --output graph.json

# Show extraction statistics
knowledge-extract stats
```

### Python API

```python
from knowledge_extraction.manager import PluginManager
from knowledge_extraction.storage import Neo4jAdapter

# Initialize storage
storage = Neo4jAdapter({
    'uri': 'bolt://localhost:7687',
    'user': 'neo4j',
    'password': 'password'
})

# Initialize plugin manager
manager = PluginManager(storage=storage)

# Load plugins from configuration
manager.load_from_config('config/plugins.yaml')

# Run extraction
results = manager.run_extraction(['BigQueryExtractor'])

# Access results
for plugin_name, result in results.items():
    print(f"{plugin_name}: {len(result['entities'])} entities")
```

## Development

### Running Tests

```bash
# Run all tests
pytest

# Run specific test file
pytest tests/unit/test_bigquery_extractor.py

# Run with coverage
pytest --cov=knowledge_extraction --cov-report=html

# Run integration tests (requires Docker)
pytest tests/integration/

# Run specific test
pytest tests/unit/test_bigquery_extractor.py::TestBigQueryExtractor::test_extract_entities
```

### Code Quality

```bash
# Format code
black knowledge_extraction tests

# Lint code
ruff check knowledge_extraction tests

# Type checking
mypy knowledge_extraction

# Run all checks
black knowledge_extraction tests && ruff check knowledge_extraction tests && mypy knowledge_extraction && pytest
```

### Adding a New Plugin

1. Create plugin file in `knowledge_extraction/plugins/`
2. Implement `KnowledgeExtractorPlugin` interface
3. Add configuration to `plugins.yaml`
4. Write unit tests
5. Write integration tests
6. Update documentation

See `plugin_development_guide.md` for detailed instructions.

## Project Structure

```
knowledge_extraction/
├── knowledge_extraction/
│   ├── core/              # Core abstractions
│   │   ├── models.py      # Data models
│   │   ├── plugin_base.py # Plugin interface
│   │   ├── storage_adapter.py
│   │   └── exceptions.py
│   ├── plugins/           # Extractor implementations
│   │   ├── bigquery_extractor.py
│   │   ├── dbt_extractor.py
│   │   └── dataplex_extractor.py
│   ├── storage/           # Storage adapters
│   │   └── neo4j_adapter.py
│   ├── manager/           # Orchestration
│   │   ├── plugin_manager.py
│   │   └── config_loader.py
│   └── utils/             # Utilities
│       ├── logging.py
│       └── retry.py
├── tests/
│   ├── unit/              # Unit tests
│   ├── integration/       # Integration tests
│   └── fixtures/          # Test data
├── config/
│   └── plugins.yaml       # Plugin configuration
└── docs/                  # Documentation
```

## Testing Strategy

### Unit Tests
- Mock external dependencies
- Test individual component logic
- Fast execution (<5s for all unit tests)
- >80% code coverage target

### Integration Tests
- Use Docker for Neo4j
- Test end-to-end workflows
- Verify data integrity
- Test plugin combinations

### Test Fixtures
- Sample BigQuery metadata
- Sample dbt manifests
- Sample Dataplex lineage events

## Monitoring and Logging

### Structured Logging

All components use structured logging with configurable levels:

```python
from knowledge_extraction.utils import get_logger

logger = get_logger(__name__)

logger.info("Starting extraction", extra={
    "plugin": "BigQueryExtractor",
    "project_id": project_id
})
```

### Metrics

Track extraction metrics:
- Entity count by type
- Relationship count by type
- Extraction duration
- Error rates
- Success rates

## Troubleshooting

### Common Issues

**Problem**: Cannot connect to Neo4j
```bash
# Check Neo4j is running
docker-compose ps

# Check logs
docker-compose logs neo4j

# Restart Neo4j
docker-compose restart neo4j
```

**Problem**: BigQuery authentication fails
```bash
# Verify service account key
gcloud auth activate-service-account --key-file=$GOOGLE_APPLICATION_CREDENTIALS

# Test BigQuery access
bq ls
```

**Problem**: dbt manifest not found
```bash
# Ensure dbt has been run
cd /path/to/dbt/project
dbt compile

# Verify manifest exists
ls target/manifest.json
```

## Performance Optimization

### Batch Operations
- Use batch inserts for Neo4j (500 nodes/batch)
- Paginate BigQuery results (1000 rows/page)
- Process dbt manifest in chunks

### Caching
- Cache plugin instances
- Cache Neo4j connections
- Cache BigQuery client

### Parallel Processing
- Run multiple plugins concurrently
- Parallel entity resolution
- Async Neo4j writes

## Security Considerations

- Service account keys stored securely
- Environment variables for credentials
- Neo4j authentication required
- Audit logging for all operations
- No credentials in logs or errors

## Contributing

1. Fork the repository
2. Create feature branch
3. Implement changes with tests
4. Run code quality checks
5. Submit pull request

## License

MIT License - see LICENSE file for details

## Support

- Issues: GitHub Issues
- Documentation: See `/docs` directory
- Architecture: See `knowledge_extraction_architecture.md`
- Plugin Guide: See `plugin_development_guide.md`

## Roadmap

### Current (v0.1.0)
- BigQuery extractor
- dbt extractor
- Dataplex lineage extractor
- Neo4j storage
- Basic CLI

### Future
- Incremental extraction
- Change detection
- REST API for graph queries
- Python SDK for exploration
- Additional extractors (Looker, Tableau)
- Entity resolution improvements
- Performance optimizations
