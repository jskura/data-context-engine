# Plugin Development Guide

## Overview

This guide provides comprehensive instructions for developing custom knowledge extraction plugins. Each plugin represents a distinct knowledge source and can extract entities and relationships independently.

---

## 1. Plugin Anatomy

### Basic Structure

Every plugin must inherit from `KnowledgeExtractorPlugin` and implement four required methods:

```python
from typing import Iterator, Dict, Any, Optional
from knowledge_extraction import (
    KnowledgeExtractorPlugin,
    ExtractedEntity,
    ExtractedRelationship
)

class MyCustomPlugin(KnowledgeExtractorPlugin):
    """
    Plugin description and documentation.
    """

    def __init__(self, config: Dict[str, Any]):
        """Initialize plugin with configuration."""
        super().__init__(config)
        # Plugin-specific initialization
        self.source_url = config.get('source_url')
        self.auth_token = config.get('auth_token')

    def validate_connection(self) -> bool:
        """Validate that plugin can connect to its source."""
        try:
            # Test connection to your data source
            response = self.test_connection()
            return response.status_code == 200
        except Exception as e:
            self.logger.error(f"Connection validation failed: {e}")
            return False

    def extract_entities(self) -> Iterator[ExtractedEntity]:
        """Extract entities from the knowledge source."""
        # Yield entities as you discover them
        for item in self.fetch_items():
            yield ExtractedEntity(
                id=self.generate_id(item),
                type=self.determine_type(item),
                source_plugin=self.plugin_name,
                properties=self.extract_properties(item),
                metadata=self.extract_metadata(item)
            )

    def extract_relationships(self) -> Iterator[ExtractedRelationship]:
        """Extract relationships between entities."""
        # Yield relationships as you discover them
        for connection in self.fetch_connections():
            yield ExtractedRelationship(
                source_id=connection['from'],
                target_id=connection['to'],
                type=connection['type'],
                properties=connection.get('properties', {}),
                confidence=self.calculate_confidence(connection)
            )

    def get_extraction_metadata(self) -> Dict[str, Any]:
        """Return metadata about the extraction process."""
        return {
            'plugin_name': self.plugin_name,
            'plugin_version': self.plugin_version,
            'extraction_timestamp': datetime.now().isoformat(),
            'source': self.source_url,
            'statistics': self.get_statistics()
        }
```

---

## 2. Entity Extraction Patterns

### 2.1 Hierarchical Extraction

For sources with natural hierarchies (databases, file systems, organizations):

```python
def extract_entities(self) -> Iterator[ExtractedEntity]:
    """Extract entities in hierarchical order."""

    # Level 1: Parent entities
    for parent in self.get_parent_entities():
        yield ExtractedEntity(
            id=f"{self.plugin_name}:parent:{parent['id']}",
            type="parent_type",
            source_plugin=self.plugin_name,
            properties={
                'name': parent['name'],
                'level': 1
            },
            metadata={'extraction_order': 1}
        )

        # Level 2: Child entities
        for child in self.get_child_entities(parent['id']):
            yield ExtractedEntity(
                id=f"{self.plugin_name}:child:{child['id']}",
                type="child_type",
                source_plugin=self.plugin_name,
                properties={
                    'name': child['name'],
                    'parent_id': parent['id'],
                    'level': 2
                },
                metadata={'extraction_order': 2}
            )
```

### 2.2 Batch Extraction

For APIs with pagination or large datasets:

```python
def extract_entities(self) -> Iterator[ExtractedEntity]:
    """Extract entities in batches."""

    page = 1
    batch_size = 100

    while True:
        batch = self.fetch_batch(page, batch_size)

        if not batch:
            break

        for item in batch:
            entity = self.transform_to_entity(item)
            if self.should_include(entity):
                yield entity

        page += 1

        # Rate limiting
        if self.config.get('rate_limit'):
            time.sleep(1)
```

### 2.3 Stream-Based Extraction

For real-time or streaming sources:

```python
def extract_entities(self) -> Iterator[ExtractedEntity]:
    """Extract entities from a stream."""

    stream = self.connect_to_stream()

    for event in stream:
        if event['type'] == 'entity_created':
            yield ExtractedEntity(
                id=f"{self.plugin_name}:{event['id']}",
                type=event['entity_type'],
                source_plugin=self.plugin_name,
                properties=event['data'],
                metadata={
                    'event_timestamp': event['timestamp'],
                    'event_type': event['type']
                }
            )

        # Handle other event types
        elif event['type'] == 'entity_updated':
            # Store for later processing or emit update
            pass
```

---

## 3. Relationship Discovery Patterns

### 3.1 Explicit Relationships

