# Demo Data Infrastructure - Technical Design Document

**Component**: Demo Data Infrastructure for Knowledge Graph Demonstrations
**Author**: Knowledge Extraction Team
**Date**: 2026-01-10
**Status**: Design Phase
**Version**: 1.0

---

## 1. Overview

### 1.1 Purpose

This document provides a comprehensive technical specification for creating **real demo data in source systems** that the Knowledge Graph extractors will harvest. Unlike mock data used in unit tests, this infrastructure creates actual tables in BigQuery, a complete dbt project, Dataplex glossary terms, and semantic layer definitions that demonstrate the full power of the knowledge graph platform.

### 1.2 Goals

1. **Demonstrate All Use Cases**: Create data that supports every use case outlined in DEMO_USE_CASES.md
2. **Realistic Business Domain**: E-commerce/SaaS company with recognizable patterns
3. **Cross-Layer Coverage**: Physical (BigQuery) -> Logical (dbt) -> Semantic (Looker/Metrics) -> Business (Glossary)
4. **Rich Relationships**: Enable demonstration of lineage, similarity, and business term mapping
5. **Scalable**: Data volumes sufficient for realistic demos without excessive costs

### 1.3 Use Case Coverage

This demo data directly supports the following use cases from DEMO_USE_CASES.md:

| Use Case | Demo Data Requirement |
|----------|----------------------|
| UC1: NL2SQL Context Traversal | Glossary terms -> Semantic measures -> dbt models -> BigQuery tables |
| UC2: Entity Similarity Discovery | Multiple customer-related tables with overlapping columns |
| UC3: Query Path Discovery | Multiple join paths between orders and products |
| UC4: Impact Analysis | Deep lineage from raw -> staging -> marts with many dependents |
| UC5: "Users Like You" Recommendations | Tables with common query patterns (fct_orders + dim_customers) |
| UC6: Duplicate Model Prevention | Similar revenue models across teams |
| UC7: Business Term to SQL Translation | Rich glossary with Churn Rate, CLV, MRR definitions |
| UC8: Layer Overview Dashboard | Complete coverage across all four layers |

### 1.4 Architecture Overview

```
+===========================================================================+
|                        DEMO DATA LAYERS                                    |
+===========================================================================+

BUSINESS LAYER (Dataplex Glossary)
+-----------------------------------------------------------------------+
|  Glossary: "E-Commerce Analytics Glossary"                              |
|  Categories: Finance, Customer, Product, Operations                    |
|  Terms: Revenue, MRR, ARR, CLV, Churn Rate, NPS, Conversion Rate, etc. |
+-----------------------------------------------------------------------+
          |
          | DEFINES / IMPLEMENTS
          v
SEMANTIC LAYER (Semantic Definitions)
+-----------------------------------------------------------------------+
|  semantic_models/                                                       |
|  - customer_metrics.yml (CLV measure, segment dimension)               |
|  - revenue_metrics.yml (MRR, ARR, Revenue measures)                    |
|  - product_metrics.yml (Conversion Rate, Usage measures)               |
+-----------------------------------------------------------------------+
          |
          | MATERIALIZES / REFERENCES
          v
LOGICAL LAYER (dbt Project: demo_analytics)
+-----------------------------------------------------------------------+
|  models/                                                                |
|  - staging/ (stg_customers, stg_orders, stg_products, etc.)            |
|  - intermediate/ (int_customer_orders, int_daily_revenue, etc.)        |
|  - marts/core/ (dim_customers, dim_products, fct_orders)               |
|  - marts/finance/ (fct_revenue, fct_customer_ltv, fct_churn)           |
|  - metrics/ (metric definitions for CLV, MRR, Churn Rate)              |
+-----------------------------------------------------------------------+
          |
          | SOURCES / READS
          v
PHYSICAL LAYER (BigQuery: demo_raw, demo_analytics)
+-----------------------------------------------------------------------+
|  demo_raw: customers, orders, order_items, products, payments,         |
|            subscriptions                                                |
|  demo_analytics: (dbt-materialized tables)                             |
+-----------------------------------------------------------------------+
```

---

## 2. BigQuery Demo Dataset

### 2.1 Project and Dataset Structure

**GCP Project**: `context-engine-demo` (or existing project)

**Datasets**:
- `demo_raw`: Raw source tables simulating data from operational systems
- `demo_analytics`: Transformed tables materialized by dbt

**Location**: `US` (multi-region for broader access)

### 2.2 Demo Raw Schema

#### Table: `demo_raw.customers` (10,000 rows)

Represents customer master data from a CRM or user management system.

```sql
CREATE TABLE `context-engine-demo.demo_raw.customers` (
  customer_id STRING NOT NULL OPTIONS(description="Unique customer identifier (UUID format)"),
  email STRING OPTIONS(description="Customer email address - PII"),
  first_name STRING OPTIONS(description="Customer first name - PII"),
  last_name STRING OPTIONS(description="Customer last name - PII"),
  full_name STRING OPTIONS(description="Combined first and last name - PII"),
  phone STRING OPTIONS(description="Customer phone number - PII"),
  region STRING OPTIONS(description="Geographic region: NA, EMEA, APAC, LATAM"),
  country STRING OPTIONS(description="ISO 3166-1 alpha-2 country code"),
  segment STRING OPTIONS(description="Customer segment: Enterprise, Mid-Market, SMB, Consumer"),
  industry STRING OPTIONS(description="Customer industry vertical"),
  company_name STRING OPTIONS(description="Company name for B2B customers"),
  company_size STRING OPTIONS(description="Company size: 1-10, 11-50, 51-200, 201-1000, 1000+"),
  arr_amount NUMERIC OPTIONS(description="Annual Recurring Revenue in USD"),
  signup_date DATE OPTIONS(description="Date customer first signed up"),
  created_at TIMESTAMP OPTIONS(description="Record creation timestamp"),
  updated_at TIMESTAMP OPTIONS(description="Record last update timestamp"),
  is_active BOOL DEFAULT TRUE OPTIONS(description="Whether customer account is active"),
  lead_source STRING OPTIONS(description="Marketing channel that acquired the customer"),
  referral_code STRING OPTIONS(description="Referral code used at signup")
)
PARTITION BY DATE(created_at)
CLUSTER BY region, segment
OPTIONS(
  description="Raw customer data from CRM system. Contains PII fields.",
  labels=[("layer", "raw"), ("pii", "true"), ("domain", "customer")]
);
```

**Sample Data Generation** (Python with Faker):

```python
from faker import Faker
import pandas as pd
import random
from google.cloud import bigquery
from datetime import datetime, timedelta

fake = Faker()
Faker.seed(42)  # Reproducibility

REGIONS = ['NA', 'EMEA', 'APAC', 'LATAM']
SEGMENTS = ['Enterprise', 'Mid-Market', 'SMB', 'Consumer']
INDUSTRIES = ['Technology', 'Healthcare', 'Finance', 'Retail', 'Manufacturing', 'Education', 'Media']
COMPANY_SIZES = ['1-10', '11-50', '51-200', '201-1000', '1000+']
LEAD_SOURCES = ['Organic', 'Paid Search', 'Social', 'Referral', 'Event', 'Partner', 'Direct']

def generate_customers(n=10000):
    customers = []
    base_date = datetime(2020, 1, 1)

    for i in range(n):
        segment = random.choices(
            SEGMENTS,
            weights=[5, 15, 40, 40]  # Enterprise is rarer
        )[0]

        # ARR correlates with segment
        if segment == 'Enterprise':
            arr = random.uniform(100000, 1000000)
        elif segment == 'Mid-Market':
            arr = random.uniform(25000, 100000)
        elif segment == 'SMB':
            arr = random.uniform(1000, 25000)
        else:
            arr = random.uniform(0, 1000)

        signup_date = base_date + timedelta(days=random.randint(0, 2000))

        customers.append({
            'customer_id': fake.uuid4(),
            'email': fake.email(),
            'first_name': fake.first_name(),
            'last_name': fake.last_name(),
            'full_name': f"{fake.first_name()} {fake.last_name()}",
            'phone': fake.phone_number(),
            'region': random.choice(REGIONS),
            'country': fake.country_code(),
            'segment': segment,
            'industry': random.choice(INDUSTRIES),
            'company_name': fake.company() if segment != 'Consumer' else None,
            'company_size': random.choice(COMPANY_SIZES) if segment != 'Consumer' else None,
            'arr_amount': round(arr, 2),
            'signup_date': signup_date.date(),
            'created_at': signup_date,
            'updated_at': signup_date + timedelta(days=random.randint(0, 365)),
            'is_active': random.random() > 0.15,  # 85% active
            'lead_source': random.choice(LEAD_SOURCES),
            'referral_code': fake.bothify(text='REF-????-####') if random.random() > 0.7 else None
        })

    return pd.DataFrame(customers)
```

#### Table: `demo_raw.orders` (100,000 rows)

E-commerce order transactions.

```sql
CREATE TABLE `context-engine-demo.demo_raw.orders` (
  order_id STRING NOT NULL OPTIONS(description="Unique order identifier"),
  customer_id STRING NOT NULL OPTIONS(description="Foreign key to customers table"),
  order_date DATE NOT NULL OPTIONS(description="Date order was placed"),
  order_timestamp TIMESTAMP OPTIONS(description="Exact timestamp of order"),
  total_amount NUMERIC OPTIONS(description="Total order value in USD before discounts"),
  discount_amount NUMERIC DEFAULT 0 OPTIONS(description="Total discount applied"),
  tax_amount NUMERIC OPTIONS(description="Tax amount in USD"),
  shipping_amount NUMERIC OPTIONS(description="Shipping cost in USD"),
  net_amount NUMERIC OPTIONS(description="Final amount after discounts: total - discount + tax + shipping"),
  status STRING OPTIONS(description="Order status: pending, processing, shipped, delivered, cancelled, refunded"),
  payment_method STRING OPTIONS(description="Payment method: credit_card, debit_card, paypal, wire_transfer"),
  shipping_method STRING OPTIONS(description="Shipping method: standard, express, overnight, pickup"),
  billing_country STRING OPTIONS(description="Billing address country"),
  shipping_country STRING OPTIONS(description="Shipping address country"),
  promo_code STRING OPTIONS(description="Promotional code applied"),
  channel STRING OPTIONS(description="Sales channel: web, mobile_app, phone, in_store, partner"),
  created_at TIMESTAMP OPTIONS(description="Record creation timestamp"),
  updated_at TIMESTAMP OPTIONS(description="Record last update timestamp")
)
PARTITION BY order_date
CLUSTER BY customer_id, status
OPTIONS(
  description="Raw order transactions from e-commerce system.",
  labels=[("layer", "raw"), ("domain", "orders")]
);
```

