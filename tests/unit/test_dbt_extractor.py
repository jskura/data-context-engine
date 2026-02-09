"""
Unit tests for dbt extractor plugin.

Tests cover:
- Configuration validation
- Manifest loading and parsing
- Entity extraction (models, sources, seeds, snapshots, tests, macros, exposures, columns)
- Relationship extraction (dependencies, tests, macros, column lineage)
- DAG construction
- Error handling
"""

import json
import pytest
import tempfile
import shutil
from pathlib import Path
from typing import List

from knowledge_extraction.plugins.dbt_extractor import (
    DbtExtractor,
    DbtExtractorConfig,
)
from knowledge_extraction.core.models import (
    ExtractedEntity,
    ExtractedRelationship,
    ExtractionResult,
    EntityType,
    RelationshipType,
)
from knowledge_extraction.core.exceptions import (
    ConfigurationException,
    ExtractionException,
    ValidationException,
    ParsingException,
)


@pytest.fixture
def fixtures_dir():
    """Path to test fixtures directory."""
    return Path(__file__).parent.parent / "fixtures" / "dbt"


@pytest.fixture
def temp_dbt_project(fixtures_dir):
    """Create a temporary dbt project with test fixtures."""
    temp_dir = tempfile.mkdtemp()
    temp_path = Path(temp_dir)

    # Create directory structure
    (temp_path / "target").mkdir()

    # Copy fixtures
    shutil.copy(fixtures_dir / "dbt_project.yml", temp_path / "dbt_project.yml")
    shutil.copy(fixtures_dir / "manifest_v7.json", temp_path / "target" / "manifest.json")
    shutil.copy(fixtures_dir / "catalog.json", temp_path / "target" / "catalog.json")
    shutil.copy(fixtures_dir / "run_results.json", temp_path / "target" / "run_results.json")

    yield temp_path

    # Cleanup
    shutil.rmtree(temp_dir)


@pytest.fixture
def basic_config(temp_dbt_project):
    """Basic dbt extractor configuration."""
    return DbtExtractorConfig(
        project_dir=str(temp_dbt_project),
        project_name="analytics",
        extract_column_lineage=True,
        extract_test_results=True,
    )


@pytest.fixture
def extractor(basic_config):
    """Configured dbt extractor instance."""
    return DbtExtractor(basic_config)


class TestDbtExtractorConfig:
    """Tests for DbtExtractorConfig."""

    def test_valid_config(self, temp_dbt_project):
        """Test valid configuration."""
        config = DbtExtractorConfig(
            project_dir=str(temp_dbt_project),
            project_name="analytics",
        )

        assert config.project_dir == temp_dbt_project
        assert config.project_name == "analytics"
        assert config.manifest_path == temp_dbt_project / "target" / "manifest.json"
        assert config.extract_column_lineage is True
        assert config.extract_test_results is True

    def test_auto_detect_project_name(self, temp_dbt_project):
        """Test auto-detection of project name from dbt_project.yml."""
        config = DbtExtractorConfig(
            project_dir=str(temp_dbt_project),
        )

        assert config.project_name == "analytics"  # From dbt_project.yml

    def test_missing_project_dir(self):
        """Test configuration with non-existent project directory."""
        with pytest.raises(ConfigurationException) as exc_info:
            DbtExtractorConfig(
                project_dir="/non/existent/path",
                project_name="test",
            )

        assert "does not exist" in str(exc_info.value)

    def test_missing_dbt_project_yml(self, temp_dbt_project):
        """Test configuration when dbt_project.yml is missing."""
        # Remove dbt_project.yml
        (temp_dbt_project / "dbt_project.yml").unlink()

        with pytest.raises(ConfigurationException) as exc_info:
            DbtExtractorConfig(
                project_dir=str(temp_dbt_project),
                project_name="test",
            )

        assert "missing dbt_project.yml" in str(exc_info.value)

    def test_missing_manifest(self, temp_dbt_project):
        """Test configuration when manifest.json is missing."""
        # Remove manifest
        (temp_dbt_project / "target" / "manifest.json").unlink()

        with pytest.raises(ConfigurationException) as exc_info:
            DbtExtractorConfig(
                project_dir=str(temp_dbt_project),
                project_name="test",
            )

        assert "Manifest file not found" in str(exc_info.value)

    def test_custom_paths(self, temp_dbt_project):
        """Test configuration with custom artifact paths."""
        config = DbtExtractorConfig(
            project_dir=str(temp_dbt_project),
            project_name="analytics",
            manifest_path=str(temp_dbt_project / "target" / "manifest.json"),
            catalog_path=str(temp_dbt_project / "target" / "catalog.json"),
        )

        assert config.manifest_path == temp_dbt_project / "target" / "manifest.json"
        assert config.catalog_path == temp_dbt_project / "target" / "catalog.json"


