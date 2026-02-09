"""
Stripe billing data generators.

4 generators: Customers, Subscriptions, Invoices, Charges.
Amounts are in CENTS (integers). Booleans are real bools.
Company billing accounts reuse identity pool stripe_customer_id.
"""

import json
import random
import string
import uuid
from datetime import datetime, timedelta, date
from typing import Dict, Iterator, List, Optional

import pandas as pd
from faker import Faker

from .base import SaasSourceGenerator
from .shared_identity import SharedIdentityPool


class StripeCustomerGenerator(SaasSourceGenerator):
    """
    Generates stripe.customers — 500 company billing accounts + 9,500 individual users.

    The first 500 rows use identity pool company stripe_customer_ids.
    The remaining 9,500 are individual user accounts.
    """

    def __init__(self, identity_pool: SharedIdentityPool, seed: int = 42,
                 config: Optional[Dict] = None, num_individual: int = 9500):
        super().__init__(identity_pool, seed, config)
        self.fake = Faker()
        Faker.seed(seed + 500)
        random.seed(seed + 500)
        self.num_individual = num_individual
        # Store generated IDs for downstream generators
        self.all_customer_ids: List[str] = []

    @staticmethod
    def _random_stripe_id() -> str:
        chars = string.ascii_letters + string.digits
        return "cus_" + "".join(random.choices(chars, k=14))

    def generate(self, batch_size: int = 1000) -> Iterator[pd.DataFrame]:
        records = []
        self.all_customer_ids = []

        # Company billing accounts from identity pool
        for company in self.identity_pool.companies:
            created = datetime(2020, 1, 1) + timedelta(
                days=random.randint(0, 1500),
                hours=random.randint(0, 23),
                minutes=random.randint(0, 59),
            )
            updated = created + timedelta(days=random.randint(1, 500))
            records.append({
                "id": company.stripe_customer_id,
                "email": f"billing@{company.domain}",
                "name": company.canonical_name,
                "description": f"Company billing account for {company.canonical_name}",
                "created": created,
                "updated": updated,
                "delinquent": random.random() < 0.05,
            })
            self.all_customer_ids.append(company.stripe_customer_id)

            if len(records) >= batch_size:
                yield pd.DataFrame(records)
                records = []

        # Individual user accounts
        for i in range(self.num_individual):
            cust_id = self._random_stripe_id()
            self.all_customer_ids.append(cust_id)
            first = self.fake.first_name()
            last = self.fake.last_name()
            created = datetime(2020, 6, 1) + timedelta(
                days=random.randint(0, 1800),
                hours=random.randint(0, 23),
                minutes=random.randint(0, 59),
            )
            updated = created + timedelta(days=random.randint(1, 365))
            records.append({
                "id": cust_id,
                "email": self.fake.email(),
                "name": f"{first} {last}",
                "description": None,
                "created": created,
                "updated": updated,
                "delinquent": random.random() < 0.08,
            })

            if len(records) >= batch_size:
                yield pd.DataFrame(records)
                records = []

        if records:
            yield pd.DataFrame(records)

    @staticmethod
    def get_schema() -> List[Dict]:
        return [
            {"name": "id", "type": "STRING", "mode": "REQUIRED", "description": "Stripe customer ID"},
            {"name": "email", "type": "STRING", "mode": "NULLABLE", "description": "Customer email"},
            {"name": "name", "type": "STRING", "mode": "NULLABLE", "description": "Customer name"},
            {"name": "description", "type": "STRING", "mode": "NULLABLE", "description": "Customer description"},
            {"name": "created", "type": "TIMESTAMP", "mode": "NULLABLE", "description": "Creation timestamp"},
            {"name": "updated", "type": "TIMESTAMP", "mode": "NULLABLE", "description": "Last update timestamp"},
            {"name": "delinquent", "type": "BOOL", "mode": "NULLABLE", "description": "Has unpaid invoices"},
        ]

    @staticmethod
    def get_table_options() -> Dict:
        return {
            "description": "Stripe customer records (billing entities)",
            "labels": {"source_system": "stripe", "entity": "customer"},
        }

    @staticmethod
    def dataset_name() -> str:
        return "stripe"

    @staticmethod
    def table_name() -> str:
        return "customers"