**Sample Data Generation**:

```python
def generate_orders(customers_df, n=100000):
    orders = []
    customer_ids = customers_df['customer_id'].tolist()

    STATUSES = ['pending', 'processing', 'shipped', 'delivered', 'cancelled', 'refunded']
    STATUS_WEIGHTS = [5, 10, 15, 60, 7, 3]  # Most orders delivered
    PAYMENT_METHODS = ['credit_card', 'debit_card', 'paypal', 'wire_transfer']
    SHIPPING_METHODS = ['standard', 'express', 'overnight', 'pickup']
    CHANNELS = ['web', 'mobile_app', 'phone', 'in_store', 'partner']

    base_date = datetime(2022, 1, 1)

    for i in range(n):
        customer_id = random.choice(customer_ids)
        order_date = base_date + timedelta(days=random.randint(0, 730))  # 2 years

        total = random.uniform(20, 2000)
        discount = total * random.uniform(0, 0.3) if random.random() > 0.6 else 0
        tax = (total - discount) * 0.08
        shipping = random.uniform(0, 20) if random.random() > 0.2 else 0

        orders.append({
            'order_id': f"ORD-{fake.uuid4()[:8].upper()}",
            'customer_id': customer_id,
            'order_date': order_date.date(),
            'order_timestamp': order_date,
            'total_amount': round(total, 2),
            'discount_amount': round(discount, 2),
            'tax_amount': round(tax, 2),
            'shipping_amount': round(shipping, 2),
            'net_amount': round(total - discount + tax + shipping, 2),
            'status': random.choices(STATUSES, weights=STATUS_WEIGHTS)[0],
            'payment_method': random.choice(PAYMENT_METHODS),
            'shipping_method': random.choice(SHIPPING_METHODS),
            'billing_country': fake.country_code(),
            'shipping_country': fake.country_code(),
            'promo_code': fake.bothify(text='PROMO-????') if random.random() > 0.8 else None,
            'channel': random.choices(CHANNELS, weights=[40, 30, 5, 15, 10])[0],
            'created_at': order_date,
            'updated_at': order_date + timedelta(hours=random.randint(0, 72))
        })

    return pd.DataFrame(orders)
```

#### Table: `demo_raw.order_items` (300,000 rows)

Individual line items within orders.

```sql
CREATE TABLE `context-engine-demo.demo_raw.order_items` (
  item_id STRING NOT NULL OPTIONS(description="Unique line item identifier"),
  order_id STRING NOT NULL OPTIONS(description="Foreign key to orders table"),
  product_id STRING NOT NULL OPTIONS(description="Foreign key to products table"),
  quantity INT64 OPTIONS(description="Quantity ordered"),
  unit_price NUMERIC OPTIONS(description="Price per unit at time of order"),
  line_total NUMERIC OPTIONS(description="quantity * unit_price"),
  discount_percent NUMERIC OPTIONS(description="Line item discount percentage"),
  created_at TIMESTAMP OPTIONS(description="Record creation timestamp")
)
PARTITION BY DATE(created_at)
CLUSTER BY order_id, product_id
OPTIONS(
  description="Order line items linking orders to products.",
  labels=[("layer", "raw"), ("domain", "orders")]
);
```

#### Table: `demo_raw.products` (500 rows)

Product catalog.

```sql
CREATE TABLE `context-engine-demo.demo_raw.products` (
  product_id STRING NOT NULL OPTIONS(description="Unique product identifier (SKU)"),
  product_name STRING OPTIONS(description="Product display name"),
  description STRING OPTIONS(description="Product description text"),
  category_id STRING OPTIONS(description="Primary category identifier"),
  category_name STRING OPTIONS(description="Primary category name"),
  subcategory_name STRING OPTIONS(description="Subcategory name"),
  brand STRING OPTIONS(description="Product brand"),
  price NUMERIC OPTIONS(description="Current list price in USD"),
  cost NUMERIC OPTIONS(description="Product cost (COGS) in USD"),
  weight_kg NUMERIC OPTIONS(description="Product weight in kilograms"),
  is_active BOOL DEFAULT TRUE OPTIONS(description="Whether product is currently available"),
  is_digital BOOL DEFAULT FALSE OPTIONS(description="Whether product is digital/downloadable"),
  launch_date DATE OPTIONS(description="Date product was first available"),
  created_at TIMESTAMP OPTIONS(description="Record creation timestamp"),
  updated_at TIMESTAMP OPTIONS(description="Record last update timestamp")
)
OPTIONS(
  description="Product catalog with categories and pricing.",
  labels=[("layer", "raw"), ("domain", "product")]
);
```

**Product Categories for Demo**:

```python
CATEGORIES = {
    'Electronics': ['Laptops', 'Phones', 'Tablets', 'Accessories', 'Audio', 'Smart Home'],
    'Software': ['Productivity', 'Security', 'Design', 'Development', 'Analytics'],
    'Services': ['Consulting', 'Training', 'Support', 'Implementation'],
    'Hardware': ['Servers', 'Networking', 'Storage', 'Peripherals']
}
```

#### Table: `demo_raw.payments` (120,000 rows)

Payment transactions linked to orders.

```sql
CREATE TABLE `context-engine-demo.demo_raw.payments` (
  payment_id STRING NOT NULL OPTIONS(description="Unique payment identifier"),
  order_id STRING NOT NULL OPTIONS(description="Foreign key to orders table"),
  customer_id STRING OPTIONS(description="Foreign key to customers table"),
  amount NUMERIC OPTIONS(description="Payment amount in USD"),
  currency STRING DEFAULT 'USD' OPTIONS(description="Payment currency code"),
  payment_method STRING OPTIONS(description="Payment method: credit_card, debit_card, paypal, wire_transfer, ach"),
  status STRING OPTIONS(description="Payment status: pending, authorized, captured, failed, refunded, chargeback"),
  payment_date DATE OPTIONS(description="Date payment was processed"),
  payment_timestamp TIMESTAMP OPTIONS(description="Exact timestamp of payment"),
  processor STRING OPTIONS(description="Payment processor: stripe, paypal, square, adyen"),
  processor_transaction_id STRING OPTIONS(description="External transaction ID from processor"),
  card_last_four STRING OPTIONS(description="Last 4 digits of card if applicable"),
  card_brand STRING OPTIONS(description="Card brand: visa, mastercard, amex, discover"),
  failure_reason STRING OPTIONS(description="Reason for payment failure if applicable"),
  created_at TIMESTAMP OPTIONS(description="Record creation timestamp")
)
PARTITION BY payment_date
CLUSTER BY customer_id, status
OPTIONS(
  description="Payment transactions from payment processor.",
  labels=[("layer", "raw"), ("domain", "finance")]
);
```

#### Table: `demo_raw.subscriptions` (8,000 rows)

SaaS subscription data for MRR/ARR calculations.

```sql
CREATE TABLE `context-engine-demo.demo_raw.subscriptions` (
  subscription_id STRING NOT NULL OPTIONS(description="Unique subscription identifier"),
  customer_id STRING NOT NULL OPTIONS(description="Foreign key to customers table"),
  plan_id STRING OPTIONS(description="Subscription plan identifier"),
  plan_name STRING OPTIONS(description="Plan name: Starter, Professional, Enterprise, Ultimate"),
  plan_type STRING OPTIONS(description="Billing frequency: monthly, annual"),
  mrr NUMERIC OPTIONS(description="Monthly Recurring Revenue for this subscription"),
  arr NUMERIC OPTIONS(description="Annual Recurring Revenue (MRR * 12)"),
  quantity INT64 DEFAULT 1 OPTIONS(description="Number of seats/units"),
  unit_price NUMERIC OPTIONS(description="Price per unit per billing period"),
  currency STRING DEFAULT 'USD' OPTIONS(description="Subscription currency"),
  status STRING OPTIONS(description="Status: active, cancelled, paused, trial, churned"),
  trial_start_date DATE OPTIONS(description="Trial period start date"),
  trial_end_date DATE OPTIONS(description="Trial period end date"),
  start_date DATE OPTIONS(description="Subscription start date"),
  end_date DATE OPTIONS(description="Subscription end date (for cancelled)"),
  cancelled_date DATE OPTIONS(description="Date subscription was cancelled"),
  cancellation_reason STRING OPTIONS(description="Reason for cancellation"),
  renewal_date DATE OPTIONS(description="Next renewal date"),
  created_at TIMESTAMP OPTIONS(description="Record creation timestamp"),
  updated_at TIMESTAMP OPTIONS(description="Record last update timestamp")
)
PARTITION BY start_date
CLUSTER BY customer_id, status
OPTIONS(
  description="SaaS subscription data for recurring revenue analysis.",
  labels=[("layer", "raw"), ("domain", "finance"), ("domain", "subscription")]
);
```

### 2.3 Data Generation Script

Complete Python script to generate and load all demo data:

