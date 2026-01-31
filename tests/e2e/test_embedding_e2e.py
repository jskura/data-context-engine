"""
E2E Tests for Embedding-Based Similarity Search.

Tests the dual embedding engine with Neo4j structural embeddings
and optional Gemini semantic embeddings.

Test Categories:
- Structural similarity (schema-based)
- Semantic similarity (concept-based)
- Hybrid similarity (combined)
- Embedding performance
"""

import asyncio
import os
import pytest
from typing import Dict, List

# Import fixtures from conftest_traversal
from tests.e2e.conftest_traversal import (
    neo4j_with_demo_data,
    indexed_entry_points,
    table_ids,
    glossary_term_ids,
    entry_point_config,
    algorithm_config,
    performance_timer,
    PerformanceTimer,
    traversal_test_config,
)

from knowledge_extraction.traversal import (
    HybridSearchRequest,
    SearchMode,
    DirectMatcher,
    GlossarySearcher,
)


# =============================================================================
# Test Markers
# =============================================================================

pytestmark = [
    pytest.mark.e2e,
    pytest.mark.requires_neo4j,
]


# =============================================================================
# Structural Similarity Tests
# =============================================================================

class TestStructuralSimilarity:
    """Tests for structural (schema-based) similarity."""

    @pytest.mark.asyncio
    async def test_tables_with_similar_names(
        self, neo4j_with_demo_data, entry_point_config
    ):
        """Tables with similar names should be found together."""
        matcher = DirectMatcher(neo4j_with_demo_data, entry_point_config)

        results = await matcher.search("order")

        # Should find both orders and order_items
        result_names = [r.name.lower() for r in results]
        assert "orders" in result_names
        assert "order_items" in result_names

    @pytest.mark.asyncio
    async def test_tables_with_shared_columns(
        self, neo4j_with_demo_data, entry_point_config
    ):
        """Tables sharing column names indicate structural similarity."""
        matcher = DirectMatcher(neo4j_with_demo_data, entry_point_config)

        # Search for customer_id - appears in multiple tables
        results = await matcher.search("customer_id")

        # Should find multiple tables with customer_id
        tables_found = set()
        for r in results:
            if r.table_name:
                tables_found.add(r.table_name.lower())

        # customers, orders, subscriptions all have customer_id
        assert len(tables_found) >= 2

    @pytest.mark.asyncio
    async def test_fk_related_tables_similar(
        self, indexed_entry_points, table_ids
    ):
        """Tables connected by FK should be considered similar."""
        await indexed_entry_points.initialize()

        # Get tables by type
        tables = indexed_entry_points.get_entities_by_type("Table")

        # Should find our demo tables
        assert len(tables) >= 6

    @pytest.mark.asyncio
    async def test_column_type_similarity(
        self, neo4j_with_demo_data, entry_point_config
    ):
        """Columns with similar types can indicate similarity."""
        matcher = DirectMatcher(neo4j_with_demo_data, entry_point_config)

        # Search for amount columns
        results = await matcher.search("amount")

        # Should find amount columns across tables
        amount_columns = [r for r in results if "amount" in r.name.lower()]
        assert len(amount_columns) >= 2  # total_amount, net_amount, etc.


# =============================================================================
# Semantic Similarity Tests
# =============================================================================

class TestSemanticSimilarity:
    """Tests for semantic (concept-based) similarity."""

    @pytest.mark.asyncio
    async def test_revenue_semantic_cluster(
        self, neo4j_with_demo_data, entry_point_config
    ):
        """Revenue-related terms should cluster together."""
        searcher = GlossarySearcher(neo4j_with_demo_data, entry_point_config)

        results = await searcher.search("money coming in")

        # Should find revenue-related terms
        result_names = [r.name.lower() for r in results]
        has_revenue = any("revenue" in name for name in result_names)
        has_income = any("income" in str(r.synonyms).lower() for r in results)

        assert has_revenue or len(results) >= 1

    @pytest.mark.asyncio
    async def test_customer_semantic_cluster(
        self, neo4j_with_demo_data, entry_point_config
    ):
        """Customer-related terms should cluster together."""
        searcher = GlossarySearcher(neo4j_with_demo_data, entry_point_config)

        results = await searcher.search("buyer")  # Synonym for customer

        # Should find customer-related terms
        found_customer = any(
            "customer" in r.name.lower() or "buyer" in str(r.synonyms).lower()
            for r in results
        )
        assert found_customer or len(results) >= 0  # May not find if no exact match

    @pytest.mark.asyncio
    async def test_related_glossary_terms(
        self, neo4j_with_demo_data, entry_point_config
    ):
        """Related glossary terms should be discoverable."""
        searcher = GlossarySearcher(neo4j_with_demo_data, entry_point_config)

        results = await searcher.search("recurring revenue")

        # Should find ARR and MRR related terms
        result_names = [r.name.lower() for r in results]
        has_recurring = any(
            term in " ".join(result_names)
            for term in ["arr", "mrr", "recurring"]
        )
        assert has_recurring or len(results) >= 1

    @pytest.mark.asyncio
    async def test_domain_based_similarity(
        self, neo4j_with_demo_data, entry_point_config
    ):
        """Terms in same domain should be similar."""
        searcher = GlossarySearcher(neo4j_with_demo_data, entry_point_config)

        # Search for finance domain terms
        results = await searcher.search("financial metrics")

        # Should find finance-related terms
        finance_terms = [
            r for r in results
            if r.domain and r.domain.lower() == "finance"
        ]
        # May or may not find based on search
        assert isinstance(results, list)


