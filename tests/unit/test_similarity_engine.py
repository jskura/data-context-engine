"""
Unit tests for the Entity Similarity Engine.

Tests cover:
- Jaccard column overlap algorithm
- Name similarity algorithms (Levenshtein, Jaro-Winkler, Token)
- Schema structure similarity
- Statistical similarity
- Composite similarity calculation
- SimilarityScore model
- Cache functionality
"""

import pytest
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch

from knowledge_extraction.similarity import (
    # Algorithms
    jaccard_column_overlap,
    get_matching_columns,
    levenshtein_similarity,
    jaro_winkler_similarity,
    token_similarity,
    tokenize,
    name_similarity,
    normalize_column_name,
    normalize_type,
    schema_structure_similarity,
    statistical_similarity,
    composite_similarity,
    lineage_overlap_similarity,
    neighbor_overlap_similarity,
    tag_overlap_similarity,
    # Models
    ColumnSchema,
    EntityData,
    SimilarityScore,
    SimilarityWeights,
    StatisticalProfile,
    EntityNotFoundError,
    SimilarityCalculationError,
    # Cache
    SimilarityCache,
    LRUCache,
    CacheConfig,
    # Engine
    SimilarityEngine,
)


# ============================================================================
# Jaccard Column Overlap Tests
# ============================================================================

class TestJaccardColumnOverlap:
    """Tests for Jaccard column overlap algorithm."""

    def test_identical_columns_returns_1(self):
        """Identical column sets should return 1.0."""
        cols = {"user_id", "email", "name"}
        assert jaccard_column_overlap(cols, cols) == 1.0

    def test_no_overlap_returns_0(self):
        """No common columns should return 0.0."""
        cols_a = {"user_id", "email"}
        cols_b = {"product_id", "price"}
        assert jaccard_column_overlap(cols_a, cols_b) == 0.0

    def test_partial_overlap(self):
        """Partial overlap calculates correctly."""
        cols_a = {"user_id", "email", "name"}  # 3 columns
        cols_b = {"user_id", "email", "age"}   # 3 columns, 2 common
        # Jaccard = 2 / 4 = 0.5
        assert jaccard_column_overlap(cols_a, cols_b) == 0.5

    def test_ignores_metadata_columns(self):
        """Metadata columns should be ignored by default."""
        cols_a = {"user_id", "email", "created_at", "_metadata"}
        cols_b = {"user_id", "email", "updated_at", "_loaded_at"}
        # After ignoring default metadata: should have good overlap
        result = jaccard_column_overlap(cols_a, cols_b)
        assert result > 0.5  # user_id, email match

    def test_custom_ignore_columns(self):
        """Custom ignore columns should be excluded."""
        cols_a = {"user_id", "email", "temp_col"}
        cols_b = {"user_id", "email", "debug_col"}
        result = jaccard_column_overlap(
            cols_a, cols_b,
            ignore_columns={"temp_col", "debug_col"}
        )
        assert result == 1.0  # Only user_id, email compared

    def test_empty_sets_returns_0(self):
        """Empty column sets should return 0.0."""
        assert jaccard_column_overlap(set(), set()) == 0.0
        assert jaccard_column_overlap({"a"}, set()) == 0.0
        assert jaccard_column_overlap(set(), {"b"}) == 0.0

    def test_case_insensitive_with_normalization(self):
        """Normalization should make comparison case-insensitive."""
        cols_a = {"User_ID", "Email"}
        cols_b = {"user_id", "email"}
        result = jaccard_column_overlap(cols_a, cols_b, normalize=True)
        assert result == 1.0


class TestGetMatchingColumns:
    """Tests for get_matching_columns helper."""

    def test_returns_matching_columns(self):
        """Should return list of matching column names."""
        cols_a = {"user_id", "email", "name"}
        cols_b = {"user_id", "email", "age"}
        matching = get_matching_columns(cols_a, cols_b)
        assert sorted(matching) == ["email", "user_id"]

    def test_empty_when_no_match(self):
        """Should return empty list when no columns match."""
        cols_a = {"a", "b"}
        cols_b = {"c", "d"}
        assert get_matching_columns(cols_a, cols_b) == []


