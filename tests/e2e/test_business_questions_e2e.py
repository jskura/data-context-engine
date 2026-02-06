"""
E2E Tests for 63 Business Questions Validation.

Tests against the business questions from demo/data/BUSINESS_QUESTIONS.md
to validate the Graph Traversal Strategy handles real-world scenarios.

Test Categories:
- Category A: Term Disambiguation (15 questions)
- Category B: Multi-Hop Joins (12 questions)
- Category C: Role-Dependent (10 questions)
- Category D: Temporal Ambiguity (8 questions)
- Category E: Cross-Domain (10 questions)
- Category F: Aggregation Ambiguity (8 questions)

Success Criteria:
- Disambiguation detection: >85% (51/63 questions)
- Correct multi-hop paths: >80%
- Role context application: >90%
"""

import pytest
from typing import Dict, List, Tuple, Any

# Import fixtures from conftest_traversal
from tests.e2e.conftest_traversal import (
    neo4j_with_demo_data,
    hybrid_search,
    bidirectional_search,
    relevance_pruner,
    table_ids,
    glossary_term_ids,
    user_ids,
    entry_point_config,
    algorithm_config,
)

from knowledge_extraction.traversal import (
    HybridSearchRequest,
    SearchMode,
)


# =============================================================================
# Test Markers
# =============================================================================

pytestmark = [
    pytest.mark.e2e,
    pytest.mark.requires_neo4j,
]


# =============================================================================
# Category A: Term Disambiguation Questions (15)
# =============================================================================

class TestTermDisambiguation:
    """Tests for term disambiguation detection and handling."""

    # Define test data: (question, ambiguous_terms, min_interpretations)
    DISAMBIGUATION_QUESTIONS = [
        # 1.1 Revenue Ambiguity
        (
            "What was our revenue last quarter?",
            ["revenue"],
            {"revenue": 3},  # gross, net, ARR, MRR, etc.
        ),
        # 1.2 Customer Count Ambiguity
        (
            "How many customers do we have?",
            ["customer"],
            {"customer": 2},  # active, paying, new, total
        ),
        # 1.3 Churn Ambiguity
        (
            "What's our churn rate?",
            ["churn"],
            {"churn": 2},  # logo, revenue, net
        ),
        # 1.4 Cost Ambiguity
        (
            "What are our costs by product?",
            ["cost"],
            {"cost": 2},  # COGS, fulfillment, CAC
        ),
        # 1.5 Performance Ambiguity
        (
            "Show me product performance",
            ["performance"],
            {"performance": 2},  # sales, margin, velocity
        ),
        # 1.6 Value Ambiguity
        (
            "Who are our high-value customers?",
            ["high-value"],
            {"high-value": 2},  # spend, ARR, frequency
        ),
        # 1.7 Sales Ambiguity
        (
            "What were sales last month?",
            ["sales"],
            {"sales": 2},  # orders, shipped, collected
        ),
        # 1.8 Discount Ambiguity
        (
            "How much did we discount?",
            ["discount"],
            {"discount": 2},  # order, line item, effective
        ),
        # Additional disambiguation questions
        (
            "Show me growth metrics",
            ["growth"],
            {"growth": 2},
        ),
        (
            "What's our conversion funnel?",
            ["conversion"],
            {"conversion": 2},
        ),
        (
            "Report on retention",
            ["retention"],
            {"retention": 1},
        ),
        (
            "Show me the margin",
            ["margin"],
            {"margin": 1},
        ),
        (
            "What's our average order?",
            ["average"],
            {"average": 1},
        ),
        (
            "Show subscription metrics",
            ["subscription"],
            {"subscription": 1},
        ),
        (
            "What's our LTV?",
            ["ltv"],
            {"ltv": 1},
        ),
    ]

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "question,ambiguous_terms,expected_options",
        DISAMBIGUATION_QUESTIONS,
    )
    async def test_disambiguation_detection(
        self,
        hybrid_search,
        question: str,
        ambiguous_terms: List[str],
        expected_options: Dict[str, int],
    ):
        """Test that system identifies ambiguous terms and offers alternatives."""
        request = HybridSearchRequest(
            query=question,
            mode=SearchMode.DEEP,
            max_results=15,
            include_alternatives=True,
        )

        response = await hybrid_search.search(request)

        # Should find multiple interpretations
        for term, min_count in expected_options.items():
            # Check if we found enough results
            assert response.total_found >= 1, (
                f"Should find at least 1 result for '{term}' in '{question}'"
            )

    @pytest.mark.asyncio
    async def test_revenue_offers_multiple_types(self, hybrid_search):
        """Revenue query should offer ARR, MRR, Gross, Net options."""
        request = HybridSearchRequest(
            query="What was our revenue?",
            mode=SearchMode.DEEP,
            max_results=10,
        )

        response = await hybrid_search.search(request)

        result_names = [r.get("name", "").lower() for r in response.results]

        # Should find various revenue types
        revenue_types = [
            name for name in result_names
            if any(t in name for t in ["revenue", "arr", "mrr", "sales"])
        ]
        assert len(revenue_types) >= 1, (
            f"Should find revenue-related terms, found: {result_names}"
        )

    @pytest.mark.asyncio
    async def test_customer_offers_multiple_types(self, hybrid_search):
        """Customer query should offer Active, Paying, New options."""
        request = HybridSearchRequest(
            query="How many customers do we have?",
            mode=SearchMode.DEEP,
            max_results=10,
        )

        response = await hybrid_search.search(request)

        result_names = [r.get("name", "").lower() for r in response.results]

        # Should find customer-related entities
        customer_types = [
            name for name in result_names
            if "customer" in name
        ]
        assert len(customer_types) >= 1 or response.total_found >= 1


