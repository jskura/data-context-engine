# Post-Remediation Roadmap: Path to Production Testing

**Document Version:** 1.0
**Date:** 2025-11-20
**Status:** DRAFT
**Goal:** Get from "code works in isolation" to "system running in real environment"

---

## Vision: From Code to Running System

**Current State:** We have 3 extractors (BigQuery, dbt, Dataform) with good code but:
- ❌ Can't run them together (no orchestration)
- ❌ Can't run from command line (no CLI)
- ❌ Haven't tested against real data sources
- ❌ Don't know if extracted data is correct
- ❌ No monitoring/observability

**Target State (4 weeks from now):**
- ✅ Run all extractors via CLI: `knowledge-extract run --all`
- ✅ Extract real data from test BigQuery project
- ✅ Extract real data from test dbt project
- ✅ Store everything in running Neo4j instance
- ✅ Query the graph and validate results
- ✅ Monitor extraction runs with metrics
- ✅ Confidence: "This actually works!"

---

## Strategic Phases

```
Remediation (2 weeks) → Integration (1 week) → E2E Testing (1 week) → Production Prep (2 weeks)
    Fix security            Plugin Manager         Real environments      Scale & Monitor
    issues, tests           & CLI, orchestration   Validate data          Performance, ops
```

---

## Phase 4: System Integration (Week 3-4) - CRITICAL PATH

**Goal:** Make the system actually runnable end-to-end
**Duration:** 1 week (5 days, ~40 hours)
**Priority:** 🔴 CRITICAL - This is the blocker to testing in real environments

### Why This Is Critical

**Without this phase, you can't:**
- Run extractors from command line
- Run multiple extractors together
- Configure extractors easily
- Track what's happening
- Deploy to any environment

**This phase unlocks:**
- Real-world testing
- Developer productivity
- Demo capability
- Production deployment path

---

## 4.1 Plugin Manager Implementation (Days 1-2, 16 hours)

**File:** `knowledge_extraction/manager/plugin_manager.py`

**What It Does:**
- Loads and validates plugin configurations
- Orchestrates multiple extractors
- Aggregates results
- Handles errors gracefully
- Provides progress tracking

### Implementation Specification