# ============================================================================
# Name Similarity Tests
# ============================================================================

class TestLevenshteinSimilarity:
    """Tests for Levenshtein similarity."""

    def test_identical_names_returns_1(self):
        """Identical names should return 1.0."""
        assert levenshtein_similarity("users", "users") == 1.0

    def test_single_edit_high_similarity(self):
        """Single character difference should have high similarity."""
        # "users" -> "user" = 1 edit, max_len = 5
        result = levenshtein_similarity("users", "user")
        assert 0.79 < result < 0.81  # ~0.8

    def test_completely_different_low_similarity(self):
        """Completely different strings should have low similarity."""
        result = levenshtein_similarity("abc", "xyz")
        assert result < 0.5

    def test_empty_strings(self):
        """Empty strings should return 0."""
        assert levenshtein_similarity("", "test") == 0.0
        assert levenshtein_similarity("test", "") == 0.0
        assert levenshtein_similarity("", "") == 0.0

    def test_case_insensitive(self):
        """Should be case insensitive."""
        assert levenshtein_similarity("Users", "users") == 1.0


class TestJaroWinklerSimilarity:
    """Tests for Jaro-Winkler similarity."""

    def test_identical_names_returns_1(self):
        """Identical names should return 1.0."""
        assert jaro_winkler_similarity("users", "users") == 1.0

    def test_common_prefix_bonus(self):
        """Common prefix should boost similarity."""
        # Same prefix "stg_" should give bonus
        with_prefix = jaro_winkler_similarity("stg_users", "stg_customers")
        without_prefix = jaro_winkler_similarity("users", "customers")
        assert with_prefix >= without_prefix

    def test_empty_strings(self):
        """Empty strings should return 0."""
        assert jaro_winkler_similarity("", "test") == 0.0
        assert jaro_winkler_similarity("test", "") == 0.0


class TestTokenSimilarity:
    """Tests for token-based similarity."""

    def test_identical_tokens_returns_1(self):
        """Identical tokens should return 1.0."""
        assert token_similarity("user_orders", "user_orders") == 1.0

    def test_reordered_tokens_returns_1(self):
        """Reordered tokens should return 1.0."""
        result = token_similarity("user_order_details", "order_user_details")
        assert result == 1.0

    def test_partial_match(self):
        """Partial token match should give partial score."""
        result = token_similarity("user_orders", "user_items")
        assert 0.3 < result < 0.7  # "user" matches, "orders"/"items" don't

    def test_empty_strings(self):
        """Empty strings should return 0."""
        assert token_similarity("", "test") == 0.0


class TestTokenize:
    """Tests for tokenize helper."""

    def test_underscore_splitting(self):
        """Should split on underscores."""
        assert tokenize("user_order_details") == ["user", "order", "details"]

    def test_camelcase_splitting(self):
        """Should split camelCase."""
        assert tokenize("userOrderDetails") == ["user", "order", "details"]

    def test_mixed_splitting(self):
        """Should handle mixed patterns."""
        result = tokenize("stg_userOrders")
        assert "stg" in result
        assert "user" in result
        assert "orders" in result


class TestNameSimilarity:
    """Tests for ensemble name similarity."""

    def test_identical_returns_1(self):
        """Identical names should return 1.0."""
        result = name_similarity("users", "users", algorithm="ensemble")
        assert result == 1.0

    def test_specific_algorithm(self):
        """Should use specified algorithm."""
        result_lev = name_similarity("test", "text", algorithm="levenshtein")
        result_jw = name_similarity("test", "text", algorithm="jaro_winkler")
        result_tok = name_similarity("test", "text", algorithm="token")
        # All should be reasonable scores but may differ slightly
        assert 0.5 < result_lev < 1.0
        assert 0.5 < result_jw < 1.0

    def test_invalid_algorithm_raises(self):
        """Should raise for unknown algorithm."""
        with pytest.raises(ValueError):
            name_similarity("a", "b", algorithm="unknown")


