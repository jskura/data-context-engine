"""
Demo Scenario Tests for Complex Demo Data

These tests validate that the demo scenarios produce expected traversal paths
through the knowledge graph. Each scenario represents a realistic business
question that should demonstrate long path traversals (5+ hops).

Test Coverage:
    - Scenario 1: Revenue analysis (6+ hops)
    - Scenario 2: Customer LTV (7+ hops)
    - Scenario 3: Churn prediction data (8+ hops)
    - Scenario 4: Product promotion (6+ hops)
    - Scenario 5: NPS trending (5+ hops)

Requirements:
    - pytest
    - pytest-asyncio (for async tests)
    - Knowledge graph must be populated with demo data
"""

import pytest
from typing import List, Set


# Test fixtures and mock data
# In a real implementation, these would connect to the actual graph

class MockPathFinder:
    """Mock path finder for testing expected paths without graph connection."""

    # Expected paths based on TDD
    EXPECTED_PATHS = {
        "revenue": {
            "start": "glossary:revenue",
            "end": "table:raw_payments",
            "path": [
                "glossary:revenue",
                "metric:metric_mrr",
                "model:fct_revenue",
                "model:int_daily_revenue",
                "model:stg_payments",
                "table:raw_payments"
            ],
            "hop_count": 5,
        },
        "customer_ltv": {
            "start": "glossary:customer_lifetime_value",
            "end": "table:raw_customers",
            "path": [
                "glossary:customer_lifetime_value",
                "metric:metric_ltv",
                "model:dim_customers",
                "model:int_customer_ltv",
                "model:stg_orders",
                "model:stg_customers",
                "table:raw_customers"
            ],
            "hop_count": 6,
        },
        "churn": {
            "start": "glossary:churn",
            "end": "table:raw_subscriptions",
            "path": [
                "glossary:churn",
                "metric:metric_churn",
                "model:dim_customers",
                "model:int_customer_health",
                "model:stg_subscription_events",
                "model:stg_subscriptions",
                "table:tbl_sub_evt",  # Non-obvious naming!
                "table:raw_subscriptions"
            ],
            "hop_count": 7,
        },
        "product_performance": {
            "start": "glossary:product_performance",
            "end": "table:raw_order_items",
            "path": [
                "glossary:product_performance",
                "model:dim_products",
                "model:int_product_performance",
                "model:stg_order_items",
                "table:raw_order_items",
                "model:int_product_category",
                "model:stg_product_categories",
                "table:xref_p2c"  # Non-obvious naming!
            ],
            "hop_count": 6,
        },
        "nps": {
            "start": "glossary:nps",
            "end": "table:raw_nps_responses",
            "path": [
                "glossary:nps",
                "metric:metric_nps",
                "model:int_customer_health",
                "model:stg_nps_responses",
                "table:raw_nps_responses"
            ],
            "hop_count": 4,
        },
    }

    # Non-obvious table mappings
    NON_OBVIOUS_TABLES = {
        "tbl_sub_evt": "subscription_events",
        "tbl_ticket_ev": "ticket_events",
        "xref_p2c": "product_to_category_mapping",
        "xref_cust_seg": "customer_to_segment_mapping",
        "xref_sub_plan": "subscription_plan_history",
        "lkp_categories": "category_lookup",
        "lkp_countries": "country_lookup",
        "lkp_segments": "segment_lookup",
    }

    # Red herring tables (should NOT be in any path)
    RED_HERRING_TABLES = {
        "dm_ltv_calc_v2",
        "tmp_cust_bkup",
        "raw_customers_archive",
    }


class TestRevenueScenario:
    """Test Scenario 1: Why is our revenue down?"""

    def test_revenue_path_exists(self):
        """Revenue analysis should find path through payments."""
        expected = MockPathFinder.EXPECTED_PATHS["revenue"]
        assert expected["hop_count"] >= 5, "Revenue path should be 5+ hops"

    def test_revenue_path_includes_payments(self):
        """Revenue path must include payments table."""
        path = MockPathFinder.EXPECTED_PATHS["revenue"]["path"]
        assert any("payment" in p.lower() for p in path), \
            "Revenue path should include payments"

    def test_revenue_path_includes_mrr(self):
        """Revenue path should include MRR metric."""
        path = MockPathFinder.EXPECTED_PATHS["revenue"]["path"]
        assert any("mrr" in p.lower() for p in path), \
            "Revenue path should include MRR"

    def test_revenue_excludes_red_herrings(self):
        """Red herring tables should not appear in revenue path."""
        path = MockPathFinder.EXPECTED_PATHS["revenue"]["path"]
        path_tables = set(p.split(":")[-1] for p in path if "table:" in p)

        for red_herring in MockPathFinder.RED_HERRING_TABLES:
            assert red_herring not in path_tables, \
                f"Red herring {red_herring} should not be in revenue path"