class StripeSubscriptionGenerator(SaasSourceGenerator):
    """
    Generates stripe.subscriptions — plan_id MUST contain 'monthly' or 'annual'.
    """

    PLAN_IDS = [
        "starter_monthly", "starter_annual",
        "professional_monthly", "professional_annual",
        "enterprise_monthly", "enterprise_annual",
    ]
    PLAN_WEIGHTS = [25, 15, 25, 15, 12, 8]
    STATUSES = ["active", "canceled", "past_due", "trialing", "unpaid"]
    STATUS_WEIGHTS = [55, 20, 10, 10, 5]

    def __init__(self, identity_pool: SharedIdentityPool, seed: int = 42,
                 config: Optional[Dict] = None,
                 customer_ids: Optional[List[str]] = None, num_rows: int = 12000):
        super().__init__(identity_pool, seed, config)
        self.fake = Faker()
        Faker.seed(seed + 600)
        random.seed(seed + 600)
        self.customer_ids = customer_ids or []
        self.num_rows = num_rows
        self.all_subscription_ids: List[str] = []
        self.subscription_customer_map: Dict[str, str] = {}

    def generate(self, batch_size: int = 1000) -> Iterator[pd.DataFrame]:
        records = []
        self.all_subscription_ids = []
        self.subscription_customer_map = {}

        for i in range(self.num_rows):
            sub_id = f"sub_{''.join(random.choices(string.ascii_letters + string.digits, k=14))}"
            customer_id = random.choice(self.customer_ids) if self.customer_ids else f"cus_unknown_{i}"
            plan_id = random.choices(self.PLAN_IDS, weights=self.PLAN_WEIGHTS)[0]
            status = random.choices(self.STATUSES, weights=self.STATUS_WEIGHTS)[0]
            quantity = random.randint(1, 50)

            created = datetime(2021, 1, 1) + timedelta(
                days=random.randint(0, 1600),
                hours=random.randint(0, 23),
            )
            period_start = created + timedelta(days=random.randint(0, 365))
            period_days = 30 if "monthly" in plan_id else 365
            period_end = period_start + timedelta(days=period_days)
            updated = period_start + timedelta(days=random.randint(0, 30))

            cancel_at_period_end = status == "canceled" and random.random() < 0.5
            canceled_at = None
            if status == "canceled":
                canceled_at = updated + timedelta(days=random.randint(0, 30))

            self.all_subscription_ids.append(sub_id)
            self.subscription_customer_map[sub_id] = customer_id

            records.append({
                "id": sub_id,
                "customer_id": customer_id,
                "status": status,
                "plan_id": plan_id,
                "quantity": quantity,
                "current_period_start": period_start,
                "current_period_end": period_end,
                "cancel_at_period_end": cancel_at_period_end,
                "canceled_at": canceled_at,
                "created": created,
                "updated": updated,
            })

            if len(records) >= batch_size:
                yield pd.DataFrame(records)
                records = []

        if records:
            yield pd.DataFrame(records)

    @staticmethod
    def get_schema() -> List[Dict]:
        return [
            {"name": "id", "type": "STRING", "mode": "REQUIRED", "description": "Subscription ID"},
            {"name": "customer_id", "type": "STRING", "mode": "NULLABLE", "description": "Stripe customer ID"},
            {"name": "status", "type": "STRING", "mode": "NULLABLE", "description": "Subscription status"},
            {"name": "plan_id", "type": "STRING", "mode": "NULLABLE", "description": "Plan identifier"},
            {"name": "quantity", "type": "INT64", "mode": "NULLABLE", "description": "Number of seats/licenses"},
            {"name": "current_period_start", "type": "TIMESTAMP", "mode": "NULLABLE", "description": "Current billing period start"},
            {"name": "current_period_end", "type": "TIMESTAMP", "mode": "NULLABLE", "description": "Current billing period end"},
            {"name": "cancel_at_period_end", "type": "BOOL", "mode": "NULLABLE", "description": "Will cancel at period end"},
            {"name": "canceled_at", "type": "TIMESTAMP", "mode": "NULLABLE", "description": "Cancellation timestamp"},
            {"name": "created", "type": "TIMESTAMP", "mode": "NULLABLE", "description": "Creation timestamp"},
            {"name": "updated", "type": "TIMESTAMP", "mode": "NULLABLE", "description": "Last update timestamp"},
        ]

    @staticmethod
    def get_table_options() -> Dict:
        return {
            "description": "Stripe subscription records",
            "labels": {"source_system": "stripe", "entity": "subscription"},
        }

    @staticmethod
    def dataset_name() -> str:
        return "stripe"

    @staticmethod
    def table_name() -> str:
        return "subscriptions"


