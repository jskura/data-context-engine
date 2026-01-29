/**
 * Consolidated Mock Data for Context Engine Demos
 *
 * This module serves as the single source of truth for all demo mock data.
 * It consolidates schema definitions, glossary terms, role defaults, and graph data.
 *
 * Usage:
 *   import { MOCK_DATA, getRoleDefault, disambiguateTerm } from './shared/mock-data.js';
 */

// =============================================================================
// Schema Definitions (Physical Layer)
// =============================================================================

export const TABLES = [
  {
    id: 'customers',
    name: 'customers',
    schema: 'demo_raw',
    layer: 'physical',
    description: 'Core customer master data including demographics and acquisition details',
    rows: 15420,
    sizeBytes: 2456000,
    lastUpdated: '2026-01-29T08:30:00Z',
    freshnessHours: 4,
    qualityScore: 95,
    queryCountWeek: 342,
    columns: [
      { name: 'customer_id', type: 'STRING', isPrimaryKey: true, isPII: false, description: 'Unique customer identifier' },
      { name: 'email', type: 'STRING', isPrimaryKey: false, isPII: true, description: 'Customer email address' },
      { name: 'name', type: 'STRING', isPrimaryKey: false, isPII: true, description: 'Full customer name' },
      { name: 'segment', type: 'STRING', isPrimaryKey: false, isPII: false, description: 'Customer segment (SMB/Enterprise)' },
      { name: 'industry', type: 'STRING', isPrimaryKey: false, isPII: false, description: 'Customer industry vertical' },
      { name: 'region', type: 'STRING', isPrimaryKey: false, isPII: false, description: 'Geographic region' },
      { name: 'acquisition_date', type: 'DATE', isPrimaryKey: false, isPII: false, description: 'Date customer was acquired' },
      { name: 'acquisition_channel', type: 'STRING', isPrimaryKey: false, isPII: false, description: 'Marketing channel of acquisition' },
      { name: 'lifetime_value', type: 'FLOAT64', isPrimaryKey: false, isPII: false, description: 'Calculated customer LTV' },
      { name: 'created_at', type: 'TIMESTAMP', isPrimaryKey: false, isPII: false, description: 'Record creation timestamp' }
    ],
    tags: ['master-data', 'customer-360']
  },
  {
    id: 'orders',
    name: 'orders',
    schema: 'demo_raw',
    layer: 'physical',
    description: 'Transactional order data with financial details',
    rows: 128750,
    sizeBytes: 15680000,
    lastUpdated: '2026-01-29T09:00:00Z',
    freshnessHours: 1,
    qualityScore: 98,
    queryCountWeek: 891,
    columns: [
      { name: 'order_id', type: 'STRING', isPrimaryKey: true, isPII: false, description: 'Unique order identifier' },
      { name: 'customer_id', type: 'STRING', isPrimaryKey: false, isPII: false, description: 'Foreign key to customers' },
      { name: 'order_date', type: 'DATE', isPrimaryKey: false, isPII: false, description: 'Date order was placed' },
      { name: 'gross_amount', type: 'FLOAT64', isPrimaryKey: false, isPII: false, description: 'Order total before discounts' },
      { name: 'discount_amount', type: 'FLOAT64', isPrimaryKey: false, isPII: false, description: 'Discount applied' },
      { name: 'net_amount', type: 'FLOAT64', isPrimaryKey: false, isPII: false, description: 'Order total after discounts' },
      { name: 'status', type: 'STRING', isPrimaryKey: false, isPII: false, description: 'Order status (pending/completed/cancelled)' },
      { name: 'product_id', type: 'STRING', isPrimaryKey: false, isPII: false, description: 'Foreign key to products' },
      { name: 'quantity', type: 'INT64', isPrimaryKey: false, isPII: false, description: 'Number of units ordered' },
      { name: 'created_at', type: 'TIMESTAMP', isPrimaryKey: false, isPII: false, description: 'Record creation timestamp' }
    ],
    tags: ['transactional', 'revenue']
  },
  {
    id: 'products',
    name: 'products',
    schema: 'demo_raw',
    layer: 'physical',
    description: 'Product catalog with pricing and category information',
    rows: 1250,
    sizeBytes: 256000,
    lastUpdated: '2026-01-28T15:00:00Z',
    freshnessHours: 24,
    qualityScore: 99,
    queryCountWeek: 156,
    columns: [
      { name: 'product_id', type: 'STRING', isPrimaryKey: true, isPII: false, description: 'Unique product identifier' },
      { name: 'name', type: 'STRING', isPrimaryKey: false, isPII: false, description: 'Product name' },
      { name: 'category', type: 'STRING', isPrimaryKey: false, isPII: false, description: 'Product category' },
      { name: 'subcategory', type: 'STRING', isPrimaryKey: false, isPII: false, description: 'Product subcategory' },
      { name: 'price', type: 'FLOAT64', isPrimaryKey: false, isPII: false, description: 'List price' },
      { name: 'cost', type: 'FLOAT64', isPrimaryKey: false, isPII: false, description: 'Unit cost' },
      { name: 'margin_percent', type: 'FLOAT64', isPrimaryKey: false, isPII: false, description: 'Gross margin percentage' },
      { name: 'is_active', type: 'BOOLEAN', isPrimaryKey: false, isPII: false, description: 'Whether product is currently sold' }
    ],
    tags: ['master-data', 'catalog']
  },
  {
    id: 'subscriptions',
    name: 'subscriptions',
    schema: 'demo_raw',
    layer: 'physical',
    description: 'Subscription data for recurring revenue tracking',
    rows: 8420,
    sizeBytes: 1024000,
    lastUpdated: '2026-01-29T06:00:00Z',
    freshnessHours: 6,
    qualityScore: 96,
    queryCountWeek: 423,
    columns: [
      { name: 'subscription_id', type: 'STRING', isPrimaryKey: true, isPII: false, description: 'Unique subscription identifier' },
      { name: 'customer_id', type: 'STRING', isPrimaryKey: false, isPII: false, description: 'Foreign key to customers' },
      { name: 'plan_name', type: 'STRING', isPrimaryKey: false, isPII: false, description: 'Subscription plan (Free/Pro/Enterprise)' },
      { name: 'mrr', type: 'FLOAT64', isPrimaryKey: false, isPII: false, description: 'Monthly recurring revenue' },
      { name: 'arr', type: 'FLOAT64', isPrimaryKey: false, isPII: false, description: 'Annual recurring revenue' },
      { name: 'start_date', type: 'DATE', isPrimaryKey: false, isPII: false, description: 'Subscription start date' },
      { name: 'end_date', type: 'DATE', isPrimaryKey: false, isPII: false, description: 'Subscription end date (null if active)' },
      { name: 'status', type: 'STRING', isPrimaryKey: false, isPII: false, description: 'Status (active/churned/paused)' },
      { name: 'billing_cycle', type: 'STRING', isPrimaryKey: false, isPII: false, description: 'Monthly/Annual billing' }
    ],
    tags: ['recurring-revenue', 'saas-metrics']
  },
  {
    id: 'user_activity',
    name: 'user_activity',
    schema: 'demo_raw',
    layer: 'physical',
    description: 'User engagement and activity tracking events',
    rows: 2450000,
    sizeBytes: 384000000,
    lastUpdated: '2026-01-29T09:15:00Z',
    freshnessHours: 0.5,
    qualityScore: 92,
    queryCountWeek: 267,
    columns: [
      { name: 'event_id', type: 'STRING', isPrimaryKey: true, isPII: false, description: 'Unique event identifier' },
      { name: 'user_id', type: 'STRING', isPrimaryKey: false, isPII: false, description: 'User performing action' },
      { name: 'customer_id', type: 'STRING', isPrimaryKey: false, isPII: false, description: 'Associated customer' },
      { name: 'event_type', type: 'STRING', isPrimaryKey: false, isPII: false, description: 'Type of activity (login/feature_use/etc)' },
      { name: 'event_timestamp', type: 'TIMESTAMP', isPrimaryKey: false, isPII: false, description: 'When event occurred' },
      { name: 'feature_name', type: 'STRING', isPrimaryKey: false, isPII: false, description: 'Feature being used' },
      { name: 'session_id', type: 'STRING', isPrimaryKey: false, isPII: false, description: 'Session identifier' },
      { name: 'duration_seconds', type: 'INT64', isPrimaryKey: false, isPII: false, description: 'Duration of activity' }
    ],
    tags: ['behavioral', 'product-analytics']
  },
  {
    id: 'support_tickets',
    name: 'support_tickets',
    schema: 'demo_raw',
    layer: 'physical',
    description: 'Customer support ticket data',
    rows: 45200,
    sizeBytes: 8960000,
    lastUpdated: '2026-01-29T08:45:00Z',
    freshnessHours: 2,
    qualityScore: 94,
    queryCountWeek: 189,
    columns: [
      { name: 'ticket_id', type: 'STRING', isPrimaryKey: true, isPII: false, description: 'Unique ticket identifier' },
      { name: 'customer_id', type: 'STRING', isPrimaryKey: false, isPII: false, description: 'Customer who submitted' },
      { name: 'subject', type: 'STRING', isPrimaryKey: false, isPII: false, description: 'Ticket subject line' },
      { name: 'priority', type: 'STRING', isPrimaryKey: false, isPII: false, description: 'Priority level (low/medium/high/urgent)' },
      { name: 'status', type: 'STRING', isPrimaryKey: false, isPII: false, description: 'Ticket status' },
      { name: 'created_at', type: 'TIMESTAMP', isPrimaryKey: false, isPII: false, description: 'Ticket creation time' },
      { name: 'resolved_at', type: 'TIMESTAMP', isPrimaryKey: false, isPII: false, description: 'Resolution time' },
      { name: 'first_response_minutes', type: 'INT64', isPrimaryKey: false, isPII: false, description: 'Time to first response' },
      { name: 'csat_score', type: 'INT64', isPrimaryKey: false, isPII: false, description: 'Customer satisfaction score (1-5)' }
    ],
    tags: ['support', 'customer-success']
  }
];

