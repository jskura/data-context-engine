#!/usr/bin/env python3
"""
Demo Graph Verification Script

Verifies that the knowledge graph has been populated correctly with demo data.
Checks entity counts, relationship counts, and cross-layer connections.

Usage:
    # Basic verification
    python demo/scripts/verify_demo_graph.py

    # Verbose output with all details
    python demo/scripts/verify_demo_graph.py --verbose

    # Generate JSON report
    python demo/scripts/verify_demo_graph.py --output report.json

    # Check against specific expected counts
    python demo/scripts/verify_demo_graph.py --config config/plugins_demo.yaml

    # Quick health check
    python demo/scripts/verify_demo_graph.py --quick
"""

import argparse
import json
import os
import sys
from dataclasses import dataclass, field, asdict
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import yaml

# Add project root to path
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from knowledge_extraction.core.storage_adapter import StorageConfig
from knowledge_extraction.storage.neo4j_adapter import Neo4jAdapter
from knowledge_extraction.utils.logging import get_logger, setup_logging


@dataclass
class VerificationCheck:
    """Result of a single verification check."""
    name: str
    description: str
    passed: bool
    expected: Any = None
    actual: Any = None
    threshold: Optional[float] = None
    details: Optional[str] = None


@dataclass
class LayerStats:
    """Statistics for a graph layer."""
    name: str
    entity_count: int = 0
    entity_types: Dict[str, int] = field(default_factory=dict)
    intra_layer_relationships: int = 0
    cross_layer_relationships: int = 0
    health_score: float = 0.0


@dataclass
class VerificationReport:
    """Complete verification report."""
    timestamp: datetime
    neo4j_uri: str
    neo4j_database: str
    checks: List[VerificationCheck] = field(default_factory=list)
    entity_counts: Dict[str, int] = field(default_factory=dict)
    relationship_counts: Dict[str, int] = field(default_factory=dict)
    layer_stats: Dict[str, LayerStats] = field(default_factory=dict)
    total_entities: int = 0
    total_relationships: int = 0
    passed_checks: int = 0
    failed_checks: int = 0
    overall_pass: bool = False
    errors: List[str] = field(default_factory=list)


