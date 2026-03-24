"""
Command-line interface for knowledge extraction.

This module provides a CLI for running knowledge extraction plugins,
validating configurations, and monitoring extraction operations.
"""

import sys
import json
from pathlib import Path
from typing import Optional

import click
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn
from rich.syntax import Syntax
from rich import box

from knowledge_extraction.manager.plugin_manager import PluginManager
from knowledge_extraction.core.exceptions import (
    ConfigurationException,
    StorageException,
    PluginException,
)
from knowledge_extraction.utils.logging import get_logger


# Initialize console and logger
console = Console()
logger = get_logger(__name__)


def handle_error(error: Exception, context: str = "") -> None:
    """
    Handle and display errors in a user-friendly way.

    Args:
        error: The exception that occurred
        context: Additional context about where the error occurred
    """
    error_type = type(error).__name__
    error_msg = str(error)

    if context:
        console.print(f"\n[red]Error in {context}:[/red]")
    else:
        console.print(f"\n[red]Error:[/red]")

    console.print(f"[red]  {error_type}: {error_msg}[/red]")

    # Log the full error for debugging
    logger.error(f"{context}: {error_type}", exc_info=True)


@click.group()
@click.version_option(version="0.1.0", prog_name="knowledge-extract")
@click.option(
    "--config",
    "-c",
    type=click.Path(exists=True, path_type=Path),
    default="config/plugins.yaml",
    help="Path to configuration file",
)
@click.pass_context
def cli(ctx: click.Context, config: Path) -> None:
    """
    Knowledge Extraction Platform CLI.

    Extract metadata from multiple sources, build a knowledge graph,
    and explore relationships across your data infrastructure.
    """
    ctx.ensure_object(dict)
    ctx.obj["config_path"] = config


@cli.command()
@click.pass_context
def list_plugins(ctx: click.Context) -> None:
    """
    List all configured plugins with their status.

    Shows plugin names, enabled status, versions, and validation state.
    """
    config_path = ctx.obj["config_path"]

    try:
        with console.status("[bold green]Loading plugins...", spinner="dots"):
            manager = PluginManager.from_yaml(config_path)
            manager.initialize()

        plugins = manager.list_plugins()

        # Create table
        table = Table(title="Configured Plugins", box=box.ROUNDED)
        table.add_column("Name", style="cyan", no_wrap=True)
        table.add_column("Enabled", justify="center")
        table.add_column("Status", justify="center")
        table.add_column("Version", style="dim")
        table.add_column("Description")

        for plugin in plugins:
            enabled_icon = "✓" if plugin["enabled"] else "✗"
            enabled_color = "green" if plugin["enabled"] else "red"

            status = plugin.get("status", "unknown")
            status_colors = {
                "validated": "green",
                "loaded": "yellow",
                "invalid_config": "red",
                "not_loaded": "dim",
            }
            status_color = status_colors.get(status, "white")

            table.add_row(
                plugin["name"],
                f"[{enabled_color}]{enabled_icon}[/{enabled_color}]",
                f"[{status_color}]{status}[/{status_color}]",
                plugin.get("version", "N/A"),
                plugin.get("description", "")[:50],
            )

        console.print(table)

        # Summary
        enabled_count = sum(1 for p in plugins if p["enabled"])
        console.print(f"\n[dim]Total: {len(plugins)} plugins ({enabled_count} enabled)[/dim]")

        manager.close()

    except Exception as e:
        handle_error(e, "listing plugins")
        sys.exit(1)


@cli.command()
@click.pass_context
@click.option(
    "--verbose",
    "-v",
    is_flag=True,
    help="Show detailed validation information",
)
def validate_config(ctx: click.Context, verbose: bool) -> None:
    """
    Validate the configuration file.

    Checks syntax, required fields, and plugin configurations.
    """
    config_path = ctx.obj["config_path"]

    try:
        console.print(f"[bold]Validating configuration:[/bold] {config_path}")

        with console.status("[bold green]Validating...", spinner="dots"):
            manager = PluginManager.from_yaml(config_path)
            manager.initialize()

            # Perform health check
            health = manager.health_check()

        # Display results
        console.print("\n[green]✓ Configuration is valid[/green]\n")

        # Show summary
        stats = manager.get_statistics()
        console.print(f"  [cyan]Storage:[/cyan] {manager.config.storage_config.type}")
        console.print(f"  [cyan]Plugins loaded:[/cyan] {stats['manager']['loaded_plugins']}")
        console.print(f"  [cyan]Plugins enabled:[/cyan] {stats['manager']['enabled_plugins']}")

        if verbose:
            # Show detailed plugin information
            console.print("\n[bold]Plugin Details:[/bold]")
            plugins = manager.list_plugins()
            for plugin in plugins:
                if plugin["enabled"]:
                    console.print(f"\n  • {plugin['name']}")
                    console.print(f"    Status: {plugin.get('status', 'unknown')}")
                    console.print(f"    Class: {plugin['plugin_class']}")

            # Show health status
            console.print("\n[bold]Health Status:[/bold]")
            for component, status in health["components"].items():
                status_icon = "✓" if status["status"] == "healthy" else "✗"
                status_color = "green" if status["status"] == "healthy" else "red"
                console.print(f"  [{status_color}]{status_icon}[/{status_color}] {component}")

        manager.close()

    except ConfigurationException as e:
        console.print(f"\n[red]✗ Configuration is invalid[/red]\n")
        handle_error(e, "validating configuration")
        sys.exit(1)
    except Exception as e:
        handle_error(e, "validating configuration")
        sys.exit(1)


