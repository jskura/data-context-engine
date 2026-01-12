-- ============================================================================
-- Complex Demo Data Infrastructure - BigQuery DDL
-- ============================================================================
-- This script creates 18+ tables for demonstrating complex graph traversals
-- with long paths, non-obvious naming, and red herrings.
--
-- Table Categories:
--   1. Raw Transactional (5 tables) - Core e-commerce data
--   2. Subscription (3 tables) - SaaS subscription data
--   3. Support (3 tables) - Customer support data
--   4. Bridge/Crossref (3 tables) - Many-to-many relationships
--   5. Lookup (3 tables) - Reference/dimension data
--   6. Red Herrings (3 tables) - Deprecated/internal tables
--
-- Author: Claude Code
-- Created: 2026-01-11
-- ============================================================================

-- ============================================================================
-- 1. RAW TRANSACTIONAL TABLES
-- ============================================================================

-- raw_customers
-- Customer master data. Contains all registered customers.
CREATE TABLE IF NOT EXISTS demo_raw.raw_customers (
    customer_id STRING NOT NULL,
    email STRING,
    name STRING,
    created_at TIMESTAMP,
    country_code STRING,
    is_active BOOL DEFAULT TRUE,
    source STRING, -- 'web', 'mobile', 'referral'
    _loaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP()
)
OPTIONS (
    description = 'Customer master data. Contains all registered customers with demographics and acquisition source.',
    labels = [("layer", "physical"), ("domain", "customer"), ("pii", "true")]
);

-- raw_orders
-- Order header records. One row per order.
CREATE TABLE IF NOT EXISTS demo_raw.raw_orders (
    order_id STRING NOT NULL,
    customer_id STRING,
    order_date TIMESTAMP,
    total_amount NUMERIC,
    currency STRING DEFAULT 'USD',
    status STRING, -- 'pending', 'completed', 'refunded', 'cancelled'
    channel STRING, -- 'web', 'mobile', 'pos'
    _loaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP()
)
OPTIONS (
    description = 'Order header records. One row per order with totals and status.',
    labels = [("layer", "physical"), ("domain", "orders"), ("financial", "true")]
);

-- raw_order_items
-- Order line items. Multiple rows per order.
CREATE TABLE IF NOT EXISTS demo_raw.raw_order_items (
    order_item_id STRING NOT NULL,
    order_id STRING NOT NULL,
    product_id STRING NOT NULL,
    quantity INT64,
    unit_price NUMERIC,
    discount_amount NUMERIC DEFAULT 0,
    _loaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP()
)
OPTIONS (
    description = 'Order line items. Multiple rows per order with product details.',
    labels = [("layer", "physical"), ("domain", "orders")]
);

-- raw_products
-- Product catalog. Master list of all products.
CREATE TABLE IF NOT EXISTS demo_raw.raw_products (
    product_id STRING NOT NULL,
    name STRING,
    description STRING,
    price NUMERIC,
    cost NUMERIC,
    sku STRING,
    is_active BOOL DEFAULT TRUE,
    created_at TIMESTAMP,
    _loaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP()
)
OPTIONS (
    description = 'Product catalog. Master list of all products with pricing and inventory.',
    labels = [("layer", "physical"), ("domain", "product")]
);

-- raw_payments
-- Payment transactions. Includes both order and subscription payments.
CREATE TABLE IF NOT EXISTS demo_raw.raw_payments (
    payment_id STRING NOT NULL,
    order_id STRING,
    subscription_id STRING, -- NULL for one-time orders
    amount NUMERIC,
    currency STRING DEFAULT 'USD',
    payment_method STRING, -- 'card', 'paypal', 'bank'
    payment_date TIMESTAMP,
    status STRING, -- 'success', 'failed', 'refunded'
    _loaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP()
)
OPTIONS (
    description = 'Payment transactions. Includes both order and subscription payments. Key table for revenue analysis.',
    labels = [("layer", "physical"), ("domain", "finance"), ("financial", "true")]
);

-- ============================================================================
-- 2. SUBSCRIPTION TABLES (with non-obvious naming)
-- ============================================================================

-- raw_subscriptions
-- Active and historical subscriptions.
CREATE TABLE IF NOT EXISTS demo_raw.raw_subscriptions (
    subscription_id STRING NOT NULL,
    customer_id STRING NOT NULL,
    plan_id STRING NOT NULL,
    status STRING, -- 'active', 'paused', 'cancelled', 'expired'
    started_at TIMESTAMP,
    current_period_start TIMESTAMP,
    current_period_end TIMESTAMP,
    cancelled_at TIMESTAMP,
    _loaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP()
)
OPTIONS (
    description = 'Active and historical subscriptions. Links customers to subscription plans.',
    labels = [("layer", "physical"), ("domain", "subscription")]
);