class DemoGraphVerifier:
    """
    Verifies the demo knowledge graph against expected criteria.

    Checks:
    - Entity counts by type
    - Relationship counts by type
    - Cross-layer connections
    - Layer coverage
    - Data quality indicators
    """

    # Default expected counts (minimum thresholds)
    DEFAULT_EXPECTED = {
        # Physical Layer
        "dataset": 2,
        "table": 6,
        "column": 40,  # Minimum columns

        # Logical Layer
        "dbt_model": 10,
        "dbt_source": 5,
        "dbt_test": 10,

        # Business Layer
        "glossary": 1,
        "glossary_category": 5,
        "glossary_term": 8,

        # Totals
        "total_entities": 100,  # Minimum threshold
        "total_relationships": 150,  # Minimum threshold
    }

    # Layer classification
    LAYER_MAPPING = {
        "physical": ["dataset", "table", "view", "column", "gcs_bucket", "gcs_file"],
        "logical": ["dbt_model", "dbt_source", "dbt_seed", "dbt_snapshot", "dbt_test",
                   "dbt_macro", "dbt_exposure", "dataform_table", "dataform_assertion"],
        "semantic": ["semantic_model", "dimension", "measure", "dbt_metric"],
        "business": ["glossary", "glossary_category", "glossary_term", "policy"],
        "catalog": ["entry_group", "catalog_entry", "aspect", "tag", "tag_template"],
        "lineage": ["process", "run", "lineage_event", "job", "query", "pipeline"],
    }

    def __init__(
        self,
        neo4j_uri: str = None,
        neo4j_user: str = None,
        neo4j_password: str = None,
        neo4j_database: str = None,
        config_path: Optional[str] = None,
        verbose: bool = False,
    ):
        """Initialize the verifier."""
        self.neo4j_uri = neo4j_uri or os.environ.get("NEO4J_URI", "bolt://localhost:7687")
        self.neo4j_user = neo4j_user or os.environ.get("NEO4J_USER", "neo4j")
        self.neo4j_password = neo4j_password or os.environ.get("NEO4J_PASSWORD")
        self.neo4j_database = neo4j_database or os.environ.get("NEO4J_DATABASE", "neo4j")
        self.config_path = config_path
        self.verbose = verbose

        self.adapter: Optional[Neo4jAdapter] = None
        self.expected_counts: Dict[str, int] = dict(self.DEFAULT_EXPECTED)
        self.logger = get_logger(__name__)

        if config_path:
            self._load_expected_counts(config_path)

    def _load_expected_counts(self, config_path: str) -> None:
        """Load expected counts from configuration file."""
        config_file = Path(PROJECT_ROOT) / config_path
        if not config_file.exists():
            self.logger.warning(f"Config file not found: {config_file}")
            return

        with open(config_file, "r") as f:
            config = yaml.safe_load(f)

        if "expected_counts" in config:
            self.expected_counts.update(config["expected_counts"])

    def connect(self) -> None:
        """Connect to Neo4j."""
        if not self.neo4j_password:
            raise ValueError("NEO4J_PASSWORD environment variable not set")

        config = StorageConfig(
            uri=self.neo4j_uri,
            username=self.neo4j_user,
            password=self.neo4j_password,
            database=self.neo4j_database,
        )

        self.adapter = Neo4jAdapter(config)
        self.adapter.connect()
        self.logger.info(f"Connected to Neo4j at {self.neo4j_uri}")

    def close(self) -> None:
        """Close Neo4j connection."""
        if self.adapter:
            self.adapter.close()

    def verify(self) -> VerificationReport:
        """Run all verification checks and return a report."""
        report = VerificationReport(
            timestamp=datetime.now(),
            neo4j_uri=self.neo4j_uri,
            neo4j_database=self.neo4j_database,
        )

        try:
            self.connect()

            # Gather statistics
            self._gather_entity_counts(report)
            self._gather_relationship_counts(report)
            self._gather_layer_stats(report)

            # Run verification checks
            self._check_minimum_entities(report)
            self._check_minimum_relationships(report)
            self._check_layer_coverage(report)
            self._check_cross_layer_connections(report)
            self._check_lineage_depth(report)
            self._check_data_quality(report)

            # Calculate summary
            report.passed_checks = sum(1 for c in report.checks if c.passed)
            report.failed_checks = sum(1 for c in report.checks if not c.passed)
            report.overall_pass = report.failed_checks == 0

        except Exception as e:
            report.errors.append(str(e))
            self.logger.error(f"Verification failed: {e}", exc_info=True)

        finally:
            self.close()

        return report

    def _run_query(self, query: str, params: Dict = None) -> List[Dict]:
        """Run a Cypher query and return results."""
        with self.adapter._driver.session(database=self.neo4j_database) as session:
            result = session.run(query, params or {})
            return [dict(record) for record in result]

    def _gather_entity_counts(self, report: VerificationReport) -> None:
        """Gather entity counts by type."""
        query = """
        MATCH (n)
        WHERE n.entity_type IS NOT NULL
        RETURN n.entity_type AS type, count(*) AS count
        ORDER BY count DESC
        """

        results = self._run_query(query)
        for row in results:
            entity_type = row["type"]
            count = row["count"]
            report.entity_counts[entity_type] = count
            report.total_entities += count

        if self.verbose:
            self.logger.info(f"Found {report.total_entities} total entities")
            for etype, count in report.entity_counts.items():
                self.logger.info(f"  {etype}: {count}")

    def _gather_relationship_counts(self, report: VerificationReport) -> None:
        """Gather relationship counts by type."""
        query = """
        MATCH ()-[r]->()
        RETURN type(r) AS type, count(*) AS count
        ORDER BY count DESC
        """

        results = self._run_query(query)
        for row in results:
            rel_type = row["type"]
            count = row["count"]
            report.relationship_counts[rel_type] = count
            report.total_relationships += count

        if self.verbose:
            self.logger.info(f"Found {report.total_relationships} total relationships")
            for rtype, count in report.relationship_counts.items():
                self.logger.info(f"  {rtype}: {count}")

    def _gather_layer_stats(self, report: VerificationReport) -> None:
        """Gather statistics per layer."""
        for layer_name, entity_types in self.LAYER_MAPPING.items():
            layer = LayerStats(name=layer_name)

            # Count entities in this layer
            for etype in entity_types:
                if etype in report.entity_counts:
                    count = report.entity_counts[etype]
                    layer.entity_count += count
                    layer.entity_types[etype] = count

            # Calculate health score (based on expected vs actual)
            if layer.entity_count > 0:
                # Simple health calculation: presence of expected types
                expected_types = [t for t in entity_types if t in self.expected_counts]
                present_types = [t for t in expected_types if t in layer.entity_types]
                layer.health_score = len(present_types) / max(len(expected_types), 1) * 100

            report.layer_stats[layer_name] = layer

    def _check_minimum_entities(self, report: VerificationReport) -> None:
        """Check minimum entity counts."""
        # Check total entities
        report.checks.append(VerificationCheck(
            name="minimum_total_entities",
            description="Total entities meet minimum threshold",
            passed=report.total_entities >= self.expected_counts.get("total_entities", 100),
            expected=self.expected_counts.get("total_entities", 100),
            actual=report.total_entities,
        ))

        # Check specific entity types
        for entity_type, min_count in self.expected_counts.items():
            if entity_type in ["total_entities", "total_relationships"]:
                continue

            actual = report.entity_counts.get(entity_type, 0)
            report.checks.append(VerificationCheck(
                name=f"entity_count_{entity_type}",
                description=f"{entity_type} count meets minimum",
                passed=actual >= min_count,
                expected=min_count,
                actual=actual,
            ))

    def _check_minimum_relationships(self, report: VerificationReport) -> None:
        """Check minimum relationship counts."""
        report.checks.append(VerificationCheck(
            name="minimum_total_relationships",
            description="Total relationships meet minimum threshold",
            passed=report.total_relationships >= self.expected_counts.get("total_relationships", 150),
            expected=self.expected_counts.get("total_relationships", 150),
            actual=report.total_relationships,
        ))

        # Check for key relationship types
        key_relationships = ["CONTAINS", "HAS_COLUMN", "DEPENDS_ON", "SOURCES_FROM"]
        for rel_type in key_relationships:
            actual = report.relationship_counts.get(rel_type, 0)
            report.checks.append(VerificationCheck(
                name=f"relationship_exists_{rel_type}",
                description=f"{rel_type} relationships exist",
                passed=actual > 0,
                expected=">0",
                actual=actual,
            ))

    def _check_layer_coverage(self, report: VerificationReport) -> None:
        """Check that key layers are represented."""
        required_layers = ["physical", "logical", "business"]

        for layer_name in required_layers:
            layer = report.layer_stats.get(layer_name)
            passed = layer is not None and layer.entity_count > 0

            report.checks.append(VerificationCheck(
                name=f"layer_coverage_{layer_name}",
                description=f"{layer_name.title()} layer has entities",
                passed=passed,
                expected=">0",
                actual=layer.entity_count if layer else 0,
            ))

    def _check_cross_layer_connections(self, report: VerificationReport) -> None:
        """Check that cross-layer relationships exist."""

        # BigQuery tables sourced by dbt models
        query1 = """
        MATCH (dbt)-[:SOURCES_FROM]->(bq)
        WHERE dbt.entity_type = 'dbt_model' OR dbt.entity_type = 'dbt_source'
        RETURN count(*) AS count
        """
        result1 = self._run_query(query1)
        bq_to_dbt = result1[0]["count"] if result1 else 0

        report.checks.append(VerificationCheck(
            name="cross_layer_bigquery_to_dbt",
            description="BigQuery tables linked to dbt models",
            passed=bq_to_dbt > 0,
            expected=">0",
            actual=bq_to_dbt,
        ))

        # dbt model dependencies
        query2 = """
        MATCH (m1:Entity)-[:DEPENDS_ON]->(m2:Entity)
        WHERE m1.entity_type = 'dbt_model' AND m2.entity_type IN ['dbt_model', 'dbt_source']
        RETURN count(*) AS count
        """
        result2 = self._run_query(query2)
        dbt_deps = result2[0]["count"] if result2 else 0

        report.checks.append(VerificationCheck(
            name="cross_layer_dbt_dependencies",
            description="dbt model dependencies exist",
            passed=dbt_deps > 0,
            expected=">0",
            actual=dbt_deps,
        ))

        # Glossary terms applied to assets
        query3 = """
        MATCH (term:Entity)-[:APPLIES_TO|DEFINES]->(asset:Entity)
        WHERE term.entity_type = 'glossary_term'
        RETURN count(*) AS count
        """
        result3 = self._run_query(query3)
        glossary_mappings = result3[0]["count"] if result3 else 0

        report.checks.append(VerificationCheck(
            name="cross_layer_glossary_to_assets",
            description="Glossary terms linked to assets",
            passed=glossary_mappings > 0,
            expected=">0",
            actual=glossary_mappings,
            details="Terms should be mapped to tables, columns, or models",
        ))

    def _check_lineage_depth(self, report: VerificationReport) -> None:
        """Check that lineage has sufficient depth."""
        query = """
        MATCH path = (src:Entity)-[:DEPENDS_ON|SOURCES_FROM|DERIVED_FROM*1..5]->(tgt:Entity)
        RETURN max(length(path)) AS max_depth, count(*) AS total_paths
        """

        results = self._run_query(query)
        if results:
            max_depth = results[0].get("max_depth", 0) or 0
            total_paths = results[0].get("total_paths", 0) or 0
        else:
            max_depth = 0
            total_paths = 0

        report.checks.append(VerificationCheck(
            name="lineage_depth",
            description="Lineage depth reaches at least 3 hops",
            passed=max_depth >= 3,
            expected=">=3",
            actual=max_depth,
            details=f"Found {total_paths} lineage paths",
        ))

    def _check_data_quality(self, report: VerificationReport) -> None:
        """Check data quality indicators."""

        # Check for entities with names
        query1 = """
        MATCH (n:Entity)
        WHERE n.name IS NOT NULL AND n.name <> ''
        RETURN count(*) AS with_name
        """
        result1 = self._run_query(query1)
        entities_with_name = result1[0]["with_name"] if result1 else 0

        pct_with_name = (entities_with_name / max(report.total_entities, 1)) * 100

        report.checks.append(VerificationCheck(
            name="data_quality_names",
            description="At least 90% of entities have names",
            passed=pct_with_name >= 90,
            expected=">=90%",
            actual=f"{pct_with_name:.1f}%",
            threshold=90.0,
        ))

        # Check for orphaned entities (no relationships)
        query2 = """
        MATCH (n:Entity)
        WHERE NOT (n)--()
        RETURN count(*) AS orphans
        """
        result2 = self._run_query(query2)
        orphans = result2[0]["orphans"] if result2 else 0

        pct_orphans = (orphans / max(report.total_entities, 1)) * 100

        report.checks.append(VerificationCheck(
            name="data_quality_orphans",
            description="Less than 10% orphaned entities",
            passed=pct_orphans < 10,
            expected="<10%",
            actual=f"{pct_orphans:.1f}% ({orphans} entities)",
            threshold=10.0,
        ))