class StripeInvoiceGenerator(SaasSourceGenerator):
    """
    Generates stripe.invoices — amounts in CENTS (integers, not floats).
    dbt does amount_due / 100.0 so these MUST be integers.
    """

    STATUSES = ["draft", "open", "paid", "void", "uncollectible"]
    STATUS_WEIGHTS = [5, 10, 70, 10, 5]

    def __init__(self, identity_pool: SharedIdentityPool, seed: int = 42,
                 config: Optional[Dict] = None,
                 customer_ids: Optional[List[str]] = None,
                 subscription_ids: Optional[List[str]] = None,
                 subscription_customer_map: Optional[Dict[str, str]] = None,
                 num_rows: int = 30000):
        super().__init__(identity_pool, seed, config)
        self.fake = Faker()
        Faker.seed(seed + 700)
        random.seed(seed + 700)
        self.customer_ids = customer_ids or []
        self.subscription_ids = subscription_ids or []
        self.subscription_customer_map = subscription_customer_map or {}
        self.num_rows = num_rows
        self.all_invoice_ids: List[str] = []
        self.invoice_customer_map: Dict[str, str] = {}

    def generate(self, batch_size: int = 1000) -> Iterator[pd.DataFrame]:
        records = []
        self.all_invoice_ids = []
        self.invoice_customer_map = {}

        for i in range(self.num_rows):
            inv_id = f"in_{''.join(random.choices(string.ascii_letters + string.digits, k=14))}"

            # Link to a subscription if possible, else random customer
            if self.subscription_ids and random.random() < 0.8:
                sub_id = random.choice(self.subscription_ids)
                customer_id = self.subscription_customer_map.get(
                    sub_id, random.choice(self.customer_ids) if self.customer_ids else "cus_unknown"
                )
            else:
                sub_id = None
                customer_id = random.choice(self.customer_ids) if self.customer_ids else "cus_unknown"

            status = random.choices(self.STATUSES, weights=self.STATUS_WEIGHTS)[0]

            # Amounts in CENTS (integers)
            amount_due = random.randint(999, 999900)  # $9.99 to $9,999.00
            if status == "paid":
                amount_paid = amount_due
                amount_remaining = 0
            elif status == "void":
                amount_paid = 0
                amount_remaining = 0
            else:
                amount_paid = random.randint(0, amount_due)
                amount_remaining = amount_due - amount_paid

            invoice_date = date(2021, 6, 1) + timedelta(days=random.randint(0, 1600))
            due_date = invoice_date + timedelta(days=30)
            created = datetime.combine(invoice_date, datetime.min.time()) + timedelta(
                hours=random.randint(0, 23), minutes=random.randint(0, 59)
            )
            updated = created + timedelta(days=random.randint(0, 60))
            paid_at = None
            if status == "paid":
                paid_at = created + timedelta(days=random.randint(1, 30))

            self.all_invoice_ids.append(inv_id)
            self.invoice_customer_map[inv_id] = customer_id

            records.append({
                "id": inv_id,
                "customer_id": customer_id,
                "subscription_id": sub_id,
                "amount_due": amount_due,
                "amount_paid": amount_paid,
                "amount_remaining": amount_remaining,
                "status": status,
                "invoice_date": invoice_date,
                "due_date": due_date,
                "paid_at": paid_at,
                "created": created,
                "updated": updated,
            })

            if len(records) >= batch_size:
                yield pd.DataFrame(records)
                records = []

        if records:
            yield pd.DataFrame(records)

    @staticmethod
    def get_schema() -> List[Dict]:
        return [
            {"name": "id", "type": "STRING", "mode": "REQUIRED", "description": "Invoice ID"},
            {"name": "customer_id", "type": "STRING", "mode": "NULLABLE", "description": "Stripe customer ID"},
            {"name": "subscription_id", "type": "STRING", "mode": "NULLABLE", "description": "Related subscription"},
            {"name": "amount_due", "type": "INT64", "mode": "NULLABLE", "description": "Amount due in cents"},
            {"name": "amount_paid", "type": "INT64", "mode": "NULLABLE", "description": "Amount paid in cents"},
            {"name": "amount_remaining", "type": "INT64", "mode": "NULLABLE", "description": "Amount remaining in cents"},
            {"name": "status", "type": "STRING", "mode": "NULLABLE", "description": "Invoice status"},
            {"name": "invoice_date", "type": "DATE", "mode": "NULLABLE", "description": "Invoice date"},
            {"name": "due_date", "type": "DATE", "mode": "NULLABLE", "description": "Payment due date"},
            {"name": "paid_at", "type": "TIMESTAMP", "mode": "NULLABLE", "description": "Payment timestamp"},
            {"name": "created", "type": "TIMESTAMP", "mode": "NULLABLE", "description": "Creation timestamp"},
            {"name": "updated", "type": "TIMESTAMP", "mode": "NULLABLE", "description": "Last update timestamp"},
        ]

    @staticmethod
    def get_table_options() -> Dict:
        return {
            "description": "Stripe invoices sent to customers",
            "labels": {"source_system": "stripe", "entity": "invoice"},
        }

    @staticmethod
    def dataset_name() -> str:
        return "stripe"

    @staticmethod
    def table_name() -> str:
        return "invoices"


