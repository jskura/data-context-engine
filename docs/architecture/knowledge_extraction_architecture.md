# Knowledge Extraction & Graph Architecture

## Executive Summary

This document defines a modular, plugin-based architecture for knowledge extraction, graph building, and exploration. The system prioritizes extensibility, allowing new knowledge sources to be added without modifying core components.

**Core Philosophy:** Build a knowledge nervous system that can connect to any data source, extract meaningful relationships, and make them explorable through a unified graph interface.

---

## 1. Architecture Overview

### High-Level Design

```
┌─────────────────────────────────────────────────────────┐
│                   Knowledge Sources                      │
│  ┌──────┐ ┌──────┐ ┌──────┐ ┌──────┐ ┌──────┐        │
│  │ SQL  │ │ dbt  │ │ Git  │ │ APIs │ │ Docs │  ...   │
│  └──┬───┘ └──┬───┘ └──┬───┘ └──┬───┘ └──┬───┘        │
└─────┼────────┼────────┼────────┼────────┼─────────────┘
      │        │        │        │        │
      ▼        ▼        ▼        ▼        ▼
┌─────────────────────────────────────────────────────────┐
│              Extraction Plugin Layer                     │
│  ┌────────────────┐  ┌────────────────┐                │
│  │ SQL Extractor  │  │ dbt Extractor  │  ...           │
│  │    Plugin      │  │    Plugin      │                │
│  └────────┬───────┘  └────────┬───────┘                │
│           │                    │                         │
│      ▼────┴────────────────────┴────▼                   │
│    ┌──────────────────────────────────┐                │
│    │   Plugin Manager & Orchestrator   │                │
│    └──────────────────┬───────────────┘                │
└───────────────────────┼─────────────────────────────────┘
                        │
                        ▼
┌─────────────────────────────────────────────────────────┐
│              Knowledge Processing Core                   │
│  ┌─────────────────────────────────────────────┐       │
│  │          Entity Resolution Engine           │       │
│  └─────────────────────────────────────────────┘       │
│  ┌─────────────────────────────────────────────┐       │
│  │        Relationship Discovery Engine        │       │
│  └─────────────────────────────────────────────┘       │
│  ┌─────────────────────────────────────────────┐       │
│  │         Knowledge Enrichment Engine         │       │
│  └─────────────────────────────────────────────┘       │
└───────────────────────┬─────────────────────────────────┘
                        │
                        ▼
┌─────────────────────────────────────────────────────────┐
│                   Graph Storage Layer                    │
│  ┌─────────────────────────────────────────────┐       │
│  │            Graph Database Adapter           │       │
│  │         (Neo4j/ArangoDB/PostgreSQL)         │       │
│  └─────────────────────────────────────────────┘       │
└───────────────────────┬─────────────────────────────────┘
                        │
                        ▼
┌─────────────────────────────────────────────────────────┐
│                 Graph Exploration API                    │
│  ┌──────────┐ ┌───────────┐ ┌────────────────┐        │
│  │  Query   │ │ Traversal │ │ Visualization  │        │
│  │   API    │ │    API    │ │      API       │        │
│  └──────────┘ └───────────┘ └────────────────┘        │
└─────────────────────────────────────────────────────────┘
```

### Core Principles

1. **Plugin-First**: Every knowledge source is a plugin
2. **Schema-Agnostic**: Plugins define their own extraction schemas
3. **Incremental Processing**: Support both batch and streaming updates
4. **Pluggable Storage**: Abstract graph database implementation
5. **Unified Graph Model**: All knowledge becomes nodes and edges

---

## 2. Plugin Architecture

### Plugin Interface

