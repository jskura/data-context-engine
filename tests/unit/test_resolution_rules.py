"""
Unit tests for entity resolution matchers (Phase 21.2).

Tests cover:
- FQNMatcher: property-based FQN matching
- LinkedResourceMatcher: Dataplex URL parsing and matching
"""

import pytest

from knowledge_extraction.resolution.matching.base import EntityPair, MatchType
from knowledge_extraction.resolution.matching.fqn_matcher import FQNMatcher
from knowledge_extraction.resolution.matching.linked_resource_matcher import LinkedResourceMatcher


class TestFQNMatcher:
    """Tests for FQN-based matching."""

    @pytest.fixture
    def matcher(self):
        return FQNMatcher(
            source_properties=["project", "dataset", "table_id"],
            target_properties=["database", "schema", "identifier"],
            confidence_on_match=0.99,
            case_insensitive=True,
        )

    @pytest.mark.asyncio
    async def test_exact_fqn_match_bigquery_dbt(self, matcher):
        """BigQuery project.dataset.table matches dbt database.schema.identifier."""
        pair = EntityPair(
            entity1={
                "canonical_id": "bigquery:my-project.analytics.users",
                "entity_type": "table",
                "source_system": "bigquery",
                "properties": {
                    "project": "my-project",
                    "dataset": "analytics",
                    "table_id": "users",
                },
            },
            entity2={
                "canonical_id": "dbt:analytics.users",
                "entity_type": "dbt_model",
                "source_system": "dbt",
                "properties": {
                    "database": "my-project",
                    "schema": "analytics",
                    "identifier": "users",
                },
            },
        )
        result = await matcher.match(pair)
        assert result.match_type == MatchType.SAME_AS
        assert result.confidence == 0.99

    @pytest.mark.asyncio
    async def test_fqn_mismatch_different_table(self, matcher):
        """Different table names should not match."""
        pair = EntityPair(
            entity1={
                "canonical_id": "bigquery:my-project.analytics.users",
                "properties": {
                    "project": "my-project",
                    "dataset": "analytics",
                    "table_id": "users",
                },
            },
            entity2={
                "canonical_id": "dbt:analytics.orders",
                "properties": {
                    "database": "my-project",
                    "schema": "analytics",
                    "identifier": "orders",
                },
            },
        )
        result = await matcher.match(pair)
        assert result.match_type == MatchType.NO_MATCH
        assert result.confidence == 0.0

    @pytest.mark.asyncio
    async def test_fqn_case_insensitive_match(self, matcher):
        """Matching should be case-insensitive."""
        pair = EntityPair(
            entity1={
                "canonical_id": "bigquery:MY-PROJECT.ANALYTICS.USERS",
                "properties": {
                    "project": "MY-PROJECT",
                    "dataset": "ANALYTICS",
                    "table_id": "USERS",
                },
            },
            entity2={
                "canonical_id": "dbt:analytics.users",
                "properties": {
                    "database": "my-project",
                    "schema": "analytics",
                    "identifier": "users",
                },
            },
        )
        result = await matcher.match(pair)
        assert result.match_type == MatchType.SAME_AS

    @pytest.mark.asyncio
    async def test_fqn_missing_properties_no_match(self, matcher):
        """Missing required properties returns no match."""
        pair = EntityPair(
            entity1={
                "canonical_id": "bigquery:my-project.analytics.users",
                "properties": {"project": "my-project"},
            },
            entity2={
                "canonical_id": "dbt:analytics.users",
                "properties": {
                    "database": "my-project",
                    "schema": "analytics",
                    "identifier": "users",
                },
            },
        )
        result = await matcher.match(pair)
        assert result.match_type == MatchType.NO_MATCH

    @pytest.mark.asyncio
    async def test_fqn_reversed_pair_order(self, matcher):
        """Matcher should work regardless of entity order in pair."""
        pair = EntityPair(
            entity1={
                "canonical_id": "dbt:analytics.users",
                "properties": {
                    "database": "my-project",
                    "schema": "analytics",
                    "identifier": "users",
                },
            },
            entity2={
                "canonical_id": "bigquery:my-project.analytics.users",
                "properties": {
                    "project": "my-project",
                    "dataset": "analytics",
                    "table_id": "users",
                },
            },
        )
        result = await matcher.match(pair)
        assert result.match_type == MatchType.SAME_AS
        assert result.confidence == 0.99

    def test_can_match_with_all_properties(self, matcher):
        """can_match returns True when all properties are present."""
        pair = EntityPair(
            entity1={"properties": {"project": "p", "dataset": "d", "table_id": "t"}},
            entity2={"properties": {"database": "p", "schema": "d", "identifier": "t"}},
        )
        assert matcher.can_match(pair) is True

    def test_can_match_missing_properties(self, matcher):
        """can_match returns False when properties are missing."""
        pair = EntityPair(
            entity1={"properties": {}},
            entity2={"properties": {"database": "p", "schema": "d", "identifier": "t"}},
        )
        assert matcher.can_match(pair) is False


