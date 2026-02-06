"""
Customer Data Generator

Generates realistic customer master data simulating a CRM system.
Includes PII fields, segmentation, and business metrics.
"""

import random
import uuid
from datetime import datetime, timedelta
from typing import Dict, Iterator, List, Optional

import pandas as pd
from faker import Faker


class CustomerGenerator:
    """Generates customer data for the demo_raw.customers table."""

    def __init__(
        self,
        seed: int = 42,
        config: Optional[Dict] = None,
    ):
        """
        Initialize the customer generator.

        Args:
            seed: Random seed for reproducibility
            config: Configuration dictionary from bigquery_config.yaml
        """
        self.fake = Faker()
        Faker.seed(seed)
        random.seed(seed)

        # Default configuration
        self.config = config or {}
        constants = self.config.get("constants", {})

        self.regions = constants.get("regions", ["NA", "EMEA", "APAC", "LATAM"])

        self.segments = constants.get(
            "customer_segments",
            [
                {"name": "Enterprise", "weight": 5, "arr_min": 100000, "arr_max": 1000000},
                {"name": "Mid-Market", "weight": 15, "arr_min": 25000, "arr_max": 100000},
                {"name": "SMB", "weight": 40, "arr_min": 1000, "arr_max": 25000},
                {"name": "Consumer", "weight": 40, "arr_min": 0, "arr_max": 1000},
            ],
        )

        self.industries = constants.get(
            "industries",
            [
                "Technology",
                "Healthcare",
                "Finance",
                "Retail",
                "Manufacturing",
                "Education",
                "Media",
                "Real Estate",
            ],
        )

        self.company_sizes = constants.get(
            "company_sizes", ["1-10", "11-50", "51-200", "201-1000", "1000+"]
        )

        self.lead_sources = constants.get(
            "lead_sources",
            ["Organic", "Paid Search", "Social", "Referral", "Event", "Partner", "Direct"],
        )

        # Date range configuration
        date_ranges = self.config.get("date_ranges", {})
        signup_range = date_ranges.get(
            "customer_signup", {"start": "2020-01-01", "end": "2025-06-30"}
        )
        self.signup_start = datetime.strptime(signup_range["start"], "%Y-%m-%d")
        self.signup_end = datetime.strptime(signup_range["end"], "%Y-%m-%d")

        # Data quality settings
        data_quality = self.config.get("data_quality", {})
        null_pcts = data_quality.get("null_percentages", {})
        self.null_company_pct = null_pcts.get("customer_company_name", 0.40)
        self.null_referral_pct = null_pcts.get("customer_referral_code", 0.70)

        status_pcts = data_quality.get("status_percentages", {})
        self.inactive_pct = status_pcts.get("customer_inactive", 0.15)

    def _select_segment(self) -> Dict:
        """Select a customer segment based on weights."""
        segment_names = [s["name"] for s in self.segments]
        weights = [s["weight"] for s in self.segments]
        selected_name = random.choices(segment_names, weights=weights)[0]
        return next(s for s in self.segments if s["name"] == selected_name)

    def _generate_arr(self, segment: Dict) -> float:
        """Generate ARR amount based on segment."""
        return round(random.uniform(segment["arr_min"], segment["arr_max"]), 2)

    def _generate_customer(self, index: int) -> Dict:
        """Generate a single customer record."""
        segment = self._select_segment()
        first_name = self.fake.first_name()
        last_name = self.fake.last_name()

        # Calculate signup date
        days_range = (self.signup_end - self.signup_start).days
        signup_date = self.signup_start + timedelta(days=random.randint(0, days_range))

        # Company info only for non-Consumer segments
        is_consumer = segment["name"] == "Consumer"
        company_name = None if is_consumer else self.fake.company()[:100]
        company_size = None if is_consumer else random.choice(self.company_sizes)

        # Referral code with configured null percentage
        referral_code = None
        if random.random() > self.null_referral_pct:
            referral_code = self.fake.bothify(text="REF-????-####").upper()

        # Activity status
        is_active = random.random() > self.inactive_pct

        return {
            "customer_id": str(uuid.uuid4()),
            "email": self.fake.email(),
            "first_name": first_name,
            "last_name": last_name,
            "full_name": f"{first_name} {last_name}",
            "phone": self.fake.phone_number()[:20],
            "region": random.choice(self.regions),
            "country": self.fake.country_code(),
            "segment": segment["name"],
            "industry": random.choice(self.industries),
            "company_name": company_name,
            "company_size": company_size,
            "arr_amount": self._generate_arr(segment),
            "signup_date": signup_date.date(),
            "created_at": signup_date,
            "updated_at": signup_date + timedelta(days=random.randint(0, 365)),
            "is_active": is_active,
            "lead_source": random.choice(self.lead_sources),
            "referral_code": referral_code,
        }

    def generate(self, count: int = 10000, batch_size: int = 1000) -> Iterator[pd.DataFrame]:
        """
        Generate customer data in batches.

        Args:
            count: Total number of customers to generate
            batch_size: Number of records per batch

        Yields:
            DataFrame batches of customer records
        """
        customers = []
        for i in range(count):
            customers.append(self._generate_customer(i))

            if len(customers) >= batch_size:
                yield pd.DataFrame(customers)
                customers = []

        if customers:
            yield pd.DataFrame(customers)

    def generate_all(self, count: int = 10000) -> pd.DataFrame:
        """
        Generate all customer data at once.

        Args:
            count: Number of customers to generate

        Returns:
            DataFrame with all customer records
        """
        return pd.concat(list(self.generate(count)), ignore_index=True)

    @staticmethod
    def get_schema() -> List[Dict]:
        """Return BigQuery schema definition for customers table."""
        return [
            {"name": "customer_id", "type": "STRING", "mode": "REQUIRED",
             "description": "Unique customer identifier (UUID format)"},
            {"name": "email", "type": "STRING", "mode": "NULLABLE",
             "description": "Customer email address - PII"},
            {"name": "first_name", "type": "STRING", "mode": "NULLABLE",
             "description": "Customer first name - PII"},
            {"name": "last_name", "type": "STRING", "mode": "NULLABLE",
             "description": "Customer last name - PII"},
            {"name": "full_name", "type": "STRING", "mode": "NULLABLE",
             "description": "Combined first and last name - PII"},
            {"name": "phone", "type": "STRING", "mode": "NULLABLE",
             "description": "Customer phone number - PII"},
            {"name": "region", "type": "STRING", "mode": "NULLABLE",
             "description": "Geographic region: NA, EMEA, APAC, LATAM"},
            {"name": "country", "type": "STRING", "mode": "NULLABLE",
             "description": "ISO 3166-1 alpha-2 country code"},
            {"name": "segment", "type": "STRING", "mode": "NULLABLE",
             "description": "Customer segment: Enterprise, Mid-Market, SMB, Consumer"},
            {"name": "industry", "type": "STRING", "mode": "NULLABLE",
             "description": "Customer industry vertical"},
            {"name": "company_name", "type": "STRING", "mode": "NULLABLE",
             "description": "Company name for B2B customers"},
            {"name": "company_size", "type": "STRING", "mode": "NULLABLE",
             "description": "Company size: 1-10, 11-50, 51-200, 201-1000, 1000+"},
            {"name": "arr_amount", "type": "NUMERIC", "mode": "NULLABLE",
             "description": "Annual Recurring Revenue in USD"},
            {"name": "signup_date", "type": "DATE", "mode": "NULLABLE",
             "description": "Date customer first signed up"},
            {"name": "created_at", "type": "TIMESTAMP", "mode": "NULLABLE",
             "description": "Record creation timestamp"},
            {"name": "updated_at", "type": "TIMESTAMP", "mode": "NULLABLE",
             "description": "Record last update timestamp"},
            {"name": "is_active", "type": "BOOL", "mode": "NULLABLE",
             "description": "Whether customer account is active"},
            {"name": "lead_source", "type": "STRING", "mode": "NULLABLE",
             "description": "Marketing channel that acquired the customer"},
            {"name": "referral_code", "type": "STRING", "mode": "NULLABLE",
             "description": "Referral code used at signup"},
        ]

    @staticmethod
    def get_table_options() -> Dict:
        """Return BigQuery table options."""
        return {
            "description": "Raw customer data from CRM system. Contains PII fields.",
            "labels": {"layer": "raw", "pii": "true", "domain": "customer"},
            "clustering_fields": ["region", "segment"],
            "time_partitioning": {
                "type": "DAY",
                "field": "created_at",
            },
        }