# ============================================================================
# Schema Structure Similarity Tests
# ============================================================================

class TestNormalizeType:
    """Tests for type normalization."""

    def test_string_types(self):
        """String-like types should normalize to STRING."""
        assert normalize_type("VARCHAR") == "STRING"
        assert normalize_type("TEXT") == "STRING"
        assert normalize_type("NVARCHAR") == "STRING"

    def test_integer_types(self):
        """Integer types should normalize to INTEGER."""
        assert normalize_type("INT") == "INTEGER"
        assert normalize_type("INT64") == "INTEGER"
        assert normalize_type("BIGINT") == "INTEGER"

    def test_float_types(self):
        """Float types should normalize to FLOAT."""
        assert normalize_type("DECIMAL") == "FLOAT"
        assert normalize_type("FLOAT64") == "FLOAT"
        assert normalize_type("NUMERIC") == "FLOAT"

    def test_parameterized_types(self):
        """Should handle parameterized types."""
        assert normalize_type("VARCHAR(255)") == "STRING"
        assert normalize_type("DECIMAL(10,2)") == "FLOAT"


class TestSchemaStructureSimilarity:
    """Tests for schema structure similarity."""

    def test_identical_schemas(self):
        """Identical schemas should return ~1.0 (floating point tolerance)."""
        schema = [
            ColumnSchema("id", "INTEGER", False, 0, True),
            ColumnSchema("name", "STRING", True, 1),
        ]
        result = schema_structure_similarity(schema, schema)
        assert result > 0.99  # Allow for floating point precision

    def test_same_types_different_names(self):
        """Same types but different names should have high similarity."""
        schema_a = [
            ColumnSchema("id", "INTEGER", False, 0, True),
            ColumnSchema("name", "STRING", True, 1),
        ]
        schema_b = [
            ColumnSchema("user_id", "INTEGER", False, 0, True),
            ColumnSchema("full_name", "STRING", True, 1),
        ]
        result = schema_structure_similarity(schema_a, schema_b)
        assert result > 0.8  # High similarity due to same structure

    def test_different_types_lower_similarity(self):
        """Different type distributions should lower similarity."""
        schema_a = [
            ColumnSchema("id", "INTEGER", False, 0),
            ColumnSchema("name", "STRING", True, 1),
        ]
        schema_b = [
            ColumnSchema("id", "STRING", False, 0),  # Different type
            ColumnSchema("count", "FLOAT", True, 1),  # Different type
        ]
        result = schema_structure_similarity(schema_a, schema_b)
        assert result < 0.9  # Lower due to type mismatches (but still similar structure)

    def test_empty_schemas(self):
        """Empty schemas should return 0."""
        assert schema_structure_similarity([], []) == 0.0
        assert schema_structure_similarity([ColumnSchema("a", "INT", True, 0)], []) == 0.0


# ============================================================================
# Statistical Similarity Tests
# ============================================================================

class TestStatisticalSimilarity:
    """Tests for statistical similarity."""

    def test_similar_row_counts(self):
        """Similar row counts should have high similarity."""
        profile_a = StatisticalProfile(row_count=1_000_000)
        profile_b = StatisticalProfile(row_count=1_200_000)
        result = statistical_similarity(profile_a, profile_b)
        assert result > 0.8

    def test_different_magnitudes(self):
        """Different orders of magnitude should lower similarity."""
        profile_a = StatisticalProfile(row_count=100)
        profile_b = StatisticalProfile(row_count=1_000_000)
        result = statistical_similarity(profile_a, profile_b)
        assert result < 0.7

    def test_missing_stats_returns_neutral(self):
        """Missing statistics should return neutral score (0.5)."""
        profile_a = StatisticalProfile()
        profile_b = StatisticalProfile()
        result = statistical_similarity(profile_a, profile_b)
        assert result == 0.5

    def test_none_profiles(self):
        """None profiles should return neutral."""
        result = statistical_similarity(None, None)
        assert result == 0.5


