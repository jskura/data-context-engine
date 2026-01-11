"""
Integration tests for the lineage strength module.

These tests verify:
- LineageStrengthUpdater with Neo4j (mocked)
- API endpoints behavior
- End-to-end strength calculation flow
"""

import pytest
from unittest.mock import Mock, MagicMock
from datetime import datetime

from knowledge_extraction.lineage_strength import (
    LineageStrengthCalculator,
    LineageStrengthUpdater,
    LineageStrengthConfig,
    LineageSource,
)
from knowledge_extraction.lineage_strength.models import (
    StrengthUpdateSummary,
    UsageData,
)


class TestLineageStrengthUpdater:
    """Integration tests for LineageStrengthUpdater."""

    @pytest.fixture
    def mock_graph_adapter(self):
        """Create a mock graph adapter."""
        adapter = Mock()

        # Mock query method
        def mock_query(query, params=None):
            if "MATCH (source:Entity)-[r:" in query and "RETURN" in query:
                # Return mock lineage relationships
                return [
                    {
                        "source_id": "bq:project.dataset.customers",
                        "target_id": "bq:project.dataset.orders",
                        "type": "TRANSFORMS",
                        "source_system": "dbt",
                        "strength": 1.0
                    },
                    {
                        "source_id": "bq:project.dataset.orders",
                        "target_id": "bq:project.dataset.order_items",
                        "type": "DERIVES_FROM",
                        "source_system": "bigquery",
                        "strength": 0.8
                    }
                ]
            elif "count(r) > 0 as exists" in query:
                # Relationship existence check
                return [{"exists": False}]
            elif "USAGE_CORRELATION" in query and "RETURN" in query:
                # Implicit lineage query
                return []
            elif "SET r.strength" in query:
                # Update query
                return []
            elif "MERGE (source)-[r:USAGE_CORRELATION]->" in query:
                # Create implicit relationship
                return []
            return []

        adapter.query = Mock(side_effect=mock_query)
        return adapter

    @pytest.fixture
    def updater(self, mock_graph_adapter):
        """Create an updater with mocked adapter."""
        return LineageStrengthUpdater(mock_graph_adapter)

    def test_update_all_strengths_no_data(self, updater):
        """Update with no usage data should complete without errors."""
        summary = updater.update_all_strengths(
            usage_stats={},
            co_occurrences=[]
        )

        assert isinstance(summary, StrengthUpdateSummary)
        assert summary.errors == []
        assert summary.completed_at is not None

    def test_update_with_usage_stats(self, updater, mock_graph_adapter):
        """Update with usage stats should calculate strengths."""
        usage_stats = {
            "project.dataset.customers": {
                "query_count": 500,
                "unique_users": 25
            },
            "project.dataset.orders": {
                "query_count": 300,
                "unique_users": 20
            }
        }

        summary = updater.update_all_strengths(
            usage_stats=usage_stats,
            co_occurrences=[]
        )

        assert summary.relationships_updated >= 0
        assert summary.completed_at is not None

    def test_update_with_co_occurrences(self, updater):
        """Update with co-occurrences should discover implicit lineage."""
        co_occurrences = [
            {
                "table1_fqn": "project.dataset.products",
                "table2_fqn": "project.dataset.inventory",
                "co_occurrence_count": 200,
                "join_count": 150,
                "common_users": 15
            }
        ]

        summary = updater.update_all_strengths(
            usage_stats={},
            co_occurrences=co_occurrences
        )

        # Should attempt to create implicit relationships
        assert summary.completed_at is not None

    def test_get_relationship_strength(self, updater, mock_graph_adapter):
        """Should fetch strength for specific relationship."""
        # Setup mock to return strength data
        mock_graph_adapter.query = Mock(return_value=[{
            "relationship_type": "TRANSFORMS",
            "strength": 0.85,
            "confidence": 0.9,
            "explanation": "Test explanation",
            "last_updated": datetime.utcnow()
        }])

        result = updater.get_relationship_strength(
            "bq:project.dataset.source",
            "bq:project.dataset.target"
        )

        assert result is not None
        assert result["strength"] == 0.85
        assert result["confidence"] == 0.9

    def test_recalculate_strength(self, updater, mock_graph_adapter):
        """Should recalculate strength with new usage data."""
        # Setup mock to return existing relationship
        mock_graph_adapter.query = Mock(return_value=[{
            "relationship_type": "TRANSFORMS",
            "strength": 0.5,
            "confidence": 0.5,
            "source_system": "dbt"
        }])

        explanation = updater.recalculate_strength(
            "bq:project.dataset.source",
            "bq:project.dataset.target",
            {"query_count": 1000, "unique_users": 50}
        )

        assert explanation is not None
        assert explanation.final_strength > 0