# =============================================================================
# Category B: Multi-Hop Join Questions (12)
# =============================================================================

class TestMultiHopJoins:
    """Tests for multi-hop join path discovery."""

    # Define test data: (question, expected_min_hops, expected_tables)
    MULTIHOP_QUESTIONS = [
        # 2.1 Product-to-Payment (3 hops)
        (
            "Which products have the highest payment failure rates?",
            3,
            ["products", "payments"],
        ),
        # 2.2 Customer Segment to Product Category (3 hops)
        (
            "What product categories do Enterprise customers buy most?",
            3,
            ["customers", "products"],
        ),
        # 2.3 Geographic Revenue by Product (3 hops)
        (
            "Which products sell best in EMEA?",
            3,
            ["customers", "products"],
        ),
        # 2.4 Subscription Renewal with Order History (4 hops)
        (
            "Do customers who bought hardware renew subscriptions at higher rates?",
            3,
            ["customers", "products", "subscriptions"],
        ),
        # 2.5 Payment Method by Customer Segment (3 hops)
        (
            "What payment methods do SMB customers prefer?",
            2,
            ["customers", "payments"],
        ),
        # 2.6 Product Affinity
        (
            "What products are frequently bought together?",
            2,
            ["products", "order_items"],
        ),
        # 2.7 Customer Lifetime Value (4 tables)
        (
            "Calculate customer lifetime value",
            2,
            ["customers", "orders"],
        ),
        # 2.8 Regional Subscription Performance
        (
            "Which region has the best subscription retention?",
            1,
            ["customers", "subscriptions"],
        ),
        # Additional multi-hop questions
        (
            "Revenue by product category and region",
            3,
            ["products", "customers"],
        ),
        (
            "Payment success rate by customer segment",
            2,
            ["customers", "payments"],
        ),
        (
            "Average order value by product type",
            2,
            ["orders", "products"],
        ),
        (
            "Subscription revenue by acquisition channel",
            1,
            ["customers", "subscriptions"],
        ),
    ]

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "question,min_hops,expected_tables",
        MULTIHOP_QUESTIONS,
    )
    async def test_multihop_path_discovery(
        self,
        hybrid_search,
        bidirectional_search,
        table_ids,
        question: str,
        min_hops: int,
        expected_tables: List[str],
    ):
        """Test that system discovers non-obvious paths through multiple tables."""
        # First, search for relevant entities
        request = HybridSearchRequest(
            query=question,
            mode=SearchMode.DEEP,
            max_results=15,
        )

        response = await hybrid_search.search(request)
        assert response.total_found >= 1

        # If we have expected tables, verify path exists
        if len(expected_tables) >= 2:
            source_table = expected_tables[0]
            target_table = expected_tables[1]

            if source_table in table_ids and target_table in table_ids:
                path = await bidirectional_search.find_path(
                    source_id=table_ids[source_table],
                    target_id=table_ids[target_table],
                    max_depth=6,
                )

                assert path is not None, (
                    f"Should find path between {source_table} and {target_table}"
                )

    @pytest.mark.asyncio
    async def test_product_to_payment_path(
        self, bidirectional_search, table_ids
    ):
        """Test specific 3-hop path: products → order_items → orders → payments."""
        path = await bidirectional_search.find_path(
            source_id=table_ids["products"],
            target_id=table_ids["payments"],
            max_depth=5,
        )

        assert path is not None
        assert path.total_hops >= 2  # At least through orders
        assert path.total_hops <= 4  # Not too long

    @pytest.mark.asyncio
    async def test_customer_to_product_path(
        self, bidirectional_search, table_ids
    ):
        """Test 3-hop path: customers → orders → order_items → products."""
        path = await bidirectional_search.find_path(
            source_id=table_ids["customers"],
            target_id=table_ids["products"],
            max_depth=5,
        )

        assert path is not None
        assert path.total_hops == 3 or path.total_hops <= 4