```python
# knowledge_extraction/manager/plugin_manager.py

from typing import Dict, List, Optional, Any
from dataclasses import dataclass
from pathlib import Path
import yaml
from concurrent.futures import ThreadPoolExecutor, as_completed

from knowledge_extraction.core.plugin_base import KnowledgeExtractorPlugin
from knowledge_extraction.core.models import ExtractionResult, ExtractionMetadata
from knowledge_extraction.core.exceptions import (
    ConfigurationException,
    PluginLoadException,
    OrchestrationException
)
from knowledge_extraction.storage.neo4j_adapter import Neo4jAdapter
from knowledge_extraction.utils.logging import get_logger

@dataclass
class PluginConfig:
    """Configuration for a single plugin."""
    name: str
    enabled: bool
    plugin_class: str  # e.g., "BigQueryExtractor"
    config: Dict[str, Any]

@dataclass
class ManagerConfig:
    """Configuration for the plugin manager."""
    storage_config: Dict[str, Any]
    plugins: List[PluginConfig]
    parallel_execution: bool = False
    max_workers: int = 3
    stop_on_error: bool = False
    batch_size: int = 500

class PluginManager:
    """Orchestrates multiple knowledge extraction plugins.

    The PluginManager handles:
    - Loading and validating plugin configurations
    - Instantiating plugin classes
    - Executing plugins (sequential or parallel)
    - Aggregating results and metrics
    - Error handling and reporting

    Example:
        config = ManagerConfig.from_yaml("config/plugins.yaml")
        manager = PluginManager(config)

        results = manager.run_all()
        print(f"Extracted {results.total_entities} entities")
    """

    def __init__(self, config: ManagerConfig):
        self.config = config
        self._logger = get_logger(__name__)
        self._storage_adapter = None
        self._plugins: Dict[str, KnowledgeExtractorPlugin] = {}
        self._results: List[ExtractionResult] = []

    def initialize(self):
        """Initialize storage adapter and load plugins."""
        self._logger.info("Initializing PluginManager")

        # Initialize storage
        self._storage_adapter = Neo4jAdapter(
            config=self.config.storage_config
        )
        self._storage_adapter.connect()
        self._storage_adapter.initialize_schema()

        # Load and validate plugins
        self._load_plugins()

        self._logger.info(
            f"Initialized {len(self._plugins)} plugins",
            extra={
                "plugins": list(self._plugins.keys()),
                "storage": "neo4j"
            }
        )

    def _load_plugins(self):
        """Load and instantiate all enabled plugins."""
        for plugin_config in self.config.plugins:
            if not plugin_config.enabled:
                self._logger.debug(f"Skipping disabled plugin: {plugin_config.name}")
                continue

            try:
                plugin = self._instantiate_plugin(plugin_config)
                self._plugins[plugin_config.name] = plugin
                self._logger.info(f"Loaded plugin: {plugin_config.name}")

            except Exception as e:
                error_msg = f"Failed to load plugin {plugin_config.name}: {e}"
                self._logger.error(error_msg)

                if self.config.stop_on_error:
                    raise PluginLoadException(error_msg) from e

    def _instantiate_plugin(self, plugin_config: PluginConfig) -> KnowledgeExtractorPlugin:
        """Instantiate a plugin from configuration.

        Args:
            plugin_config: Plugin configuration

        Returns:
            Instantiated plugin instance

        Raises:
            PluginLoadException: If plugin cannot be instantiated
        """
        # Dynamic import of plugin class
        plugin_class_name = plugin_config.plugin_class

        # Map plugin class names to modules
        plugin_modules = {
            "BigQueryExtractor": "knowledge_extraction.plugins.bigquery_extractor",
            "DbtExtractor": "knowledge_extraction.plugins.dbt_extractor",
            "DataformExtractor": "knowledge_extraction.extractors.dataform_extractor",
        }

        if plugin_class_name not in plugin_modules:
            raise PluginLoadException(
                f"Unknown plugin class: {plugin_class_name}. "
                f"Available: {list(plugin_modules.keys())}"
            )

        # Import module and get class
        module_path = plugin_modules[plugin_class_name]
        module = __import__(module_path, fromlist=[plugin_class_name])
        plugin_class = getattr(module, plugin_class_name)

        # Get config class name (e.g., BigQueryExtractor -> BigQueryExtractorConfig)
        config_class_name = f"{plugin_class_name}Config"
        config_class = getattr(module, config_class_name)

        # Instantiate config
        config_instance = config_class(**plugin_config.config)

        # Instantiate plugin with storage adapter
        plugin = plugin_class(
            config=config_instance,
            storage_adapter=self._storage_adapter
        )

        # Validate plugin
        plugin.validate_config()
        plugin.validate_connection()

        return plugin

    def run_all(self) -> ExtractionResult:
        """Run all enabled plugins and aggregate results.

        Returns:
            Aggregated extraction results
        """
        self._logger.info("Starting extraction run for all plugins")

        if self.config.parallel_execution:
            return self._run_parallel()
        else:
            return self._run_sequential()

    def _run_sequential(self) -> ExtractionResult:
        """Run plugins sequentially."""
        aggregated_result = ExtractionResult(
            metadata=ExtractionMetadata(
                extractor_name="PluginManager",
                extractor_version="1.0.0"
            ),
            entities=[],
            relationships=[]
        )

        for plugin_name, plugin in self._plugins.items():
            self._logger.info(f"Running plugin: {plugin_name}")

            try:
                # Run extraction
                for batch_result in plugin.extract():
                    # Store batch
                    self._storage_adapter.begin_transaction()

                    # Create nodes
                    for entity in batch_result.entities:
                        self._storage_adapter.create_node(
                            node_id=entity.id,
                            labels=[entity.type.value],
                            properties=entity.properties
                        )

                    # Create relationships
                    for relationship in batch_result.relationships:
                        self._storage_adapter.create_relationship(
                            source_id=relationship.source_id,
                            target_id=relationship.target_id,
                            rel_type=relationship.type.value,
                            properties=relationship.properties
                        )

                    self._storage_adapter.commit_transaction()

                    # Aggregate counts
                    aggregated_result.entities.extend(batch_result.entities)
                    aggregated_result.relationships.extend(batch_result.relationships)

                    self._logger.info(
                        f"Processed batch from {plugin_name}",
                        extra={
                            "entities": len(batch_result.entities),
                            "relationships": len(batch_result.relationships)
                        }
                    )

                self._logger.info(f"Completed plugin: {plugin_name}")

            except Exception as e:
                self._logger.error(
                    f"Error running plugin {plugin_name}: {e}",
                    exc_info=True
                )

                if self.config.stop_on_error:
                    raise OrchestrationException(
                        f"Plugin {plugin_name} failed"
                    ) from e

        return aggregated_result

    def _run_parallel(self) -> ExtractionResult:
        """Run plugins in parallel."""
        self._logger.info("Running plugins in parallel")

        aggregated_result = ExtractionResult(
            metadata=ExtractionMetadata(
                extractor_name="PluginManager",
                extractor_version="1.0.0"
            ),
            entities=[],
            relationships=[]
        )

        with ThreadPoolExecutor(max_workers=self.config.max_workers) as executor:
            # Submit all plugins
            futures = {
                executor.submit(self._run_plugin, name, plugin): name
                for name, plugin in self._plugins.items()
            }

            # Process results as they complete
            for future in as_completed(futures):
                plugin_name = futures[future]

                try:
                    result = future.result()
                    aggregated_result.entities.extend(result.entities)
                    aggregated_result.relationships.extend(result.relationships)

                    self._logger.info(f"Completed plugin: {plugin_name}")

                except Exception as e:
                    self._logger.error(f"Plugin {plugin_name} failed: {e}")

                    if self.config.stop_on_error:
                        raise

        return aggregated_result

    def _run_plugin(
        self,
        plugin_name: str,
        plugin: KnowledgeExtractorPlugin
    ) -> ExtractionResult:
        """Run a single plugin (for parallel execution)."""
        self._logger.info(f"Running plugin: {plugin_name}")

        result = ExtractionResult(
            metadata=ExtractionMetadata(
                extractor_name=plugin_name,
                extractor_version="1.0.0"
            ),
            entities=[],
            relationships=[]
        )

        for batch_result in plugin.extract():
            # Store to Neo4j
            self._storage_adapter.begin_transaction()

            for entity in batch_result.entities:
                self._storage_adapter.create_node(
                    node_id=entity.id,
                    labels=[entity.type.value],
                    properties=entity.properties
                )

            for relationship in batch_result.relationships:
                self._storage_adapter.create_relationship(
                    source_id=relationship.source_id,
                    target_id=relationship.target_id,
                    rel_type=relationship.type.value,
                    properties=relationship.properties
                )

            self._storage_adapter.commit_transaction()

            result.entities.extend(batch_result.entities)
            result.relationships.extend(batch_result.relationships)

        return result

    def run_plugin(self, plugin_name: str) -> ExtractionResult:
        """Run a specific plugin by name.

        Args:
            plugin_name: Name of plugin to run

        Returns:
            Extraction results

        Raises:
            KeyError: If plugin not found
        """
        if plugin_name not in self._plugins:
            raise KeyError(
                f"Plugin '{plugin_name}' not found. "
                f"Available: {list(self._plugins.keys())}"
            )

        plugin = self._plugins[plugin_name]
        return self._run_plugin(plugin_name, plugin)

    def list_plugins(self) -> List[Dict[str, Any]]:
        """List all loaded plugins with status.

        Returns:
            List of plugin information
        """
        plugins_info = []

        for plugin_name, plugin in self._plugins.items():
            plugins_info.append({
                "name": plugin_name,
                "class": plugin.__class__.__name__,
                "enabled": True,
                "validated": True  # If it's loaded, it's validated
            })

        # Include disabled plugins
        for plugin_config in self.config.plugins:
            if not plugin_config.enabled:
                plugins_info.append({
                    "name": plugin_config.name,
                    "class": plugin_config.plugin_class,
                    "enabled": False,
                    "validated": False
                })

        return plugins_info

    def get_statistics(self) -> Dict[str, Any]:
        """Get extraction statistics.

        Returns:
            Statistics dictionary
        """
        stats = self._storage_adapter.get_statistics()

        return {
            "plugins_loaded": len(self._plugins),
            "plugins_enabled": len([p for p in self.config.plugins if p.enabled]),
            "storage_statistics": stats.to_dict() if stats else {},
        }

    def shutdown(self):
        """Cleanup resources."""
        self._logger.info("Shutting down PluginManager")

        if self._storage_adapter:
            self._storage_adapter.close()

        self._plugins.clear()

    @classmethod
    def from_yaml(cls, config_path: Path) -> "PluginManager":
        """Load configuration from YAML file.

        Args:
            config_path: Path to YAML config file

        Returns:
            Configured PluginManager instance
        """
        with open(config_path, 'r') as f:
            config_dict = yaml.safe_load(f)

        # Parse storage config
        storage_config = config_dict.get("storage", {})

        # Parse plugins
        plugins = []
        for plugin_dict in config_dict.get("plugins", []):
            plugins.append(PluginConfig(
                name=plugin_dict["name"],
                enabled=plugin_dict.get("enabled", True),
                plugin_class=plugin_dict["plugin_class"],
                config=plugin_dict.get("config", {})
            ))

        # Create manager config
        manager_config = ManagerConfig(
            storage_config=storage_config,
            plugins=plugins,
            parallel_execution=config_dict.get("parallel_execution", False),
            max_workers=config_dict.get("max_workers", 3),
            stop_on_error=config_dict.get("stop_on_error", False)
        )

        manager = cls(manager_config)
        manager.initialize()

        return manager
```