// =============================================================================
// Foreign Key Relationships
// =============================================================================

export const FOREIGN_KEYS = [
  { from: 'orders.customer_id', to: 'customers.customer_id', confidence: 0.99, joinType: 'INNER' },
  { from: 'orders.product_id', to: 'products.product_id', confidence: 0.99, joinType: 'INNER' },
  { from: 'subscriptions.customer_id', to: 'customers.customer_id', confidence: 0.99, joinType: 'INNER' },
  { from: 'user_activity.customer_id', to: 'customers.customer_id', confidence: 0.95, joinType: 'LEFT' },
  { from: 'support_tickets.customer_id', to: 'customers.customer_id', confidence: 0.98, joinType: 'INNER' }
];

// =============================================================================
// dbt Models (Logical Layer)
// =============================================================================

export const DBT_MODELS = [
  {
    id: 'stg_customers',
    name: 'stg_customers',
    layer: 'logical',
    modelType: 'staging',
    description: 'Staged customer data with cleaned fields and standardized formats',
    materialization: 'view',
    schema: 'demo_staging',
    upstreamTables: ['customers'],
    tags: ['staging', 'customer-360']
  },
  {
    id: 'stg_orders',
    name: 'stg_orders',
    layer: 'logical',
    modelType: 'staging',
    description: 'Staged orders with validated amounts and status normalization',
    materialization: 'view',
    schema: 'demo_staging',
    upstreamTables: ['orders'],
    tags: ['staging', 'revenue']
  },
  {
    id: 'fct_revenue',
    name: 'fct_revenue',
    layer: 'logical',
    modelType: 'fact',
    description: 'Fact table containing all revenue transactions with calculated metrics',
    materialization: 'table',
    schema: 'demo_mart',
    upstreamTables: ['stg_orders', 'stg_customers'],
    tags: ['fact', 'revenue', 'finance']
  },
  {
    id: 'dim_customers',
    name: 'dim_customers',
    layer: 'logical',
    modelType: 'dimension',
    description: 'Customer dimension with enriched attributes and calculated segments',
    materialization: 'table',
    schema: 'demo_mart',
    upstreamTables: ['stg_customers', 'subscriptions'],
    tags: ['dimension', 'customer-360']
  },
  {
    id: 'fct_arr',
    name: 'fct_arr',
    layer: 'logical',
    modelType: 'fact',
    description: 'Annual recurring revenue fact table with MRR/ARR calculations',
    materialization: 'table',
    schema: 'demo_mart',
    upstreamTables: ['subscriptions', 'dim_customers'],
    tags: ['fact', 'recurring-revenue', 'saas-metrics']
  }
];

// =============================================================================
// Semantic Layer (Metrics & Dimensions)
// =============================================================================

export const METRICS = [
  {
    id: 'metric_total_revenue',
    name: 'Total Revenue',
    layer: 'semantic',
    metricType: 'sum',
    description: 'Sum of all completed order revenue',
    expression: 'SUM(net_amount)',
    baseTable: 'fct_revenue',
    filters: ["status = 'completed'"],
    tags: ['kpi', 'revenue']
  },
  {
    id: 'metric_arr',
    name: 'ARR',
    layer: 'semantic',
    metricType: 'sum',
    description: 'Annual Recurring Revenue from active subscriptions',
    expression: 'SUM(arr)',
    baseTable: 'fct_arr',
    filters: ["status = 'active'"],
    tags: ['kpi', 'saas-metrics']
  },
  {
    id: 'metric_customer_count',
    name: 'Customer Count',
    layer: 'semantic',
    metricType: 'count_distinct',
    description: 'Distinct count of customers',
    expression: 'COUNT(DISTINCT customer_id)',
    baseTable: 'dim_customers',
    filters: [],
    tags: ['kpi', 'customer']
  },
  {
    id: 'metric_avg_order_value',
    name: 'Average Order Value',
    layer: 'semantic',
    metricType: 'average',
    description: 'Average revenue per order',
    expression: 'AVG(net_amount)',
    baseTable: 'fct_revenue',
    filters: ["status = 'completed'"],
    tags: ['kpi', 'revenue']
  }
];

// =============================================================================
// Business Glossary Terms (with Disambiguation)
// =============================================================================

