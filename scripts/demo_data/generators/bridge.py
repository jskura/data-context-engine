"""
Bridge/Crossref Table Generators

Generates many-to-many relationship tables with non-obvious naming conventions.
These tables are critical for demonstrating long path traversals.
"""

import random
import uuid
from datetime import datetime, timedelta
from typing import Dict, Iterator, List, Optional

import pandas as pd
from faker import Faker


class ProductCategoryBridgeGenerator:
    """Generates product-to-category mapping for the demo_raw.xref_p2c table (non-obvious naming)."""

    def __init__(
        self,
        seed: int = 42,
        config: Optional[Dict] = None,
        product_ids: Optional[List[str]] = None,
        category_ids: Optional[List[str]] = None,
    ):
        """
        Initialize the product-category bridge generator.

        Args:
            seed: Random seed for reproducibility
            config: Configuration dictionary
            product_ids: List of product IDs
            category_ids: List of category IDs
        """
        self.fake = Faker()
        Faker.seed(seed)
        random.seed(seed)

        self.product_ids = product_ids or []
        self.category_ids = category_ids or []
        self.config = config or {}

    def generate_all(
        self,
        product_ids: Optional[List[str]] = None,
        category_ids: Optional[List[str]] = None,
    ) -> pd.DataFrame:
        """Generate all product-category mappings."""
        products = product_ids if product_ids is not None else self.product_ids
        categories = category_ids if category_ids is not None else self.category_ids

        if not products or not categories:
            return pd.DataFrame()

        mappings = []
        for product_id in products:
            # Each product has 1-4 categories
            num_categories = random.randint(1, min(4, len(categories)))
            selected_categories = random.sample(categories, num_categories)

            # First category is primary
            for i, category_id in enumerate(selected_categories):
                mappings.append({
                    "product_id": product_id,
                    "category_id": category_id,
                    "is_primary": i == 0,
                    "_loaded_at": datetime.now(),
                })

        return pd.DataFrame(mappings)

    @staticmethod
    def get_schema() -> List[Dict]:
        """Return BigQuery schema definition."""
        return [
            {"name": "product_id", "type": "STRING", "mode": "REQUIRED",
             "description": "Foreign key to products table"},
            {"name": "category_id", "type": "STRING", "mode": "REQUIRED",
             "description": "Foreign key to categories table"},
            {"name": "is_primary", "type": "BOOL", "mode": "NULLABLE",
             "description": "Whether this is the primary category for the product"},
            {"name": "_loaded_at", "type": "TIMESTAMP", "mode": "NULLABLE",
             "description": "ETL load timestamp"},
        ]

    @staticmethod
    def get_table_options() -> Dict:
        """Return BigQuery table options."""
        return {
            "description": "Product to category mapping. Products can belong to multiple categories. is_primary indicates main category.",
            "labels": {"layer": "raw", "domain": "product", "naming": "abbreviated", "table_type": "bridge"},
        }