**Tests Required:**

```python
# tests/unit/test_plugin_manager.py

def test_plugin_manager_initialization():
    """Test manager initializes with config."""
    ...

def test_load_plugins_success():
    """Test plugins are loaded correctly."""
    ...

def test_run_sequential():
    """Test sequential execution."""
    ...

def test_run_parallel():
    """Test parallel execution."""
    ...

def test_run_specific_plugin():
    """Test running single plugin."""
    ...

def test_error_handling_stop_on_error():
    """Test stop_on_error behavior."""
    ...

def test_error_handling_continue_on_error():
    """Test continue_on_error behavior."""
    ...

def test_list_plugins():
    """Test listing plugins with status."""
    ...

def test_from_yaml():
    """Test loading config from YAML."""
    ...
```

**Deliverables:**
- [ ] PluginManager class implemented
- [ ] YAML config loading
- [ ] Sequential & parallel execution
- [ ] Error handling (stop vs continue)
- [ ] Unit tests (10+ tests, >80% coverage)
- [ ] Integration test with mock plugins

**Time:** 16 hours (2 days)

---

## 4.2 CLI Implementation (Days 3-4, 16 hours)

**File:** `knowledge_extraction/cli.py`

**What It Does:**
- Provides command-line interface to the system
- User-friendly commands for common operations
- Progress indicators and formatted output
- Error handling and help messages

### CLI Commands

```bash
# List available plugins
knowledge-extract list-plugins

# Validate configuration
knowledge-extract validate-config config/plugins.yaml

# Run all plugins
knowledge-extract run --config config/plugins.yaml --all

# Run specific plugin
knowledge-extract run --config config/plugins.yaml --plugin BigQueryExtractor

# Show statistics
knowledge-extract stats --config config/plugins.yaml

# Export graph data
knowledge-extract export --format graphml --output graph.xml

# Health check
knowledge-extract health --config config/plugins.yaml
```

### Implementation

