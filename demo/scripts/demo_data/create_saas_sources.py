#!/usr/bin/env python3
"""
SaaS Source Data Generator — Orchestrator

Generates ~180K rows across 15 BigQuery tables (4 datasets: salesforce, stripe,
segment, zendesk) with cross-system referential consistency via SharedIdentityPool.

Usage:
    # Dry-run (CSV output, no BigQuery)
    python3 demo/scripts/demo_data/create_saas_sources.py --dry-run

    # Dry-run with verification
    python3 demo/scripts/demo_data/create_saas_sources.py --dry-run --verify

    # Load to BigQuery
    python3 demo/scripts/demo_data/create_saas_sources.py --project-id your-project

    # Custom seed
    python3 demo/scripts/demo_data/create_saas_sources.py --dry-run --seed 123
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

from generators.saas_sources import (
    SharedIdentityPool,
    SfdcAccountGenerator,
    SfdcContactGenerator,
    SfdcOpportunityGenerator,
    SfdcActivityGenerator,
    StripeCustomerGenerator,
    StripeSubscriptionGenerator,
    StripeInvoiceGenerator,
    StripeChargeGenerator,
    SegmentUserGenerator,
    SegmentIdentifyGenerator,
    SegmentTrackGenerator,
    SegmentPageGenerator,
    ZendeskUserGenerator,
    ZendeskTicketGenerator,
    ZendeskSatisfactionGenerator,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)


class SaasSourceOrchestrator:
    """Orchestrates generation and loading of all 15 SaaS source tables."""

    def __init__(
        self,
        config_path: Optional[str] = None,
        project_id: Optional[str] = None,
        dry_run: bool = False,
        seed: int = 42,
    ):
        self.dry_run = dry_run
        self.seed = seed
        self.config = self._load_config(config_path)

        if project_id:
            self.config.setdefault("gcp", {})["project_id"] = project_id

        self.project_id = self.config.get("gcp", {}).get("project_id", "jsk-dataplex-demo-380508")
        self.output_dir = Path(self.config.get("dry_run", {}).get("output_dir", "output/saas_sources"))

        # Row counts from config
        rc = self.config.get("row_counts", {})
        self.row_counts = {
            "sfdc_opportunities": rc.get("sfdc_opportunities", 3000),
            "sfdc_activities": rc.get("sfdc_activities", 10000),
            "stripe_individual_customers": rc.get("stripe_individual_customers", 9500),
            "stripe_subscriptions": rc.get("stripe_subscriptions", 12000),
            "stripe_invoices": rc.get("stripe_invoices", 30000),
            "stripe_charges": rc.get("stripe_charges", 25000),
            "segment_identifies": rc.get("segment_identifies", 15000),
            "segment_tracks": rc.get("segment_tracks", 30000),
            "segment_pages": rc.get("segment_pages", 20000),
            "zendesk_tickets": rc.get("zendesk_tickets", 8000),
            "zendesk_satisfaction": rc.get("zendesk_satisfaction", 3000),
        }

        # Identity pool config
        id_config = self.config.get("identity", {})
        self.num_companies = id_config.get("num_companies", 500)
        self.num_people = id_config.get("num_people", 2000)
        self.num_agents = id_config.get("num_agents", 200)

        # Generated data store
        self.generated_data: Dict[str, pd.DataFrame] = {}
        self._bq_client = None

    def _load_config(self, config_path: Optional[str]) -> Dict[str, Any]:
        if config_path is None:
            config_path = Path(__file__).parent / "saas_sources_config.yaml"
        config_path = Path(config_path)
        if not config_path.exists():
            logger.warning(f"Config not found: {config_path}. Using defaults.")
            return {}
        with open(config_path) as f:
            config = yaml.safe_load(f) or {}
        logger.info(f"Loaded config from {config_path}")
        return config

    @property
    def bq_client(self):
        if self._bq_client is None and not self.dry_run:
            from google.cloud import bigquery
            self._bq_client = bigquery.Client(project=self.project_id)
            logger.info(f"Connected to BigQuery: {self.project_id}")
        return self._bq_client

    def _ensure_dataset(self, dataset_name: str) -> None:
        if self.dry_run:
            return
        from google.cloud import bigquery
        dataset_ref = f"{self.project_id}.{dataset_name}"
        dataset = bigquery.Dataset(dataset_ref)
        dataset.location = self.config.get("gcp", {}).get("location", "us-central1")
        self.bq_client.create_dataset(dataset, exists_ok=True)
        logger.info(f"Dataset {dataset_ref} ready")

    def _save_csv(self, df: pd.DataFrame, dataset: str, table: str) -> None:
        out_dir = self.output_dir / dataset
        out_dir.mkdir(parents=True, exist_ok=True)
        path = out_dir / f"{table}.csv"
        df.to_csv(path, index=False)
        logger.info(f"  Saved {len(df):,} rows -> {path}")

    def _load_to_bigquery(self, df: pd.DataFrame, dataset: str, table: str,
                          schema: list, table_options: dict) -> None:
        from google.cloud import bigquery
        table_ref = f"{self.project_id}.{dataset}.{table}"
        job_config = bigquery.LoadJobConfig(
            schema=[
                bigquery.SchemaField(
                    name=f["name"], field_type=f["type"],
                    mode=f.get("mode", "NULLABLE"),
                    description=f.get("description", ""),
                )
                for f in schema
            ],
            write_disposition=bigquery.WriteDisposition.WRITE_TRUNCATE,
        )
        job = self.bq_client.load_table_from_dataframe(df, table_ref, job_config=job_config)
        job.result()
        table_obj = self.bq_client.get_table(table_ref)
        logger.info(f"  Loaded {table_obj.num_rows:,} rows -> {table_ref}")
        table_obj.description = table_options.get("description", "")
        table_obj.labels = table_options.get("labels", {})
        self.bq_client.update_table(table_obj, ["description", "labels"])

    def _output(self, gen, df: pd.DataFrame) -> None:
        key = f"{gen.dataset_name()}.{gen.table_name()}"
        self.generated_data[key] = df
        if self.dry_run:
            self._save_csv(df, gen.dataset_name(), gen.table_name())
        else:
            self._ensure_dataset(gen.dataset_name())
            self._load_to_bigquery(
                df, gen.dataset_name(), gen.table_name(),
                gen.get_schema(), gen.get_table_options(),
            )

    def run(self) -> Dict[str, int]:
        start = datetime.now()
        logger.info("=" * 60)
        logger.info("SaaS Source Data Generator")
        logger.info("=" * 60)
        logger.info(f"Mode: {'DRY RUN (CSV)' if self.dry_run else 'BigQuery'}")
        logger.info(f"Project: {self.project_id}")
        logger.info(f"Seed: {self.seed}")
        logger.info("-" * 60)

        # Step 1: Identity pool
        logger.info("Creating SharedIdentityPool...")
        pool = SharedIdentityPool(
            seed=self.seed,
            num_companies=self.num_companies,
            num_people=self.num_people,
            num_agents=self.num_agents,
        )
        logger.info(f"  {len(pool.companies)} companies, {len(pool.people)} people, {len(pool.agents)} agents")

        # Step 2: Salesforce
        logger.info("Generating Salesforce tables...")
        gen = SfdcAccountGenerator(pool, seed=self.seed)
        self._output(gen, gen.generate_all())

        gen = SfdcContactGenerator(pool, seed=self.seed)
        self._output(gen, gen.generate_all())

        gen = SfdcOpportunityGenerator(pool, seed=self.seed, num_rows=self.row_counts["sfdc_opportunities"])
        self._output(gen, gen.generate_all())

        gen = SfdcActivityGenerator(pool, seed=self.seed, num_rows=self.row_counts["sfdc_activities"])
        self._output(gen, gen.generate_all())

        # Step 3: Stripe (needs customer IDs for downstream)
        logger.info("Generating Stripe tables...")
        stripe_cust_gen = StripeCustomerGenerator(
            pool, seed=self.seed,
            num_individual=self.row_counts["stripe_individual_customers"],
        )
        stripe_cust_df = stripe_cust_gen.generate_all()
        self._output(stripe_cust_gen, stripe_cust_df)
        all_stripe_customer_ids = stripe_cust_gen.all_customer_ids

        stripe_sub_gen = StripeSubscriptionGenerator(
            pool, seed=self.seed,
            customer_ids=all_stripe_customer_ids,
            num_rows=self.row_counts["stripe_subscriptions"],
        )
        stripe_sub_df = stripe_sub_gen.generate_all()
        self._output(stripe_sub_gen, stripe_sub_df)

        stripe_inv_gen = StripeInvoiceGenerator(
            pool, seed=self.seed,
            customer_ids=all_stripe_customer_ids,
            subscription_ids=stripe_sub_gen.all_subscription_ids,
            subscription_customer_map=stripe_sub_gen.subscription_customer_map,
            num_rows=self.row_counts["stripe_invoices"],
        )
        stripe_inv_df = stripe_inv_gen.generate_all()
        self._output(stripe_inv_gen, stripe_inv_df)

        stripe_chg_gen = StripeChargeGenerator(
            pool, seed=self.seed,
            customer_ids=all_stripe_customer_ids,
            invoice_ids=stripe_inv_gen.all_invoice_ids,
            invoice_customer_map=stripe_inv_gen.invoice_customer_map,
            num_rows=self.row_counts["stripe_charges"],
        )
        self._output(stripe_chg_gen, stripe_chg_gen.generate_all())

        # Step 4: Segment (user.id = stripe customer_id — THE critical link)
        logger.info("Generating Segment tables...")
        seg_user_gen = SegmentUserGenerator(
            pool, seed=self.seed,
            stripe_customer_ids=all_stripe_customer_ids,
        )
        seg_user_df = seg_user_gen.generate_all()
        self._output(seg_user_gen, seg_user_df)
        all_segment_user_ids = seg_user_gen.all_user_ids

        seg_id_gen = SegmentIdentifyGenerator(
            pool, seed=self.seed,
            user_ids=all_segment_user_ids,
            num_rows=self.row_counts["segment_identifies"],
        )
        self._output(seg_id_gen, seg_id_gen.generate_all())

        seg_track_gen = SegmentTrackGenerator(
            pool, seed=self.seed,
            user_ids=all_segment_user_ids,
            num_rows=self.row_counts["segment_tracks"],
        )
        self._output(seg_track_gen, seg_track_gen.generate_all())

        seg_page_gen = SegmentPageGenerator(
            pool, seed=self.seed,
            user_ids=all_segment_user_ids,
            num_rows=self.row_counts["segment_pages"],
        )
        self._output(seg_page_gen, seg_page_gen.generate_all())

        # Step 5: Zendesk
        logger.info("Generating Zendesk tables...")
        zd_user_gen = ZendeskUserGenerator(pool, seed=self.seed)
        zd_user_df = zd_user_gen.generate_all()
        self._output(zd_user_gen, zd_user_df)

        zd_ticket_gen = ZendeskTicketGenerator(
            pool, seed=self.seed,
            end_user_ids=zd_user_gen.end_user_ids,
            agent_ids=zd_user_gen.agent_ids,
            num_rows=self.row_counts["zendesk_tickets"],
        )
        zd_ticket_df = zd_ticket_gen.generate_all()
        self._output(zd_ticket_gen, zd_ticket_df)

        zd_sat_gen = ZendeskSatisfactionGenerator(
            pool, seed=self.seed,
            solved_ticket_ids=zd_ticket_gen.solved_ticket_ids,
            ticket_meta=zd_ticket_gen.ticket_meta,
            num_rows=self.row_counts["zendesk_satisfaction"],
        )
        self._output(zd_sat_gen, zd_sat_gen.generate_all())

        # Summary
        elapsed = (datetime.now() - start).total_seconds()
        total = sum(len(df) for df in self.generated_data.values())
        logger.info("-" * 60)
        logger.info("Generation Complete!")
        logger.info(f"Total: {total:,} rows across {len(self.generated_data)} tables")
        logger.info(f"Time: {elapsed:.1f}s")
        logger.info("=" * 60)
        if self.dry_run:
            logger.info(f"CSV output: {self.output_dir.absolute()}")

        return {k: len(v) for k, v in self.generated_data.items()}

    def verify(self) -> bool:
        logger.info("Verifying generated data...")
        issues = []

        # Check all 15 tables exist
        expected_tables = [
            "salesforce.accounts", "salesforce.contacts",
            "salesforce.opportunities", "salesforce.activities",
            "stripe.customers", "stripe.subscriptions",
            "stripe.invoices", "stripe.charges",
            "segment.users", "segment.identifies",
            "segment.tracks", "segment.pages",
            "zendesk.users", "zendesk.tickets",
            "zendesk.satisfaction_ratings",
        ]
        for t in expected_tables:
            if t not in self.generated_data:
                issues.append(f"Missing table: {t}")

        # FK: sfdc contacts -> accounts
        if "salesforce.contacts" in self.generated_data and "salesforce.accounts" in self.generated_data:
            contact_accts = set(self.generated_data["salesforce.contacts"]["account_id"])
            acct_ids = set(self.generated_data["salesforce.accounts"]["id"])
            orphans = contact_accts - acct_ids
            if orphans:
                issues.append(f"sfdc.contacts: {len(orphans)} orphan account_ids")

        # FK: stripe subscriptions -> customers
        if "stripe.subscriptions" in self.generated_data and "stripe.customers" in self.generated_data:
            sub_custs = set(self.generated_data["stripe.subscriptions"]["customer_id"])
            cust_ids = set(self.generated_data["stripe.customers"]["id"])
            orphans = sub_custs - cust_ids
            if orphans:
                issues.append(f"stripe.subscriptions: {len(orphans)} orphan customer_ids")

        # CRITICAL: segment.users.id == stripe.customers.id
        if "segment.users" in self.generated_data and "stripe.customers" in self.generated_data:
            seg_ids = set(self.generated_data["segment.users"]["id"])
            stripe_ids = set(self.generated_data["stripe.customers"]["id"])
            if seg_ids != stripe_ids:
                only_seg = seg_ids - stripe_ids
                only_stripe = stripe_ids - seg_ids
                issues.append(
                    f"segment.users.id != stripe.customers.id: "
                    f"{len(only_seg)} only in segment, {len(only_stripe)} only in stripe"
                )
            else:
                logger.info("  PASS: segment.users.id == stripe.customers.id")

        # Check Stripe amounts are integers (cents)
        if "stripe.invoices" in self.generated_data:
            inv = self.generated_data["stripe.invoices"]
            for col in ["amount_due", "amount_paid", "amount_remaining"]:
                if col in inv.columns:
                    non_int = inv[col].dropna().apply(lambda x: not isinstance(x, (int,))).sum()
                    if non_int > 0:
                        issues.append(f"stripe.invoices.{col}: {non_int} non-integer values")

        # Check Stripe plan_id contains 'monthly' or 'annual'
        if "stripe.subscriptions" in self.generated_data:
            subs = self.generated_data["stripe.subscriptions"]
            bad_plans = subs[~subs["plan_id"].str.contains("monthly|annual", na=False)]
            if len(bad_plans) > 0:
                issues.append(f"stripe.subscriptions: {len(bad_plans)} plan_ids without monthly/annual")
            else:
                logger.info("  PASS: all plan_ids contain 'monthly' or 'annual'")

        # Check Zendesk satisfaction scores
        if "zendesk.satisfaction_ratings" in self.generated_data:
            sat = self.generated_data["zendesk.satisfaction_ratings"]
            bad_scores = sat[~sat["score"].isin(["good", "bad"])]
            if len(bad_scores) > 0:
                issues.append(f"zendesk.satisfaction_ratings: {len(bad_scores)} invalid scores")
            else:
                logger.info("  PASS: all satisfaction scores are 'good' or 'bad'")

        # Check Segment events match expected patterns
        if "segment.tracks" in self.generated_data:
            tracks = self.generated_data["segment.tracks"]
            valid_events = {
                "task_created", "project_created", "comment_added",
                "api_call_made", "report_generated", "report_viewed",
                "time_tracking_started", "time_tracking_stopped",
                "feature_used", "invite_sent", "file_uploaded",
            }
            actual = set(tracks["event"].unique())
            unexpected = actual - valid_events
            if unexpected:
                issues.append(f"segment.tracks: unexpected events: {unexpected}")
            else:
                logger.info("  PASS: all segment events match expected patterns")

        # Check Segment page paths
        if "segment.pages" in self.generated_data:
            pages = self.generated_data["segment.pages"]
            valid_prefixes = ["/dashboard", "/projects", "/tasks", "/reports", "/settings"]
            bad_paths = pages[~pages["path"].apply(
                lambda p: any(p.startswith(prefix) for prefix in valid_prefixes)
            )]
            if len(bad_paths) > 0:
                issues.append(f"segment.pages: {len(bad_paths)} paths don't match expected prefixes")
            else:
                logger.info("  PASS: all page paths match expected prefixes")

        if issues:
            for issue in issues:
                logger.error(f"  FAIL: {issue}")
            return False

        logger.info("All verifications passed!")
        return True


def main():
    parser = argparse.ArgumentParser(
        description="Generate SaaS source demo data for 15 BigQuery tables",
    )
    parser.add_argument("--dry-run", action="store_true",
                        help="Generate CSV files instead of loading to BigQuery")
    parser.add_argument("--project-id", type=str,
                        help="GCP project ID")
    parser.add_argument("--config", type=str,
                        help="Path to config YAML")
    parser.add_argument("--seed", type=int, default=42,
                        help="Random seed for reproducibility")
    parser.add_argument("--verify", action="store_true",
                        help="Verify data after generation")
    parser.add_argument("--verbose", "-v", action="store_true",
                        help="Enable verbose logging")

    args = parser.parse_args()

    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)

    orchestrator = SaasSourceOrchestrator(
        config_path=args.config,
        project_id=args.project_id,
        dry_run=args.dry_run,
        seed=args.seed,
    )

    try:
        row_counts = orchestrator.run()

        if args.verify:
            if not orchestrator.verify():
                sys.exit(1)

        print("\nGenerated Tables:")
        print("-" * 50)
        for table, count in sorted(row_counts.items()):
            print(f"  {table:<40s} {count:>8,} rows")
        total = sum(row_counts.values())
        print(f"  {'TOTAL':<40s} {total:>8,} rows")

    except Exception as e:
        logger.error(f"Generation failed: {e}")
        raise


if __name__ == "__main__":
    main()