```python
#!/usr/bin/env python3
"""
Demo Data Generator for Context Engine Knowledge Graph
Generates realistic e-commerce/SaaS data in BigQuery
"""

import os
import random
from datetime import datetime, timedelta
from typing import Dict, List
import pandas as pd
from faker import Faker
from google.cloud import bigquery
import uuid

# Initialize Faker with seed for reproducibility
fake = Faker()
Faker.seed(42)
random.seed(42)

# Configuration
PROJECT_ID = os.environ.get('GCP_PROJECT', 'context-engine-demo')
DATASET_ID = 'demo_raw'
LOCATION = 'US'

# Constants for data generation
REGIONS = ['NA', 'EMEA', 'APAC', 'LATAM']
SEGMENTS = ['Enterprise', 'Mid-Market', 'SMB', 'Consumer']
INDUSTRIES = ['Technology', 'Healthcare', 'Finance', 'Retail', 'Manufacturing', 'Education', 'Media', 'Real Estate']
COMPANY_SIZES = ['1-10', '11-50', '51-200', '201-1000', '1000+']
LEAD_SOURCES = ['Organic', 'Paid Search', 'Social', 'Referral', 'Event', 'Partner', 'Direct']

CATEGORIES = {
    'Electronics': ['Laptops', 'Phones', 'Tablets', 'Accessories', 'Audio', 'Smart Home'],
    'Software': ['Productivity', 'Security', 'Design', 'Development', 'Analytics'],
    'Services': ['Consulting', 'Training', 'Support', 'Implementation'],
    'Hardware': ['Servers', 'Networking', 'Storage', 'Peripherals']
}

PLANS = [
    {'plan_id': 'starter_monthly', 'plan_name': 'Starter', 'plan_type': 'monthly', 'base_price': 29},
    {'plan_id': 'starter_annual', 'plan_name': 'Starter', 'plan_type': 'annual', 'base_price': 290},
    {'plan_id': 'professional_monthly', 'plan_name': 'Professional', 'plan_type': 'monthly', 'base_price': 99},
    {'plan_id': 'professional_annual', 'plan_name': 'Professional', 'plan_type': 'annual', 'base_price': 990},
    {'plan_id': 'enterprise_monthly', 'plan_name': 'Enterprise', 'plan_type': 'monthly', 'base_price': 499},
    {'plan_id': 'enterprise_annual', 'plan_name': 'Enterprise', 'plan_type': 'annual', 'base_price': 4990},
    {'plan_id': 'ultimate_annual', 'plan_name': 'Ultimate', 'plan_type': 'annual', 'base_price': 9990}
]


class DemoDataGenerator:
    """Generates demo data for the Knowledge Graph platform."""

    def __init__(self, project_id: str, dataset_id: str):
        self.project_id = project_id
        self.dataset_id = dataset_id
        self.client = bigquery.Client(project=project_id)

        # Store generated data for cross-references
        self.customers_df = None
        self.orders_df = None
        self.products_df = None

    def create_dataset(self):
        """Create the demo_raw dataset if it doesn't exist."""
        dataset_ref = f"{self.project_id}.{self.dataset_id}"
        dataset = bigquery.Dataset(dataset_ref)
        dataset.location = LOCATION
        dataset.description = "Demo raw data for Knowledge Graph demonstrations"
        dataset.labels = {"purpose": "demo", "layer": "raw"}

        self.client.create_dataset(dataset, exists_ok=True)
        print(f"Dataset {dataset_ref} ready")

    def generate_customers(self, n: int = 10000) -> pd.DataFrame:
        """Generate customer data."""
        print(f"Generating {n} customers...")
        customers = []
        base_date = datetime(2020, 1, 1)

        for i in range(n):
            segment = random.choices(SEGMENTS, weights=[5, 15, 40, 40])[0]

            if segment == 'Enterprise':
                arr = random.uniform(100000, 1000000)
            elif segment == 'Mid-Market':
                arr = random.uniform(25000, 100000)
            elif segment == 'SMB':
                arr = random.uniform(1000, 25000)
            else:
                arr = random.uniform(0, 1000)

            signup_date = base_date + timedelta(days=random.randint(0, 2000))
            first_name = fake.first_name()
            last_name = fake.last_name()

            customers.append({
                'customer_id': str(uuid.uuid4()),
                'email': fake.email(),
                'first_name': first_name,
                'last_name': last_name,
                'full_name': f"{first_name} {last_name}",
                'phone': fake.phone_number()[:20],
                'region': random.choice(REGIONS),
                'country': fake.country_code(),
                'segment': segment,
                'industry': random.choice(INDUSTRIES),
                'company_name': fake.company()[:100] if segment != 'Consumer' else None,
                'company_size': random.choice(COMPANY_SIZES) if segment != 'Consumer' else None,
                'arr_amount': round(arr, 2),
                'signup_date': signup_date.date(),
                'created_at': signup_date,
                'updated_at': signup_date + timedelta(days=random.randint(0, 365)),
                'is_active': random.random() > 0.15,
                'lead_source': random.choice(LEAD_SOURCES),
                'referral_code': fake.bothify(text='REF-????-####') if random.random() > 0.7 else None
            })

        self.customers_df = pd.DataFrame(customers)
        return self.customers_df

    def generate_products(self, n: int = 500) -> pd.DataFrame:
        """Generate product catalog."""
        print(f"Generating {n} products...")
        products = []

        for i in range(n):
            category = random.choice(list(CATEGORIES.keys()))
            subcategory = random.choice(CATEGORIES[category])
            price = random.uniform(10, 5000)

            products.append({
                'product_id': f"SKU-{fake.bothify(text='????-####').upper()}",
                'product_name': fake.catch_phrase()[:100],
                'description': fake.paragraph(nb_sentences=3)[:500],
                'category_id': f"CAT-{category[:3].upper()}",
                'category_name': category,
                'subcategory_name': subcategory,
                'brand': fake.company()[:50],
                'price': round(price, 2),
                'cost': round(price * random.uniform(0.3, 0.7), 2),
                'weight_kg': round(random.uniform(0.1, 50), 2) if random.random() > 0.3 else None,
                'is_active': random.random() > 0.1,
                'is_digital': category == 'Software' or random.random() > 0.9,
                'launch_date': (datetime.now() - timedelta(days=random.randint(0, 1000))).date(),
                'created_at': datetime.now() - timedelta(days=random.randint(0, 1000)),
                'updated_at': datetime.now() - timedelta(days=random.randint(0, 30))
            })

        self.products_df = pd.DataFrame(products)
        return self.products_df

    def generate_orders(self, n: int = 100000) -> pd.DataFrame:
        """Generate order data."""
        if self.customers_df is None:
            raise ValueError("Generate customers first")

        print(f"Generating {n} orders...")
        orders = []
        customer_ids = self.customers_df['customer_id'].tolist()

        STATUSES = ['pending', 'processing', 'shipped', 'delivered', 'cancelled', 'refunded']
        STATUS_WEIGHTS = [5, 10, 15, 60, 7, 3]
        PAYMENT_METHODS = ['credit_card', 'debit_card', 'paypal', 'wire_transfer']
        SHIPPING_METHODS = ['standard', 'express', 'overnight', 'pickup']
        CHANNELS = ['web', 'mobile_app', 'phone', 'in_store', 'partner']

        base_date = datetime(2022, 1, 1)

        for i in range(n):
            customer_id = random.choice(customer_ids)
            order_date = base_date + timedelta(days=random.randint(0, 730))

            total = random.uniform(20, 2000)
            discount = total * random.uniform(0, 0.3) if random.random() > 0.6 else 0
            tax = (total - discount) * 0.08
            shipping = random.uniform(0, 20) if random.random() > 0.2 else 0

            orders.append({
                'order_id': f"ORD-{uuid.uuid4().hex[:8].upper()}",
                'customer_id': customer_id,
                'order_date': order_date.date(),
                'order_timestamp': order_date,
                'total_amount': round(total, 2),
                'discount_amount': round(discount, 2),
                'tax_amount': round(tax, 2),
                'shipping_amount': round(shipping, 2),
                'net_amount': round(total - discount + tax + shipping, 2),
                'status': random.choices(STATUSES, weights=STATUS_WEIGHTS)[0],
                'payment_method': random.choice(PAYMENT_METHODS),
                'shipping_method': random.choice(SHIPPING_METHODS),
                'billing_country': fake.country_code(),
                'shipping_country': fake.country_code(),
                'promo_code': fake.bothify(text='PROMO-????') if random.random() > 0.8 else None,
                'channel': random.choices(CHANNELS, weights=[40, 30, 5, 15, 10])[0],
                'created_at': order_date,
                'updated_at': order_date + timedelta(hours=random.randint(0, 72))
            })

        self.orders_df = pd.DataFrame(orders)
        return self.orders_df

    def generate_order_items(self, n: int = 300000) -> pd.DataFrame:
        """Generate order line items."""
        if self.orders_df is None or self.products_df is None:
            raise ValueError("Generate orders and products first")

        print(f"Generating {n} order items...")
        items = []
        order_ids = self.orders_df['order_id'].tolist()
        product_ids = self.products_df['product_id'].tolist()

        for i in range(n):
            order_id = random.choice(order_ids)
            product_id = random.choice(product_ids)
            quantity = random.randint(1, 10)
            unit_price = random.uniform(10, 500)

            items.append({
                'item_id': f"ITEM-{uuid.uuid4().hex[:10].upper()}",
                'order_id': order_id,
                'product_id': product_id,
                'quantity': quantity,
                'unit_price': round(unit_price, 2),
                'line_total': round(quantity * unit_price, 2),
                'discount_percent': round(random.uniform(0, 25), 1) if random.random() > 0.7 else 0,
                'created_at': datetime.now() - timedelta(days=random.randint(0, 730))
            })

        return pd.DataFrame(items)

    def generate_payments(self, n: int = 120000) -> pd.DataFrame:
        """Generate payment transactions."""
        if self.orders_df is None or self.customers_df is None:
            raise ValueError("Generate orders and customers first")

        print(f"Generating {n} payments...")
        payments = []

        order_customer_map = dict(zip(
            self.orders_df['order_id'],
            self.orders_df['customer_id']
        ))
        order_ids = list(order_customer_map.keys())

        STATUSES = ['pending', 'authorized', 'captured', 'failed', 'refunded', 'chargeback']
        STATUS_WEIGHTS = [3, 5, 80, 5, 5, 2]
        PROCESSORS = ['stripe', 'paypal', 'square', 'adyen']
        CARD_BRANDS = ['visa', 'mastercard', 'amex', 'discover']
        FAILURE_REASONS = ['insufficient_funds', 'card_declined', 'expired_card', 'invalid_cvv', 'fraud_suspected']

        base_date = datetime(2022, 1, 1)

        for i in range(n):
            order_id = random.choice(order_ids)
            customer_id = order_customer_map[order_id]
            payment_date = base_date + timedelta(days=random.randint(0, 730))
            status = random.choices(STATUSES, weights=STATUS_WEIGHTS)[0]

            payment = {
                'payment_id': f"PAY-{uuid.uuid4().hex[:12].upper()}",
                'order_id': order_id,
                'customer_id': customer_id,
                'amount': round(random.uniform(20, 2000), 2),
                'currency': 'USD',
                'payment_method': random.choice(['credit_card', 'debit_card', 'paypal', 'wire_transfer', 'ach']),
                'status': status,
                'payment_date': payment_date.date(),
                'payment_timestamp': payment_date,
                'processor': random.choice(PROCESSORS),
                'processor_transaction_id': f"txn_{uuid.uuid4().hex[:16]}",
                'card_last_four': fake.credit_card_number()[-4:] if random.random() > 0.3 else None,
                'card_brand': random.choice(CARD_BRANDS) if random.random() > 0.3 else None,
                'failure_reason': random.choice(FAILURE_REASONS) if status == 'failed' else None,
                'created_at': payment_date
            }
            payments.append(payment)

        return pd.DataFrame(payments)

    def generate_subscriptions(self, n: int = 8000) -> pd.DataFrame:
        """Generate subscription data."""
        if self.customers_df is None:
            raise ValueError("Generate customers first")

        print(f"Generating {n} subscriptions...")
        subscriptions = []
        customer_ids = self.customers_df['customer_id'].tolist()

        STATUSES = ['active', 'cancelled', 'paused', 'trial', 'churned']
        STATUS_WEIGHTS = [60, 15, 5, 10, 10]
        CANCEL_REASONS = ['too_expensive', 'not_using', 'switched_competitor', 'missing_features', 'support_issues', 'company_closed']

        base_date = datetime(2021, 1, 1)

        for i in range(n):
            customer_id = random.choice(customer_ids)
            plan = random.choice(PLANS)
            quantity = random.randint(1, 50) if 'enterprise' in plan['plan_id'] else random.randint(1, 10)
            status = random.choices(STATUSES, weights=STATUS_WEIGHTS)[0]

            start_date = base_date + timedelta(days=random.randint(0, 1000))

            mrr = plan['base_price'] * quantity if plan['plan_type'] == 'monthly' else plan['base_price'] * quantity / 12

            subscription = {
                'subscription_id': f"SUB-{uuid.uuid4().hex[:10].upper()}",
                'customer_id': customer_id,
                'plan_id': plan['plan_id'],
                'plan_name': plan['plan_name'],
                'plan_type': plan['plan_type'],
                'mrr': round(mrr, 2),
                'arr': round(mrr * 12, 2),
                'quantity': quantity,
                'unit_price': plan['base_price'],
                'currency': 'USD',
                'status': status,
                'trial_start_date': start_date.date() - timedelta(days=14) if status == 'trial' or random.random() > 0.5 else None,
                'trial_end_date': start_date.date() if status == 'trial' or random.random() > 0.5 else None,
                'start_date': start_date.date(),
                'end_date': (start_date + timedelta(days=random.randint(30, 365))).date() if status in ['cancelled', 'churned'] else None,
                'cancelled_date': (start_date + timedelta(days=random.randint(30, 365))).date() if status in ['cancelled', 'churned'] else None,
                'cancellation_reason': random.choice(CANCEL_REASONS) if status in ['cancelled', 'churned'] else None,
                'renewal_date': (start_date + timedelta(days=365 if plan['plan_type'] == 'annual' else 30)).date() if status == 'active' else None,
                'created_at': start_date,
                'updated_at': datetime.now() - timedelta(days=random.randint(0, 30))
            }
            subscriptions.append(subscription)

        return pd.DataFrame(subscriptions)

    def load_to_bigquery(self, df: pd.DataFrame, table_name: str):
        """Load DataFrame to BigQuery table."""
        table_ref = f"{self.project_id}.{self.dataset_id}.{table_name}"

        job_config = bigquery.LoadJobConfig(
            write_disposition=bigquery.WriteDisposition.WRITE_TRUNCATE,
            autodetect=True
        )

        job = self.client.load_table_from_dataframe(df, table_ref, job_config=job_config)
        job.result()  # Wait for completion

        table = self.client.get_table(table_ref)
        print(f"Loaded {table.num_rows} rows to {table_ref}")

    def run(self):
        """Generate and load all demo data."""
        print("=" * 60)
        print("Demo Data Generator - Knowledge Graph Platform")
        print("=" * 60)

        # Create dataset
        self.create_dataset()

        # Generate and load data
        customers_df = self.generate_customers(10000)
        self.load_to_bigquery(customers_df, 'customers')

        products_df = self.generate_products(500)
        self.load_to_bigquery(products_df, 'products')

        orders_df = self.generate_orders(100000)
        self.load_to_bigquery(orders_df, 'orders')

        order_items_df = self.generate_order_items(300000)
        self.load_to_bigquery(order_items_df, 'order_items')

        payments_df = self.generate_payments(120000)
        self.load_to_bigquery(payments_df, 'payments')

        subscriptions_df = self.generate_subscriptions(8000)
        self.load_to_bigquery(subscriptions_df, 'subscriptions')

        print("=" * 60)
        print("Demo data generation complete!")
        print("=" * 60)


if __name__ == '__main__':
    generator = DemoDataGenerator(PROJECT_ID, DATASET_ID)
    generator.run()
```