@cli.command()
@click.pass_context
@click.option(
    "--all",
    "run_all",
    is_flag=True,
    help="Run all enabled plugins",
)
@click.option(
    "--plugin",
    "-p",
    type=str,
    help="Run a specific plugin by name",
)
@click.option(
    "--output",
    "-o",
    type=click.Path(path_type=Path),
    help="Output results to JSON file",
)
def run(ctx: click.Context, run_all: bool, plugin: Optional[str], output: Optional[Path]) -> None:
    """
    Run knowledge extraction.

    Extract metadata from configured sources and store in the knowledge graph.
    """
    config_path = ctx.obj["config_path"]

    if not run_all and not plugin:
        console.print("[red]Error: Must specify either --all or --plugin <name>[/red]")
        sys.exit(1)

    if run_all and plugin:
        console.print("[red]Error: Cannot use both --all and --plugin together[/red]")
        sys.exit(1)

    try:
        # Initialize manager
        with console.status("[bold green]Initializing...", spinner="dots"):
            manager = PluginManager.from_yaml(config_path)
            manager.initialize()

        console.print("[green]✓ Initialization complete[/green]\n")

        # Run extraction
        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            console=console,
        ) as progress:
            if run_all:
                task = progress.add_task("[cyan]Running all plugins...", total=None)
                result = manager.run_all()
                plugin_names = "all plugins"
            else:
                task = progress.add_task(f"[cyan]Running {plugin}...", total=None)
                result = manager.run_plugin(plugin)
                plugin_names = plugin

        # Display results
        console.print(f"\n[green]✓ Extraction complete[/green]\n")

        # Create results table
        table = Table(title="Extraction Results", box=box.ROUNDED)
        table.add_column("Metric", style="cyan")
        table.add_column("Count", justify="right", style="green")

        table.add_row("Entities extracted", str(result.entity_count))
        table.add_row("Relationships extracted", str(result.relationship_count))

        console.print(table)

        # Get and display statistics
        stats = manager.get_statistics()

        if "storage" in stats:
            storage_stats = stats["storage"]
            console.print("\n[bold]Storage Statistics:[/bold]")
            console.print(f"  Nodes created: {storage_stats.get('nodes_created', 0)}")
            console.print(f"  Relationships created: {storage_stats.get('relationships_created', 0)}")

        # Plugin-specific statistics
        if "plugins" in stats and stats["plugins"]:
            console.print("\n[bold]Plugin Execution:[/bold]")
            for plugin_name, plugin_stats in stats["plugins"].items():
                success_icon = "✓" if plugin_stats["success"] else "✗"
                success_color = "green" if plugin_stats["success"] else "red"
                exec_time = plugin_stats["execution_time_seconds"]

                console.print(
                    f"  [{success_color}]{success_icon}[/{success_color}] "
                    f"{plugin_name} ({exec_time:.2f}s)"
                )

                if not plugin_stats["success"] and plugin_stats.get("error"):
                    console.print(f"    [red]Error: {plugin_stats['error']}[/red]")

        # Save to file if requested
        if output:
            output_data = {
                "success": result.success,
                "entity_count": result.entity_count,
                "relationship_count": result.relationship_count,
                "statistics": stats,
            }

            with open(output, "w") as f:
                json.dump(output_data, f, indent=2, default=str)

            console.print(f"\n[dim]Results saved to: {output}[/dim]")

        manager.close()

    except (ConfigurationException, StorageException, PluginException) as e:
        console.print(f"\n[red]✗ Extraction failed[/red]\n")
        handle_error(e, "running extraction")
        sys.exit(1)
    except Exception as e:
        handle_error(e, "running extraction")
        sys.exit(1)