class TestLinkedResourceMatcher:
    """Tests for Dataplex linked_resource matching."""

    @pytest.fixture
    def matcher(self):
        return LinkedResourceMatcher(
            resource_property="linked_resource",
            bigquery_properties=["project", "dataset", "table_id"],
            confidence_on_match=0.99,
        )

    @pytest.mark.asyncio
    async def test_linked_resource_exact_match(self, matcher):
        """Dataplex linked_resource URL matches BigQuery entity."""
        pair = EntityPair(
            entity1={
                "canonical_id": "bigquery:my-project.analytics.users",
                "entity_type": "table",
                "source_system": "bigquery",
                "properties": {
                    "project": "my-project",
                    "dataset": "analytics",
                    "table_id": "users",
                },
            },
            entity2={
                "canonical_id": "dataplex:entry/users",
                "entity_type": "catalog_entry",
                "source_system": "dataplex",
                "properties": {
                    "linked_resource": (
                        "//bigquery.googleapis.com/projects/my-project"
                        "/datasets/analytics/tables/users"
                    ),
                },
            },
        )
        result = await matcher.match(pair)
        assert result.match_type == MatchType.SAME_AS
        assert result.confidence == 0.99

    @pytest.mark.asyncio
    async def test_linked_resource_no_match_different_table(self, matcher):
        """Different table in linked_resource should not match."""
        pair = EntityPair(
            entity1={
                "canonical_id": "bigquery:my-project.analytics.users",
                "properties": {
                    "project": "my-project",
                    "dataset": "analytics",
                    "table_id": "users",
                },
            },
            entity2={
                "canonical_id": "dataplex:entry/orders",
                "properties": {
                    "linked_resource": (
                        "//bigquery.googleapis.com/projects/my-project"
                        "/datasets/analytics/tables/orders"
                    ),
                },
            },
        )
        result = await matcher.match(pair)
        assert result.match_type == MatchType.NO_MATCH

    @pytest.mark.asyncio
    async def test_linked_resource_invalid_format(self, matcher):
        """Malformed linked_resource should return no match, not crash."""
        pair = EntityPair(
            entity1={
                "canonical_id": "bigquery:my-project.analytics.users",
                "properties": {
                    "project": "my-project",
                    "dataset": "analytics",
                    "table_id": "users",
                },
            },
            entity2={
                "canonical_id": "dataplex:entry/users",
                "properties": {"linked_resource": "not-a-valid-url"},
            },
        )
        result = await matcher.match(pair)
        assert result.match_type == MatchType.NO_MATCH

    @pytest.mark.asyncio
    async def test_linked_resource_gcs_ignored(self, matcher):
        """GCS linked_resources should be handled gracefully (no crash)."""
        pair = EntityPair(
            entity1={
                "canonical_id": "bigquery:my-project.analytics.users",
                "properties": {
                    "project": "my-project",
                    "dataset": "analytics",
                    "table_id": "users",
                },
            },
            entity2={
                "canonical_id": "dataplex:entry/bucket",
                "properties": {
                    "linked_resource": "//storage.googleapis.com/buckets/my-bucket",
                },
            },
        )
        result = await matcher.match(pair)
        assert result.match_type == MatchType.NO_MATCH

    @pytest.mark.asyncio
    async def test_linked_resource_reversed_pair_order(self, matcher):
        """Should work with reversed entity order."""
        pair = EntityPair(
            entity1={
                "canonical_id": "dataplex:entry/users",
                "properties": {
                    "linked_resource": (
                        "//bigquery.googleapis.com/projects/my-project"
                        "/datasets/analytics/tables/users"
                    ),
                },
            },
            entity2={
                "canonical_id": "bigquery:my-project.analytics.users",
                "properties": {
                    "project": "my-project",
                    "dataset": "analytics",
                    "table_id": "users",
                },
            },
        )
        result = await matcher.match(pair)
        assert result.match_type == MatchType.SAME_AS