# ============================================================================
# Composite Similarity Tests
# ============================================================================

class TestCompositeSimilarity:
    """Tests for composite similarity calculation."""

    def test_returns_similarity_score(self):
        """Should return SimilarityScore object."""
        entity_a = EntityData(
            entity_id="test:a",
            name="users",
            entity_type="table",
            source_system="test",
            column_names={"id", "email", "name"},
            schema=[
                ColumnSchema("id", "INTEGER", False, 0),
                ColumnSchema("email", "STRING", True, 1),
                ColumnSchema("name", "STRING", True, 2),
            ]
        )
        entity_b = EntityData(
            entity_id="test:b",
            name="customers",
            entity_type="table",
            source_system="test",
            column_names={"id", "email", "status"},
            schema=[
                ColumnSchema("id", "INTEGER", False, 0),
                ColumnSchema("email", "STRING", True, 1),
                ColumnSchema("status", "STRING", True, 2),
            ]
        )

        result = composite_similarity(entity_a, entity_b)

        assert isinstance(result, SimilarityScore)
        assert result.entity_a_id == "test:a"
        assert result.entity_b_id == "test:b"
        assert 0.0 <= result.overall_score <= 1.0
        assert "id" in result.matching_columns
        assert "email" in result.matching_columns

    def test_custom_weights(self):
        """Should apply custom weights."""
        entity_a = EntityData(
            entity_id="test:a",
            name="same_name",
            entity_type="table",
            source_system="test",
            column_names={"a", "b", "c"}
        )
        entity_b = EntityData(
            entity_id="test:b",
            name="same_name",
            entity_type="table",
            source_system="test",
            column_names={"x", "y", "z"}  # No column overlap
        )

        # Weight heavily towards name (where they match perfectly)
        weights = SimilarityWeights(
            column_overlap=0.0,
            name_similarity=1.0,
            schema_structure=0.0,
            statistical=0.0,
            lineage_overlap=0.0,
            neighbor_similarity=0.0,
            tag_overlap=0.0,
        )
        result = composite_similarity(entity_a, entity_b, weights)

        assert result.overall_score == 1.0  # Name matches perfectly


# ============================================================================
# SimilarityScore Model Tests
# ============================================================================

class TestSimilarityScore:
    """Tests for SimilarityScore model."""

    def test_to_relationship_properties(self):
        """Should convert to Neo4j relationship properties."""
        score = SimilarityScore(
            entity_a_id="test:a",
            entity_b_id="test:b",
            overall_score=0.85,
            column_overlap=0.90,
            name_similarity=0.70,
            schema_structure=0.88,
            statistical=0.80,
            matching_columns=["id", "email"]
        )

        props = score.to_relationship_properties()

        assert props["confidence"] == 0.85
        assert props["column_overlap_score"] == 0.90
        assert props["name_similarity_score"] == 0.70
        assert props["structure_score"] == 0.88
        assert props["statistical_score"] == 0.80
        assert props["matching_columns"] == ["id", "email"]

    def test_components_property(self):
        """Should provide components as dictionary."""
        score = SimilarityScore(
            entity_a_id="a",
            entity_b_id="b",
            overall_score=0.8,
            column_overlap=0.9,
            name_similarity=0.7,
            schema_structure=0.8,
            statistical=0.7,
            lineage_overlap=0.5,
            neighbor_similarity=0.4,
            tag_overlap=0.6,
        )

        components = score.components

        assert components["column_overlap"] == 0.9
        assert components["name_similarity"] == 0.7
        assert components["schema_structure"] == 0.8
        assert components["statistical"] == 0.7
        assert components["lineage_overlap"] == 0.5
        assert components["neighbor_similarity"] == 0.4
        assert components["tag_overlap"] == 0.6


# ============================================================================
# SimilarityWeights Tests
# ============================================================================

