"""
Order Data Generators

Generates order transactions, order items, and payment data.
These tables are interconnected with foreign key relationships.
"""

import random
import uuid
from datetime import datetime, timedelta
from typing import Dict, Iterator, List, Optional

import pandas as pd
from faker import Faker


class OrderGenerator:
    """Generates order data for the demo_raw.orders table."""

    def __init__(
        self,
        seed: int = 42,
        config: Optional[Dict] = None,
        customer_ids: Optional[List[str]] = None,
    ):
        """
        Initialize the order generator.

        Args:
            seed: Random seed for reproducibility
            config: Configuration dictionary from bigquery_config.yaml
            customer_ids: List of customer IDs to reference
        """
        self.fake = Faker()
        Faker.seed(seed)
        random.seed(seed)

        self.customer_ids = customer_ids or []
        self.config = config or {}
        constants = self.config.get("constants", {})

        # Order statuses with weights
        self.statuses = constants.get(
            "order_statuses",
            [
                {"name": "pending", "weight": 5},
                {"name": "processing", "weight": 10},
                {"name": "shipped", "weight": 15},
                {"name": "delivered", "weight": 60},
                {"name": "cancelled", "weight": 7},
                {"name": "refunded", "weight": 3},
            ],
        )

        self.payment_methods = constants.get(
            "payment_methods",
            ["credit_card", "debit_card", "paypal", "wire_transfer"],
        )

        self.shipping_methods = constants.get(
            "shipping_methods",
            ["standard", "express", "overnight", "pickup"],
        )

        # Sales channels with weights
        self.channels = constants.get(
            "sales_channels",
            [
                {"name": "web", "weight": 40},
                {"name": "mobile_app", "weight": 30},
                {"name": "phone", "weight": 5},
                {"name": "in_store", "weight": 15},
                {"name": "partner", "weight": 10},
            ],
        )

        # Date range configuration
        date_ranges = self.config.get("date_ranges", {})
        order_range = date_ranges.get(
            "orders", {"start": "2022-01-01", "end": "2024-12-31"}
        )
        self.order_start = datetime.strptime(order_range["start"], "%Y-%m-%d")
        self.order_end = datetime.strptime(order_range["end"], "%Y-%m-%d")

        # Data quality settings
        data_quality = self.config.get("data_quality", {})
        null_pcts = data_quality.get("null_percentages", {})
        self.null_promo_pct = null_pcts.get("order_promo_code", 0.80)

        # Store generated order IDs for reference by other tables
        self.generated_orders: List[Dict] = []

    def _select_status(self) -> str:
        """Select an order status based on weights."""
        status_names = [s["name"] for s in self.statuses]
        weights = [s["weight"] for s in self.statuses]
        return random.choices(status_names, weights=weights)[0]

    def _select_channel(self) -> str:
        """Select a sales channel based on weights."""
        channel_names = [c["name"] for c in self.channels]
        weights = [c["weight"] for c in self.channels]
        return random.choices(channel_names, weights=weights)[0]

    def _generate_order(self, index: int) -> Dict:
        """Generate a single order record."""
        if not self.customer_ids:
            customer_id = str(uuid.uuid4())
        else:
            customer_id = random.choice(self.customer_ids)

        # Calculate order date
        days_range = (self.order_end - self.order_start).days
        order_date = self.order_start + timedelta(days=random.randint(0, days_range))

        # Calculate order amounts
        total_amount = round(random.uniform(20, 2000), 2)
        discount_amount = (
            round(total_amount * random.uniform(0, 0.30), 2)
            if random.random() > 0.60
            else 0
        )
        tax_amount = round((total_amount - discount_amount) * 0.08, 2)
        shipping_amount = (
            round(random.uniform(0, 20), 2) if random.random() > 0.20 else 0
        )
        net_amount = round(total_amount - discount_amount + tax_amount + shipping_amount, 2)

        # Promo code with configured null percentage
        promo_code = None
        if random.random() > self.null_promo_pct:
            promo_code = self.fake.bothify(text="PROMO-????").upper()

        order_id = f"ORD-{uuid.uuid4().hex[:8].upper()}"

        order = {
            "order_id": order_id,
            "customer_id": customer_id,
            "order_date": order_date.date(),
            "order_timestamp": order_date,
            "total_amount": total_amount,
            "discount_amount": discount_amount,
            "tax_amount": tax_amount,
            "shipping_amount": shipping_amount,
            "net_amount": net_amount,
            "status": self._select_status(),
            "payment_method": random.choice(self.payment_methods),
            "shipping_method": random.choice(self.shipping_methods),
            "billing_country": self.fake.country_code(),
            "shipping_country": self.fake.country_code(),
            "promo_code": promo_code,
            "channel": self._select_channel(),
            "created_at": order_date,
            "updated_at": order_date + timedelta(hours=random.randint(0, 72)),
        }

        self.generated_orders.append(order)
        return order

    def generate(self, count: int = 100000, batch_size: int = 10000) -> Iterator[pd.DataFrame]:
        """
        Generate order data in batches.

        Args:
            count: Total number of orders to generate
            batch_size: Number of records per batch

        Yields:
            DataFrame batches of order records
        """
        orders = []
        for i in range(count):
            orders.append(self._generate_order(i))

            if len(orders) >= batch_size:
                yield pd.DataFrame(orders)
                orders = []

        if orders:
            yield pd.DataFrame(orders)

    def generate_all(self, count: int = 100000) -> pd.DataFrame:
        """
        Generate all order data at once.

        Args:
            count: Number of orders to generate

        Returns:
            DataFrame with all order records
        """
        return pd.concat(list(self.generate(count)), ignore_index=True)

    @staticmethod
    def get_schema() -> List[Dict]:
        """Return BigQuery schema definition for orders table."""
        return [
            {"name": "order_id", "type": "STRING", "mode": "REQUIRED",
             "description": "Unique order identifier"},
            {"name": "customer_id", "type": "STRING", "mode": "REQUIRED",
             "description": "Foreign key to customers table"},
            {"name": "order_date", "type": "DATE", "mode": "REQUIRED",
             "description": "Date order was placed"},
            {"name": "order_timestamp", "type": "TIMESTAMP", "mode": "NULLABLE",
             "description": "Exact timestamp of order"},
            {"name": "total_amount", "type": "NUMERIC", "mode": "NULLABLE",
             "description": "Total order value in USD before discounts"},
            {"name": "discount_amount", "type": "NUMERIC", "mode": "NULLABLE",
             "description": "Total discount applied"},
            {"name": "tax_amount", "type": "NUMERIC", "mode": "NULLABLE",
             "description": "Tax amount in USD"},
            {"name": "shipping_amount", "type": "NUMERIC", "mode": "NULLABLE",
             "description": "Shipping cost in USD"},
            {"name": "net_amount", "type": "NUMERIC", "mode": "NULLABLE",
             "description": "Final amount after discounts: total - discount + tax + shipping"},
            {"name": "status", "type": "STRING", "mode": "NULLABLE",
             "description": "Order status: pending, processing, shipped, delivered, cancelled, refunded"},
            {"name": "payment_method", "type": "STRING", "mode": "NULLABLE",
             "description": "Payment method: credit_card, debit_card, paypal, wire_transfer"},
            {"name": "shipping_method", "type": "STRING", "mode": "NULLABLE",
             "description": "Shipping method: standard, express, overnight, pickup"},
            {"name": "billing_country", "type": "STRING", "mode": "NULLABLE",
             "description": "Billing address country"},
            {"name": "shipping_country", "type": "STRING", "mode": "NULLABLE",
             "description": "Shipping address country"},
            {"name": "promo_code", "type": "STRING", "mode": "NULLABLE",
             "description": "Promotional code applied"},
            {"name": "channel", "type": "STRING", "mode": "NULLABLE",
             "description": "Sales channel: web, mobile_app, phone, in_store, partner"},
            {"name": "created_at", "type": "TIMESTAMP", "mode": "NULLABLE",
             "description": "Record creation timestamp"},
            {"name": "updated_at", "type": "TIMESTAMP", "mode": "NULLABLE",
             "description": "Record last update timestamp"},
        ]

    @staticmethod
    def get_table_options() -> Dict:
        """Return BigQuery table options."""
        return {
            "description": "Raw order transactions from e-commerce system.",
            "labels": {"layer": "raw", "domain": "orders"},
            "clustering_fields": ["customer_id", "status"],
            "time_partitioning": {
                "type": "DAY",
                "field": "order_date",
            },
        }