---

## 3. dbt Demo Project Structure

### 3.1 Project Overview

The `demo_analytics` dbt project transforms raw data into analytics-ready models following the medallion architecture (bronze/silver/gold or staging/intermediate/marts).

```
demo_analytics/
├── dbt_project.yml
├── packages.yml
├── profiles.yml.example
├── README.md
├── models/
│   ├── staging/
│   │   ├── _staging__models.yml
│   │   ├── _staging__sources.yml
│   │   ├── stg_customers.sql
│   │   ├── stg_orders.sql
│   │   ├── stg_order_items.sql
│   │   ├── stg_products.sql
│   │   ├── stg_payments.sql
│   │   └── stg_subscriptions.sql
│   ├── intermediate/
│   │   ├── _intermediate__models.yml
│   │   ├── int_customer_orders.sql
│   │   ├── int_daily_revenue.sql
│   │   ├── int_customer_payments.sql
│   │   └── int_subscription_history.sql
│   ├── marts/
│   │   ├── core/
│   │   │   ├── _core__models.yml
│   │   │   ├── dim_customers.sql
│   │   │   ├── dim_products.sql
│   │   │   ├── dim_date.sql
│   │   │   └── fct_orders.sql
│   │   └── finance/
│   │       ├── _finance__models.yml
│   │       ├── fct_revenue.sql
│   │       ├── fct_customer_ltv.sql
│   │       ├── fct_mrr.sql
│   │       └── fct_churn.sql
│   └── metrics/
│       ├── _metrics__models.yml
│       └── metric_definitions.yml
├── macros/
│   ├── generate_schema_name.sql
│   └── calculate_churn.sql
├── seeds/
│   ├── country_codes.csv
│   └── industry_mapping.csv
├── tests/
│   ├── assert_customer_arr_positive.sql
│   └── assert_order_amounts_valid.sql
└── snapshots/
    └── customers_snapshot.sql
```

### 3.2 dbt_project.yml

```yaml
name: 'demo_analytics'
version: '1.0.0'
config-version: 2

profile: 'demo_analytics'

model-paths: ["models"]
analysis-paths: ["analyses"]
test-paths: ["tests"]
seed-paths: ["seeds"]
macro-paths: ["macros"]
snapshot-paths: ["snapshots"]

target-path: "target"
clean-targets:
  - "target"
  - "dbt_packages"

vars:
  start_date: '2020-01-01'

models:
  demo_analytics:
    staging:
      +materialized: view
      +schema: staging
      +tags: ['staging']
    intermediate:
      +materialized: ephemeral
      +tags: ['intermediate']
    marts:
      core:
        +materialized: table
        +schema: marts
        +tags: ['marts', 'core']
      finance:
        +materialized: table
        +schema: marts_finance
        +tags: ['marts', 'finance']
```

### 3.3 Sources Configuration

**models/staging/_staging__sources.yml**:

```yaml
version: 2

sources:
  - name: demo_raw
    description: "Raw data from operational systems"
    database: "{{ env_var('GCP_PROJECT', 'context-engine-demo') }}"
    schema: demo_raw
    tables:
      - name: customers
        description: "Raw customer data from CRM system"
        columns:
          - name: customer_id
            description: "Unique customer identifier"
            tests:
              - unique
              - not_null
          - name: email
            description: "Customer email address (PII)"
            meta:
              pii: true
          - name: region
            description: "Geographic region"
            tests:
              - accepted_values:
                  values: ['NA', 'EMEA', 'APAC', 'LATAM']
          - name: segment
            description: "Customer segment"
            tests:
              - accepted_values:
                  values: ['Enterprise', 'Mid-Market', 'SMB', 'Consumer']

      - name: orders
        description: "Raw order transactions"
        columns:
          - name: order_id
            description: "Unique order identifier"
            tests:
              - unique
              - not_null
          - name: customer_id
            description: "Foreign key to customers"
            tests:
              - not_null
              - relationships:
                  to: source('demo_raw', 'customers')
                  field: customer_id
          - name: status
            tests:
              - accepted_values:
                  values: ['pending', 'processing', 'shipped', 'delivered', 'cancelled', 'refunded']

      - name: order_items
        description: "Order line items"

      - name: products
        description: "Product catalog"

      - name: payments
        description: "Payment transactions"

      - name: subscriptions
        description: "SaaS subscription data"
```

### 3.4 Key Model SQL

#### stg_customers.sql

