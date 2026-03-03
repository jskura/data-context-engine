"""Tests for ComponentProjector."""

from unittest.mock import MagicMock

import pytest

from knowledge_extraction.context.projection_models import (
    ComponentSelection,
    GlossarySelection,
    JoinSelection,
    MetricSelection,
    TableSelection,
)
from knowledge_extraction.context.projector import ComponentProjector, _decompose_fqn


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

def _make_table(canonical_id, name="tbl", description=None, columns=None, **kwargs):
    t = {
        "canonical_id": canonical_id,
        "name": name,
        "description": description,
        "relevance_score": kwargs.get("relevance_score", 0.8),
        "columns": columns or [],
    }
    t.update(kwargs)
    return t


def _make_join(tables, conditions=None, confidence=0.9):
    return {
        "tables": tables,
        "conditions": conditions or [],
        "path_confidence": confidence,
    }


def _make_mapping(term_name=None, sql_expression=None, column_references=None):
    return {
        "concept": {"concept": "revenue", "type": "metric"},
        "glossary_term": {
            "term_name": term_name or "Revenue",
            "sql_expression": sql_expression,
        } if term_name else None,
        "column_references": column_references or [],
        "model_references": [],
    }


def _make_context_package(**overrides):
    pkg = {
        "recommended_tables": [],
        "join_paths": [],
        "semantic_mappings": [],
        "metric_definitions": [],
        "example_queries": [{"sql": "SELECT 1"}],
        "subgraph": {"nodes": [], "edges": []},
    }
    pkg.update(overrides)
    return pkg


def _mock_storage(resolution_map=None):
    """Create a mock storage that returns SAME_AS resolution results."""
    storage = MagicMock()
    if resolution_map is None:
        resolution_map = {}

    def query_fn(query, params):
        if "SAME_AS" in query:
            source_ids = params.get("source_ids", [])
            return [
                {"source_id": sid, "target_id": resolution_map[sid]}
                for sid in source_ids
                if sid in resolution_map
            ]
        return []

    storage.query = MagicMock(side_effect=query_fn)
    return storage


# ===========================================================================
# FQN Decomposition
# ===========================================================================

class TestDecomposeFqn:
    def test_standard_fqn(self):
        result = _decompose_fqn("bigquery:myproject.dataset.table_name")
        assert result == {
            "fqn": "myproject.dataset.table_name",
            "project_id": "myproject",
            "dataset_id": "dataset",
            "table_id": "table_name",
        }

    def test_hyphenated_project(self):
        result = _decompose_fqn("bigquery:jsk-dataplex-demo-380508.analytics.dim_customers")
        assert result == {
            "fqn": "jsk-dataplex-demo-380508.analytics.dim_customers",
            "project_id": "jsk-dataplex-demo-380508",
            "dataset_id": "analytics",
            "table_id": "dim_customers",
        }

    def test_non_bq_returns_none(self):
        assert _decompose_fqn("dbt_model:my_model") is None

    def test_malformed_missing_dataset(self):
        assert _decompose_fqn("bigquery:project.table") is None

    def test_empty_string(self):
        assert _decompose_fqn("") is None

    def test_no_prefix(self):
        assert _decompose_fqn("project.dataset.table") is None


# ===========================================================================
# Table Projection
# ===========================================================================

class TestProjectTablesAllLayer:
    def test_all_layer_returns_everything(self):
        tables = [
            _make_table("bigquery:p.d.t1"),
            _make_table("dbt_model:m1"),
        ]
        pkg = _make_context_package(recommended_tables=tables)
        projector = ComponentProjector()
        result = projector.project(
            pkg,
            ComponentSelection(tables=TableSelection(layer="all")),
        )
        assert len(result["tables"]) == 2


