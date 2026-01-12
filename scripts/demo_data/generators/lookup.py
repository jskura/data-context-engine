"""
Lookup/Reference Table Generators

Generates static reference data for categories, countries, and customer segments.
"""

import random
import uuid
from datetime import datetime
from typing import Dict, List, Optional

import pandas as pd
from faker import Faker


class CategoryGenerator:
    """Generates product category hierarchy for the demo_raw.lkp_categories table."""

    def __init__(self, seed: int = 42, config: Optional[Dict] = None):
        """
        Initialize the category generator.

        Args:
            seed: Random seed for reproducibility
            config: Configuration dictionary
        """
        self.fake = Faker()
        Faker.seed(seed)
        random.seed(seed)
        self.config = config or {}

    def generate_all(self) -> pd.DataFrame:
        """Generate all category records with hierarchy."""
        categories = []

        # Level 1: Top-level categories
        top_categories = [
            ("CAT-001", "Electronics", None),
            ("CAT-002", "Clothing", None),
            ("CAT-003", "Home & Garden", None),
            ("CAT-004", "Software", None),
            ("CAT-005", "Services", None),
        ]

        for cat_id, name, parent in top_categories:
            categories.append({
                "category_id": cat_id,
                "name": name,
                "parent_category_id": parent,
                "level": 1,
                "_loaded_at": datetime.now(),
            })

        # Level 2: Mid-level categories
        mid_categories = [
            # Electronics
            ("CAT-011", "Computers", "CAT-001"),
            ("CAT-012", "Mobile Devices", "CAT-001"),
            ("CAT-013", "Audio", "CAT-001"),
            ("CAT-014", "Accessories", "CAT-001"),
            # Clothing
            ("CAT-021", "Men's Apparel", "CAT-002"),
            ("CAT-022", "Women's Apparel", "CAT-002"),
            ("CAT-023", "Footwear", "CAT-002"),
            # Home & Garden
            ("CAT-031", "Furniture", "CAT-003"),
            ("CAT-032", "Decor", "CAT-003"),
            ("CAT-033", "Outdoor", "CAT-003"),
            # Software
            ("CAT-041", "Productivity", "CAT-004"),
            ("CAT-042", "Development Tools", "CAT-004"),
            ("CAT-043", "Security", "CAT-004"),
            # Services
            ("CAT-051", "Consulting", "CAT-005"),
            ("CAT-052", "Support", "CAT-005"),
            ("CAT-053", "Training", "CAT-005"),
        ]

        for cat_id, name, parent in mid_categories:
            categories.append({
                "category_id": cat_id,
                "name": name,
                "parent_category_id": parent,
                "level": 2,
                "_loaded_at": datetime.now(),
            })

        # Level 3: Leaf categories
        leaf_categories = [
            # Computers
            ("CAT-111", "Laptops", "CAT-011"),
            ("CAT-112", "Desktops", "CAT-011"),
            ("CAT-113", "Monitors", "CAT-011"),
            ("CAT-114", "Components", "CAT-011"),
            # Mobile
            ("CAT-121", "Smartphones", "CAT-012"),
            ("CAT-122", "Tablets", "CAT-012"),
            ("CAT-123", "Wearables", "CAT-012"),
            # Audio
            ("CAT-131", "Headphones", "CAT-013"),
            ("CAT-132", "Speakers", "CAT-013"),
            # Productivity
            ("CAT-411", "Office Suite", "CAT-041"),
            ("CAT-412", "Project Management", "CAT-041"),
            ("CAT-413", "Communication", "CAT-041"),
            # Dev Tools
            ("CAT-421", "IDEs", "CAT-042"),
            ("CAT-422", "CI/CD", "CAT-042"),
            ("CAT-423", "Databases", "CAT-042"),
        ]

        for cat_id, name, parent in leaf_categories:
            categories.append({
                "category_id": cat_id,
                "name": name,
                "parent_category_id": parent,
                "level": 3,
                "_loaded_at": datetime.now(),
            })

        return pd.DataFrame(categories)

    @staticmethod
    def get_schema() -> List[Dict]:
        """Return BigQuery schema definition."""
        return [
            {"name": "category_id", "type": "STRING", "mode": "REQUIRED",
             "description": "Unique category identifier"},
            {"name": "name", "type": "STRING", "mode": "NULLABLE",
             "description": "Category display name"},
            {"name": "parent_category_id", "type": "STRING", "mode": "NULLABLE",
             "description": "Parent category ID for hierarchy"},
            {"name": "level", "type": "INT64", "mode": "NULLABLE",
             "description": "Category level: 1=top, 2=mid, 3=leaf"},
            {"name": "_loaded_at", "type": "TIMESTAMP", "mode": "NULLABLE",
             "description": "ETL load timestamp"},
        ]

    @staticmethod
    def get_table_options() -> Dict:
        """Return BigQuery table options."""
        return {
            "description": "Product category hierarchy. Supports multi-level categorization.",
            "labels": {"layer": "raw", "domain": "product", "table_type": "lookup"},
        }