```python
from abc import ABC, abstractmethod
from typing import Iterator, Dict, Any, Optional
from dataclasses import dataclass

@dataclass
class ExtractedEntity:
    """Represents an entity extracted from a source."""
    id: str
    type: str
    source_plugin: str
    properties: Dict[str, Any]
    metadata: Dict[str, Any]

@dataclass
class ExtractedRelationship:
    """Represents a relationship between entities."""
    source_id: str
    target_id: str
    type: str
    properties: Dict[str, Any]
    confidence: float = 1.0

class KnowledgeExtractorPlugin(ABC):
    """Base class for all knowledge extraction plugins."""

    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.plugin_name = self.__class__.__name__
        self.plugin_version = "1.0.0"

    @abstractmethod
    def validate_connection(self) -> bool:
        """Validate that the plugin can connect to its source."""
        pass

    @abstractmethod
    def extract_entities(self) -> Iterator[ExtractedEntity]:
        """Extract entities from the knowledge source."""
        pass

    @abstractmethod
    def extract_relationships(self) -> Iterator[ExtractedRelationship]:
        """Extract relationships between entities."""
        pass

    @abstractmethod
    def get_extraction_metadata(self) -> Dict[str, Any]:
        """Return metadata about the extraction process."""
        pass

    def supports_incremental(self) -> bool:
        """Whether this plugin supports incremental extraction."""
        return False

    def extract_incremental(self, since: Optional[str] = None) -> Iterator[ExtractedEntity]:
        """Extract only changes since last run."""
        raise NotImplementedError("This plugin doesn't support incremental extraction")
```

### Example Plugin: SQL Database Extractor

```python
class SQLDatabaseExtractor(KnowledgeExtractorPlugin):
    """Extract knowledge from SQL databases."""

    def __init__(self, config: Dict[str, Any]):
        super().__init__(config)
        self.connection_string = config['connection_string']
        self.schema_filter = config.get('schema_filter', None)

    def validate_connection(self) -> bool:
        try:
            conn = create_connection(self.connection_string)
            conn.execute("SELECT 1")
            return True
        except Exception as e:
            logger.error(f"Connection validation failed: {e}")
            return False

    def extract_entities(self) -> Iterator[ExtractedEntity]:
        """Extract tables, views, and columns as entities."""

        # Extract schemas
        for schema in self.get_schemas():
            yield ExtractedEntity(
                id=f"schema:{schema['name']}",
                type="schema",
                source_plugin=self.plugin_name,
                properties={
                    'name': schema['name'],
                    'owner': schema.get('owner'),
                },
                metadata={
                    'extraction_timestamp': datetime.now(),
                    'source_system': self.connection_string.split('@')[1]
                }
            )

        # Extract tables
        for table in self.get_tables():
            yield ExtractedEntity(
                id=f"table:{table['schema']}.{table['name']}",
                type="table",
                source_plugin=self.plugin_name,
                properties={
                    'name': table['name'],
                    'schema': table['schema'],
                    'row_count': table.get('row_count'),
                    'size_bytes': table.get('size_bytes'),
                },
                metadata={
                    'extraction_timestamp': datetime.now(),
                    'last_modified': table.get('last_modified')
                }
            )

        # Extract columns
        for column in self.get_columns():
            yield ExtractedEntity(
                id=f"column:{column['table_id']}.{column['name']}",
                type="column",
                source_plugin=self.plugin_name,
                properties={
                    'name': column['name'],
                    'data_type': column['data_type'],
                    'nullable': column['nullable'],
                    'is_primary_key': column.get('is_primary_key', False),
                },
                metadata={
                    'extraction_timestamp': datetime.now()
                }
            )

    def extract_relationships(self) -> Iterator[ExtractedRelationship]:
        """Extract relationships like foreign keys and table-column relationships."""

        # Schema contains tables
        for table in self.get_tables():
            yield ExtractedRelationship(
                source_id=f"schema:{table['schema']}",
                target_id=f"table:{table['schema']}.{table['name']}",
                type="CONTAINS",
                properties={},
                confidence=1.0
            )

        # Table contains columns
        for column in self.get_columns():
            yield ExtractedRelationship(
                source_id=f"table:{column['table_id']}",
                target_id=f"column:{column['table_id']}.{column['name']}",
                type="HAS_COLUMN",
                properties={'ordinal_position': column['ordinal_position']},
                confidence=1.0
            )

        # Foreign key relationships
        for fk in self.get_foreign_keys():
            yield ExtractedRelationship(
                source_id=f"column:{fk['source_column']}",
                target_id=f"column:{fk['target_column']}",
                type="REFERENCES",
                properties={'constraint_name': fk['constraint_name']},
                confidence=1.0
            )
```