export const GLOSSARY_TERMS = {
  revenue: {
    term: 'revenue',
    category: 'financial',
    description: 'Monetary income from business operations',
    disambiguationRequired: true,
    disambiguationQuestion: 'Which type of revenue?',
    interpretations: [
      {
        id: 'gross_revenue',
        label: 'Gross Revenue',
        description: 'Total revenue before any deductions',
        table: 'orders',
        column: 'gross_amount',
        sqlExpression: 'SUM(gross_amount)',
        preferredByRoles: []
      },
      {
        id: 'net_revenue',
        label: 'Net Revenue',
        description: 'Revenue after discounts and returns',
        table: 'orders',
        column: 'net_amount',
        sqlExpression: 'SUM(net_amount)',
        preferredByRoles: []
      },
      {
        id: 'recognized_revenue',
        label: 'Recognized Revenue',
        description: 'Revenue recognized per GAAP accounting standards',
        table: 'fct_revenue',
        column: 'recognized_amount',
        sqlExpression: 'SUM(recognized_amount)',
        preferredByRoles: ['FINANCE']
      },
      {
        id: 'arr',
        label: 'ARR (Annual Recurring Revenue)',
        description: 'Annualized recurring revenue from subscriptions',
        table: 'subscriptions',
        column: 'arr',
        sqlExpression: 'SUM(arr)',
        preferredByRoles: ['SALES']
      },
      {
        id: 'mrr',
        label: 'MRR (Monthly Recurring Revenue)',
        description: 'Monthly recurring revenue from subscriptions',
        table: 'subscriptions',
        column: 'mrr',
        sqlExpression: 'SUM(mrr)',
        preferredByRoles: ['SALES']
      }
    ]
  },
  customer: {
    term: 'customer',
    category: 'customer',
    description: 'Entity that purchases products or services',
    disambiguationRequired: true,
    disambiguationQuestion: 'How do you define customer?',
    interpretations: [
      {
        id: 'billing_account',
        label: 'Billing Account',
        description: 'Entity that receives invoices and makes payments',
        table: 'customers',
        column: 'customer_id',
        sqlExpression: 'COUNT(DISTINCT customer_id)',
        preferredByRoles: ['FINANCE', 'OPERATIONS']
      },
      {
        id: 'organization',
        label: 'Organization',
        description: 'Parent company (may have multiple billing accounts)',
        table: 'customers',
        column: 'customer_id',
        sqlExpression: 'COUNT(DISTINCT customer_id)',
        preferredByRoles: ['SALES']
      },
      {
        id: 'user',
        label: 'User',
        description: 'Individual user or seat',
        table: 'user_activity',
        column: 'user_id',
        sqlExpression: 'COUNT(DISTINCT user_id)',
        preferredByRoles: ['PRODUCT']
      },
      {
        id: 'active_subscriber',
        label: 'Active Subscriber',
        description: 'Customer with active paid subscription',
        table: 'subscriptions',
        column: 'customer_id',
        sqlExpression: "COUNT(DISTINCT CASE WHEN status = 'active' THEN customer_id END)",
        preferredByRoles: ['SALES', 'FINANCE']
      }
    ]
  },
  active: {
    term: 'active',
    category: 'customer',
    description: 'Engaged or current status',
    disambiguationRequired: true,
    disambiguationQuestion: 'What makes a customer active?',
    interpretations: [
      {
        id: 'has_active_subscription',
        label: 'Has Active Subscription',
        description: 'Currently has paid subscription',
        table: 'subscriptions',
        column: 'status',
        sqlExpression: "status = 'active'",
        preferredByRoles: ['SALES', 'FINANCE']
      },
      {
        id: 'recent_login_30d',
        label: 'Recent Login (30 days)',
        description: 'Logged in within the last 30 days',
        table: 'user_activity',
        column: 'event_timestamp',
        sqlExpression: "MAX(event_timestamp) >= CURRENT_DATE - INTERVAL '30 days'",
        preferredByRoles: ['PRODUCT']
      },
      {
        id: 'recent_purchase_90d',
        label: 'Recent Purchase (90 days)',
        description: 'Made a purchase in the last 90 days',
        table: 'orders',
        column: 'order_date',
        sqlExpression: "MAX(order_date) >= CURRENT_DATE - INTERVAL '90 days'",
        preferredByRoles: ['SALES']
      }
    ]
  },
  churn: {
    term: 'churn',
    category: 'customer',
    description: 'Customer attrition or loss',
    disambiguationRequired: true,
    disambiguationQuestion: 'How to measure churn?',
    interpretations: [
      {
        id: 'logo_churn',
        label: 'Logo Churn',
        description: 'Percentage of customers who cancelled',
        table: null,
        column: null,
        sqlExpression: 'COUNT(churned_customers) / COUNT(total_customers)',
        preferredByRoles: ['SALES']
      },
      {
        id: 'revenue_churn',
        label: 'Revenue Churn',
        description: 'Percentage of revenue lost from cancellations',
        table: null,
        column: null,
        sqlExpression: 'SUM(churned_mrr) / SUM(beginning_mrr)',
        preferredByRoles: ['FINANCE']
      },
      {
        id: 'user_churn',
        label: 'User Churn',
        description: 'Percentage of users who stopped using the product',
        table: null,
        column: null,
        sqlExpression: 'COUNT(inactive_users) / COUNT(total_users)',
        preferredByRoles: ['PRODUCT']
      }
    ]
  },
  margin: {
    term: 'margin',
    category: 'financial',
    description: 'Profitability metric showing profit as percentage of revenue',
    disambiguationRequired: true,
    disambiguationQuestion: 'Which margin calculation?',
    interpretations: [
      {
        id: 'gross_margin',
        label: 'Gross Margin',
        description: 'Revenue minus COGS, as percentage',
        table: null,
        column: null,
        sqlExpression: '(SUM(revenue) - SUM(cogs)) / SUM(revenue)',
        preferredByRoles: ['SALES']
      },
      {
        id: 'net_margin',
        label: 'Net Margin',
        description: 'Net income as percentage of revenue',
        table: null,
        column: null,
        sqlExpression: 'SUM(net_income) / SUM(revenue)',
        preferredByRoles: ['FINANCE']
      },
      {
        id: 'contribution_margin',
        label: 'Contribution Margin',
        description: 'Revenue minus variable costs',
        table: null,
        column: null,
        sqlExpression: '(SUM(revenue) - SUM(variable_costs)) / SUM(revenue)',
        preferredByRoles: ['FINANCE']
      }
    ]
  },
  segment: {
    term: 'segment',
    category: 'customer',
    description: 'Grouping of customers by characteristics',
    disambiguationRequired: true,
    disambiguationQuestion: 'Which segmentation?',
    interpretations: [
      {
        id: 'segment_by_size',
        label: 'By Size (SMB/Enterprise)',
        description: 'Segment by company size',
        table: 'customers',
        column: 'segment',
        sqlExpression: 'GROUP BY segment',
        preferredByRoles: ['SALES']
      },
      {
        id: 'segment_by_industry',
        label: 'By Industry',
        description: 'Segment by industry vertical',
        table: 'customers',
        column: 'industry',
        sqlExpression: 'GROUP BY industry',
        preferredByRoles: ['SALES']
      },
      {
        id: 'segment_by_region',
        label: 'By Geography',
        description: 'Segment by region',
        table: 'customers',
        column: 'region',
        sqlExpression: 'GROUP BY region',
        preferredByRoles: ['SALES']
      }
    ]
  },
  growth: {
    term: 'growth',
    category: 'financial',
    description: 'Rate of increase in a metric over time',
    disambiguationRequired: true,
    disambiguationQuestion: "What metric's growth?",
    interpretations: [
      {
        id: 'revenue_growth',
        label: 'Revenue Growth',
        description: 'Period-over-period revenue growth rate',
        table: null,
        column: null,
        sqlExpression: '(current_revenue - prior_revenue) / prior_revenue',
        preferredByRoles: ['FINANCE', 'SALES']
      },
      {
        id: 'customer_growth',
        label: 'Customer Growth',
        description: 'Period-over-period customer count growth',
        table: null,
        column: null,
        sqlExpression: '(current_customers - prior_customers) / prior_customers',
        preferredByRoles: ['SALES']
      },
      {
        id: 'arr_growth',
        label: 'ARR Growth',
        description: 'Period-over-period ARR growth rate',
        table: null,
        column: null,
        sqlExpression: '(current_arr - prior_arr) / prior_arr',
        preferredByRoles: ['SALES', 'FINANCE']
      }
    ]
  },
  top: {
    term: 'top',
    category: 'operational',
    description: 'Ranking of items by a metric',
    disambiguationRequired: true,
    disambiguationQuestion: 'Top by what measure?',
    interpretations: [
      {
        id: 'top_by_revenue',
        label: 'By Revenue',
        description: 'Ranked by total revenue generated',
        table: null,
        column: null,
        sqlExpression: 'ORDER BY SUM(net_amount) DESC',
        preferredByRoles: ['SALES', 'FINANCE']
      },
      {
        id: 'top_by_quantity',
        label: 'By Quantity',
        description: 'Ranked by number of units/orders',
        table: null,
        column: null,
        sqlExpression: 'ORDER BY COUNT(*) DESC',
        preferredByRoles: ['OPERATIONS']
      },
      {
        id: 'top_by_growth',
        label: 'By Growth Rate',
        description: 'Ranked by growth percentage',
        table: null,
        column: null,
        sqlExpression: 'ORDER BY growth_rate DESC',
        preferredByRoles: ['FINANCE']
      }
    ]
  }
};