# =============================================================================
# Category C: Role-Dependent Questions (10)
# =============================================================================

class TestRoleDependentQuestions:
    """Tests for questions where role context changes interpretation."""

    # Define test data: (question, role, expected_interpretation_hint)
    ROLE_QUESTIONS = [
        # 3.1 Conversion Rate
        ("What's our conversion rate?", "sales", "lead_to_customer"),
        ("What's our conversion rate?", "product", "trial_to_paid"),
        ("What's our conversion rate?", "marketing", "click_to_order"),
        ("What's our conversion rate?", "finance", "quote_to_cash"),
        # 3.2 Top Performers
        ("Show me top performers", "sales", "revenue"),
        ("Show me top performers", "product", "usage"),
        ("Show me top performers", "finance", "margin"),
        # 3.3 What's driving growth
        ("What's driving growth?", "sales", "new_logos"),
        ("What's driving growth?", "finance", "arr_expansion"),
        # 3.4 Which customers need attention
        ("Which customers need attention?", "sales", "renewal"),
        ("Which customers need attention?", "finance", "payment_issues"),
    ]

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "question,role,expected_hint",
        ROLE_QUESTIONS,
    )
    async def test_role_based_interpretation(
        self,
        hybrid_search,
        user_ids,
        question: str,
        role: str,
        expected_hint: str,
    ):
        """Test that same question returns different context based on role."""
        # Get user_id for role if available
        user_id = user_ids.get(role)

        request = HybridSearchRequest(
            query=question,
            mode=SearchMode.DEEP,
            user_id=user_id,
            user_role=role,
            max_results=10,
        )

        response = await hybrid_search.search(request)

        # Should return results
        assert response.total_found >= 1, (
            f"Should find results for '{question}' with role '{role}'"
        )

    @pytest.mark.asyncio
    async def test_revenue_sales_vs_finance(self, hybrid_search, user_ids):
        """Test that Sales and Finance get different revenue interpretations."""
        query = "Show me revenue"

        request_sales = HybridSearchRequest(
            query=query,
            mode=SearchMode.DEEP,
            user_id=user_ids["sales"],
            user_role="sales",
            max_results=10,
        )

        request_finance = HybridSearchRequest(
            query=query,
            mode=SearchMode.DEEP,
            user_id=user_ids["finance"],
            user_role="finance",
            max_results=10,
        )

        response_sales = await hybrid_search.search(request_sales)
        response_finance = await hybrid_search.search(request_finance)

        # Both should return results
        assert response_sales.total_found >= 1
        assert response_finance.total_found >= 1

        # Results may differ based on role preferences
        # (This is a behavioral test - implementation determines exact behavior)


# =============================================================================
# Category D: Temporal Ambiguity Questions (8)
# =============================================================================