class StripeChargeGenerator(SaasSourceGenerator):
    """
    Generates stripe.charges — amount in CENTS (integer).
    paid and refunded are BOOL, not STRING.
    """

    STATUSES = ["succeeded", "failed", "pending", "refunded"]
    STATUS_WEIGHTS = [75, 8, 7, 10]

    def __init__(self, identity_pool: SharedIdentityPool, seed: int = 42,
                 config: Optional[Dict] = None,
                 customer_ids: Optional[List[str]] = None,
                 invoice_ids: Optional[List[str]] = None,
                 invoice_customer_map: Optional[Dict[str, str]] = None,
                 num_rows: int = 25000):
        super().__init__(identity_pool, seed, config)
        self.fake = Faker()
        Faker.seed(seed + 800)
        random.seed(seed + 800)
        self.customer_ids = customer_ids or []
        self.invoice_ids = invoice_ids or []
        self.invoice_customer_map = invoice_customer_map or {}
        self.num_rows = num_rows

    def generate(self, batch_size: int = 1000) -> Iterator[pd.DataFrame]:
        records = []

        for i in range(self.num_rows):
            ch_id = f"ch_{''.join(random.choices(string.ascii_letters + string.digits, k=14))}"

            # Link to invoice if available
            if self.invoice_ids and random.random() < 0.85:
                invoice_id = random.choice(self.invoice_ids)
                customer_id = self.invoice_customer_map.get(
                    invoice_id, random.choice(self.customer_ids) if self.customer_ids else "cus_unknown"
                )
            else:
                invoice_id = None
                customer_id = random.choice(self.customer_ids) if self.customer_ids else "cus_unknown"

            status = random.choices(self.STATUSES, weights=self.STATUS_WEIGHTS)[0]
            amount = random.randint(499, 999900)  # cents
            paid = status == "succeeded"
            refunded = status == "refunded"

            created = datetime(2021, 6, 1) + timedelta(
                days=random.randint(0, 1600),
                hours=random.randint(0, 23),
                minutes=random.randint(0, 59),
            )

            records.append({
                "id": ch_id,
                "customer_id": customer_id,
                "invoice_id": invoice_id,
                "amount": amount,
                "currency": "usd",
                "status": status,
                "paid": paid,
                "refunded": refunded,
                "created": created,
            })

            if len(records) >= batch_size:
                yield pd.DataFrame(records)
                records = []

        if records:
            yield pd.DataFrame(records)

    @staticmethod
    def get_schema() -> List[Dict]:
        return [
            {"name": "id", "type": "STRING", "mode": "REQUIRED", "description": "Charge ID"},
            {"name": "customer_id", "type": "STRING", "mode": "NULLABLE", "description": "Stripe customer ID"},
            {"name": "invoice_id", "type": "STRING", "mode": "NULLABLE", "description": "Related invoice"},
            {"name": "amount", "type": "INT64", "mode": "NULLABLE", "description": "Charge amount in cents"},
            {"name": "currency", "type": "STRING", "mode": "NULLABLE", "description": "Currency code"},
            {"name": "status", "type": "STRING", "mode": "NULLABLE", "description": "Charge status"},
            {"name": "paid", "type": "BOOL", "mode": "NULLABLE", "description": "Whether charge succeeded"},
            {"name": "refunded", "type": "BOOL", "mode": "NULLABLE", "description": "Whether charge was refunded"},
            {"name": "created", "type": "TIMESTAMP", "mode": "NULLABLE", "description": "Creation timestamp"},
        ]

    @staticmethod
    def get_table_options() -> Dict:
        return {
            "description": "Stripe payment charges",
            "labels": {"source_system": "stripe", "entity": "charge"},
        }

    @staticmethod
    def dataset_name() -> str:
        return "stripe"

    @staticmethod
    def table_name() -> str:
        return "charges"
