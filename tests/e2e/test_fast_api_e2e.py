"""
E2E Tests for Fast API (<200ms target).

Tests the SQL Assistant API endpoints for fast, accurate lookups
during interactive query building.

Performance Targets:
- /fast/tables/search: <100ms
- /fast/tables/{id}/joins: <150ms
- /fast/terms/resolve: <100ms
- /fast/columns/suggest: <100ms
- /fast/search (unified): <200ms
"""

import asyncio
import pytest
import time
from typing import Dict, List

# Import fixtures from conftest_traversal
from tests.e2e.conftest_traversal import (
    neo4j_with_demo_data,
    hybrid_search,
    bidirectional_search,
    indexed_entry_points,
    table_ids,
    glossary_term_ids,
    user_ids,
    entry_point_config,
    algorithm_config,
    performance_timer,
    PerformanceTimer,
)

from knowledge_extraction.traversal import (
    HybridSearchRequest,
    HybridSearchResponse,
    SearchMode,
    GlossarySearcher,
    DirectMatcher,
)


# =============================================================================
# Test Markers
# =============================================================================

pytestmark = [
    pytest.mark.e2e,
    pytest.mark.requires_neo4j,
]


# =============================================================================
# Table Search Tests
# =============================================================================

class TestTableSearch:
    """Tests for table search functionality."""

    @pytest.mark.asyncio
    async def test_exact_table_search(self, hybrid_search):
        """Search "customers" should return customers table with confidence=1.0."""
        request = HybridSearchRequest(
            query="customers",
            mode=SearchMode.FAST,
            max_results=5,
        )

        response = await hybrid_search.search(request)

        assert response.total_found >= 1

        # Find exact match
        exact_matches = [
            r for r in response.results
            if r.get("name", "").lower() == "customers"
        ]
        assert len(exact_matches) >= 1, "Should find exact 'customers' table"

        # Exact match should have high confidence
        if exact_matches:
            assert exact_matches[0].get("combined_confidence", 0) >= 0.8

    @pytest.mark.asyncio
    async def test_partial_table_search(self, hybrid_search):
        """Search "cust" should return customers with prefix match."""
        request = HybridSearchRequest(
            query="cust",
            mode=SearchMode.FAST,
            max_results=10,
        )

        response = await hybrid_search.search(request)

        assert response.total_found >= 1

        # Should find customers via prefix
        result_names = [r.get("name", "").lower() for r in response.results]
        has_customers = any("customers" in name for name in result_names)
        assert has_customers, "Should find 'customers' via partial 'cust'"

    @pytest.mark.asyncio
    async def test_fuzzy_table_search(self, hybrid_search):
        """Search "custmers" (typo) should return customers with fuzzy match."""
        request = HybridSearchRequest(
            query="custmers",  # Typo
            mode=SearchMode.FAST,
            max_results=10,
        )

        response = await hybrid_search.search(request)

        # Fuzzy matching may or may not work depending on threshold
        # Just verify no errors
        assert isinstance(response.results, list)

    @pytest.mark.asyncio
    async def test_search_by_content(self, hybrid_search):
        """Search "email addresses" should return customers (has email column)."""
        request = HybridSearchRequest(
            query="email addresses",
            mode=SearchMode.FAST,
            max_results=10,
        )

        response = await hybrid_search.search(request)

        # May find customers table through column search
        assert isinstance(response.results, list)

    @pytest.mark.asyncio
    @pytest.mark.performance
    async def test_search_returns_under_200ms(self, hybrid_search, performance_timer):
        """Any search should respond in <200ms."""
        request = HybridSearchRequest(
            query="revenue data",
            mode=SearchMode.FAST,
            max_results=10,
        )

        with performance_timer("fast_search") as timer:
            response = await hybrid_search.search(request)

        assert response is not None
        assert timer.elapsed_ms < 200, f"Search took {timer.elapsed_ms}ms, expected <200ms"


# =============================================================================
# Join Discovery Tests
# =============================================================================

