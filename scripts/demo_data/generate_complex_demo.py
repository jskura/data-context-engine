#!/usr/bin/env python3
"""
Complex Demo Data Generator for Context Engine Knowledge Graph

Generates realistic demo data in BigQuery with:
- Long path traversals (5+ hops)
- Non-obvious joins through intermediate tables
- Non-obvious naming conventions
- Multiple valid paths between entities
- "Red herrings" (similar-looking but wrong tables)

Features:
- Correlated data (churn → cancellation → support tickets)
- Seasonal patterns in orders
- Customer journey coherence
- 21 interconnected tables
- Realistic row counts (10K-1M per table)

Usage:
    # Dry-run mode (generates CSVs locally)
    python generate_complex_demo.py --dry-run

    # Load to BigQuery
    python generate_complex_demo.py --project-id your-project-id

    # Custom row counts
    python generate_complex_demo.py --dry-run --scale 0.1  # 10% of default

Author: Claude Code
Created: 2026-01-11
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
    # Core generators
    CustomerGenerator,
    ProductGenerator,
    OrderGenerator,
    OrderItemGenerator,
    PaymentGenerator,
    SubscriptionGenerator,
    # Support generators
    TicketGenerator,
    TicketEventGenerator,
    NPSResponseGenerator,
    SubscriptionEventGenerator,
    # Bridge generators
    ProductCategoryBridgeGenerator,
    CustomerSegmentBridgeGenerator,
    SubscriptionPlanBridgeGenerator,
    # Lookup generators
    CategoryGenerator,
    CountryGenerator,
    SegmentGenerator,
    PlanGenerator,
    # Red herring generators
    DeprecatedLTVGenerator,
    CustomerBackupGenerator,
    ArchivedCustomerGenerator,
)

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)


class ComplexDemoDataOrchestrator:
    """Orchestrates the generation of complex demo data with correlations."""

    # Default row counts
    DEFAULT_ROW_COUNTS = {
        # Raw transactional
        "customers": 50000,
        "products": 2000,
        "orders": 500000,
        "order_items": 1500000,
        "payments": 600000,
        # Subscription
        "subscriptions": 30000,
        "subscription_events": None,  # Generated from subscriptions
        # Support
        "tickets": 100000,
        "ticket_events": None,  # Generated from tickets
        "nps_responses": 25000,
        # Red herrings
        "archived_customers": 5000,
    }

    def __init__(
        self,
        config_path: Optional[str] = None,
        project_id: Optional[str] = None,
        dry_run: bool = False,
        scale: float = 1.0,
    ):
        """
        Initialize the orchestrator.

        Args:
            config_path: Path to configuration YAML file
            project_id: GCP project ID
            dry_run: If True, output CSVs instead of loading to BigQuery
            scale: Scale factor for row counts (0.1 = 10%, 1.0 = 100%)
        """
        self.dry_run = dry_run
        self.scale = scale
        self.config = self._load_config(config_path)

        # Override project ID if provided
        if project_id:
            self.config.setdefault("gcp", {})["project_id"] = project_id

        self.project_id = self.config.get("gcp", {}).get("project_id", "context-engine-demo")
        self.dataset_name = self.config.get("datasets", {}).get("raw", {}).get("name", "demo_raw")
        self.seed = self.config.get("data_generation", {}).get("random_seed", 42)

        # Calculate scaled row counts
        self.row_counts = {
            key: int(value * scale) if value is not None else None
            for key, value in self.DEFAULT_ROW_COUNTS.items()
        }

        # Output directory for dry run
        self.output_dir = Path("output/complex_demo_data")

        # Store generated data for cross-references and correlations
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
        logger.info(f"Saved {len(df):,} rows to {output_path}")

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
        job.result()

        # Update table description and labels
        table = self.bq_client.get_table(table_ref)
        table.description = table_options.get("description", "")
        table.labels = table_options.get("labels", {})
        self.bq_client.update_table(table, ["description", "labels"])

        logger.info(f"Loaded {len(df):,} rows to {table_ref}")

    def _save_or_load(
        self,
        df: pd.DataFrame,
        table_name: str,
        generator_class,
    ) -> None:
        """Save to CSV or load to BigQuery based on mode."""
        self.generated_data[table_name] = df

        if self.dry_run:
            self._save_csv(df, table_name)
        else:
            self._load_to_bigquery(
                df,
                table_name,
                generator_class.get_schema(),
                generator_class.get_table_options(),
            )

    def run(self) -> Dict[str, int]:
        """Run the complete data generation process."""
        start_time = datetime.now()

        logger.info("=" * 70)
        logger.info("Complex Demo Data Generator - Knowledge Graph Platform")
        logger.info("=" * 70)
        logger.info(f"Mode: {'DRY RUN (CSV output)' if self.dry_run else 'BigQuery'}")
        logger.info(f"Project: {self.project_id}")
        logger.info(f"Dataset: {self.dataset_name}")
        logger.info(f"Scale: {self.scale * 100:.0f}%")
        logger.info(f"Random Seed: {self.seed}")
        logger.info("-" * 70)

        # =====================================================================
        # Phase 1: Lookup/Reference Tables (no dependencies)
        # =====================================================================
        logger.info("\n[Phase 1] Generating lookup/reference tables...")

        # Categories
        cat_gen = CategoryGenerator(seed=self.seed, config=self.config.get("data_generation", {}))
        categories_df = cat_gen.generate_all()
        self._save_or_load(categories_df, "lkp_categories", CategoryGenerator)

        # Countries
        country_gen = CountryGenerator(seed=self.seed, config=self.config.get("data_generation", {}))
        countries_df = country_gen.generate_all()
        self._save_or_load(countries_df, "lkp_countries", CountryGenerator)

        # Segments
        seg_gen = SegmentGenerator(seed=self.seed, config=self.config.get("data_generation", {}))
        segments_df = seg_gen.generate_all()
        self._save_or_load(segments_df, "lkp_segments", SegmentGenerator)

        # Plans
        plan_gen = PlanGenerator(seed=self.seed, config=self.config.get("data_generation", {}))
        plans_df = plan_gen.generate_all()
        self._save_or_load(plans_df, "raw_plans", PlanGenerator)

        # =====================================================================
        # Phase 2: Core Entities (customers, products)
        # =====================================================================
        logger.info("\n[Phase 2] Generating core entities...")

        # Customers
        cust_gen = CustomerGenerator(seed=self.seed, config=self.config.get("data_generation", {}))
        customers_df = cust_gen.generate_all(count=self.row_counts["customers"])
        self._save_or_load(customers_df, "raw_customers", CustomerGenerator)
        customer_ids = customers_df["customer_id"].tolist()

        # Products
        prod_gen = ProductGenerator(seed=self.seed, config=self.config.get("data_generation", {}))
        products_df = prod_gen.generate_all(count=self.row_counts["products"])
        self._save_or_load(products_df, "raw_products", ProductGenerator)
        product_ids = products_df["product_id"].tolist()

        # =====================================================================
        # Phase 3: Subscriptions and Subscription Events
        # =====================================================================
        logger.info("\n[Phase 3] Generating subscriptions and events...")

        # Subscriptions
        sub_gen = SubscriptionGenerator(
            seed=self.seed,
            config=self.config.get("data_generation", {}),
            customer_ids=customer_ids,
        )
        subscriptions_df = sub_gen.generate_all(count=self.row_counts["subscriptions"])
        self._save_or_load(subscriptions_df, "raw_subscriptions", SubscriptionGenerator)

        # Subscription Events (tbl_sub_evt - non-obvious naming)
        sub_evt_gen = SubscriptionEventGenerator(
            seed=self.seed,
            config=self.config.get("data_generation", {}),
            subscription_data=subscriptions_df,
        )
        sub_events_df = sub_evt_gen.generate_all()
        self._save_or_load(sub_events_df, "tbl_sub_evt", SubscriptionEventGenerator)

        # =====================================================================
        # Phase 4: Support Tables (correlated with subscriptions)
        # =====================================================================
        logger.info("\n[Phase 4] Generating support tables (with churn correlation)...")

        # Tickets (correlated with churned subscriptions)
        ticket_gen = TicketGenerator(
            seed=self.seed,
            config=self.config.get("data_generation", {}),
            customer_ids=customer_ids,
            subscription_data=subscriptions_df,
        )
        tickets_df = ticket_gen.generate_all(count=self.row_counts["tickets"])
        self._save_or_load(tickets_df, "raw_tickets", TicketGenerator)

        # Ticket Events (tbl_ticket_ev - non-obvious naming)
        ticket_evt_gen = TicketEventGenerator(
            seed=self.seed,
            config=self.config.get("data_generation", {}),
            tickets_data=tickets_df,
        )
        ticket_events_df = ticket_evt_gen.generate_all()
        self._save_or_load(ticket_events_df, "tbl_ticket_ev", TicketEventGenerator)

        # NPS Responses (correlated with churned customers and tickets)
        nps_gen = NPSResponseGenerator(
            seed=self.seed,
            config=self.config.get("data_generation", {}),
            customer_ids=customer_ids,
            subscription_data=subscriptions_df,
            ticket_data=tickets_df,
        )
        nps_df = nps_gen.generate_all(count=self.row_counts["nps_responses"])
        self._save_or_load(nps_df, "raw_nps_responses", NPSResponseGenerator)

        # =====================================================================
        # Phase 5: Orders and Payments
        # =====================================================================
        logger.info("\n[Phase 5] Generating orders and payments...")

        # Orders
        order_gen = OrderGenerator(
            seed=self.seed,
            config=self.config.get("data_generation", {}),
            customer_ids=customer_ids,
        )
        orders_df = order_gen.generate_all(count=self.row_counts["orders"])
        self._save_or_load(orders_df, "raw_orders", OrderGenerator)
        order_ids = orders_df["order_id"].tolist()

        # Order Items
        order_item_gen = OrderItemGenerator(
            seed=self.seed,
            config=self.config.get("data_generation", {}),
            order_ids=order_ids,
            product_ids=product_ids,
        )
        order_items_df = order_item_gen.generate_all(count=self.row_counts["order_items"])
        self._save_or_load(order_items_df, "raw_order_items", OrderItemGenerator)

        # Payments
        order_customer_map = dict(zip(orders_df["order_id"], orders_df["customer_id"]))
        payment_gen = PaymentGenerator(
            seed=self.seed,
            config=self.config.get("data_generation", {}),
            order_customer_map=order_customer_map,
        )
        payments_df = payment_gen.generate_all(count=self.row_counts["payments"])
        self._save_or_load(payments_df, "raw_payments", PaymentGenerator)

        # =====================================================================
        # Phase 6: Bridge/Crossref Tables
        # =====================================================================
        logger.info("\n[Phase 6] Generating bridge/crossref tables...")

        # Product-Category Bridge (xref_p2c - non-obvious naming)
        category_ids = categories_df["category_id"].tolist()
        p2c_gen = ProductCategoryBridgeGenerator(
            seed=self.seed,
            config=self.config.get("data_generation", {}),
            product_ids=product_ids,
            category_ids=category_ids,
        )
        p2c_df = p2c_gen.generate_all()
        self._save_or_load(p2c_df, "xref_p2c", ProductCategoryBridgeGenerator)

        # Customer-Segment Bridge (xref_cust_seg - non-obvious naming)
        segment_ids = segments_df["segment_id"].tolist()
        cust_seg_gen = CustomerSegmentBridgeGenerator(
            seed=self.seed,
            config=self.config.get("data_generation", {}),
            customer_ids=customer_ids,
            segment_ids=segment_ids,
            subscription_data=subscriptions_df,
        )
        cust_seg_df = cust_seg_gen.generate_all()
        self._save_or_load(cust_seg_df, "xref_cust_seg", CustomerSegmentBridgeGenerator)

        # Subscription-Plan Bridge (xref_sub_plan - non-obvious naming)
        plan_ids = plans_df["plan_id"].tolist()
        sub_plan_gen = SubscriptionPlanBridgeGenerator(
            seed=self.seed,
            config=self.config.get("data_generation", {}),
            subscription_data=subscriptions_df,
            plan_ids=plan_ids,
        )
        sub_plan_df = sub_plan_gen.generate_all()
        self._save_or_load(sub_plan_df, "xref_sub_plan", SubscriptionPlanBridgeGenerator)

        # =====================================================================
        # Phase 7: Red Herring Tables
        # =====================================================================
        logger.info("\n[Phase 7] Generating red herring tables...")

        # Deprecated LTV Calculation (dm_ltv_calc_v2)
        ltv_gen = DeprecatedLTVGenerator(
            seed=self.seed,
            config=self.config.get("data_generation", {}),
            customer_ids=customer_ids,
        )
        ltv_df = ltv_gen.generate_all()
        self._save_or_load(ltv_df, "dm_ltv_calc_v2", DeprecatedLTVGenerator)

        # Customer Backup (tmp_cust_bkup)
        backup_gen = CustomerBackupGenerator(
            seed=self.seed,
            config=self.config.get("data_generation", {}),
            customer_data=customers_df,
        )
        backup_df = backup_gen.generate_all()
        self._save_or_load(backup_df, "tmp_cust_bkup", CustomerBackupGenerator)

        # Archived Customers (raw_customers_archive)
        archive_gen = ArchivedCustomerGenerator(
            seed=self.seed,
            config=self.config.get("data_generation", {}),
        )
        archive_df = archive_gen.generate_all(count=self.row_counts["archived_customers"])
        self._save_or_load(archive_df, "raw_customers_archive", ArchivedCustomerGenerator)

        # =====================================================================
        # Summary
        # =====================================================================
        elapsed = (datetime.now() - start_time).total_seconds()
        total_rows = sum(len(df) for df in self.generated_data.values())

        logger.info("\n" + "=" * 70)
        logger.info("Generation Complete!")
        logger.info("-" * 70)
        logger.info(f"Tables generated: {len(self.generated_data)}")
        logger.info(f"Total rows: {total_rows:,}")
        logger.info(f"Elapsed time: {elapsed:.1f} seconds")
        logger.info("=" * 70)

        if self.dry_run:
            logger.info(f"\nCSV files saved to: {self.output_dir.absolute()}")
        else:
            logger.info(f"\nData loaded to: {self.project_id}.{self.dataset_name}")

        # Print table summary
        logger.info("\nTable Summary:")
        logger.info("-" * 50)
        for table_name, df in sorted(self.generated_data.items()):
            logger.info(f"  {table_name:30s} {len(df):>10,} rows")

        return {name: len(df) for name, df in self.generated_data.items()}


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Generate complex demo data for Context Engine Knowledge Graph",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Dry-run mode (generates CSVs locally)
  python generate_complex_demo.py --dry-run

  # Load to BigQuery
  python generate_complex_demo.py --project-id your-project-id

  # Small test run (10% of default row counts)
  python generate_complex_demo.py --dry-run --scale 0.1

  # Custom configuration
  python generate_complex_demo.py --config custom_config.yaml --dry-run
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
        "--scale",
        type=float,
        default=1.0,
        help="Scale factor for row counts (0.1 = 10%%, 1.0 = 100%%)",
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

    # Create orchestrator and run
    orchestrator = ComplexDemoDataOrchestrator(
        config_path=args.config,
        project_id=args.project_id,
        dry_run=args.dry_run,
        scale=args.scale,
    )

    try:
        orchestrator.run()
    except Exception as e:
        logger.error(f"Generation failed: {e}")
        raise


if __name__ == "__main__":
    main()