class TestSimilarityWeights:
    """Tests for SimilarityWeights model."""

    def test_default_weights_sum_to_1(self):
        """Default weights should sum to 1.0."""
        weights = SimilarityWeights()
        total = (weights.column_overlap + weights.name_similarity +
                 weights.schema_structure + weights.statistical +
                 weights.lineage_overlap + weights.neighbor_similarity +
                 weights.tag_overlap)
        assert abs(total - 1.0) < 0.01

    def test_invalid_weights_raises(self):
        """Weights not summing to 1.0 should raise."""
        with pytest.raises(ValueError):
            SimilarityWeights(
                column_overlap=0.5,
                name_similarity=0.5,
                schema_structure=0.5,
                statistical=0.5,
                lineage_overlap=0.0,
                neighbor_similarity=0.0,
                tag_overlap=0.0,  # Sum = 2.0
            )

    def test_to_dict(self):
        """Should convert to dictionary."""
        weights = SimilarityWeights()
        d = weights.to_dict()
        assert "column_overlap" in d
        assert "name_similarity" in d
        assert "schema_structure" in d
        assert "statistical" in d
        assert "lineage_overlap" in d
        assert "neighbor_similarity" in d
        assert "tag_overlap" in d


# ============================================================================
# Cache Tests
# ============================================================================

class TestLRUCache:
    """Tests for LRU cache."""

    def test_set_and_get(self):
        """Should store and retrieve values."""
        cache = LRUCache(max_size=10, default_ttl=3600)
        cache.set("key1", "value1")
        assert cache.get("key1") == "value1"

    def test_get_missing_returns_none(self):
        """Missing key should return None."""
        cache = LRUCache(max_size=10)
        assert cache.get("nonexistent") is None

    def test_eviction_on_max_size(self):
        """Should evict oldest when max size reached."""
        cache = LRUCache(max_size=2, default_ttl=3600)
        cache.set("a", 1)
        cache.set("b", 2)
        cache.set("c", 3)  # Should evict "a"

        assert cache.get("a") is None
        assert cache.get("b") == 2
        assert cache.get("c") == 3

    def test_lru_ordering(self):
        """Accessed items should be kept longer."""
        cache = LRUCache(max_size=2, default_ttl=3600)
        cache.set("a", 1)
        cache.set("b", 2)
        cache.get("a")  # Access "a", making it more recent
        cache.set("c", 3)  # Should evict "b" (least recently used)

        assert cache.get("a") == 1
        assert cache.get("b") is None
        assert cache.get("c") == 3

    def test_delete(self):
        """Should delete keys."""
        cache = LRUCache(max_size=10)
        cache.set("key", "value")
        assert cache.delete("key") is True
        assert cache.get("key") is None

    def test_clear(self):
        """Should clear all entries."""
        cache = LRUCache(max_size=10)
        cache.set("a", 1)
        cache.set("b", 2)
        count = cache.clear()
        assert count == 2
        assert cache.get("a") is None
        assert cache.get("b") is None


