#!/usr/bin/env python3
"""
Demo Data Extraction Orchestrator

Orchestrates the extraction of demo data from all configured sources
(BigQuery, dbt, Dataplex Glossary) into the Neo4j knowledge graph.

Usage:
    # Run with real GCP credentials
    python demo/scripts/run_demo_extraction.py

    # Run with custom config
    python demo/scripts/run_demo_extraction.py --config config/plugins_demo.yaml

    # Run in mock mode (no GCP required)
    python demo/scripts/run_demo_extraction.py --mock

    # Run specific extractors only
    python demo/scripts/run_demo_extraction.py --extractors bigquery,dbt

    # Dry run (don't persist to Neo4j)
    python demo/scripts/run_demo_extraction.py --dry-run

    # Verbose output
    python demo/scripts/run_demo_extraction.py --verbose
"""

import argparse
import logging
import os
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import yaml
from dotenv import load_dotenv

# Add project root to path
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

# Load environment variables from .env file
load_dotenv(PROJECT_ROOT / ".env")

from knowledge_extraction.core.models import ExtractedEntity, ExtractedRelationship, EntityType
from knowledge_extraction.core.storage_adapter import StorageConfig
from knowledge_extraction.storage.neo4j_adapter import Neo4jAdapter
from knowledge_extraction.utils.logging import get_logger, setup_logging

# Optional: Try to import extractors (may fail if dependencies missing)
try:
    from knowledge_extraction.plugins import (
        BigQueryExtractor,
        BigQueryExtractorConfig,
        DbtExtractor,
        DbtExtractorConfig,
        DataplexGlossaryExtractor,
        DataplexGlossaryExtractorConfig,
    )
    EXTRACTORS_AVAILABLE = True
except ImportError as e:
    EXTRACTORS_AVAILABLE = False
    IMPORT_ERROR = str(e)


@dataclass
class ExtractionStats:
    """Statistics for an extraction run."""
    extractor_name: str
    entities_extracted: int = 0
    relationships_extracted: int = 0
    entities_persisted: int = 0
    relationships_persisted: int = 0
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    duration_seconds: float = 0.0
    entity_types: Dict[str, int] = field(default_factory=dict)
    relationship_types: Dict[str, int] = field(default_factory=dict)


@dataclass
class ExtractionResult:
    """Result of the full extraction run."""
    start_time: datetime
    end_time: datetime
    config_file: str
    mock_mode: bool
    dry_run: bool
    extractor_stats: List[ExtractionStats] = field(default_factory=list)
    total_entities: int = 0
    total_relationships: int = 0
    success: bool = True
    error_message: Optional[str] = None


