# ADR-002: Aspect Parser Registry Pattern

**Status**: Accepted
**Date**: 2025-01-20
**Decision Makers**: Knowledge Extraction Team, Architecture Team
**Stakeholders**: Data Engineering, Plugin Developers, Data Governance

## Context

The Dataplex Catalog Extractor needs to parse Aspects from Dataplex Universal Catalog. Aspects are metadata instances that conform to AspectTypes (schema templates), stored as Protocol Buffer `Struct` objects with arbitrary nested data.

### Key Challenges

1. **Schema Variations**: Different aspect types have different structures (e.g., "columns" vs "fields", "dataType" vs "data_type")

2. **Inconsistent Naming**: Even within the same aspect type, field names vary across systems:
   - Column names: `column`, `columnName`, `name`, `field_name`
   - Data types: `dataType`, `data_type`, `type`, `fieldType`

3. **Nested Complexity**: Aspects can have deeply nested structures:
   ```json
   {"schema": {"fields": [{"column": "...", "type": "..."}]}}
   ```
   vs
   ```json
   {"columns": [{"name": "...", "dataType": "..."}]}
   ```

4. **Custom Aspect Types**: Users create custom aspect types with unique structures that we cannot predict

5. **Brittle Parsing**: Hardcoded parsing logic breaks when:
   - Google changes aspect schema formats
   - Users define custom aspect types
   - Different source systems produce different formats

### Initial Approach (Problematic)

```python
# Fragile hardcoded parsing
schema_data = MessageToDict(aspect.data._pb) if aspect.data else {}
columns = schema_data.get("columns", [])  # Breaks if key is "fields"

for col in columns:
    name = col.get("column")  # Breaks if key is "name"
    data_type = col.get("dataType")  # Breaks if key is "data_type"
```

**Problems**:
- Fails silently when keys don't match
- No fallback logic
- Cannot extend for new aspect types
- Duplicates parsing logic across codebase

## Decision

**We will implement an AspectParserRegistry pattern with specialized parsers for different aspect types and a generic fallback parser.**

### Architecture

```
AspectParser (ABC)
    ├── parse(aspect: Aspect) -> Dict[str, Any]
    └── supports_aspect_type(aspect_type: str) -> bool

AspectParserRegistry
    ├── parsers: List[AspectParser]
    ├── register_parser(parser: AspectParser)
    └── parse(aspect: Aspect) -> Dict[str, Any]

Specialized Parsers:
    ├── SchemaAspectParser (schema, table_schema, column)
    ├── DataQualityAspectParser (quality, dq, validation)
    ├── LineageAspectParser (lineage, dependency, provenance)
    └── GenericAspectParser (fallback for all types)
```

### Core Components

#### 1. Abstract Base Parser

```python
class AspectParser(ABC):
    """Abstract base for aspect parsers."""

    @abstractmethod
    def parse(self, aspect: Aspect) -> Dict[str, Any]:
        """Parse aspect into normalized structure."""
        pass

    @abstractmethod
    def supports_aspect_type(self, aspect_type: str) -> bool:
        """Check if this parser supports the aspect type."""
        pass

    def _safe_extract(
        self,
        data: Dict[str, Any],
        keys: List[str],
        default: Any = None
    ) -> Any:
        """Safely extract value with multiple key attempts."""
        for key in keys:
            if "." in key:  # Handle nested keys
                value = data
                for part in key.split("."):
                    if isinstance(value, dict) and part in value:
                        value = value[part]
                    else:
                        value = None
                        break
                if value is not None:
                    return value
            elif key in data:
                return data[key]
        return default
```

#### 2. Schema Aspect Parser (Example)

```python
class SchemaAspectParser(AspectParser):
    """Parser for schema aspects with robust fallback logic."""

    def parse(self, aspect: Aspect) -> Dict[str, Any]:
        data = MessageToDict(aspect.data._pb) if aspect.data else {}

        # Try multiple paths to find columns
        columns_raw = (
            data.get("columns") or
            data.get("fields") or
            data.get("schema", {}).get("fields") or
            data.get("schema", {}).get("columns") or
            []
        )

        normalized_columns = []
        for idx, col in enumerate(columns_raw):
            normalized_columns.append({
                "name": self._extract_name(col),
                "data_type": self._extract_type(col),
                "description": col.get("description", ""),
                "ordinal_position": self._safe_extract(
                    col,
                    ["ordinalPosition", "ordinal_position", "position"],
                    idx
                ),
                # ... more fields with fallbacks
            })

        return {"columns": normalized_columns}

    def _extract_name(self, col: Dict) -> str:
        """Extract column name with fallbacks."""
        return self._safe_extract(
            col,
            ["column", "name", "columnName", "field_name"],
            "unknown_column"
        )

    def supports_aspect_type(self, aspect_type: str) -> bool:
        return any(keyword in aspect_type.lower()
                  for keyword in ["schema", "table_schema", "column"])
```

#### 3. Registry with Automatic Selection

```python
class AspectParserRegistry:
    """Registry of aspect parsers with automatic selection."""

    def __init__(self):
        self.parsers = [
            SchemaAspectParser(),
            DataQualityAspectParser(),
            LineageAspectParser(),
            # GenericAspectParser added last as fallback
        ]
        self._fallback_parser = GenericAspectParser()

    def parse(self, aspect: Aspect) -> Dict[str, Any]:
        """Find appropriate parser and parse aspect."""
        aspect_type = aspect.aspect_type

        # Try registered parsers in order
        for parser in self.parsers:
            if parser.supports_aspect_type(aspect_type):
                try:
                    return parser.parse(aspect)
                except Exception as e:
                    logger.warning(f"Parser {parser.__class__.__name__} failed: {e}")
                    continue  # Try next parser

        # Fallback to generic parser (always succeeds)
        return self._fallback_parser.parse(aspect)
```