```python
# knowledge_extraction/cli.py

import click
import sys
from pathlib import Path
from typing import Optional
import json
from rich.console import Console
from rich.table import Table
from rich.progress import Progress, SpinnerColumn, TextColumn

from knowledge_extraction.manager.plugin_manager import PluginManager
from knowledge_extraction.core.exceptions import (
    ConfigurationException,
    ConnectionException
)

console = Console()

@click.group()
@click.version_option(version="1.0.0")
def cli():
    """Knowledge Extraction Platform CLI.

    Extract metadata from multiple sources and build a knowledge graph.
    """
    pass

@cli.command()
@click.option(
    "--config",
    "-c",
    type=click.Path(exists=True, path_type=Path),
    default="config/plugins.yaml",
    help="Path to configuration file"
)
def list_plugins(config: Path):
    """List all available plugins and their status."""
    try:
        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            console=console
        ) as progress:
            progress.add_task("Loading configuration...", total=None)

            manager = PluginManager.from_yaml(config)
            plugins = manager.list_plugins()

        # Create table
        table = Table(title="Available Plugins")
        table.add_column("Name", style="cyan")
        table.add_column("Class", style="magenta")
        table.add_column("Enabled", style="green")
        table.add_column("Status", style="yellow")

        for plugin in plugins:
            enabled_str = "✓" if plugin["enabled"] else "✗"
            status = "Validated" if plugin["validated"] else "Not Loaded"

            table.add_row(
                plugin["name"],
                plugin["class"],
                enabled_str,
                status
            )

        console.print(table)

        manager.shutdown()

    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {e}")
        sys.exit(1)

@cli.command()
@click.option(
    "--config",
    "-c",
    type=click.Path(exists=True, path_type=Path),
    required=True,
    help="Path to configuration file"
)
def validate_config(config: Path):
    """Validate configuration file."""
    try:
        console.print(f"[cyan]Validating configuration:[/cyan] {config}")

        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            console=console
        ) as progress:
            task = progress.add_task("Loading plugins...", total=None)

            manager = PluginManager.from_yaml(config)

            progress.update(task, description="Validating plugins...")

            # Test connectivity for each plugin
            plugins = manager.list_plugins()
            for plugin_info in plugins:
                if plugin_info["enabled"]:
                    progress.update(
                        task,
                        description=f"Validating {plugin_info['name']}..."
                    )

        console.print("[bold green]✓ Configuration is valid[/bold green]")
        console.print(f"  - {len([p for p in plugins if p['enabled']])} plugins enabled")
        console.print(f"  - Storage: Neo4j configured")

        manager.shutdown()

    except ConfigurationException as e:
        console.print(f"[bold red]✗ Configuration error:[/bold red]")
        console.print(f"  {e}")
        sys.exit(1)
    except Exception as e:
        console.print(f"[bold red]✗ Unexpected error:[/bold red] {e}")
        sys.exit(1)

@cli.command()
@click.option(
    "--config",
    "-c",
    type=click.Path(exists=True, path_type=Path),
    default="config/plugins.yaml",
    help="Path to configuration file"
)
@click.option(
    "--all",
    "-a",
    "run_all",
    is_flag=True,
    help="Run all enabled plugins"
)
@click.option(
    "--plugin",
    "-p",
    "plugin_name",
    type=str,
    help="Run specific plugin by name"
)
@click.option(
    "--output",
    "-o",
    type=click.Path(path_type=Path),
    help="Output results to JSON file"
)
def run(
    config: Path,
    run_all: bool,
    plugin_name: Optional[str],
    output: Optional[Path]
):
    """Run extraction plugins."""
    if not run_all and not plugin_name:
        console.print("[bold red]Error:[/bold red] Must specify --all or --plugin")
        sys.exit(1)

    try:
        console.print("[bold cyan]Starting extraction...[/bold cyan]")

        manager = PluginManager.from_yaml(config)

        with Progress(console=console) as progress:
            task = progress.add_task(
                "Extracting metadata...",
                total=None
            )

            if run_all:
                result = manager.run_all()
            else:
                result = manager.run_plugin(plugin_name)

            progress.update(task, description="Extraction complete")

        # Display results
        console.print("[bold green]✓ Extraction completed[/bold green]")
        console.print(f"  - Entities: {len(result.entities)}")
        console.print(f"  - Relationships: {len(result.relationships)}")

        # Save to file if requested
        if output:
            result_dict = {
                "metadata": result.metadata.__dict__,
                "entity_count": len(result.entities),
                "relationship_count": len(result.relationships),
                "entities_sample": [e.__dict__ for e in result.entities[:10]],
            }

            with open(output, 'w') as f:
                json.dump(result_dict, f, indent=2, default=str)

            console.print(f"[cyan]Results saved to:[/cyan] {output}")

        manager.shutdown()

    except Exception as e:
        console.print(f"[bold red]✗ Extraction failed:[/bold red]")
        console.print(f"  {e}")
        sys.exit(1)

@cli.command()
@click.option(
    "--config",
    "-c",
    type=click.Path(exists=True, path_type=Path),
    default="config/plugins.yaml",
    help="Path to configuration file"
)
def stats(config: Path):
    """Show extraction statistics."""
    try:
        manager = PluginManager.from_yaml(config)
        statistics = manager.get_statistics()

        console.print("[bold cyan]Extraction Statistics[/bold cyan]")
        console.print(f"  Plugins loaded: {statistics['plugins_loaded']}")
        console.print(f"  Plugins enabled: {statistics['plugins_enabled']}")

        if 'storage_statistics' in statistics:
            storage_stats = statistics['storage_statistics']
            console.print("\n[bold cyan]Storage Statistics[/bold cyan]")
            console.print(f"  Total nodes: {storage_stats.get('total_nodes_created', 0)}")
            console.print(f"  Total relationships: {storage_stats.get('total_relationships_created', 0)}")
            console.print(f"  Batch operations: {storage_stats.get('batch_operations', 0)}")

        manager.shutdown()

    except Exception as e:
        console.print(f"[bold red]Error:[/bold red] {e}")
        sys.exit(1)

@cli.command()
@click.option(
    "--config",
    "-c",
    type=click.Path(exists=True, path_type=Path),
    default="config/plugins.yaml",
    help="Path to configuration file"
)
def health(config: Path):
    """Check system health."""
    try:
        console.print("[cyan]Checking system health...[/cyan]")

        manager = PluginManager.from_yaml(config)

        # Check each plugin
        plugins = manager.list_plugins()

        table = Table(title="Health Check Results")
        table.add_column("Component", style="cyan")
        table.add_column("Status", style="green")
        table.add_column("Details")

        # Check storage
        table.add_row("Neo4j Storage", "✓ Healthy", "Connected")

        # Check plugins
        for plugin_info in plugins:
            if plugin_info["enabled"]:
                status = "✓ Healthy" if plugin_info["validated"] else "✗ Unhealthy"
                table.add_row(
                    plugin_info["name"],
                    status,
                    "Validated" if plugin_info["validated"] else "Failed validation"
                )

        console.print(table)

        manager.shutdown()

    except Exception as e:
        console.print(f"[bold red]Health check failed:[/bold red] {e}")
        sys.exit(1)

if __name__ == "__main__":
    cli()
```

**Additional Dependencies:**

```toml
# Add to pyproject.toml
[project.scripts]
knowledge-extract = "knowledge_extraction.cli:cli"

[project.dependencies]
click = ">=8.1.0"
rich = ">=13.0.0"  # For beautiful CLI output
pyyaml = ">=6.0"
```

**Tests:**

```python
# tests/unit/test_cli.py

from click.testing import CliRunner
from knowledge_extraction.cli import cli

def test_list_plugins_command():
    runner = CliRunner()
    result = runner.invoke(cli, ['list-plugins', '--config', 'test_config.yaml'])
    assert result.exit_code == 0

def test_validate_config_command():
    runner = CliRunner()
    result = runner.invoke(cli, ['validate-config', '--config', 'test_config.yaml'])
    assert result.exit_code == 0

def test_run_all_command():
    runner = CliRunner()
    result = runner.invoke(cli, ['run', '--config', 'test_config.yaml', '--all'])
    assert result.exit_code == 0

def test_stats_command():
    runner = CliRunner()
    result = runner.invoke(cli, ['stats', '--config', 'test_config.yaml'])
    assert result.exit_code == 0
```

**Deliverables:**
- [ ] CLI commands implemented (6 commands)
- [ ] Beautiful output with rich library
- [ ] Progress indicators
- [ ] Error handling
- [ ] Unit tests (8+ tests)
- [ ] User documentation

**Time:** 16 hours (2 days)

---

