#!/usr/bin/env python3
"""
Create BigQuery datasets and empty tables for the SaaS analytics demo.

Creates 4 datasets (salesforce, stripe, segment, zendesk) with 15 tables
in the configured GCP project. Tables have correct schemas matching
_sources.yml column definitions. Idempotent: skips existing resources.

Usage:
    python3 scripts/setup_bigquery_tables.py

Environment:
    GCP_PROJECT_ID  - Target GCP project (default: jsk-dataplex-demo-380508)
"""

import os
import sys
from pathlib import Path

from google.cloud import bigquery
from google.api_core.exceptions import Conflict

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

PROJECT_ID = os.getenv("GCP_PROJECT_ID", "jsk-dataplex-demo-380508")
LOCATION = "us-central1"

# Table schemas: dataset -> table -> list of (column_name, bq_type)
# All types are STRING unless otherwise specified (schema-only, no row data).
TABLES = {
    "salesforce": {
        "accounts": [
            ("id", "STRING"),
            ("name", "STRING"),
            ("industry", "STRING"),
            ("annual_revenue", "STRING"),
            ("employee_count", "STRING"),
            ("created_date", "STRING"),
            ("updated_at", "STRING"),
        ],
        "contacts": [
            ("id", "STRING"),
            ("account_id", "STRING"),
            ("email", "STRING"),
            ("first_name", "STRING"),
            ("last_name", "STRING"),
            ("title", "STRING"),
            ("created_date", "STRING"),
            ("updated_at", "STRING"),
        ],
        "opportunities": [
            ("id", "STRING"),
            ("account_id", "STRING"),
            ("name", "STRING"),
            ("stage", "STRING"),
            ("amount", "STRING"),
            ("close_date", "STRING"),
            ("is_won", "STRING"),
            ("created_date", "STRING"),
            ("updated_at", "STRING"),
        ],
        "activities": [
            ("id", "STRING"),
            ("account_id", "STRING"),
            ("contact_id", "STRING"),
            ("activity_type", "STRING"),
            ("subject", "STRING"),
            ("activity_date", "STRING"),
            ("created_at", "STRING"),
        ],
    },
    "stripe": {
        "customers": [
            ("id", "STRING"),
            ("email", "STRING"),
            ("name", "STRING"),
            ("description", "STRING"),
            ("created", "STRING"),
            ("updated", "STRING"),
            ("delinquent", "STRING"),
        ],
        "subscriptions": [
            ("id", "STRING"),
            ("customer_id", "STRING"),
            ("status", "STRING"),
            ("plan_id", "STRING"),
            ("quantity", "STRING"),
            ("current_period_start", "STRING"),
            ("current_period_end", "STRING"),
            ("cancel_at_period_end", "STRING"),
            ("canceled_at", "STRING"),
            ("created", "STRING"),
            ("updated", "STRING"),
        ],
        "invoices": [
            ("id", "STRING"),
            ("customer_id", "STRING"),
            ("subscription_id", "STRING"),
            ("amount_due", "STRING"),
            ("amount_paid", "STRING"),
            ("amount_remaining", "STRING"),
            ("status", "STRING"),
            ("invoice_date", "STRING"),
            ("due_date", "STRING"),
            ("paid_at", "STRING"),
            ("created", "STRING"),
            ("updated", "STRING"),
        ],
        "charges": [
            ("id", "STRING"),
            ("customer_id", "STRING"),
            ("invoice_id", "STRING"),
            ("amount", "STRING"),
            ("currency", "STRING"),
            ("status", "STRING"),
            ("paid", "STRING"),
            ("refunded", "STRING"),
            ("created", "STRING"),
        ],
    },
    "segment": {
        "identifies": [
            ("id", "STRING"),
            ("user_id", "STRING"),
            ("anonymous_id", "STRING"),
            ("email", "STRING"),
            ("traits", "STRING"),
            ("timestamp", "STRING"),
            ("received_at", "STRING"),
        ],
        "tracks": [
            ("id", "STRING"),
            ("user_id", "STRING"),
            ("anonymous_id", "STRING"),
            ("event", "STRING"),
            ("properties", "STRING"),
            ("timestamp", "STRING"),
            ("received_at", "STRING"),
        ],
        "pages": [
            ("id", "STRING"),
            ("user_id", "STRING"),
            ("anonymous_id", "STRING"),
            ("path", "STRING"),
            ("title", "STRING"),
            ("referrer", "STRING"),
            ("timestamp", "STRING"),
            ("received_at", "STRING"),
        ],
        "users": [
            ("id", "STRING"),
            ("email", "STRING"),
            ("created_at", "STRING"),
            ("traits", "STRING"),
            ("updated_at", "STRING"),
        ],
    },
    "zendesk": {
        "tickets": [
            ("id", "STRING"),
            ("requester_id", "STRING"),
            ("assignee_id", "STRING"),
            ("subject", "STRING"),
            ("description", "STRING"),
            ("status", "STRING"),
            ("priority", "STRING"),
            ("type", "STRING"),
            ("created_at", "STRING"),
            ("updated_at", "STRING"),
            ("solved_at", "STRING"),
            ("closed_at", "STRING"),
        ],
        "users": [
            ("id", "STRING"),
            ("email", "STRING"),
            ("name", "STRING"),
            ("role", "STRING"),
            ("created_at", "STRING"),
            ("updated_at", "STRING"),
        ],
        "satisfaction_ratings": [
            ("id", "STRING"),
            ("ticket_id", "STRING"),
            ("assignee_id", "STRING"),
            ("requester_id", "STRING"),
            ("score", "STRING"),
            ("comment", "STRING"),
            ("created_at", "STRING"),
        ],
    },
}


def main():
    client = bigquery.Client(project=PROJECT_ID)
    print(f"Project: {PROJECT_ID}, Location: {LOCATION}")

    total_datasets = 0
    total_tables = 0

    for dataset_name, tables in TABLES.items():
        dataset_ref = bigquery.DatasetReference(PROJECT_ID, dataset_name)
        dataset = bigquery.Dataset(dataset_ref)
        dataset.location = LOCATION

        try:
            client.create_dataset(dataset)
            print(f"  Created dataset: {dataset_name}")
        except Conflict:
            print(f"  Dataset exists: {dataset_name}")
        total_datasets += 1

        for table_name, columns in tables.items():
            table_ref = dataset_ref.table(table_name)
            schema = [bigquery.SchemaField(col, typ) for col, typ in columns]
            table = bigquery.Table(table_ref, schema=schema)

            try:
                client.create_table(table)
                print(f"    Created table: {dataset_name}.{table_name} ({len(columns)} columns)")
            except Conflict:
                print(f"    Table exists: {dataset_name}.{table_name}")
            total_tables += 1

    print(f"\nDone: {total_datasets} datasets, {total_tables} tables")


if __name__ == "__main__":
    main()