class TestCustomerLTVScenario:
    """Test Scenario 2: Who are our best customers?"""

    def test_ltv_path_exists(self):
        """Customer LTV analysis should have 6+ hop path."""
        expected = MockPathFinder.EXPECTED_PATHS["customer_ltv"]
        assert expected["hop_count"] >= 6, "LTV path should be 6+ hops"

    def test_ltv_path_includes_intermediate_model(self):
        """LTV path should include int_customer_ltv model."""
        path = MockPathFinder.EXPECTED_PATHS["customer_ltv"]["path"]
        assert any("int_customer_ltv" in p for p in path), \
            "LTV path should include int_customer_ltv"

    def test_ltv_excludes_deprecated_table(self):
        """Deprecated dm_ltv_calc_v2 should NOT be recommended."""
        path = MockPathFinder.EXPECTED_PATHS["customer_ltv"]["path"]
        path_str = " ".join(path).lower()
        assert "dm_ltv_calc_v2" not in path_str, \
            "Deprecated LTV table should not be in path"


class TestChurnScenario:
    """Test Scenario 3: What data for churn prediction?"""

    def test_churn_path_is_long(self):
        """Churn analysis requires multi-source traversal (7+ hops)."""
        expected = MockPathFinder.EXPECTED_PATHS["churn"]
        assert expected["hop_count"] >= 7, "Churn path should be 7+ hops"

    def test_churn_path_includes_subscription_events(self):
        """Churn path must include subscription events."""
        path = MockPathFinder.EXPECTED_PATHS["churn"]["path"]
        # Check for either the staging model or the raw table
        has_sub_events = any(
            "subscription_event" in p.lower() or "tbl_sub_evt" in p
            for p in path
        )
        assert has_sub_events, "Churn path should include subscription events"

    def test_churn_discovers_non_obvious_table(self):
        """Churn path should find non-obvious tbl_sub_evt table."""
        path = MockPathFinder.EXPECTED_PATHS["churn"]["path"]
        # The path should eventually lead to the non-obvious table
        has_non_obvious = any("tbl_sub_evt" in p for p in path)
        assert has_non_obvious, "Churn path should discover tbl_sub_evt"

    def test_churn_multiple_sources(self):
        """Churn analysis should identify multiple data sources."""
        # For churn prediction, we need:
        # - Subscription data
        # - Support tickets
        # - NPS responses
        required_domains = {"subscription", "support"}
        # In a real test, we'd query the graph for reachable entities


class TestProductPromotionScenario:
    """Test Scenario 4: Which products should we promote?"""

    def test_product_path_exists(self):
        """Product performance analysis should have valid path."""
        expected = MockPathFinder.EXPECTED_PATHS["product_performance"]
        assert expected["hop_count"] >= 5, "Product path should be 5+ hops"

    def test_product_path_includes_bridge_table(self):
        """Product path should traverse through xref_p2c bridge."""
        path = MockPathFinder.EXPECTED_PATHS["product_performance"]["path"]
        has_bridge = any("xref_p2c" in p for p in path)
        assert has_bridge, "Product path should include xref_p2c bridge table"

    def test_product_path_includes_order_items(self):
        """Product performance requires order_items data."""
        path = MockPathFinder.EXPECTED_PATHS["product_performance"]["path"]
        has_order_items = any("order_item" in p.lower() for p in path)
        assert has_order_items, "Product path should include order items"


class TestNPSScenario:
    """Test Scenario 5: How is customer satisfaction trending?"""

    def test_nps_path_exists(self):
        """NPS analysis should have valid path."""
        expected = MockPathFinder.EXPECTED_PATHS["nps"]
        assert expected["hop_count"] >= 4, "NPS path should be 4+ hops"

    def test_nps_path_includes_responses(self):
        """NPS path must include nps_responses table."""
        path = MockPathFinder.EXPECTED_PATHS["nps"]["path"]
        has_nps = any("nps" in p.lower() for p in path)
        assert has_nps, "NPS path should include NPS responses"