class TestDbtExtractor:
    """Tests for DbtExtractor main functionality."""

    def test_plugin_metadata(self, extractor):
        """Test plugin metadata."""
        metadata = extractor.get_metadata()

        assert metadata.name == "DbtExtractor"
        assert metadata.version == "1.0.0"
        assert "dbt" in metadata.supported_sources
        assert metadata.requires_credentials is False

    def test_validate_config(self, extractor):
        """Test configuration validation."""
        assert extractor.validate_config() is True

    def test_source_identifier(self, extractor, temp_dbt_project):
        """Test source identifier generation."""
        identifier = extractor._get_source_identifier()

        assert identifier.startswith("dbt://analytics@")
        assert str(temp_dbt_project) in identifier

    def test_manifest_loading(self, extractor):
        """Test manifest loading."""
        manifest = extractor._load_manifest()

        assert manifest is not None
        assert "metadata" in manifest
        assert "nodes" in manifest
        assert "sources" in manifest
        assert manifest["metadata"]["project_name"] == "analytics"

    def test_catalog_loading(self, extractor):
        """Test catalog loading."""
        catalog = extractor._load_catalog()

        assert catalog is not None
        assert "nodes" in catalog
        assert "sources" in catalog

    def test_run_results_loading(self, extractor):
        """Test run_results loading."""
        run_results = extractor._load_run_results()

        assert run_results is not None
        assert "results" in run_results
        assert len(run_results["results"]) == 3

    def test_manifest_version_detection(self, extractor):
        """Test manifest version detection."""
        manifest = extractor._load_manifest()
        version = extractor._detect_manifest_version(manifest)

        assert version == 7  # From manifest_v7.json

    def test_manifest_validation(self, extractor):
        """Test manifest validation."""
        manifest = extractor._load_manifest()
        result = extractor._validate_manifest(manifest)

        assert result is True

    def test_invalid_manifest(self, extractor):
        """Test validation of invalid manifest."""
        invalid_manifest = {"metadata": {}}  # Missing required keys

        with pytest.raises(ValidationException) as exc_info:
            extractor._validate_manifest(invalid_manifest)

        assert "missing required key" in str(exc_info.value)