---

## 3. Plugin Manager

### Plugin Discovery and Loading

```python
class PluginManager:
    """Manages plugin lifecycle and orchestration."""

    def __init__(self, plugin_dir: str = "./plugins"):
        self.plugin_dir = plugin_dir
        self.loaded_plugins: Dict[str, KnowledgeExtractorPlugin] = {}
        self.plugin_configs: Dict[str, Dict] = {}

    def discover_plugins(self):
        """Discover all available plugins."""
        plugin_files = Path(self.plugin_dir).glob("*_plugin.py")

        for plugin_file in plugin_files:
            module_name = plugin_file.stem
            spec = importlib.util.spec_from_file_location(module_name, plugin_file)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)

            # Find all classes that inherit from KnowledgeExtractorPlugin
            for name, obj in inspect.getmembers(module):
                if inspect.isclass(obj) and issubclass(obj, KnowledgeExtractorPlugin):
                    if obj != KnowledgeExtractorPlugin:
                        self.register_plugin(name, obj)

    def register_plugin(self, name: str, plugin_class: type):
        """Register a plugin class."""
        self.plugin_configs[name] = {
            'class': plugin_class,
            'enabled': False,
            'config': {}
        }

    def load_plugin(self, name: str, config: Dict[str, Any]):
        """Load and initialize a plugin."""
        if name not in self.plugin_configs:
            raise ValueError(f"Plugin {name} not registered")

        plugin_class = self.plugin_configs[name]['class']
        plugin_instance = plugin_class(config)

        if plugin_instance.validate_connection():
            self.loaded_plugins[name] = plugin_instance
            self.plugin_configs[name]['enabled'] = True
            self.plugin_configs[name]['config'] = config
            logger.info(f"Plugin {name} loaded successfully")
        else:
            raise ConnectionError(f"Plugin {name} failed validation")

    def run_extraction(self, plugin_names: Optional[List[str]] = None):
        """Run extraction for specified plugins or all if none specified."""
        plugins_to_run = plugin_names or list(self.loaded_plugins.keys())

        extraction_results = {}
        for plugin_name in plugins_to_run:
            if plugin_name not in self.loaded_plugins:
                logger.warning(f"Plugin {plugin_name} not loaded, skipping")
                continue

            plugin = self.loaded_plugins[plugin_name]
            extraction_results[plugin_name] = self._run_single_extraction(plugin)

        return extraction_results

    def _run_single_extraction(self, plugin: KnowledgeExtractorPlugin):
        """Run extraction for a single plugin."""
        result = {
            'entities': [],
            'relationships': [],
            'metadata': {},
            'errors': []
        }

        try:
            # Extract entities
            for entity in plugin.extract_entities():
                result['entities'].append(entity)

            # Extract relationships
            for relationship in plugin.extract_relationships():
                result['relationships'].append(relationship)

            # Get metadata
            result['metadata'] = plugin.get_extraction_metadata()

        except Exception as e:
            logger.error(f"Extraction failed for {plugin.plugin_name}: {e}")
            result['errors'].append(str(e))

        return result
```

### Plugin Configuration

```yaml
# plugins.yaml - Plugin configuration file

plugins:
  - name: SQLDatabaseExtractor
    enabled: true
    config:
      connection_string: "postgresql://user:pass@localhost/db"
      schema_filter: ["public", "analytics"]
      incremental: false

  - name: DBTExtractor
    enabled: true
    config:
      project_path: "/path/to/dbt/project"
      manifest_path: "/path/to/manifest.json"
      parse_sql: true

  - name: GitExtractor
    enabled: true
    config:
      repo_url: "https://github.com/org/repo"
      branch: "main"
      file_patterns: ["*.sql", "*.py"]

  - name: ConfluenceExtractor
    enabled: false
    config:
      base_url: "https://company.atlassian.net/wiki"
      space_key: "DATA"
      api_token: "${CONFLUENCE_TOKEN}"

  - name: S3DocumentExtractor
    enabled: true
    config:
      bucket: "data-documentation"
      prefix: "metadata/"
      file_types: [".md", ".json", ".yaml"]
```

---

## 4. Knowledge Processing Core