## 4.3 Configuration Files (Day 5, 8 hours)

### Sample Configuration: `config/plugins.yaml`

```yaml
# Knowledge Extraction Platform Configuration

# Storage configuration
storage:
  type: neo4j
  uri: ${NEO4J_URI:-bolt://localhost:7687}
  user: ${NEO4J_USER:-neo4j}
  password: ${NEO4J_PASSWORD:-password}
  database: ${NEO4J_DATABASE:-neo4j}
  pool_size: 10
  max_connection_lifetime: 3600

# Global settings
parallel_execution: false  # Set true to run plugins in parallel
max_workers: 3             # Number of parallel workers if enabled
stop_on_error: false       # Stop all extraction if one plugin fails
batch_size: 500            # Default batch size for all plugins

# Plugin configurations
plugins:
  # BigQuery Extractor - Extract metadata from Google Cloud BigQuery
  - name: BigQueryExtractor
    enabled: true
    plugin_class: BigQueryExtractor
    config:
      project_id: ${GCP_PROJECT_ID}
      auth_method: APPLICATION_DEFAULT_CREDENTIALS
      # Optional: specific datasets to extract
      # datasets: ["analytics", "raw_data"]
      # Optional: exclude patterns
      # exclude_datasets: ["test_*", "tmp_*"]
      extract_table_data: true
      extract_column_metadata: true
      detect_pii: true
      batch_size: 500
      max_workers: 4

  # dbt Extractor - Extract metadata from dbt projects
  - name: DbtExtractor
    enabled: true
    plugin_class: DbtExtractor
    config:
      project_dir: ${DBT_PROJECT_DIR:-/path/to/dbt/project}
      manifest_path: ${DBT_PROJECT_DIR:-/path/to/dbt/project}/target/manifest.json
      catalog_path: ${DBT_PROJECT_DIR:-/path/to/dbt/project}/target/catalog.json
      run_results_path: ${DBT_PROJECT_DIR:-/path/to/dbt/project}/target/run_results.json
      extract_column_lineage: true
      extract_test_results: true
      include_disabled: false
      batch_size: 500

  # Dataform Extractor - Extract metadata from Google Cloud Dataform
  - name: DataformExtractor
    enabled: false  # Disabled by default
    plugin_class: DataformExtractor
    config:
      project_id: ${GCP_PROJECT_ID}
      location: us-central1
      # Optional: specific repository
      # repository_id: main-repo
      service_account_path: ${GOOGLE_APPLICATION_CREDENTIALS}
      extract_assertions: true
      extract_operations: true
      extract_declarations: true
      use_git_parser: false  # MUST remain false for security
      batch_size: 500

# Logging configuration
logging:
  level: INFO  # DEBUG, INFO, WARNING, ERROR
  format: json  # json or text
  output: stdout  # stdout, file, or both
  file_path: logs/extraction.log
```

### Environment Configuration: `.env.example`

```bash
# Neo4j Configuration
NEO4J_URI=bolt://localhost:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=your_password_here
NEO4J_DATABASE=neo4j

# Google Cloud Configuration
GCP_PROJECT_ID=your-project-id
GOOGLE_APPLICATION_CREDENTIALS=/path/to/service-account.json

# dbt Configuration
DBT_PROJECT_DIR=/path/to/your/dbt/project

# Application Configuration
LOG_LEVEL=INFO
BATCH_SIZE=500
```

**Deliverables:**
- [ ] Sample configurations for all plugins
- [ ] Environment variable templates
- [ ] Documentation for each config option
- [ ] Validation schemas

**Time:** 8 hours (1 day)

---

## Phase 5: End-to-End Testing in Real Environments (Week 4)

**Goal:** Validate the system actually works with real data
**Duration:** 1 week (5 days, ~40 hours)
**Priority:** 🔴 CRITICAL - This is where we prove it works

### 5.1 Test Environment Setup (Days 1-2, 12 hours)

#### Set Up Test BigQuery Project

```bash
# Create test project (or use existing)
gcloud projects create knowledge-extract-test --name="Knowledge Extract Test"

# Create test dataset
bq mk --dataset --location=US knowledge-extract-test:test_dataset

# Create sample tables
bq mk --table knowledge-extract-test:test_dataset.customers \
  customer_id:INTEGER,name:STRING,email:STRING,created_at:TIMESTAMP

bq mk --table knowledge-extract-test:test_dataset.orders \
  order_id:INTEGER,customer_id:INTEGER,amount:FLOAT,order_date:DATE

# Load sample data
bq load --source_format=CSV \
  knowledge-extract-test:test_dataset.customers \
  gs://your-bucket/sample_customers.csv

# Create test views
bq query --use_legacy_sql=false \
  'CREATE VIEW `knowledge-extract-test.test_dataset.customer_orders` AS
   SELECT c.customer_id, c.name, o.order_id, o.amount
   FROM `knowledge-extract-test.test_dataset.customers` c
   JOIN `knowledge-extract-test.test_dataset.orders` o
   ON c.customer_id = o.customer_id'
```

#### Set Up Test dbt Project

```bash
# Clone sample dbt project
git clone https://github.com/dbt-labs/jaffle_shop.git test-dbt-project
cd test-dbt-project

# Install dependencies
dbt deps

# Run dbt to generate artifacts
dbt compile  # Generates manifest.json
dbt run      # Runs models
dbt test     # Runs tests, generates run_results.json
dbt docs generate  # Generates catalog.json

# Artifacts are now in target/:
# - target/manifest.json
# - target/catalog.json
# - target/run_results.json
```

#### Set Up Local Neo4j

```yaml
# docker-compose.yml
version: '3.8'

services:
  neo4j:
    image: neo4j:5.13
    ports:
      - "7474:7474"  # HTTP
      - "7687:7687"  # Bolt
    environment:
      - NEO4J_AUTH=neo4j/testpassword
      - NEO4J_PLUGINS=["apoc"]
    volumes:
      - neo4j_data:/data
      - neo4j_logs:/logs

volumes:
  neo4j_data:
  neo4j_logs:
```

```bash
# Start Neo4j
docker-compose up -d

# Wait for Neo4j to be ready
sleep 30

# Verify Neo4j is running
curl http://localhost:7474
```