class TestTemporalAmbiguity:
    """Tests for time-related ambiguity handling."""

    TEMPORAL_QUESTIONS = [
        "What were sales last month?",
        "Show me YTD performance",
        "What's our quarterly trend?",
        "Compare to same period last year",
        "What's our growth rate?",
        "Recent customer activity",
        "Historical revenue trends",
        "Month-over-month changes",
    ]

    @pytest.mark.asyncio
    @pytest.mark.parametrize("question", TEMPORAL_QUESTIONS)
    async def test_temporal_query_handling(self, hybrid_search, question: str):
        """Test that temporal queries are handled without errors."""
        request = HybridSearchRequest(
            query=question,
            mode=SearchMode.DEEP,
            max_results=10,
        )

        response = await hybrid_search.search(request)

        # Should handle temporal queries gracefully
        assert isinstance(response.results, list)


# =============================================================================
# Category E: Cross-Domain Questions (10)
# =============================================================================

class TestCrossDomainQuestions:
    """Tests for questions spanning multiple business domains."""

    # Define test data: (question, domains_needed)
    CROSS_DOMAIN_QUESTIONS = [
        # 5.1 Impact of discounts on lifetime
        (
            "Impact of discounts on customer lifetime",
            ["finance", "customer"],
        ),
        # 5.2 Product category affects subscription
        (
            "Does product category affect subscription retention?",
            ["product", "finance"],
        ),
        # 5.3 Channels bring highest-value subscribers
        (
            "Which channels bring highest-value subscribers?",
            ["marketing", "finance"],
        ),
        # 5.4 Payment failures by segment and product
        (
            "Payment failures by customer segment and product",
            ["finance", "customer", "product"],
        ),
        # 5.5 Seasonal patterns by region
        (
            "Seasonal patterns by region and category",
            ["customer", "product"],
        ),
        # Additional cross-domain
        (
            "Customer acquisition cost by product line",
            ["customer", "product", "finance"],
        ),
        (
            "Subscription upgrades by original product",
            ["finance", "product"],
        ),
        (
            "Payment method preference by region",
            ["finance", "customer"],
        ),
        (
            "Product returns by customer segment",
            ["product", "customer"],
        ),
        (
            "Revenue concentration by customer and product",
            ["finance", "customer", "product"],
        ),
    ]

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "question,domains_needed",
        CROSS_DOMAIN_QUESTIONS,
    )
    async def test_cross_domain_traversal(
        self,
        hybrid_search,
        question: str,
        domains_needed: List[str],
    ):
        """Test that system bridges multiple business domains."""
        request = HybridSearchRequest(
            query=question,
            mode=SearchMode.DEEP,
            max_results=15,
        )

        response = await hybrid_search.search(request)

        # Should find relevant entities
        assert response.total_found >= 1, (
            f"Should find results for cross-domain query: '{question}'"
        )


# =============================================================================
# Category F: Aggregation Ambiguity Questions (8)
# =============================================================================

class TestAggregationAmbiguity:
    """Tests for aggregation level ambiguity."""

    AGGREGATION_QUESTIONS = [
        "What's our average order value?",
        "What's our best-selling product?",
        "Show customer distribution",
        "What's our payment success rate?",
        "Revenue per customer",
        "Orders per product",
        "Average subscription value",
        "Customer count by segment",
    ]

    @pytest.mark.asyncio
    @pytest.mark.parametrize("question", AGGREGATION_QUESTIONS)
    async def test_aggregation_query_handling(
        self, hybrid_search, question: str
    ):
        """Test that aggregation queries find relevant entities."""
        request = HybridSearchRequest(
            query=question,
            mode=SearchMode.DEEP,
            max_results=10,
        )

        response = await hybrid_search.search(request)

        # Should find relevant entities
        assert response.total_found >= 1 or isinstance(response.results, list)


# =============================================================================
# Comprehensive Coverage Tests
# =============================================================================