### Entity Resolution

```python
class EntityResolutionEngine:
    """Resolve and merge entities from different sources."""

    def __init__(self):
        self.resolution_rules = []
        self.entity_index = {}

    def add_resolution_rule(self, rule: ResolutionRule):
        """Add a rule for entity resolution."""
        self.resolution_rules.append(rule)

    def resolve_entities(self, entities: List[ExtractedEntity]) -> List[ResolvedEntity]:
        """Resolve entities across different sources."""
        resolved = []

        for entity in entities:
            # Check if entity already exists
            existing = self.find_existing_entity(entity)

            if existing:
                # Merge properties
                merged = self.merge_entities(existing, entity)
                resolved.append(merged)
            else:
                # Create new resolved entity
                resolved_entity = ResolvedEntity(
                    global_id=self.generate_global_id(entity),
                    source_ids={entity.source_plugin: entity.id},
                    type=entity.type,
                    properties=entity.properties,
                    metadata={
                        'sources': [entity.source_plugin],
                        'first_seen': datetime.now(),
                        'last_updated': datetime.now()
                    }
                )
                resolved.append(resolved_entity)
                self.entity_index[resolved_entity.global_id] = resolved_entity

        return resolved

    def find_existing_entity(self, entity: ExtractedEntity) -> Optional[ResolvedEntity]:
        """Find if this entity already exists in our index."""
        # Apply resolution rules
        for rule in self.resolution_rules:
            if rule.applies_to(entity):
                match = rule.find_match(entity, self.entity_index)
                if match:
                    return match

        return None

    def merge_entities(self, existing: ResolvedEntity, new: ExtractedEntity) -> ResolvedEntity:
        """Merge a new entity with an existing one."""
        # Add source reference
        existing.source_ids[new.source_plugin] = new.id

        # Merge properties (with conflict resolution)
        for key, value in new.properties.items():
            if key not in existing.properties:
                existing.properties[key] = value
            elif key in existing.properties and value != existing.properties[key]:
                # Conflict - store both values
                if not isinstance(existing.properties[key], list):
                    existing.properties[key] = [existing.properties[key]]
                if value not in existing.properties[key]:
                    existing.properties[key].append(value)

        # Update metadata
        existing.metadata['sources'].append(new.source_plugin)
        existing.metadata['last_updated'] = datetime.now()

        return existing
```

### Relationship Discovery

```python
class RelationshipDiscoveryEngine:
    """Discover implicit relationships between entities."""

    def __init__(self):
        self.discovery_strategies = []

    def add_strategy(self, strategy: DiscoveryStrategy):
        """Add a relationship discovery strategy."""
        self.discovery_strategies.append(strategy)

    def discover_relationships(self, entities: List[ResolvedEntity]) -> List[DiscoveredRelationship]:
        """Discover implicit relationships."""
        discovered = []

        for strategy in self.discovery_strategies:
            relationships = strategy.discover(entities)
            discovered.extend(relationships)

        # Deduplicate and score relationships
        return self.deduplicate_and_score(discovered)

    def deduplicate_and_score(self, relationships: List[DiscoveredRelationship]):
        """Remove duplicates and calculate confidence scores."""
        unique = {}

        for rel in relationships:
            key = (rel.source_id, rel.target_id, rel.type)
            if key not in unique:
                unique[key] = rel
            else:
                # Merge confidence scores
                existing = unique[key]
                existing.confidence = max(existing.confidence, rel.confidence)
                existing.evidence.extend(rel.evidence)

        return list(unique.values())
```

### Example Discovery Strategy

```python
class NamePatternStrategy(DiscoveryStrategy):
    """Discover relationships based on naming patterns."""

    def discover(self, entities: List[ResolvedEntity]) -> List[DiscoveredRelationship]:
        relationships = []

        # Group entities by type
        tables = [e for e in entities if e.type == 'table']
        columns = [e for e in entities if e.type == 'column']

        # Find fact/dimension relationships
        for table in tables:
            table_name = table.properties.get('name', '').lower()

            if 'fact_' in table_name:
                # Look for related dimensions
                base_name = table_name.replace('fact_', '')

                for dim_table in tables:
                    dim_name = dim_table.properties.get('name', '').lower()
                    if f'dim_{base_name}' in dim_name or f'dimension_{base_name}' in dim_name:
                        relationships.append(DiscoveredRelationship(
                            source_id=table.global_id,
                            target_id=dim_table.global_id,
                            type='FACT_TO_DIMENSION',
                            properties={'pattern': 'name_matching'},
                            confidence=0.7,
                            evidence=[f"Name pattern match: {table_name} -> {dim_name}"]
                        ))

        return relationships
```