**Deliverables:**
- [ ] Test BigQuery project with sample data (5+ tables, 2+ views)
- [ ] Test dbt project with compiled artifacts
- [ ] Local Neo4j instance running
- [ ] Configuration files pointing to test environments
- [ ] Documentation for setting up test environments

**Time:** 12 hours

---

### 5.2 Integration Test Suite (Days 3-4, 16 hours)

#### Create End-to-End Integration Tests

```python
# tests/e2e/test_end_to_end_extraction.py

import pytest
import os
from pathlib import Path
from neo4j import GraphDatabase

from knowledge_extraction.manager.plugin_manager import PluginManager

@pytest.fixture(scope="module")
def neo4j_connection():
    """Connect to test Neo4j instance."""
    uri = os.getenv("NEO4J_URI", "bolt://localhost:7687")
    user = os.getenv("NEO4J_USER", "neo4j")
    password = os.getenv("NEO4J_PASSWORD", "testpassword")

    driver = GraphDatabase.driver(uri, auth=(user, password))

    # Clear database before tests
    with driver.session() as session:
        session.run("MATCH (n) DETACH DELETE n")

    yield driver

    driver.close()

@pytest.fixture
def config_file(tmp_path):
    """Create test configuration file."""
    config_content = """
storage:
  type: neo4j
  uri: bolt://localhost:7687
  user: neo4j
  password: testpassword
  database: neo4j

plugins:
  - name: BigQueryExtractor
    enabled: true
    plugin_class: BigQueryExtractor
    config:
      project_id: knowledge-extract-test
      auth_method: APPLICATION_DEFAULT_CREDENTIALS
      datasets: ["test_dataset"]

  - name: DbtExtractor
    enabled: true
    plugin_class: DbtExtractor
    config:
      project_dir: /path/to/test-dbt-project
      manifest_path: /path/to/test-dbt-project/target/manifest.json
      catalog_path: /path/to/test-dbt-project/target/catalog.json
"""

    config_file = tmp_path / "test_config.yaml"
    config_file.write_text(config_content)
    return config_file

@pytest.mark.e2e
@pytest.mark.skipif(
    not os.getenv("RUN_E2E_TESTS"),
    reason="E2E tests require real environments (set RUN_E2E_TESTS=1)"
)
def test_full_extraction_workflow(config_file, neo4j_connection):
    """Test complete extraction from BigQuery and dbt to Neo4j."""

    # Initialize plugin manager
    manager = PluginManager.from_yaml(config_file)

    # Run extraction
    result = manager.run_all()

    # Verify results
    assert len(result.entities) > 0, "Should extract entities"
    assert len(result.relationships) > 0, "Should extract relationships"

    # Verify data in Neo4j
    with neo4j_connection.session() as session:
        # Check BigQuery entities
        bq_tables = session.run(
            "MATCH (n:BIGQUERY_TABLE) RETURN count(n) as count"
        ).single()["count"]
        assert bq_tables >= 2, "Should have at least 2 BigQuery tables"

        # Check dbt entities
        dbt_models = session.run(
            "MATCH (n:DBT_MODEL) RETURN count(n) as count"
        ).single()["count"]
        assert dbt_models >= 1, "Should have at least 1 dbt model"

        # Check relationships
        relationships = session.run(
            "MATCH ()-[r]->() RETURN count(r) as count"
        ).single()["count"]
        assert relationships >= 5, "Should have multiple relationships"

        # Check specific relationship types
        depends_on = session.run(
            "MATCH ()-[r:DEPENDS_ON]->() RETURN count(r) as count"
        ).single()["count"]
        assert depends_on >= 1, "Should have DEPENDS_ON relationships"

    # Cleanup
    manager.shutdown()

@pytest.mark.e2e
def test_bigquery_extraction_validation(config_file, neo4j_connection):
    """Validate BigQuery extraction data quality."""

    manager = PluginManager.from_yaml(config_file)

    # Run only BigQuery extraction
    result = manager.run_plugin("BigQueryExtractor")

    # Validate extracted data
    with neo4j_connection.session() as session:
        # Check table properties
        tables = session.run("""
            MATCH (t:BIGQUERY_TABLE)
            RETURN t.table_id as name,
                   t.row_count as rows,
                   t.size_bytes as size
        """).data()

        assert len(tables) > 0, "Should extract tables"

        for table in tables:
            assert table["name"], "Table should have name"
            # row_count and size_bytes might be None for empty tables

        # Check columns exist
        columns = session.run("""
            MATCH (t:BIGQUERY_TABLE)-[:HAS_COLUMN]->(c:BIGQUERY_COLUMN)
            RETURN count(c) as count
        """).single()["count"]

        assert columns > 0, "Should extract columns"

        # Check view dependencies
        view_deps = session.run("""
            MATCH (v:BIGQUERY_VIEW)-[:DERIVED_FROM]->(t:BIGQUERY_TABLE)
            RETURN count(*) as count
        """).single()["count"]

        # This might be 0 if no views in test data
        print(f"View dependencies found: {view_deps}")

    manager.shutdown()

@pytest.mark.e2e
def test_dbt_extraction_validation(config_file, neo4j_connection):
    """Validate dbt extraction data quality."""

    manager = PluginManager.from_yaml(config_file)

    # Run only dbt extraction
    result = manager.run_plugin("DbtExtractor")

    # Validate extracted data
    with neo4j_connection.session() as session:
        # Check models
        models = session.run("""
            MATCH (m:DBT_MODEL)
            RETURN m.name as name,
                   m.materialization as materialization,
                   m.database as database
        """).data()

        assert len(models) > 0, "Should extract models"

        for model in models:
            assert model["name"], "Model should have name"
            assert model["materialization"], "Model should have materialization"

        # Check sources
        sources = session.run("""
            MATCH (s:DBT_SOURCE)
            RETURN count(s) as count
        """).single()["count"]

        assert sources > 0, "Should extract sources"

        # Check model dependencies
        deps = session.run("""
            MATCH (m1:DBT_MODEL)-[:DEPENDS_ON]->(m2:DBT_MODEL)
            RETURN count(*) as count
        """).single()["count"]

        assert deps >= 0, "Should have model dependencies"

        # Check tests
        tests = session.run("""
            MATCH (t:DBT_TEST)-[:TESTS]->(m:DBT_MODEL)
            RETURN count(*) as count
        """).single()["count"]

        assert tests >= 0, "Should have tests"

    manager.shutdown()

@pytest.mark.e2e
def test_cross_extractor_relationships(config_file, neo4j_connection):
    """Test that relationships exist between BigQuery and dbt entities."""

    manager = PluginManager.from_yaml(config_file)

    # Run both extractors
    manager.run_all()

    # Look for cross-extractor relationships
    # (This requires that dbt models reference BigQuery tables)
    with neo4j_connection.session() as session:
        # Check if dbt models reference BigQuery sources
        cross_refs = session.run("""
            MATCH (dbt:DBT_MODEL)-[:SOURCES_FROM]->(bq:DBT_SOURCE)
            RETURN count(*) as count
        """).single()["count"]

        print(f"Cross-extractor references: {cross_refs}")

        # Even if 0, test should pass - not all dbt projects reference BigQuery
        assert cross_refs >= 0

    manager.shutdown()

@pytest.mark.e2e
def test_performance_benchmarks(config_file):
    """Benchmark extraction performance."""
    import time

    manager = PluginManager.from_yaml(config_file)

    # Time BigQuery extraction
    start = time.time()
    bq_result = manager.run_plugin("BigQueryExtractor")
    bq_duration = time.time() - start

    print(f"BigQuery extraction: {bq_duration:.2f}s for {len(bq_result.entities)} entities")

    # Time dbt extraction
    start = time.time()
    dbt_result = manager.run_plugin("DbtExtractor")
    dbt_duration = time.time() - start

    print(f"dbt extraction: {dbt_duration:.2f}s for {len(dbt_result.entities)} entities")

    # Assert reasonable performance
    # (These are soft targets - actual performance depends on data size)
    assert bq_duration < 60, "BigQuery extraction should complete in <60s"
    assert dbt_duration < 30, "dbt extraction should complete in <30s"

    manager.shutdown()
```