class TestProjectTablesPhysical:
    def test_keeps_bq_tables_directly(self):
        tables = [
            _make_table("bigquery:p.d.t1", name="t1"),
            _make_table("bigquery:p.d.t2", name="t2"),
        ]
        pkg = _make_context_package(recommended_tables=tables)
        projector = ComponentProjector()
        result = projector.project(
            pkg,
            ComponentSelection(tables=TableSelection(layer="physical")),
        )
        assert len(result["tables"]) == 2
        assert result["tables"][0]["fqn"] == "p.d.t1"
        assert result["tables"][0]["project_id"] == "p"
        assert result["tables"][0]["dataset_id"] == "d"
        assert result["tables"][0]["table_id"] == "t1"

    def test_skips_non_resolvable(self):
        tables = [
            _make_table("bigquery:p.d.t1"),
            _make_table("dbt_model:my_model"),  # no resolution available
        ]
        pkg = _make_context_package(recommended_tables=tables)
        projector = ComponentProjector()  # no storage
        result = projector.project(
            pkg,
            ComponentSelection(tables=TableSelection(layer="physical")),
        )
        assert len(result["tables"]) == 1
        assert result["tables"][0]["canonical_id"] == "bigquery:p.d.t1"

    def test_resolves_via_same_as(self):
        tables = [
            _make_table("dbt_model:analytics.dim_customers", name="dim_customers"),
        ]
        storage = _mock_storage({
            "dbt_model:analytics.dim_customers": "bigquery:proj.ds.dim_customers",
        })
        pkg = _make_context_package(recommended_tables=tables)
        projector = ComponentProjector(storage=storage)
        result = projector.project(
            pkg,
            ComponentSelection(tables=TableSelection(layer="physical")),
        )
        assert len(result["tables"]) == 1
        t = result["tables"][0]
        assert t["canonical_id"] == "bigquery:proj.ds.dim_customers"
        assert t["fqn"] == "proj.ds.dim_customers"
        assert t["resolved_from"] == "dbt_model:analytics.dim_customers"

    def test_deduplicates_by_fqn(self):
        tables = [
            _make_table("bigquery:p.d.t1", name="t1"),
            _make_table("dbt_model:m1", name="m1"),
        ]
        storage = _mock_storage({
            "dbt_model:m1": "bigquery:p.d.t1",  # resolves to same table
        })
        pkg = _make_context_package(recommended_tables=tables)
        projector = ComponentProjector(storage=storage)
        result = projector.project(
            pkg,
            ComponentSelection(tables=TableSelection(layer="physical")),
        )
        assert len(result["tables"]) == 1
        assert result["tables"][0]["canonical_id"] == "bigquery:p.d.t1"

    def test_no_columns_mode(self):
        tables = [
            _make_table("bigquery:p.d.t1", columns=[{"name": "col1"}]),
        ]
        pkg = _make_context_package(recommended_tables=tables)
        projector = ComponentProjector()
        result = projector.project(
            pkg,
            ComponentSelection(tables=TableSelection(layer="physical", include_columns=False)),
        )
        assert result["tables"][0]["columns"] == []

    def test_malformed_fqn_skipped(self):
        tables = [
            _make_table("bigquery:just-project", name="bad"),
        ]
        pkg = _make_context_package(recommended_tables=tables)
        projector = ComponentProjector()
        result = projector.project(
            pkg,
            ComponentSelection(tables=TableSelection(layer="physical")),
        )
        assert len(result["tables"]) == 0


class TestProjectTablesLogical:
    def test_keeps_logical_tables(self):
        tables = [
            _make_table("bigquery:p.d.t1"),
            _make_table("dbt_model:analytics.dim_customers"),
            _make_table("dbt_source:raw.accounts"),
            _make_table("dataplex_entry:cat.entry"),
        ]
        pkg = _make_context_package(recommended_tables=tables)
        projector = ComponentProjector()
        result = projector.project(
            pkg,
            ComponentSelection(tables=TableSelection(layer="logical")),
        )
        assert len(result["tables"]) == 2  # dbt_model + dbt_source
        ids = [t["canonical_id"] for t in result["tables"]]
        assert "dbt_model:analytics.dim_customers" in ids
        assert "dbt_source:raw.accounts" in ids


# ===========================================================================
# Join Projection
# ===========================================================================