---

## 5. Graph Storage Abstraction

### Storage Adapter Interface

```python
class GraphStorageAdapter(ABC):
    """Abstract interface for graph storage backends."""

    @abstractmethod
    def connect(self, connection_params: Dict[str, Any]) -> bool:
        """Connect to the graph database."""
        pass

    @abstractmethod
    def create_node(self, node: GraphNode) -> str:
        """Create a node in the graph."""
        pass

    @abstractmethod
    def create_edge(self, edge: GraphEdge) -> str:
        """Create an edge in the graph."""
        pass

    @abstractmethod
    def update_node(self, node_id: str, properties: Dict[str, Any]):
        """Update node properties."""
        pass

    @abstractmethod
    def query(self, query_string: str) -> List[Dict[str, Any]]:
        """Execute a query against the graph."""
        pass

    @abstractmethod
    def traverse(self, start_node: str, pattern: TraversalPattern) -> GraphResult:
        """Traverse the graph from a starting node."""
        pass
```

### Neo4j Adapter Implementation

```python
class Neo4jAdapter(GraphStorageAdapter):
    """Neo4j implementation of graph storage."""

    def __init__(self):
        self.driver = None

    def connect(self, connection_params: Dict[str, Any]) -> bool:
        try:
            self.driver = neo4j.GraphDatabase.driver(
                connection_params['uri'],
                auth=(connection_params['user'], connection_params['password'])
            )
            # Test connection
            with self.driver.session() as session:
                session.run("RETURN 1")
            return True
        except Exception as e:
            logger.error(f"Neo4j connection failed: {e}")
            return False

    def create_node(self, node: GraphNode) -> str:
        with self.driver.session() as session:
            query = """
                CREATE (n:{label} {{id: $id}})
                SET n += $properties
                RETURN n.id
            """.format(label=node.label)

            result = session.run(query, id=node.id, properties=node.properties)
            return result.single()[0]

    def create_edge(self, edge: GraphEdge) -> str:
        with self.driver.session() as session:
            query = """
                MATCH (a {{id: $source_id}})
                MATCH (b {{id: $target_id}})
                CREATE (a)-[r:{type} {{id: $edge_id}}]->(b)
                SET r += $properties
                RETURN r.id
            """.format(type=edge.type)

            result = session.run(
                query,
                source_id=edge.source_id,
                target_id=edge.target_id,
                edge_id=edge.id,
                properties=edge.properties
            )
            return result.single()[0]

    def traverse(self, start_node: str, pattern: TraversalPattern) -> GraphResult:
        with self.driver.session() as session:
            query = self._build_traversal_query(start_node, pattern)
            result = session.run(query)

            nodes = []
            edges = []

            for record in result:
                path = record['path']
                nodes.extend([node for node in path.nodes])
                edges.extend([rel for rel in path.relationships])

            return GraphResult(nodes=nodes, edges=edges)
```

---

## 6. Graph Exploration API

### Query Interface

