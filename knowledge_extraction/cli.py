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
        storage = manager._storage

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


def main() -> None:
    """Main entry point for the CLI."""
    cli(obj={})


if __name__ == "__main__":
    main()