For sources that directly define relationships:

```python
def extract_relationships(self) -> Iterator[ExtractedRelationship]:
    """Extract explicitly defined relationships."""

    # Foreign keys in databases
    for fk in self.get_foreign_keys():
        yield ExtractedRelationship(
            source_id=f"{self.plugin_name}:column:{fk['source']}",
            target_id=f"{self.plugin_name}:column:{fk['target']}",
            type="REFERENCES",
            properties={
                'constraint_name': fk['name'],
                'on_delete': fk.get('on_delete', 'NO_ACTION'),
                'on_update': fk.get('on_update', 'NO_ACTION')
            },
            confidence=1.0  # Explicit relationships have high confidence
        )
```

### 3.2 Implicit Relationships

For discovering relationships from patterns:

```python
def extract_relationships(self) -> Iterator[ExtractedRelationship]:
    """Discover implicit relationships from patterns."""

    entities = list(self.get_cached_entities())

    # Name-based relationships
    for entity1 in entities:
        for entity2 in entities:
            if entity1['id'] != entity2['id']:
                similarity = self.calculate_name_similarity(
                    entity1['name'],
                    entity2['name']
                )

                if similarity > 0.8:
                    yield ExtractedRelationship(
                        source_id=entity1['id'],
                        target_id=entity2['id'],
                        type="SIMILAR_NAME",
                        properties={'similarity_score': similarity},
                        confidence=similarity
                    )
```

### 3.3 Computed Relationships

For relationships that require analysis:

```python
def extract_relationships(self) -> Iterator[ExtractedRelationship]:
    """Compute relationships through analysis."""

    # Analyze data lineage
    for transformation in self.get_transformations():
        inputs = self.parse_inputs(transformation['query'])
        output = transformation['target_table']

        for input_table in inputs:
            yield ExtractedRelationship(
                source_id=f"{self.plugin_name}:table:{input_table}",
                target_id=f"{self.plugin_name}:table:{output}",
                type="DERIVES_FROM",
                properties={
                    'transformation_type': self.classify_transformation(transformation),
                    'query_complexity': self.calculate_complexity(transformation['query'])
                },
                confidence=self.validate_lineage(input_table, output)
            )
```

---

## 4. Configuration Management

### 4.1 Configuration Schema

Define a schema for your plugin configuration:

```python
from pydantic import BaseModel, validator
from typing import Optional, List

class MyPluginConfig(BaseModel):
    """Configuration schema for MyPlugin."""

    # Required fields
    source_url: str
    api_key: str

    # Optional fields with defaults
    batch_size: int = 100
    timeout: int = 30
    retry_count: int = 3
    include_patterns: Optional[List[str]] = None
    exclude_patterns: Optional[List[str]] = None

    @validator('source_url')
    def validate_url(cls, v):
        if not v.startswith(('http://', 'https://')):
            raise ValueError('source_url must be a valid HTTP(S) URL')
        return v

    @validator('batch_size')
    def validate_batch_size(cls, v):
        if v < 1 or v > 1000:
            raise ValueError('batch_size must be between 1 and 1000')
        return v

class MyPlugin(KnowledgeExtractorPlugin):
    def __init__(self, config: Dict[str, Any]):
        super().__init__(config)
        # Validate configuration
        self.config = MyPluginConfig(**config)
```

### 4.2 Environment Variables

Support environment variables for sensitive data:

```python
import os
from typing import Dict, Any

def resolve_config(config: Dict[str, Any]) -> Dict[str, Any]:
    """Resolve environment variables in configuration."""
    resolved = {}

    for key, value in config.items():
        if isinstance(value, str) and value.startswith('${') and value.endswith('}'):
            # Extract environment variable name
            env_var = value[2:-1]
            resolved[key] = os.environ.get(env_var, '')
        else:
            resolved[key] = value

    return resolved

class MyPlugin(KnowledgeExtractorPlugin):
    def __init__(self, config: Dict[str, Any]):
        super().__init__(config)
        # Resolve environment variables
        self.config = resolve_config(config)
```

### 4.3 Configuration Validation

Implement thorough validation:

```python
def validate_connection(self) -> bool:
    """Comprehensive connection validation."""
    validations = []

    # Check required configuration
    validations.append(self.validate_required_config())

    # Test network connectivity
    validations.append(self.test_network_connectivity())

    # Validate authentication
    validations.append(self.validate_authentication())

    # Check permissions
    validations.append(self.check_permissions())

    # All validations must pass
    return all(validations)

def validate_required_config(self) -> bool:
    """Ensure all required configuration is present."""
    required_fields = ['source_url', 'api_key']

    for field in required_fields:
        if not self.config.get(field):
            self.logger.error(f"Missing required configuration: {field}")
            return False

    return True
```