```python
from fastapi import FastAPI, HTTPException
from typing import Optional, List
import uvicorn

app = FastAPI(title="Knowledge Graph Explorer")

class GraphExplorer:
    """API for exploring the knowledge graph."""

    def __init__(self, storage_adapter: GraphStorageAdapter):
        self.storage = storage_adapter

    @app.get("/entities/{entity_id}")
    async def get_entity(self, entity_id: str):
        """Get a specific entity by ID."""
        query = f"MATCH (n {{id: '{entity_id}'}}) RETURN n"
        results = self.storage.query(query)

        if not results:
            raise HTTPException(status_code=404, detail="Entity not found")

        return results[0]

    @app.get("/entities/{entity_id}/relationships")
    async def get_relationships(
        self,
        entity_id: str,
        direction: Optional[str] = "both",
        relationship_type: Optional[str] = None,
        max_depth: int = 1
    ):
        """Get relationships for an entity."""
        pattern = TraversalPattern(
            direction=direction,
            relationship_types=[relationship_type] if relationship_type else None,
            max_depth=max_depth
        )

        result = self.storage.traverse(entity_id, pattern)
        return {
            'nodes': [self._serialize_node(n) for n in result.nodes],
            'edges': [self._serialize_edge(e) for e in result.edges]
        }

    @app.post("/search")
    async def search_entities(self, search_request: SearchRequest):
        """Search for entities matching criteria."""
        query = self._build_search_query(search_request)
        results = self.storage.query(query)

        return {
            'total': len(results),
            'entities': results[:search_request.limit]
        }

    @app.post("/explore")
    async def explore_subgraph(self, explore_request: ExploreRequest):
        """Explore a subgraph starting from given entities."""
        subgraph = GraphResult()

        for entity_id in explore_request.start_entities:
            pattern = TraversalPattern(
                direction=explore_request.direction,
                relationship_types=explore_request.relationship_types,
                max_depth=explore_request.max_depth,
                filters=explore_request.filters
            )

            result = self.storage.traverse(entity_id, pattern)
            subgraph.merge(result)

        return {
            'nodes': [self._serialize_node(n) for n in subgraph.nodes],
            'edges': [self._serialize_edge(e) for e in subgraph.edges],
            'stats': {
                'node_count': len(subgraph.nodes),
                'edge_count': len(subgraph.edges),
                'node_types': self._count_types(subgraph.nodes),
                'edge_types': self._count_types(subgraph.edges)
            }
        }

    @app.get("/statistics")
    async def get_graph_statistics(self):
        """Get overall graph statistics."""
        stats_queries = {
            'total_nodes': "MATCH (n) RETURN count(n) as count",
            'total_edges': "MATCH ()-[r]->() RETURN count(r) as count",
            'node_types': "MATCH (n) RETURN labels(n)[0] as type, count(n) as count",
            'edge_types': "MATCH ()-[r]->() RETURN type(r) as type, count(r) as count",
        }

        stats = {}
        for key, query in stats_queries.items():
            result = self.storage.query(query)
            stats[key] = result

        return stats
```

### Interactive Graph Browser

```python
class GraphBrowser:
    """Interactive browser for graph exploration."""

    def __init__(self, explorer: GraphExplorer):
        self.explorer = explorer

    def browse(self, start_entity: str):
        """Start interactive browsing session."""
        current = start_entity
        history = [current]

        while True:
            # Display current entity
            entity = self.explorer.get_entity(current)
            self.display_entity(entity)

            # Get relationships
            relationships = self.explorer.get_relationships(current)
            self.display_relationships(relationships)

            # Prompt for action
            action = input("\nAction (n=next, b=back, s=search, q=quit): ")

            if action == 'q':
                break
            elif action == 'b' and len(history) > 1:
                history.pop()
                current = history[-1]
            elif action == 'n':
                # Select next entity to explore
                target = self.select_target(relationships)
                if target:
                    current = target
                    history.append(current)
            elif action == 's':
                # Search for new entity
                query = input("Search query: ")
                results = self.explorer.search_entities(query)
                if results:
                    current = self.select_from_results(results)
                    history = [current]
```

---

## 7. Example Plugins

### dbt Model Extractor