@cli.command()
@click.pass_context
@click.option(
    "--json",
    "output_json",
    is_flag=True,
    help="Output statistics as JSON",
)
def stats(ctx: click.Context, output_json: bool) -> None:
    """
    Show extraction statistics.

    Display statistics about previous extraction runs and storage state.
    """
    config_path = ctx.obj["config_path"]

    try:
        with console.status("[bold green]Loading statistics...", spinner="dots"):
            manager = PluginManager.from_yaml(config_path)
            manager.initialize()
            statistics = manager.get_statistics()

        if output_json:
            # Output as JSON
            console.print(json.dumps(statistics, indent=2, default=str))
        else:
            # Display as formatted output
            console.print(Panel("[bold]Extraction Statistics[/bold]", box=box.DOUBLE))

            # Manager statistics
            console.print("\n[bold cyan]Plugin Manager:[/bold cyan]")
            manager_stats = statistics.get("manager", {})
            console.print(f"  Total plugins: {manager_stats.get('total_plugins', 0)}")
            console.print(f"  Enabled plugins: {manager_stats.get('enabled_plugins', 0)}")
            console.print(f"  Loaded plugins: {manager_stats.get('loaded_plugins', 0)}")

            # Execution statistics
            console.print("\n[bold cyan]Execution History:[/bold cyan]")
            exec_stats = statistics.get("execution", {})
            console.print(f"  Total runs: {exec_stats.get('total_runs', 0)}")
            console.print(f"  Successful runs: {exec_stats.get('successful_runs', 0)}")
            console.print(f"  Failed runs: {exec_stats.get('failed_runs', 0)}")

            # Storage statistics
            if "storage" in statistics:
                console.print("\n[bold cyan]Storage:[/bold cyan]")
                storage_stats = statistics["storage"]
                console.print(f"  Nodes created: {storage_stats.get('nodes_created', 0)}")
                console.print(f"  Nodes updated: {storage_stats.get('nodes_updated', 0)}")
                console.print(
                    f"  Relationships created: {storage_stats.get('relationships_created', 0)}"
                )
                console.print(
                    f"  Relationships updated: {storage_stats.get('relationships_updated', 0)}"
                )

            # Per-plugin statistics
            if "plugins" in statistics and statistics["plugins"]:
                console.print("\n[bold cyan]Plugin Statistics:[/bold cyan]")

                plugin_table = Table(box=box.SIMPLE)
                plugin_table.add_column("Plugin")
                plugin_table.add_column("Status", justify="center")
                plugin_table.add_column("Execution Time", justify="right")

                for plugin_name, plugin_stats in statistics["plugins"].items():
                    success_icon = "✓" if plugin_stats["success"] else "✗"
                    success_color = "green" if plugin_stats["success"] else "red"
                    exec_time = plugin_stats.get("execution_time_seconds", 0)

                    plugin_table.add_row(
                        plugin_name,
                        f"[{success_color}]{success_icon}[/{success_color}]",
                        f"{exec_time:.2f}s",
                    )

                console.print(plugin_table)

        manager.close()

    except Exception as e:
        handle_error(e, "retrieving statistics")
        sys.exit(1)


@cli.command()
@click.pass_context
@click.option(
    "--json",
    "output_json",
    is_flag=True,
    help="Output health status as JSON",
)
def health(ctx: click.Context, output_json: bool) -> None:
    """
    Perform health check on all components.

    Check connectivity and configuration of storage and plugins.
    """
    config_path = ctx.obj["config_path"]

    try:
        with console.status("[bold green]Checking health...", spinner="dots"):
            manager = PluginManager.from_yaml(config_path)
            manager.initialize()
            health_status = manager.health_check()

        if output_json:
            # Output as JSON
            console.print(json.dumps(health_status, indent=2, default=str))
        else:
            # Display as formatted output
            overall_status = health_status["overall_status"]
            status_colors = {
                "healthy": "green",
                "degraded": "yellow",
                "unhealthy": "red",
            }
            status_color = status_colors.get(overall_status, "white")

            console.print(
                Panel(
                    f"[bold {status_color}]Overall Status: {overall_status.upper()}[/bold {status_color}]",
                    box=box.DOUBLE,
                )
            )

            # Create health table
            table = Table(title="Component Health", box=box.ROUNDED)
            table.add_column("Component", style="cyan")
            table.add_column("Status", justify="center")
            table.add_column("Details")

            for component, status in health_status["components"].items():
                component_status = status["status"]
                status_icon = "✓" if component_status == "healthy" else "✗"
                status_color = "green" if component_status == "healthy" else "red"

                details_list = []
                for key, value in status.get("details", {}).items():
                    if key != "error":
                        details_list.append(f"{key}: {value}")

                details_str = ", ".join(details_list) if details_list else "-"

                if "error" in status.get("details", {}):
                    details_str = f"[red]{status['details']['error']}[/red]"

                table.add_row(
                    component,
                    f"[{status_color}]{status_icon} {component_status}[/{status_color}]",
                    details_str,
                )

            console.print(table)

        manager.close()

        # Exit with appropriate code
        if health_status["overall_status"] == "unhealthy":
            sys.exit(1)
        elif health_status["overall_status"] == "degraded":
            sys.exit(2)

    except Exception as e:
        handle_error(e, "performing health check")
        sys.exit(1)