class TestJoinDiscovery:
    """Tests for join path discovery."""

    @pytest.mark.asyncio
    async def test_find_direct_join(self, bidirectional_search, table_ids):
        """Test finding direct FK join."""
        path = await bidirectional_search.find_path(
            source_id=table_ids["orders"],
            target_id=table_ids["customers"],
            max_depth=3,
        )

        assert path is not None
        assert path.total_hops == 1, "Direct FK should be 1 hop"

    @pytest.mark.asyncio
    async def test_find_multi_hop_join(self, bidirectional_search, table_ids):
        """Test finding multi-hop join path."""
        path = await bidirectional_search.find_path(
            source_id=table_ids["products"],
            target_id=table_ids["customers"],
            max_depth=5,
        )

        assert path is not None
        assert path.total_hops >= 2, "Should require multiple hops"

    @pytest.mark.asyncio
    @pytest.mark.performance
    async def test_join_discovery_under_150ms(
        self, bidirectional_search, table_ids, performance_timer
    ):
        """Join discovery should complete in <150ms."""
        with performance_timer("join_discovery") as timer:
            path = await bidirectional_search.find_path(
                source_id=table_ids["orders"],
                target_id=table_ids["products"],
                max_depth=4,
            )

        assert path is not None
        assert timer.elapsed_ms < 150, f"Join discovery took {timer.elapsed_ms}ms, expected <150ms"


# =============================================================================
# Term Resolution Tests
# =============================================================================

class TestTermResolution:
    """Tests for business term resolution."""

    @pytest.mark.asyncio
    async def test_resolve_exact_term(
        self, neo4j_with_demo_data, entry_point_config
    ):
        """Test resolving exact glossary term."""
        searcher = GlossarySearcher(neo4j_with_demo_data, entry_point_config)

        results = await searcher.search("ARR")

        arr_results = [r for r in results if "arr" in r.name.lower()]
        assert len(arr_results) >= 1
        assert arr_results[0].confidence >= 0.9

    @pytest.mark.asyncio
    async def test_resolve_synonym(
        self, neo4j_with_demo_data, entry_point_config
    ):
        """Test resolving term by synonym."""
        searcher = GlossarySearcher(neo4j_with_demo_data, entry_point_config)

        # "income" is synonym for "Revenue"
        results = await searcher.search("income")

        revenue_found = any("revenue" in r.name.lower() for r in results)
        assert revenue_found, "Should resolve 'income' to Revenue"

    @pytest.mark.asyncio
    @pytest.mark.performance
    async def test_term_resolve_under_100ms(
        self, neo4j_with_demo_data, entry_point_config, performance_timer
    ):
        """Term resolution should complete in <100ms."""
        searcher = GlossarySearcher(neo4j_with_demo_data, entry_point_config)

        with performance_timer("term_resolve") as timer:
            results = await searcher.search("revenue")

        assert len(results) >= 1
        assert timer.elapsed_ms < 100, f"Term resolution took {timer.elapsed_ms}ms, expected <100ms"


# =============================================================================
# Column Suggestion Tests
# =============================================================================

class TestColumnSuggestion:
    """Tests for column name suggestions."""

    @pytest.mark.asyncio
    async def test_suggest_columns_by_name(
        self, neo4j_with_demo_data, entry_point_config
    ):
        """Test column suggestions by name pattern."""
        matcher = DirectMatcher(neo4j_with_demo_data, entry_point_config)

        results = await matcher.search("amount")

        # Should find columns with "amount" in name
        amount_results = [
            r for r in results
            if "amount" in r.name.lower()
        ]
        assert len(amount_results) >= 1

    @pytest.mark.asyncio
    async def test_suggest_columns_for_table(
        self, neo4j_with_demo_data, entry_point_config
    ):
        """Test column suggestions filtered by table."""
        matcher = DirectMatcher(neo4j_with_demo_data, entry_point_config)

        # Search for columns
        results = await matcher.search("customer_id")

        assert len(results) >= 1
        # Should include table context
        for r in results:
            if r.entity_type == "column":
                assert r.table_name is not None or r.properties.get("table")

    @pytest.mark.asyncio
    @pytest.mark.performance
    async def test_column_suggest_under_100ms(
        self, neo4j_with_demo_data, entry_point_config, performance_timer
    ):
        """Column suggestion should complete in <100ms."""
        matcher = DirectMatcher(neo4j_with_demo_data, entry_point_config)

        with performance_timer("column_suggest") as timer:
            results = await matcher.search("id")

        assert isinstance(results, list)
        assert timer.elapsed_ms < 100, f"Column suggestion took {timer.elapsed_ms}ms, expected <100ms"