```python
class DBTExtractor(KnowledgeExtractorPlugin):
    """Extract knowledge from dbt projects."""

    def extract_entities(self) -> Iterator[ExtractedEntity]:
        manifest = self.load_manifest()

        # Extract models
        for model_id, model in manifest['nodes'].items():
            if model['resource_type'] == 'model':
                yield ExtractedEntity(
                    id=f"dbt:model:{model['name']}",
                    type="dbt_model",
                    source_plugin=self.plugin_name,
                    properties={
                        'name': model['name'],
                        'description': model.get('description'),
                        'materialization': model['config'].get('materialized'),
                        'sql': model.get('raw_sql'),
                        'columns': model.get('columns', {}),
                    },
                    metadata={
                        'package': model['package_name'],
                        'path': model['path'],
                        'tags': model.get('tags', [])
                    }
                )

        # Extract tests
        for test_id, test in manifest['nodes'].items():
            if test['resource_type'] == 'test':
                yield ExtractedEntity(
                    id=f"dbt:test:{test['name']}",
                    type="dbt_test",
                    source_plugin=self.plugin_name,
                    properties={
                        'name': test['name'],
                        'test_type': test.get('test_metadata', {}).get('name'),
                        'severity': test['config'].get('severity', 'error'),
                    },
                    metadata=test.get('test_metadata', {})
                )

    def extract_relationships(self) -> Iterator[ExtractedRelationship]:
        manifest = self.load_manifest()

        # Extract dependencies
        for node_id, node in manifest['nodes'].items():
            for dep in node.get('depends_on', {}).get('nodes', []):
                yield ExtractedRelationship(
                    source_id=f"dbt:model:{node['name']}",
                    target_id=f"dbt:model:{manifest['nodes'][dep]['name']}",
                    type="DEPENDS_ON",
                    properties={'dependency_type': 'model'},
                    confidence=1.0
                )
```

### API Documentation Extractor

```python
class APIDocExtractor(KnowledgeExtractorPlugin):
    """Extract knowledge from OpenAPI/Swagger documentation."""

    def extract_entities(self) -> Iterator[ExtractedEntity]:
        spec = self.load_openapi_spec()

        # Extract endpoints
        for path, methods in spec['paths'].items():
            for method, details in methods.items():
                yield ExtractedEntity(
                    id=f"api:endpoint:{method}:{path}",
                    type="api_endpoint",
                    source_plugin=self.plugin_name,
                    properties={
                        'path': path,
                        'method': method.upper(),
                        'summary': details.get('summary'),
                        'description': details.get('description'),
                        'parameters': details.get('parameters', []),
                        'responses': list(details.get('responses', {}).keys()),
                    },
                    metadata={
                        'tags': details.get('tags', []),
                        'operationId': details.get('operationId')
                    }
                )

        # Extract schemas
        for schema_name, schema in spec.get('components', {}).get('schemas', {}).items():
            yield ExtractedEntity(
                id=f"api:schema:{schema_name}",
                type="api_schema",
                source_plugin=self.plugin_name,
                properties={
                    'name': schema_name,
                    'type': schema.get('type'),
                    'properties': list(schema.get('properties', {}).keys()),
                    'required': schema.get('required', []),
                },
                metadata={'description': schema.get('description')}
            )
```

---

## 8. Deployment Architecture

### Container-Based Deployment

```yaml
# docker-compose.yaml

version: '3.8'

services:
  plugin-manager:
    build: ./plugin-manager
    environment:
      - PLUGIN_DIR=/plugins
      - CONFIG_FILE=/config/plugins.yaml
    volumes:
      - ./plugins:/plugins
      - ./config:/config
    depends_on:
      - graph-db
      - message-queue

  knowledge-processor:
    build: ./processor
    environment:
      - GRAPH_DB_URL=neo4j://graph-db:7687
    depends_on:
      - graph-db
      - message-queue

  graph-api:
    build: ./api
    ports:
      - "8000:8000"
    environment:
      - GRAPH_DB_URL=neo4j://graph-db:7687
    depends_on:
      - graph-db

  graph-db:
    image: neo4j:5.0
    ports:
      - "7474:7474"
      - "7687:7687"
    environment:
      - NEO4J_AUTH=neo4j/password
    volumes:
      - graph-data:/data

  message-queue:
    image: redis:7
    ports:
      - "6379:6379"

volumes:
  graph-data:
```

### Kubernetes Deployment