```sql
{{
  config(
    materialized='view',
    tags=['staging', 'customer']
  )
}}

with source as (
    select * from {{ source('demo_raw', 'customers') }}
),

renamed as (
    select
        -- Primary key
        customer_id,

        -- PII fields (masked in some environments)
        email,
        first_name,
        last_name,
        full_name,
        phone,

        -- Dimensions
        region,
        country,
        segment,
        industry,
        company_name,
        company_size,
        lead_source,

        -- Metrics
        arr_amount,

        -- Status
        is_active,

        -- Dates
        signup_date,
        created_at,
        updated_at,

        -- Derived
        referral_code,
        case
            when referral_code is not null then true
            else false
        end as is_referred

    from source
    where customer_id is not null
)

select * from renamed
```

#### int_customer_orders.sql

```sql
{{
  config(
    materialized='ephemeral'
  )
}}

with customers as (
    select * from {{ ref('stg_customers') }}
),

orders as (
    select * from {{ ref('stg_orders') }}
),

customer_order_summary as (
    select
        c.customer_id,
        c.email,
        c.full_name,
        c.region,
        c.segment,
        c.signup_date,

        count(distinct o.order_id) as total_orders,
        sum(o.net_amount) as total_spend,
        min(o.order_date) as first_order_date,
        max(o.order_date) as last_order_date,
        avg(o.net_amount) as avg_order_value,

        -- Order status breakdown
        count(case when o.status = 'delivered' then 1 end) as delivered_orders,
        count(case when o.status = 'cancelled' then 1 end) as cancelled_orders,
        count(case when o.status = 'refunded' then 1 end) as refunded_orders

    from customers c
    left join orders o on c.customer_id = o.customer_id
    group by 1, 2, 3, 4, 5, 6
)

select * from customer_order_summary
```

#### dim_customers.sql

```sql
{{
  config(
    materialized='table',
    schema='marts',
    tags=['core', 'dimension', 'customer'],
    description='Customer dimension table with aggregated order and subscription metrics'
  )
}}

with customers as (
    select * from {{ ref('stg_customers') }}
),

customer_orders as (
    select * from {{ ref('int_customer_orders') }}
),

subscriptions as (
    select
        customer_id,
        count(*) as total_subscriptions,
        sum(case when status = 'active' then 1 else 0 end) as active_subscriptions,
        sum(case when status = 'active' then mrr else 0 end) as current_mrr,
        min(start_date) as first_subscription_date
    from {{ ref('stg_subscriptions') }}
    group by 1
),

final as (
    select
        -- Surrogate key
        {{ dbt_utils.generate_surrogate_key(['c.customer_id']) }} as customer_key,

        -- Natural key
        c.customer_id,

        -- Customer attributes
        c.email,
        c.full_name,
        c.region,
        c.country,
        c.segment,
        c.industry,
        c.company_name,
        c.company_size,
        c.lead_source,
        c.is_active,
        c.is_referred,

        -- Order metrics
        coalesce(co.total_orders, 0) as total_orders,
        coalesce(co.total_spend, 0) as total_spend,
        co.first_order_date,
        co.last_order_date,
        coalesce(co.avg_order_value, 0) as avg_order_value,

        -- Subscription metrics
        coalesce(s.total_subscriptions, 0) as total_subscriptions,
        coalesce(s.active_subscriptions, 0) as active_subscriptions,
        coalesce(s.current_mrr, 0) as current_mrr,
        coalesce(s.current_mrr * 12, 0) as current_arr,
        s.first_subscription_date,

        -- Customer Lifetime Value
        coalesce(co.total_spend, 0) + (coalesce(s.current_mrr, 0) * 12) as customer_lifetime_value,

        -- Dates
        c.signup_date,
        c.created_at,
        c.updated_at,
        current_timestamp() as dbt_updated_at

    from customers c
    left join customer_orders co on c.customer_id = co.customer_id
    left join subscriptions s on c.customer_id = s.customer_id
)

select * from final
```

#### fct_revenue.sql

```sql
{{
  config(
    materialized='table',
    schema='marts_finance',
    tags=['finance', 'fact', 'revenue'],
    description='Revenue fact table with daily aggregations'
  )
}}

with orders as (
    select * from {{ ref('stg_orders') }}
    where status in ('delivered', 'shipped', 'processing')  -- Only recognized revenue
),

payments as (
    select * from {{ ref('stg_payments') }}
    where status = 'captured'
),

daily_revenue as (
    select
        o.order_date as revenue_date,

        -- Revenue metrics
        count(distinct o.order_id) as order_count,
        count(distinct o.customer_id) as unique_customers,
        sum(o.net_amount) as gross_revenue,
        sum(o.discount_amount) as total_discounts,
        sum(o.tax_amount) as total_tax,
        sum(o.shipping_amount) as total_shipping,

        -- Channel breakdown
        sum(case when o.channel = 'web' then o.net_amount else 0 end) as web_revenue,
        sum(case when o.channel = 'mobile_app' then o.net_amount else 0 end) as mobile_revenue,
        sum(case when o.channel = 'in_store' then o.net_amount else 0 end) as store_revenue,
        sum(case when o.channel in ('phone', 'partner') then o.net_amount else 0 end) as other_revenue,

        -- Average metrics
        avg(o.net_amount) as avg_order_value,

        -- Promo code usage
        count(case when o.promo_code is not null then 1 end) as orders_with_promo

    from orders o
    group by 1
)

select
    *,
    -- Running totals (for trend analysis)
    sum(gross_revenue) over (order by revenue_date rows unbounded preceding) as cumulative_revenue,
    -- Week over week comparison
    lag(gross_revenue, 7) over (order by revenue_date) as revenue_7_days_ago,
    -- Growth rate
    safe_divide(
        gross_revenue - lag(gross_revenue, 7) over (order by revenue_date),
        lag(gross_revenue, 7) over (order by revenue_date)
    ) as wow_growth_rate
from daily_revenue
order by revenue_date
```

#### fct_customer_ltv.sql

```sql
{{
  config(
    materialized='table',
    schema='marts_finance',
    tags=['finance', 'fact', 'ltv'],
    description='Customer Lifetime Value calculations'
  )
}}

with customer_orders as (
    select * from {{ ref('int_customer_orders') }}
),

customer_subscriptions as (
    select
        customer_id,
        sum(case when status = 'active' then mrr else 0 end) as current_mrr,
        sum(case when status = 'churned' then arr else 0 end) as churned_arr,
        min(start_date) as first_subscription_date,
        max(case when status = 'churned' then cancelled_date end) as churn_date
    from {{ ref('stg_subscriptions') }}
    group by 1
),

customers as (
    select * from {{ ref('stg_customers') }}
),

ltv_calculation as (
    select
        c.customer_id,
        c.segment,
        c.region,
        c.signup_date,

        -- Transaction-based LTV
        coalesce(co.total_spend, 0) as historical_spend,
        coalesce(co.total_orders, 0) as total_orders,

        -- Subscription-based LTV (assuming 24 month average lifetime)
        coalesce(cs.current_mrr, 0) * 24 as projected_subscription_value,

        -- Combined LTV
        coalesce(co.total_spend, 0) + (coalesce(cs.current_mrr, 0) * 24) as customer_lifetime_value,

        -- LTV Tier
        case
            when coalesce(co.total_spend, 0) + (coalesce(cs.current_mrr, 0) * 24) >= 50000 then 'Platinum'
            when coalesce(co.total_spend, 0) + (coalesce(cs.current_mrr, 0) * 24) >= 10000 then 'Gold'
            when coalesce(co.total_spend, 0) + (coalesce(cs.current_mrr, 0) * 24) >= 1000 then 'Silver'
            else 'Bronze'
        end as ltv_tier,

        -- Customer tenure in months
        date_diff(current_date(), c.signup_date, month) as tenure_months,

        -- Average monthly value
        safe_divide(
            coalesce(co.total_spend, 0),
            greatest(date_diff(current_date(), c.signup_date, month), 1)
        ) as avg_monthly_spend

    from customers c
    left join customer_orders co on c.customer_id = co.customer_id
    left join customer_subscriptions cs on c.customer_id = cs.customer_id
)

select * from ltv_calculation
```

#### fct_churn.sql

```sql
{{
  config(
    materialized='table',
    schema='marts_finance',
    tags=['finance', 'fact', 'churn'],
    description='Customer churn analysis and metrics'
  )
}}

with subscriptions as (
    select * from {{ ref('stg_subscriptions') }}
),

monthly_cohort as (
    select
        date_trunc(start_date, month) as cohort_month,
        customer_id,
        min(start_date) as first_subscription_date
    from subscriptions
    group by 1, 2
),

monthly_status as (
    select
        mc.cohort_month,
        mc.customer_id,
        gs.month_date,
        date_diff(gs.month_date, mc.cohort_month, month) as months_since_signup,

        -- Check if customer had active subscription in this month
        case
            when exists (
                select 1 from subscriptions s
                where s.customer_id = mc.customer_id
                and s.status = 'active'
                and s.start_date <= gs.month_date
                and (s.cancelled_date is null or s.cancelled_date > gs.month_date)
            ) then 'active'
            else 'churned'
        end as status

    from monthly_cohort mc
    cross join (
        select distinct date_trunc(start_date, month) as month_date
        from subscriptions
        union distinct
        select date_trunc(current_date(), month)
    ) gs
    where gs.month_date >= mc.cohort_month
),

churn_metrics as (
    select
        cohort_month,
        months_since_signup,
        count(distinct customer_id) as cohort_size,
        count(distinct case when status = 'active' then customer_id end) as active_customers,
        count(distinct case when status = 'churned' then customer_id end) as churned_customers,

        -- Retention rate
        safe_divide(
            count(distinct case when status = 'active' then customer_id end),
            count(distinct customer_id)
        ) as retention_rate,

        -- Churn rate
        safe_divide(
            count(distinct case when status = 'churned' then customer_id end),
            count(distinct customer_id)
        ) as churn_rate

    from monthly_status
    group by 1, 2
)

select
    *,
    -- Cumulative churn
    1 - retention_rate as cumulative_churn_rate
from churn_metrics
order by cohort_month, months_since_signup
```

### 3.5 Metric Definitions

**models/metrics/metric_definitions.yml** (dbt 1.6+ semantic layer):

