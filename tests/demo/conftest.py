"""
Pytest configuration and fixtures for demo scenario tests.
"""

import pytest
from typing import Dict, Any


@pytest.fixture
def demo_config() -> Dict[str, Any]:
    """Configuration for demo tests."""
    return {
        "min_path_hops": 5,
        "max_path_hops": 10,
        "table_count_target": 21,
        "non_obvious_table_ratio": 0.20,  # 20%
    }


@pytest.fixture
def expected_table_counts() -> Dict[str, int]:
    """Expected row counts for demo tables (at 100% scale)."""
    return {
        "raw_customers": 50000,
        "raw_orders": 500000,
        "raw_order_items": 1500000,
        "raw_products": 2000,
        "raw_payments": 600000,
        "raw_subscriptions": 30000,
        "tbl_sub_evt": 150000,  # Generated from subscriptions
        "raw_plans": 10,
        "raw_tickets": 100000,
        "tbl_ticket_ev": 300000,  # Generated from tickets
        "raw_nps_responses": 25000,
        "xref_p2c": 5000,
        "xref_cust_seg": 50000,
        "xref_sub_plan": 30000,
        "lkp_categories": 50,
        "lkp_countries": 23,
        "lkp_segments": 7,
        "dm_ltv_calc_v2": 30000,  # Red herring
        "tmp_cust_bkup": 25000,  # Red herring
        "raw_customers_archive": 5000,  # Red herring
    }


@pytest.fixture
def demo_scenarios() -> Dict[str, Dict]:
    """Demo scenario definitions."""
    return {
        "scenario_1": {
            "name": "Revenue Analysis",
            "question": "Why is our revenue down?",
            "expected_min_hops": 6,
            "key_tables": ["raw_payments", "tbl_sub_evt"],
        },
        "scenario_2": {
            "name": "Customer LTV",
            "question": "Who are our best customers by lifetime value?",
            "expected_min_hops": 7,
            "key_tables": ["raw_customers", "xref_cust_seg"],
        },
        "scenario_3": {
            "name": "Churn Prediction",
            "question": "What data do I need for churn prediction?",
            "expected_min_hops": 8,
            "key_tables": ["tbl_sub_evt", "raw_tickets", "raw_nps_responses"],
        },
        "scenario_4": {
            "name": "Product Promotion",
            "question": "Which products should we promote?",
            "expected_min_hops": 6,
            "key_tables": ["raw_order_items", "xref_p2c", "lkp_categories"],
        },
        "scenario_5": {
            "name": "NPS Trending",
            "question": "How has our NPS changed over the past year?",
            "expected_min_hops": 5,
            "key_tables": ["raw_nps_responses"],
        },
    }