// =============================================================================
// Role Defaults
// =============================================================================

export const ROLE_DEFAULTS = {
  FINANCE: {
    name: 'Finance',
    description: 'Finance, Accounting, FP&A, and Treasury teams',
    defaultInterpretations: {
      revenue: 'recognized_revenue',
      customer: 'billing_account',
      margin: 'net_margin',
      growth: 'revenue_growth',
      churn: 'revenue_churn',
      active: 'has_active_subscription'
    },
    preferredMetrics: ['ARR', 'MRR', 'gross_margin', 'net_margin', 'burn_rate', 'runway'],
    preferredTimePeriod: 'fiscal_quarter',
    color: '#22d3ee' // Cyan
  },
  SALES: {
    name: 'Sales',
    description: 'Sales, Business Development, and Revenue teams',
    defaultInterpretations: {
      revenue: 'arr',
      customer: 'organization',
      margin: 'gross_margin',
      growth: 'arr_growth',
      churn: 'logo_churn',
      active: 'has_active_subscription'
    },
    preferredMetrics: ['ARR', 'bookings', 'pipeline', 'win_rate', 'ACV', 'new_logos'],
    preferredTimePeriod: 'calendar_quarter',
    color: '#a78bfa' // Purple
  },
  PRODUCT: {
    name: 'Product',
    description: 'Product Management and Engineering teams',
    defaultInterpretations: {
      customer: 'user',
      active: 'recent_login_30d',
      churn: 'user_churn',
      growth: 'customer_growth'
    },
    preferredMetrics: ['DAU', 'MAU', 'retention', 'feature_adoption', 'session_duration'],
    preferredTimePeriod: 'week',
    color: '#34d399' // Green
  },
  OPERATIONS: {
    name: 'Operations',
    description: 'Operations, Support, and Customer Success teams',
    defaultInterpretations: {
      customer: 'billing_account',
      active: 'has_active_subscription',
      churn: 'revenue_churn'
    },
    preferredMetrics: ['CSAT', 'NPS', 'resolution_time', 'ticket_volume', 'SLA_compliance'],
    preferredTimePeriod: 'month',
    color: '#f472b6' // Pink
  }
};

// =============================================================================
// Graph Data for Walkthrough Visualization
// =============================================================================

export const GRAPH_NODES = [
  // Physical Layer (Blue)
  { id: 'customers', label: 'customers', layer: 'physical', nodeType: 'table', accentColor: '#22d3ee' },
  { id: 'orders', label: 'orders', layer: 'physical', nodeType: 'table', accentColor: '#22d3ee' },
  { id: 'products', label: 'products', layer: 'physical', nodeType: 'table', accentColor: '#22d3ee' },
  { id: 'subscriptions', label: 'subscriptions', layer: 'physical', nodeType: 'table', accentColor: '#22d3ee' },
  { id: 'user_activity', label: 'user_activity', layer: 'physical', nodeType: 'table', accentColor: '#22d3ee' },
  { id: 'support_tickets', label: 'support_tickets', layer: 'physical', nodeType: 'table', accentColor: '#22d3ee' },

  // Logical Layer (Pink/Purple)
  { id: 'stg_customers', label: 'stg_customers', layer: 'logical', nodeType: 'model', accentColor: '#f472b6' },
  { id: 'stg_orders', label: 'stg_orders', layer: 'logical', nodeType: 'model', accentColor: '#f472b6' },
  { id: 'fct_revenue', label: 'fct_revenue', layer: 'logical', nodeType: 'model', accentColor: '#f472b6' },
  { id: 'dim_customers', label: 'dim_customers', layer: 'logical', nodeType: 'model', accentColor: '#f472b6' },
  { id: 'fct_arr', label: 'fct_arr', layer: 'logical', nodeType: 'model', accentColor: '#f472b6' },

  // Semantic Layer (Purple)
  { id: 'metric_total_revenue', label: 'Total Revenue', layer: 'semantic', nodeType: 'metric', accentColor: '#a78bfa' },
  { id: 'metric_arr', label: 'ARR', layer: 'semantic', nodeType: 'metric', accentColor: '#a78bfa' },
  { id: 'metric_customer_count', label: 'Customer Count', layer: 'semantic', nodeType: 'metric', accentColor: '#a78bfa' },
  { id: 'metric_avg_order_value', label: 'Avg Order Value', layer: 'semantic', nodeType: 'metric', accentColor: '#a78bfa' },

  // Business Layer (Amber)
  { id: 'term_revenue', label: 'Revenue', layer: 'business', nodeType: 'glossary', accentColor: '#fbbf24' },
  { id: 'term_customer', label: 'Customer', layer: 'business', nodeType: 'glossary', accentColor: '#fbbf24' },
  { id: 'term_churn', label: 'Churn', layer: 'business', nodeType: 'glossary', accentColor: '#fbbf24' },
  { id: 'term_active', label: 'Active', layer: 'business', nodeType: 'glossary', accentColor: '#fbbf24' }
];

