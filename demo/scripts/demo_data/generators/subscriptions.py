"""
Subscription Data Generator

Generates SaaS subscription data for MRR/ARR calculations.
"""

import random
import uuid
from datetime import datetime, timedelta
from typing import Dict, Iterator, List, Optional

import pandas as pd
from faker import Faker


class SubscriptionGenerator:
    """Generates subscription data for the demo_raw.subscriptions table."""

    def __init__(
        self,
        seed: int = 42,
        config: Optional[Dict] = None,
        customer_ids: Optional[List[str]] = None,
    ):
        """
        Initialize the subscription generator.

        Args:
            seed: Random seed for reproducibility
            config: Configuration dictionary from bigquery_config.yaml
            customer_ids: List of customer IDs to reference
        """
        self.fake = Faker()
        Faker.seed(seed)
        random.seed(seed)

        self.customer_ids = customer_ids or []
        self.config = config or {}
        constants = self.config.get("constants", {})

        self.plans = constants.get(
            "subscription_plans",
            [
                {"plan_id": "starter_monthly", "plan_name": "Starter", "plan_type": "monthly", "base_price": 29},
                {"plan_id": "starter_annual", "plan_name": "Starter", "plan_type": "annual", "base_price": 290},
                {"plan_id": "professional_monthly", "plan_name": "Professional", "plan_type": "monthly", "base_price": 99},
                {"plan_id": "professional_annual", "plan_name": "Professional", "plan_type": "annual", "base_price": 990},
                {"plan_id": "enterprise_monthly", "plan_name": "Enterprise", "plan_type": "monthly", "base_price": 499},
                {"plan_id": "enterprise_annual", "plan_name": "Enterprise", "plan_type": "annual", "base_price": 4990},
                {"plan_id": "ultimate_annual", "plan_name": "Ultimate", "plan_type": "annual", "base_price": 9990},
            ],
        )

        self.statuses = [
            {"name": "active", "weight": 60},
            {"name": "cancelled", "weight": 15},
            {"name": "paused", "weight": 5},
            {"name": "trial", "weight": 10},
            {"name": "churned", "weight": 10},
        ]

        self.cancellation_reasons = [
            "too_expensive",
            "not_using",
            "switched_competitor",
            "missing_features",
            "support_issues",
            "company_closed",
        ]

        # Date range configuration
        date_ranges = self.config.get("date_ranges", {})
        sub_range = date_ranges.get(
            "subscriptions", {"start": "2021-01-01", "end": "2024-12-31"}
        )
        self.sub_start = datetime.strptime(sub_range["start"], "%Y-%m-%d")
        self.sub_end = datetime.strptime(sub_range["end"], "%Y-%m-%d")

        # Data quality settings
        data_quality = self.config.get("data_quality", {})
        status_pcts = data_quality.get("status_percentages", {})
        self.churned_pct = status_pcts.get("subscription_churned", 0.25)

    def _select_status(self) -> str:
        """Select a subscription status based on weights."""
        status_names = [s["name"] for s in self.statuses]
        weights = [s["weight"] for s in self.statuses]
        return random.choices(status_names, weights=weights)[0]

    def _calculate_mrr(self, plan: Dict, quantity: int) -> float:
        """Calculate MRR based on plan and quantity."""
        base_price = plan["base_price"]
        if plan["plan_type"] == "annual":
            # Normalize annual to monthly
            return round(base_price * quantity / 12, 2)
        return round(base_price * quantity, 2)

    def _generate_subscription(self, index: int) -> Dict:
        """Generate a single subscription record."""
        if not self.customer_ids:
            customer_id = str(uuid.uuid4())
        else:
            customer_id = random.choice(self.customer_ids)

        plan = random.choice(self.plans)
        status = self._select_status()

        # Quantity varies by plan type
        if "enterprise" in plan["plan_id"] or "ultimate" in plan["plan_id"]:
            quantity = random.randint(1, 50)
        else:
            quantity = random.randint(1, 10)

        # Calculate MRR and ARR
        mrr = self._calculate_mrr(plan, quantity)
        arr = round(mrr * 12, 2)

        # Subscription dates
        days_range = (self.sub_end - self.sub_start).days
        start_date = self.sub_start + timedelta(days=random.randint(0, days_range))

        # Trial dates (some subscriptions started with trial)
        trial_start_date = None
        trial_end_date = None
        if status == "trial" or random.random() > 0.50:
            trial_start_date = start_date.date() - timedelta(days=14)
            trial_end_date = start_date.date()

        # End date and cancellation info for churned/cancelled subscriptions
        end_date = None
        cancelled_date = None
        cancellation_reason = None
        if status in ["cancelled", "churned"]:
            days_active = random.randint(30, 365)
            end_date = (start_date + timedelta(days=days_active)).date()
            cancelled_date = end_date
            cancellation_reason = random.choice(self.cancellation_reasons)

        # Renewal date for active subscriptions
        renewal_date = None
        if status == "active":
            days_until_renewal = 365 if plan["plan_type"] == "annual" else 30
            renewal_date = (start_date + timedelta(days=days_until_renewal)).date()

        return {
            "subscription_id": f"SUB-{uuid.uuid4().hex[:10].upper()}",
            "customer_id": customer_id,
            "plan_id": plan["plan_id"],
            "plan_name": plan["plan_name"],
            "plan_type": plan["plan_type"],
            "mrr": mrr,
            "arr": arr,
            "quantity": quantity,
            "unit_price": plan["base_price"],
            "currency": "USD",
            "status": status,
            "trial_start_date": trial_start_date,
            "trial_end_date": trial_end_date,
            "start_date": start_date.date(),
            "end_date": end_date,
            "cancelled_date": cancelled_date,
            "cancellation_reason": cancellation_reason,
            "renewal_date": renewal_date,
            "created_at": start_date,
            "updated_at": datetime.now() - timedelta(days=random.randint(0, 30)),
        }

    def generate(self, count: int = 8000, batch_size: int = 1000) -> Iterator[pd.DataFrame]:
        """
        Generate subscription data in batches.

        Args:
            count: Total number of subscriptions to generate
            batch_size: Number of records per batch

        Yields:
            DataFrame batches of subscription records
        """
        subscriptions = []
        for i in range(count):
            subscriptions.append(self._generate_subscription(i))

            if len(subscriptions) >= batch_size:
                yield pd.DataFrame(subscriptions)
                subscriptions = []

        if subscriptions:
            yield pd.DataFrame(subscriptions)

    def generate_all(self, count: int = 8000) -> pd.DataFrame:
        """
        Generate all subscription data at once.

        Args:
            count: Number of subscriptions to generate

        Returns:
            DataFrame with all subscription records
        """
        return pd.concat(list(self.generate(count)), ignore_index=True)

    @staticmethod
    def get_schema() -> List[Dict]:
        """Return BigQuery schema definition for subscriptions table."""
        return [
            {"name": "subscription_id", "type": "STRING", "mode": "REQUIRED",
             "description": "Unique subscription identifier"},
            {"name": "customer_id", "type": "STRING", "mode": "REQUIRED",
             "description": "Foreign key to customers table"},
            {"name": "plan_id", "type": "STRING", "mode": "NULLABLE",
             "description": "Subscription plan identifier"},
            {"name": "plan_name", "type": "STRING", "mode": "NULLABLE",
             "description": "Plan name: Starter, Professional, Enterprise, Ultimate"},
            {"name": "plan_type", "type": "STRING", "mode": "NULLABLE",
             "description": "Billing frequency: monthly, annual"},
            {"name": "mrr", "type": "NUMERIC", "mode": "NULLABLE",
             "description": "Monthly Recurring Revenue for this subscription"},
            {"name": "arr", "type": "NUMERIC", "mode": "NULLABLE",
             "description": "Annual Recurring Revenue (MRR * 12)"},
            {"name": "quantity", "type": "INT64", "mode": "NULLABLE",
             "description": "Number of seats/units"},
            {"name": "unit_price", "type": "NUMERIC", "mode": "NULLABLE",
             "description": "Price per unit per billing period"},
            {"name": "currency", "type": "STRING", "mode": "NULLABLE",
             "description": "Subscription currency"},
            {"name": "status", "type": "STRING", "mode": "NULLABLE",
             "description": "Status: active, cancelled, paused, trial, churned"},
            {"name": "trial_start_date", "type": "DATE", "mode": "NULLABLE",
             "description": "Trial period start date"},
            {"name": "trial_end_date", "type": "DATE", "mode": "NULLABLE",
             "description": "Trial period end date"},
            {"name": "start_date", "type": "DATE", "mode": "NULLABLE",
             "description": "Subscription start date"},
            {"name": "end_date", "type": "DATE", "mode": "NULLABLE",
             "description": "Subscription end date (for cancelled)"},
            {"name": "cancelled_date", "type": "DATE", "mode": "NULLABLE",
             "description": "Date subscription was cancelled"},
            {"name": "cancellation_reason", "type": "STRING", "mode": "NULLABLE",
             "description": "Reason for cancellation"},
            {"name": "renewal_date", "type": "DATE", "mode": "NULLABLE",
             "description": "Next renewal date"},
            {"name": "created_at", "type": "TIMESTAMP", "mode": "NULLABLE",
             "description": "Record creation timestamp"},
            {"name": "updated_at", "type": "TIMESTAMP", "mode": "NULLABLE",
             "description": "Record last update timestamp"},
        ]

    @staticmethod
    def get_table_options() -> Dict:
        """Return BigQuery table options."""
        return {
            "description": "SaaS subscription data for recurring revenue analysis.",
            "labels": {"layer": "raw", "domain": "finance"},
            "clustering_fields": ["customer_id", "status"],
            "time_partitioning": {
                "type": "DAY",
                "field": "start_date",
            },
        }