class CountryGenerator:
    """Generates country reference data for the demo_raw.lkp_countries table."""

    def __init__(self, seed: int = 42, config: Optional[Dict] = None):
        """
        Initialize the country generator.

        Args:
            seed: Random seed for reproducibility
            config: Configuration dictionary
        """
        self.fake = Faker()
        Faker.seed(seed)
        random.seed(seed)
        self.config = config or {}

    def generate_all(self) -> pd.DataFrame:
        """Generate all country records."""
        countries = [
            # North America
            ("US", "United States", "North America", "USD"),
            ("CA", "Canada", "North America", "CAD"),
            ("MX", "Mexico", "North America", "MXN"),
            # Europe
            ("GB", "United Kingdom", "Europe", "GBP"),
            ("DE", "Germany", "Europe", "EUR"),
            ("FR", "France", "Europe", "EUR"),
            ("ES", "Spain", "Europe", "EUR"),
            ("IT", "Italy", "Europe", "EUR"),
            ("NL", "Netherlands", "Europe", "EUR"),
            ("SE", "Sweden", "Europe", "SEK"),
            ("CH", "Switzerland", "Europe", "CHF"),
            # Asia Pacific
            ("AU", "Australia", "Asia Pacific", "AUD"),
            ("NZ", "New Zealand", "Asia Pacific", "NZD"),
            ("JP", "Japan", "Asia Pacific", "JPY"),
            ("SG", "Singapore", "Asia Pacific", "SGD"),
            ("HK", "Hong Kong", "Asia Pacific", "HKD"),
            ("IN", "India", "Asia Pacific", "INR"),
            # Latin America
            ("BR", "Brazil", "Latin America", "BRL"),
            ("AR", "Argentina", "Latin America", "ARS"),
            ("CL", "Chile", "Latin America", "CLP"),
            # Middle East & Africa
            ("AE", "United Arab Emirates", "Middle East", "AED"),
            ("ZA", "South Africa", "Africa", "ZAR"),
            ("IL", "Israel", "Middle East", "ILS"),
        ]

        records = []
        for code, name, region, currency in countries:
            records.append({
                "country_code": code,
                "country_name": name,
                "region": region,
                "currency": currency,
                "_loaded_at": datetime.now(),
            })

        return pd.DataFrame(records)

    @staticmethod
    def get_schema() -> List[Dict]:
        """Return BigQuery schema definition."""
        return [
            {"name": "country_code", "type": "STRING", "mode": "REQUIRED",
             "description": "ISO 3166-1 alpha-2 country code"},
            {"name": "country_name", "type": "STRING", "mode": "NULLABLE",
             "description": "Full country name"},
            {"name": "region", "type": "STRING", "mode": "NULLABLE",
             "description": "Geographic region"},
            {"name": "currency", "type": "STRING", "mode": "NULLABLE",
             "description": "ISO 4217 currency code"},
            {"name": "_loaded_at", "type": "TIMESTAMP", "mode": "NULLABLE",
             "description": "ETL load timestamp"},
        ]

    @staticmethod
    def get_table_options() -> Dict:
        """Return BigQuery table options."""
        return {
            "description": "Country reference data with regional groupings.",
            "labels": {"layer": "raw", "domain": "reference", "table_type": "lookup"},
        }


class SegmentGenerator:
    """Generates customer segment definitions for the demo_raw.lkp_segments table."""

    def __init__(self, seed: int = 42, config: Optional[Dict] = None):
        """
        Initialize the segment generator.

        Args:
            seed: Random seed for reproducibility
            config: Configuration dictionary
        """
        self.fake = Faker()
        Faker.seed(seed)
        random.seed(seed)
        self.config = config or {}

    def generate_all(self) -> pd.DataFrame:
        """Generate all segment definitions."""
        segments = [
            {
                "segment_id": "SEG-001",
                "segment_name": "Enterprise",
                "description": "Large enterprise customers with high MRR",
                "criteria": '{"mrr_min": 500, "employee_count_min": 1000}',
            },
            {
                "segment_id": "SEG-002",
                "segment_name": "Growth",
                "description": "Mid-market companies with growth trajectory",
                "criteria": '{"mrr_min": 200, "mrr_max": 500, "growth_rate_min": 0.1}',
            },
            {
                "segment_id": "SEG-003",
                "segment_name": "Standard",
                "description": "SMB customers with stable usage",
                "criteria": '{"mrr_min": 50, "mrr_max": 200}',
            },
            {
                "segment_id": "SEG-004",
                "segment_name": "Starter",
                "description": "New or trial customers",
                "criteria": '{"mrr_min": 0, "mrr_max": 50, "tenure_days_max": 90}',
            },
            {
                "segment_id": "SEG-005",
                "segment_name": "Inactive",
                "description": "Customers with no recent activity",
                "criteria": '{"last_activity_days": 90}',
            },
            {
                "segment_id": "SEG-006",
                "segment_name": "At Risk",
                "description": "Customers showing churn signals",
                "criteria": '{"churn_probability_min": 0.6}',
            },
            {
                "segment_id": "SEG-007",
                "segment_name": "Champion",
                "description": "High NPS promoters",
                "criteria": '{"nps_score_min": 9, "tenure_days_min": 180}',
            },
        ]

        for seg in segments:
            seg["_loaded_at"] = datetime.now()

        return pd.DataFrame(segments)

    @staticmethod
    def get_schema() -> List[Dict]:
        """Return BigQuery schema definition."""
        return [
            {"name": "segment_id", "type": "STRING", "mode": "REQUIRED",
             "description": "Unique segment identifier"},
            {"name": "segment_name", "type": "STRING", "mode": "NULLABLE",
             "description": "Segment display name"},
            {"name": "description", "type": "STRING", "mode": "NULLABLE",
             "description": "Segment description"},
            {"name": "criteria", "type": "STRING", "mode": "NULLABLE",
             "description": "JSON-encoded segmentation criteria"},
            {"name": "_loaded_at", "type": "TIMESTAMP", "mode": "NULLABLE",
             "description": "ETL load timestamp"},
        ]

    @staticmethod
    def get_table_options() -> Dict:
        """Return BigQuery table options."""
        return {
            "description": "Customer segment definitions with segmentation criteria.",
            "labels": {"layer": "raw", "domain": "customer", "table_type": "lookup"},
        }