export const GRAPH_EDGES = [
  // Physical -> Logical (Direct Lineage)
  { source: 'customers', target: 'stg_customers', relationshipType: 'TRANSFORMED', edgeType: 'lineage' },
  { source: 'orders', target: 'stg_orders', relationshipType: 'TRANSFORMED', edgeType: 'lineage' },
  { source: 'stg_customers', target: 'dim_customers', relationshipType: 'TRANSFORMED', edgeType: 'lineage' },
  { source: 'stg_orders', target: 'fct_revenue', relationshipType: 'AGGREGATED', edgeType: 'lineage' },
  { source: 'stg_customers', target: 'fct_revenue', relationshipType: 'JOINED', edgeType: 'lineage' },
  { source: 'subscriptions', target: 'fct_arr', relationshipType: 'AGGREGATED', edgeType: 'lineage' },
  { source: 'subscriptions', target: 'dim_customers', relationshipType: 'JOINED', edgeType: 'lineage' },

  // Logical -> Semantic (Implements)
  { source: 'fct_revenue', target: 'metric_total_revenue', relationshipType: 'IMPLEMENTS', edgeType: 'semantic' },
  { source: 'fct_arr', target: 'metric_arr', relationshipType: 'IMPLEMENTS', edgeType: 'semantic' },
  { source: 'dim_customers', target: 'metric_customer_count', relationshipType: 'IMPLEMENTS', edgeType: 'semantic' },
  { source: 'fct_revenue', target: 'metric_avg_order_value', relationshipType: 'IMPLEMENTS', edgeType: 'semantic' },

  // Semantic -> Business (Materializes)
  { source: 'metric_total_revenue', target: 'term_revenue', relationshipType: 'MATERIALIZES', edgeType: 'semantic' },
  { source: 'metric_arr', target: 'term_revenue', relationshipType: 'MATERIALIZES', edgeType: 'semantic' },
  { source: 'metric_customer_count', target: 'term_customer', relationshipType: 'MATERIALIZES', edgeType: 'semantic' },

  // Usage-based relationships (learned from query logs - these are NOT direct FKs)
  // Direct table relationships
  { source: 'orders', target: 'customers', relationshipType: 'QUERIED_TOGETHER', edgeType: 'usage', confidence: 0.95 },
  { source: 'orders', target: 'products', relationshipType: 'QUERIED_TOGETHER', edgeType: 'usage', confidence: 0.87 },
  { source: 'subscriptions', target: 'customers', relationshipType: 'QUERIED_TOGETHER', edgeType: 'usage', confidence: 0.92 },

  // Non-obvious relationships discovered from query patterns
  // Revenue analysts frequently correlate with engagement data
  { source: 'fct_revenue', target: 'user_activity', relationshipType: 'QUERIED_TOGETHER', edgeType: 'usage', confidence: 0.85,
    learnedFrom: 'Query logs show 85% of revenue queries also analyze engagement' },
  { source: 'fct_arr', target: 'user_activity', relationshipType: 'QUERIED_TOGETHER', edgeType: 'usage', confidence: 0.82,
    learnedFrom: 'ARR analysis often includes product usage patterns' },

  // Customer health analysis patterns
  { source: 'dim_customers', target: 'support_tickets', relationshipType: 'QUERIED_TOGETHER', edgeType: 'usage', confidence: 0.78,
    learnedFrom: 'Customer segmentation queries often include support metrics' },
  { source: 'fct_revenue', target: 'support_tickets', relationshipType: 'QUERIED_TOGETHER', edgeType: 'usage', confidence: 0.72,
    learnedFrom: 'Revenue analysis correlates with customer satisfaction' },
  { source: 'fct_arr', target: 'support_tickets', relationshipType: 'QUERIED_TOGETHER', edgeType: 'usage', confidence: 0.76,
    learnedFrom: 'Churn prediction models combine ARR with support history' },

  // Product analysis patterns
  { source: 'user_activity', target: 'products', relationshipType: 'QUERIED_TOGETHER', edgeType: 'usage', confidence: 0.81,
    learnedFrom: 'Feature adoption analysis links activity to product catalog' },
  { source: 'subscriptions', target: 'user_activity', relationshipType: 'QUERIED_TOGETHER', edgeType: 'usage', confidence: 0.88,
    learnedFrom: 'Subscription health requires engagement context' },

  // Cross-domain patterns discovered
  { source: 'dim_customers', target: 'user_activity', relationshipType: 'QUERIED_TOGETHER', edgeType: 'usage', confidence: 0.91,
    learnedFrom: 'Customer 360 views always include activity data' }
];

// =============================================================================
// NL2SQL Examples for Walkthrough Demo
// =============================================================================

