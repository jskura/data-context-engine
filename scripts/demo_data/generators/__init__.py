"""
Data Generator Modules for BigQuery Demo Tables

Each module provides a generator function that yields DataFrames
for loading into BigQuery tables.

Generators:
    customers: Customer master data from CRM
    products: Product catalog
    orders: Order transactions
    subscriptions: SaaS subscription data
"""

from .customers import CustomerGenerator
from .products import ProductGenerator
from .orders import OrderGenerator, OrderItemGenerator, PaymentGenerator
from .subscriptions import SubscriptionGenerator

__all__ = [
    "CustomerGenerator",
    "ProductGenerator",
    "OrderGenerator",
    "OrderItemGenerator",
    "PaymentGenerator",
    "SubscriptionGenerator",
]