def print_report(report: VerificationReport, verbose: bool = False) -> None:
    """Print a formatted verification report."""
    print("\n" + "=" * 70)
    print("DEMO GRAPH VERIFICATION REPORT")
    print("=" * 70)

    print(f"\nTimestamp: {report.timestamp.isoformat()}")
    print(f"Neo4j URI: {report.neo4j_uri}")
    print(f"Database: {report.neo4j_database}")

    print("\n" + "-" * 70)
    print("SUMMARY")
    print("-" * 70)
    print(f"Total Entities:      {report.total_entities}")
    print(f"Total Relationships: {report.total_relationships}")
    print(f"Checks Passed:       {report.passed_checks}/{len(report.checks)}")
    print(f"Overall Status:      {'PASS' if report.overall_pass else 'FAIL'}")

    if report.errors:
        print("\nErrors:")
        for error in report.errors:
            print(f"  - {error}")

    print("\n" + "-" * 70)
    print("ENTITY COUNTS BY TYPE")
    print("-" * 70)
    for etype, count in sorted(report.entity_counts.items(), key=lambda x: -x[1]):
        print(f"  {etype:30} {count:>6}")

    print("\n" + "-" * 70)
    print("RELATIONSHIP COUNTS BY TYPE")
    print("-" * 70)
    for rtype, count in sorted(report.relationship_counts.items(), key=lambda x: -x[1]):
        print(f"  {rtype:30} {count:>6}")

    print("\n" + "-" * 70)
    print("LAYER STATISTICS")
    print("-" * 70)
    for layer_name, stats in report.layer_stats.items():
        if stats.entity_count > 0:
            print(f"\n{layer_name.upper()} LAYER:")
            print(f"  Total Entities: {stats.entity_count}")
            print(f"  Health Score:   {stats.health_score:.0f}%")
            if verbose and stats.entity_types:
                print("  Entity Types:")
                for etype, count in stats.entity_types.items():
                    print(f"    - {etype}: {count}")

    print("\n" + "-" * 70)
    print("VERIFICATION CHECKS")
    print("-" * 70)

    for check in report.checks:
        status = "PASS" if check.passed else "FAIL"
        status_color = "" if check.passed else ""

        print(f"\n[{status}] {check.name}")
        print(f"      Description: {check.description}")
        print(f"      Expected: {check.expected}, Actual: {check.actual}")
        if check.details:
            print(f"      Details: {check.details}")

    print("\n" + "=" * 70)
    if report.overall_pass:
        print("VERIFICATION PASSED - Graph is ready for demo")
    else:
        print("VERIFICATION FAILED - Some checks did not pass")
    print("=" * 70 + "\n")