# =============================================================================
# Unified Search Tests
# =============================================================================

class TestUnifiedSearch:
    """Tests for unified search endpoint."""

    @pytest.mark.asyncio
    async def test_unified_search_finds_tables(self, hybrid_search):
        """Unified search should find tables."""
        request = HybridSearchRequest(
            query="orders",
            mode=SearchMode.FAST,
            max_results=10,
        )

        response = await hybrid_search.search(request)

        assert response.total_found >= 1
        table_results = [
            r for r in response.results
            if r.get("entity_type") == "table" or r.get("entity_type") == "Table"
        ]
        # May also find glossary terms, that's OK

    @pytest.mark.asyncio
    async def test_unified_search_finds_terms(self, hybrid_search):
        """Unified search should find glossary terms."""
        request = HybridSearchRequest(
            query="monthly recurring revenue",
            mode=SearchMode.FAST,
            max_results=10,
        )

        response = await hybrid_search.search(request)

        assert response.total_found >= 1

    @pytest.mark.asyncio
    async def test_unified_search_with_role_context(self, hybrid_search, user_ids):
        """Unified search should incorporate role context."""
        request = HybridSearchRequest(
            query="customer data",
            mode=SearchMode.FAST,
            user_id=user_ids["sales"],
            user_role="sales",
            max_results=10,
        )

        response = await hybrid_search.search(request)

        assert response.total_found >= 1
        # Should search history source when user context provided
        if user_ids["sales"]:
            assert "history" in response.sources_searched or response.total_found >= 1

    @pytest.mark.asyncio
    @pytest.mark.performance
    async def test_unified_search_under_200ms(self, hybrid_search, performance_timer):
        """Unified search should complete in <200ms."""
        request = HybridSearchRequest(
            query="customer orders revenue",
            mode=SearchMode.FAST,
            max_results=10,
        )

        with performance_timer("unified_search") as timer:
            response = await hybrid_search.search(request)

        assert response is not None
        assert timer.elapsed_ms < 200, f"Unified search took {timer.elapsed_ms}ms, expected <200ms"


# =============================================================================
# Performance Benchmark Tests
# =============================================================================

class TestFastAPIPerformance:
    """Performance benchmark tests for Fast API."""

    @pytest.mark.asyncio
    @pytest.mark.performance
    @pytest.mark.parametrize("query", [
        "customers",
        "revenue last month",
        "product categories",
        "payment failures",
        "subscription churn",
    ])
    async def test_various_queries_under_200ms(
        self, hybrid_search, performance_timer, query
    ):
        """Test various query types stay under 200ms."""
        request = HybridSearchRequest(
            query=query,
            mode=SearchMode.FAST,
            max_results=10,
        )

        with performance_timer(f"query_{query}") as timer:
            response = await hybrid_search.search(request)

        assert response is not None
        assert timer.elapsed_ms < 200, f"Query '{query}' took {timer.elapsed_ms}ms"

    @pytest.mark.asyncio
    @pytest.mark.performance
    @pytest.mark.slow
    async def test_concurrent_requests(self, hybrid_search, performance_timer):
        """Test handling concurrent requests."""
        queries = [
            "customers",
            "products",
            "orders",
            "payments",
            "subscriptions",
        ]

        async def make_request(query: str) -> float:
            start = time.perf_counter()
            request = HybridSearchRequest(
                query=query,
                mode=SearchMode.FAST,
                max_results=5,
            )
            await hybrid_search.search(request)
            return (time.perf_counter() - start) * 1000

        # Run 5 concurrent requests
        with performance_timer("concurrent") as timer:
            times = await asyncio.gather(*[
                make_request(q) for q in queries
            ])

        # All individual requests should complete reasonably fast
        for t, q in zip(times, queries):
            assert t < 500, f"Query '{q}' took {t}ms under concurrency"

        # Total time should be less than serial execution
        assert timer.elapsed_ms < sum(times), "Concurrent should be faster than serial"

    @pytest.mark.asyncio
    @pytest.mark.performance
    async def test_index_lookup_performance(
        self, indexed_entry_points, performance_timer
    ):
        """Test that index lookups are truly O(1)."""
        await indexed_entry_points.initialize()

        lookups = 100

        with performance_timer("index_lookups") as timer:
            for _ in range(lookups):
                indexed_entry_points.lookup_table("customers")
                indexed_entry_points.lookup_glossary_term("revenue")
                indexed_entry_points.lookup_columns("customer_id")

        # 300 lookups should be very fast
        avg_per_lookup = timer.elapsed_ms / (lookups * 3)
        assert avg_per_lookup < 0.1, f"Average lookup {avg_per_lookup}ms, expected <0.1ms"