class TestSimilarityCache:
    """Tests for SimilarityCache."""

    @pytest.fixture
    def cache(self):
        """Create a test cache."""
        config = CacheConfig(
            entity_cache_ttl_seconds=60,
            score_cache_ttl_seconds=60,
            similar_cache_ttl_seconds=60
        )
        return SimilarityCache(config=config)

    @pytest.mark.asyncio
    async def test_entity_data_caching(self, cache):
        """Should cache entity data."""
        entity = EntityData(
            entity_id="test:entity",
            name="test",
            entity_type="table",
            source_system="test"
        )

        # Set and get
        await cache.set_entity_data("test:entity", entity)
        result = await cache.get_entity_data("test:entity")

        assert result is not None
        assert result.entity_id == "test:entity"
        assert result.name == "test"

    @pytest.mark.asyncio
    async def test_similarity_score_caching(self, cache):
        """Should cache similarity scores."""
        score = SimilarityScore(
            entity_a_id="test:a",
            entity_b_id="test:b",
            overall_score=0.85,
            column_overlap=0.9,
            name_similarity=0.8,
            schema_structure=0.85,
            statistical=0.8
        )

        # Set and get
        await cache.set_similarity_score(score)
        result = await cache.get_similarity_score("test:a", "test:b")

        assert result is not None
        assert result.overall_score == 0.85

    @pytest.mark.asyncio
    async def test_similarity_score_symmetric_key(self, cache):
        """Should use same cache key regardless of order."""
        score = SimilarityScore(
            entity_a_id="test:a",
            entity_b_id="test:b",
            overall_score=0.85,
            column_overlap=0.9,
            name_similarity=0.8,
            schema_structure=0.85,
            statistical=0.8
        )

        await cache.set_similarity_score(score)

        # Should find it with reversed order
        result = await cache.get_similarity_score("test:b", "test:a")
        assert result is not None
        assert result.overall_score == 0.85

    @pytest.mark.asyncio
    async def test_invalidate_entity(self, cache):
        """Should invalidate entity and related caches."""
        entity = EntityData(
            entity_id="test:entity",
            name="test",
            entity_type="table",
            source_system="test"
        )

        await cache.set_entity_data("test:entity", entity)
        count = await cache.invalidate_entity("test:entity")

        assert count > 0
        assert await cache.get_entity_data("test:entity") is None


# ============================================================================
# Engine Tests (with mocked storage)
# ============================================================================

class TestSimilarityEngine:
    """Tests for SimilarityEngine with mocked storage."""

    @pytest.fixture
    def mock_storage(self):
        """Create mock storage adapter."""
        storage = MagicMock()
        storage.execute_query = MagicMock(return_value=[])
        return storage

    @pytest.fixture
    def engine(self, mock_storage):
        """Create engine with mock storage."""
        return SimilarityEngine(storage=mock_storage)

    @pytest.mark.asyncio
    async def test_compare_entities_not_found(self, engine, mock_storage):
        """Should raise EntityNotFoundError for missing entities."""
        mock_storage.execute_query.return_value = []

        with pytest.raises(EntityNotFoundError):
            await engine.compare("nonexistent:a", "nonexistent:b")

    @pytest.mark.asyncio
    async def test_get_entity_data_caches_result(self, engine, mock_storage):
        """Should cache entity data after fetching."""
        mock_storage.execute_query.return_value = [{
            "entity_id": "test:entity",
            "name": "test",
            "entity_type": "table",
            "source_system": "bigquery",
            "properties": {},
            "columns": [
                {"name": "id", "data_type": "INTEGER", "nullable": False, "position": 0}
            ]
        }]

        # First call should query storage
        result1 = await engine.get_entity_data("test:entity")
        assert result1 is not None
        assert mock_storage.execute_query.call_count == 1

        # Second call should use cache
        result2 = await engine.get_entity_data("test:entity")
        assert result2 is not None
        assert mock_storage.execute_query.call_count == 1  # Still 1

    @pytest.mark.asyncio
    async def test_compare_calculates_similarity(self, engine, mock_storage):
        """Should calculate similarity between two entities."""
        # Mock entity data responses
        mock_storage.execute_query.side_effect = [
            # First entity
            [{
                "entity_id": "test:a",
                "name": "users",
                "entity_type": "table",
                "source_system": "test",
                "properties": {},
                "columns": [
                    {"name": "id", "data_type": "INTEGER", "nullable": False, "position": 0},
                    {"name": "email", "data_type": "STRING", "nullable": True, "position": 1},
                ]
            }],
            # Second entity
            [{
                "entity_id": "test:b",
                "name": "customers",
                "entity_type": "table",
                "source_system": "test",
                "properties": {},
                "columns": [
                    {"name": "id", "data_type": "INTEGER", "nullable": False, "position": 0},
                    {"name": "email", "data_type": "STRING", "nullable": True, "position": 1},
                    {"name": "status", "data_type": "STRING", "nullable": True, "position": 2},
                ]
            }]
        ]

        result = await engine.compare("test:a", "test:b")

        assert isinstance(result, SimilarityScore)
        assert result.entity_a_id == "test:a"
        assert result.entity_b_id == "test:b"
        assert 0.0 <= result.overall_score <= 1.0
        assert "id" in result.matching_columns
        assert "email" in result.matching_columns


