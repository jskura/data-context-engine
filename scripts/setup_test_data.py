"""
Test Data Manager for End-to-End Testing.

This module provides idempotent test data setup for BigQuery,
ensuring consistent and repeatable test environments.
"""

import os
import time
from typing import Dict, List, Any, Optional
from dataclasses import dataclass
from datetime import date, datetime

from google.cloud import bigquery
from google.cloud.exceptions import NotFound
from google.oauth2 import service_account


@dataclass
class TestDataCounts:
    """Expected entity and relationship counts after extraction."""

    datasets: int
    tables: int
    views: int
    columns: int
    total_entities: int
    expected_relationships: int


class TestDataManager:
    """
    Manages test data in BigQuery for E2E testing.

    Features:
    - Idempotent setup (safe to run multiple times)
    - Known data counts for validation
    - Automatic cleanup
    - Verification of setup

    Example:
        >>> manager = TestDataManager(project_id="my-test-project")
        >>> counts = manager.setup_test_environment()
        >>> print(f"Created {counts.tables} tables with {counts.columns} columns")
    """

    def __init__(
        self,
        project_id: str,
        credentials_path: Optional[str] = None,
        location: str = "US",
    ):
        """
        Initialize TestDataManager.

        Args:
            project_id: GCP project ID for testing
            credentials_path: Path to service account key (optional, uses ADC if None)
            location: BigQuery location (default: US)
        """
        self.project_id = project_id
        self.location = location

        # Initialize BigQuery client
        if credentials_path:
            credentials = service_account.Credentials.from_service_account_file(
                credentials_path,
                scopes=["https://www.googleapis.com/auth/bigquery"],
            )
            self.client = bigquery.Client(
                project=project_id, credentials=credentials
            )
        else:
            # Use Application Default Credentials
            self.client = bigquery.Client(project=project_id)

    def setup_test_environment(self, row_count: int = 20) -> TestDataCounts:
        """
        Set up complete test environment with known data.

        This method is idempotent - safe to run multiple times.
        It will delete and recreate all test data.

        Args:
            row_count: Number of rows to create in each table

        Returns:
            TestDataCounts with expected entity and relationship counts
        """
        print(f"🛠️  Setting up test environment in project: {self.project_id}")
        print(f"   Location: {self.location}")
        print(f"   Row count per table: {row_count}")

        # Step 1: Clean up existing test data
        print("\n1️⃣  Cleaning up existing test data...")
        self._cleanup_test_datasets()

        # Step 2: Create test datasets
        print("\n2️⃣  Creating test datasets...")
        self._create_dataset("test_analytics", "Analytics test data")
        self._create_dataset("test_raw", "Raw test data")

        # Step 3: Create tables in test_analytics
        print("\n3️⃣  Creating test_analytics tables...")
        self._create_customers_table(row_count)
        self._create_orders_table(row_count * 2)  # More orders than customers
        self._create_products_table(15)

        # Step 4: Create view
        print("\n4️⃣  Creating test_analytics views...")
        self._create_customer_orders_view()

        # Step 5: Create tables in test_raw
        print("\n5️⃣  Creating test_raw tables...")
        self._create_events_table(row_count * 5)  # Many events
        self._create_logs_table(row_count * 3)

        # Step 6: Verify setup
        print("\n6️⃣  Verifying test data...")
        counts = self._verify_test_data()

        print(f"\n✅ Test environment ready!")
        print(f"   Datasets: {counts.datasets}")
        print(f"   Tables: {counts.tables}")
        print(f"   Views: {counts.views}")
        print(f"   Total columns: {counts.columns}")
        print(f"   Expected entities after extraction: ~{counts.total_entities}")
        print(f"   Expected relationships: ~{counts.expected_relationships}")

        return counts

    def cleanup_test_environment(self):
        """Remove all test datasets and data."""
        print(f"🗑️  Cleaning up test environment in project: {self.project_id}")
        self._cleanup_test_datasets()
        print("✅ Cleanup complete!")

    def _cleanup_test_datasets(self):
        """Delete test datasets if they exist."""
        for dataset_id in ["test_analytics", "test_raw"]:
            full_dataset_id = f"{self.project_id}.{dataset_id}"
            try:
                self.client.delete_dataset(
                    full_dataset_id,
                    delete_contents=True,
                    not_found_ok=True
                )
                print(f"   Deleted dataset: {dataset_id}")
            except Exception as e:
                print(f"   Warning: Could not delete {dataset_id}: {e}")

        # Wait for deletion to propagate
        time.sleep(2)

    def _create_dataset(self, dataset_id: str, description: str):
        """Create a BigQuery dataset."""
        full_dataset_id = f"{self.project_id}.{dataset_id}"

        dataset = bigquery.Dataset(full_dataset_id)
        dataset.location = self.location
        dataset.description = description

        dataset = self.client.create_dataset(dataset, exists_ok=True)
        print(f"   Created dataset: {dataset_id}")

    def _create_customers_table(self, row_count: int):
        """Create customers table with sample data."""
        table_id = f"{self.project_id}.test_analytics.customers"

        schema = [
            bigquery.SchemaField("customer_id", "INTEGER", mode="REQUIRED"),
            bigquery.SchemaField("customer_name", "STRING", mode="REQUIRED"),
            bigquery.SchemaField("email", "STRING"),  # PII - should be detected
            bigquery.SchemaField("signup_date", "DATE"),
            bigquery.SchemaField("country", "STRING"),
            bigquery.SchemaField("total_orders", "INTEGER"),
            bigquery.SchemaField("lifetime_value", "FLOAT64"),
        ]

        table = bigquery.Table(table_id, schema=schema)
        table.description = "Customer master data"
        table = self.client.create_table(table, exists_ok=True)

        # Insert sample data
        rows = []
        for i in range(1, row_count + 1):
            rows.append({
                "customer_id": i,
                "customer_name": f"Customer {i}",
                "email": f"customer{i}@test.example.com",
                "signup_date": str(date(2023, 1, 1)),
                "country": ["USA", "Canada", "UK", "Germany"][i % 4],
                "total_orders": i % 10,
                "lifetime_value": float(i * 100.5),
            })

        errors = self.client.insert_rows_json(table, rows)
        if errors:
            raise Exception(f"Failed to insert data: {errors}")

        print(f"   Created customers table with {row_count} rows")

    def _create_orders_table(self, row_count: int):
        """Create orders table with sample data."""
        table_id = f"{self.project_id}.test_analytics.orders"

        schema = [
            bigquery.SchemaField("order_id", "INTEGER", mode="REQUIRED"),
            bigquery.SchemaField("customer_id", "INTEGER", mode="REQUIRED"),
            bigquery.SchemaField("order_date", "DATE"),
            bigquery.SchemaField("amount", "FLOAT64"),
            bigquery.SchemaField("status", "STRING"),
            bigquery.SchemaField("product_id", "INTEGER"),
        ]

        table = bigquery.Table(table_id, schema=schema)
        table.description = "Order transactions"
        table = self.client.create_table(table, exists_ok=True)

        # Insert sample data
        rows = []
        for i in range(1, row_count + 1):
            rows.append({
                "order_id": 1000 + i,
                "customer_id": (i % 20) + 1,  # Reference customers
                "order_date": str(date(2023, 4, (i % 28) + 1)),
                "amount": float(50 + (i % 500)),
                "status": ["completed", "pending", "cancelled"][i % 3],
                "product_id": (i % 15) + 1,  # Reference products
            })

        errors = self.client.insert_rows_json(table, rows)
        if errors:
            raise Exception(f"Failed to insert data: {errors}")

        print(f"   Created orders table with {row_count} rows")

    def _create_products_table(self, row_count: int):
        """Create products table with sample data."""
        table_id = f"{self.project_id}.test_analytics.products"

        schema = [
            bigquery.SchemaField("product_id", "INTEGER", mode="REQUIRED"),
            bigquery.SchemaField("product_name", "STRING", mode="REQUIRED"),
            bigquery.SchemaField("category", "STRING"),
            bigquery.SchemaField("price", "FLOAT64"),
            bigquery.SchemaField("in_stock", "BOOLEAN"),
        ]

        table = bigquery.Table(table_id, schema=schema)
        table.description = "Product catalog"
        table = self.client.create_table(table, exists_ok=True)

        # Insert sample data
        categories = ["Electronics", "Furniture", "Books", "Clothing"]
        rows = []
        for i in range(1, row_count + 1):
            rows.append({
                "product_id": i,
                "product_name": f"Product {i}",
                "category": categories[i % len(categories)],
                "price": float(10 + (i * 15.99)),
                "in_stock": i % 3 != 0,  # 2/3 in stock
            })

        errors = self.client.insert_rows_json(table, rows)
        if errors:
            raise Exception(f"Failed to insert data: {errors}")

        print(f"   Created products table with {row_count} rows")

    def _create_customer_orders_view(self):
        """Create customer_orders view (tests view lineage)."""
        view_id = f"{self.project_id}.test_analytics.customer_orders"

        view_query = f"""
        SELECT
            c.customer_id,
            c.customer_name,
            c.email,
            o.order_id,
            o.order_date,
            o.amount,
            p.product_name,
            p.category
        FROM `{self.project_id}.test_analytics.customers` c
        JOIN `{self.project_id}.test_analytics.orders` o
            ON c.customer_id = o.customer_id
        JOIN `{self.project_id}.test_analytics.products` p
            ON o.product_id = p.product_id
        WHERE o.status = 'completed'
        """

        view = bigquery.Table(view_id)
        view.view_query = view_query
        view.description = "Customer orders with product details"

        view = self.client.create_table(view, exists_ok=True)
        print(f"   Created customer_orders view")

    def _create_events_table(self, row_count: int):
        """Create events table with partitioning and clustering."""
        table_id = f"{self.project_id}.test_raw.events"

        schema = [
            bigquery.SchemaField("event_id", "STRING", mode="REQUIRED"),
            bigquery.SchemaField("user_id", "INTEGER"),
            bigquery.SchemaField("event_type", "STRING"),
            bigquery.SchemaField("event_timestamp", "TIMESTAMP", mode="REQUIRED"),
            bigquery.SchemaField("event_data", "JSON"),
        ]

        table = bigquery.Table(table_id, schema=schema)
        table.description = "User event stream"

        # Add partitioning (by timestamp)
        table.time_partitioning = bigquery.TimePartitioning(
            type_=bigquery.TimePartitioningType.DAY,
            field="event_timestamp"
        )

        # Add clustering
        table.clustering_fields = ["user_id", "event_type"]

        table = self.client.create_table(table, exists_ok=True)

        # Insert sample data
        rows = []
        base_timestamp = datetime(2023, 5, 1, 10, 0, 0)
        for i in range(1, row_count + 1):
            timestamp = base_timestamp.replace(
                hour=10 + (i % 14),
                minute=i % 60
            )
            rows.append({
                "event_id": f"evt_{i:06d}",
                "user_id": (i % 20) + 1,
                "event_type": ["page_view", "click", "purchase"][i % 3],
                "event_timestamp": timestamp.isoformat(),
                "event_data": {"page": f"/page{i % 10}", "duration": i % 300},
            })

        errors = self.client.insert_rows_json(table, rows)
        if errors:
            raise Exception(f"Failed to insert data: {errors}")

        print(f"   Created events table with {row_count} rows (partitioned + clustered)")

    def _create_logs_table(self, row_count: int):
        """Create logs table."""
        table_id = f"{self.project_id}.test_raw.logs"

        schema = [
            bigquery.SchemaField("log_id", "STRING", mode="REQUIRED"),
            bigquery.SchemaField("timestamp", "TIMESTAMP"),
            bigquery.SchemaField("level", "STRING"),
            bigquery.SchemaField("message", "STRING"),
            bigquery.SchemaField("source", "STRING"),
        ]

        table = bigquery.Table(table_id, schema=schema)
        table.description = "Application logs"
        table = self.client.create_table(table, exists_ok=True)

        # Insert sample data
        rows = []
        base_timestamp = datetime(2023, 5, 1, 0, 0, 0)
        levels = ["INFO", "WARNING", "ERROR", "DEBUG"]
        for i in range(1, row_count + 1):
            timestamp = base_timestamp.replace(
                hour=i % 24,
                minute=(i * 5) % 60
            )
            rows.append({
                "log_id": f"log_{i:06d}",
                "timestamp": timestamp.isoformat(),
                "level": levels[i % len(levels)],
                "message": f"Test log message {i}",
                "source": f"service_{(i % 5) + 1}",
            })

        errors = self.client.insert_rows_json(table, rows)
        if errors:
            raise Exception(f"Failed to insert data: {errors}")

        print(f"   Created logs table with {row_count} rows")

    def _verify_test_data(self) -> TestDataCounts:
        """Verify test data and return expected counts."""

        # Count datasets
        datasets = list(self.client.list_datasets())
        test_datasets = [d for d in datasets if d.dataset_id.startswith("test_")]

        # Count tables and views
        tables_count = 0
        views_count = 0
        columns_count = 0

        for dataset in test_datasets:
            tables = list(self.client.list_tables(dataset.dataset_id))

            for table_item in tables:
                table = self.client.get_table(table_item.reference)

                if table.table_type == "TABLE":
                    tables_count += 1
                elif table.table_type == "VIEW":
                    views_count += 1

                # Count columns
                columns_count += len(table.schema)

        # Calculate expected counts after extraction
        # These match the expectations in E2E_TESTING_TDD.md
        expected_entities = (
            len(test_datasets)  # Datasets: 2
            + tables_count       # Tables: 5
            + views_count        # Views: 1
            + columns_count      # Columns: ~40
        )

        expected_relationships = (
            columns_count        # HAS_COLUMN: ~40
            + tables_count       # CONTAINS: ~5
            + 3                  # DERIVED_FROM: ~3 (view → tables)
        )

        return TestDataCounts(
            datasets=len(test_datasets),
            tables=tables_count,
            views=views_count,
            columns=columns_count,
            total_entities=expected_entities,
            expected_relationships=expected_relationships,
        )