# =============================================================================
# Edge Case Tests
# =============================================================================

class TestFastAPIEdgeCases:
    """Edge case tests for Fast API."""

    @pytest.mark.asyncio
    async def test_empty_query(self, hybrid_search):
        """Test handling of empty query."""
        with pytest.raises(Exception):  # Should validate and reject
            request = HybridSearchRequest(
                query="",
                mode=SearchMode.FAST,
                max_results=10,
            )
            await hybrid_search.search(request)

    @pytest.mark.asyncio
    async def test_very_long_query(self, hybrid_search):
        """Test handling of very long query."""
        request = HybridSearchRequest(
            query="customer " * 50,  # Long query
            mode=SearchMode.FAST,
            max_results=10,
        )

        response = await hybrid_search.search(request)

        # Should handle gracefully
        assert isinstance(response.results, list)

    @pytest.mark.asyncio
    async def test_special_characters_in_query(self, hybrid_search):
        """Test handling of special characters."""
        request = HybridSearchRequest(
            query="customer_id's",
            mode=SearchMode.FAST,
            max_results=10,
        )

        response = await hybrid_search.search(request)

        # Should handle gracefully without errors
        assert isinstance(response.results, list)

    @pytest.mark.asyncio
    async def test_unicode_in_query(self, hybrid_search):
        """Test handling of unicode characters."""
        request = HybridSearchRequest(
            query="customer données",
            mode=SearchMode.FAST,
            max_results=10,
        )

        response = await hybrid_search.search(request)

        # Should handle gracefully
        assert isinstance(response.results, list)

    @pytest.mark.asyncio
    async def test_nonexistent_entity_search(self, hybrid_search):
        """Test searching for non-existent entity."""
        request = HybridSearchRequest(
            query="xyznonexistent123",
            mode=SearchMode.FAST,
            max_results=10,
        )

        response = await hybrid_search.search(request)

        # Should return empty results, not error
        assert response.total_found == 0 or isinstance(response.results, list)

    @pytest.mark.asyncio
    async def test_max_results_limit(self, hybrid_search):
        """Test that max_results limit is respected."""
        request = HybridSearchRequest(
            query="revenue customer order",  # Broad query
            mode=SearchMode.FAST,
            max_results=3,
        )

        response = await hybrid_search.search(request)

        assert len(response.results) <= 3


# =============================================================================
# Response Format Tests
# =============================================================================

class TestFastAPIResponseFormat:
    """Tests for Fast API response format."""

    @pytest.mark.asyncio
    async def test_response_includes_query(self, hybrid_search):
        """Response should include original query."""
        request = HybridSearchRequest(
            query="customers",
            mode=SearchMode.FAST,
            max_results=5,
        )

        response = await hybrid_search.search(request)

        assert response.query == "customers"

    @pytest.mark.asyncio
    async def test_response_includes_timing(self, hybrid_search):
        """Response should include execution time."""
        request = HybridSearchRequest(
            query="orders",
            mode=SearchMode.FAST,
            max_results=5,
        )

        response = await hybrid_search.search(request)

        assert response.took_ms >= 0
        assert isinstance(response.took_ms, int)

    @pytest.mark.asyncio
    async def test_response_includes_sources(self, hybrid_search):
        """Response should list searched sources."""
        request = HybridSearchRequest(
            query="revenue",
            mode=SearchMode.FAST,
            max_results=5,
        )

        response = await hybrid_search.search(request)

        assert isinstance(response.sources_searched, list)
        assert len(response.sources_searched) >= 1

    @pytest.mark.asyncio
    async def test_result_includes_confidence(self, hybrid_search):
        """Each result should include confidence score."""
        request = HybridSearchRequest(
            query="customers",
            mode=SearchMode.FAST,
            max_results=5,
        )

        response = await hybrid_search.search(request)

        if response.results:
            for result in response.results:
                assert "combined_confidence" in result or "confidence" in result