export const NL2SQL_EXAMPLES = {
  // Primary walkthrough example - complex multi-table query
  revenueBySegment: {
    question: "Show me revenue by customer segment with engagement and satisfaction",
    parsedConcepts: {
      metrics: ['revenue', 'engagement', 'satisfaction'],
      dimensions: ['segment'],
      aggregation: 'SUM/AVG',
      timeframe: 'implicit'
    },
    ambiguousTerms: [
      { term: 'revenue', options: ['recognized', 'ARR', 'gross', 'net'] },
      { term: 'engagement', options: ['login frequency', 'feature usage', 'session duration'] },
      { term: 'satisfaction', options: ['CSAT score', 'NPS', 'ticket resolution'] }
    ],
    interpretations: {
      FINANCE: {
        interpretation: 'Recognized Revenue with Customer Health Metrics',
        interpretationId: 'recognized_with_health',
        description: 'GAAP revenue correlated with engagement scores and support satisfaction for customer health analysis',
        tables: ['fct_revenue', 'dim_customers', 'user_activity', 'support_tickets'],
        joinStrategy: 'Graph-discovered: fct_revenue QUERIED_TOGETHER user_activity (85% confidence)',
        defaultFilter: 'Fiscal quarter, resolved tickets only',
        sql: `SELECT
  c.segment,
  c.industry,
  SUM(r.recognized_amount) as total_revenue,
  COUNT(DISTINCT c.customer_id) as customer_count,
  AVG(eng.engagement_score) as avg_engagement,
  AVG(sat.csat_score) as avg_satisfaction
FROM fct_revenue r
JOIN dim_customers c
  ON r.customer_id = c.customer_id
LEFT JOIN (
  -- Engagement score from activity patterns
  SELECT
    customer_id,
    (COUNT(*) * 0.3 + COUNT(DISTINCT feature_name) * 0.7) as engagement_score
  FROM user_activity
  WHERE event_timestamp >= CURRENT_DATE - INTERVAL '90 days'
  GROUP BY customer_id
) eng ON c.customer_id = eng.customer_id
LEFT JOIN (
  -- Satisfaction from resolved support tickets
  SELECT
    customer_id,
    AVG(csat_score) as csat_score
  FROM support_tickets
  WHERE resolved_at IS NOT NULL
  GROUP BY customer_id
) sat ON c.customer_id = sat.customer_id
WHERE r.recognition_date >= DATE_TRUNC('quarter', CURRENT_DATE)
GROUP BY c.segment, c.industry
ORDER BY total_revenue DESC`,
        path: ['term_revenue', 'metric_total_revenue', 'fct_revenue', 'dim_customers', 'user_activity', 'support_tickets'],
        graphTraversal: [
          { from: 'term_revenue', to: 'metric_total_revenue', type: 'MATERIALIZES', layer: 'business→semantic' },
          { from: 'metric_total_revenue', to: 'fct_revenue', type: 'IMPLEMENTS', layer: 'semantic→logical' },
          { from: 'fct_revenue', to: 'dim_customers', type: 'QUERIED_TOGETHER', layer: 'usage pattern', confidence: 0.95 },
          { from: 'fct_revenue', to: 'user_activity', type: 'QUERIED_TOGETHER', layer: 'usage pattern', confidence: 0.85 },
          { from: 'dim_customers', to: 'support_tickets', type: 'QUERIED_TOGETHER', layer: 'usage pattern', confidence: 0.78 }
        ]
      },
      SALES: {
        interpretation: 'ARR with Engagement & Churn Risk Signals',
        interpretationId: 'arr_with_health',
        description: 'Annual recurring revenue segmented by customer health indicators for retention forecasting',
        tables: ['fct_arr', 'dim_customers', 'user_activity', 'support_tickets'],
        joinStrategy: 'Graph-discovered: fct_arr QUERIED_TOGETHER user_activity (82% confidence)',
        defaultFilter: 'Active subscriptions, last 90 days activity',
        sql: `SELECT
  c.segment,
  c.industry,
  SUM(a.arr) as total_arr,
  COUNT(DISTINCT c.customer_id) as customer_count,
  AVG(eng.engagement_score) as avg_engagement,
  AVG(sat.csat_score) as avg_satisfaction,
  -- Churn risk flag based on low engagement + poor satisfaction
  SUM(CASE WHEN eng.engagement_score < 30 AND sat.csat_score < 3 THEN a.arr ELSE 0 END) as at_risk_arr
FROM fct_arr a
JOIN dim_customers c
  ON a.customer_id = c.customer_id
LEFT JOIN (
  -- Engagement score: activity frequency + feature breadth
  SELECT
    customer_id,
    (COUNT(*) * 0.3 + COUNT(DISTINCT feature_name) * 0.7) as engagement_score
  FROM user_activity
  WHERE event_timestamp >= CURRENT_DATE - INTERVAL '90 days'
  GROUP BY customer_id
) eng ON c.customer_id = eng.customer_id
LEFT JOIN (
  -- Recent satisfaction scores
  SELECT
    customer_id,
    AVG(csat_score) as csat_score
  FROM support_tickets
  WHERE resolved_at IS NOT NULL
    AND created_at >= CURRENT_DATE - INTERVAL '180 days'
  GROUP BY customer_id
) sat ON c.customer_id = sat.customer_id
WHERE a.status = 'active'
GROUP BY c.segment, c.industry
ORDER BY total_arr DESC`,
        path: ['term_revenue', 'metric_arr', 'fct_arr', 'dim_customers', 'user_activity', 'support_tickets'],
        graphTraversal: [
          { from: 'term_revenue', to: 'metric_arr', type: 'MATERIALIZES', layer: 'business→semantic' },
          { from: 'metric_arr', to: 'fct_arr', type: 'IMPLEMENTS', layer: 'semantic→logical' },
          { from: 'fct_arr', to: 'dim_customers', type: 'QUERIED_TOGETHER', layer: 'usage pattern', confidence: 0.92 },
          { from: 'fct_arr', to: 'user_activity', type: 'QUERIED_TOGETHER', layer: 'usage pattern', confidence: 0.82 },
          { from: 'fct_arr', to: 'support_tickets', type: 'QUERIED_TOGETHER', layer: 'usage pattern', confidence: 0.76 }
        ]
      }
    },
    allInterpretations: [
      { id: 'recognized_revenue', label: 'Recognized Revenue', description: 'GAAP compliant', table: 'fct_revenue' },
      { id: 'arr', label: 'ARR', description: 'Annual Recurring', table: 'fct_arr' },
      { id: 'engagement_login', label: 'Login Frequency', description: 'Days active', table: 'user_activity' },
      { id: 'engagement_features', label: 'Feature Usage', description: 'Features used', table: 'user_activity' },
      { id: 'csat', label: 'CSAT Score', description: 'Support satisfaction', table: 'support_tickets' }
    ],
    complexity: {
      tablesJoined: 4,
      nonObviousJoins: 2,
      subqueries: 2,
      usagePatternConfidence: 'high'
    }
  },
  // Simpler example for comparison
  revenue: {
    question: "What's our revenue?",
    parsedConcepts: {
      metric: 'revenue',
      aggregation: 'SUM',
      timeframe: 'implicit'
    },
    interpretations: {
      FINANCE: {
        interpretation: 'Recognized Revenue',
        interpretationId: 'recognized_revenue',
        description: 'GAAP-compliant revenue that has been earned and can be reported',
        table: 'fct_revenue',
        column: 'recognized_amount',
        defaultFilter: 'Fiscal quarter',
        sql: `SELECT
  SUM(recognized_amount) as revenue
FROM fct_revenue
WHERE recognition_date >= DATE_TRUNC('quarter', CURRENT_DATE)`,
        path: ['term_revenue', 'metric_total_revenue', 'fct_revenue', 'stg_orders', 'orders']
      },
      SALES: {
        interpretation: 'ARR (Annual Recurring Revenue)',
        interpretationId: 'arr',
        description: 'Recurring revenue from active subscriptions for forecasting',
        table: 'fct_arr',
        column: 'arr',
        defaultFilter: 'Active status',
        sql: `SELECT
  SUM(arr) as revenue
FROM fct_arr
WHERE status = 'active'`,
        path: ['term_revenue', 'metric_arr', 'fct_arr', 'subscriptions']
      }
    },
    allInterpretations: [
      { id: 'gross_revenue', label: 'Gross Revenue', description: 'Total before deductions', table: 'orders', column: 'gross_amount' },
      { id: 'net_revenue', label: 'Net Revenue', description: 'After discounts & returns', table: 'orders', column: 'net_amount' },
      { id: 'recognized_revenue', label: 'Recognized Revenue', description: 'GAAP compliant', table: 'fct_revenue', column: 'recognized_amount' },
      { id: 'arr', label: 'ARR', description: 'Annual Recurring', table: 'subscriptions', column: 'arr' },
      { id: 'mrr', label: 'MRR', description: 'Monthly Recurring', table: 'subscriptions', column: 'mrr' }
    ]
  },
  churn: {
    question: "What's our churn rate?",
    parsedConcepts: {
      metric: 'churn',
      aggregation: 'RATIO',
      timeframe: 'implicit'
    },
    interpretations: {
      FINANCE: {
        interpretation: 'Revenue Churn',
        interpretationId: 'revenue_churn',
        description: 'Percentage of MRR lost from cancellations and downgrades',
        table: 'fct_arr',
        column: 'churned_mrr',
        defaultFilter: 'Monthly cohort',
        sql: `SELECT
  SUM(churned_mrr) / SUM(beginning_mrr) as churn_rate
FROM fct_arr_monthly
WHERE month = DATE_TRUNC('month', CURRENT_DATE - INTERVAL '1 month')`,
        path: ['term_churn', 'metric_revenue_churn', 'fct_arr', 'subscriptions']
      },
      SALES: {
        interpretation: 'Logo Churn',
        interpretationId: 'logo_churn',
        description: 'Percentage of customer accounts that cancelled',
        table: 'dim_customers',
        column: 'churned_count',
        defaultFilter: 'Monthly cohort',
        sql: `SELECT
  COUNT(CASE WHEN status = 'churned' THEN 1 END) * 100.0 /
  COUNT(*) as churn_rate
FROM dim_customers
WHERE cohort_month = DATE_TRUNC('month', CURRENT_DATE - INTERVAL '1 month')`,
        path: ['term_churn', 'metric_customer_count', 'dim_customers', 'stg_customers', 'customers']
      }
    },
    allInterpretations: [
      { id: 'logo_churn', label: 'Logo Churn', description: 'Customer count based', table: 'dim_customers', column: null },
      { id: 'revenue_churn', label: 'Revenue Churn', description: 'MRR/ARR based', table: 'fct_arr', column: 'churned_mrr' },
      { id: 'gross_churn', label: 'Gross Churn', description: 'Before expansion', table: 'fct_arr', column: null },
      { id: 'net_churn', label: 'Net Churn', description: 'After expansion', table: 'fct_arr', column: null }
    ]
  },
  topCustomers: {
    question: "Show me top customers",
    parsedConcepts: {
      entity: 'customers',
      ranking: 'top',
      limit: 'implicit (10)'
    },
    interpretations: {
      FINANCE: {
        interpretation: 'Top by Recognized Revenue',
        interpretationId: 'top_by_recognized',
        description: 'Customers ranked by total recognized revenue',
        table: 'fct_revenue',
        column: 'recognized_amount',
        defaultFilter: 'Current fiscal year',
        sql: `SELECT
  c.customer_id,
  c.name,
  SUM(r.recognized_amount) as total_revenue
FROM dim_customers c
JOIN fct_revenue r ON c.customer_id = r.customer_id
WHERE r.recognition_date >= DATE_TRUNC('year', CURRENT_DATE)
GROUP BY c.customer_id, c.name
ORDER BY total_revenue DESC
LIMIT 10`,
        path: ['term_customer', 'metric_customer_count', 'dim_customers', 'fct_revenue']
      },
      SALES: {
        interpretation: 'Top by ARR',
        interpretationId: 'top_by_arr',
        description: 'Customers ranked by current ARR value',
        table: 'fct_arr',
        column: 'arr',
        defaultFilter: 'Active subscriptions',
        sql: `SELECT
  c.customer_id,
  c.name,
  SUM(a.arr) as total_arr
FROM dim_customers c
JOIN fct_arr a ON c.customer_id = a.customer_id
WHERE a.status = 'active'
GROUP BY c.customer_id, c.name
ORDER BY total_arr DESC
LIMIT 10`,
        path: ['term_customer', 'metric_arr', 'fct_arr', 'subscriptions', 'customers']
      }
    },
    allInterpretations: [
      { id: 'top_by_revenue', label: 'By Revenue', description: 'Total revenue generated', table: 'fct_revenue', column: null },
      { id: 'top_by_arr', label: 'By ARR', description: 'Annual recurring revenue', table: 'fct_arr', column: 'arr' },
      { id: 'top_by_orders', label: 'By Order Count', description: 'Number of orders', table: 'orders', column: null },
      { id: 'top_by_growth', label: 'By Growth Rate', description: 'Fastest growing', table: null, column: null }
    ]
  },
  growth: {
    question: "What's our growth this quarter?",
    parsedConcepts: {
      metric: 'growth',
      aggregation: 'RATE',
      timeframe: 'quarter'
    },
    interpretations: {
      FINANCE: {
        interpretation: 'Revenue Growth',
        interpretationId: 'revenue_growth',
        description: 'Quarter-over-quarter revenue growth rate',
        table: 'fct_revenue',
        column: 'recognized_amount',
        defaultFilter: 'QoQ comparison',
        sql: `WITH quarters AS (
  SELECT
    DATE_TRUNC('quarter', recognition_date) as quarter,
    SUM(recognized_amount) as revenue
  FROM fct_revenue
  GROUP BY 1
)
SELECT
  (current_q.revenue - prev_q.revenue) / prev_q.revenue * 100 as growth_rate
FROM quarters current_q
JOIN quarters prev_q ON current_q.quarter = prev_q.quarter + INTERVAL '3 months'
WHERE current_q.quarter = DATE_TRUNC('quarter', CURRENT_DATE)`,
        path: ['term_revenue', 'metric_total_revenue', 'fct_revenue']
      },
      SALES: {
        interpretation: 'ARR Growth',
        interpretationId: 'arr_growth',
        description: 'Quarter-over-quarter ARR growth rate',
        table: 'fct_arr',
        column: 'arr',
        defaultFilter: 'QoQ comparison',
        sql: `WITH quarters AS (
  SELECT
    DATE_TRUNC('quarter', snapshot_date) as quarter,
    SUM(arr) as total_arr
  FROM fct_arr
  WHERE status = 'active'
  GROUP BY 1
)
SELECT
  (current_q.total_arr - prev_q.total_arr) / prev_q.total_arr * 100 as growth_rate
FROM quarters current_q
JOIN quarters prev_q ON current_q.quarter = prev_q.quarter + INTERVAL '3 months'
WHERE current_q.quarter = DATE_TRUNC('quarter', CURRENT_DATE)`,
        path: ['term_revenue', 'metric_arr', 'fct_arr', 'subscriptions']
      }
    },
    allInterpretations: [
      { id: 'revenue_growth', label: 'Revenue Growth', description: 'Total revenue growth', table: 'fct_revenue', column: null },
      { id: 'arr_growth', label: 'ARR Growth', description: 'Recurring revenue growth', table: 'fct_arr', column: null },
      { id: 'customer_growth', label: 'Customer Growth', description: 'Customer count growth', table: 'dim_customers', column: null }
    ]
  },
  activeUsers: {
    question: "How many active users do we have?",
    parsedConcepts: {
      entity: 'users',
      qualifier: 'active',
      aggregation: 'COUNT'
    },
    interpretations: {
      PRODUCT: {
        interpretation: 'DAU/MAU Active Users',
        interpretationId: 'login_active',
        description: 'Users who logged in within the last 30 days',
        table: 'user_activity',
        column: 'user_id',
        defaultFilter: 'Last 30 days',
        sql: `SELECT
  COUNT(DISTINCT user_id) as active_users
FROM user_activity
WHERE event_timestamp >= CURRENT_DATE - INTERVAL '30 days'
  AND event_type = 'login'`,
        path: ['term_active', 'term_customer', 'user_activity']
      },
      SALES: {
        interpretation: 'Active Subscribers',
        interpretationId: 'subscription_active',
        description: 'Customers with active paid subscriptions',
        table: 'subscriptions',
        column: 'customer_id',
        defaultFilter: 'Active status',
        sql: `SELECT
  COUNT(DISTINCT customer_id) as active_users
FROM subscriptions
WHERE status = 'active'
  AND plan_name != 'Free'`,
        path: ['term_active', 'term_customer', 'subscriptions', 'customers']
      }
    },
    allInterpretations: [
      { id: 'login_active', label: 'Recent Login', description: 'Logged in last 30 days', table: 'user_activity', column: null },
      { id: 'subscription_active', label: 'Active Subscription', description: 'Has paid subscription', table: 'subscriptions', column: null },
      { id: 'purchase_active', label: 'Recent Purchase', description: 'Purchased last 90 days', table: 'orders', column: null }
    ]
  },
  margin: {
    question: "What's our margin?",
    parsedConcepts: {
      metric: 'margin',
      aggregation: 'RATIO',
      timeframe: 'implicit'
    },
    interpretations: {
      FINANCE: {
        interpretation: 'Net Margin',
        interpretationId: 'net_margin',
        description: 'Net income as percentage of revenue',
        table: 'fct_revenue',
        column: null,
        defaultFilter: 'Current quarter',
        sql: `SELECT
  (SUM(net_income) / NULLIF(SUM(revenue), 0)) * 100 as net_margin
FROM fct_financials
WHERE period = DATE_TRUNC('quarter', CURRENT_DATE)`,
        path: ['term_revenue', 'metric_total_revenue', 'fct_revenue']
      },
      SALES: {
        interpretation: 'Gross Margin',
        interpretationId: 'gross_margin',
        description: 'Revenue minus COGS as percentage',
        table: 'products',
        column: 'margin_percent',
        defaultFilter: 'By product',
        sql: `SELECT
  AVG(margin_percent) as avg_gross_margin
FROM products
WHERE is_active = true`,
        path: ['term_revenue', 'products', 'orders']
      }
    },
    allInterpretations: [
      { id: 'gross_margin', label: 'Gross Margin', description: 'Revenue - COGS', table: 'products', column: 'margin_percent' },
      { id: 'net_margin', label: 'Net Margin', description: 'Net income %', table: 'fct_financials', column: null },
      { id: 'contribution_margin', label: 'Contribution Margin', description: 'Variable cost based', table: null, column: null }
    ]
  }
};