@cli.command()
@click.pass_context
@click.option(
    "--json",
    "output_json",
    is_flag=True,
    help="Output snapshot as JSON",
)
def snapshot(ctx: click.Context, output_json: bool) -> None:
    """
    Take a graph health snapshot.

    Calculates current metrics, computes quality score,
    and stores a METRIC_SNAPSHOT node in Neo4j.

    Suitable for cron: `0 2 * * * knowledge-extract snapshot`
    """
    config_path = ctx.obj["config_path"]

    try:
        with console.status("[bold green]Initializing...", spinner="dots"):
            manager = PluginManager.from_yaml(config_path)
            manager.initialize()

        # Get the storage adapter from the manager
        storage = manager.storage_adapter

        with console.status("[bold green]Calculating metrics...", spinner="dots"):
            from knowledge_extraction.metrics import SnapshotManager
            snapshot_mgr = SnapshotManager(storage)
            result = snapshot_mgr.take_snapshot()

        if output_json:
            console.print(json.dumps(result, indent=2, default=str))
        else:
            quality = result.get("quality_score", 0)
            quality_color = "green" if quality >= 70 else "yellow" if quality >= 40 else "red"

            console.print(
                Panel(
                    f"[bold {quality_color}]Quality Score: {quality}/100[/bold {quality_color}]",
                    title="Graph Health Snapshot",
                    box=box.DOUBLE,
                )
            )

            table = Table(title="Metrics", box=box.ROUNDED)
            table.add_column("Metric", style="cyan")
            table.add_column("Value", justify="right", style="green")

            table.add_row("Total Entities", str(result.get("total_entities", 0)))
            table.add_row("Total Relationships", str(result.get("total_relationships", 0)))
            table.add_row("Edge Density", f"{result.get('edge_density', 0):.4f}")
            table.add_row("Orphan Count", str(result.get("orphan_count", 0)))
            table.add_row("Confidence Avg", f"{result.get('confidence_avg', 0):.4f}")
            table.add_row("Cross-Layer %", f"{result.get('cross_layer_percentage', 0):.2f}%")
            table.add_row("Tag Coverage %", f"{result.get('tag_coverage_percentage', 0):.2f}%")
            table.add_row("Freshness %", f"{result.get('freshness_percentage', 0):.2f}%")
            table.add_row("Date", result.get("date", ""))

            console.print(table)
            console.print(f"\n[green]✓ Snapshot saved to Neo4j[/green]")

        manager.close()

    except Exception as e:
        handle_error(e, "taking snapshot")
        sys.exit(1)


@cli.command()
@click.pass_context
@click.option(
    "--rule",
    "-r",
    type=click.Choice(["bigquery-dbt", "bigquery-dataplex", "all"]),
    default="all",
    help="Resolution rule to run",
)
@click.option(
    "--dry-run",
    is_flag=True,
    help="Find matches but do not create SAME_AS relationships",
)
@click.option(
    "--output",
    "-o",
    type=click.Path(),
    help="Output results to JSON file",
)
def resolve(ctx: click.Context, rule: str, dry_run: bool, output: str) -> None:
    """Run entity resolution to create SAME_AS relationships."""
    import asyncio

    config_path = ctx.obj["config_path"]

    try:
        with console.status("[bold green]Initializing...", spinner="dots"):
            manager = PluginManager.from_yaml(config_path)
            manager.initialize()

        storage = manager.storage_adapter

        from knowledge_extraction.api.storage_async import AsyncNeo4jAdapter
        from knowledge_extraction.resolution.rules.factory import create_default_engine
        from knowledge_extraction.resolution.rules.bigquery_dbt import BigQueryDbtRule
        from knowledge_extraction.resolution.rules.bigquery_dataplex import BigQueryDataplexRule

        # Resolution engine uses `await storage.execute_query()` — needs async adapter
        async_storage = AsyncNeo4jAdapter(storage)

        if rule == "all":
            engine = create_default_engine(async_storage)
        elif rule == "bigquery-dbt":
            engine = BigQueryDbtRule().create_engine(async_storage)
        elif rule == "bigquery-dataplex":
            engine = BigQueryDataplexRule().create_engine(async_storage)

        console.print(
            f"[bold]Running entity resolution[/bold] (rule={rule}, dry_run={dry_run})"
        )

        result = asyncio.run(engine.resolve(dry_run=dry_run))

        # Display results
        result_table = Table(title="Resolution Results", box=box.ROUNDED)
        result_table.add_column("Metric", style="cyan")
        result_table.add_column("Value", justify="right", style="green")
        result_table.add_row("Entities processed", str(result.entities_processed))
        result_table.add_row("Pairs compared", str(result.pairs_compared))
        result_table.add_row("Matches found", str(result.matches_found))
        result_table.add_row("Auto-merged", str(result.auto_merged))
        result_table.add_row("Queued for review", str(result.queued_for_review))
        result_table.add_row("Dry run", str(dry_run))
        console.print(result_table)

        if result.errors:
            console.print(f"\n[yellow]Warnings: {len(result.errors)} errors during resolution[/yellow]")
            for error in result.errors:
                console.print(f"  [dim]{error}[/dim]")

        if output:
            result_dict = result.to_dict()
            result_dict["rule"] = rule
            result_dict["dry_run"] = dry_run

            with open(output, "w") as f:
                json.dump(result_dict, f, indent=2, default=str)

            console.print(f"\n[dim]Results saved to: {output}[/dim]")

        manager.close()

    except Exception as e:
        handle_error(e, "running entity resolution")
        sys.exit(1)