class TestLineageStrengthCalculatorIntegration:
    """Integration tests for calculator with realistic scenarios."""

    @pytest.fixture
    def calculator(self):
        return LineageStrengthCalculator()

    def test_full_calculation_workflow(self, calculator):
        """Test complete calculation workflow."""
        # Simulate a relationship with full usage data
        usage = UsageData(
            query_count=500,
            unique_users=30,
            last_query_date=datetime.utcnow(),
            window_days=30
        )

        # Calculate for explicit lineage
        result = calculator.calculate_strength(LineageSource.DBT, usage)

        # Verify all fields are populated
        assert result.base_strength == 1.0
        assert result.usage_adjustment > 0
        assert result.time_decay_factor == 1.0  # Recent query
        assert result.confidence > 0.5
        assert result.final_strength > 0.5
        assert len(result.explanation_text) > 0

    def test_multiple_sources_comparison(self, calculator):
        """Compare strength calculations across sources."""
        usage = UsageData(query_count=100, unique_users=10)

        dbt_result = calculator.calculate_strength(LineageSource.DBT, usage)
        dataplex_result = calculator.calculate_strength(LineageSource.DATAPLEX, usage)
        usage_result = calculator.calculate_strength(LineageSource.USAGE_CORRELATION, usage)

        # Explicit sources should have higher base strength
        assert dbt_result.base_strength == dataplex_result.base_strength == 1.0
        assert usage_result.base_strength == 0.3

        # But final strengths depend on usage
        assert dbt_result.final_strength > usage_result.final_strength


class TestEndToEndScenarios:
    """End-to-end tests for realistic usage patterns."""

    def test_scenario_frequently_used_path(self):
        """Scenario: A path that's frequently used together."""
        calculator = LineageStrengthCalculator()

        # Source table queried heavily
        source_usage = UsageData(query_count=10000, unique_users=200)
        source_strength = calculator.calculate_strength(LineageSource.DBT, source_usage)

        # Target table also queried heavily
        target_usage = UsageData(query_count=8000, unique_users=180)
        target_strength = calculator.calculate_strength(LineageSource.DBT, target_usage)

        # Both should have high strength
        assert source_strength.final_strength > 0.8
        assert target_strength.final_strength > 0.8

    def test_scenario_rarely_used_legacy_path(self):
        """Scenario: An old path that's rarely used anymore."""
        from datetime import timedelta

        calculator = LineageStrengthCalculator()

        # Last used 90 days ago, very few queries
        old_usage = UsageData(
            query_count=15,
            unique_users=2,
            last_query_date=datetime.utcnow() - timedelta(days=90)
        )

        result = calculator.calculate_strength(LineageSource.DBT, old_usage)

        # Should have significant decay
        assert result.time_decay_factor < 0.2
        # But still above minimum
        assert result.final_strength >= 0.1

    def test_scenario_implicit_discovery(self):
        """Scenario: Discovering implicit relationship from usage."""
        config = LineageStrengthConfig(min_co_occurrence_for_implicit=20)
        calculator = LineageStrengthCalculator(config)

        from knowledge_extraction.lineage_strength.models import CoOccurrenceData

        # Tables frequently queried together with joins
        co_occurrences = [
            CoOccurrenceData(
                table1_fqn="analytics.users",
                table2_fqn="analytics.events",
                co_occurrence_count=500,
                join_count=400,
                common_users=50
            )
        ]

        discoveries = list(calculator.discover_implicit_lineage(co_occurrences))

        assert len(discoveries) == 1
        assert discoveries[0].confidence > 0.6  # High join ratio
        assert discoveries[0].suggested_strength > 0.1