class DemoExtractionOrchestrator:
    """
    Orchestrates extraction from multiple sources for the demo environment.

    Features:
    - Loads configuration from YAML
    - Runs extractors sequentially or in parallel
    - Handles errors gracefully (continues on failure)
    - Reports detailed statistics
    - Supports mock mode for testing
    """

    def __init__(
        self,
        config_path: str = "config/plugins_demo.yaml",
        mock_mode: bool = False,
        dry_run: bool = False,
        verbose: bool = False,
        extractors_filter: Optional[List[str]] = None,
    ):
        """
        Initialize the orchestrator.

        Args:
            config_path: Path to configuration YAML file
            mock_mode: If True, generate mock data instead of real extraction
            dry_run: If True, don't persist to Neo4j
            verbose: If True, enable debug logging
            extractors_filter: List of extractor names to run (None = all enabled)
        """
        self.config_path = config_path
        self.mock_mode = mock_mode
        self.dry_run = dry_run
        self.verbose = verbose
        self.extractors_filter = extractors_filter

        self.config: Dict[str, Any] = {}
        self.storage_adapter: Optional[Neo4jAdapter] = None
        self.logger = get_logger(__name__)

        # Setup logging
        log_level = "DEBUG" if verbose else "INFO"
        setup_logging(level=log_level)

    def load_config(self) -> Dict[str, Any]:
        """Load and validate configuration from YAML file."""
        config_file = Path(PROJECT_ROOT) / self.config_path

        if not config_file.exists():
            raise FileNotFoundError(f"Configuration file not found: {config_file}")

        self.logger.info(f"Loading configuration from {config_file}")

        with open(config_file, "r") as f:
            config_text = f.read()

        # Substitute environment variables
        config_text = self._substitute_env_vars(config_text)

        self.config = yaml.safe_load(config_text)
        return self.config

    def _substitute_env_vars(self, text: str) -> str:
        """Substitute ${VAR:-default} patterns with environment variables."""
        import re

        def replace_var(match):
            var_expr = match.group(1)
            if ":-" in var_expr:
                var_name, default = var_expr.split(":-", 1)
            else:
                var_name, default = var_expr, ""
            return os.environ.get(var_name, default)

        return re.sub(r'\$\{([^}]+)\}', replace_var, text)

    def initialize_storage(self) -> None:
        """Initialize connection to Neo4j storage."""
        if self.dry_run:
            self.logger.info("Dry run mode - skipping Neo4j connection")
            return

        storage_config = self.config.get("storage", {})

        # Check for password
        password = storage_config.get("password")
        if not password:
            raise ValueError(
                "NEO4J_PASSWORD environment variable not set. "
                "Please set it or configure storage.password in the config file."
            )
        # Ensure password is a string (YAML might parse numeric passwords as ints)
        password = str(password)

        config = StorageConfig(
            uri=storage_config.get("uri", "bolt://localhost:7687"),
            username=storage_config.get("user", "neo4j"),
            password=password,
            database=storage_config.get("database", "neo4j"),
            max_connection_pool_size=storage_config.get("pool_size", 10),
            encrypted=storage_config.get("encrypted", False),
        )

        self.storage_adapter = Neo4jAdapter(config)
        self.storage_adapter.connect()
        self.logger.info("Connected to Neo4j")

    def run_extraction(self) -> ExtractionResult:
        """
        Run the full extraction pipeline.

        Returns:
            ExtractionResult with statistics and status
        """
        result = ExtractionResult(
            start_time=datetime.now(),
            end_time=datetime.now(),  # Will be updated
            config_file=self.config_path,
            mock_mode=self.mock_mode,
            dry_run=self.dry_run,
        )

        try:
            # Load configuration
            self.load_config()

            # Initialize storage (unless dry run)
            if not self.dry_run:
                self.initialize_storage()

            # Get enabled plugins
            plugins = self.config.get("plugins", [])
            enabled_plugins = [p for p in plugins if p.get("enabled", False)]

            # Filter by requested extractors
            if self.extractors_filter:
                filter_names = [n.lower() for n in self.extractors_filter]
                enabled_plugins = [
                    p for p in enabled_plugins
                    if p.get("name", "").lower().replace("extractor", "") in filter_names
                    or p.get("name", "").lower() in filter_names
                ]

            self.logger.info(f"Running {len(enabled_plugins)} extractors")

            # Run each extractor
            for plugin_config in enabled_plugins:
                stats = self._run_extractor(plugin_config)
                result.extractor_stats.append(stats)
                result.total_entities += stats.entities_persisted
                result.total_relationships += stats.relationships_persisted

            result.success = True

        except Exception as e:
            result.success = False
            result.error_message = str(e)
            self.logger.error(f"Extraction failed: {e}", exc_info=True)

        finally:
            # Cleanup
            if self.storage_adapter:
                self.storage_adapter.close()

            result.end_time = datetime.now()

        return result

    def _run_extractor(self, plugin_config: Dict[str, Any]) -> ExtractionStats:
        """Run a single extractor and return statistics."""
        name = plugin_config.get("name", "Unknown")
        stats = ExtractionStats(extractor_name=name)
        start_time = time.time()

        self.logger.info(f"Starting extractor: {name}")

        try:
            if self.mock_mode:
                stats = self._run_mock_extractor(name, plugin_config)
            else:
                stats = self._run_real_extractor(name, plugin_config)

        except Exception as e:
            stats.errors.append(str(e))
            self.logger.error(f"Extractor {name} failed: {e}", exc_info=True)

        stats.duration_seconds = time.time() - start_time
        self.logger.info(
            f"Completed {name}: {stats.entities_extracted} entities, "
            f"{stats.relationships_extracted} relationships in {stats.duration_seconds:.2f}s"
        )

        return stats

    def _run_real_extractor(
        self, name: str, plugin_config: Dict[str, Any]
    ) -> ExtractionStats:
        """Run a real extractor against GCP services."""
        stats = ExtractionStats(extractor_name=name)

        if not EXTRACTORS_AVAILABLE:
            stats.errors.append(f"Extractors not available: {IMPORT_ERROR}")
            return stats

        config = plugin_config.get("config", {})

        # Create extractor based on name
        extractor = None
        if "BigQuery" in name:
            extractor = self._create_bigquery_extractor(config)
        elif "Dbt" in name:
            extractor = self._create_dbt_extractor(config)
        elif "Glossary" in name:
            extractor = self._create_glossary_extractor(config)
        else:
            stats.warnings.append(f"Unknown extractor type: {name}")
            return stats

        if extractor is None:
            stats.errors.append(f"Failed to create extractor: {name}")
            return stats

        # Validate/connect extractor (initializes clients)
        try:
            if not extractor.validate_config():
                stats.errors.append(f"Extractor {name} configuration validation failed")
                return stats
        except Exception as e:
            stats.errors.append(f"Extractor {name} validation failed: {str(e)}")
            self.logger.error(f"Validation failed for {name}: {e}", exc_info=True)
            return stats

        # Extract entities and relationships
        entities = []
        relationships = []

        try:
            self.logger.info(f"Extracting from {name}")
            for result in extractor.extract():
                # Collect entities
                for entity in result.entities:
                    entities.append(entity)
                    # Handle both old (entity_type) and new (type) model fields
                    entity_type = getattr(entity, 'type', None) or str(getattr(entity, 'entity_type', 'unknown'))
                    if hasattr(entity_type, 'value'):
                        entity_type = entity_type.value
                    stats.entity_types[entity_type] = stats.entity_types.get(entity_type, 0) + 1
                    stats.entities_extracted += 1

                # Collect relationships
                for rel in result.relationships:
                    relationships.append(rel)
                    # Handle both old (relationship_type) and new (type) model fields
                    rel_type = getattr(rel, 'type', None) or str(getattr(rel, 'relationship_type', 'UNKNOWN'))
                    if hasattr(rel_type, 'value'):
                        rel_type = rel_type.value
                    stats.relationship_types[rel_type] = stats.relationship_types.get(rel_type, 0) + 1
                    stats.relationships_extracted += 1

        except Exception as e:
            stats.errors.append(f"Extraction error: {str(e)}")
            self.logger.error(f"Extraction error in {name}: {e}", exc_info=True)

        # Persist to Neo4j (unless dry run)
        if not self.dry_run and self.storage_adapter:
            stats = self._persist_to_graph(stats, entities, relationships)

        return stats

    def _create_bigquery_extractor(self, config: Dict[str, Any]):
        """Create BigQuery extractor."""
        from knowledge_extraction.plugins import BigQueryExtractor, BigQueryExtractorConfig, AuthenticationMethod

        extractor_config = BigQueryExtractorConfig(
            project_id=config.get("project_id", ""),
            auth_method=AuthenticationMethod.ADC,
            datasets=config.get("datasets"),
            extract_column_metadata=config.get("extract_columns", True),
            detect_pii=config.get("detect_pii", True),
            batch_size=config.get("batch_size", 100),
        )
        return BigQueryExtractor(extractor_config)

    def _create_dbt_extractor(self, config: Dict[str, Any]):
        """Create dbt extractor."""
        from knowledge_extraction.plugins import DbtExtractor, DbtExtractorConfig

        project_dir = config.get("project_dir", "demo/dbt_projects/ecommerce_analytics")

        # Resolve relative paths
        if not Path(project_dir).is_absolute():
            project_dir = str(PROJECT_ROOT / project_dir)

        manifest_path = Path(project_dir) / "target" / "manifest.json"
        if not manifest_path.exists():
            self.logger.warning(f"dbt manifest not found: {manifest_path}")
            self.logger.warning("Run 'dbt compile' or 'dbt run' first to generate manifest.json")
            return None

        extractor_config = DbtExtractorConfig(
            project_dir=project_dir,
            extract_column_lineage=config.get("extract_column_lineage", True),
            extract_test_results=config.get("extract_tests", True),
        )
        return DbtExtractor(extractor_config)

    def _create_glossary_extractor(self, config: Dict[str, Any]):
        """Create Dataplex Glossary extractor."""
        from knowledge_extraction.plugins import (
            DataplexGlossaryExtractor,
            DataplexGlossaryExtractorConfig,
        )

        extractor_config = DataplexGlossaryExtractorConfig(
            project_id=config.get("project_id", ""),
            location=config.get("location", "us-central1"),
            glossary_ids=config.get("glossaries"),
            extract_categories=config.get("extract_categories", True),
            extract_relationships=config.get("extract_relationships", True),
            extract_term_mappings=config.get("extract_term_mappings", True),
        )
        return DataplexGlossaryExtractor(extractor_config)

    def _persist_to_graph(
        self,
        stats: ExtractionStats,
        entities: List[ExtractedEntity],
        relationships: List[ExtractedRelationship],
    ) -> ExtractionStats:
        """Persist entities and relationships to Neo4j."""
        self.logger.info(f"Persisting {len(entities)} entities and {len(relationships)} relationships")

        try:
            # Persist entities in batches
            batch_size = self.config.get("batch_size", 500)

            for i in range(0, len(entities), batch_size):
                batch = entities[i:i + batch_size]
                self.storage_adapter.batch_create_nodes(batch)
                stats.entities_persisted += len(batch)

            # Persist relationships in batches
            for i in range(0, len(relationships), batch_size):
                batch = relationships[i:i + batch_size]
                self.storage_adapter.batch_create_relationships(batch)
                stats.relationships_persisted += len(batch)

        except Exception as e:
            stats.errors.append(f"Persistence error: {str(e)}")
            self.logger.error(f"Failed to persist to Neo4j: {e}", exc_info=True)

        return stats

    def _run_mock_extractor(
        self, name: str, plugin_config: Dict[str, Any]
    ) -> ExtractionStats:
        """Generate mock data for testing without GCP."""
        stats = ExtractionStats(extractor_name=name)

        self.logger.info(f"Generating mock data for {name}")

        entities = []
        relationships = []

        if "BigQuery" in name:
            entities, relationships = self._generate_mock_bigquery_data()
        elif "Dbt" in name:
            entities, relationships = self._generate_mock_dbt_data()
        elif "Glossary" in name:
            entities, relationships = self._generate_mock_glossary_data()

        # Count by type
        for e in entities:
            entity_type = e.type
            stats.entity_types[entity_type] = stats.entity_types.get(entity_type, 0) + 1
        for r in relationships:
            rel_type = r.type
            stats.relationship_types[rel_type] = stats.relationship_types.get(rel_type, 0) + 1

        stats.entities_extracted = len(entities)
        stats.relationships_extracted = len(relationships)

        # Persist to Neo4j (unless dry run)
        if not self.dry_run and self.storage_adapter:
            stats = self._persist_to_graph(stats, entities, relationships)

        return stats

    def _generate_mock_bigquery_data(
        self,
    ) -> Tuple[List[ExtractedEntity], List[ExtractedRelationship]]:
        """Generate mock BigQuery entities and relationships."""
        from knowledge_extraction.core.models import (
            ExtractedEntity,
            ExtractedRelationship,
            EntityType,
            RelationshipType,
        )

        entities = []
        relationships = []

        # Demo tables from TDD
        tables = [
            ("demo_raw", "customers", ["customer_id", "email", "first_name", "last_name", "region", "segment", "arr_amount"]),
            ("demo_raw", "orders", ["order_id", "customer_id", "order_date", "total_amount", "status", "channel"]),
            ("demo_raw", "order_items", ["item_id", "order_id", "product_id", "quantity", "unit_price"]),
            ("demo_raw", "products", ["product_id", "product_name", "category_name", "price", "is_active"]),
            ("demo_raw", "payments", ["payment_id", "order_id", "amount", "status", "payment_method"]),
            ("demo_raw", "subscriptions", ["subscription_id", "customer_id", "plan_name", "mrr", "status"]),
        ]

        # Create dataset entities
        for dataset_name in ["demo_raw", "demo_analytics"]:
            entities.append(ExtractedEntity(
                id=f"bigquery:context-engine-demo.{dataset_name}",
                type=EntityType.DATASET.value,
                source_plugin="BigQueryExtractor",
                properties={
                    "name": dataset_name,
                    "project_id": "context-engine-demo",
                    "location": "US",
                    "layer": "raw" if "raw" in dataset_name else "analytics",
                    "entity_type": "dataset",
                },
            ))

        # Create table and column entities
        for dataset, table, columns in tables:
            table_id = f"bigquery:context-engine-demo.{dataset}.{table}"

            entities.append(ExtractedEntity(
                id=table_id,
                type=EntityType.TABLE.value,
                source_plugin="BigQueryExtractor",
                properties={
                    "name": table,
                    "dataset": dataset,
                    "project_id": "context-engine-demo",
                    "full_name": f"context-engine-demo.{dataset}.{table}",
                    "row_count": 10000 if table == "customers" else 100000,
                    "entity_type": "table",
                },
            ))

            # Dataset contains table
            relationships.append(ExtractedRelationship(
                source_id=f"bigquery:context-engine-demo.{dataset}",
                target_id=table_id,
                type=RelationshipType.CONTAINS.value,
            ))

            # Columns
            for col in columns:
                col_id = f"bigquery:context-engine-demo.{dataset}.{table}.{col}"
                entities.append(ExtractedEntity(
                    id=col_id,
                    type=EntityType.COLUMN.value,
                    source_plugin="BigQueryExtractor",
                    properties={
                        "name": col,
                        "table": table,
                        "dataset": dataset,
                        "data_type": "STRING" if "id" in col or "name" in col else "NUMERIC",
                        "entity_type": "column",
                    },
                ))

                # Table has column
                relationships.append(ExtractedRelationship(
                    source_id=table_id,
                    target_id=col_id,
                    type=RelationshipType.HAS_COLUMN.value,
                ))

        return entities, relationships

    def _generate_mock_dbt_data(
        self,
    ) -> Tuple[List[ExtractedEntity], List[ExtractedRelationship]]:
        """Generate mock dbt entities and relationships."""
        from knowledge_extraction.core.models import (
            ExtractedEntity,
            ExtractedRelationship,
            EntityType,
            RelationshipType,
        )

        entities = []
        relationships = []

        # Staging models
        staging_models = [
            "stg_customers", "stg_orders", "stg_order_items",
            "stg_products", "stg_payments", "stg_subscriptions",
        ]

        # Intermediate models
        intermediate_models = [
            "int_customer_orders", "int_daily_revenue",
            "int_customer_payments", "int_subscription_history",
        ]

        # Marts models
        mart_models = [
            "dim_customers", "dim_products", "dim_date",
            "fct_orders", "fct_revenue", "fct_customer_ltv", "fct_churn",
        ]

        # Create sources
        for table in ["customers", "orders", "order_items", "products", "payments", "subscriptions"]:
            source_id = f"dbt:source.demo_analytics.demo_raw.{table}"
            entities.append(ExtractedEntity(
                id=source_id,
                type=EntityType.DBT_SOURCE.value,
                source_plugin="DbtExtractor",
                properties={
                    "name": table,
                    "schema": "demo_raw",
                    "database": "context-engine-demo",
                    "entity_type": "dbt_source",
                },
            ))

        # Create models with dependencies
        all_models = [
            (staging_models, "staging", "view"),
            (intermediate_models, "intermediate", "ephemeral"),
            (mart_models, "marts", "table"),
        ]

        for models, schema, materialized in all_models:
            for model in models:
                model_id = f"dbt:model.demo_analytics.{model}"
                entities.append(ExtractedEntity(
                    id=model_id,
                    type=EntityType.DBT_MODEL.value,
                    source_plugin="DbtExtractor",
                    properties={
                        "name": model,
                        "schema": schema,
                        "materialized": materialized,
                        "package_name": "demo_analytics",
                        "entity_type": "dbt_model",
                    },
                ))

        # Create dependencies (staging -> sources)
        source_mapping = {
            "stg_customers": "customers",
            "stg_orders": "orders",
            "stg_order_items": "order_items",
            "stg_products": "products",
            "stg_payments": "payments",
            "stg_subscriptions": "subscriptions",
        }

        for stg_model, source in source_mapping.items():
            relationships.append(ExtractedRelationship(
                source_id=f"dbt:model.demo_analytics.{stg_model}",
                target_id=f"dbt:source.demo_analytics.demo_raw.{source}",
                type=RelationshipType.SOURCES_FROM.value,
            ))

        # Intermediate -> staging dependencies
        int_deps = {
            "int_customer_orders": ["stg_customers", "stg_orders"],
            "int_daily_revenue": ["stg_orders", "stg_order_items"],
            "int_customer_payments": ["stg_customers", "stg_payments"],
            "int_subscription_history": ["stg_customers", "stg_subscriptions"],
        }

        for int_model, deps in int_deps.items():
            for dep in deps:
                relationships.append(ExtractedRelationship(
                    source_id=f"dbt:model.demo_analytics.{int_model}",
                    target_id=f"dbt:model.demo_analytics.{dep}",
                    type=RelationshipType.DEPENDS_ON.value,
                ))

        # Marts -> intermediate/staging dependencies
        mart_deps = {
            "dim_customers": ["stg_customers", "int_customer_orders"],
            "dim_products": ["stg_products"],
            "fct_orders": ["stg_orders", "stg_order_items", "dim_customers", "dim_products"],
            "fct_revenue": ["int_daily_revenue"],
            "fct_customer_ltv": ["dim_customers", "int_customer_orders", "int_subscription_history"],
            "fct_churn": ["stg_subscriptions", "dim_customers"],
        }

        for mart, deps in mart_deps.items():
            for dep in deps:
                relationships.append(ExtractedRelationship(
                    source_id=f"dbt:model.demo_analytics.{mart}",
                    target_id=f"dbt:model.demo_analytics.{dep}",
                    type=RelationshipType.DEPENDS_ON.value,
                ))

        # Create some tests
        test_models = ["stg_customers", "stg_orders", "dim_customers", "fct_orders"]
        for model in test_models:
            for test_type in ["unique", "not_null"]:
                test_id = f"dbt:test.demo_analytics.{test_type}_{model}_id"
                entities.append(ExtractedEntity(
                    id=test_id,
                    type=EntityType.DBT_TEST.value,
                    source_plugin="DbtExtractor",
                    properties={
                        "name": f"{test_type}_{model}_id",
                        "test_type": test_type,
                        "entity_type": "dbt_test",
                    },
                ))
                relationships.append(ExtractedRelationship(
                    source_id=f"dbt:model.demo_analytics.{model}",
                    target_id=test_id,
                    type=RelationshipType.HAS_TEST.value,
                ))

        return entities, relationships

    def _generate_mock_glossary_data(
        self,
    ) -> Tuple[List[ExtractedEntity], List[ExtractedRelationship]]:
        """Generate mock Dataplex Glossary entities and relationships."""
        from knowledge_extraction.core.models import (
            ExtractedEntity,
            ExtractedRelationship,
            EntityType,
            RelationshipType,
        )

        entities = []
        relationships = []

        # Create glossary
        glossary_id = "dataplex:glossary.e-commerce-analytics-glossary"
        entities.append(ExtractedEntity(
            id=glossary_id,
            type=EntityType.GLOSSARY.value,
            source_plugin="DataplexGlossaryExtractor",
            properties={
                "name": "E-Commerce Analytics Glossary",
                "description": "Business terminology for e-commerce analytics",
                "entity_type": "glossary",
            },
        ))

        # Categories
        categories = [
            ("finance", "Finance", "Financial metrics and KPIs"),
            ("revenue_metrics", "Revenue Metrics", "Revenue-related metrics", "finance"),
            ("customer_value", "Customer Value", "Customer value metrics", "finance"),
            ("customer", "Customer", "Customer-related terms"),
            ("customer_segments", "Customer Segments", "Customer classification", "customer"),
            ("customer_health", "Customer Health", "Retention and satisfaction", "customer"),
            ("product", "Product", "Product-related metrics"),
        ]

        for cat_data in categories:
            cat_id = cat_data[0]
            cat_name = cat_data[1]
            cat_desc = cat_data[2]
            parent = cat_data[3] if len(cat_data) > 3 else None

            full_id = f"dataplex:category.{cat_id}"
            entities.append(ExtractedEntity(
                id=full_id,
                type=EntityType.GLOSSARY_CATEGORY.value,
                source_plugin="DataplexGlossaryExtractor",
                properties={
                    "name": cat_name,
                    "description": cat_desc,
                    "entity_type": "glossary_category",
                },
            ))

            # Category in glossary
            relationships.append(ExtractedRelationship(
                source_id=glossary_id,
                target_id=full_id,
                type=RelationshipType.CONTAINS.value,
            ))

            # Parent category
            if parent:
                relationships.append(ExtractedRelationship(
                    source_id=f"dataplex:category.{parent}",
                    target_id=full_id,
                    type=RelationshipType.CONTAINS.value,
                ))

        # Terms
        terms = [
            ("revenue", "Revenue", "Total income from sales", "revenue_metrics"),
            ("mrr", "Monthly Recurring Revenue", "Predictable monthly subscription revenue", "revenue_metrics"),
            ("arr", "Annual Recurring Revenue", "Annualized subscription revenue (MRR * 12)", "revenue_metrics"),
            ("clv", "Customer Lifetime Value", "Total expected revenue from a customer relationship", "customer_value"),
            ("aov", "Average Order Value", "Average value per order", "revenue_metrics"),
            ("churn_rate", "Churn Rate", "Percentage of customers who cancel", "customer_health"),
            ("retention_rate", "Retention Rate", "Percentage of customers retained", "customer_health"),
            ("enterprise_customer", "Enterprise Customer", "Customer with ARR > $100,000", "customer_segments"),
            ("smb_customer", "SMB Customer", "Small and medium business customer", "customer_segments"),
            ("conversion_rate", "Conversion Rate", "Percentage of visitors who purchase", "product"),
        ]

        for term_id, term_name, term_desc, category in terms:
            full_id = f"dataplex:term.{term_id}"
            entities.append(ExtractedEntity(
                id=full_id,
                type=EntityType.GLOSSARY_TERM.value,
                source_plugin="DataplexGlossaryExtractor",
                properties={
                    "name": term_name,
                    "description": term_desc,
                    "entity_type": "glossary_term",
                },
            ))

            # Term in category
            relationships.append(ExtractedRelationship(
                source_id=f"dataplex:category.{category}",
                target_id=full_id,
                type=RelationshipType.CONTAINS.value,
            ))

        # Synonyms - only add if both terms exist
        synonyms = [
            ("clv", "clv"),  # self-synonym placeholder for LTV alias
            ("mrr", "arr"),  # related synonym
        ]

        # Since ltv and sales don't exist as separate terms, we skip creating
        # synonym relationships that would require non-existent targets.
        # In real data, these would be separate entries.

        # Related terms
        related = [
            ("mrr", "arr"),
            ("churn_rate", "retention_rate"),
            ("clv", "churn_rate"),
        ]

        for term1, term2 in related:
            relationships.append(ExtractedRelationship(
                source_id=f"dataplex:term.{term1}",
                target_id=f"dataplex:term.{term2}",
                type=RelationshipType.RELATED_TO.value,
            ))

        # Term applies to columns
        term_column_mappings = [
            ("mrr", "bigquery:context-engine-demo.demo_raw.subscriptions.mrr"),
            ("clv", "bigquery:context-engine-demo.demo_raw.customers.arr_amount"),
            ("churn_rate", "dbt:model.demo_analytics.fct_churn"),
            ("revenue", "dbt:model.demo_analytics.fct_revenue"),
        ]

        for term, target in term_column_mappings:
            relationships.append(ExtractedRelationship(
                source_id=f"dataplex:term.{term}",
                target_id=target,
                type=RelationshipType.APPLIES_TO.value,
            ))

        return entities, relationships