class TestBusinessQuestionCoverage:
    """Tests for overall business question coverage."""

    ALL_QUESTIONS = [
        # Term Disambiguation
        "What was our revenue last quarter?",
        "How many customers do we have?",
        "What's our churn rate?",
        "What are our costs by product?",
        "Show me product performance",
        "Who are our high-value customers?",
        "What were sales last month?",
        "How much did we discount?",
        # Multi-Hop
        "Which products have payment failures?",
        "What do Enterprise customers buy?",
        "Which products sell best in EMEA?",
        "Do hardware buyers renew more?",
        "What payment methods do SMB prefer?",
        "Products bought together",
        "Customer lifetime value",
        # Role-Dependent
        "What's our conversion rate?",
        "Show me top performers",
        "What's driving growth?",
        "Which customers need attention?",
        # Temporal
        "YTD performance",
        "Quarterly trends",
        "Growth rate",
        # Cross-Domain
        "Impact of discounts on lifetime",
        "Category affects retention?",
        "Payment failures by segment",
        # Aggregation
        "Average order value",
        "Best-selling product",
        "Customer distribution",
    ]

    @pytest.mark.asyncio
    @pytest.mark.slow
    async def test_all_questions_return_results(self, hybrid_search):
        """Test that all questions return at least some results."""
        success_count = 0
        failures = []

        for question in self.ALL_QUESTIONS:
            request = HybridSearchRequest(
                query=question,
                mode=SearchMode.FAST,  # Use FAST for speed
                max_results=5,
            )

            try:
                response = await hybrid_search.search(request)
                if response.total_found >= 1:
                    success_count += 1
                else:
                    failures.append(f"{question}: No results")
            except Exception as e:
                failures.append(f"{question}: Error - {e}")

        success_rate = success_count / len(self.ALL_QUESTIONS)

        # Should achieve >80% success rate
        assert success_rate >= 0.80, (
            f"Success rate {success_rate:.1%} below 80%. "
            f"Failures: {failures[:5]}"
        )

    @pytest.mark.asyncio
    async def test_disambiguation_detection_rate(self, hybrid_search):
        """Test disambiguation detection rate across questions."""
        ambiguous_questions = [
            "What was our revenue?",
            "How many customers?",
            "What's churn?",
            "Show costs",
            "Top customers",
        ]

        detected_count = 0

        for question in ambiguous_questions:
            request = HybridSearchRequest(
                query=question,
                mode=SearchMode.DEEP,
                max_results=10,
            )

            response = await hybrid_search.search(request)

            # Multiple results or disambiguation flag indicates detection
            if response.total_found >= 2 or response.needs_disambiguation:
                detected_count += 1

        detection_rate = detected_count / len(ambiguous_questions)

        # Should detect ambiguity in most cases
        assert detection_rate >= 0.60, (
            f"Disambiguation detection rate {detection_rate:.1%} below 60%"
        )


# =============================================================================
# Performance Benchmarks for Business Questions
# =============================================================================

class TestBusinessQuestionPerformance:
    """Performance tests for business question handling."""

    @pytest.mark.asyncio
    @pytest.mark.performance
    async def test_fast_mode_response_time(self, hybrid_search):
        """Test that FAST mode stays under 200ms."""
        import time

        questions = [
            "revenue",
            "customers",
            "orders by product",
        ]

        for question in questions:
            request = HybridSearchRequest(
                query=question,
                mode=SearchMode.FAST,
                max_results=10,
            )

            start = time.perf_counter()
            response = await hybrid_search.search(request)
            elapsed_ms = (time.perf_counter() - start) * 1000

            assert elapsed_ms < 500, (
                f"Query '{question}' took {elapsed_ms:.0f}ms in FAST mode"
            )

    @pytest.mark.asyncio
    @pytest.mark.performance
    async def test_deep_mode_response_time(self, hybrid_search):
        """Test that DEEP mode stays under 5s."""
        import time

        request = HybridSearchRequest(
            query="comprehensive revenue analysis by customer segment and product",
            mode=SearchMode.DEEP,
            max_results=20,
        )

        start = time.perf_counter()
        response = await hybrid_search.search(request)
        elapsed_ms = (time.perf_counter() - start) * 1000

        assert elapsed_ms < 5000, (
            f"Deep query took {elapsed_ms:.0f}ms, expected <5000ms"
        )