-- tbl_sub_evt (NON-OBVIOUS NAMING)
-- Subscription lifecycle events. Critical for churn analysis.
CREATE TABLE IF NOT EXISTS demo_raw.tbl_sub_evt (
    event_id STRING NOT NULL,
    subscription_id STRING NOT NULL,
    event_type STRING, -- 'created', 'activated', 'paused', 'resumed', 'cancelled', 'expired'
    event_timestamp TIMESTAMP,
    reason STRING, -- for cancellations: 'price', 'unused', 'competitor', 'support'
    _loaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP()
)
OPTIONS (
    description = 'Subscription lifecycle events. Critical for churn analysis and customer journey tracking.',
    labels = [("layer", "physical"), ("domain", "subscription"), ("naming", "abbreviated")]
);

-- raw_plans
-- Subscription plan definitions.
CREATE TABLE IF NOT EXISTS demo_raw.raw_plans (
    plan_id STRING NOT NULL,
    name STRING,
    price_monthly NUMERIC,
    price_annual NUMERIC,
    features STRING, -- JSON array of features
    is_active BOOL DEFAULT TRUE,
    _loaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP()
)
OPTIONS (
    description = 'Subscription plan definitions with pricing tiers.',
    labels = [("layer", "physical"), ("domain", "subscription")]
);

-- ============================================================================
-- 3. SUPPORT TABLES (with non-obvious naming)
-- ============================================================================

-- raw_tickets
-- Customer support tickets.
CREATE TABLE IF NOT EXISTS demo_raw.raw_tickets (
    ticket_id STRING NOT NULL,
    customer_id STRING NOT NULL,
    subject STRING,
    category STRING, -- 'billing', 'technical', 'general', 'cancellation'
    priority STRING, -- 'low', 'medium', 'high', 'urgent'
    status STRING, -- 'open', 'pending', 'resolved', 'closed'
    created_at TIMESTAMP,
    resolved_at TIMESTAMP,
    satisfaction_rating INT64, -- 1-5
    _loaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP()
)
OPTIONS (
    description = 'Customer support tickets. Important for customer health scoring.',
    labels = [("layer", "physical"), ("domain", "support")]
);

-- tbl_ticket_ev (NON-OBVIOUS NAMING)
-- Ticket event log. Tracks full ticket lifecycle.
CREATE TABLE IF NOT EXISTS demo_raw.tbl_ticket_ev (
    event_id STRING NOT NULL,
    ticket_id STRING NOT NULL,
    event_type STRING, -- 'created', 'assigned', 'updated', 'resolved', 'reopened'
    event_timestamp TIMESTAMP,
    agent_id STRING,
    notes STRING,
    _loaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP()
)
OPTIONS (
    description = 'Ticket event log. Tracks full ticket lifecycle for resolution time analysis.',
    labels = [("layer", "physical"), ("domain", "support"), ("naming", "abbreviated")]
);

-- raw_nps_responses
-- NPS survey responses. Score 0-10.
CREATE TABLE IF NOT EXISTS demo_raw.raw_nps_responses (
    response_id STRING NOT NULL,
    customer_id STRING NOT NULL,
    score INT64, -- 0-10
    feedback STRING,
    survey_date TIMESTAMP,
    _loaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP()
)
OPTIONS (
    description = 'NPS survey responses. Score 0-10 with optional feedback.',
    labels = [("layer", "physical"), ("domain", "support")]
);

-- ============================================================================
-- 4. BRIDGE/CROSSREF TABLES (NON-OBVIOUS NAMING)
-- ============================================================================

-- xref_p2c (product to category)
-- Product to category mapping. Products can have multiple categories.
CREATE TABLE IF NOT EXISTS demo_raw.xref_p2c (
    product_id STRING NOT NULL,
    category_id STRING NOT NULL,
    is_primary BOOL DEFAULT FALSE,
    _loaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP()
)
OPTIONS (
    description = 'Product to category mapping. Products can belong to multiple categories. is_primary indicates main category.',
    labels = [("layer", "physical"), ("domain", "product"), ("naming", "abbreviated"), ("table_type", "bridge")]
);

-- xref_cust_seg (customer to segment)
-- Customer segment assignments. Updated by ML pipeline.
CREATE TABLE IF NOT EXISTS demo_raw.xref_cust_seg (
    customer_id STRING NOT NULL,
    segment_id STRING NOT NULL,
    assigned_at TIMESTAMP,
    confidence_score FLOAT64, -- ML model confidence
    _loaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP()
)
OPTIONS (
    description = 'Customer segment assignments. Updated by ML pipeline with confidence scores.',
    labels = [("layer", "physical"), ("domain", "customer"), ("naming", "abbreviated"), ("table_type", "bridge")]
);