class TestEntityExtraction:
    """Tests for entity extraction methods."""

    def test_extract_models(self, extractor):
        """Test model entity extraction."""
        extractor._manifest = extractor._load_manifest()
        extractor._manifest_version = 7
        extractor._catalog = extractor._load_catalog()

        models = list(extractor._extract_models())

        assert len(models) == 3  # stg_customers, fct_orders, stg_orders

        # Check first model
        stg_customers = next(m for m in models if "stg_customers" in m.id)
        assert stg_customers.type == EntityType.DBT_MODEL
        assert stg_customers.properties["name"] == "stg_customers"
        assert stg_customers.properties["materialization"] == "view"
        assert stg_customers.properties["schema"] == "analytics_staging"
        assert "pii" in stg_customers.properties["tags"]
        assert stg_customers.properties["column_count"] == 3
        assert "customer_id" in stg_customers.properties["column_names"]

        # Check catalog enrichment
        assert stg_customers.properties["row_count"] == 1250
        assert stg_customers.properties["bytes"] == 52000

    def test_extract_sources(self, extractor):
        """Test source entity extraction."""
        extractor._manifest = extractor._load_manifest()
        extractor._manifest_version = 7
        extractor._catalog = extractor._load_catalog()

        sources = list(extractor._extract_sources())

        assert len(sources) == 2  # raw.customers, raw.orders

        # Check customers source
        raw_customers = next(s for s in sources if "customers" in s.id)
        assert raw_customers.type == EntityType.DBT_SOURCE
        assert raw_customers.properties["name"] == "customers"
        assert raw_customers.properties["source_name"] == "raw"
        assert raw_customers.properties["schema"] == "raw"
        assert raw_customers.properties["loaded_at_field"] == "updated_at"
        assert "pii" in raw_customers.properties["tags"]

        # Check freshness config
        assert raw_customers.properties["freshness_warn_after"] == {"count": 12, "period": "hour"}

        # Check catalog enrichment
        assert raw_customers.properties["row_count"] == 1300

    def test_extract_seeds(self, extractor):
        """Test seed entity extraction."""
        extractor._manifest = extractor._load_manifest()
        extractor._manifest_version = 7

        seeds = list(extractor._extract_seeds())

        assert len(seeds) == 1  # country_codes

        country_codes = seeds[0]
        assert country_codes.type == EntityType.DBT_SEED
        assert country_codes.properties["name"] == "country_codes"
        assert country_codes.properties["schema"] == "analytics_seeds"
        assert country_codes.properties["column_count"] == 2

    def test_extract_snapshots(self, extractor):
        """Test snapshot entity extraction."""
        extractor._manifest = extractor._load_manifest()
        extractor._manifest_version = 7

        snapshots = list(extractor._extract_snapshots())

        assert len(snapshots) == 1  # customers_snapshot

        snapshot = snapshots[0]
        assert snapshot.type == EntityType.DBT_SNAPSHOT
        assert snapshot.properties["name"] == "customers_snapshot"
        assert snapshot.properties["strategy"] == "timestamp"
        assert snapshot.properties["unique_key"] == "customer_id"

    def test_extract_tests(self, extractor):
        """Test test entity extraction."""
        extractor._manifest = extractor._load_manifest()
        extractor._manifest_version = 7
        extractor._run_results = extractor._load_run_results()

        tests = list(extractor._extract_tests())

        assert len(tests) == 3  # unique, not_null, custom test

        # Check generic test
        unique_test = next(t for t in tests if "unique" in t.properties["name"])
        assert unique_test.type == EntityType.DBT_TEST
        assert unique_test.properties["test_type"] == "generic"
        assert unique_test.properties["test_name"] == "unique"
        assert unique_test.properties["column_name"] == "customer_id"

        # Check test result integration
        assert unique_test.properties["status"] == "pass"
        assert unique_test.properties["execution_time"] == 0.15
        assert unique_test.properties["failures"] == 0

        # Check singular test (find by exact match to avoid confusion with "custom" in unique test names)
        custom_test = next(t for t in tests if t.properties["name"] == "custom_test_order_totals")
        assert custom_test.properties["test_type"] == "singular"
        assert custom_test.properties["status"] == "fail"
        assert custom_test.properties["failures"] == 3

    def test_extract_macros(self, extractor):
        """Test macro entity extraction."""
        extractor._manifest = extractor._load_manifest()
        extractor._manifest_version = 7

        macros = list(extractor._extract_macros())

        assert len(macros) == 2  # ref, cents_to_dollars

        # Check custom macro
        cents_macro = next(m for m in macros if "cents_to_dollars" in m.id)
        assert cents_macro.type == EntityType.DBT_MACRO
        assert cents_macro.properties["name"] == "cents_to_dollars"
        assert cents_macro.properties["package_name"] == "analytics"
        assert "column_name" in cents_macro.properties["arguments"]

    def test_extract_exposures(self, extractor):
        """Test exposure entity extraction."""
        extractor._manifest = extractor._load_manifest()
        extractor._manifest_version = 7

        exposures = list(extractor._extract_exposures())

        assert len(exposures) == 1  # weekly_sales_dashboard

        dashboard = exposures[0]
        assert dashboard.type == EntityType.DBT_EXPOSURE
        assert dashboard.properties["name"] == "weekly_sales_dashboard"
        assert dashboard.properties["type"] == "dashboard"
        assert dashboard.properties["owner"] == "Sales Team"
        assert dashboard.properties["maturity"] == "high"

    def test_extract_columns(self, extractor):
        """Test column entity extraction."""
        extractor._manifest = extractor._load_manifest()
        extractor._manifest_version = 7
        extractor._catalog = extractor._load_catalog()

        columns = list(extractor._extract_columns())

        # Should extract columns from models, sources, seeds, snapshots
        assert len(columns) > 0

        # Find customer_id column from stg_customers
        customer_id_cols = [c for c in columns if "customer_id" in c.id and "stg_customers" in c.id]
        assert len(customer_id_cols) == 1

        customer_id = customer_id_cols[0]
        assert customer_id.type == EntityType.COLUMN
        assert customer_id.properties["name"] == "customer_id"
        assert customer_id.properties["description"] == "Unique customer identifier"
        assert "dbt_model:analytics.stg_customers" in customer_id.properties["parent_table"]

        # Check catalog enrichment
        assert customer_id.properties["data_type"] == "INT64"