class TestProjectJoins:
    def test_passthrough_when_not_physical_only(self):
        joins = [
            _make_join(["bigquery:p.d.t1", "dbt_model:m1"]),
            _make_join(["bigquery:p.d.t2", "bigquery:p.d.t3"]),
        ]
        pkg = _make_context_package(join_paths=joins)
        projector = ComponentProjector()
        result = projector.project(
            pkg,
            ComponentSelection(joins=JoinSelection(physical_only=False)),
        )
        assert len(result["joins"]) == 2

    def test_physical_only_keeps_bq_pairs(self):
        joins = [
            _make_join(["bigquery:p.d.t1", "bigquery:p.d.t2"]),
            _make_join(["dbt_model:m1", "bigquery:p.d.t3"]),
        ]
        pkg = _make_context_package(join_paths=joins)
        projector = ComponentProjector()  # no storage = can't resolve dbt
        result = projector.project(
            pkg,
            ComponentSelection(joins=JoinSelection(physical_only=True)),
        )
        assert len(result["joins"]) == 1
        assert result["joins"][0]["tables"] == ["bigquery:p.d.t1", "bigquery:p.d.t2"]

    def test_physical_only_resolves_endpoints(self):
        joins = [
            _make_join(["dbt_model:m1", "bigquery:p.d.t2"]),
        ]
        storage = _mock_storage({"dbt_model:m1": "bigquery:p.d.t1"})
        pkg = _make_context_package(join_paths=joins)
        projector = ComponentProjector(storage=storage)
        result = projector.project(
            pkg,
            ComponentSelection(joins=JoinSelection(physical_only=True)),
        )
        assert len(result["joins"]) == 1
        assert result["joins"][0]["tables"] == ["bigquery:p.d.t1", "bigquery:p.d.t2"]

    def test_dedup_by_sorted_pair(self):
        joins = [
            _make_join(["bigquery:p.d.t1", "bigquery:p.d.t2"]),
            _make_join(["bigquery:p.d.t2", "bigquery:p.d.t1"]),  # same pair reversed
        ]
        pkg = _make_context_package(join_paths=joins)
        projector = ComponentProjector()
        result = projector.project(
            pkg,
            ComponentSelection(joins=JoinSelection(physical_only=True)),
        )
        assert len(result["joins"]) == 1

    def test_skips_self_joins(self):
        joins = [
            _make_join(["dbt_model:m1", "bigquery:p.d.t1"]),
        ]
        storage = _mock_storage({"dbt_model:m1": "bigquery:p.d.t1"})
        pkg = _make_context_package(join_paths=joins)
        projector = ComponentProjector(storage=storage)
        result = projector.project(
            pkg,
            ComponentSelection(joins=JoinSelection(physical_only=True)),
        )
        assert len(result["joins"]) == 0

    def test_max_paths_limit(self):
        joins = [
            _make_join([f"bigquery:p.d.t{i}", f"bigquery:p.d.t{i+100}"])
            for i in range(20)
        ]
        pkg = _make_context_package(join_paths=joins)
        projector = ComponentProjector()
        result = projector.project(
            pkg,
            ComponentSelection(joins=JoinSelection(physical_only=True, max_paths=5)),
        )
        assert len(result["joins"]) == 5

    def test_collapsed_through_tracked(self):
        joins = [
            _make_join(["bigquery:p.d.t1", "dbt_model:intermediate", "bigquery:p.d.t2"]),
        ]
        pkg = _make_context_package(join_paths=joins)
        projector = ComponentProjector()
        result = projector.project(
            pkg,
            ComponentSelection(joins=JoinSelection(physical_only=True)),
        )
        assert len(result["joins"]) == 1
        assert result["joins"][0]["collapsed_through"] == ["dbt_model:intermediate"]


# ===========================================================================
# Glossary Projection
# ===========================================================================

class TestProjectGlossary:
    def test_all_when_not_grounded(self):
        mappings = [
            _make_mapping("Revenue", sql_expression="SUM(amount)"),
            _make_mapping("Customer", sql_expression=None),
        ]
        pkg = _make_context_package(semantic_mappings=mappings)
        projector = ComponentProjector()
        result = projector.project(
            pkg,
            ComponentSelection(glossary=GlossarySelection(grounded=False)),
        )
        assert len(result["glossary"]) == 2

    def test_grounded_filters_to_sql_expression(self):
        mappings = [
            _make_mapping("Revenue", sql_expression="SUM(amount)"),
            _make_mapping("Customer", sql_expression=None),
        ]
        pkg = _make_context_package(semantic_mappings=mappings)
        projector = ComponentProjector()
        result = projector.project(
            pkg,
            ComponentSelection(glossary=GlossarySelection(grounded=True)),
        )
        assert len(result["glossary"]) == 1
        assert result["glossary"][0]["glossary_term"]["term_name"] == "Revenue"

    def test_grounded_includes_column_references(self):
        mappings = [
            _make_mapping("Segment", sql_expression=None, column_references=["col:segment"]),
        ]
        pkg = _make_context_package(semantic_mappings=mappings)
        projector = ComponentProjector()
        result = projector.project(
            pkg,
            ComponentSelection(glossary=GlossarySelection(grounded=True)),
        )
        assert len(result["glossary"]) == 1

    def test_grounded_excludes_ungrounded(self):
        mappings = [
            _make_mapping(term_name=None),  # no glossary term at all
        ]
        pkg = _make_context_package(semantic_mappings=mappings)
        projector = ComponentProjector()
        result = projector.project(
            pkg,
            ComponentSelection(glossary=GlossarySelection(grounded=True)),
        )
        assert len(result["glossary"]) == 0