### Usage in Extractor

```python
class DataplexCatalogExtractor:
    def __init__(self, config):
        self.aspect_registry = AspectParserRegistry()

    def _extract_entry(self, entry: Entry):
        if entry.aspects:
            for aspect_key, aspect in entry.aspects.items():
                # Parse with appropriate parser
                aspect_data = self.aspect_registry.parse(aspect)
                # aspect_data is now normalized
```

## Use Cases Enabled

### 1. Robust Schema Parsing

**Scenario**: Google changes aspect schema from "columns" to "fields"

**Without Registry**: Code breaks, extraction fails
**With Registry**: Fallback logic handles both formats seamlessly

### 2. Custom Aspect Types

**Scenario**: User creates custom "data_ownership" aspect type

**Solution**: Register custom parser
```python
registry = AspectParserRegistry()
registry.register_parser(CustomOwnershipParser())
```

### 3. Multi-Format Support

**Scenario**: Same aspect type has different formats from different sources

**Solution**: Parser tries multiple key variations
```python
name = self._safe_extract(col, ["column", "name", "columnName"])
```

### 4. Graceful Degradation

**Scenario**: Unknown aspect type encountered

**Solution**: Generic parser returns raw dict (no failure)

## Consequences

### Benefits

1. **Robustness**: Handles schema variations without code changes
2. **Extensibility**: Easy to add new parsers for custom aspect types
3. **Testability**: Each parser can be unit tested independently
4. **Maintainability**: Parsing logic is isolated and organized
5. **Fail-Safe**: Generic parser ensures extraction never fails
6. **Reusability**: Parsers can be shared across extractors

### Costs

1. **Complexity**: More classes and abstractions than simple parsing
2. **Initial Effort**: Requires upfront design and implementation
3. **Learning Curve**: Developers need to understand registry pattern
4. **Overhead**: Slight performance cost from parser lookup

**Mitigation**: Benefits far outweigh costs for production system

### Performance Considerations

**Parser Selection**: O(n) where n = number of registered parsers (typically <10)
**Parsing**: Same as direct parsing (no additional overhead)
**Memory**: Minimal (parsers are lightweight, reused)

**Optimization**: Cache parser selection results if needed

## Alternatives Considered

### Alternative 1: Hardcoded Parsing

**Approach**: Direct dictionary access with single key

```python
columns = data.get("columns", [])
name = col.get("column")
```

**Rejected Because**:
- Fragile (breaks with schema changes)
- No fallback logic
- Duplicated parsing logic
- Cannot extend for custom types

### Alternative 2: Try/Except Blocks

**Approach**: Wrap parsing in try/except, return empty dict on failure

```python
try:
    columns = data["columns"]
except KeyError:
    columns = []
```

**Rejected Because**:
- Fails silently (loses data)
- No structured fallback
- Still hardcoded keys
- Difficult to debug

### Alternative 3: JSON Schema Validation

**Approach**: Define JSON schemas for each aspect type, validate before parsing

**Rejected Because**:
- Requires maintaining schema definitions
- Schemas may not be available for custom types
- Validation adds complexity
- Doesn't solve parsing variations

### Alternative 4: Dynamic Field Discovery

**Approach**: Automatically discover field names by analyzing structure

**Rejected Because**:
- Cannot determine semantic meaning
- May misidentify fields
- Complex heuristics required
- Unpredictable results

## Implementation Notes

### Parser Registration Order

Parsers are tried in registration order. Most specific parsers should be registered first:

```python
parsers = [
    SchemaAspectParser(),       # Most specific
    DataQualityAspectParser(),
    LineageAspectParser(),
    GenericAspectParser(),      # Least specific (fallback)
]
```

### Adding Custom Parsers

Plugin developers can extend with custom parsers:

```python
class CustomOwnershipParser(AspectParser):
    def parse(self, aspect):
        # Custom parsing logic
        pass

    def supports_aspect_type(self, aspect_type):
        return "ownership" in aspect_type.lower()

# Register
extractor.aspect_registry.register_parser(CustomOwnershipParser())
```

### Testing Strategy

Each parser should have:
- **Unit tests** with various input formats
- **Edge case tests** (missing fields, nested data, empty values)
- **Integration tests** with real Dataplex aspects

### Error Handling

Parsers should:
- Log warnings for unexpected structures
- Return partial data rather than failing completely
- Provide diagnostic information for debugging

## References

- [Dataplex Catalog Extractor TDD](../tdd/DATAPLEX_CATALOG_EXTRACTOR_TDD.md)
- [Dataplex Critical Analysis](../tdd/DATAPLEX_CATALOG_EXTRACTOR_CRITICAL_ANALYSIS.md)
- [Strategy Pattern](https://refactoring.guru/design-patterns/strategy)
- [Registry Pattern](https://martinfowler.com/eaaCatalog/registry.html)

## Decision Log

- **2025-01-20**: Decision proposed based on critical analysis findings
- **2025-01-20**: Approved after reviewing schema variation examples
- **2025-01-20**: ADR documented, ready for implementation
- **Next**: Implement AspectParserRegistry and core parsers (SchemaAspectParser, DataQualityAspectParser, LineageAspectParser)

## Related ADRs

- **ADR-001**: Columns as Separate Graph Nodes (schema extraction depends on this)
- **ADR-003**: Canonical Identifier Format (lineage parsing uses canonical IDs)