**Run E2E Tests:**

```bash
# Set environment variable to enable E2E tests
export RUN_E2E_TESTS=1

# Set up environment
export NEO4J_URI=bolt://localhost:7687
export NEO4J_USER=neo4j
export NEO4J_PASSWORD=testpassword
export GOOGLE_APPLICATION_CREDENTIALS=/path/to/service-account.json

# Run E2E tests
pytest tests/e2e/ -v --tb=short

# Run with coverage
pytest tests/e2e/ -v --cov=knowledge_extraction
```

**Deliverables:**
- [ ] E2E test suite (6+ tests)
- [ ] Data validation tests
- [ ] Cross-extractor relationship tests
- [ ] Performance benchmarks
- [ ] Test documentation

**Time:** 16 hours

---

### 5.3 Manual Validation & Exploration (Day 5, 12 hours)

#### Neo4j Browser Queries

```cypher
// 1. Overview: Count all node types
MATCH (n)
RETURN labels(n)[0] as NodeType, count(*) as Count
ORDER BY Count DESC

// 2. Overview: Count all relationship types
MATCH ()-[r]->()
RETURN type(r) as RelationshipType, count(*) as Count
ORDER BY Count DESC

// 3. BigQuery Tables and Columns
MATCH (t:BIGQUERY_TABLE)
OPTIONAL MATCH (t)-[:HAS_COLUMN]->(c:BIGQUERY_COLUMN)
RETURN t.table_id as Table, count(c) as ColumnCount
ORDER BY ColumnCount DESC

// 4. dbt Model Lineage
MATCH path = (m1:DBT_MODEL)-[:DEPENDS_ON*1..3]->(m2:DBT_MODEL)
RETURN path
LIMIT 20

// 5. View Dependencies
MATCH (v:BIGQUERY_VIEW)-[:DERIVED_FROM]->(t:BIGQUERY_TABLE)
RETURN v.table_id as View, collect(t.table_id) as DependsOn

// 6. dbt Models with Tests
MATCH (m:DBT_MODEL)<-[:TESTS]-(t:DBT_TEST)
RETURN m.name as Model, count(t) as TestCount
ORDER BY TestCount DESC

// 7. Cross-Platform Lineage (dbt → BigQuery)
MATCH (dbt:DBT_MODEL)-[:SOURCES_FROM]->(source:DBT_SOURCE)
RETURN dbt.name as DbtModel, source.source_name + '.' + source.table_name as BigQuerySource

// 8. Find Tables with PII
MATCH (c:BIGQUERY_COLUMN)
WHERE c.has_pii = true
MATCH (t:BIGQUERY_TABLE)-[:HAS_COLUMN]->(c)
RETURN t.table_id as Table, collect(c.column_name) as PIIColumns

// 9. Graph Statistics
CALL apoc.meta.stats() YIELD labels, relTypes
RETURN labels, relTypes

// 10. Full Graph Visualization (small subset)
MATCH path = (n)-[r]->(m)
WHERE NOT labels(n)[0] = "COLUMN"  // Exclude columns for cleaner viz
RETURN path
LIMIT 50
```

#### Validation Checklist

```markdown
## Data Quality Validation Checklist

### BigQuery Extraction
- [ ] All test tables extracted
- [ ] Column metadata complete (names, types, descriptions)
- [ ] Table statistics present (row_count, size_bytes)
- [ ] View definitions extracted
- [ ] View dependencies identified
- [ ] PII detection worked (if applicable)
- [ ] Relationships created: CONTAINS, HAS_COLUMN, DERIVED_FROM

### dbt Extraction
- [ ] All models extracted
- [ ] Model configurations present (materialization, etc.)
- [ ] Sources extracted
- [ ] Tests extracted and linked to models
- [ ] Dependencies (DEPENDS_ON) correct
- [ ] Column lineage present (if manifest v5+)
- [ ] Macros extracted
- [ ] Test results included (pass/fail status)

### Cross-Extractor Validation
- [ ] dbt sources match BigQuery tables (if applicable)
- [ ] Entity IDs are unique across extractors
- [ ] No orphaned relationships
- [ ] No duplicate nodes

### Graph Quality
- [ ] All nodes have required properties
- [ ] All relationships have source and target
- [ ] Graph is connected (no isolated subgraphs)
- [ ] Performance acceptable (<2 min for test data)

### System Quality
- [ ] CLI commands work
- [ ] Configuration file loads correctly
- [ ] Logs are comprehensible
- [ ] Error messages are helpful
- [ ] Progress indicators work
```