class CustomerSegmentBridgeGenerator:
    """Generates customer-to-segment mapping for the demo_raw.xref_cust_seg table (non-obvious naming)."""

    def __init__(
        self,
        seed: int = 42,
        config: Optional[Dict] = None,
        customer_ids: Optional[List[str]] = None,
        segment_ids: Optional[List[str]] = None,
        subscription_data: Optional[pd.DataFrame] = None,
    ):
        """
        Initialize the customer-segment bridge generator.

        Args:
            seed: Random seed for reproducibility
            config: Configuration dictionary
            customer_ids: List of customer IDs
            segment_ids: List of segment IDs
            subscription_data: Subscription data for segment inference
        """
        self.fake = Faker()
        Faker.seed(seed)
        random.seed(seed)

        self.customer_ids = customer_ids or []
        self.segment_ids = segment_ids or []
        self.subscription_data = subscription_data
        self.config = config or {}

        # Date range
        date_ranges = self.config.get("date_ranges", {})
        segment_range = date_ranges.get(
            "segments", {"start": "2022-01-01", "end": "2024-12-31"}
        )
        self.segment_start = datetime.strptime(segment_range["start"], "%Y-%m-%d")
        self.segment_end = datetime.strptime(segment_range["end"], "%Y-%m-%d")

    def generate_all(
        self,
        customer_ids: Optional[List[str]] = None,
        segment_ids: Optional[List[str]] = None,
    ) -> pd.DataFrame:
        """Generate all customer-segment mappings."""
        customers = customer_ids if customer_ids is not None else self.customer_ids
        segments = segment_ids if segment_ids is not None else self.segment_ids

        if not customers or not segments:
            return pd.DataFrame()

        # Build customer value map from subscriptions
        customer_value = {}
        if self.subscription_data is not None and not self.subscription_data.empty:
            for _, sub in self.subscription_data.iterrows():
                cust_id = sub["customer_id"]
                mrr = sub.get("mrr", 0) or 0
                if cust_id in customer_value:
                    customer_value[cust_id] += mrr
                else:
                    customer_value[cust_id] = mrr

        mappings = []
        days_range = (self.segment_end - self.segment_start).days

        for customer_id in customers:
            # Determine segment based on value (if available)
            value = customer_value.get(customer_id, 0)

            if len(segments) >= 5:
                # Assume segments are ordered by value: enterprise, growth, standard, starter, inactive
                if value > 500:
                    segment_idx = 0  # enterprise
                elif value > 200:
                    segment_idx = 1  # growth
                elif value > 50:
                    segment_idx = 2  # standard
                elif value > 0:
                    segment_idx = 3  # starter
                else:
                    segment_idx = 4  # inactive
                segment_id = segments[min(segment_idx, len(segments) - 1)]
            else:
                segment_id = random.choice(segments)

            # Assignment date
            assigned_at = self.segment_start + timedelta(days=random.randint(0, days_range))

            # Confidence score (higher for extreme segments)
            if value > 500 or value == 0:
                confidence = random.uniform(0.85, 0.99)
            else:
                confidence = random.uniform(0.65, 0.90)

            mappings.append({
                "customer_id": customer_id,
                "segment_id": segment_id,
                "assigned_at": assigned_at,
                "confidence_score": round(confidence, 4),
                "_loaded_at": datetime.now(),
            })

        return pd.DataFrame(mappings)

    @staticmethod
    def get_schema() -> List[Dict]:
        """Return BigQuery schema definition."""
        return [
            {"name": "customer_id", "type": "STRING", "mode": "REQUIRED",
             "description": "Foreign key to customers table"},
            {"name": "segment_id", "type": "STRING", "mode": "REQUIRED",
             "description": "Foreign key to segments lookup table"},
            {"name": "assigned_at", "type": "TIMESTAMP", "mode": "NULLABLE",
             "description": "Segment assignment timestamp"},
            {"name": "confidence_score", "type": "FLOAT64", "mode": "NULLABLE",
             "description": "ML model confidence score for segment assignment"},
            {"name": "_loaded_at", "type": "TIMESTAMP", "mode": "NULLABLE",
             "description": "ETL load timestamp"},
        ]

    @staticmethod
    def get_table_options() -> Dict:
        """Return BigQuery table options."""
        return {
            "description": "Customer segment assignments. Updated by ML pipeline with confidence scores.",
            "labels": {"layer": "raw", "domain": "customer", "naming": "abbreviated", "table_type": "bridge"},
        }