@cli.command()
@click.pass_context
@click.option(
    "--strategy",
    "-s",
    type=click.Choice(["co_occurrence", "all"]),
    default="all",
    help="Discovery strategy to run",
)
@click.option(
    "--min-confidence",
    type=float,
    default=0.5,
    help="Minimum confidence threshold",
)
@click.option(
    "--dry-run",
    is_flag=True,
    help="Discover relationships but do not persist them",
)
@click.option(
    "--output",
    "-o",
    type=click.Path(),
    help="Output results to JSON file",
)
@click.option(
    "--incremental",
    is_flag=True,
    help="Only discover relationships for entities added since --since date",
)
@click.option(
    "--since",
    type=click.DateTime(formats=["%Y-%m-%d", "%Y-%m-%dT%H:%M:%S"]),
    default=None,
    help="Start date for incremental discovery (requires --incremental)",
)
def discover(ctx: click.Context, strategy: str, min_confidence: float,
             dry_run: bool, output: str, incremental: bool, since) -> None:
    """Run relationship discovery to find implicit connections."""
    import asyncio

    config_path = ctx.obj["config_path"]

    try:
        with console.status("[bold green]Initializing...", spinner="dots"):
            manager = PluginManager.from_yaml(config_path)
            manager.initialize()

        storage = manager.storage_adapter

        from knowledge_extraction.discovery.engine import RelationshipDiscoveryEngine
        from knowledge_extraction.discovery.config import DiscoveryConfig
        from knowledge_extraction.discovery.strategies.co_occurrence import (
            CoOccurrenceStrategy,
        )
        from knowledge_extraction.discovery.collectors import SchemaCollector

        # Build enabled strategies list based on selection
        if strategy == "all":
            enabled_strategies = ["co_occurrence"]
        else:
            enabled_strategies = [strategy]

        config = DiscoveryConfig(
            min_confidence=min_confidence,
            enabled_strategies=enabled_strategies,
            dry_run=dry_run,
        )

        engine = RelationshipDiscoveryEngine(storage=storage, config=config)

        # Add the schema collector for entity data
        engine.add_collector(SchemaCollector(storage))

        # Add selected strategies
        strategy_map = {
            "co_occurrence": CoOccurrenceStrategy,
        }
        for name in enabled_strategies:
            engine.add_strategy(strategy_map[name]())

        console.print(
            f"[bold]Running relationship discovery[/bold] "
            f"(strategy={strategy}, min_confidence={min_confidence}, dry_run={dry_run})"
        )

        if incremental:
            if since is None:
                console.print("[red]--incremental requires --since DATE[/red]")
                sys.exit(1)
            console.print(f"[bold]Running incremental discovery since {since}[/bold]")
            result = asyncio.run(engine.discover_incremental(since=since, dry_run=dry_run))
        else:
            result = asyncio.run(engine.discover(dry_run=dry_run))

        # Display results
        result_table = Table(title="Discovery Results", box=box.ROUNDED)
        result_table.add_column("Metric", style="cyan")
        result_table.add_column("Value", justify="right", style="green")
        result_table.add_row("Entities analyzed", str(result.entities_analyzed))
        result_table.add_row("Events processed", str(result.events_processed))
        result_table.add_row("Relationships discovered", str(result.relationships_discovered))
        result_table.add_row("Relationships created", str(result.relationships_created))
        result_table.add_row("Relationships updated", str(result.relationships_updated))
        result_table.add_row("Relationships skipped", str(result.relationships_skipped))
        result_table.add_row("Dry run", str(dry_run))
        console.print(result_table)

        if result.discoveries_by_strategy:
            strategy_table = Table(title="By Strategy", box=box.SIMPLE)
            strategy_table.add_column("Strategy", style="cyan")
            strategy_table.add_column("Count", justify="right", style="green")
            for strat_name, count in result.discoveries_by_strategy.items():
                strategy_table.add_row(strat_name, str(count))
            console.print(strategy_table)

        if result.errors:
            console.print(f"\n[yellow]Warnings: {len(result.errors)} errors during discovery[/yellow]")
            for error in result.errors:
                console.print(f"  [dim]{error}[/dim]")

        if output:
            result_dict = result.to_dict()
            result_dict["strategy"] = strategy
            result_dict["min_confidence"] = min_confidence
            result_dict["dry_run"] = dry_run

            with open(output, "w") as f:
                json.dump(result_dict, f, indent=2, default=str)

            console.print(f"\n[dim]Results saved to: {output}[/dim]")

        manager.close()

    except Exception as e:
        handle_error(e, "running relationship discovery")
        sys.exit(1)