```yaml
version: 2

semantic_models:
  - name: customer_metrics
    description: "Customer-level semantic model for business metrics"
    model: ref('dim_customers')

    entities:
      - name: customer
        type: primary
        expr: customer_id

    dimensions:
      - name: segment
        type: categorical
        expr: segment

      - name: region
        type: categorical
        expr: region

      - name: ltv_tier
        type: categorical
        expr: |
          case
            when customer_lifetime_value >= 50000 then 'Platinum'
            when customer_lifetime_value >= 10000 then 'Gold'
            when customer_lifetime_value >= 1000 then 'Silver'
            else 'Bronze'
          end

      - name: signup_date
        type: time
        type_params:
          time_granularity: day
        expr: signup_date

    measures:
      - name: customer_count
        agg: count_distinct
        expr: customer_id
        description: "Count of unique customers"

      - name: total_revenue
        agg: sum
        expr: total_spend
        description: "Total revenue from orders"

      - name: total_mrr
        agg: sum
        expr: current_mrr
        description: "Total Monthly Recurring Revenue"

      - name: total_arr
        agg: sum
        expr: current_arr
        description: "Total Annual Recurring Revenue"

      - name: average_clv
        agg: average
        expr: customer_lifetime_value
        description: "Average Customer Lifetime Value"

      - name: average_order_value
        agg: average
        expr: avg_order_value
        description: "Average order value per customer"

metrics:
  - name: customer_lifetime_value
    description: "Total expected revenue from a customer over their relationship"
    type: simple
    type_params:
      measure: total_revenue
    meta:
      glossary_term: "Customer Lifetime Value"
      calculation: "SUM(total_spend) + (current_mrr * 24)"

  - name: monthly_recurring_revenue
    description: "Predictable monthly subscription revenue"
    type: simple
    type_params:
      measure: total_mrr
    meta:
      glossary_term: "MRR"

  - name: annual_recurring_revenue
    description: "Annualized subscription revenue (MRR * 12)"
    type: simple
    type_params:
      measure: total_arr
    meta:
      glossary_term: "ARR"
```

---

## 4. Dataplex Glossary Terms

### 4.1 Glossary Structure

**Glossary Name**: `e-commerce-analytics-glossary`
**Location**: `us-central1`

### 4.2 Category Hierarchy

```
e-commerce-analytics-glossary/
├── Finance/
│   ├── Revenue Metrics/
│   │   ├── Revenue
│   │   ├── MRR (Monthly Recurring Revenue)
│   │   ├── ARR (Annual Recurring Revenue)
│   │   └── Net Revenue
│   ├── Customer Value/
│   │   ├── Customer Lifetime Value (CLV)
│   │   ├── Average Order Value (AOV)
│   │   └── Customer Acquisition Cost (CAC)
│   └── Profitability/
│       ├── Gross Margin
│       └── Net Profit Margin
├── Customer/
│   ├── Customer Segments/
│   │   ├── Enterprise Customer
│   │   ├── Mid-Market Customer
│   │   ├── SMB Customer
│   │   └── Consumer
│   ├── Customer Health/
│   │   ├── Churn Rate
│   │   ├── Retention Rate
│   │   └── NPS (Net Promoter Score)
│   └── Customer Behavior/
│       ├── Active Users
│       ├── Repeat Purchase Rate
│       └── Session Duration
├── Product/
│   ├── Product Performance/
│   │   ├── Conversion Rate
│   │   ├── Cart Abandonment Rate
│   │   └── Product Return Rate
│   └── Product Metrics/
│       ├── Units Sold
│       ├── Revenue per Product
│       └── Inventory Turnover
└── Operations/
    ├── Fulfillment/
    │   ├── Order Fulfillment Time
    │   ├── Shipping Time
    │   └── On-Time Delivery Rate
    └── Quality/
        ├── Order Accuracy Rate
        └── Customer Satisfaction Score
```

### 4.3 Term Definitions

#### Finance Category Terms

**Revenue**:
```yaml
term: Revenue
category: Finance > Revenue Metrics
definition: >
  Total income generated from the sale of goods or services
  before any expenses are deducted. In our context, this includes
  both one-time purchases and recurring subscription payments.
formula: SUM(order.net_amount) + SUM(subscription.arr)
synonyms:
  - Sales
  - Gross Revenue
  - Top Line
related_terms:
  - MRR
  - ARR
  - Net Revenue
linked_assets:
  - bigquery://context-engine-demo.demo_analytics.fct_revenue
  - dbt://demo_analytics.fct_revenue.gross_revenue
example_values: "$1.2M, $500K, $2.5M"
owner: finance-team@company.com
```

**Monthly Recurring Revenue (MRR)**:
```yaml
term: Monthly Recurring Revenue
abbreviation: MRR
category: Finance > Revenue Metrics
definition: >
  Predictable, recurring revenue from active subscriptions
  normalized to a monthly value. This is a key SaaS metric
  that indicates the health of recurring revenue streams.
formula: SUM(subscription.mrr) WHERE subscription.status = 'active'
calculation_notes: >
  Annual subscriptions are divided by 12 to normalize to monthly.
  Only active subscriptions are included.
synonyms:
  - Monthly Subscriptions
  - Recurring Revenue
related_terms:
  - ARR
  - Revenue
  - Churn Rate
linked_assets:
  - bigquery://context-engine-demo.demo_analytics.fct_mrr
  - dbt://demo_analytics.stg_subscriptions.mrr
valid_range: "> $0"
example_values: "$50,000, $125,000, $500,000"
```

**Customer Lifetime Value (CLV)**:
```yaml
term: Customer Lifetime Value
abbreviation: CLV
category: Finance > Customer Value
definition: >
  The total revenue expected from a customer over the entire
  duration of their relationship with the company. CLV helps
  determine how much to invest in customer acquisition and retention.
formula: >
  historical_spend + (current_mrr * expected_lifetime_months)

  Where expected_lifetime_months = 24 months (default assumption)
calculation_notes: >
  This is a predictive metric combining actual historical spend
  with projected future subscription revenue. Enterprise customers
  typically have higher CLV due to larger contract values.
synonyms:
  - LTV
  - Lifetime Value
  - Customer Value
related_terms:
  - Customer Acquisition Cost
  - Payback Period
  - Retention Rate
linked_assets:
  - bigquery://context-engine-demo.demo_analytics.fct_customer_ltv
  - dbt://demo_analytics.dim_customers.customer_lifetime_value
segmentation:
  - By Segment: "Enterprise CLV typically 10x SMB CLV"
  - By Region: "NA has highest average CLV"
```

#### Customer Category Terms

**Churn Rate**:
```yaml
term: Churn Rate
category: Customer > Customer Health
definition: >
  The percentage of customers who discontinue their subscription
  or stop purchasing within a given time period. Churn rate is
  a critical metric for understanding customer retention.
formula: (Churned Customers in Period / Total Customers at Start of Period) * 100
calculation_notes: >
  - Monthly churn: Calculate at the end of each month
  - Gross churn: All cancellations
  - Net churn: Cancellations minus expansions/wins
synonyms:
  - Attrition Rate
  - Customer Turnover
  - Cancellation Rate
related_terms:
  - Retention Rate
  - Customer Lifetime Value
  - MRR Churn
linked_assets:
  - bigquery://context-engine-demo.demo_analytics.fct_churn
  - dbt://demo_analytics.fct_churn.churn_rate
healthy_range: "< 5% monthly for SaaS"
alert_threshold: "> 10% monthly"
```

**Enterprise Customer**:
```yaml
term: Enterprise Customer
category: Customer > Customer Segments
definition: >
  A customer with Annual Recurring Revenue (ARR) greater than
  $100,000. Enterprise customers typically have dedicated account
  management and custom contracts.
criteria: arr_amount > 100000
synonyms:
  - Large Account
  - Strategic Account
related_terms:
  - Mid-Market Customer
  - SMB Customer
  - ARR
linked_assets:
  - dbt://demo_analytics.dim_customers.segment
sql_filter: "WHERE segment = 'Enterprise'"
typical_characteristics:
  - Multi-year contracts
  - Custom pricing
  - Dedicated support
  - Multiple seats/users
```

### 4.4 Glossary Creation Script