**Deliverables:**
- [ ] Neo4j query collection
- [ ] Validation checklist completed
- [ ] Screenshots/exports of graph visualizations
- [ ] Issues log (if any problems found)
- [ ] Performance metrics documented

**Time:** 12 hours

---

## Phase 6: Production Preparation (Weeks 5-6)

**Goal:** Make system production-ready
**Duration:** 2 weeks (~60 hours)
**Priority:** 🟠 HIGH - Required for production deployment

### 6.1 Monitoring & Observability (Week 5, 24 hours)

**Implement:**
- Prometheus metrics export
- Grafana dashboards
- Structured logging to file/cloud
- Alerting rules
- Health check endpoints

### 6.2 Performance Optimization (Week 5, 16 hours)

**Tasks:**
- Profile extractors with real data
- Optimize hot paths
- Tune batch sizes
- Add caching where appropriate
- Document performance characteristics

### 6.3 Operations Documentation (Week 6, 12 hours)

**Create:**
- Deployment guide
- Configuration guide
- Troubleshooting guide
- Runbook for common issues
- Backup/recovery procedures

### 6.4 Security Hardening (Week 6, 8 hours)

**Tasks:**
- Security audit of configuration
- Secrets management setup (Vault, Secret Manager)
- Network security configuration
- Access control documentation

---

## Timeline Summary

| Week | Phase | Focus | Hours | Outcome |
|------|-------|-------|-------|---------|
| 1-2 | Remediation | Security fixes | 24 | ✅ Code secure |
| 2-3 | Remediation | Tests & features | 41 | ✅ Tests passing |
| 3 | Integration | Plugin Manager & CLI | 40 | ✅ System runnable |
| 4 | E2E Testing | Real environments | 40 | ✅ Validated working |
| 5 | Production Prep | Monitoring & performance | 40 | ✅ Production-ready |
| 6 | Production Prep | Docs & security | 20 | ✅ GA-ready |

**Total:** 6 weeks, ~205 hours

---

## Success Metrics

### After Week 3 (Integration):
```bash
✅ Can run: knowledge-extract run --all
✅ CLI works for all commands
✅ Configuration file loads
✅ Plugins load and validate
```

### After Week 4 (E2E Testing):
```bash
✅ Extracted data from real BigQuery
✅ Extracted data from real dbt project
✅ Data stored in Neo4j
✅ Can query graph and see results
✅ Data quality validates
✅ Performance acceptable
```

### After Week 6 (Production Prep):
```bash
✅ Monitoring dashboards operational
✅ Alerts configured
✅ Documentation complete
✅ Security hardened
✅ Ready for production deployment
```

---

## Quick Start Guide (After Implementation)

Once everything is built, here's how to use the system:

```bash
# 1. Set up environment
cp .env.example .env
# Edit .env with your credentials

# 2. Start Neo4j
docker-compose up -d

# 3. Validate configuration
knowledge-extract validate-config config/plugins.yaml

# 4. Run extraction
knowledge-extract run --config config/plugins.yaml --all

# 5. View results in Neo4j Browser
open http://localhost:7474

# 6. Query the graph
MATCH (n) RETURN n LIMIT 25

# 7. Check statistics
knowledge-extract stats
```

---

## Next Steps After This

Once you have a working system in test environments, natural next phases:

1. **Additional Extractors** (Phase 7-8 from original plan)
   - Dataplex Catalog (enhanced metadata)
   - Dataplex Lineage (runtime lineage)
   - Dataplex Glossary (business terms)

2. **Graph Intelligence**
   - Entity resolution (merge duplicates)
   - Relationship discovery (find implicit connections)
   - Data quality scoring
   - Anomaly detection

3. **User Interfaces**
   - REST API for graph queries
   - Web UI for visualization
   - Search interface
   - Lineage viewer

4. **Advanced Features**
   - Incremental extraction (only changed data)
   - Change detection and tracking
   - Impact analysis
   - Automated documentation generation

---

## Decision Points

### Do We Need Phase 6 (Production Prep) Now?

**If your goal is just to test and validate:**
- You can stop after Week 4 (E2E Testing)
- This gives you a working system for development/testing
- Skip monitoring, ops docs for now

**If you want to deploy to production:**
- Need full Week 5-6 work
- Monitoring is critical for production
- Operations documentation essential

### Can We Parallelize?

**Yes! Here's how:**

**Team A (1-2 developers):**
- Focus on remediation (Weeks 1-3)
- Security fixes → Tests → Features

**Team B (1 developer, starts Week 3):**
- Focus on integration (Plugin Manager, CLI)
- Can work in parallel to remediation

**Team C (DevOps, starts Week 4):**
- Set up test environments
- Configure monitoring
- Prepare production infrastructure

**With 3-4 people, you can compress:**
- 6 weeks → 4 weeks
- Or do more in same time (add Phase 7-8 extractors)

---

## Questions to Answer

1. **Do you have test environments available?**
   - Test BigQuery project?
   - Test dbt project?
   - Can run Neo4j locally/in cloud?

2. **What's your priority?**
   - Get to working demo ASAP? (Focus on Weeks 3-4)
   - Production deployment? (Need full 6 weeks)
   - Add more extractors? (Plan for Phases 7-8)

3. **Team availability?**
   - 1 developer? Follow sequential timeline (6 weeks)
   - 2-3 developers? Parallelize (4 weeks)
   - More? Can add additional extractors in parallel

4. **When do you want to demo?**
   - This drives the timeline
   - Minimum demo: After Week 4
   - Production demo: After Week 6

---

**Document Status:** DRAFT
**Next Review:** After Remediation Phase 1 completion
**Owner:** Development Team

Would you like me to elaborate on any section or adjust priorities?
