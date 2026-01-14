# NL2SQL Context Generator

The NL2SQL Context Generator provides intelligent context generation for natural language to SQL query translation. It traverses the knowledge graph to assemble rich context packages optimized for LLM consumption.

## Features

- **Business Concept Extraction** - Pattern-based extraction of metrics, dimensions, filters, temporal, and entity concepts
- **Intent Detection** - Identifies query intents (aggregate, filter, group, compare, trend, rank)
- **Four-Layer Traversal** - Business → Semantic → Logical → Physical layer traversal
- **Glossary Matching** - Exact, synonym, and fuzzy matching to glossary terms
- **Join Path Discovery** - Automatic discovery of optimal join paths between tables
- **Context Packaging** - Comprehensive context packages with confidence scores
- **Multiple Output Formats** - Google CA, OpenAI, Anthropic formatters

## Module Structure

```
knowledge_extraction/context/
├── __init__.py          # Package exports
├── models.py            # Data models (ContextPackage, BusinessConcept, etc.)
├── extraction.py        # ConceptExtractor and KeywordExtractor
├── traversal.py         # GraphTraverser and ExampleQueryFinder
├── packaging.py         # ContextPackager and PromptFormatter
├── generator.py         # Main ContextGenerator class
├── formatters/
│   ├── __init__.py      # Formatter exports
│   ├── google_ca.py     # Google Conversational Analytics format
│   ├── openai.py        # OpenAI function calling format
│   └── anthropic.py     # Anthropic Claude XML format
└── README.md            # This file
```

## Quick Start

```python
from knowledge_extraction.context import ContextGenerator

# Create generator with storage
generator = ContextGenerator(storage=neo4j_adapter)

# Generate context for a question
context = await generator.generate(
    question="What are our top customers by revenue?",
    user_context={"role": "Sales Analyst"}
)

# Access the generated context
print(f"Confidence: {context.confidence:.0%}")
print(f"Tables: {[t.name for t in context.recommended_tables]}")
print(context.prompt_context)
```

## The 7-Step Process

1. **Parse Question** - Extract business concepts using pattern matching
2. **Match Glossary** - Find matching glossary terms (Business Layer)
3. **Find Semantics** - Resolve semantic definitions (Semantic Layer)
4. **Resolve Logic** - Find logical models (Logical Layer)
5. **Map Physical** - Map to physical tables and columns (Physical Layer)
6. **Discover Joins** - Find optimal join paths between tables
7. **Package Context** - Assemble into ContextPackage for LLM consumption

## API Endpoints

```
POST /api/v1/context/generate      - Generate context for a question
GET  /api/v1/context/generate      - Simple GET interface
POST /api/v1/context/terms/lookup  - Look up a business term
GET  /api/v1/context/terms/{term}  - Term lookup (GET)
POST /api/v1/context/sql/validate  - Validate generated SQL
GET  /api/v1/context/examples      - Get example queries
DELETE /api/v1/context/cache       - Clear context cache
GET  /api/v1/context/health        - Service health check
```

## Output Formats

### Standard Format
Default format with complete context package including all fields.

### Google CA Format
Optimized for Google Conversational Analytics:
- dataSource: Schema with tables, columns, relationships
- semanticModel: Metrics, dimensions, business terms
- conversationalSamples: Example queries
- businessRules: Filters and restrictions

### OpenAI Format
Optimized for OpenAI function calling:
- system_prompt: Expert SQL analyst instructions
- tools: SQL generation tool definitions
- context_message: Schema and context in markdown

### Anthropic Format
Optimized for Claude with XML structure:
- system_prompt: Task instructions
- user_prompt: XML-structured context
- tools: Tool definitions

## Configuration

```python
from knowledge_extraction.context import ContextGeneratorConfig, PackagingConfig

config = ContextGeneratorConfig(
    enable_caching=True,
    cache_ttl_seconds=3600,
    packaging_config=PackagingConfig(
        max_tables=10,
        max_examples=5,
        include_sample_values=True,
    ),
)

generator = ContextGenerator(storage=adapter, config=config)
```

## Factory Methods

```python
from knowledge_extraction.context import ContextGeneratorFactory

# Default configuration
generator = ContextGeneratorFactory.create_default(storage)

# Google Conversational Analytics
generator = ContextGeneratorFactory.create_for_google_ca(storage)

# OpenAI function calling
generator = ContextGeneratorFactory.create_for_openai(storage)

# Anthropic Claude
generator = ContextGeneratorFactory.create_for_anthropic(storage)
```

## Testing

Run unit tests:

```bash
pytest tests/unit/test_context_generator.py -v
```

Test coverage includes:
- ConceptExtractor: 14 tests for extraction and intent detection
- KeywordExtractor: 4 tests for keyword extraction
- ContextPackager: 5 tests for packaging logic
- Formatters: 9 tests for Google CA, OpenAI, Anthropic formats
- Data models: 8 tests for serialization
- Integration: 4 tests with mocked storage
- Edge cases: 5 tests for error handling

## Dependencies

- Python 3.12+
- Neo4j (via storage adapter)
- PathDiscoveryEngine (for join paths)
- LayerClassifier (for entity classification)

## Related Modules

- `knowledge_extraction/similarity/` - Entity similarity detection
- `knowledge_extraction/pathfinder/` - Path discovery
- `knowledge_extraction/layers/` - Layer classification