class OrderItemGenerator:
    """Generates order item data for the demo_raw.order_items table."""

    def __init__(
        self,
        seed: int = 42,
        config: Optional[Dict] = None,
        order_ids: Optional[List[str]] = None,
        product_ids: Optional[List[str]] = None,
    ):
        """
        Initialize the order item generator.

        Args:
            seed: Random seed for reproducibility
            config: Configuration dictionary
            order_ids: List of order IDs to reference
            product_ids: List of product IDs to reference
        """
        self.fake = Faker()
        Faker.seed(seed)
        random.seed(seed)

        self.order_ids = order_ids or []
        self.product_ids = product_ids or []
        self.config = config or {}

    def _generate_order_item(self, index: int) -> Dict:
        """Generate a single order item record."""
        order_id = random.choice(self.order_ids) if self.order_ids else f"ORD-{uuid.uuid4().hex[:8].upper()}"
        product_id = random.choice(self.product_ids) if self.product_ids else f"SKU-{self.fake.bothify(text='????-####').upper()}"

        quantity = random.randint(1, 10)
        unit_price = round(random.uniform(10, 500), 2)
        line_total = round(quantity * unit_price, 2)

        # Discount percentage (30% of items have discounts)
        discount_percent = round(random.uniform(0, 25), 1) if random.random() > 0.70 else 0

        return {
            "item_id": f"ITEM-{uuid.uuid4().hex[:10].upper()}",
            "order_id": order_id,
            "product_id": product_id,
            "quantity": quantity,
            "unit_price": unit_price,
            "line_total": line_total,
            "discount_percent": discount_percent,
            "created_at": datetime.now() - timedelta(days=random.randint(0, 730)),
        }

    def generate(self, count: int = 300000, batch_size: int = 10000) -> Iterator[pd.DataFrame]:
        """
        Generate order item data in batches.

        Args:
            count: Total number of order items to generate
            batch_size: Number of records per batch

        Yields:
            DataFrame batches of order item records
        """
        items = []
        for i in range(count):
            items.append(self._generate_order_item(i))

            if len(items) >= batch_size:
                yield pd.DataFrame(items)
                items = []

        if items:
            yield pd.DataFrame(items)

    def generate_all(self, count: int = 300000) -> pd.DataFrame:
        """Generate all order item data at once."""
        return pd.concat(list(self.generate(count)), ignore_index=True)

    @staticmethod
    def get_schema() -> List[Dict]:
        """Return BigQuery schema definition for order_items table."""
        return [
            {"name": "item_id", "type": "STRING", "mode": "REQUIRED",
             "description": "Unique line item identifier"},
            {"name": "order_id", "type": "STRING", "mode": "REQUIRED",
             "description": "Foreign key to orders table"},
            {"name": "product_id", "type": "STRING", "mode": "REQUIRED",
             "description": "Foreign key to products table"},
            {"name": "quantity", "type": "INT64", "mode": "NULLABLE",
             "description": "Quantity ordered"},
            {"name": "unit_price", "type": "NUMERIC", "mode": "NULLABLE",
             "description": "Price per unit at time of order"},
            {"name": "line_total", "type": "NUMERIC", "mode": "NULLABLE",
             "description": "quantity * unit_price"},
            {"name": "discount_percent", "type": "NUMERIC", "mode": "NULLABLE",
             "description": "Line item discount percentage"},
            {"name": "created_at", "type": "TIMESTAMP", "mode": "NULLABLE",
             "description": "Record creation timestamp"},
        ]

    @staticmethod
    def get_table_options() -> Dict:
        """Return BigQuery table options."""
        return {
            "description": "Order line items linking orders to products.",
            "labels": {"layer": "raw", "domain": "orders"},
            "clustering_fields": ["order_id", "product_id"],
            "time_partitioning": {
                "type": "DAY",
                "field": "created_at",
            },
        }


