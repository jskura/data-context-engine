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
LOCATION = os.getenv("BIGQUERY_LOCATION", "us-central1")

# Table schemas: dataset -> table -> list of (column_name, bq_type)
# All types are STRING unless otherwise specified (schema-only, no row data).
TABLES = {
    "salesforce": {
        "accounts": [
            ("id", "STRING"),
            ("name", "STRING"),
            ("industry", "STRING"),
            ("annual_revenue", "FLOAT64"),
            ("employee_count", "INT64"),
            ("created_date", "DATE"),
            ("updated_at", "TIMESTAMP"),
        ],
        "contacts": [
            ("id", "STRING"),
            ("account_id", "STRING"),
            ("email", "STRING"),
            ("first_name", "STRING"),
            ("last_name", "STRING"),
            ("title", "STRING"),
            ("created_date", "DATE"),
            ("updated_at", "TIMESTAMP"),
        ],
        "opportunities": [
            ("id", "STRING"),
            ("account_id", "STRING"),
            ("name", "STRING"),
            ("stage", "STRING"),
            ("amount", "FLOAT64"),
            ("close_date", "DATE"),
            ("is_won", "BOOL"),
            ("created_date", "DATE"),
            ("updated_at", "TIMESTAMP"),
        ],
        "activities": [
            ("id", "STRING"),
            ("account_id", "STRING"),
            ("contact_id", "STRING"),
            ("activity_type", "STRING"),
            ("subject", "STRING"),
            ("activity_date", "DATE"),
            ("created_at", "TIMESTAMP"),
        ],
    },
    "stripe": {
        "customers": [
            ("id", "STRING"),
            ("email", "STRING"),
            ("name", "STRING"),
            ("description", "STRING"),
            ("created", "TIMESTAMP"),
            ("updated", "TIMESTAMP"),
            ("delinquent", "BOOL"),
        ],
        "subscriptions": [
            ("id", "STRING"),
            ("customer_id", "STRING"),
            ("status", "STRING"),
            ("plan_id", "STRING"),
            ("quantity", "INT64"),
            ("current_period_start", "TIMESTAMP"),
            ("current_period_end", "TIMESTAMP"),
            ("cancel_at_period_end", "BOOL"),
            ("canceled_at", "TIMESTAMP"),
            ("created", "TIMESTAMP"),
            ("updated", "TIMESTAMP"),
        ],
        "invoices": [
            ("id", "STRING"),
            ("customer_id", "STRING"),
            ("subscription_id", "STRING"),
            ("amount_due", "INT64"),
            ("amount_paid", "INT64"),
            ("amount_remaining", "INT64"),
            ("status", "STRING"),
            ("invoice_date", "DATE"),
            ("due_date", "DATE"),
            ("paid_at", "TIMESTAMP"),
            ("created", "TIMESTAMP"),
            ("updated", "TIMESTAMP"),
        ],
        "charges": [
            ("id", "STRING"),
            ("customer_id", "STRING"),
            ("invoice_id", "STRING"),
            ("amount", "INT64"),
            ("currency", "STRING"),
            ("status", "STRING"),
            ("paid", "BOOL"),
            ("refunded", "BOOL"),
            ("created", "TIMESTAMP"),
        ],
    },
    "segment": {
        "identifies": [
            ("id", "STRING"),
            ("user_id", "STRING"),
            ("anonymous_id", "STRING"),
            ("email", "STRING"),
            ("traits", "STRING"),
            ("timestamp", "TIMESTAMP"),
            ("received_at", "TIMESTAMP"),
        ],
        "tracks": [
            ("id", "STRING"),
            ("user_id", "STRING"),
            ("anonymous_id", "STRING"),
            ("event", "STRING"),
            ("properties", "STRING"),
            ("timestamp", "TIMESTAMP"),
            ("received_at", "TIMESTAMP"),
        ],
        "pages": [
            ("id", "STRING"),
            ("user_id", "STRING"),
            ("anonymous_id", "STRING"),
            ("path", "STRING"),
            ("title", "STRING"),
            ("referrer", "STRING"),
            ("timestamp", "TIMESTAMP"),
            ("received_at", "TIMESTAMP"),
        ],
        "users": [
            ("id", "STRING"),
            ("email", "STRING"),
            ("created_at", "TIMESTAMP"),
            ("traits", "STRING"),
            ("updated_at", "TIMESTAMP"),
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
            ("created_at", "TIMESTAMP"),
            ("updated_at", "TIMESTAMP"),
            ("solved_at", "TIMESTAMP"),
            ("closed_at", "TIMESTAMP"),
        ],
        "users": [
            ("id", "STRING"),
            ("email", "STRING"),
            ("name", "STRING"),
            ("role", "STRING"),
            ("created_at", "TIMESTAMP"),
            ("updated_at", "TIMESTAMP"),
        ],
        "satisfaction_ratings": [
            ("id", "STRING"),
            ("ticket_id", "STRING"),
            ("assignee_id", "STRING"),
            ("requester_id", "STRING"),
            ("score", "STRING"),
            ("comment", "STRING"),
            ("created_at", "TIMESTAMP"),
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
