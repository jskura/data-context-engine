"""Tests for projection Pydantic models."""

import pytest
from pydantic import ValidationError

from knowledge_extraction.context.projection_models import (
    ComponentSelection,
    GlossarySelection,
    JoinSelection,
    MetricSelection,
    TableSelection,
)


class TestTableSelection:
    def test_defaults(self):
        ts = TableSelection()
        assert ts.layer == "all"
        assert ts.enrich_from == []
        assert ts.include_columns is True

    def test_physical_layer(self):
        ts = TableSelection(layer="physical")
        assert ts.layer == "physical"

    def test_logical_layer(self):
        ts = TableSelection(layer="logical")
        assert ts.layer == "logical"

    def test_invalid_layer(self):
        with pytest.raises(ValidationError):
            TableSelection(layer="invalid")

    def test_enrich_from(self):
        ts = TableSelection(enrich_from=["logical", "business"])
        assert ts.enrich_from == ["logical", "business"]

    def test_no_columns(self):
        ts = TableSelection(include_columns=False)
        assert ts.include_columns is False


class TestJoinSelection:
    def test_defaults(self):
        js = JoinSelection()
        assert js.physical_only is False
        assert js.max_paths == 10

    def test_physical_only(self):
        js = JoinSelection(physical_only=True)
        assert js.physical_only is True

    def test_max_paths_bounds(self):
        js = JoinSelection(max_paths=1)
        assert js.max_paths == 1
        js = JoinSelection(max_paths=50)
        assert js.max_paths == 50

    def test_max_paths_too_low(self):
        with pytest.raises(ValidationError):
            JoinSelection(max_paths=0)

    def test_max_paths_too_high(self):
        with pytest.raises(ValidationError):
            JoinSelection(max_paths=51)


class TestMetricSelection:
    def test_defaults(self):
        ms = MetricSelection()
        assert ms.bind_to_physical is False

    def test_bind(self):
        ms = MetricSelection(bind_to_physical=True)
        assert ms.bind_to_physical is True


class TestGlossarySelection:
    def test_defaults(self):
        gs = GlossarySelection()
        assert gs.grounded is False

    def test_grounded(self):
        gs = GlossarySelection(grounded=True)
        assert gs.grounded is True


class TestComponentSelection:
    def test_all_none_by_default(self):
        cs = ComponentSelection()
        assert cs.tables is None
        assert cs.joins is None
        assert cs.metrics is None
        assert cs.glossary is None
        assert cs.examples is None
        assert cs.subgraph is None

    def test_full_selection_roundtrip(self):
        cs = ComponentSelection(
            tables=TableSelection(layer="physical", include_columns=False),
            joins=JoinSelection(physical_only=True, max_paths=5),
            metrics=MetricSelection(bind_to_physical=True),
            glossary=GlossarySelection(grounded=True),
            examples=True,
            subgraph=False,
        )
        assert cs.tables.layer == "physical"
        assert cs.tables.include_columns is False
        assert cs.joins.physical_only is True
        assert cs.joins.max_paths == 5
        assert cs.metrics.bind_to_physical is True
        assert cs.glossary.grounded is True
        assert cs.examples is True
        assert cs.subgraph is False

    def test_json_roundtrip(self):
        cs = ComponentSelection(
            tables=TableSelection(layer="physical"),
            joins=JoinSelection(physical_only=True, max_paths=15),
            glossary=GlossarySelection(grounded=True),
        )
        data = cs.model_dump()
        cs2 = ComponentSelection(**data)
        assert cs2.tables.layer == "physical"
        assert cs2.joins.physical_only is True
        assert cs2.joins.max_paths == 15
        assert cs2.glossary.grounded is True
        assert cs2.metrics is None
        assert cs2.examples is None

    def test_partial_selection(self):
        cs = ComponentSelection(tables=TableSelection(layer="physical"))
        assert cs.tables is not None
        assert cs.joins is None
        assert cs.glossary is None