```python
#!/usr/bin/env python3
"""
Create Dataplex Business Glossary for demo environment
"""

from google.cloud import dataplex_v1
from google.protobuf import field_mask_pb2

PROJECT_ID = "context-engine-demo"
LOCATION = "us-central1"
GLOSSARY_ID = "e-commerce-analytics-glossary"

def create_glossary():
    """Create the main glossary."""
    client = dataplex_v1.CatalogServiceClient()

    parent = f"projects/{PROJECT_ID}/locations/{LOCATION}"

    glossary = dataplex_v1.Glossary(
        description="Business terminology for e-commerce analytics platform",
        display_name="E-Commerce Analytics Glossary",
        labels={"domain": "analytics", "purpose": "demo"}
    )

    request = dataplex_v1.CreateGlossaryRequest(
        parent=parent,
        glossary_id=GLOSSARY_ID,
        glossary=glossary
    )

    response = client.create_glossary(request=request)
    print(f"Created glossary: {response.name}")
    return response.name

def create_category(glossary_name: str, category_id: str, display_name: str, description: str, parent_category: str = None):
    """Create a glossary category."""
    client = dataplex_v1.CatalogServiceClient()

    category = dataplex_v1.GlossaryCategory(
        description=description,
        display_name=display_name,
        parent_category=parent_category
    )

    request = dataplex_v1.CreateGlossaryCategoryRequest(
        parent=glossary_name,
        glossary_category_id=category_id,
        glossary_category=category
    )

    response = client.create_glossary_category(request=request)
    print(f"Created category: {response.name}")
    return response.name

def create_term(glossary_name: str, term_id: str, display_name: str, description: str,
                category: str = None, synonyms: list = None, related_terms: list = None):
    """Create a glossary term."""
    client = dataplex_v1.CatalogServiceClient()

    term = dataplex_v1.GlossaryTerm(
        description=description,
        display_name=display_name,
        parent_category=category
    )

    request = dataplex_v1.CreateGlossaryTermRequest(
        parent=glossary_name,
        glossary_term_id=term_id,
        glossary_term=term
    )

    response = client.create_glossary_term(request=request)
    print(f"Created term: {response.name}")
    return response.name


def setup_demo_glossary():
    """Set up complete demo glossary."""
    # Create glossary
    glossary_name = create_glossary()

    # Create categories
    finance = create_category(glossary_name, "finance", "Finance", "Financial metrics and KPIs")
    revenue_metrics = create_category(glossary_name, "revenue-metrics", "Revenue Metrics",
                                       "Metrics related to company revenue", finance)
    customer_value = create_category(glossary_name, "customer-value", "Customer Value",
                                      "Customer value and profitability metrics", finance)

    customer = create_category(glossary_name, "customer", "Customer", "Customer-related metrics")
    customer_segments = create_category(glossary_name, "customer-segments", "Customer Segments",
                                         "Customer classification categories", customer)
    customer_health = create_category(glossary_name, "customer-health", "Customer Health",
                                       "Customer retention and satisfaction metrics", customer)

    product = create_category(glossary_name, "product", "Product", "Product-related metrics")

    # Create terms
    create_term(glossary_name, "revenue", "Revenue",
                "Total income from sales before expenses", revenue_metrics)
    create_term(glossary_name, "mrr", "Monthly Recurring Revenue",
                "Predictable monthly subscription revenue", revenue_metrics)
    create_term(glossary_name, "arr", "Annual Recurring Revenue",
                "Annualized subscription revenue (MRR * 12)", revenue_metrics)
    create_term(glossary_name, "clv", "Customer Lifetime Value",
                "Total expected revenue from a customer relationship", customer_value)
    create_term(glossary_name, "churn-rate", "Churn Rate",
                "Percentage of customers who cancel subscriptions", customer_health)
    create_term(glossary_name, "enterprise-customer", "Enterprise Customer",
                "Customer with ARR > $100,000", customer_segments)
    create_term(glossary_name, "conversion-rate", "Conversion Rate",
                "Percentage of visitors who complete a purchase", product)

    print("Demo glossary setup complete!")


if __name__ == "__main__":
    setup_demo_glossary()
```

---

## 5. Semantic Layer Definitions

### 5.1 Overview

The semantic layer bridges business terminology and physical data, providing:
- **Dimensions**: Categorical attributes for grouping (region, segment, product category)
- **Measures**: Aggregatable metrics (revenue, order count, CLV)
- **Relationships**: Join paths between semantic models

### 5.2 Semantic Model Files

**semantic_models/customer_metrics.yml**:

```yaml
version: 2

semantic_models:
  - name: customer_metrics
    description: |
      Customer-centric semantic model providing dimensions and measures
      for customer analytics. Links to glossary terms for business context.

    model: ref('dim_customers')

    defaults:
      agg_time_dimension: signup_date

    entities:
      - name: customer
        type: primary
        expr: customer_id
        description: "Unique customer identifier"

      - name: company
        type: foreign
        expr: company_name
        description: "Company for B2B customers"

    dimensions:
      - name: customer_id
        type: categorical
        expr: customer_id
        description: "Unique customer identifier"

      - name: segment
        type: categorical
        expr: segment
        description: "Customer segment (Enterprise, Mid-Market, SMB, Consumer)"
        meta:
          glossary_terms: ["Enterprise Customer", "Mid-Market Customer", "SMB Customer"]
          filter_examples:
            - "segment = 'Enterprise'"
            - "segment IN ('Enterprise', 'Mid-Market')"

      - name: region
        type: categorical
        expr: region
        description: "Geographic region (NA, EMEA, APAC, LATAM)"
        meta:
          valid_values: ["NA", "EMEA", "APAC", "LATAM"]

      - name: industry
        type: categorical
        expr: industry
        description: "Customer industry vertical"

      - name: ltv_tier
        type: categorical
        expr: |
          case
            when customer_lifetime_value >= 50000 then 'Platinum'
            when customer_lifetime_value >= 10000 then 'Gold'
            when customer_lifetime_value >= 1000 then 'Silver'
            else 'Bronze'
          end
        description: "Customer value tier based on lifetime value"

      - name: is_active
        type: categorical
        expr: is_active
        description: "Whether customer account is currently active"

      - name: signup_date
        type: time
        type_params:
          time_granularity: day
        expr: signup_date
        description: "Date customer signed up"

      - name: tenure_bucket
        type: categorical
        expr: |
          case
            when date_diff(current_date(), signup_date, month) < 3 then 'New (0-3 months)'
            when date_diff(current_date(), signup_date, month) < 12 then 'Growing (3-12 months)'
            when date_diff(current_date(), signup_date, month) < 24 then 'Established (1-2 years)'
            else 'Mature (2+ years)'
          end
        description: "Customer tenure bucket"

    measures:
      - name: customer_count
        agg: count_distinct
        expr: customer_id
        description: "Count of unique customers"

      - name: total_customers
        agg: count
        expr: customer_id
        description: "Total customer records"

      - name: active_customer_count
        agg: count_distinct
        expr: "case when is_active then customer_id end"
        description: "Count of active customers"

      - name: total_lifetime_value
        agg: sum
        expr: customer_lifetime_value
        description: "Sum of all customer lifetime values"
        meta:
          glossary_term: "Customer Lifetime Value"
          format: currency

      - name: average_lifetime_value
        agg: average
        expr: customer_lifetime_value
        description: "Average customer lifetime value"
        meta:
          glossary_term: "Customer Lifetime Value"
          format: currency

      - name: total_mrr
        agg: sum
        expr: current_mrr
        description: "Total monthly recurring revenue"
        meta:
          glossary_term: "MRR"
          format: currency

      - name: total_arr
        agg: sum
        expr: current_arr
        description: "Total annual recurring revenue"
        meta:
          glossary_term: "ARR"
          format: currency

      - name: total_orders
        agg: sum
        expr: total_orders
        description: "Total number of orders"

      - name: total_spend
        agg: sum
        expr: total_spend
        description: "Total customer spend"
        meta:
          format: currency

      - name: average_order_value
        agg: average
        expr: avg_order_value
        description: "Average order value per customer"
        meta:
          glossary_term: "Average Order Value"
          format: currency
```

**semantic_models/revenue_metrics.yml**:

```yaml
version: 2

semantic_models:
  - name: revenue_metrics
    description: |
      Revenue-focused semantic model for financial analytics.
      Provides daily, weekly, and monthly revenue aggregations.

    model: ref('fct_revenue')

    defaults:
      agg_time_dimension: revenue_date

    entities:
      - name: revenue_day
        type: primary
        expr: revenue_date

    dimensions:
      - name: revenue_date
        type: time
        type_params:
          time_granularity: day
        expr: revenue_date
        description: "Date of revenue"

      - name: revenue_week
        type: time
        type_params:
          time_granularity: week
        expr: date_trunc(revenue_date, week)
        description: "Week of revenue"

      - name: revenue_month
        type: time
        type_params:
          time_granularity: month
        expr: date_trunc(revenue_date, month)
        description: "Month of revenue"

      - name: revenue_quarter
        type: time
        type_params:
          time_granularity: quarter
        expr: date_trunc(revenue_date, quarter)
        description: "Quarter of revenue"

    measures:
      - name: gross_revenue
        agg: sum
        expr: gross_revenue
        description: "Total gross revenue"
        meta:
          glossary_term: "Revenue"
          format: currency

      - name: net_revenue
        agg: sum
        expr: gross_revenue - total_discounts
        description: "Net revenue after discounts"
        meta:
          format: currency

      - name: total_discounts
        agg: sum
        expr: total_discounts
        description: "Total discounts given"
        meta:
          format: currency

      - name: order_count
        agg: sum
        expr: order_count
        description: "Number of orders"

      - name: unique_customers
        agg: sum
        expr: unique_customers
        description: "Unique customers who ordered"

      - name: average_order_value
        agg: average
        expr: safe_divide(gross_revenue, order_count)
        description: "Average order value"
        meta:
          glossary_term: "Average Order Value"
          format: currency

      - name: web_revenue
        agg: sum
        expr: web_revenue
        description: "Revenue from web channel"

      - name: mobile_revenue
        agg: sum
        expr: mobile_revenue
        description: "Revenue from mobile app"

      - name: discount_rate
        agg: average
        expr: safe_divide(total_discounts, gross_revenue)
        description: "Average discount rate"
        meta:
          format: percent
```

---

## 6. Expected Graph Entities

After running all extractors on the demo data, the knowledge graph should contain:

### 6.1 Entity Counts

| Layer | Entity Type | Expected Count | Source |
|-------|-------------|----------------|--------|
| **Physical** | Dataset | 2 | BigQuery (demo_raw, demo_analytics) |
| **Physical** | Table | 6 | BigQuery (customers, orders, order_items, products, payments, subscriptions) |
| **Physical** | Column | ~80 | BigQuery (all columns from all tables) |
| **Logical** | dbt Model | ~15 | dbt (staging + intermediate + marts) |
| **Logical** | dbt Source | 6 | dbt (source definitions) |
| **Logical** | dbt Test | ~30 | dbt (generic + singular tests) |
| **Logical** | dbt Metric | ~10 | dbt semantic layer metrics |
| **Semantic** | Semantic Model | 2-3 | Semantic layer definitions |
| **Semantic** | Dimension | ~15 | From semantic models |
| **Semantic** | Measure | ~25 | From semantic models |
| **Business** | Glossary | 1 | Dataplex |
| **Business** | Category | ~12 | Dataplex (hierarchical) |
| **Business** | Term | ~20 | Dataplex |
| **TOTAL** | - | **~220** | All sources |

### 6.2 Relationship Counts