def print_report(result: ExtractionResult) -> None:
    """Print a formatted extraction report."""
    print("\n" + "=" * 70)
    print("DEMO EXTRACTION REPORT")
    print("=" * 70)

    print(f"\nConfiguration: {result.config_file}")
    print(f"Mock Mode: {result.mock_mode}")
    print(f"Dry Run: {result.dry_run}")
    print(f"Duration: {(result.end_time - result.start_time).total_seconds():.2f}s")
    print(f"Status: {'SUCCESS' if result.success else 'FAILED'}")

    if result.error_message:
        print(f"Error: {result.error_message}")

    print("\n" + "-" * 70)
    print("EXTRACTOR RESULTS")
    print("-" * 70)

    for stats in result.extractor_stats:
        print(f"\n{stats.extractor_name}:")
        print(f"  Entities:      {stats.entities_extracted} extracted, {stats.entities_persisted} persisted")
        print(f"  Relationships: {stats.relationships_extracted} extracted, {stats.relationships_persisted} persisted")
        print(f"  Duration:      {stats.duration_seconds:.2f}s")

        if stats.entity_types:
            print("  Entity Types:")
            for etype, count in sorted(stats.entity_types.items(), key=lambda x: -x[1]):
                print(f"    - {etype}: {count}")

        if stats.relationship_types:
            print("  Relationship Types:")
            for rtype, count in sorted(stats.relationship_types.items(), key=lambda x: -x[1]):
                print(f"    - {rtype}: {count}")

        if stats.errors:
            print("  Errors:")
            for error in stats.errors:
                print(f"    - {error}")

        if stats.warnings:
            print("  Warnings:")
            for warning in stats.warnings:
                print(f"    - {warning}")

    print("\n" + "-" * 70)
    print("TOTALS")
    print("-" * 70)
    print(f"Total Entities:      {result.total_entities}")
    print(f"Total Relationships: {result.total_relationships}")
    print("=" * 70 + "\n")


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Run demo data extraction pipeline",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )

    parser.add_argument(
        "--config", "-c",
        default="config/plugins_demo.yaml",
        help="Path to configuration YAML file",
    )
    parser.add_argument(
        "--mock", "-m",
        action="store_true",
        help="Run in mock mode (generate test data without GCP)",
    )
    parser.add_argument(
        "--dry-run", "-d",
        action="store_true",
        help="Dry run (don't persist to Neo4j)",
    )
    parser.add_argument(
        "--extractors", "-e",
        help="Comma-separated list of extractors to run (e.g., bigquery,dbt)",
    )
    parser.add_argument(
        "--verbose", "-v",
        action="store_true",
        help="Enable verbose output",
    )

    args = parser.parse_args()

    extractors_filter = None
    if args.extractors:
        extractors_filter = [e.strip() for e in args.extractors.split(",")]

    orchestrator = DemoExtractionOrchestrator(
        config_path=args.config,
        mock_mode=args.mock,
        dry_run=args.dry_run,
        verbose=args.verbose,
        extractors_filter=extractors_filter,
    )

    result = orchestrator.run_extraction()
    print_report(result)

    # Exit with error code if failed
    sys.exit(0 if result.success else 1)


if __name__ == "__main__":
    main()