class SubscriptionPlanBridgeGenerator:
    """Generates subscription-to-plan history for the demo_raw.xref_sub_plan table (non-obvious naming)."""

    def __init__(
        self,
        seed: int = 42,
        config: Optional[Dict] = None,
        subscription_data: Optional[pd.DataFrame] = None,
        plan_ids: Optional[List[str]] = None,
    ):
        """
        Initialize the subscription-plan bridge generator.

        Args:
            seed: Random seed for reproducibility
            config: Configuration dictionary
            subscription_data: DataFrame with subscription data
            plan_ids: List of plan IDs
        """
        self.fake = Faker()
        Faker.seed(seed)
        random.seed(seed)

        self.subscription_data = subscription_data
        self.plan_ids = plan_ids or []
        self.config = config or {}

    def generate_all(
        self,
        subscription_data: Optional[pd.DataFrame] = None,
        plan_ids: Optional[List[str]] = None,
    ) -> pd.DataFrame:
        """Generate all subscription-plan history records."""
        subs = subscription_data if subscription_data is not None else self.subscription_data
        plans = plan_ids if plan_ids is not None else self.plan_ids

        if subs is None or subs.empty:
            return pd.DataFrame()

        mappings = []
        for _, sub in subs.iterrows():
            sub_mappings = self._generate_plan_history(sub, plans)
            mappings.extend(sub_mappings)

        return pd.DataFrame(mappings)

    def _generate_plan_history(self, sub: pd.Series, plans: List[str]) -> List[Dict]:
        """Generate plan history for a single subscription."""
        records = []
        subscription_id = sub["subscription_id"]
        current_plan = sub.get("plan_id")

        # Start date
        start_date = sub.get("started_at") or sub.get("start_date")
        if start_date is None:
            start_date = datetime.now() - timedelta(days=random.randint(30, 365))
        if hasattr(start_date, "to_pydatetime"):
            start_date = start_date.to_pydatetime()
        elif isinstance(start_date, str):
            start_date = datetime.fromisoformat(start_date)

        # Initial plan record
        records.append({
            "subscription_id": subscription_id,
            "plan_id": current_plan or (plans[0] if plans else "starter_monthly"),
            "effective_from": start_date,
            "effective_to": None,
            "change_reason": "initial",
            "_loaded_at": datetime.now(),
        })

        # Some subscriptions have plan changes (30% chance)
        if random.random() < 0.3 and plans and len(plans) > 1:
            # Update the initial record's effective_to
            change_date = start_date + timedelta(days=random.randint(60, 300))
            records[0]["effective_to"] = change_date

            # Determine if upgrade or downgrade
            if random.random() < 0.7:  # 70% upgrades
                change_reason = "upgrade"
                # Pick a "higher" plan (later in list usually)
                new_plan_idx = min(
                    random.randint(plans.index(current_plan) + 1 if current_plan in plans else 1, len(plans) - 1),
                    len(plans) - 1
                )
            else:
                change_reason = "downgrade"
                # Pick a "lower" plan (earlier in list)
                new_plan_idx = max(
                    random.randint(0, plans.index(current_plan) - 1 if current_plan in plans else 0),
                    0
                )

            new_plan = plans[new_plan_idx]

            records.append({
                "subscription_id": subscription_id,
                "plan_id": new_plan,
                "effective_from": change_date,
                "effective_to": None,
                "change_reason": change_reason,
                "_loaded_at": datetime.now(),
            })

        return records

    @staticmethod
    def get_schema() -> List[Dict]:
        """Return BigQuery schema definition."""
        return [
            {"name": "subscription_id", "type": "STRING", "mode": "REQUIRED",
             "description": "Foreign key to subscriptions table"},
            {"name": "plan_id", "type": "STRING", "mode": "REQUIRED",
             "description": "Foreign key to plans table"},
            {"name": "effective_from", "type": "TIMESTAMP", "mode": "NULLABLE",
             "description": "Plan effective start date"},
            {"name": "effective_to", "type": "TIMESTAMP", "mode": "NULLABLE",
             "description": "Plan effective end date (NULL for current)"},
            {"name": "change_reason", "type": "STRING", "mode": "NULLABLE",
             "description": "Reason for plan change: initial, upgrade, downgrade"},
            {"name": "_loaded_at", "type": "TIMESTAMP", "mode": "NULLABLE",
             "description": "ETL load timestamp"},
        ]

    @staticmethod
    def get_table_options() -> Dict:
        """Return BigQuery table options."""
        return {
            "description": "Subscription plan history. Tracks upgrades/downgrades over time.",
            "labels": {"layer": "raw", "domain": "subscription", "naming": "abbreviated", "table_type": "bridge"},
        }