| Relationship Type | Expected Count | Description |
|-------------------|----------------|-------------|
| CONTAINS | ~10 | Dataset -> Tables, Glossary -> Categories |
| HAS_COLUMN | ~80 | Tables -> Columns |
| DEPENDS_ON | ~25 | dbt model dependencies |
| SOURCES_FROM | ~15 | dbt models -> sources |
| DERIVED_FROM | ~40 | Column lineage |
| HAS_TEST | ~30 | Models -> Tests |
| MATERIALIZES | ~15 | dbt models -> BigQuery tables |
| IMPLEMENTS | ~10 | Semantic measures -> dbt models |
| DEFINES | ~15 | Glossary terms -> Semantic measures |
| SYNONYM | ~10 | Between glossary terms |
| RELATED_TO | ~15 | Related glossary terms |
| SAME_AS | ~10 | Cross-source entity matching |
| **TOTAL** | **~275** | All relationships |

### 6.3 Graph Visualization Preview

```
                    GLOSSARY
                       │
           ┌───────────┼───────────┐
           │           │           │
      [Finance]    [Customer]   [Product]
           │           │           │
     ┌─────┴─────┐     │           │
     │           │     │           │
   [MRR]       [CLV]  [Churn]   [Conv Rate]
     │           │     │           │
     └────┬──────┘     │           │
          │            │           │
    IMPLEMENTS    IMPLEMENTS   IMPLEMENTS
          │            │           │
          ▼            ▼           ▼
    ┌─────────────────────────────────────┐
    │         SEMANTIC LAYER              │
    │  [total_mrr] [clv_measure] [churn]  │
    └─────────────────────────────────────┘
                    │
              REFERENCES
                    │
                    ▼
    ┌─────────────────────────────────────┐
    │           DBT MODELS                 │
    │  ┌──────────────────────────────┐   │
    │  │    fct_customer_ltv          │   │
    │  │    fct_mrr                   │   │
    │  │    fct_churn                 │   │
    │  └──────────────────────────────┘   │
    │             │                        │
    │       DEPENDS_ON                     │
    │             │                        │
    │  ┌──────────────────────────────┐   │
    │  │    dim_customers             │   │
    │  │    dim_products              │   │
    │  │    fct_orders                │   │
    │  └──────────────────────────────┘   │
    │             │                        │
    │       DEPENDS_ON                     │
    │             │                        │
    │  ┌──────────────────────────────┐   │
    │  │    stg_customers             │   │
    │  │    stg_orders                │   │
    │  │    stg_subscriptions         │   │
    │  └──────────────────────────────┘   │
    └─────────────────────────────────────┘
                    │
              SOURCES_FROM
                    │
                    ▼
    ┌─────────────────────────────────────┐
    │         BIGQUERY TABLES              │
    │  ┌──────────────────────────────┐   │
    │  │  demo_raw.customers          │   │
    │  │  demo_raw.orders             │   │
    │  │  demo_raw.subscriptions      │   │
    │  │  demo_raw.products           │   │
    │  │  demo_raw.payments           │   │
    │  │  demo_raw.order_items        │   │
    │  └──────────────────────────────┘   │
    └─────────────────────────────────────┘
```

---

## 7. Implementation Steps

### 7.1 Prerequisites

Before setting up demo data:

1. **GCP Project**: Active GCP project with billing enabled
2. **APIs Enabled**:
   - BigQuery API
   - Dataplex API
   - Cloud Resource Manager API
3. **Permissions**:
   - BigQuery Data Editor
   - Dataplex Catalog Editor
4. **Local Tools**:
   - Python 3.9+
   - dbt-core and dbt-bigquery
   - Google Cloud SDK

### 7.2 Step-by-Step Implementation

#### Phase 1: BigQuery Setup (Estimated: 30 minutes)

```bash
# Step 1.1: Set up environment
export GCP_PROJECT="your-project-id"
gcloud config set project $GCP_PROJECT

# Step 1.2: Enable APIs
gcloud services enable bigquery.googleapis.com
gcloud services enable dataplex.googleapis.com

# Step 1.3: Install Python dependencies
pip install google-cloud-bigquery faker pandas

# Step 1.4: Run data generator
python scripts/demo_data_generator.py

# Step 1.5: Verify data
bq query --use_legacy_sql=false "SELECT COUNT(*) FROM $GCP_PROJECT.demo_raw.customers"
# Expected: 10000

bq query --use_legacy_sql=false "SELECT COUNT(*) FROM $GCP_PROJECT.demo_raw.orders"
# Expected: 100000
```

#### Phase 2: dbt Project Setup (Estimated: 45 minutes)

```bash
# Step 2.1: Create dbt project
cd /path/to/projects
dbt init demo_analytics

# Step 2.2: Configure profiles.yml
cat > ~/.dbt/profiles.yml << EOF
demo_analytics:
  target: dev
  outputs:
    dev:
      type: bigquery
      method: oauth
      project: $GCP_PROJECT
      dataset: demo_analytics
      threads: 4
      timeout_seconds: 300
      location: US
EOF

# Step 2.3: Copy model files (from this TDD)
# Copy all SQL files to models/ directory

# Step 2.4: Install dbt packages
cat > packages.yml << EOF
packages:
  - package: dbt-labs/dbt_utils
    version: 1.1.1
EOF
dbt deps

# Step 2.5: Run dbt
dbt run
dbt test
dbt docs generate

# Step 2.6: Verify dbt models
dbt run --select dim_customers
bq query --use_legacy_sql=false "SELECT COUNT(*) FROM $GCP_PROJECT.demo_analytics.dim_customers"
```

#### Phase 3: Dataplex Glossary Setup (Estimated: 30 minutes)

```bash
# Step 3.1: Install Dataplex client
pip install google-cloud-dataplex

# Step 3.2: Create glossary
python scripts/create_demo_glossary.py

# Step 3.3: Verify glossary
gcloud dataplex glossaries list --location=us-central1 --project=$GCP_PROJECT
```

#### Phase 4: Run Extractors (Estimated: 15 minutes)

```bash
# Step 4.1: Configure extractors
cat > config/demo_extractors.yaml << EOF
extractors:
  bigquery:
    enabled: true
    project_id: $GCP_PROJECT
    datasets:
      - demo_raw
      - demo_analytics
    extract_column_metadata: true
    detect_pii: true

  dbt:
    enabled: true
    project_dir: /path/to/demo_analytics
    extract_column_lineage: true
    extract_test_results: true

  dataplex_glossary:
    enabled: true
    project_id: $GCP_PROJECT
    location: us-central1
    glossary_ids:
      - e-commerce-analytics-glossary
EOF

# Step 4.2: Run extraction
python -m knowledge_extraction.cli extract --config config/demo_extractors.yaml

# Step 4.3: Verify graph
# Run Neo4j queries to verify entity counts
```

#### Phase 5: Validation (Estimated: 15 minutes)

```cypher
// Verify entity counts
MATCH (n:Entity)
RETURN n.entity_type, COUNT(*) as count
ORDER BY count DESC;

// Verify cross-layer relationships
MATCH (g:Entity {entity_type: 'glossary_term'})-[r]-(s:Entity)
WHERE s.entity_type IN ['semantic_measure', 'semantic_dimension']
RETURN g.name, type(r), s.name
LIMIT 20;

// Verify lineage depth
MATCH path = (raw:Entity {entity_type: 'table'})<-[:SOURCES_FROM*1..5]-(model:Entity)
WHERE raw.name CONTAINS 'customers'
RETURN path
LIMIT 10;
```

### 7.3 Troubleshooting Guide

| Issue | Cause | Solution |
|-------|-------|----------|
| Permission denied on BigQuery | Missing IAM roles | Grant `roles/bigquery.dataEditor` |
| dbt compile fails | Missing source tables | Run data generator first |
| Glossary API 404 | API not enabled | `gcloud services enable dataplex.googleapis.com` |
| Extraction timeout | Large data volume | Increase timeout, use batch processing |
| Missing relationships | Entity resolution failed | Check canonical ID formats |

---

## 8. Appendices

### 8.1 File Locations

| File | Location | Purpose |
|------|----------|---------|
| Data Generator | `scripts/demo_data_generator.py` | Generate BigQuery data |
| Glossary Setup | `scripts/create_demo_glossary.py` | Create Dataplex glossary |
| dbt Project | `demo_analytics/` | dbt transformation models |
| Extractor Config | `config/demo_extractors.yaml` | Extractor configuration |
| Validation Queries | `scripts/validation_queries.cypher` | Neo4j validation |

### 8.2 Cost Estimates

| Resource | Usage | Monthly Cost |
|----------|-------|--------------|
| BigQuery Storage | ~500 MB | ~$0.01 |
| BigQuery Queries | ~1 GB/month | ~$0.005 |
| Dataplex Glossary | 50 terms | Free tier |
| **Total** | | **< $1/month** |

### 8.3 Cleanup Script

```bash
#!/bin/bash
# cleanup_demo_data.sh

# Delete BigQuery datasets
bq rm -r -f $GCP_PROJECT:demo_raw
bq rm -r -f $GCP_PROJECT:demo_analytics

# Delete Dataplex glossary
gcloud dataplex glossaries delete e-commerce-analytics-glossary \
  --location=us-central1 \
  --project=$GCP_PROJECT \
  --quiet

echo "Demo data cleanup complete"
```

---

## 9. Success Criteria

### 9.1 Data Quality Criteria

- [ ] All 6 BigQuery tables created with expected row counts
- [ ] All dbt models compile and run without errors
- [ ] All dbt tests pass
- [ ] Dataplex glossary contains all terms and categories
- [ ] No orphaned entities in the knowledge graph

### 9.2 Demo Readiness Criteria

- [ ] NL2SQL traversal: Business term to SQL in < 3 hops
- [ ] Similarity: At least 3 similar customer tables identified
- [ ] Lineage: Complete path from raw to marts visible
- [ ] Impact analysis: Changes propagate correctly
- [ ] Glossary integration: Terms linked to semantic measures

### 9.3 Performance Criteria

- [ ] Full extraction completes in < 5 minutes
- [ ] Graph queries return in < 1 second
- [ ] No memory issues with 200+ entities

---

**Document Status**: Ready for Implementation
**Created**: 2026-01-10
**Last Updated**: 2026-01-10

**Next Steps**:
1. Create data generator script
2. Set up dbt project structure
3. Create Dataplex glossary
4. Run extractors and validate graph
5. Create demo walkthrough documentation