---

## 5. Error Handling and Resilience

### 5.1 Retry Logic

Implement exponential backoff for transient failures:

```python
from functools import wraps
import time

def retry_with_backoff(max_retries=3, base_delay=1, max_delay=60):
    """Decorator for retry with exponential backoff."""
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            retries = 0
            delay = base_delay

            while retries < max_retries:
                try:
                    return func(*args, **kwargs)
                except Exception as e:
                    retries += 1
                    if retries >= max_retries:
                        raise

                    self.logger.warning(
                        f"Attempt {retries} failed: {e}. "
                        f"Retrying in {delay} seconds..."
                    )
                    time.sleep(delay)
                    delay = min(delay * 2, max_delay)

            return None
        return wrapper
    return decorator

class MyPlugin(KnowledgeExtractorPlugin):
    @retry_with_backoff(max_retries=3)
    def fetch_data(self, endpoint):
        """Fetch data with retry logic."""
        response = requests.get(endpoint)
        response.raise_for_status()
        return response.json()
```

### 5.2 Partial Success Handling

Continue extraction even if some parts fail:

```python
def extract_entities(self) -> Iterator[ExtractedEntity]:
    """Extract entities with partial failure handling."""

    sources = self.get_sources()
    failed_sources = []

    for source in sources:
        try:
            # Try to extract from each source
            for entity in self.extract_from_source(source):
                yield entity
        except Exception as e:
            # Log failure but continue with other sources
            self.logger.error(f"Failed to extract from {source}: {e}")
            failed_sources.append(source)
            continue

    # Report partial success
    if failed_sources:
        self.logger.warning(
            f"Extraction completed with {len(failed_sources)} failures: "
            f"{failed_sources}"
        )
```

### 5.3 State Management

Save progress for resumable extraction:

```python
import pickle
from pathlib import Path

class StatefulPlugin(KnowledgeExtractorPlugin):
    """Plugin with state management for resumable extraction."""

    def __init__(self, config: Dict[str, Any]):
        super().__init__(config)
        self.state_file = Path(f"/tmp/{self.plugin_name}_state.pkl")
        self.state = self.load_state()

    def save_state(self):
        """Save current extraction state."""
        with open(self.state_file, 'wb') as f:
            pickle.dump(self.state, f)

    def load_state(self) -> Dict[str, Any]:
        """Load previous extraction state."""
        if self.state_file.exists():
            with open(self.state_file, 'rb') as f:
                return pickle.load(f)
        return {'last_processed': None, 'processed_count': 0}

    def extract_entities(self) -> Iterator[ExtractedEntity]:
        """Resumable entity extraction."""

        # Resume from last position
        start_from = self.state.get('last_processed', 0)

        for index, item in enumerate(self.fetch_items(start_from)):
            entity = self.transform_to_entity(item)
            yield entity

            # Update state periodically
            if index % 100 == 0:
                self.state['last_processed'] = item['id']
                self.state['processed_count'] += 100
                self.save_state()
```

---

## 6. Testing Your Plugin

### 6.1 Unit Tests

Create comprehensive unit tests:

```python
import pytest
from unittest.mock import Mock, patch
from my_plugin import MyPlugin

class TestMyPlugin:
    """Unit tests for MyPlugin."""

    @pytest.fixture
    def plugin(self):
        """Create plugin instance with test configuration."""
        config = {
            'source_url': 'http://test.example.com',
            'api_key': 'test_key'
        }
        return MyPlugin(config)

    def test_validate_connection_success(self, plugin):
        """Test successful connection validation."""
        with patch.object(plugin, 'test_connection') as mock_test:
            mock_test.return_value = Mock(status_code=200)
            assert plugin.validate_connection() is True

    def test_validate_connection_failure(self, plugin):
        """Test failed connection validation."""
        with patch.object(plugin, 'test_connection') as mock_test:
            mock_test.side_effect = Exception("Connection failed")
            assert plugin.validate_connection() is False

    def test_extract_entities(self, plugin):
        """Test entity extraction."""
        with patch.object(plugin, 'fetch_items') as mock_fetch:
            mock_fetch.return_value = [
                {'id': '1', 'name': 'Entity1'},
                {'id': '2', 'name': 'Entity2'}
            ]

            entities = list(plugin.extract_entities())
            assert len(entities) == 2
            assert entities[0].id == 'myplugin:1'
            assert entities[0].properties['name'] == 'Entity1'

    def test_extract_relationships(self, plugin):
        """Test relationship extraction."""
        with patch.object(plugin, 'fetch_connections') as mock_fetch:
            mock_fetch.return_value = [
                {'from': 'entity1', 'to': 'entity2', 'type': 'RELATES_TO'}
            ]

            relationships = list(plugin.extract_relationships())
            assert len(relationships) == 1
            assert relationships[0].type == 'RELATES_TO'
```