```yaml
# k8s-deployment.yaml

apiVersion: apps/v1
kind: Deployment
metadata:
  name: knowledge-extraction-platform
spec:
  replicas: 1
  selector:
    matchLabels:
      app: knowledge-platform
  template:
    metadata:
      labels:
        app: knowledge-platform
    spec:
      containers:
      - name: plugin-manager
        image: knowledge-platform/plugin-manager:latest
        env:
        - name: PLUGIN_DIR
          value: /plugins
        volumeMounts:
        - name: plugins
          mountPath: /plugins
        - name: config
          mountPath: /config

      - name: knowledge-processor
        image: knowledge-platform/processor:latest
        env:
        - name: GRAPH_DB_URL
          valueFrom:
            secretKeyRef:
              name: graph-db-secret
              key: url

      - name: graph-api
        image: knowledge-platform/api:latest
        ports:
        - containerPort: 8000
        env:
        - name: GRAPH_DB_URL
          valueFrom:
            secretKeyRef:
              name: graph-db-secret
              key: url

      volumes:
      - name: plugins
        persistentVolumeClaim:
          claimName: plugins-pvc
      - name: config
        configMap:
          name: platform-config
```

---

## 9. Plugin Development Workflow

### Creating a New Plugin

1. **Create plugin file**: `my_source_plugin.py`

```python
from knowledge_extraction import KnowledgeExtractorPlugin

class MySourcePlugin(KnowledgeExtractorPlugin):
    """Extract knowledge from my custom source."""

    def validate_connection(self) -> bool:
        # Implement connection validation
        pass

    def extract_entities(self) -> Iterator[ExtractedEntity]:
        # Implement entity extraction
        pass

    def extract_relationships(self) -> Iterator[ExtractedRelationship]:
        # Implement relationship extraction
        pass
```

2. **Add configuration**: Update `plugins.yaml`

```yaml
plugins:
  - name: MySourcePlugin
    enabled: true
    config:
      source_url: "https://mysource.com"
      api_key: "${MY_SOURCE_API_KEY}"
```

3. **Test plugin**:

```bash
# Run plugin tests
python -m pytest tests/test_my_source_plugin.py

# Test extraction
python scripts/test_plugin.py MySourcePlugin
```

4. **Deploy plugin**:

```bash
# Copy to plugins directory
cp my_source_plugin.py /opt/knowledge-platform/plugins/

# Reload plugins
kubectl exec -it knowledge-platform -- python -m plugin_manager reload
```

---

## 10. Monitoring and Operations

### Health Checks

```python
class HealthMonitor:
    """Monitor platform health."""

    def check_plugin_health(self) -> Dict[str, bool]:
        """Check if all plugins are healthy."""
        health = {}
        for name, plugin in self.plugin_manager.loaded_plugins.items():
            health[name] = plugin.validate_connection()
        return health

    def check_graph_health(self) -> bool:
        """Check if graph database is accessible."""
        try:
            result = self.storage.query("MATCH (n) RETURN count(n) LIMIT 1")
            return True
        except:
            return False

    def get_extraction_metrics(self) -> Dict[str, Any]:
        """Get extraction performance metrics."""
        return {
            'total_entities': self.count_entities(),
            'total_relationships': self.count_relationships(),
            'last_extraction': self.get_last_extraction_time(),
            'extraction_rate': self.calculate_extraction_rate(),
            'error_rate': self.calculate_error_rate()
        }
```

### Operational Commands

```bash
# Check platform status
kubectl exec -it knowledge-platform -- python -m platform status

# List loaded plugins
kubectl exec -it knowledge-platform -- python -m plugin_manager list

# Run extraction for specific plugin
kubectl exec -it knowledge-platform -- python -m plugin_manager extract --plugin SQLDatabaseExtractor

# Export graph subset
kubectl exec -it knowledge-platform -- python -m graph export --start-node "table:users" --depth 2 --output users_subgraph.json

# Import graph data
kubectl exec -it knowledge-platform -- python -m graph import --file external_graph.json

# Validate graph consistency
kubectl exec -it knowledge-platform -- python -m graph validate
```

---

## Summary

This architecture provides:

1. **Modularity**: Clean plugin interface for adding new knowledge sources
2. **Flexibility**: Pluggable graph storage backends
3. **Scalability**: Can run plugins in parallel, distributed processing
4. **Exploration**: Rich API for graph traversal and search
5. **Extensibility**: Easy to add new plugin types and discovery strategies

The focus is on building a robust knowledge extraction and exploration platform that can grow with your needs while maintaining clean separation of concerns.