class PaymentGenerator:
    """Generates payment data for the demo_raw.payments table."""

    def __init__(
        self,
        seed: int = 42,
        config: Optional[Dict] = None,
        order_customer_map: Optional[Dict[str, str]] = None,
    ):
        """
        Initialize the payment generator.

        Args:
            seed: Random seed for reproducibility
            config: Configuration dictionary
            order_customer_map: Mapping of order_id to customer_id
        """
        self.fake = Faker()
        Faker.seed(seed)
        random.seed(seed)

        self.order_customer_map = order_customer_map or {}
        self.config = config or {}
        constants = self.config.get("constants", {})

        self.payment_methods = constants.get(
            "payment_methods",
            ["credit_card", "debit_card", "paypal", "wire_transfer", "ach"],
        )

        self.processors = ["stripe", "paypal", "square", "adyen"]
        self.card_brands = ["visa", "mastercard", "amex", "discover"]

        self.statuses = [
            {"name": "pending", "weight": 3},
            {"name": "authorized", "weight": 5},
            {"name": "captured", "weight": 80},
            {"name": "failed", "weight": 5},
            {"name": "refunded", "weight": 5},
            {"name": "chargeback", "weight": 2},
        ]

        self.failure_reasons = [
            "insufficient_funds",
            "card_declined",
            "expired_card",
            "invalid_cvv",
            "fraud_suspected",
        ]

        # Data quality settings
        data_quality = self.config.get("data_quality", {})
        null_pcts = data_quality.get("null_percentages", {})
        self.null_card_pct = null_pcts.get("payment_card_info", 0.30)

        # Date range
        date_ranges = self.config.get("date_ranges", {})
        order_range = date_ranges.get("orders", {"start": "2022-01-01", "end": "2024-12-31"})
        self.payment_start = datetime.strptime(order_range["start"], "%Y-%m-%d")
        self.payment_end = datetime.strptime(order_range["end"], "%Y-%m-%d")

    def _select_status(self) -> str:
        """Select a payment status based on weights."""
        status_names = [s["name"] for s in self.statuses]
        weights = [s["weight"] for s in self.statuses]
        return random.choices(status_names, weights=weights)[0]

    def _generate_payment(self, index: int) -> Dict:
        """Generate a single payment record."""
        # Get order and customer info
        if self.order_customer_map:
            order_id = random.choice(list(self.order_customer_map.keys()))
            customer_id = self.order_customer_map[order_id]
        else:
            order_id = f"ORD-{uuid.uuid4().hex[:8].upper()}"
            customer_id = str(uuid.uuid4())

        status = self._select_status()

        # Payment date
        days_range = (self.payment_end - self.payment_start).days
        payment_date = self.payment_start + timedelta(days=random.randint(0, days_range))

        # Card info (null for non-card payments)
        payment_method = random.choice(self.payment_methods)
        is_card = payment_method in ["credit_card", "debit_card"]
        card_last_four = None
        card_brand = None
        if is_card and random.random() > self.null_card_pct:
            card_last_four = self.fake.credit_card_number()[-4:]
            card_brand = random.choice(self.card_brands)

        # Failure reason only for failed payments
        failure_reason = random.choice(self.failure_reasons) if status == "failed" else None

        return {
            "payment_id": f"PAY-{uuid.uuid4().hex[:12].upper()}",
            "order_id": order_id,
            "customer_id": customer_id,
            "amount": round(random.uniform(20, 2000), 2),
            "currency": "USD",
            "payment_method": payment_method,
            "status": status,
            "payment_date": payment_date.date(),
            "payment_timestamp": payment_date,
            "processor": random.choice(self.processors),
            "processor_transaction_id": f"txn_{uuid.uuid4().hex[:16]}",
            "card_last_four": card_last_four,
            "card_brand": card_brand,
            "failure_reason": failure_reason,
            "created_at": payment_date,
        }

    def generate(self, count: int = 120000, batch_size: int = 10000) -> Iterator[pd.DataFrame]:
        """Generate payment data in batches."""
        payments = []
        for i in range(count):
            payments.append(self._generate_payment(i))

            if len(payments) >= batch_size:
                yield pd.DataFrame(payments)
                payments = []

        if payments:
            yield pd.DataFrame(payments)

    def generate_all(self, count: int = 120000) -> pd.DataFrame:
        """Generate all payment data at once."""
        return pd.concat(list(self.generate(count)), ignore_index=True)

    @staticmethod
    def get_schema() -> List[Dict]:
        """Return BigQuery schema definition for payments table."""
        return [
            {"name": "payment_id", "type": "STRING", "mode": "REQUIRED",
             "description": "Unique payment identifier"},
            {"name": "order_id", "type": "STRING", "mode": "REQUIRED",
             "description": "Foreign key to orders table"},
            {"name": "customer_id", "type": "STRING", "mode": "NULLABLE",
             "description": "Foreign key to customers table"},
            {"name": "amount", "type": "NUMERIC", "mode": "NULLABLE",
             "description": "Payment amount in USD"},
            {"name": "currency", "type": "STRING", "mode": "NULLABLE",
             "description": "Payment currency code"},
            {"name": "payment_method", "type": "STRING", "mode": "NULLABLE",
             "description": "Payment method: credit_card, debit_card, paypal, wire_transfer, ach"},
            {"name": "status", "type": "STRING", "mode": "NULLABLE",
             "description": "Payment status: pending, authorized, captured, failed, refunded, chargeback"},
            {"name": "payment_date", "type": "DATE", "mode": "NULLABLE",
             "description": "Date payment was processed"},
            {"name": "payment_timestamp", "type": "TIMESTAMP", "mode": "NULLABLE",
             "description": "Exact timestamp of payment"},
            {"name": "processor", "type": "STRING", "mode": "NULLABLE",
             "description": "Payment processor: stripe, paypal, square, adyen"},
            {"name": "processor_transaction_id", "type": "STRING", "mode": "NULLABLE",
             "description": "External transaction ID from processor"},
            {"name": "card_last_four", "type": "STRING", "mode": "NULLABLE",
             "description": "Last 4 digits of card if applicable"},
            {"name": "card_brand", "type": "STRING", "mode": "NULLABLE",
             "description": "Card brand: visa, mastercard, amex, discover"},
            {"name": "failure_reason", "type": "STRING", "mode": "NULLABLE",
             "description": "Reason for payment failure if applicable"},
            {"name": "created_at", "type": "TIMESTAMP", "mode": "NULLABLE",
             "description": "Record creation timestamp"},
        ]

    @staticmethod
    def get_table_options() -> Dict:
        """Return BigQuery table options."""
        return {
            "description": "Payment transactions from payment processor.",
            "labels": {"layer": "raw", "domain": "finance"},
            "clustering_fields": ["customer_id", "status"],
            "time_partitioning": {
                "type": "DAY",
                "field": "payment_date",
            },
        }