### 6.2 Integration Tests

Test with real connections:

```python
import pytest
from my_plugin import MyPlugin

@pytest.mark.integration
class TestMyPluginIntegration:
    """Integration tests for MyPlugin."""

    @pytest.fixture
    def plugin(self):
        """Create plugin with real configuration."""
        config = {
            'source_url': os.environ.get('TEST_SOURCE_URL'),
            'api_key': os.environ.get('TEST_API_KEY')
        }
        return MyPlugin(config)

    @pytest.mark.skipif(
        not os.environ.get('TEST_SOURCE_URL'),
        reason="Test source URL not configured"
    )
    def test_real_extraction(self, plugin):
        """Test extraction against real source."""
        assert plugin.validate_connection()

        # Extract some entities
        entities = []
        for entity in plugin.extract_entities():
            entities.append(entity)
            if len(entities) >= 10:
                break

        assert len(entities) > 0
        # Validate entity structure
        for entity in entities:
            assert entity.id
            assert entity.type
            assert entity.properties
```

### 6.3 Performance Tests

Monitor extraction performance:

```python
import time
import pytest
from my_plugin import MyPlugin

class TestMyPluginPerformance:
    """Performance tests for MyPlugin."""

    @pytest.mark.performance
    def test_extraction_speed(self, plugin):
        """Test extraction performance."""
        start_time = time.time()
        entity_count = 0

        for entity in plugin.extract_entities():
            entity_count += 1
            if entity_count >= 1000:
                break

        elapsed = time.time() - start_time
        entities_per_second = entity_count / elapsed

        assert entities_per_second > 10, \
            f"Extraction too slow: {entities_per_second:.2f} entities/second"

    @pytest.mark.performance
    def test_memory_usage(self, plugin):
        """Test memory consumption during extraction."""
        import psutil
        import os

        process = psutil.Process(os.getpid())
        initial_memory = process.memory_info().rss / 1024 / 1024  # MB

        # Extract entities
        entities = []
        for entity in plugin.extract_entities():
            entities.append(entity)
            if len(entities) >= 10000:
                break

        final_memory = process.memory_info().rss / 1024 / 1024  # MB
        memory_increase = final_memory - initial_memory

        assert memory_increase < 100, \
            f"Excessive memory usage: {memory_increase:.2f} MB"
```

---

## 7. Advanced Features

### 7.1 Incremental Extraction

Support extracting only changes:

```python
class IncrementalPlugin(KnowledgeExtractorPlugin):
    """Plugin with incremental extraction support."""

    def supports_incremental(self) -> bool:
        """This plugin supports incremental extraction."""
        return True

    def extract_incremental(self, since: Optional[str] = None) -> Iterator[ExtractedEntity]:
        """Extract only entities changed since last run."""

        # Parse the 'since' timestamp
        if since:
            last_run = datetime.fromisoformat(since)
        else:
            # Default to 24 hours ago
            last_run = datetime.now() - timedelta(days=1)

        # Query only changed items
        for item in self.fetch_changes_since(last_run):
            if item['change_type'] == 'created':
                yield self.create_entity(item)
            elif item['change_type'] == 'updated':
                yield self.update_entity(item)
            elif item['change_type'] == 'deleted':
                yield self.delete_entity(item)

    def fetch_changes_since(self, timestamp: datetime):
        """Fetch changes since timestamp."""
        params = {'since': timestamp.isoformat()}
        response = requests.get(f"{self.source_url}/changes", params=params)
        return response.json()
```

### 7.2 Parallel Processing

Extract from multiple sources in parallel:

```python
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import List

class ParallelPlugin(KnowledgeExtractorPlugin):
    """Plugin with parallel extraction capabilities."""

    def extract_entities(self) -> Iterator[ExtractedEntity]:
        """Extract entities in parallel."""

        sources = self.get_sources()
        max_workers = self.config.get('max_workers', 4)

        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            # Submit extraction tasks
            futures = {
                executor.submit(self.extract_from_source, source): source
                for source in sources
            }

            # Yield results as they complete
            for future in as_completed(futures):
                source = futures[future]
                try:
                    entities = future.result()
                    for entity in entities:
                        yield entity
                except Exception as e:
                    self.logger.error(f"Failed to extract from {source}: {e}")
```

### 7.3 Custom Entity Types

Define domain-specific entity types:

