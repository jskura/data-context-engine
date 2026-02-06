#!/usr/bin/env python3
"""
Demo Data Generator for Context Engine Knowledge Graph

Generates realistic e-commerce/SaaS demo data in BigQuery that
the Knowledge Graph extractors can harvest for demonstrations.

Features:
- Generates 6 interconnected tables with realistic relationships
- Supports dry-run mode (CSV output without BigQuery access)
- Configurable via YAML file
- Reproducible with random seed
- Includes column descriptions and table labels

Usage:
    # Dry-run mode (generates CSVs locally)
    python create_bigquery_demo.py --dry-run

    # Load to BigQuery
    python create_bigquery_demo.py --project-id your-project-id

    # Custom configuration
    python create_bigquery_demo.py --config custom_config.yaml --dry-run
"""

import argparse
import logging
import os
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional

import pandas as pd
import yaml

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent))

from generators import (
    CustomerGenerator,
    OrderGenerator,
    OrderItemGenerator,
    PaymentGenerator,
    ProductGenerator,
    SubscriptionGenerator,
)

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)


class DemoDataOrchestrator:
    """Orchestrates the generation and loading of all demo data tables."""

    def __init__(
        self,
        config_path: Optional[str] = None,
        project_id: Optional[str] = None,
        dry_run: bool = False,
    ):
        """
        Initialize the orchestrator.

        Args:
            config_path: Path to configuration YAML file
            project_id: GCP project ID (overrides config)
            dry_run: If True, output CSVs instead of loading to BigQuery
        """
        self.dry_run = dry_run
        self.config = self._load_config(config_path)

        # Override project ID if provided
        if project_id:
            self.config.setdefault("gcp", {})["project_id"] = project_id

        self.project_id = self.config.get("gcp", {}).get("project_id", "context-engine-demo")
        self.dataset_name = self.config.get("datasets", {}).get("raw", {}).get("name", "demo_raw")
        self.seed = self.config.get("data_generation", {}).get("random_seed", 42)

        # Row counts
        row_counts = self.config.get("data_generation", {}).get("row_counts", {})
        self.row_counts = {
            "customers": row_counts.get("customers", 10000),
            "products": row_counts.get("products", 500),
            "orders": row_counts.get("orders", 100000),
            "order_items": row_counts.get("order_items", 300000),
            "payments": row_counts.get("payments", 120000),
            "subscriptions": row_counts.get("subscriptions", 8000),
        }

        # Dry run settings
        dry_run_config = self.config.get("dry_run", {})
        self.output_dir = Path(dry_run_config.get("output_dir", "output/demo_data"))

        # Store generated data for cross-references
        self.generated_data: Dict[str, pd.DataFrame] = {}

        # BigQuery client (lazy loaded)
        self._bq_client = None

    def _load_config(self, config_path: Optional[str]) -> Dict[str, Any]:
        """Load configuration from YAML file."""
        if config_path is None:
            config_path = Path(__file__).parent / "bigquery_config.yaml"

        config_path = Path(config_path)
        if not config_path.exists():
            logger.warning(f"Config file not found: {config_path}. Using defaults.")
            return {}

        with open(config_path, "r") as f:
            config = yaml.safe_load(f) or {}

        logger.info(f"Loaded configuration from {config_path}")
        return config

    @property
    def bq_client(self):
        """Lazy-load BigQuery client."""
        if self._bq_client is None and not self.dry_run:
            try:
                from google.cloud import bigquery

                self._bq_client = bigquery.Client(project=self.project_id)
                logger.info(f"Connected to BigQuery project: {self.project_id}")
            except ImportError:
                logger.error("google-cloud-bigquery not installed. Use --dry-run or install the package.")
                raise
            except Exception as e:
                logger.error(f"Failed to connect to BigQuery: {e}")
                raise
        return self._bq_client

    def _save_csv(self, df: pd.DataFrame, table_name: str) -> None:
        """Save DataFrame to CSV in dry-run mode."""
        self.output_dir.mkdir(parents=True, exist_ok=True)
        output_path = self.output_dir / f"{table_name}.csv"
        df.to_csv(output_path, index=False)
        logger.info(f"Saved {len(df)} rows to {output_path}")

    def _load_to_bigquery(
        self,
        df: pd.DataFrame,
        table_name: str,
        schema: list,
        table_options: dict,
    ) -> None:
        """Load DataFrame to BigQuery."""
        from google.cloud import bigquery

        table_ref = f"{self.project_id}.{self.dataset_name}.{table_name}"

        # Create job config
        job_config = bigquery.LoadJobConfig(
            schema=[
                bigquery.SchemaField(
                    name=field["name"],
                    field_type=field["type"],
                    mode=field.get("mode", "NULLABLE"),
                    description=field.get("description", ""),
                )
                for field in schema
            ],
            write_disposition=bigquery.WriteDisposition.WRITE_TRUNCATE,
        )

        # Load data
        job = self.bq_client.load_table_from_dataframe(df, table_ref, job_config=job_config)
        job.result()  # Wait for completion

        # Get table info
        table = self.bq_client.get_table(table_ref)
        logger.info(f"Loaded {table.num_rows} rows to {table_ref}")

        # Update table description and labels
        table.description = table_options.get("description", "")
        table.labels = table_options.get("labels", {})
        self.bq_client.update_table(table, ["description", "labels"])

    def _ensure_dataset_exists(self) -> None:
        """Create the dataset if it doesn't exist."""
        if self.dry_run:
            return

        from google.cloud import bigquery

        dataset_ref = f"{self.project_id}.{self.dataset_name}"
        dataset = bigquery.Dataset(dataset_ref)
        dataset.location = self.config.get("gcp", {}).get("location", "US")

        dataset_config = self.config.get("datasets", {}).get("raw", {})
        dataset.description = dataset_config.get("description", "Demo raw data")
        dataset.labels = dataset_config.get("labels", {})

        self.bq_client.create_dataset(dataset, exists_ok=True)
        logger.info(f"Dataset {dataset_ref} ready")

    def generate_customers(self) -> pd.DataFrame:
        """Generate customer data."""
        logger.info(f"Generating {self.row_counts['customers']} customers...")

        generator = CustomerGenerator(
            seed=self.seed,
            config=self.config.get("data_generation", {}),
        )
        df = generator.generate_all(count=self.row_counts["customers"])
        self.generated_data["customers"] = df

        if self.dry_run:
            self._save_csv(df, "customers")
        else:
            self._load_to_bigquery(
                df,
                "customers",
                generator.get_schema(),
                generator.get_table_options(),
            )

        return df

    def generate_products(self) -> pd.DataFrame:
        """Generate product data."""
        logger.info(f"Generating {self.row_counts['products']} products...")

        generator = ProductGenerator(
            seed=self.seed,
            config=self.config.get("data_generation", {}),
        )
        df = generator.generate_all(count=self.row_counts["products"])
        self.generated_data["products"] = df

        if self.dry_run:
            self._save_csv(df, "products")
        else:
            self._load_to_bigquery(
                df,
                "products",
                generator.get_schema(),
                generator.get_table_options(),
            )

        return df

    def generate_orders(self) -> pd.DataFrame:
        """Generate order data."""
        logger.info(f"Generating {self.row_counts['orders']} orders...")

        # Get customer IDs for foreign key reference
        customer_ids = []
        if "customers" in self.generated_data:
            customer_ids = self.generated_data["customers"]["customer_id"].tolist()

        generator = OrderGenerator(
            seed=self.seed,
            config=self.config.get("data_generation", {}),
            customer_ids=customer_ids,
        )
        df = generator.generate_all(count=self.row_counts["orders"])
        self.generated_data["orders"] = df

        if self.dry_run:
            self._save_csv(df, "orders")
        else:
            self._load_to_bigquery(
                df,
                "orders",
                generator.get_schema(),
                generator.get_table_options(),
            )

        return df

    def generate_order_items(self) -> pd.DataFrame:
        """Generate order items data."""
        logger.info(f"Generating {self.row_counts['order_items']} order items...")

        # Get order and product IDs for foreign key references
        order_ids = []
        product_ids = []
        if "orders" in self.generated_data:
            order_ids = self.generated_data["orders"]["order_id"].tolist()
        if "products" in self.generated_data:
            product_ids = self.generated_data["products"]["product_id"].tolist()

        generator = OrderItemGenerator(
            seed=self.seed,
            config=self.config.get("data_generation", {}),
            order_ids=order_ids,
            product_ids=product_ids,
        )
        df = generator.generate_all(count=self.row_counts["order_items"])
        self.generated_data["order_items"] = df

        if self.dry_run:
            self._save_csv(df, "order_items")
        else:
            self._load_to_bigquery(
                df,
                "order_items",
                generator.get_schema(),
                generator.get_table_options(),
            )

        return df

    def generate_payments(self) -> pd.DataFrame:
        """Generate payment data."""
        logger.info(f"Generating {self.row_counts['payments']} payments...")

        # Build order -> customer mapping for foreign key references
        order_customer_map = {}
        if "orders" in self.generated_data:
            orders_df = self.generated_data["orders"]
            order_customer_map = dict(zip(orders_df["order_id"], orders_df["customer_id"]))

        generator = PaymentGenerator(
            seed=self.seed,
            config=self.config.get("data_generation", {}),
            order_customer_map=order_customer_map,
        )
        df = generator.generate_all(count=self.row_counts["payments"])
        self.generated_data["payments"] = df

        if self.dry_run:
            self._save_csv(df, "payments")
        else:
            self._load_to_bigquery(
                df,
                "payments",
                generator.get_schema(),
                generator.get_table_options(),
            )

        return df

    def generate_subscriptions(self) -> pd.DataFrame:
        """Generate subscription data."""
        logger.info(f"Generating {self.row_counts['subscriptions']} subscriptions...")

        # Get customer IDs for foreign key reference
        customer_ids = []
        if "customers" in self.generated_data:
            customer_ids = self.generated_data["customers"]["customer_id"].tolist()

        generator = SubscriptionGenerator(
            seed=self.seed,
            config=self.config.get("data_generation", {}),
            customer_ids=customer_ids,
        )
        df = generator.generate_all(count=self.row_counts["subscriptions"])
        self.generated_data["subscriptions"] = df

        if self.dry_run:
            self._save_csv(df, "subscriptions")
        else:
            self._load_to_bigquery(
                df,
                "subscriptions",
                generator.get_schema(),
                generator.get_table_options(),
            )

        return df

    def run(self) -> Dict[str, int]:
        """
        Run the complete data generation process.

        Returns:
            Dictionary of table names to row counts
        """
        start_time = datetime.now()

        logger.info("=" * 60)
        logger.info("Demo Data Generator - Knowledge Graph Platform")
        logger.info("=" * 60)
        logger.info(f"Mode: {'DRY RUN (CSV output)' if self.dry_run else 'BigQuery'}")
        logger.info(f"Project: {self.project_id}")
        logger.info(f"Dataset: {self.dataset_name}")
        logger.info(f"Random Seed: {self.seed}")
        logger.info("-" * 60)

        if not self.dry_run:
            self._ensure_dataset_exists()

        # Generate tables in dependency order
        # 1. Independent tables first
        self.generate_customers()
        self.generate_products()

        # 2. Tables that depend on customers/products
        self.generate_orders()

        # 3. Tables that depend on orders
        self.generate_order_items()
        self.generate_payments()

        # 4. Tables that depend on customers only
        self.generate_subscriptions()

        # Summary
        elapsed = (datetime.now() - start_time).total_seconds()
        total_rows = sum(len(df) for df in self.generated_data.values())

        logger.info("-" * 60)
        logger.info("Generation Complete!")
        logger.info(f"Total rows generated: {total_rows:,}")
        logger.info(f"Elapsed time: {elapsed:.1f} seconds")
        logger.info("=" * 60)

        if self.dry_run:
            logger.info(f"CSV files saved to: {self.output_dir.absolute()}")
        else:
            logger.info(f"Data loaded to BigQuery dataset: {self.project_id}.{self.dataset_name}")

        return {name: len(df) for name, df in self.generated_data.items()}

    def verify(self) -> bool:
        """
        Verify the generated data.

        Returns:
            True if verification passes
        """
        logger.info("Verifying generated data...")

        issues = []

        # Check row counts
        for table_name, expected_count in self.row_counts.items():
            if table_name not in self.generated_data:
                issues.append(f"Missing table: {table_name}")
                continue

            actual_count = len(self.generated_data[table_name])
            if actual_count != expected_count:
                issues.append(
                    f"{table_name}: expected {expected_count} rows, got {actual_count}"
                )

        # Check foreign key integrity
        if "orders" in self.generated_data and "customers" in self.generated_data:
            order_customer_ids = set(self.generated_data["orders"]["customer_id"])
            customer_ids = set(self.generated_data["customers"]["customer_id"])
            missing = order_customer_ids - customer_ids
            if missing:
                issues.append(f"Orders reference {len(missing)} non-existent customers")

        # Check data quality
        if "customers" in self.generated_data:
            df = self.generated_data["customers"]
            null_emails = df["email"].isna().sum()
            if null_emails > 0:
                logger.warning(f"Customers: {null_emails} null email addresses")

        if issues:
            for issue in issues:
                logger.error(f"Verification issue: {issue}")
            return False

        logger.info("Verification passed!")
        return True


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Generate demo data for Context Engine Knowledge Graph",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Dry-run mode (generates CSVs locally)
  python create_bigquery_demo.py --dry-run

  # Load to BigQuery
  python create_bigquery_demo.py --project-id your-project-id

  # Custom row counts
  python create_bigquery_demo.py --dry-run --customers 1000 --orders 10000

  # Custom configuration
  python create_bigquery_demo.py --config custom_config.yaml --dry-run
        """,
    )

    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Generate CSV files instead of loading to BigQuery",
    )
    parser.add_argument(
        "--project-id",
        type=str,
        help="GCP project ID (overrides config)",
    )
    parser.add_argument(
        "--config",
        type=str,
        help="Path to configuration YAML file",
    )
    parser.add_argument(
        "--output-dir",
        type=str,
        help="Output directory for CSV files (dry-run mode)",
    )
    parser.add_argument(
        "--customers",
        type=int,
        help="Number of customers to generate",
    )
    parser.add_argument(
        "--orders",
        type=int,
        help="Number of orders to generate",
    )
    parser.add_argument(
        "--products",
        type=int,
        help="Number of products to generate",
    )
    parser.add_argument(
        "--verify",
        action="store_true",
        help="Verify data after generation",
    )
    parser.add_argument(
        "--verbose",
        "-v",
        action="store_true",
        help="Enable verbose logging",
    )

    args = parser.parse_args()

    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)

    # Create orchestrator
    orchestrator = DemoDataOrchestrator(
        config_path=args.config,
        project_id=args.project_id,
        dry_run=args.dry_run,
    )

    # Override row counts if specified
    if args.customers:
        orchestrator.row_counts["customers"] = args.customers
    if args.orders:
        orchestrator.row_counts["orders"] = args.orders
    if args.products:
        orchestrator.row_counts["products"] = args.products

    # Override output directory if specified
    if args.output_dir:
        orchestrator.output_dir = Path(args.output_dir)

    # Run generation
    try:
        row_counts = orchestrator.run()

        if args.verify:
            if not orchestrator.verify():
                sys.exit(1)

        # Print summary
        print("\nGenerated Tables:")
        print("-" * 40)
        for table_name, count in row_counts.items():
            print(f"  {table_name}: {count:,} rows")

    except Exception as e:
        logger.error(f"Generation failed: {e}")
        raise


if __name__ == "__main__":
    main()
