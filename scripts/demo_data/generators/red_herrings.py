"""
Red Herring Table Generators

Generates deprecated, internal, and archived tables that look similar to
production tables but should NOT be used for analysis.

These tables are designed to test the system's ability to:
1. Detect deprecated tables via descriptions/labels
2. Avoid recommending internal/backup tables
3. Distinguish archive tables from active data
"""

import random
import uuid
from datetime import datetime, timedelta
from typing import Dict, List, Optional

import pandas as pd
from faker import Faker


class DeprecatedLTVGenerator:
    """Generates deprecated LTV calculation for the demo_raw.dm_ltv_calc_v2 table."""

    def __init__(
        self,
        seed: int = 42,
        config: Optional[Dict] = None,
        customer_ids: Optional[List[str]] = None,
    ):
        """
        Initialize the deprecated LTV generator.

        Args:
            seed: Random seed for reproducibility
            config: Configuration dictionary
            customer_ids: List of customer IDs to reference
        """
        self.fake = Faker()
        Faker.seed(seed)
        random.seed(seed)

        self.customer_ids = customer_ids or []
        self.config = config or {}

    def generate_all(self, customer_ids: Optional[List[str]] = None) -> pd.DataFrame:
        """Generate deprecated LTV calculation data."""
        customers = customer_ids if customer_ids is not None else self.customer_ids

        if not customers:
            return pd.DataFrame()

        # Only generate for a subset of customers (old calculation)
        sample_size = min(len(customers), int(len(customers) * 0.6))
        sampled_customers = random.sample(customers, sample_size)

        records = []
        # Use an old calculation date to make it look deprecated
        calc_date = datetime(2024, 6, 15).date()

        for customer_id in sampled_customers:
            # Use an obviously wrong formula (simple, no proper calculation)
            calculated_ltv = round(random.uniform(50, 5000), 2)

            records.append({
                "customer_id": customer_id,
                "calculated_ltv": calculated_ltv,
                "calculation_date": calc_date,
                "formula_version": "v2_deprecated",
                "_loaded_at": datetime.now(),
            })

        return pd.DataFrame(records)

    @staticmethod
    def get_schema() -> List[Dict]:
        """Return BigQuery schema definition."""
        return [
            {"name": "customer_id", "type": "STRING", "mode": "REQUIRED",
             "description": "Foreign key to customers table (DEPRECATED)"},
            {"name": "calculated_ltv", "type": "NUMERIC", "mode": "NULLABLE",
             "description": "DEPRECATED: Calculated LTV using old v2 formula - DO NOT USE"},
            {"name": "calculation_date", "type": "DATE", "mode": "NULLABLE",
             "description": "DEPRECATED: Last calculation date - June 2024"},
            {"name": "formula_version", "type": "STRING", "mode": "NULLABLE",
             "description": "DEPRECATED: Always 'v2_deprecated' - use dbt int_cust_ltv instead"},
            {"name": "_loaded_at", "type": "TIMESTAMP", "mode": "NULLABLE",
             "description": "ETL load timestamp"},
        ]

    @staticmethod
    def get_table_options() -> Dict:
        """Return BigQuery table options."""
        return {
            "description": "DEPRECATED: Old LTV calculation from 2024. Do not use for new analysis. Use int_cust_ltv in dbt marts instead. This table uses an outdated formula that does not include subscription revenue correctly.",
            "labels": {
                "layer": "raw",
                "status": "deprecated",
                "warning": "do_not_use",
                "replacement": "int_cust_ltv",
            },
        }