@cli.command("migrate-confidence")
@click.pass_context
@click.option(
    "--dry-run",
    is_flag=True,
    help="Show counts without making changes",
)
def migrate_confidence(ctx: click.Context, dry_run: bool) -> None:
    """Backfill confidence and last_verified on existing relationships."""
    config_path = ctx.obj["config_path"]

    try:
        with console.status("[bold green]Initializing...", spinner="dots"):
            manager = PluginManager.from_yaml(config_path)
            manager.initialize()

        storage = manager.storage_adapter

        migrations = [
            {
                "name": "Structural relationships (CONTAINS, HAS_COLUMN, PART_OF)",
                "query": """
                    MATCH ()-[r]->()
                    WHERE r.confidence IS NULL
                      AND type(r) IN ['CONTAINS', 'HAS_COLUMN', 'PART_OF']
                    SET r.confidence = 1.0,
                        r.last_verified = datetime()
                    RETURN count(r) as updated
                """,
                "dry_query": """
                    MATCH ()-[r]->()
                    WHERE r.confidence IS NULL
                      AND type(r) IN ['CONTAINS', 'HAS_COLUMN', 'PART_OF']
                    RETURN count(r) as count
                """,
            },
            {
                "name": "dbt lineage relationships",
                "query": """
                    MATCH (source:Entity)-[r]->()
                    WHERE r.confidence IS NULL
                      AND source.source_plugin = 'DbtExtractor'
                      AND type(r) IN ['DEPENDS_ON', 'SOURCES_FROM', 'DERIVED_FROM']
                    SET r.confidence = 0.95,
                        r.last_verified = datetime()
                    RETURN count(r) as updated
                """,
                "dry_query": """
                    MATCH (source:Entity)-[r]->()
                    WHERE r.confidence IS NULL
                      AND source.source_plugin = 'DbtExtractor'
                      AND type(r) IN ['DEPENDS_ON', 'SOURCES_FROM', 'DERIVED_FROM']
                    RETURN count(r) as count
                """,
            },
            {
                "name": "Source-plugin-specific relationships",
                "query": """
                    MATCH (source:Entity)-[r]->()
                    WHERE r.confidence IS NULL
                      AND source.source_plugin IS NOT NULL
                      AND NOT type(r) IN ['CONTAINS', 'HAS_COLUMN', 'PART_OF']
                    WITH r, source.source_plugin AS plugin
                    SET r.confidence = CASE plugin
                        WHEN 'BigQueryExtractor' THEN 0.99
                        WHEN 'DbtExtractor' THEN 0.95
                        WHEN 'DataformExtractor' THEN 0.95
                        WHEN 'DataplexCatalogExtractor' THEN 0.90
                        WHEN 'DataplexLineageExtractor' THEN 0.85
                        WHEN 'DataplexGlossaryExtractor' THEN 0.90
                        ELSE 0.80
                    END,
                        r.last_verified = datetime()
                    RETURN count(r) as updated
                """,
                "dry_query": """
                    MATCH (source:Entity)-[r]->()
                    WHERE r.confidence IS NULL
                      AND source.source_plugin IS NOT NULL
                      AND NOT type(r) IN ['CONTAINS', 'HAS_COLUMN', 'PART_OF']
                    RETURN count(r) as count
                """,
            },
            {
                "name": "All remaining relationships (default 0.80)",
                "query": """
                    MATCH ()-[r]->()
                    WHERE r.confidence IS NULL
                    SET r.confidence = 0.80,
                        r.last_verified = datetime()
                    RETURN count(r) as updated
                """,
                "dry_query": """
                    MATCH ()-[r]->()
                    WHERE r.confidence IS NULL
                    RETURN count(r) as count
                """,
            },
        ]

        title = "Confidence Migration" + (" (DRY RUN)" if dry_run else "")
        result_table = Table(title=title, box=box.ROUNDED)
        result_table.add_column("Migration Step", style="cyan")
        result_table.add_column("Affected", justify="right", style="green")

        total = 0
        for migration in migrations:
            if dry_run:
                records = storage.query(migration["dry_query"], {})
                count = records[0]["count"] if records else 0
                result_table.add_row(migration["name"], f"{count} relationships")
                total += count
            else:
                records = storage.query(migration["query"], {})
                updated = records[0]["updated"] if records else 0
                result_table.add_row(migration["name"], f"{updated} updated")
                total += updated

        console.print(result_table)

        if dry_run:
            console.print(f"\n[yellow]Dry run complete. {total} relationships would be updated. No changes made.[/yellow]")
        else:
            console.print(f"\n[green]Migration complete. {total} relationships updated.[/green]")

        manager.close()

    except Exception as e:
        handle_error(e, "migrating confidence scores")
        sys.exit(1)