// =============================================================================
// Sample Business Questions
// =============================================================================

export const SAMPLE_QUESTIONS = [
  {
    question: "What's our revenue?",
    category: 'ambiguous',
    ambiguousTerm: 'revenue',
    explanation: 'This question is ambiguous because "revenue" can mean gross, net, recognized, ARR, or MRR depending on context.'
  },
  {
    question: "Show me our top customers",
    category: 'ambiguous',
    ambiguousTerm: 'top',
    explanation: '"Top" could mean by revenue, by quantity, by growth, or by engagement.'
  },
  {
    question: "What's our churn rate?",
    category: 'ambiguous',
    ambiguousTerm: 'churn',
    explanation: 'Churn can be measured as logo churn (customer count) or revenue churn (dollar amount).'
  },
  {
    question: "How many active customers do we have?",
    category: 'ambiguous',
    ambiguousTerm: 'active',
    explanation: '"Active" could mean has subscription, logged in recently, or purchased recently.'
  },
  {
    question: "What's our customer growth?",
    category: 'ambiguous',
    ambiguousTerm: 'growth',
    explanation: 'Growth could refer to customer count, revenue, ARR, or user growth.'
  },
  {
    question: "Show revenue by segment",
    category: 'ambiguous',
    ambiguousTerm: 'segment',
    explanation: 'Segment could mean by size (SMB/Enterprise), industry, or geography.'
  },
  {
    question: "What's our margin?",
    category: 'ambiguous',
    ambiguousTerm: 'margin',
    explanation: 'Margin could be gross margin, net margin, or contribution margin.'
  }
];