class TestRelationshipExtraction:
    """Tests for relationship extraction methods."""

    def test_extract_dependencies(self, extractor):
        """Test dependency relationship extraction."""
        extractor._manifest = extractor._load_manifest()
        extractor._manifest_version = 7

        dependencies = list(extractor._extract_dependencies())

        assert len(dependencies) > 0

        # Check model depends on source
        stg_customers_deps = [
            r for r in dependencies
            if "stg_customers" in r.source_id and "raw.customers" in r.target_id
        ]
        assert len(stg_customers_deps) == 1
        assert stg_customers_deps[0].type == RelationshipType.SOURCES_FROM
        assert stg_customers_deps[0].confidence == 0.95  # SourceConfidence.DBT_MANIFEST

        # Check model depends on model
        fct_orders_deps = [
            r for r in dependencies
            if "fct_orders" in r.source_id and "stg_orders" in r.target_id
        ]
        assert len(fct_orders_deps) == 1
        assert fct_orders_deps[0].type == RelationshipType.DEPENDS_ON

    def test_extract_test_relationships(self, extractor):
        """Test test relationship extraction."""
        extractor._manifest = extractor._load_manifest()
        extractor._manifest_version = 7

        test_rels = list(extractor._extract_test_relationships())

        # Each test creates 2 relationships (HAS_TEST and TESTS)
        assert len(test_rels) > 0

        # Find relationships for unique test on stg_customers
        unique_test_rels = [
            r for r in test_rels
            if "unique_stg_customers" in r.source_id or "unique_stg_customers" in r.target_id
        ]
        assert len(unique_test_rels) == 2  # TESTS and HAS_TEST

        # Check TESTS relationship
        tests_rel = next(r for r in unique_test_rels if r.type == RelationshipType.TESTS)
        assert "unique_stg_customers" in tests_rel.source_id
        assert "stg_customers" in tests_rel.target_id

        # Check HAS_TEST relationship
        has_test_rel = next(r for r in unique_test_rels if r.type == RelationshipType.HAS_TEST)
        assert "stg_customers" in has_test_rel.source_id
        assert "unique_stg_customers" in has_test_rel.target_id

    def test_extract_macro_usage(self, extractor):
        """Test macro usage relationship extraction."""
        extractor._manifest = extractor._load_manifest()
        extractor._manifest_version = 7

        macro_rels = list(extractor._extract_macro_usage())

        assert len(macro_rels) > 0

        # fct_orders uses macro.dbt.ref
        fct_orders_macro = [
            r for r in macro_rels
            if "fct_orders" in r.source_id and "ref" in r.target_id
        ]
        assert len(fct_orders_macro) == 1
        assert fct_orders_macro[0].type == RelationshipType.DEPENDS_ON
        assert fct_orders_macro[0].properties["dependency_type"] == "macro"

    def test_extract_column_lineage(self, extractor):
        """Test column-level lineage extraction."""
        extractor._manifest = extractor._load_manifest()
        extractor._manifest_version = 7

        column_lineage = list(extractor._extract_column_lineage_v5_plus(extractor._manifest))

        assert len(column_lineage) > 0

        # Find lineage for customer_id column
        customer_id_lineage = [
            r for r in column_lineage
            if "stg_customers.customer_id" in r.source_id
        ]
        assert len(customer_id_lineage) == 1

        lineage = customer_id_lineage[0]
        assert lineage.type == RelationshipType.DERIVED_FROM
        assert "raw.customers.customer_id" in lineage.target_id
        assert lineage.confidence == 0.95
        assert lineage.properties["lineage_type"] == "column"

    def test_dag_construction(self, extractor):
        """Test DAG construction."""
        extractor._manifest = extractor._load_manifest()
        extractor._manifest_version = 7

        dag = extractor._build_dependency_graph()

        # Check NetworkX is available
        if dag is None:
            pytest.skip("NetworkX not installed")

        assert dag is not None
        assert dag.number_of_nodes() > 0
        assert dag.number_of_edges() > 0

        # Verify it's acyclic
        import networkx as nx
        assert nx.is_directed_acyclic_graph(dag)