@cli.command("ingest-usage")
@click.pass_context
@click.option(
    "--project-id",
    required=False,
    default=None,
    help="GCP project ID (reads from plugins.yaml if omitted)",
)
@click.option(
    "--location",
    default=None,
    help="BigQuery location (e.g., 'us', 'EU'). Reads from plugins.yaml if omitted.",
)
@click.option(
    "--lookback-days",
    type=int,
    default=90,
    help="Days of query history to analyze",
)
@click.option(
    "--min-co-occurrences",
    type=int,
    default=3,
    help="Minimum co-occurrences to create edge",
)
@click.option(
    "--include-datasets",
    multiple=True,
    help="Only scan queries referencing these datasets (repeatable, supports wildcards)",
)
@click.option(
    "--exclude-datasets",
    multiple=True,
    help="Skip queries referencing these datasets (repeatable, supports wildcards)",
)
@click.option(
    "--dry-run",
    is_flag=True,
    help="Analyze without creating edges",
)
@click.option(
    "--output",
    "-o",
    type=click.Path(path_type=Path),
    help="Output results to JSON file",
)
def ingest_usage(ctx, project_id, location, lookback_days,
                 min_co_occurrences, include_datasets, exclude_datasets,
                 dry_run, output):
    """
    Ingest BigQuery query usage via full SQL parsing.

    Queries INFORMATION_SCHEMA.JOBS, parses SQL with sqlglot to extract
    column-level JOIN conditions, and creates both QUERIED_TOGETHER
    (table co-occurrence) and JOINED_ON (column-to-column join path)
    relationships in the knowledge graph.
    """
    config_path = ctx.obj["config_path"]

    try:
        with console.status("[bold green]Initializing...", spinner="dots"):
            manager = PluginManager.from_yaml(config_path)
            manager.initialize()

        storage = manager.storage_adapter

        from knowledge_extraction.plugins.bigquery_usage.extractor import (
            BigQueryUsageExtractor,
            BigQueryUsageConfig,
        )

        if not project_id:
            # Try to read config from plugins.yaml
            usage_plugin = manager.plugins.get("BigQueryUsageExtractor")
            if usage_plugin:
                config = usage_plugin.config
                # Apply CLI overrides
                if location:
                    config.regions = [location]
                    config.region = location
                if lookback_days != 90:
                    config.window_days = lookback_days
                if min_co_occurrences != 3:
                    config.min_co_occurrence = min_co_occurrences
                    config.min_join_frequency = min_co_occurrences
                if include_datasets:
                    config.include_datasets = list(include_datasets)
                if exclude_datasets:
                    config.exclude_datasets = list(exclude_datasets)
                project_id = config.project_id
                location = location or config.region
            else:
                console.print("[red]No --project-id and no BigQueryUsageExtractor in plugins.yaml[/red]")
                sys.exit(1)
        else:
            config = BigQueryUsageConfig(
                project_id=project_id,
                region=location or "us",
                window_days=lookback_days,
                parse_query_text=True,
                create_co_occurrence_relationships=True,
                min_co_occurrence=min_co_occurrences,
                create_join_path_relationships=True,
                min_join_frequency=min_co_occurrences,
                include_datasets=list(include_datasets) if include_datasets else None,
                exclude_datasets=list(exclude_datasets),
            )

        extractor = BigQueryUsageExtractor(config=config)

        ds_info = ""
        if include_datasets:
            ds_info = f", include={list(include_datasets)}"
        if exclude_datasets:
            ds_info += f", exclude={list(exclude_datasets)}"
        console.print(
            f"[bold]Ingesting usage data (full SQL parsing)[/bold] "
            f"(project={project_id}, location={location}, "
            f"lookback_days={lookback_days}{ds_info}, dry_run={dry_run})"
        )

        with console.status("[bold green]Validating config & detecting permissions...", spinner="dots"):
            if not extractor.validate_config():
                console.print("[red]✗ Config validation failed[/red]")
                for err in extractor.errors:
                    console.print(f"  [red]{err}[/red]")
                sys.exit(1)

        tier = extractor.get_permission_tier()
        console.print(f"[green]✓ Permission tier: {tier.value if tier else 'unknown'}[/green]")

        # Iterate extraction batches
        entity_count = 0
        rel_count = 0
        joined_on_count = 0
        queried_together_count = 0

        with console.status("[bold green]Extracting usage from BigQuery...", spinner="dots"):
            for batch in extractor.extract():
                entity_count += len(batch.entities)
                rel_count += len(batch.relationships)

                # Count relationship types
                for rel in batch.relationships:
                    if rel.type == "JOINED_ON":
                        joined_on_count += 1
                    elif rel.type == "QUERIED_TOGETHER":
                        queried_together_count += 1

                if not dry_run:
                    storage.save_extraction_result(batch)

        # Display results
        result_table = Table(title="Usage Ingestion Results", box=box.ROUNDED)
        result_table.add_column("Metric", style="cyan")
        result_table.add_column("Value", justify="right", style="green")
        result_table.add_row("Permission tier", tier.value if tier else "unknown")
        result_table.add_row("Entities extracted", str(entity_count))
        result_table.add_row("Total relationships", str(rel_count))
        result_table.add_row("QUERIED_TOGETHER edges", str(queried_together_count))
        result_table.add_row("JOINED_ON edges", str(joined_on_count))
        result_table.add_row("Dry run", str(dry_run))
        console.print(result_table)

        summary = extractor.get_extraction_summary()

        if dry_run:
            console.print(
                f"\n[yellow]Dry run complete. "
                f"{queried_together_count} QUERIED_TOGETHER + "
                f"{joined_on_count} JOINED_ON edges would be created.[/yellow]"
            )
        else:
            console.print(
                f"\n[green]✓ Created {queried_together_count} QUERIED_TOGETHER "
                f"+ {joined_on_count} JOINED_ON edges[/green]"
            )

        if output:
            with open(output, "w") as f:
                json.dump(summary, f, indent=2, default=str)
            console.print(f"\n[dim]Results saved to: {output}[/dim]")

        manager.close()

    except Exception as e:
        handle_error(e, "ingesting usage data")
        sys.exit(1)