# ===========================================================================
# Metrics Projection (Phase 1: pass-through)
# ===========================================================================

class TestProjectMetrics:
    def test_passthrough(self):
        metrics = [{"name": "total_revenue"}, {"name": "total_customers"}]
        pkg = _make_context_package(metric_definitions=metrics)
        projector = ComponentProjector()
        result = projector.project(
            pkg,
            ComponentSelection(metrics=MetricSelection()),
        )
        assert result["metrics"] == metrics


# ===========================================================================
# Examples and Subgraph
# ===========================================================================

class TestProjectExamplesSubgraph:
    def test_examples_included(self):
        pkg = _make_context_package(example_queries=[{"sql": "SELECT 1"}])
        projector = ComponentProjector()
        result = projector.project(pkg, ComponentSelection(examples=True))
        assert result["examples"] == [{"sql": "SELECT 1"}]

    def test_examples_omitted_when_none(self):
        pkg = _make_context_package()
        projector = ComponentProjector()
        result = projector.project(pkg, ComponentSelection(examples=None))
        assert "examples" not in result

    def test_subgraph_included(self):
        pkg = _make_context_package(subgraph={"nodes": [1], "edges": [2]})
        projector = ComponentProjector()
        result = projector.project(pkg, ComponentSelection(subgraph=True))
        assert result["subgraph"] == {"nodes": [1], "edges": [2]}

    def test_subgraph_omitted_when_none(self):
        pkg = _make_context_package()
        projector = ComponentProjector()
        result = projector.project(pkg, ComponentSelection(subgraph=None))
        assert "subgraph" not in result


# ===========================================================================
# Graceful Degradation
# ===========================================================================

class TestGracefulDegradation:
    def test_no_storage_skips_non_bq(self):
        tables = [
            _make_table("bigquery:p.d.t1"),
            _make_table("dbt_model:m1"),
        ]
        pkg = _make_context_package(recommended_tables=tables)
        projector = ComponentProjector(storage=None)
        result = projector.project(
            pkg,
            ComponentSelection(tables=TableSelection(layer="physical")),
        )
        assert len(result["tables"]) == 1

    def test_storage_error_graceful(self):
        storage = MagicMock()
        storage.query = MagicMock(side_effect=Exception("Connection lost"))
        tables = [
            _make_table("bigquery:p.d.t1"),
            _make_table("dbt_model:m1"),
        ]
        pkg = _make_context_package(recommended_tables=tables)
        projector = ComponentProjector(storage=storage)
        result = projector.project(
            pkg,
            ComponentSelection(tables=TableSelection(layer="physical")),
        )
        # Should still include direct BQ tables
        assert len(result["tables"]) == 1
        assert result["tables"][0]["canonical_id"] == "bigquery:p.d.t1"

    def test_empty_context_package(self):
        pkg = _make_context_package()
        projector = ComponentProjector()
        result = projector.project(
            pkg,
            ComponentSelection(
                tables=TableSelection(layer="physical"),
                joins=JoinSelection(physical_only=True),
                glossary=GlossarySelection(grounded=True),
            ),
        )
        assert result["tables"] == []
        assert result["joins"] == []
        assert result["glossary"] == []


# ===========================================================================
# Provenance
# ===========================================================================

class TestProvenance:
    def test_provenance_tracks_components(self):
        pkg = _make_context_package(
            recommended_tables=[_make_table("bigquery:p.d.t1")],
            join_paths=[_make_join(["bigquery:p.d.t1", "bigquery:p.d.t2"])],
        )
        projector = ComponentProjector()
        result = projector.project(
            pkg,
            ComponentSelection(
                tables=TableSelection(layer="physical"),
                joins=JoinSelection(physical_only=True),
            ),
        )
        prov = result["provenance"]
        assert "tables" in prov["components_requested"]
        assert "joins" in prov["components_requested"]
        assert prov["tables_original"] == 1
        assert prov["tables_projected"] == 1
        assert prov["join_paths_original"] == 1
        assert prov["join_paths_projected"] == 1

    def test_provenance_omits_unrequested(self):
        pkg = _make_context_package()
        projector = ComponentProjector()
        result = projector.project(
            pkg,
            ComponentSelection(tables=TableSelection()),
        )
        prov = result["provenance"]
        assert "tables" in prov["components_requested"]
        assert "joins" not in prov["components_requested"]