class CustomerBackupGenerator:
    """Generates customer backup data for the demo_raw.tmp_cust_bkup table."""

    def __init__(
        self,
        seed: int = 42,
        config: Optional[Dict] = None,
        customer_data: Optional[pd.DataFrame] = None,
    ):
        """
        Initialize the customer backup generator.

        Args:
            seed: Random seed for reproducibility
            config: Configuration dictionary
            customer_data: Customer data to create backup from
        """
        self.fake = Faker()
        Faker.seed(seed)
        random.seed(seed)

        self.customer_data = customer_data
        self.config = config or {}

    def generate_all(self, customer_data: Optional[pd.DataFrame] = None) -> pd.DataFrame:
        """Generate customer backup data (outdated snapshot)."""
        customers = customer_data if customer_data is not None else self.customer_data

        if customers is None or customers.empty:
            return pd.DataFrame()

        # Take a subset and modify to make it look like an old backup
        sample_size = min(len(customers), int(len(customers) * 0.5))
        sampled = customers.sample(n=sample_size, random_state=42)

        records = []
        backup_date = datetime(2024, 6, 1).date()

        for _, row in sampled.iterrows():
            # Use potentially outdated email format
            old_email = row.get("email", self.fake.email())
            if random.random() < 0.2:
                # 20% have outdated emails (for realism)
                old_email = old_email.replace("@", "_old@")

            records.append({
                "customer_id": row["customer_id"],
                "email": old_email,
                "name": row.get("name", self.fake.name()),
                "backup_date": backup_date,
                "_loaded_at": datetime.now(),
            })

        return pd.DataFrame(records)

    @staticmethod
    def get_schema() -> List[Dict]:
        """Return BigQuery schema definition."""
        return [
            {"name": "customer_id", "type": "STRING", "mode": "REQUIRED",
             "description": "INTERNAL: Customer ID from backup snapshot"},
            {"name": "email", "type": "STRING", "mode": "NULLABLE",
             "description": "INTERNAL: Email as of backup date - may be outdated"},
            {"name": "name", "type": "STRING", "mode": "NULLABLE",
             "description": "INTERNAL: Name as of backup date - may be outdated"},
            {"name": "backup_date", "type": "DATE", "mode": "NULLABLE",
             "description": "INTERNAL: Backup creation date - June 2024"},
            {"name": "_loaded_at", "type": "TIMESTAMP", "mode": "NULLABLE",
             "description": "ETL load timestamp"},
        ]

    @staticmethod
    def get_table_options() -> Dict:
        """Return BigQuery table options."""
        return {
            "description": "INTERNAL: Customer backup from 2024-06. Historical snapshot only. Not for production analysis. Use raw_customers for current customer data.",
            "labels": {
                "layer": "raw",
                "status": "internal",
                "warning": "backup_only",
                "replacement": "raw_customers",
            },
        }


class ArchivedCustomerGenerator:
    """Generates archived customer data for the demo_raw.raw_customers_archive table."""

    def __init__(
        self,
        seed: int = 42,
        config: Optional[Dict] = None,
    ):
        """
        Initialize the archived customer generator.

        Args:
            seed: Random seed for reproducibility
            config: Configuration dictionary
        """
        self.fake = Faker()
        Faker.seed(seed)
        random.seed(seed)
        self.config = config or {}

    def generate_all(self, count: int = 5000) -> pd.DataFrame:
        """Generate archived (deleted) customer data."""
        records = []

        archive_reasons = [
            "account_deletion_request",
            "gdpr_right_to_be_forgotten",
            "inactive_account_cleanup",
            "duplicate_account_merged",
            "fraudulent_account",
            "company_closure",
        ]

        for i in range(count):
            # Generate dates in the past (archived accounts)
            archived_at = datetime.now() - timedelta(days=random.randint(30, 730))

            records.append({
                "customer_id": str(uuid.uuid4()),
                "email": f"deleted_{i}@archived.example.com",
                "name": f"[ARCHIVED] {self.fake.name()}",
                "archived_at": archived_at,
                "archive_reason": random.choice(archive_reasons),
                "_loaded_at": datetime.now(),
            })

        return pd.DataFrame(records)

    @staticmethod
    def get_schema() -> List[Dict]:
        """Return BigQuery schema definition."""
        return [
            {"name": "customer_id", "type": "STRING", "mode": "REQUIRED",
             "description": "ARCHIVED: Customer ID of deleted account"},
            {"name": "email", "type": "STRING", "mode": "NULLABLE",
             "description": "ARCHIVED: Anonymized email of deleted account"},
            {"name": "name", "type": "STRING", "mode": "NULLABLE",
             "description": "ARCHIVED: Marked name of deleted account"},
            {"name": "archived_at", "type": "TIMESTAMP", "mode": "NULLABLE",
             "description": "ARCHIVED: When the account was archived/deleted"},
            {"name": "archive_reason", "type": "STRING", "mode": "NULLABLE",
             "description": "ARCHIVED: Reason for archival"},
            {"name": "_loaded_at", "type": "TIMESTAMP", "mode": "NULLABLE",
             "description": "ETL load timestamp"},
        ]

    @staticmethod
    def get_table_options() -> Dict:
        """Return BigQuery table options."""
        return {
            "description": "Archived customers (deleted accounts). Historical only, not for active customer analysis. Contains accounts that have been deleted per GDPR or internal cleanup.",
            "labels": {
                "layer": "raw",
                "status": "archived",
                "warning": "deleted_accounts",
            },
        }