@cli.command()
@click.pass_context
@click.option(
    "--strategy",
    "-s",
    type=click.Choice(["usage", "tags", "vocabulary", "all"]),
    default="all",
    help="Enrichment strategy to run",
)
@click.option("--dry-run", is_flag=True, help="Show what would change without modifying graph")
@click.option("--force", is_flag=True, help="Re-enrich all entities regardless of freshness")
def enrich(ctx, strategy, dry_run, force):
    """
    Run graph enrichment strategies.

    Adds usage-based relationships and propagates tags to increase
    graph density and classification coverage.
    """
    config_path = ctx.obj["config_path"]

    try:
        with console.status("[bold green]Initializing...", spinner="dots"):
            manager = PluginManager.from_yaml(config_path)
            manager.initialize()

        storage = manager.storage_adapter

        console.print(
            f"[bold]Running enrichment[/bold] (strategy={strategy}, dry_run={dry_run})"
        )

        if strategy in ("tags", "all"):
            from knowledge_extraction.tags.column_pattern_tagger import ColumnPatternTagger
            from knowledge_extraction.tags.propagation import PropagationEngine

            # Step 1: Seed tags from column name patterns
            with console.status("[bold green]Scanning column patterns...", spinner="dots"):
                tagger = ColumnPatternTagger(storage)
                tags = tagger.scan_and_tag()

            if tags:
                console.print(f"[green]✓ Detected {len(tags)} tags from column patterns[/green]")

                # Step 2: Ingest detected tags
                prop_engine = PropagationEngine(storage)
                with console.status("[bold green]Ingesting tags...", spinner="dots"):
                    ingest_result = prop_engine.ingest_tags(tags)
                console.print(f"[green]✓ Ingested {ingest_result.tags_ingested} tags[/green]")
            else:
                console.print("[yellow]No new tags detected from column patterns[/yellow]")
                prop_engine = PropagationEngine(storage)

            # Step 3: Propagate tags along lineage
            with console.status("[bold green]Propagating tags...", spinner="dots"):
                result = prop_engine.propagate_all()

            console.print(f"[green]✓ Tag propagation: "
                          f"{result.tags_propagated} tags propagated, "
                          f"{result.entities_visited} entities visited[/green]")

        if strategy in ("vocabulary", "all"):
            import asyncio
            from knowledge_extraction.enrichment.vocabulary_enricher import VocabularyEnricher
            from knowledge_extraction.llm.providers.google import GoogleClient
            from knowledge_extraction.llm.models import LLMModel

            with console.status("[bold green]Initializing vocabulary enricher...", spinner="dots"):
                llm_client = GoogleClient()
                enricher = VocabularyEnricher(
                    storage=storage,
                    llm_client=llm_client,
                    model=LLMModel.GEMINI_FLASH_LITE,
                    skip_if_fresh=not force,
                )

            with console.status("[bold green]Enriching vocabulary...", spinner="dots"):
                vocab_result = asyncio.run(enricher.enrich_all(dry_run=dry_run, force=force))

            console.print(
                f"[green]✓ Vocabulary enrichment: "
                f"{vocab_result.tables_enriched} tables, "
                f"{vocab_result.columns_enriched} columns, "
                f"{vocab_result.total_aliases_generated} aliases, "
                f"{vocab_result.total_questions_generated} questions "
                f"({vocab_result.duration_seconds:.1f}s, "
                f"${vocab_result.total_cost_usd:.4f})[/green]"
            )

            if vocab_result.errors:
                for err in vocab_result.errors[:5]:
                    console.print(f"[yellow]  ⚠ {err}[/yellow]")

        if strategy in ("usage", "all"):
            console.print(
                "[yellow]Usage enrichment requires --project-id. "
                "Use 'ingest-usage' command directly.[/yellow]"
            )

        manager.close()

    except Exception as e:
        handle_error(e, "running enrichment")
        sys.exit(1)


@cli.command()
@click.pass_context
@click.option(
    "--process-feedback",
    is_flag=True,
    help="Process pending feedback to adjust confidence scores",
)
@click.option(
    "--detect-patterns",
    is_flag=True,
    help="Detect usage patterns (FOLLOWED_BY, IMPLICIT_FILTER)",
)
@click.option(
    "--all",
    "run_all",
    is_flag=True,
    help="Run all learning tasks",
)
def learn(ctx: click.Context, process_feedback: bool, detect_patterns: bool, run_all: bool) -> None:
    """Process feedback and detect patterns to improve the graph."""
    import asyncio

    if not (process_feedback or detect_patterns or run_all):
        console.print("[yellow]No learning task specified. Use --process-feedback, --detect-patterns, or --all[/yellow]")
        return

    config_path = ctx.obj["config_path"]

    try:
        with console.status("[bold green]Initializing...", spinner="dots"):
            manager = PluginManager.from_yaml(config_path)
            manager.initialize()

        storage = manager.storage_adapter

        if process_feedback or run_all:
            from knowledge_extraction.learning.confidence_adjuster import ConfidenceAdjuster

            console.print("[bold]Processing pending feedback...[/bold]")
            adjuster = ConfidenceAdjuster(storage)
            result = asyncio.run(adjuster.process_pending_feedback())

            result_table = Table(title="Feedback Processing", box=box.ROUNDED)
            result_table.add_column("Metric", style="cyan")
            result_table.add_column("Value", justify="right", style="green")
            result_table.add_row("Feedback processed", str(result.processed))
            result_table.add_row("Confidences adjusted", str(result.adjusted))
            result_table.add_row("Errors", str(len(result.errors)))
            console.print(result_table)

        if detect_patterns or run_all:
            from knowledge_extraction.learning.pattern_detector import PatternDetector

            console.print("[bold]Detecting usage patterns...[/bold]")
            detector = PatternDetector(storage)
            result = asyncio.run(detector.detect_and_create_patterns())

            result_table = Table(title="Pattern Detection", box=box.ROUNDED)
            result_table.add_column("Metric", style="cyan")
            result_table.add_column("Value", justify="right", style="green")
            result_table.add_row("FOLLOWED_BY created", str(result.followed_by_created))
            result_table.add_row("IMPLICIT_FILTER created", str(result.implicit_filters_created))
            console.print(result_table)

        manager.close()

    except Exception as e:
        handle_error(e, "running learning tasks")
        sys.exit(1)


def main() -> None:
    """Main entry point for the CLI."""
    cli(obj={})


if __name__ == "__main__":
    main()