```python
from enum import Enum
from dataclasses import dataclass

class DataQualityLevel(Enum):
    """Data quality levels."""
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    UNKNOWN = "unknown"

@dataclass
class DataAssetEntity(ExtractedEntity):
    """Specialized entity for data assets."""
    quality_level: DataQualityLevel
    last_validated: datetime
    owner: str
    sla: Optional[str] = None

class DataQualityPlugin(KnowledgeExtractorPlugin):
    """Plugin that extracts data quality information."""

    def extract_entities(self) -> Iterator[ExtractedEntity]:
        """Extract data assets with quality information."""

        for asset in self.fetch_data_assets():
            yield DataAssetEntity(
                id=f"asset:{asset['id']}",
                type="data_asset",
                source_plugin=self.plugin_name,
                properties={
                    'name': asset['name'],
                    'description': asset.get('description'),
                    'schema': asset.get('schema')
                },
                metadata={'tags': asset.get('tags', [])},
                quality_level=self.assess_quality(asset),
                last_validated=datetime.fromisoformat(asset['last_validated']),
                owner=asset['owner'],
                sla=asset.get('sla')
            )
```

---

## 8. Plugin Packaging and Distribution

### 8.1 Package Structure

```
my-plugin/
├── setup.py
├── README.md
├── requirements.txt
├── my_plugin/
│   ├── __init__.py
│   ├── plugin.py
│   ├── config.py
│   └── utils.py
├── tests/
│   ├── __init__.py
│   ├── test_plugin.py
│   └── fixtures/
└── examples/
    ├── config.yaml
    └── usage.py
```

### 8.2 Setup.py

```python
from setuptools import setup, find_packages

setup(
    name='my-knowledge-plugin',
    version='1.0.0',
    description='Knowledge extraction plugin for My Source',
    author='Your Name',
    author_email='you@example.com',
    packages=find_packages(),
    install_requires=[
        'knowledge-extraction-core>=1.0.0',
        'requests>=2.25.0',
        'pydantic>=1.8.0',
    ],
    extras_require={
        'dev': ['pytest>=6.0', 'pytest-cov', 'black', 'flake8'],
    },
    entry_points={
        'knowledge.plugins': [
            'my_plugin = my_plugin.plugin:MyPlugin',
        ],
    },
    classifiers=[
        'Development Status :: 4 - Beta',
        'Intended Audience :: Developers',
        'Programming Language :: Python :: 3.8',
    ],
)
```

### 8.3 Publishing

```bash
# Build distribution
python setup.py sdist bdist_wheel

# Upload to PyPI
pip install twine
twine upload dist/*

# Or install directly from Git
pip install git+https://github.com/yourorg/my-plugin.git
```

---

## 9. Best Practices

### Do's

1. **Use generators**: Always use `yield` instead of returning lists
2. **Validate early**: Check configuration in `__init__`
3. **Handle errors gracefully**: Continue extraction when possible
4. **Log appropriately**: Use proper log levels
5. **Document thoroughly**: Include docstrings and examples
6. **Test comprehensively**: Unit, integration, and performance tests
7. **Version your plugin**: Use semantic versioning
8. **Cache when appropriate**: Avoid redundant API calls

### Don'ts

1. **Don't block**: Use async/threading for I/O operations
2. **Don't store state globally**: Use instance variables
3. **Don't hardcode values**: Use configuration
4. **Don't ignore errors**: At least log them
5. **Don't extract everything**: Use filters and limits
6. **Don't modify source data**: Plugins should be read-only
7. **Don't assume availability**: Always validate connections
8. **Don't forget cleanup**: Close connections properly

---

## 10. Troubleshooting

### Common Issues and Solutions

| Issue | Cause | Solution |
|-------|-------|----------|
| Plugin not discovered | Incorrect naming or location | Ensure file ends with `_plugin.py` and is in plugin directory |
| Connection validation fails | Invalid credentials or network issues | Check configuration and network connectivity |
| Extraction hangs | Blocking I/O without timeout | Add timeouts to all external calls |
| Memory grows unbounded | Storing all entities in memory | Use generators and yield immediately |
| Duplicate entities | Multiple sources with same data | Implement deduplication in entity ID generation |
| Slow extraction | Sequential processing | Implement parallel extraction or batching |
| Partial extraction failure | Source temporarily unavailable | Implement retry logic and state management |

---

## Conclusion

Successful plugin development requires:
1. Clean separation of concerns
2. Robust error handling
3. Comprehensive testing
4. Clear documentation
5. Performance consciousness

Follow this guide to create maintainable, reliable plugins that integrate seamlessly with the knowledge extraction platform.