# ============================================================================
# Edge Cases
# ============================================================================

class TestEdgeCases:
    """Tests for edge cases and boundary conditions."""

    def test_single_column_overlap(self):
        """Single column should still calculate overlap."""
        cols_a = {"only_column"}
        cols_b = {"only_column"}
        assert jaccard_column_overlap(cols_a, cols_b) == 1.0

    def test_very_long_names(self):
        """Should handle very long entity names."""
        long_a = "a" * 1000
        long_b = "a" * 1000
        assert levenshtein_similarity(long_a, long_b) == 1.0

    def test_special_characters_in_names(self):
        """Should handle special characters in names."""
        result = tokenize("my-table_v2.0")
        # Should contain the expected tokens (exact ordering may vary)
        assert "my" in result
        assert "table" in result
        # Numbers may be split depending on implementation

    def test_unicode_in_names(self):
        """Should handle unicode characters."""
        result = levenshtein_similarity("données", "donnees")
        assert result > 0.8

    def test_extreme_row_count_difference(self):
        """Should handle extreme row count differences."""
        profile_a = StatisticalProfile(row_count=1)
        profile_b = StatisticalProfile(row_count=1_000_000_000)
        result = statistical_similarity(profile_a, profile_b)
        assert 0.0 <= result <= 1.0  # Should not crash


# ============================================================================
# Graph-Aware Similarity Algorithm Tests
# ============================================================================

class TestLineageOverlapSimilarity:
    """Tests for lineage overlap Jaccard similarity."""

    def test_identical_lineage_returns_1(self):
        """Identical lineage sets should return 1.0."""
        a = {"table:x", "table:y", "table:z"}
        assert lineage_overlap_similarity(a, a) == 1.0

    def test_no_overlap_returns_0(self):
        """No common lineage neighbors should return 0.0."""
        a = {"table:a", "table:b"}
        b = {"table:c", "table:d"}
        assert lineage_overlap_similarity(a, b) == 0.0

    def test_partial_overlap(self):
        """Partial overlap calculates correctly."""
        a = {"table:a", "table:b", "table:c"}
        b = {"table:b", "table:c", "table:d"}
        # Jaccard = 2 / 4 = 0.5
        assert lineage_overlap_similarity(a, b) == 0.5

    def test_empty_sets_returns_0(self):
        """Empty sets should return 0.0."""
        assert lineage_overlap_similarity(set(), set()) == 0.0
        assert lineage_overlap_similarity({"a"}, set()) == 0.0
        assert lineage_overlap_similarity(set(), {"b"}) == 0.0


class TestNeighborOverlapSimilarity:
    """Tests for neighbor overlap Jaccard similarity."""

    def test_identical_neighbors_returns_1(self):
        a = {"node:1", "node:2"}
        assert neighbor_overlap_similarity(a, a) == 1.0

    def test_empty_sets_returns_0(self):
        assert neighbor_overlap_similarity(set(), set()) == 0.0

    def test_partial_overlap(self):
        a = {"n:1", "n:2", "n:3"}
        b = {"n:2", "n:3", "n:4"}
        assert neighbor_overlap_similarity(a, b) == 0.5


class TestTagOverlapSimilarity:
    """Tests for tag overlap Jaccard similarity."""

    def test_identical_tags_returns_1(self):
        a = {"PII", "FINANCE", "CUSTOMER"}
        assert tag_overlap_similarity(a, a) == 1.0

    def test_empty_sets_returns_0(self):
        assert tag_overlap_similarity(set(), set()) == 0.0

    def test_partial_overlap(self):
        a = {"PII", "FINANCE"}
        b = {"PII", "MARKETING"}
        # Jaccard = 1 / 3
        result = tag_overlap_similarity(a, b)
        assert abs(result - 1 / 3) < 0.01