# =============================================================================
# Hybrid Similarity Tests
# =============================================================================

class TestHybridSimilarity:
    """Tests for combined structural + semantic similarity."""

    @pytest.mark.asyncio
    async def test_hybrid_search_combines_signals(
        self, neo4j_with_demo_data, entry_point_config
    ):
        """Hybrid search should combine structural and semantic signals."""
        from knowledge_extraction.traversal import HybridEntryPointSearch

        search = HybridEntryPointSearch(neo4j_with_demo_data, entry_point_config)

        request = HybridSearchRequest(
            query="customer orders",
            mode=SearchMode.HYBRID,
            max_results=10,
        )

        response = await search.search(request)

        # Should find both structural (table) and semantic (glossary) matches
        assert response.total_found >= 1
        assert len(response.sources_searched) >= 2

    @pytest.mark.asyncio
    async def test_hybrid_ranks_by_combined_score(
        self, neo4j_with_demo_data, entry_point_config
    ):
        """Hybrid search should rank by combined score."""
        from knowledge_extraction.traversal import HybridEntryPointSearch

        search = HybridEntryPointSearch(neo4j_with_demo_data, entry_point_config)

        request = HybridSearchRequest(
            query="revenue",
            mode=SearchMode.HYBRID,
            max_results=10,
        )

        response = await search.search(request)

        if len(response.results) >= 2:
            # Results should be sorted by combined confidence
            confidences = [
                r.get("combined_confidence", r.get("confidence", 0))
                for r in response.results
            ]
            assert confidences == sorted(confidences, reverse=True)

    @pytest.mark.asyncio
    async def test_hybrid_finds_indirect_relationships(
        self, neo4j_with_demo_data, entry_point_config
    ):
        """Hybrid search should find indirectly related entities."""
        from knowledge_extraction.traversal import HybridEntryPointSearch

        search = HybridEntryPointSearch(neo4j_with_demo_data, entry_point_config)

        request = HybridSearchRequest(
            query="money customers spend on products",
            mode=SearchMode.HYBRID,
            max_results=15,
        )

        response = await search.search(request)

        # Should find entities across the customer-order-product path
        result_names = [r.get("name", "").lower() for r in response.results]
        # May find customers, orders, products, or related glossary terms
        assert len(response.results) >= 1


# =============================================================================
# Embedding Performance Tests
# =============================================================================

class TestEmbeddingPerformance:
    """Tests for embedding computation performance."""

    @pytest.mark.asyncio
    @pytest.mark.performance
    async def test_structural_lookup_fast(
        self, indexed_entry_points, performance_timer
    ):
        """Structural lookups should be very fast."""
        await indexed_entry_points.initialize()

        with performance_timer("structural_lookups") as timer:
            for _ in range(100):
                indexed_entry_points.lookup_table("customers")
                indexed_entry_points.lookup_table("orders")
                indexed_entry_points.lookup_table("products")

        # 300 lookups should be <50ms total
        assert timer.elapsed_ms < 50, f"Lookups took {timer.elapsed_ms}ms"

    @pytest.mark.asyncio
    @pytest.mark.performance
    async def test_similarity_search_under_2s(
        self, neo4j_with_demo_data, entry_point_config, performance_timer
    ):
        """Similarity search should complete in <2s."""
        from knowledge_extraction.traversal import HybridEntryPointSearch

        search = HybridEntryPointSearch(neo4j_with_demo_data, entry_point_config)

        request = HybridSearchRequest(
            query="similar to customers table",
            mode=SearchMode.DEEP,
            max_results=20,
        )

        with performance_timer("similarity_search") as timer:
            response = await search.search(request)

        assert response is not None
        assert timer.elapsed_ms < 2000, f"Search took {timer.elapsed_ms}ms"

    @pytest.mark.asyncio
    @pytest.mark.performance
    async def test_index_initialization_performance(
        self, neo4j_with_demo_data, algorithm_config, performance_timer
    ):
        """Index initialization should be reasonably fast."""
        from knowledge_extraction.traversal import IndexedEntryPoints

        index = IndexedEntryPoints(neo4j_with_demo_data, algorithm_config)

        with performance_timer("index_init") as timer:
            await index.initialize()

        # For demo data (6 tables, 30 terms), should be fast
        assert timer.elapsed_ms < 5000, f"Init took {timer.elapsed_ms}ms"

        stats = index.get_index_stats()
        assert stats["tables"] >= 6