def save_report(report: VerificationReport, output_path: str) -> None:
    """Save report as JSON."""

    def serialize(obj):
        if isinstance(obj, datetime):
            return obj.isoformat()
        if isinstance(obj, LayerStats):
            return asdict(obj)
        if isinstance(obj, VerificationCheck):
            return asdict(obj)
        return str(obj)

    report_dict = {
        "timestamp": report.timestamp.isoformat(),
        "neo4j_uri": report.neo4j_uri,
        "neo4j_database": report.neo4j_database,
        "total_entities": report.total_entities,
        "total_relationships": report.total_relationships,
        "passed_checks": report.passed_checks,
        "failed_checks": report.failed_checks,
        "overall_pass": report.overall_pass,
        "entity_counts": report.entity_counts,
        "relationship_counts": report.relationship_counts,
        "layer_stats": {k: asdict(v) for k, v in report.layer_stats.items()},
        "checks": [asdict(c) for c in report.checks],
        "errors": report.errors,
    }

    with open(output_path, "w") as f:
        json.dump(report_dict, f, indent=2, default=serialize)

    print(f"Report saved to: {output_path}")


def quick_check() -> bool:
    """Run a quick health check and return pass/fail."""
    print("Running quick health check...")

    try:
        verifier = DemoGraphVerifier()
        verifier.connect()

        # Just check if we have any data
        query = "MATCH (n) RETURN count(*) AS total"
        results = verifier._run_query(query)
        total = results[0]["total"] if results else 0

        verifier.close()

        if total > 0:
            print(f"Health check PASSED: {total} entities in graph")
            return True
        else:
            print("Health check FAILED: Graph is empty")
            return False

    except Exception as e:
        print(f"Health check FAILED: {e}")
        return False


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Verify demo knowledge graph",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )

    parser.add_argument(
        "--config", "-c",
        default="config/plugins_demo.yaml",
        help="Path to configuration YAML file (for expected counts)",
    )
    parser.add_argument(
        "--output", "-o",
        help="Output path for JSON report",
    )
    parser.add_argument(
        "--verbose", "-v",
        action="store_true",
        help="Enable verbose output",
    )
    parser.add_argument(
        "--quick", "-q",
        action="store_true",
        help="Run quick health check only",
    )

    args = parser.parse_args()

    # Setup logging
    setup_logging(level="DEBUG" if args.verbose else "INFO")

    if args.quick:
        success = quick_check()
        sys.exit(0 if success else 1)

    verifier = DemoGraphVerifier(
        config_path=args.config,
        verbose=args.verbose,
    )

    report = verifier.verify()

    print_report(report, verbose=args.verbose)

    if args.output:
        save_report(report, args.output)

    # Exit with error code if verification failed
    sys.exit(0 if report.overall_pass else 1)


if __name__ == "__main__":
    main()