// =============================================================================
// Helper Functions
// =============================================================================

/**
 * Get the default interpretation for a term based on user role
 * @param {string} term - The ambiguous term
 * @param {string} role - User role (FINANCE, SALES, PRODUCT, OPERATIONS)
 * @returns {object|null} The interpretation object or null
 */
export function getRoleDefault(term, role) {
  const glossaryTerm = GLOSSARY_TERMS[term.toLowerCase()];
  if (!glossaryTerm) return null;

  const roleConfig = ROLE_DEFAULTS[role];
  if (!roleConfig) return null;

  const defaultId = roleConfig.defaultInterpretations[term.toLowerCase()];
  if (!defaultId) return null;

  return glossaryTerm.interpretations.find(i => i.id === defaultId) || null;
}

/**
 * Get all interpretations for an ambiguous term
 * @param {string} term - The ambiguous term
 * @returns {object|null} The glossary term with interpretations
 */
export function disambiguateTerm(term) {
  return GLOSSARY_TERMS[term.toLowerCase()] || null;
}

/**
 * Find a table by ID
 * @param {string} tableId - Table identifier
 * @returns {object|null} Table definition
 */
export function getTable(tableId) {
  return TABLES.find(t => t.id === tableId) || null;
}

/**
 * Get all columns for a table
 * @param {string} tableId - Table identifier
 * @returns {array} Array of column definitions
 */
export function getTableColumns(tableId) {
  const table = getTable(tableId);
  return table ? table.columns : [];
}

/**
 * Find join path between two tables
 * @param {string} fromTable - Source table
 * @param {string} toTable - Target table
 * @returns {object|null} Foreign key relationship
 */
export function findJoinPath(fromTable, toTable) {
  return FOREIGN_KEYS.find(fk => {
    const [fkFromTable] = fk.from.split('.');
    const [fkToTable] = fk.to.split('.');
    return (fkFromTable === fromTable && fkToTable === toTable) ||
           (fkFromTable === toTable && fkToTable === fromTable);
  }) || null;
}

/**
 * Get PII columns for a table
 * @param {string} tableId - Table identifier
 * @returns {array} Array of PII column names
 */
export function getPIIColumns(tableId) {
  const table = getTable(tableId);
  if (!table) return [];
  return table.columns.filter(c => c.isPII).map(c => c.name);
}

/**
 * Get graph nodes filtered by layer
 * @param {string} layer - Layer name (physical, logical, semantic, business)
 * @returns {array} Filtered nodes
 */
export function getNodesByLayer(layer) {
  return GRAPH_NODES.filter(n => n.layer === layer);
}

/**
 * Get graph edges filtered by type
 * @param {string} edgeType - Edge type (lineage, semantic, usage)
 * @returns {array} Filtered edges
 */
export function getEdgesByType(edgeType) {
  return GRAPH_EDGES.filter(e => e.edgeType === edgeType);
}

// =============================================================================
// Consolidated Export
// =============================================================================

export const MOCK_DATA = {
  tables: TABLES,
  foreignKeys: FOREIGN_KEYS,
  dbtModels: DBT_MODELS,
  metrics: METRICS,
  glossaryTerms: GLOSSARY_TERMS,
  roleDefaults: ROLE_DEFAULTS,
  graphNodes: GRAPH_NODES,
  graphEdges: GRAPH_EDGES,
  sampleQuestions: SAMPLE_QUESTIONS,
  nl2sqlExamples: NL2SQL_EXAMPLES
};

export default MOCK_DATA;