class TestFullExtraction:
    """Tests for full end-to-end extraction."""

    def test_full_extraction(self, extractor):
        """Test complete extraction process."""
        all_results = []

        for result in extractor.extract():
            assert isinstance(result, ExtractionResult)
            all_results.append(result)

        assert len(all_results) > 0

        # Collect all entities and relationships
        all_entities = []
        all_relationships = []

        for result in all_results:
            all_entities.extend(result.entities)
            all_relationships.extend(result.relationships)

        # Verify we extracted all entity types
        entity_types = {e.type for e in all_entities}
        assert EntityType.DBT_MODEL in entity_types
        assert EntityType.DBT_SOURCE in entity_types
        assert EntityType.DBT_SEED in entity_types
        assert EntityType.DBT_SNAPSHOT in entity_types
        assert EntityType.DBT_TEST in entity_types
        assert EntityType.DBT_MACRO in entity_types
        assert EntityType.DBT_EXPOSURE in entity_types
        assert EntityType.COLUMN in entity_types

        # Verify we extracted relationships
        relationship_types = {r.type for r in all_relationships}
        assert RelationshipType.DEPENDS_ON in relationship_types
        assert RelationshipType.SOURCES_FROM in relationship_types
        assert RelationshipType.HAS_TEST in relationship_types
        assert RelationshipType.TESTS in relationship_types
        assert RelationshipType.DERIVED_FROM in relationship_types

        # Check extraction metadata
        metadata = extractor.get_extraction_metadata()
        assert metadata.plugin_name == "DbtExtractor"
        assert metadata.statistics.get("entities_extracted") > 0
        assert metadata.statistics.get("relationships_extracted") > 0
        assert metadata.statistics.get("manifest_version") == 7

    def test_extraction_without_column_lineage(self, temp_dbt_project):
        """Test extraction with column lineage disabled."""
        config = DbtExtractorConfig(
            project_dir=str(temp_dbt_project),
            project_name="analytics",
            extract_column_lineage=False,
        )
        extractor = DbtExtractor(config)

        all_entities = []
        for result in extractor.extract():
            all_entities.extend(result.entities)

        # Should not extract column entities
        column_entities = [e for e in all_entities if e.type == EntityType.COLUMN]
        assert len(column_entities) == 0

    def test_extraction_without_test_results(self, temp_dbt_project):
        """Test extraction with test results disabled."""
        config = DbtExtractorConfig(
            project_dir=str(temp_dbt_project),
            project_name="analytics",
            extract_test_results=False,
        )
        extractor = DbtExtractor(config)

        all_entities = []
        for result in extractor.extract():
            all_entities.extend(result.entities)

        # Tests should be extracted but without status
        test_entities = [e for e in all_entities if e.type == EntityType.DBT_TEST]
        assert len(test_entities) > 0

        for test in test_entities:
            assert "status" not in test.properties


class TestIDBuilding:
    """Tests for entity ID building methods."""

    def test_build_entity_id(self, extractor):
        """Test entity ID building."""
        entity_id = extractor._build_entity_id(
            "model",
            "model.analytics.stg_customers"
        )

        assert entity_id == "dbt_model:analytics.stg_customers"

    def test_build_column_id(self, extractor):
        """Test column ID building."""
        column_id = extractor._build_column_id(
            "model.analytics.stg_customers",
            "customer_id"
        )

        assert column_id == "dbt_column:analytics.stg_customers.customer_id"

    def test_parse_unique_id(self, extractor):
        """Test parsing of dbt unique_id."""
        resource_type, project, resource_name = extractor._parse_unique_id(
            "model.analytics.staging.stg_customers"
        )

        assert resource_type == "model"
        assert project == "analytics"
        assert resource_name == "staging.stg_customers"


