-- BigQuery Demo Schema DDL
-- Context Engine Knowledge Graph Platform
--
-- This file contains DDL statements for creating demo tables in BigQuery.
-- The tables simulate an e-commerce/SaaS company's data infrastructure.
--
-- Usage:
--   Replace ${PROJECT_ID} with your GCP project ID before executing.
--   Or use the create_bigquery_demo.py script which handles this automatically.
--
-- Tables:
--   1. demo_raw.customers    - Customer master data from CRM
--   2. demo_raw.orders       - Order transactions
--   3. demo_raw.order_items  - Order line items
--   4. demo_raw.products     - Product catalog
--   5. demo_raw.payments     - Payment transactions
--   6. demo_raw.subscriptions - SaaS subscription data

-- ============================================================================
-- DATASET: demo_raw
-- Raw source data simulating operational systems
-- ============================================================================

-- Create dataset (run this first if dataset doesn't exist)
-- CREATE SCHEMA IF NOT EXISTS `${PROJECT_ID}.demo_raw`
-- OPTIONS (
--   description = "Raw source data for Knowledge Graph demonstrations",
--   location = "US",
--   labels = [("layer", "raw"), ("purpose", "demo")]
-- );


-- ============================================================================
-- TABLE: demo_raw.customers (10,000 rows)
-- Customer master data from CRM system
-- ============================================================================

CREATE OR REPLACE TABLE `${PROJECT_ID}.demo_raw.customers` (
  -- Primary Key
  customer_id STRING NOT NULL OPTIONS(description="Unique customer identifier (UUID format)"),

  -- PII Fields (marked for governance)
  email STRING OPTIONS(description="Customer email address - PII"),
  first_name STRING OPTIONS(description="Customer first name - PII"),
  last_name STRING OPTIONS(description="Customer last name - PII"),
  full_name STRING OPTIONS(description="Combined first and last name - PII"),
  phone STRING OPTIONS(description="Customer phone number - PII"),

  -- Geographic Dimensions
  region STRING OPTIONS(description="Geographic region: NA, EMEA, APAC, LATAM"),
  country STRING OPTIONS(description="ISO 3166-1 alpha-2 country code"),

  -- Segmentation
  segment STRING OPTIONS(description="Customer segment: Enterprise, Mid-Market, SMB, Consumer"),
  industry STRING OPTIONS(description="Customer industry vertical"),

  -- Company Information (B2B only)
  company_name STRING OPTIONS(description="Company name for B2B customers"),
  company_size STRING OPTIONS(description="Company size: 1-10, 11-50, 51-200, 201-1000, 1000+"),

  -- Financial Metrics
  arr_amount NUMERIC OPTIONS(description="Annual Recurring Revenue in USD"),

  -- Dates
  signup_date DATE OPTIONS(description="Date customer first signed up"),
  created_at TIMESTAMP OPTIONS(description="Record creation timestamp"),
  updated_at TIMESTAMP OPTIONS(description="Record last update timestamp"),

  -- Status
  is_active BOOL DEFAULT TRUE OPTIONS(description="Whether customer account is active"),

  -- Marketing Attribution
  lead_source STRING OPTIONS(description="Marketing channel that acquired the customer"),
  referral_code STRING OPTIONS(description="Referral code used at signup")
)
PARTITION BY DATE(created_at)
CLUSTER BY region, segment
OPTIONS(
  description="Raw customer data from CRM system. Contains PII fields that require special handling.",
  labels=[("layer", "raw"), ("pii", "true"), ("domain", "customer")]
);


-- ============================================================================
-- TABLE: demo_raw.orders (100,000 rows)
-- E-commerce order transactions
-- ============================================================================

CREATE OR REPLACE TABLE `${PROJECT_ID}.demo_raw.orders` (
  -- Primary Key
  order_id STRING NOT NULL OPTIONS(description="Unique order identifier"),

  -- Foreign Key
  customer_id STRING NOT NULL OPTIONS(description="Foreign key to customers table"),

  -- Timestamps
  order_date DATE NOT NULL OPTIONS(description="Date order was placed"),
  order_timestamp TIMESTAMP OPTIONS(description="Exact timestamp of order"),

  -- Financial Amounts
  total_amount NUMERIC OPTIONS(description="Total order value in USD before discounts"),
  discount_amount NUMERIC DEFAULT 0 OPTIONS(description="Total discount applied"),
  tax_amount NUMERIC OPTIONS(description="Tax amount in USD"),
  shipping_amount NUMERIC OPTIONS(description="Shipping cost in USD"),
  net_amount NUMERIC OPTIONS(description="Final amount after discounts: total - discount + tax + shipping"),

  -- Order Details
  status STRING OPTIONS(description="Order status: pending, processing, shipped, delivered, cancelled, refunded"),
  payment_method STRING OPTIONS(description="Payment method: credit_card, debit_card, paypal, wire_transfer"),
  shipping_method STRING OPTIONS(description="Shipping method: standard, express, overnight, pickup"),

  -- Address Information
  billing_country STRING OPTIONS(description="Billing address country"),
  shipping_country STRING OPTIONS(description="Shipping address country"),

  -- Marketing
  promo_code STRING OPTIONS(description="Promotional code applied"),
  channel STRING OPTIONS(description="Sales channel: web, mobile_app, phone, in_store, partner"),

  -- Audit
  created_at TIMESTAMP OPTIONS(description="Record creation timestamp"),
  updated_at TIMESTAMP OPTIONS(description="Record last update timestamp")
)
PARTITION BY order_date
CLUSTER BY customer_id, status
OPTIONS(
  description="Raw order transactions from e-commerce system. Central fact table for revenue analysis.",
  labels=[("layer", "raw"), ("domain", "orders")]
);


-- ============================================================================
-- TABLE: demo_raw.order_items (300,000 rows)
-- Individual line items within orders
-- ============================================================================

CREATE OR REPLACE TABLE `${PROJECT_ID}.demo_raw.order_items` (
  -- Primary Key
  item_id STRING NOT NULL OPTIONS(description="Unique line item identifier"),

  -- Foreign Keys
  order_id STRING NOT NULL OPTIONS(description="Foreign key to orders table"),
  product_id STRING NOT NULL OPTIONS(description="Foreign key to products table"),

  -- Item Details
  quantity INT64 OPTIONS(description="Quantity ordered"),
  unit_price NUMERIC OPTIONS(description="Price per unit at time of order"),
  line_total NUMERIC OPTIONS(description="quantity * unit_price"),
  discount_percent NUMERIC OPTIONS(description="Line item discount percentage"),

  -- Audit
  created_at TIMESTAMP OPTIONS(description="Record creation timestamp")
)
PARTITION BY DATE(created_at)
CLUSTER BY order_id, product_id
OPTIONS(
  description="Order line items linking orders to products. Enables product-level analysis.",
  labels=[("layer", "raw"), ("domain", "orders")]
);


-- ============================================================================
-- TABLE: demo_raw.products (500 rows)
-- Product catalog
-- ============================================================================

CREATE OR REPLACE TABLE `${PROJECT_ID}.demo_raw.products` (
  -- Primary Key
  product_id STRING NOT NULL OPTIONS(description="Unique product identifier (SKU)"),

  -- Product Information
  product_name STRING OPTIONS(description="Product display name"),
  description STRING OPTIONS(description="Product description text"),

  -- Categorization
  category_id STRING OPTIONS(description="Primary category identifier"),
  category_name STRING OPTIONS(description="Primary category name: Electronics, Software, Services, Hardware"),
  subcategory_name STRING OPTIONS(description="Subcategory name"),
  brand STRING OPTIONS(description="Product brand"),

  -- Pricing
  price NUMERIC OPTIONS(description="Current list price in USD"),
  cost NUMERIC OPTIONS(description="Product cost (COGS) in USD"),

  -- Physical Attributes
  weight_kg NUMERIC OPTIONS(description="Product weight in kilograms"),

  -- Status Flags
  is_active BOOL DEFAULT TRUE OPTIONS(description="Whether product is currently available"),
  is_digital BOOL DEFAULT FALSE OPTIONS(description="Whether product is digital/downloadable"),

  -- Dates
  launch_date DATE OPTIONS(description="Date product was first available"),
  created_at TIMESTAMP OPTIONS(description="Record creation timestamp"),
  updated_at TIMESTAMP OPTIONS(description="Record last update timestamp")
)
OPTIONS(
  description="Product catalog with categories and pricing. Dimension table for product analysis.",
  labels=[("layer", "raw"), ("domain", "product")]
);


-- ============================================================================
-- TABLE: demo_raw.payments (120,000 rows)
-- Payment transactions linked to orders
-- ============================================================================

CREATE OR REPLACE TABLE `${PROJECT_ID}.demo_raw.payments` (
  -- Primary Key
  payment_id STRING NOT NULL OPTIONS(description="Unique payment identifier"),

  -- Foreign Keys
  order_id STRING NOT NULL OPTIONS(description="Foreign key to orders table"),
  customer_id STRING OPTIONS(description="Foreign key to customers table"),

  -- Payment Amount
  amount NUMERIC OPTIONS(description="Payment amount in USD"),
  currency STRING DEFAULT 'USD' OPTIONS(description="Payment currency code"),

  -- Payment Details
  payment_method STRING OPTIONS(description="Payment method: credit_card, debit_card, paypal, wire_transfer, ach"),
  status STRING OPTIONS(description="Payment status: pending, authorized, captured, failed, refunded, chargeback"),

  -- Timestamps
  payment_date DATE OPTIONS(description="Date payment was processed"),
  payment_timestamp TIMESTAMP OPTIONS(description="Exact timestamp of payment"),

  -- Processor Information
  processor STRING OPTIONS(description="Payment processor: stripe, paypal, square, adyen"),
  processor_transaction_id STRING OPTIONS(description="External transaction ID from processor"),

  -- Card Information (when applicable)
  card_last_four STRING OPTIONS(description="Last 4 digits of card if applicable"),
  card_brand STRING OPTIONS(description="Card brand: visa, mastercard, amex, discover"),

  -- Error Handling
  failure_reason STRING OPTIONS(description="Reason for payment failure if applicable"),

  -- Audit
  created_at TIMESTAMP OPTIONS(description="Record creation timestamp")
)
PARTITION BY payment_date
CLUSTER BY customer_id, status
OPTIONS(
  description="Payment transactions from payment processor. Links to orders for revenue reconciliation.",
  labels=[("layer", "raw"), ("domain", "finance")]
);


-- ============================================================================
-- TABLE: demo_raw.subscriptions (8,000 rows)
-- SaaS subscription data for MRR/ARR calculations
-- ============================================================================

CREATE OR REPLACE TABLE `${PROJECT_ID}.demo_raw.subscriptions` (
  -- Primary Key
  subscription_id STRING NOT NULL OPTIONS(description="Unique subscription identifier"),

  -- Foreign Key
  customer_id STRING NOT NULL OPTIONS(description="Foreign key to customers table"),

  -- Plan Details
  plan_id STRING OPTIONS(description="Subscription plan identifier"),
  plan_name STRING OPTIONS(description="Plan name: Starter, Professional, Enterprise, Ultimate"),
  plan_type STRING OPTIONS(description="Billing frequency: monthly, annual"),

  -- Revenue Metrics (Key for SaaS analytics)
  mrr NUMERIC OPTIONS(description="Monthly Recurring Revenue for this subscription"),
  arr NUMERIC OPTIONS(description="Annual Recurring Revenue (MRR * 12)"),

  -- Quantity/Pricing
  quantity INT64 DEFAULT 1 OPTIONS(description="Number of seats/units"),
  unit_price NUMERIC OPTIONS(description="Price per unit per billing period"),
  currency STRING DEFAULT 'USD' OPTIONS(description="Subscription currency"),

  -- Status
  status STRING OPTIONS(description="Status: active, cancelled, paused, trial, churned"),

  -- Trial Information
  trial_start_date DATE OPTIONS(description="Trial period start date"),
  trial_end_date DATE OPTIONS(description="Trial period end date"),

  -- Subscription Lifecycle
  start_date DATE OPTIONS(description="Subscription start date"),
  end_date DATE OPTIONS(description="Subscription end date (for cancelled)"),
  cancelled_date DATE OPTIONS(description="Date subscription was cancelled"),
  cancellation_reason STRING OPTIONS(description="Reason for cancellation"),
  renewal_date DATE OPTIONS(description="Next renewal date"),

  -- Audit
  created_at TIMESTAMP OPTIONS(description="Record creation timestamp"),
  updated_at TIMESTAMP OPTIONS(description="Record last update timestamp")
)
PARTITION BY start_date
CLUSTER BY customer_id, status
OPTIONS(
  description="SaaS subscription data for recurring revenue analysis. Critical for MRR/ARR calculations.",
  labels=[("layer", "raw"), ("domain", "finance"), ("domain", "subscription")]
);


-- ============================================================================
-- INDEXES AND CONSTRAINTS (Conceptual - BigQuery doesn't enforce FK constraints)
-- ============================================================================

-- Note: BigQuery does not enforce foreign key constraints, but these relationships
-- exist conceptually and are important for understanding the data model:
--
-- orders.customer_id -> customers.customer_id
-- order_items.order_id -> orders.order_id
-- order_items.product_id -> products.product_id
-- payments.order_id -> orders.order_id
-- payments.customer_id -> customers.customer_id
-- subscriptions.customer_id -> customers.customer_id
--
-- The dbt project will define and test these relationships.


-- ============================================================================
-- SAMPLE QUERIES (for verification and demo)
-- ============================================================================

-- Verify row counts after data load
-- SELECT 'customers' as table_name, COUNT(*) as row_count FROM `${PROJECT_ID}.demo_raw.customers`
-- UNION ALL
-- SELECT 'orders', COUNT(*) FROM `${PROJECT_ID}.demo_raw.orders`
-- UNION ALL
-- SELECT 'order_items', COUNT(*) FROM `${PROJECT_ID}.demo_raw.order_items`
-- UNION ALL
-- SELECT 'products', COUNT(*) FROM `${PROJECT_ID}.demo_raw.products`
-- UNION ALL
-- SELECT 'payments', COUNT(*) FROM `${PROJECT_ID}.demo_raw.payments`
-- UNION ALL
-- SELECT 'subscriptions', COUNT(*) FROM `${PROJECT_ID}.demo_raw.subscriptions`;

-- Sample customer segment distribution
-- SELECT segment, COUNT(*) as count, ROUND(AVG(arr_amount), 2) as avg_arr
-- FROM `${PROJECT_ID}.demo_raw.customers`
-- GROUP BY segment
-- ORDER BY avg_arr DESC;

-- Sample revenue by channel
-- SELECT channel, COUNT(*) as orders, ROUND(SUM(net_amount), 2) as revenue
-- FROM `${PROJECT_ID}.demo_raw.orders`
-- WHERE status IN ('delivered', 'shipped')
-- GROUP BY channel
-- ORDER BY revenue DESC;

-- Sample MRR by plan
-- SELECT plan_name, plan_type, COUNT(*) as subscriptions, ROUND(SUM(mrr), 2) as total_mrr
-- FROM `${PROJECT_ID}.demo_raw.subscriptions`
-- WHERE status = 'active'
-- GROUP BY plan_name, plan_type
-- ORDER BY total_mrr DESC;