def main():
    """CLI entry point for test data setup."""
    import argparse
    from dotenv import load_dotenv

    # Load environment variables
    load_dotenv(".env.test")

    parser = argparse.ArgumentParser(
        description="Set up test data for E2E testing"
    )
    parser.add_argument(
        "--project-id",
        default=os.getenv("GCP_PROJECT_ID"),
        help="GCP project ID"
    )
    parser.add_argument(
        "--credentials",
        default=os.getenv("TEST_SERVICE_ACCOUNT_KEY"),
        help="Path to service account key"
    )
    parser.add_argument(
        "--row-count",
        type=int,
        default=int(os.getenv("TEST_DATA_ROW_COUNT", "20")),
        help="Number of rows per table"
    )
    parser.add_argument(
        "--cleanup",
        action="store_true",
        help="Clean up test data instead of creating it"
    )

    args = parser.parse_args()

    if not args.project_id:
        print("❌ Error: GCP_PROJECT_ID not set")
        print("   Set it in .env.test or pass --project-id")
        return 1

    try:
        manager = TestDataManager(
            project_id=args.project_id,
            credentials_path=args.credentials if args.credentials else None,
        )

        if args.cleanup:
            manager.cleanup_test_environment()
        else:
            manager.setup_test_environment(row_count=args.row_count)

        return 0

    except Exception as e:
        print(f"\n❌ Error: {e}")
        import traceback
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    exit(main())
