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
        print(f"[SETUP] Setting up test environment in project: {self.project_id}")
        print(f"   Location: {self.location}")
        print(f"   Row count per table: {row_count}")

        # Step 1: Clean up existing test data
        print("\n[1/6] Cleaning up existing test data...")
        self._cleanup_test_datasets()

        # Step 2: Create test datasets
        print("\n[2/6] Creating test datasets...")
        self._create_dataset("test_analytics", "Analytics test data")
        self._create_dataset("test_raw", "Raw test data")
        time.sleep(3)  # Wait for datasets to be available

        # Step 3: Create tables in test_analytics
        print("\n[3/6] Creating test_analytics tables...")
        self._create_customers_table(row_count)
        self._create_orders_table(row_count * 2)  # More orders than customers
        self._create_products_table(15)

        # Step 4: Create view
        print("\n[4/6] Creating test_analytics views...")
        self._create_customer_orders_view()

        # Step 5: Create tables in test_raw
        print("\n[5/6] Creating test_raw tables...")
        self._create_events_table(row_count * 5)  # Many events
        self._create_logs_table(row_count * 3)

        # Step 6: Verify setup
        print("\n[6/6] Verifying test data...")
        counts = self._verify_test_data()

        print(f"\n[SUCCESS] Test environment ready!")
        print(f"   Datasets: {counts.datasets}")
        print(f"   Tables: {counts.tables}")
        print(f"   Views: {counts.views}")
        print(f"   Total columns: {counts.columns}")
        print(f"   Expected entities after extraction: ~{counts.total_entities}")
        print(f"   Expected relationships: ~{counts.expected_relationships}")

        return counts

    def cleanup_test_environment(self):
        """Remove all test datasets and data."""
        print(f"[CLEANUP] Cleaning up test environment in project: {self.project_id}")
        self._cleanup_test_datasets()
        print("[SUCCESS] Cleanup complete!")

    def _cleanup_test_datasets(self):
        """Delete tables in test datasets and wait for deletion to complete."""
        deleted_tables = []
        for dataset_id in ["test_analytics", "test_raw"]:
            full_dataset_id = f"{self.project_id}.{dataset_id}"
            try:
                # Try to list and delete tables instead of whole dataset
                dataset_ref = self.client.dataset(dataset_id)
                tables = list(self.client.list_tables(dataset_ref))
                for table_item in tables:
                    self.client.delete_table(table_item.reference)
                    deleted_tables.append(table_item.reference)
                    print(f"   Deleted table: {table_item.table_id}")
                if tables:
                    print(f"   Cleaned dataset: {dataset_id}")
                else:
                    print(f"   Dataset {dataset_id} already empty")
            except Exception as e:
                # Dataset may not exist yet, that's fine
                print(f"   Dataset {dataset_id} does not exist or is empty")

        # Wait for tables to be fully deleted by polling
        if deleted_tables:
            print("   Waiting for tables to be fully deleted...")
            max_wait = 60  # Max 60 seconds
            for _ in range(max_wait):
                # Check if any table still exists
                all_deleted = True
                for table_ref in deleted_tables:
                    try:
                        self.client.get_table(table_ref)
                        all_deleted = False
                        break
                    except NotFound:
                        pass  # Table is deleted
                if all_deleted:
                    print("   All tables fully deleted")
                    break
                time.sleep(1)
            else:
                print("   Warning: Some tables may still be pending deletion")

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
        created_table = self.client.create_table(table, exists_ok=True)

        # Build INSERT statement with VALUES clause
        values = []
        countries = ["USA", "Canada", "UK", "Germany"]
        for i in range(1, row_count + 1):
            values.append(
                f"({i}, 'Customer {i}', 'customer{i}@test.example.com', "
                f"DATE '2023-01-01', '{countries[i % 4]}', {i % 10}, {float(i * 100.5)})"
            )

        query = f"""
        INSERT INTO `{table_id}`
        (customer_id, customer_name, email, signup_date, country, total_orders, lifetime_value)
        VALUES {', '.join(values)}
        """
        self.client.query(query).result()  # Wait for completion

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

        # Build INSERT statement
        values = []
        statuses = ["completed", "pending", "cancelled"]
        for i in range(1, row_count + 1):
            values.append(
                f"({1000 + i}, {(i % 20) + 1}, DATE '2023-04-{(i % 28) + 1:02d}', "
                f"{float(50 + (i % 500))}, '{statuses[i % 3]}', {(i % 15) + 1})"
            )

        query = f"""
        INSERT INTO `{table_id}`
        (order_id, customer_id, order_date, amount, status, product_id)
        VALUES {', '.join(values)}
        """
        self.client.query(query).result()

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

        # Build INSERT statement
        values = []
        categories = ["Electronics", "Furniture", "Books", "Clothing"]
        for i in range(1, row_count + 1):
            in_stock = "TRUE" if i % 3 != 0 else "FALSE"
            values.append(
                f"({i}, 'Product {i}', '{categories[i % len(categories)]}', "
                f"{float(10 + (i * 15.99))}, {in_stock})"
            )

        query = f"""
        INSERT INTO `{table_id}`
        (product_id, product_name, category, price, in_stock)
        VALUES {', '.join(values)}
        """
        self.client.query(query).result()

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

        # Build INSERT statement
        import json
        values = []
        event_types = ["page_view", "click", "purchase"]
        base_timestamp = datetime(2023, 5, 1, 10, 0, 0)
        for i in range(1, row_count + 1):
            timestamp = base_timestamp.replace(
                hour=10 + (i % 14),
                minute=i % 60
            )
            event_data = json.dumps({"page": f"/page{i % 10}", "duration": i % 300})
            values.append(
                f"('evt_{i:06d}', {(i % 20) + 1}, '{event_types[i % 3]}', "
                f"TIMESTAMP '{timestamp.isoformat()}', JSON '{event_data}')"
            )

        query = f"""
        INSERT INTO `{table_id}`
        (event_id, user_id, event_type, event_timestamp, event_data)
        VALUES {', '.join(values)}
        """
        self.client.query(query).result()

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

        # Build INSERT statement
        values = []
        base_timestamp = datetime(2023, 5, 1, 0, 0, 0)
        levels = ["INFO", "WARNING", "ERROR", "DEBUG"]
        for i in range(1, row_count + 1):
            timestamp = base_timestamp.replace(
                hour=i % 24,
                minute=(i * 5) % 60
            )
            values.append(
                f"('log_{i:06d}', TIMESTAMP '{timestamp.isoformat()}', "
                f"'{levels[i % len(levels)]}', 'Test log message {i}', 'service_{(i % 5) + 1}')"
            )

        query = f"""
        INSERT INTO `{table_id}`
        (log_id, timestamp, level, message, source)
        VALUES {', '.join(values)}
        """
        self.client.query(query).result()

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
        print("[ERROR] GCP_PROJECT_ID not set")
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
        print(f"\n[ERROR] {e}")
        import traceback
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    exit(main())