class TestErrorHandling:
    """Tests for error handling."""

    def test_invalid_json_manifest(self, temp_dbt_project):
        """Test handling of invalid JSON in manifest."""
        # Write invalid JSON to manifest
        with open(temp_dbt_project / "target" / "manifest.json", "w") as f:
            f.write("{ invalid json }")

        config = DbtExtractorConfig(
            project_dir=str(temp_dbt_project),
            project_name="analytics",
        )
        extractor = DbtExtractor(config)

        # The error occurs when trying to load the manifest
        with pytest.raises(ParsingException) as exc_info:
            extractor._load_manifest()

        assert "Failed to parse manifest.json" in str(exc_info.value)

    def test_missing_optional_catalog(self, temp_dbt_project):
        """Test extraction continues when catalog is missing."""
        # Remove catalog
        (temp_dbt_project / "target" / "catalog.json").unlink()

        config = DbtExtractorConfig(
            project_dir=str(temp_dbt_project),
            project_name="analytics",
        )
        extractor = DbtExtractor(config)

        # Should still work
        results = list(extractor.extract())
        assert len(results) > 0

    def test_missing_optional_run_results(self, temp_dbt_project):
        """Test extraction continues when run_results is missing."""
        # Remove run_results
        (temp_dbt_project / "target" / "run_results.json").unlink()

        config = DbtExtractorConfig(
            project_dir=str(temp_dbt_project),
            project_name="analytics",
            extract_test_results=True,
        )
        extractor = DbtExtractor(config)

        # Should still work
        results = list(extractor.extract())
        assert len(results) > 0


class TestExpressionColumnExtractor:
    """Tests for _extract_columns_from_expr utility."""

    @pytest.fixture
    def extractor_with_semantic(self, fixtures_dir):
        """Create extractor with modern_saas_analytics (has semantic manifest)."""
        project_dir = fixtures_dir / "modern_saas_analytics"
        config = DbtExtractorConfig(
            project_dir=str(project_dir),
            project_name="modern_saas_analytics",
            extract_column_lineage=True,
            extract_semantic_layer=True,
        )
        return DbtExtractor(config)

    def test_bare_column_name(self, extractor_with_semantic):
        """Bare column names return a single-element list."""
        assert extractor_with_semantic._extract_columns_from_expr("customer_id") == ["customer_id"]
        assert extractor_with_semantic._extract_columns_from_expr("mrr_amount") == ["mrr_amount"]
        assert extractor_with_semantic._extract_columns_from_expr("date_month") == ["date_month"]

    def test_bare_column_with_underscores(self, extractor_with_semantic):
        """Column names with underscores are still bare names."""
        assert extractor_with_semantic._extract_columns_from_expr("session_duration_seconds") == ["session_duration_seconds"]
        assert extractor_with_semantic._extract_columns_from_expr("_loaded_at") == ["_loaded_at"]

    def test_case_expression(self, extractor_with_semantic):
        """CASE expressions return all referenced columns."""
        expr = "CASE WHEN mrr_type = 'new' THEN mrr_amount ELSE 0 END"
        cols = extractor_with_semantic._extract_columns_from_expr(expr)
        assert "mrr_type" in cols
        assert "mrr_amount" in cols

    def test_case_with_in_clause(self, extractor_with_semantic):
        """CASE with IN clause extracts the column reference."""
        expr = "CASE WHEN lifecycle_stage NOT IN ('churned') THEN 'Yes' ELSE 'No' END"
        cols = extractor_with_semantic._extract_columns_from_expr(expr)
        assert "lifecycle_stage" in cols

    def test_function_call(self, extractor_with_semantic):
        """Function calls extract inner column references."""
        expr = "ABS(mrr_amount)"
        cols = extractor_with_semantic._extract_columns_from_expr(expr)
        assert "mrr_amount" in cols

    def test_case_with_abs(self, extractor_with_semantic):
        """CASE + ABS expression extracts all columns."""
        expr = "CASE WHEN mrr_type = 'contraction' THEN ABS(mrr_amount) ELSE 0 END"
        cols = extractor_with_semantic._extract_columns_from_expr(expr)
        assert "mrr_type" in cols
        assert "mrr_amount" in cols

    def test_percentile_rank_expression(self, extractor_with_semantic):
        """Expression with comparison to column extracts the column."""
        expr = "CASE WHEN percentile_rank > 0.9 THEN 'Yes' ELSE 'No' END"
        cols = extractor_with_semantic._extract_columns_from_expr(expr)
        assert "percentile_rank" in cols

    def test_empty_expression(self, extractor_with_semantic):
        """Empty expression returns empty list."""
        assert extractor_with_semantic._extract_columns_from_expr("") == []
        assert extractor_with_semantic._extract_columns_from_expr("  ") == []

    def test_numeric_literal_not_treated_as_column(self, extractor_with_semantic):
        """Numeric literals should not appear as column names."""
        expr = "CASE WHEN mrr_type = 'churn' THEN ABS(mrr_amount) ELSE 0 END"
        cols = extractor_with_semantic._extract_columns_from_expr(expr)
        assert "0" not in cols