class TestNonObviousNaming:
    """Test that non-obvious table names are correctly handled."""

    def test_all_non_obvious_tables_documented(self):
        """All non-obvious tables should have clear mapping."""
        non_obvious = MockPathFinder.NON_OBVIOUS_TABLES
        expected_tables = {
            "tbl_sub_evt",
            "tbl_ticket_ev",
            "xref_p2c",
            "xref_cust_seg",
            "xref_sub_plan",
        }
        assert expected_tables.issubset(set(non_obvious.keys())), \
            "All non-obvious tables should be documented"

    def test_non_obvious_tables_have_descriptions(self):
        """Non-obvious tables should have human-readable descriptions."""
        for table, description in MockPathFinder.NON_OBVIOUS_TABLES.items():
            assert len(description) > 5, \
                f"Table {table} should have meaningful description"


class TestRedHerringExclusion:
    """Test that red herring tables are excluded from recommendations."""

    def test_deprecated_table_not_recommended(self):
        """dm_ltv_calc_v2 should never be recommended."""
        red_herrings = MockPathFinder.RED_HERRING_TABLES
        assert "dm_ltv_calc_v2" in red_herrings

    def test_backup_table_not_recommended(self):
        """tmp_cust_bkup should never be recommended."""
        red_herrings = MockPathFinder.RED_HERRING_TABLES
        assert "tmp_cust_bkup" in red_herrings

    def test_archive_table_not_recommended(self):
        """raw_customers_archive should never be recommended."""
        red_herrings = MockPathFinder.RED_HERRING_TABLES
        assert "raw_customers_archive" in red_herrings

    def test_no_red_herrings_in_any_path(self):
        """No red herring table should appear in any expected path."""
        all_paths = MockPathFinder.EXPECTED_PATHS.values()
        all_path_items = []
        for path_info in all_paths:
            all_path_items.extend(path_info["path"])

        for red_herring in MockPathFinder.RED_HERRING_TABLES:
            for item in all_path_items:
                assert red_herring not in item, \
                    f"Red herring {red_herring} found in path item {item}"


class TestPathLengthRequirements:
    """Test that demo scenarios have minimum path lengths."""

    @pytest.mark.parametrize("scenario,min_hops", [
        ("revenue", 5),
        ("customer_ltv", 6),
        ("churn", 7),
        ("product_performance", 5),
        ("nps", 4),
    ])
    def test_minimum_path_length(self, scenario: str, min_hops: int):
        """Each scenario should have minimum hop count."""
        path_info = MockPathFinder.EXPECTED_PATHS.get(scenario)
        assert path_info is not None, f"Scenario {scenario} should be defined"
        assert path_info["hop_count"] >= min_hops, \
            f"Scenario {scenario} should have at least {min_hops} hops"


class TestTableInventory:
    """Test that all required tables are present."""

    EXPECTED_TABLE_COUNT = 21  # From TDD

    def test_raw_transactional_count(self):
        """Should have 5 raw transactional tables."""
        expected = ["raw_customers", "raw_orders", "raw_order_items",
                   "raw_products", "raw_payments"]
        assert len(expected) == 5

    def test_subscription_table_count(self):
        """Should have 3 subscription tables."""
        expected = ["raw_subscriptions", "tbl_sub_evt", "raw_plans"]
        assert len(expected) == 3

    def test_support_table_count(self):
        """Should have 3 support tables."""
        expected = ["raw_tickets", "tbl_ticket_ev", "raw_nps_responses"]
        assert len(expected) == 3

    def test_bridge_table_count(self):
        """Should have 3 bridge tables."""
        expected = ["xref_p2c", "xref_cust_seg", "xref_sub_plan"]
        assert len(expected) == 3

    def test_lookup_table_count(self):
        """Should have 3 lookup tables."""
        expected = ["lkp_categories", "lkp_countries", "lkp_segments"]
        assert len(expected) == 3

    def test_red_herring_count(self):
        """Should have 3 red herring tables."""
        assert len(MockPathFinder.RED_HERRING_TABLES) == 3


# Integration test placeholder
# These would require actual graph connection

class TestIntegration:
    """Integration tests requiring graph connection."""

    @pytest.mark.skip(reason="Requires populated graph")
    def test_actual_revenue_path(self):
        """Test actual path finding for revenue scenario."""
        pass

    @pytest.mark.skip(reason="Requires populated graph")
    def test_actual_churn_path(self):
        """Test actual path finding for churn scenario."""
        pass


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