class PlanGenerator:
    """Generates subscription plan definitions for the demo_raw.raw_plans table."""

    def __init__(self, seed: int = 42, config: Optional[Dict] = None):
        """
        Initialize the plan generator.

        Args:
            seed: Random seed for reproducibility
            config: Configuration dictionary
        """
        self.fake = Faker()
        Faker.seed(seed)
        random.seed(seed)
        self.config = config or {}

    def generate_all(self) -> pd.DataFrame:
        """Generate all plan definitions."""
        plans = [
            {
                "plan_id": "starter_monthly",
                "name": "Starter Monthly",
                "price_monthly": 29.00,
                "price_annual": None,
                "features": '["Basic analytics", "5 users", "Email support"]',
                "is_active": True,
            },
            {
                "plan_id": "starter_annual",
                "name": "Starter Annual",
                "price_monthly": None,
                "price_annual": 290.00,
                "features": '["Basic analytics", "5 users", "Email support", "10% discount"]',
                "is_active": True,
            },
            {
                "plan_id": "professional_monthly",
                "name": "Professional Monthly",
                "price_monthly": 99.00,
                "price_annual": None,
                "features": '["Advanced analytics", "25 users", "Priority support", "API access"]',
                "is_active": True,
            },
            {
                "plan_id": "professional_annual",
                "name": "Professional Annual",
                "price_monthly": None,
                "price_annual": 990.00,
                "features": '["Advanced analytics", "25 users", "Priority support", "API access", "17% discount"]',
                "is_active": True,
            },
            {
                "plan_id": "enterprise_monthly",
                "name": "Enterprise Monthly",
                "price_monthly": 499.00,
                "price_annual": None,
                "features": '["Full analytics suite", "Unlimited users", "24/7 support", "Custom integrations", "SLA"]',
                "is_active": True,
            },
            {
                "plan_id": "enterprise_annual",
                "name": "Enterprise Annual",
                "price_monthly": None,
                "price_annual": 4990.00,
                "features": '["Full analytics suite", "Unlimited users", "24/7 support", "Custom integrations", "SLA", "17% discount"]',
                "is_active": True,
            },
            {
                "plan_id": "ultimate_annual",
                "name": "Ultimate Annual",
                "price_monthly": None,
                "price_annual": 9990.00,
                "features": '["Everything in Enterprise", "Dedicated account manager", "On-site training", "Custom development"]',
                "is_active": True,
            },
            {
                "plan_id": "legacy_basic",
                "name": "Legacy Basic",
                "price_monthly": 19.00,
                "price_annual": 190.00,
                "features": '["Basic features"]',
                "is_active": False,
            },
        ]

        for plan in plans:
            plan["_loaded_at"] = datetime.now()

        return pd.DataFrame(plans)

    @staticmethod
    def get_schema() -> List[Dict]:
        """Return BigQuery schema definition."""
        return [
            {"name": "plan_id", "type": "STRING", "mode": "REQUIRED",
             "description": "Unique plan identifier"},
            {"name": "name", "type": "STRING", "mode": "NULLABLE",
             "description": "Plan display name"},
            {"name": "price_monthly", "type": "NUMERIC", "mode": "NULLABLE",
             "description": "Monthly price in USD"},
            {"name": "price_annual", "type": "NUMERIC", "mode": "NULLABLE",
             "description": "Annual price in USD"},
            {"name": "features", "type": "STRING", "mode": "NULLABLE",
             "description": "JSON array of included features"},
            {"name": "is_active", "type": "BOOL", "mode": "NULLABLE",
             "description": "Whether plan is currently available"},
            {"name": "_loaded_at", "type": "TIMESTAMP", "mode": "NULLABLE",
             "description": "ETL load timestamp"},
        ]

    @staticmethod
    def get_table_options() -> Dict:
        """Return BigQuery table options."""
        return {
            "description": "Subscription plan definitions with pricing tiers.",
            "labels": {"layer": "raw", "domain": "subscription"},
        }