class TestSemanticColumnLineage:
    """Tests for semantic layer → physical column DERIVED_FROM relationships."""

    @pytest.fixture
    def modern_saas_extractor(self, fixtures_dir):
        """Create extractor configured for modern_saas_analytics project."""
        project_dir = fixtures_dir / "modern_saas_analytics"
        config = DbtExtractorConfig(
            project_dir=str(project_dir),
            project_name="modern_saas_analytics",
            extract_column_lineage=True,
            extract_semantic_layer=True,
        )
        return DbtExtractor(config)

    @pytest.fixture
    def extraction_results(self, modern_saas_extractor):
        """Run full extraction and collect entities and relationships."""
        entities = []
        relationships = []
        for result in modern_saas_extractor.extract():
            entities.extend(result.entities)
            relationships.extend(result.relationships)
        return entities, relationships

    def test_join_key_entities_extracted(self, extraction_results):
        """Join key entities should be extracted from semantic manifest."""
        entities, _ = extraction_results
        join_keys = [e for e in entities if e.type == EntityType.DBT_ENTITY]
        assert len(join_keys) == 18

    def test_join_key_has_properties(self, extraction_results):
        """Join key entities should have name, type, expr, semantic_model."""
        entities, _ = extraction_results
        join_keys = [e for e in entities if e.type == EntityType.DBT_ENTITY]

        # Find the customer FK in mrr model
        mrr_customer = [jk for jk in join_keys if "mrr:entity:customer" in jk.id]
        assert len(mrr_customer) == 1
        jk = mrr_customer[0]
        assert jk.properties["name"] == "customer"
        assert jk.properties["type"] == "foreign"
        assert jk.properties["expr"] == "customer_id"
        assert jk.properties["semantic_model"] == "mrr"

    def test_join_key_primary_type(self, extraction_results):
        """Primary keys should have type='primary'."""
        entities, _ = extraction_results
        join_keys = [e for e in entities if e.type == EntityType.DBT_ENTITY]

        # mrr_record is primary in MRR model
        pk = [jk for jk in join_keys if "mrr:entity:mrr_record" in jk.id]
        assert len(pk) == 1
        assert pk[0].properties["type"] == "primary"

    def test_join_key_entity_id_format(self, extraction_results):
        """Join key entity IDs follow format: {semantic_model_id}:entity:{name}."""
        entities, _ = extraction_results
        join_keys = [e for e in entities if e.type == EntityType.DBT_ENTITY]

        for jk in join_keys:
            assert ":entity:" in jk.id
            assert jk.id.startswith("dbt_semantic_model:")

    def test_has_entity_relationships(self, extraction_results):
        """HAS_ENTITY relationships link semantic models to join keys."""
        _, relationships = extraction_results
        has_entity_rels = [r for r in relationships if r.type == RelationshipType.HAS_ENTITY]
        assert len(has_entity_rels) == 18

    def test_has_entity_properties(self, extraction_results):
        """HAS_ENTITY relationships include entity_type property."""
        _, relationships = extraction_results
        has_entity_rels = [r for r in relationships if r.type == RelationshipType.HAS_ENTITY]

        for rel in has_entity_rels:
            assert "entity_type" in rel.properties
            assert rel.properties["entity_type"] in ("primary", "foreign", "unique", "natural")

    def test_derived_from_relationships_exist(self, extraction_results):
        """DERIVED_FROM relationships should exist from dimensions/measures to columns."""
        _, relationships = extraction_results
        derived_from = [r for r in relationships if r.type == RelationshipType.DERIVED_FROM]

        # Should have relationships from dimensions, measures, and entities to columns
        # Each bare column expr creates 1 DERIVED_FROM, complex exprs may create multiple
        assert len(derived_from) > 0, "Should have DERIVED_FROM relationships"

    def test_dimension_derived_from_column(self, extraction_results):
        """Dimensions should link to physical columns via DERIVED_FROM."""
        _, relationships = extraction_results
        derived_from = [r for r in relationships if r.type == RelationshipType.DERIVED_FROM]

        # mrr dimension "mrr_type" (bare column name) → column mrr_type
        dim_rels = [r for r in derived_from if "dimension:mrr_type" in r.source_id]
        assert len(dim_rels) >= 1
        assert any("mrr_type" in r.target_id for r in dim_rels)

    def test_measure_derived_from_column(self, extraction_results):
        """Measures should link to physical columns via DERIVED_FROM."""
        _, relationships = extraction_results
        derived_from = [r for r in relationships if r.type == RelationshipType.DERIVED_FROM]

        # mrr measure "mrr_amount" (bare column name) → column mrr_amount
        measure_rels = [r for r in derived_from if "measure:mrr_amount" in r.source_id]
        assert len(measure_rels) >= 1
        assert any("mrr_amount" in r.target_id for r in measure_rels)

    def test_join_key_derived_from_column(self, extraction_results):
        """Join key entities should link to physical columns via DERIVED_FROM."""
        _, relationships = extraction_results
        derived_from = [r for r in relationships if r.type == RelationshipType.DERIVED_FROM]

        # mrr entity "customer" (expr: customer_id) → column customer_id
        entity_rels = [r for r in derived_from if "entity:customer" in r.source_id]
        assert len(entity_rels) >= 1
        assert any("customer_id" in r.target_id for r in entity_rels)

    def test_complex_expr_confidence_lower(self, extraction_results):
        """Complex expressions should get confidence 0.95, bare names 1.0."""
        _, relationships = extraction_results
        derived_from = [r for r in relationships if r.type == RelationshipType.DERIVED_FROM]

        # Bare column name dimension: confidence 1.0
        bare_rels = [r for r in derived_from if "dimension:mrr_type" in r.source_id]
        for r in bare_rels:
            assert r.confidence == 1.0

        # Complex expression: "CASE WHEN mrr_type = 'churn' THEN 'Yes' ELSE 'No' END"
        # is_churned dimension uses a CASE expression
        complex_rels = [r for r in derived_from if "dimension:is_churned" in r.source_id]
        for r in complex_rels:
            assert r.confidence == 0.95

    def test_complex_expr_extracts_multiple_columns(self, extraction_results):
        """Complex expressions like CASE should extract all referenced columns."""
        _, relationships = extraction_results
        derived_from = [r for r in relationships if r.type == RelationshipType.DERIVED_FROM]

        # new_mrr measure: "CASE WHEN mrr_type = 'new' THEN mrr_amount ELSE 0 END"
        # Should reference both mrr_type and mrr_amount
        new_mrr_rels = [r for r in derived_from if "measure:new_mrr" in r.source_id]
        target_cols = {r.target_id.split(".")[-1] for r in new_mrr_rels}
        assert "mrr_type" in target_cols
        assert "mrr_amount" in target_cols

    def test_derived_from_target_is_column_id(self, extraction_results):
        """DERIVED_FROM targets should be valid column entity IDs."""
        _, relationships = extraction_results
        derived_from = [r for r in relationships if r.type == RelationshipType.DERIVED_FROM]

        for r in derived_from:
            assert r.target_id.startswith("dbt_column:"), f"Target should be column ID: {r.target_id}"

    def test_all_semantic_models_have_join_keys(self, extraction_results):
        """All 4 semantic models should have at least one join key entity."""
        entities, _ = extraction_results
        join_keys = [e for e in entities if e.type == EntityType.DBT_ENTITY]

        models_with_keys = {jk.properties["semantic_model"] for jk in join_keys}
        assert "mrr" in models_with_keys
        assert "arr" in models_with_keys
        assert "customers" in models_with_keys
        assert "user_activity" in models_with_keys

    def test_shared_entity_names_for_join_discovery(self, extraction_results):
        """Multiple models should share entity names (e.g., 'customer') for join path discovery."""
        entities, _ = extraction_results
        join_keys = [e for e in entities if e.type == EntityType.DBT_ENTITY]

        # Count how many models have a "customer" entity
        customer_keys = [jk for jk in join_keys if jk.properties["name"] == "customer"]
        # mrr, arr, customers, user_activity all have "customer" entity
        assert len(customer_keys) >= 3


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