-- xref_sub_plan (subscription plan changes)
-- Subscription plan history. Tracks upgrades/downgrades.
CREATE TABLE IF NOT EXISTS demo_raw.xref_sub_plan (
    subscription_id STRING NOT NULL,
    plan_id STRING NOT NULL,
    effective_from TIMESTAMP,
    effective_to TIMESTAMP,
    change_reason STRING, -- 'upgrade', 'downgrade', 'initial'
    _loaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP()
)
OPTIONS (
    description = 'Subscription plan history. Tracks upgrades/downgrades over time.',
    labels = [("layer", "physical"), ("domain", "subscription"), ("naming", "abbreviated"), ("table_type", "bridge")]
);

-- ============================================================================
-- 5. LOOKUP TABLES
-- ============================================================================

-- lkp_categories
-- Product category hierarchy.
CREATE TABLE IF NOT EXISTS demo_raw.lkp_categories (
    category_id STRING NOT NULL,
    name STRING,
    parent_category_id STRING, -- hierarchical
    level INT64, -- 1=top, 2=mid, 3=leaf
    _loaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP()
)
OPTIONS (
    description = 'Product category hierarchy. Supports multi-level categorization.',
    labels = [("layer", "physical"), ("domain", "product"), ("table_type", "lookup")]
);

-- lkp_countries
-- Country reference data.
CREATE TABLE IF NOT EXISTS demo_raw.lkp_countries (
    country_code STRING NOT NULL,
    country_name STRING,
    region STRING,
    currency STRING,
    _loaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP()
)
OPTIONS (
    description = 'Country reference data with regional groupings.',
    labels = [("layer", "physical"), ("domain", "reference"), ("table_type", "lookup")]
);

-- lkp_segments
-- Customer segment definitions.
CREATE TABLE IF NOT EXISTS demo_raw.lkp_segments (
    segment_id STRING NOT NULL,
    segment_name STRING,
    description STRING,
    criteria STRING, -- JSON of segment rules
    _loaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP()
)
OPTIONS (
    description = 'Customer segment definitions with segmentation criteria.',
    labels = [("layer", "physical"), ("domain", "customer"), ("table_type", "lookup")]
);

-- ============================================================================
-- 6. RED HERRING TABLES (Deprecated/Internal)
-- ============================================================================

-- dm_ltv_calc_v2 (RED HERRING - deprecated calculation)
-- DEPRECATED: Old LTV calculation. Use int_cust_ltv instead.
CREATE TABLE IF NOT EXISTS demo_raw.dm_ltv_calc_v2 (
    customer_id STRING NOT NULL,
    calculated_ltv NUMERIC,
    calculation_date DATE,
    formula_version STRING DEFAULT 'v2_deprecated',
    _loaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP()
)
OPTIONS (
    description = 'DEPRECATED: Old LTV calculation from 2024. Do not use for new analysis. Use int_cust_ltv in dbt marts instead.',
    labels = [("layer", "physical"), ("status", "deprecated"), ("warning", "do_not_use")]
);

-- tmp_cust_bkup (RED HERRING - backup table)
-- INTERNAL: Customer backup from 2024-06. Not for analysis.
CREATE TABLE IF NOT EXISTS demo_raw.tmp_cust_bkup (
    customer_id STRING NOT NULL,
    email STRING,
    name STRING,
    backup_date DATE,
    _loaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP()
)
OPTIONS (
    description = 'INTERNAL: Customer backup from 2024-06. Historical snapshot only. Not for production analysis.',
    labels = [("layer", "physical"), ("status", "internal"), ("warning", "backup_only")]
);

-- raw_customers_archive (RED HERRING - archived data)
-- Archived customers (deleted accounts). Historical only.
CREATE TABLE IF NOT EXISTS demo_raw.raw_customers_archive (
    customer_id STRING NOT NULL,
    email STRING,
    name STRING,
    archived_at TIMESTAMP,
    archive_reason STRING,
    _loaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP()
)
OPTIONS (
    description = 'Archived customers (deleted accounts). Historical only, not for active customer analysis.',
    labels = [("layer", "physical"), ("status", "archived")]
);

-- ============================================================================
-- SUMMARY
-- ============================================================================
-- Total tables: 21
--   - Raw Transactional: 5 (raw_customers, raw_orders, raw_order_items, raw_products, raw_payments)
--   - Subscription: 3 (raw_subscriptions, tbl_sub_evt, raw_plans)
--   - Support: 3 (raw_tickets, tbl_ticket_ev, raw_nps_responses)
--   - Bridge/Crossref: 3 (xref_p2c, xref_cust_seg, xref_sub_plan)
--   - Lookup: 3 (lkp_categories, lkp_countries, lkp_segments)
--   - Red Herrings: 3 (dm_ltv_calc_v2, tmp_cust_bkup, raw_customers_archive)
--
-- Non-obvious naming: 6 tables (29%)
--   - tbl_sub_evt, tbl_ticket_ev
--   - xref_p2c, xref_cust_seg, xref_sub_plan
--   - dm_ltv_calc_v2
-- ============================================================================