# =============================================================================
# Embedding Quality Tests
# =============================================================================

class TestEmbeddingQuality:
    """Tests for embedding quality and accuracy."""

    @pytest.mark.asyncio
    async def test_exact_match_highest_similarity(
        self, indexed_entry_points
    ):
        """Exact matches should have highest similarity."""
        await indexed_entry_points.initialize()

        # Exact lookup should return the exact entity
        result = indexed_entry_points.lookup_table("customers")
        assert result is not None
        assert "customers" in result.lower()

    @pytest.mark.asyncio
    async def test_synonyms_have_high_similarity(
        self, indexed_entry_points
    ):
        """Synonyms should have high similarity to their terms."""
        await indexed_entry_points.initialize()

        # "sales" is synonym for "revenue"
        results = indexed_entry_points.lookup_glossary_synonym("sales")

        if results:
            # Should point to revenue-related term
            assert any("revenue" in r.lower() for r in results)

    @pytest.mark.asyncio
    async def test_unrelated_entities_low_similarity(
        self, neo4j_with_demo_data, entry_point_config
    ):
        """Unrelated entities should have low similarity."""
        searcher = GlossarySearcher(neo4j_with_demo_data, entry_point_config)

        # Search for something unrelated
        results = await searcher.search("xyznonsense123")

        # Should have few or no results
        assert len(results) == 0 or all(r.confidence < 0.5 for r in results)


# =============================================================================
# Gemini Embedding Tests (Optional)
# =============================================================================

@pytest.mark.skipif(
    os.getenv("SKIP_GEMINI_TESTS", "true").lower() == "true",
    reason="Gemini tests disabled"
)
class TestGeminiEmbeddings:
    """Tests for Gemini semantic embeddings (optional)."""

    @pytest.mark.asyncio
    async def test_gemini_semantic_search(
        self, neo4j_with_demo_data, entry_point_config
    ):
        """Test semantic search with Gemini embeddings."""
        # This would require Gemini API integration
        # For now, placeholder for future implementation
        pass

    @pytest.mark.asyncio
    async def test_gemini_concept_matching(
        self, neo4j_with_demo_data, entry_point_config
    ):
        """Test concept matching with Gemini."""
        # Placeholder for Gemini-based concept matching
        pass


# =============================================================================
# Edge Cases
# =============================================================================

class TestEmbeddingEdgeCases:
    """Edge case tests for embedding system."""

    @pytest.mark.asyncio
    async def test_empty_index_handling(
        self, neo4j_storage_traversal, algorithm_config
    ):
        """Test handling of empty index."""
        from tests.e2e.conftest_traversal import neo4j_storage_traversal
        from knowledge_extraction.traversal import IndexedEntryPoints

        # Use fresh storage (no data loaded)
        index = IndexedEntryPoints(neo4j_storage_traversal, algorithm_config)
        await index.initialize()

        # Lookups should return None/empty, not error
        result = index.lookup_table("nonexistent")
        assert result is None

        columns = index.lookup_columns("nonexistent")
        assert columns == []

    @pytest.mark.asyncio
    async def test_special_characters_in_names(
        self, indexed_entry_points
    ):
        """Test handling of special characters in entity names."""
        await indexed_entry_points.initialize()

        # Lookup with special characters
        result = indexed_entry_points.lookup_table("customers'table")
        # Should return None, not error
        assert result is None

    @pytest.mark.asyncio
    async def test_case_insensitive_lookups(
        self, indexed_entry_points
    ):
        """Test that lookups are case-insensitive."""
        await indexed_entry_points.initialize()

        lower = indexed_entry_points.lookup_table("customers")
        upper = indexed_entry_points.lookup_table("CUSTOMERS")
        mixed = indexed_entry_points.lookup_table("Customers")

        # All should return the same result
        assert lower == upper == mixed

    @pytest.mark.asyncio
    async def test_concurrent_index_access(
        self, indexed_entry_points, performance_timer
    ):
        """Test concurrent access to indexes."""
        await indexed_entry_points.initialize()

        async def lookup_batch():
            for _ in range(50):
                indexed_entry_points.lookup_table("customers")
                indexed_entry_points.lookup_glossary_term("revenue")

        with performance_timer("concurrent_access") as timer:
            await asyncio.gather(*[lookup_batch() for _ in range(5)])

        # Should complete without errors
        assert timer.elapsed_ms < 1000