class TestCompositeWithGraphSignals:
    """Tests that composite_similarity includes graph-aware signals."""

    def test_graph_signals_contribute_to_score(self):
        """Entities with matching lineage/neighbors/tags should score higher."""
        shared_lineage = {"upstream:a", "upstream:b"}
        shared_neighbors = {"neighbor:x", "neighbor:y"}
        shared_tags = {"PII", "FINANCE"}

        entity_a = EntityData(
            entity_id="test:a", name="table_a", entity_type="table",
            source_system="test", column_names={"id"},
            lineage_neighbors=shared_lineage,
            graph_neighbors=shared_neighbors,
            tag_categories=shared_tags,
        )
        entity_b = EntityData(
            entity_id="test:b", name="table_b", entity_type="table",
            source_system="test", column_names={"id"},
            lineage_neighbors=shared_lineage,
            graph_neighbors=shared_neighbors,
            tag_categories=shared_tags,
        )
        entity_c = EntityData(
            entity_id="test:c", name="table_c", entity_type="table",
            source_system="test", column_names={"id"},
        )

        score_with_graph = composite_similarity(entity_a, entity_b)
        score_without_graph = composite_similarity(entity_a, entity_c)

        assert score_with_graph.overall_score > score_without_graph.overall_score
        assert score_with_graph.lineage_overlap == 1.0
        assert score_with_graph.neighbor_similarity == 1.0
        assert score_with_graph.tag_overlap == 1.0
        assert score_without_graph.lineage_overlap == 0.0
        assert score_without_graph.neighbor_similarity == 0.0
        assert score_without_graph.tag_overlap == 0.0


class TestCompareByEmbedding:
    """Tests for compare(algorithm='embedding')."""

    @pytest.fixture
    def mock_storage(self):
        storage = MagicMock()
        storage.execute_query = MagicMock(return_value=[])
        return storage

    @pytest.mark.asyncio
    async def test_embedding_compare_no_engine_raises(self, mock_storage):
        """Should raise SimilarityCalculationError when embedding engine unavailable."""
        engine = SimilarityEngine(storage=mock_storage, embedding_engine=None)
        # Force no embeddings
        engine._embedding_engine = None

        with pytest.raises(SimilarityCalculationError):
            await engine.compare("test:a", "test:b", algorithm="embedding")

    @pytest.mark.asyncio
    async def test_embedding_compare_returns_score(self, mock_storage):
        """Should return SimilarityScore from embedding engine results."""
        # Mock embedding engine
        mock_match = MagicMock()
        mock_match.entity_id = "test:b"
        mock_match.similarity_score = 0.87

        mock_result = MagicMock()
        mock_result.matches = [mock_match]

        mock_embedding = AsyncMock()
        mock_embedding.find_similar = AsyncMock(return_value=mock_result)

        engine = SimilarityEngine(storage=mock_storage, embedding_engine=mock_embedding)

        score = await engine.compare("test:a", "test:b", algorithm="embedding")

        assert isinstance(score, SimilarityScore)
        assert score.overall_score == 0.87
        assert score.entity_a_id == "test:a"
        assert score.entity_b_id == "test:b"
        # All component scores should be 0 for embedding
        assert score.column_overlap == 0.0
        assert score.lineage_overlap == 0.0

    @pytest.mark.asyncio
    async def test_embedding_compare_entity_not_found_returns_0(self, mock_storage):
        """Should return 0.0 if entity_b not in embedding results."""
        mock_match = MagicMock()
        mock_match.entity_id = "test:other"  # Not test:b
        mock_match.similarity_score = 0.9

        mock_result = MagicMock()
        mock_result.matches = [mock_match]

        mock_embedding = AsyncMock()
        mock_embedding.find_similar = AsyncMock(return_value=mock_result)

        engine = SimilarityEngine(storage=mock_storage, embedding_engine=mock_embedding)

        score = await engine.compare("test:a", "test:b", algorithm="embedding")

        assert score.overall_score == 0.0
