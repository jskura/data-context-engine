"""
E2E tests for entity resolution activation (Phase 21.2).

These tests use mocked storage to verify the resolution pipeline
creates correct SAME_AS edges.
"""

import pytest
from unittest.mock import MagicMock, AsyncMock

from knowledge_extraction.resolution.matching.base import EntityPair, MatchType
from knowledge_extraction.resolution.matching.fqn_matcher import FQNMatcher
from knowledge_extraction.resolution.matching.linked_resource_matcher import LinkedResourceMatcher


class TestResolutionActivation:
    """E2E tests for entity resolution pipeline."""

    @pytest.mark.asyncio
    async def test_fqn_matcher_full_pipeline(self):
        """FQNMatcher resolves BigQuery to dbt through full match pipeline."""
        matcher = FQNMatcher(
            source_properties=["project", "dataset", "table_id"],
            target_properties=["database", "schema", "identifier"],
            confidence_on_match=0.99,
        )

        pairs = [
            EntityPair(
                entity1={
                    "canonical_id": "bigquery:test-project.analytics.users",
                    "properties": {
                        "project": "test-project",
                        "dataset": "analytics",
                        "table_id": "users",
                    },
                },
                entity2={
                    "canonical_id": "dbt:analytics.users",
                    "properties": {
                        "database": "test-project",
                        "schema": "analytics",
                        "identifier": "users",
                    },
                },
            ),
            EntityPair(
                entity1={
                    "canonical_id": "bigquery:test-project.analytics.orders",
                    "properties": {
                        "project": "test-project",
                        "dataset": "analytics",
                        "table_id": "orders",
                    },
                },
                entity2={
                    "canonical_id": "dbt:analytics.stg_orders",
                    "properties": {
                        "database": "test-project",
                        "schema": "analytics",
                        "identifier": "stg_orders",
                    },
                },
            ),
        ]

        results = await matcher.match_batch(pairs)

        # First pair: users matches users
        assert results[0].match_type == MatchType.SAME_AS
        assert results[0].confidence == 0.99

        # Second pair: orders != stg_orders
        assert results[1].match_type == MatchType.NO_MATCH

    @pytest.mark.asyncio
    async def test_linked_resource_full_pipeline(self):
        """LinkedResourceMatcher resolves Dataplex to BigQuery."""
        matcher = LinkedResourceMatcher(confidence_on_match=0.99)

        pair = EntityPair(
            entity1={
                "canonical_id": "bigquery:test-project.analytics.users",
                "properties": {
                    "project": "test-project",
                    "dataset": "analytics",
                    "table_id": "users",
                },
            },
            entity2={
                "canonical_id": (
                    "dataplex:projects/test-project/locations/us"
                    "/entryGroups/default/entries/users"
                ),
                "properties": {
                    "linked_resource": (
                        "//bigquery.googleapis.com/projects/test-project"
                        "/datasets/analytics/tables/users"
                    ),
                },
            },
        )

        result = await matcher.match(pair)
        assert result.match_type == MatchType.SAME_AS
        assert result.confidence == 0.99

    @pytest.mark.asyncio
    async def test_idempotent_matching(self):
        """Running the same match twice should produce the same result."""
        matcher = FQNMatcher(
            source_properties=["project", "dataset", "table_id"],
            target_properties=["database", "schema", "identifier"],
        )

        pair = EntityPair(
            entity1={
                "canonical_id": "bigquery:p.d.t",
                "properties": {"project": "p", "dataset": "d", "table_id": "t"},
            },
            entity2={
                "canonical_id": "dbt:d.t",
                "properties": {"database": "p", "schema": "d", "identifier": "t"},
            },
        )

        result1 = await matcher.match(pair)
        result2 = await matcher.match(pair)

        assert result1.confidence == result2.confidence
        assert result1.match_type == result2.match_type

    @pytest.mark.asyncio
    async def test_confidence_on_same_as(self):
        """SAME_AS edges should carry confidence from the matcher."""
        matcher = FQNMatcher(
            source_properties=["project", "dataset", "table_id"],
            target_properties=["database", "schema", "identifier"],
            confidence_on_match=0.95,
        )

        pair = EntityPair(
            entity1={
                "canonical_id": "bigquery:p.d.t",
                "properties": {"project": "p", "dataset": "d", "table_id": "t"},
            },
            entity2={
                "canonical_id": "dbt:d.t",
                "properties": {"database": "p", "schema": "d", "identifier": "t"},
            },
        )

        result = await matcher.match(pair)
        assert result.confidence == 0.95

    @pytest.mark.asyncio
    async def test_mixed_matchers_pipeline(self):
        """Multiple matchers can work together for different entity types."""
        fqn_matcher = FQNMatcher(
            source_properties=["project", "dataset", "table_id"],
            target_properties=["database", "schema", "identifier"],
        )
        linked_matcher = LinkedResourceMatcher()

        # FQN pair (BigQuery <-> dbt)
        fqn_pair = EntityPair(
            entity1={
                "canonical_id": "bigquery:p.d.users",
                "properties": {"project": "p", "dataset": "d", "table_id": "users"},
            },
            entity2={
                "canonical_id": "dbt:d.users",
                "properties": {"database": "p", "schema": "d", "identifier": "users"},
            },
        )

        # Linked resource pair (BigQuery <-> Dataplex)
        linked_pair = EntityPair(
            entity1={
                "canonical_id": "bigquery:p.d.users",
                "properties": {"project": "p", "dataset": "d", "table_id": "users"},
            },
            entity2={
                "canonical_id": "dataplex:entry/users",
                "properties": {
                    "linked_resource": (
                        "//bigquery.googleapis.com/projects/p"
                        "/datasets/d/tables/users"
                    ),
                },
            },
        )

        fqn_result = await fqn_matcher.match(fqn_pair)
        linked_result = await linked_matcher.match(linked_pair)

        assert fqn_result.match_type == MatchType.SAME_AS
        assert linked_result.match_type == MatchType.SAME_AS
