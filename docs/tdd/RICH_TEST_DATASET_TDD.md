# Rich Test Dataset with Ambiguous Terms & Ontology - Technical Design Document

**Status**: Draft - Awaiting Review
**Created**: 2026-01-13
**Priority**: High
**Estimated Effort**: 30-40 hours
**Dependencies**: Existing dbt fixtures, Neo4j adapter, NL2SQL service

---

## 1. Executive Summary

### 1.1 Problem Statement
Current test fixtures are too simple to validate real-world NL2SQL scenarios:
- No ambiguous business terms (e.g., "revenue" could mean gross, net, or ARR)
- No rich ontology with synonyms, hierarchies, and cross-domain relationships
- dbt models have obvious naming that doesn't test semantic resolution
- No conflicting interpretations to test clarification flows

### 1.2 Solution
Create a comprehensive test dataset that includes:
1. **Ambiguous Business Terms** - Multiple valid interpretations requiring clarification
2. **Rich Ontology** - Full glossary with synonyms, hierarchies, and relationships
3. **Complex dbt Project** - Non-obvious naming, multiple domains, deep lineage
4. **Test Scenarios** - Documented expectations for disambiguation and resolution

### 1.3 Success Criteria
| Metric | Target |
|--------|--------|
| Ambiguous terms | 20+ terms with 2-4 interpretations each |
| Ontology depth | 3+ hierarchy levels |
| Synonym coverage | 100+ synonym mappings |
| dbt models | 50+ models across 5 domains |
| Test scenarios | 30+ documented test cases |
| Clarification triggers | 15+ automatic clarification scenarios |

---

## 2. Ambiguous Terms Catalog

### 2.1 Financial Ambiguity

#### Term: "Revenue"
| Interpretation | Definition | Table/Column |
|----------------|------------|--------------|
| Gross Revenue | Total sales before deductions | `fct_orders.gross_amount` |
| Net Revenue | After returns and discounts | `fct_orders.net_amount` |
| Recognized Revenue | Per GAAP/IFRS rules | `fct_revenue_recognition.recognized_amount` |
| Recurring Revenue (MRR) | Subscription-based | `fct_mrr.mrr_amount` |
| ARR | Annual recurring revenue | `fct_arr.arr_value` |

**Clarification Trigger**: Any question mentioning "revenue" without qualifier.

#### Term: "Cost"
| Interpretation | Definition | Table/Column |
|----------------|------------|--------------|
| COGS | Cost of goods sold | `fct_orders.cogs` |
| CAC | Customer acquisition cost | `fct_customer_acquisition.cac` |
| Operational Cost | Running expenses | `fct_opex.amount` |
| Fully Loaded Cost | Including overhead | `fct_cost_allocation.fully_loaded` |

#### Term: "Margin"
| Interpretation | Definition | Calculation |
|----------------|------------|-------------|
| Gross Margin | Revenue - COGS | `(gross_revenue - cogs) / gross_revenue` |
| Net Margin | After all deductions | `net_income / revenue` |
| Contribution Margin | Per unit profit | `(price - variable_cost) / price` |
| EBITDA Margin | Operating margin | `ebitda / revenue` |

### 2.2 Customer Ambiguity

#### Term: "Customer"
| Interpretation | Definition | Table |
|----------------|------------|-------|
| Billing Account | Who pays | `dim_billing_accounts` |
| End User | Who uses the product | `dim_users` |
| Company/Org | Parent organization | `dim_organizations` |
| Lead | Not yet converted | `dim_leads` |
| Churned Customer | Previously active | `dim_customers WHERE is_churned = TRUE` |

#### Term: "Active"
| Interpretation | Definition | Condition |
|----------------|------------|-----------|
| Has Logged In | Recent activity | `last_login >= DATE_SUB(TODAY, 30)` |
| Has Active Subscription | Paying customer | `subscription_status = 'active'` |
| Has Recent Purchase | Transacted recently | `last_order_date >= DATE_SUB(TODAY, 90)` |
| Not Churned | Haven't cancelled | `churn_date IS NULL` |
| Engaged | Meeting usage thresholds | `monthly_sessions >= 5` |

#### Term: "Churn"
| Interpretation | Definition | Calculation |
|----------------|------------|-------------|
| Logo Churn | Customer count lost | `COUNT(churned) / COUNT(total)` |
| Revenue Churn | MRR lost | `SUM(lost_mrr) / SUM(starting_mrr)` |
| Gross Churn | Without expansion | `lost / starting` |
| Net Churn | Including expansion | `(lost - expansion) / starting` |

### 2.3 Temporal Ambiguity

#### Term: "Quarter"
| Interpretation | Definition | Resolution |
|----------------|------------|------------|
| Calendar Quarter | Jan-Mar, Apr-Jun, etc. | `DATE_TRUNC(date, QUARTER)` |
| Fiscal Quarter | Company-specific | `fiscal_calendar.quarter` |
| Trailing Quarter | Last 90 days | `DATE_SUB(TODAY, 90)` |
| Same Quarter Last Year | YoY comparison | `DATE_SUB(quarter_start, INTERVAL 1 YEAR)` |

#### Term: "Last Month"
| Interpretation | Definition | Resolution |
|----------------|------------|------------|
| Previous Calendar Month | June when it's July | `DATE_TRUNC(DATE_SUB(TODAY, 1 MONTH), MONTH)` |
| Last 30 Days | Rolling window | `DATE_SUB(TODAY, 30)` |
| Month-to-Date | Current partial month | `DATE_TRUNC(TODAY, MONTH)` |
| Closed Month | Most recent finalized | `MAX(closed_month)` |

### 2.4 Product Ambiguity

#### Term: "Product"
| Interpretation | Definition | Table |
|----------------|------------|-------|
| SKU | Individual sellable item | `dim_products` |
| Product Line | Family of products | `dim_product_lines` |
| Feature | Capability within product | `dim_features` |
| Plan/Tier | Subscription level | `dim_plans` |
| Module | Add-on component | `dim_modules` |

#### Term: "Usage"
| Interpretation | Definition | Table |
|----------------|------------|-------|
| API Calls | Technical usage | `fct_api_usage` |
| Logins | Authentication events | `fct_user_sessions` |
| Feature Usage | Specific feature engagement | `fct_feature_usage` |
| Storage | Data volume | `fct_storage_usage` |
| Seats | Active users on plan | `fct_seat_utilization` |

---

## 3. Rich Ontology Structure

### 3.1 Ontology Hierarchy

```
BUSINESS_DOMAIN (Level 0)
├── FINANCE
│   ├── Revenue (Level 1)
│   │   ├── Gross Revenue (Level 2)
│   │   ├── Net Revenue
│   │   ├── Recurring Revenue
│   │   │   ├── MRR (Level 3)
│   │   │   └── ARR
│   │   └── One-time Revenue
│   ├── Cost
│   │   ├── COGS
│   │   ├── Operating Expenses
│   │   │   ├── Salaries
│   │   │   ├── Infrastructure
│   │   │   └── Marketing
│   │   └── Customer Acquisition
│   ├── Margin
│   │   ├── Gross Margin
│   │   ├── Net Margin
│   │   └── Contribution Margin
│   └── Cash Flow
│       ├── Operating Cash Flow
│       ├── Free Cash Flow
│       └── Burn Rate
│
├── CUSTOMER
│   ├── Identity
│   │   ├── Account
│   │   ├── User
│   │   ├── Organization
│   │   └── Contact
│   ├── Lifecycle
│   │   ├── Lead
│   │   ├── Opportunity
│   │   ├── Customer
│   │   └── Churned
│   ├── Segmentation
│   │   ├── By Size (Enterprise/SMB/Startup)
│   │   ├── By Industry
│   │   ├── By Geography
│   │   └── By Value (High/Medium/Low)
│   └── Health
│       ├── NPS
│       ├── Engagement Score
│       └── Risk Score
│
├── PRODUCT
│   ├── Catalog
│   │   ├── Product Line
│   │   ├── SKU
│   │   └── Bundle
│   ├── Features
│   │   ├── Core Features
│   │   └── Add-ons
│   ├── Pricing
│   │   ├── Plans
│   │   ├── Tiers
│   │   └── Usage-based
│   └── Performance
│       ├── Adoption
│       ├── Retention
│       └── Satisfaction
│
├── OPERATIONS
│   ├── Support
│   │   ├── Tickets
│   │   ├── CSAT
│   │   └── Resolution Time
│   ├── Fulfillment
│   │   ├── Orders
│   │   ├── Shipping
│   │   └── Returns
│   └── Infrastructure
│       ├── Uptime
│       ├── Latency
│       └── Capacity
│
└── MARKETING
    ├── Campaigns
    │   ├── Paid
    │   ├── Organic
    │   └── Email
    ├── Funnel
    │   ├── Awareness
    │   ├── Consideration
    │   └── Conversion
    └── Attribution
        ├── First Touch
        ├── Last Touch
        └── Multi-touch
```

### 3.2 Synonym Mappings

```yaml
glossary_synonyms:
  revenue:
    - sales
    - income
    - earnings
    - top_line
    - bookings
    - billings

  customer:
    - client
    - account
    - buyer
    - subscriber
    - user
    - consumer

  churn:
    - attrition
    - turnover
    - cancellation
    - loss
    - defection

  profit:
    - margin
    - earnings
    - bottom_line
    - net_income
    - surplus

  cost:
    - expense
    - spend
    - expenditure
    - outlay

  growth:
    - increase
    - expansion
    - gain
    - rise
    - appreciation

  decline:
    - decrease
    - drop
    - reduction
    - fall
    - shrinkage

  best:
    - top
    - highest
    - leading
    - most
    - greatest
    - #1
    - largest

  worst:
    - bottom
    - lowest
    - poorest
    - least
    - smallest
    - weakest
```

### 3.3 Cross-Domain Relationships

| Source Domain | Target Domain | Relationship | Example |
|---------------|---------------|--------------|---------|
| CUSTOMER | FINANCE | GENERATES | Customer generates Revenue |
| PRODUCT | CUSTOMER | USED_BY | Product used by Customer |
| MARKETING | CUSTOMER | ACQUIRES | Campaign acquires Customer |
| OPERATIONS | CUSTOMER | SUPPORTS | Ticket supports Customer |
| FINANCE | PRODUCT | DERIVED_FROM | Revenue derived from Product |
| CUSTOMER | OPERATIONS | CREATES | Customer creates Ticket |

---

## 4. dbt Test Project Structure

### 4.1 Project Overview

```
test_fixtures/dbt/enterprise_analytics/
├── dbt_project.yml
├── packages.yml
├── profiles.yml.example
│
├── models/
│   ├── staging/                    # 15 models
│   │   ├── crm/                    # 4 models
│   │   │   ├── stg_sfdc_accounts.sql
│   │   │   ├── stg_sfdc_contacts.sql
│   │   │   ├── stg_sfdc_opportunities.sql
│   │   │   └── stg_sfdc_activities.sql
│   │   │
│   │   ├── billing/                # 4 models
│   │   │   ├── stg_stripe_customers.sql
│   │   │   ├── stg_stripe_subscriptions.sql
│   │   │   ├── stg_stripe_invoices.sql
│   │   │   └── stg_stripe_payments.sql
│   │   │
│   │   ├── product/                # 4 models
│   │   │   ├── stg_segment_identifies.sql
│   │   │   ├── stg_segment_tracks.sql
│   │   │   ├── stg_segment_pages.sql
│   │   │   └── stg_segment_events.sql
│   │   │
│   │   └── support/                # 3 models
│   │       ├── stg_zendesk_tickets.sql
│   │       ├── stg_zendesk_users.sql
│   │       └── stg_zendesk_satisfaction.sql
│   │
│   ├── intermediate/               # 12 models
│   │   ├── customers/
│   │   │   ├── int_customer_spine.sql       # Master customer list
│   │   │   ├── int_customer_mrr_history.sql
│   │   │   ├── int_customer_usage_daily.sql
│   │   │   └── int_customer_health_signals.sql
│   │   │
│   │   ├── finance/
│   │   │   ├── int_daily_revenue.sql
│   │   │   ├── int_cohort_revenue.sql
│   │   │   └── int_arr_movements.sql
│   │   │
│   │   ├── product/
│   │   │   ├── int_feature_adoption.sql
│   │   │   ├── int_user_activity_daily.sql
│   │   │   └── int_session_facts.sql
│   │   │
│   │   └── support/
│   │       ├── int_ticket_metrics.sql
│   │       └── int_csat_scores.sql
│   │
│   └── marts/                      # 23 models
│       ├── core/                   # 6 models
│       │   ├── dim_customers.sql
│       │   ├── dim_users.sql
│       │   ├── dim_products.sql
│       │   ├── dim_plans.sql
│       │   ├── dim_dates.sql
│       │   └── fct_events.sql
│       │
│       ├── finance/                # 6 models
│       │   ├── fct_revenue.sql          # Gross revenue
│       │   ├── fct_net_revenue.sql      # After deductions
│       │   ├── fct_mrr.sql              # Monthly recurring
│       │   ├── fct_arr.sql              # Annual recurring
│       │   ├── fct_deferred_revenue.sql
│       │   └── rpt_revenue_waterfall.sql
│       │
│       ├── customer_success/       # 5 models
│       │   ├── fct_customer_health.sql
│       │   ├── fct_churn.sql            # Logo churn
│       │   ├── fct_revenue_churn.sql    # Revenue churn
│       │   ├── fct_expansion.sql
│       │   └── rpt_customer_journey.sql
│       │
│       ├── product/                # 4 models
│       │   ├── fct_usage.sql
│       │   ├── fct_feature_usage.sql
│       │   ├── fct_adoption.sql
│       │   └── rpt_product_analytics.sql
│       │
│       └── support/                # 2 models
│           ├── fct_tickets.sql
│           └── rpt_support_metrics.sql
│
├── semantic/                       # Semantic layer definitions
│   ├── metrics.yml
│   ├── dimensions.yml
│   └── explores.yml
│
├── seeds/
│   ├── country_codes.csv
│   ├── industry_codes.csv
│   └── plan_features.csv
│
└── tests/
    ├── generic/
    └── unit/
```

### 4.2 Non-Obvious Naming Examples

| Obvious Name | Non-Obvious Name | Reason |
|--------------|------------------|--------|
| `stg_customers` | `stg_sfdc_accounts` | Source-prefixed |
| `stg_orders` | `stg_stripe_invoices` | Payment system naming |
| `fct_revenue` | `fct_arr` | Specific metric name |
| `dim_products` | `dim_plans` | SaaS terminology |
| `int_customer_ltv` | `int_arr_movements` | Finance-centric |

### 4.3 Complex Lineage Examples

**Scenario: Calculate Net Revenue**
```
Raw: raw_stripe_invoices
  ↓ (cleaned)
Staging: stg_stripe_invoices
  ↓ (joined with refunds)
Staging: stg_stripe_payments
  ↓ (aggregated by day)
Intermediate: int_daily_revenue
  ↓ (deductions applied)
Mart: fct_revenue
  ↓ (returns/credits removed)
Mart: fct_net_revenue
  ↓ (GAAP adjustments)
Mart: fct_revenue_recognition
```

**Depth: 6 hops from raw to recognized revenue**

---

## 5. Test Scenarios

### 5.1 Disambiguation Test Cases

#### Test Case 1: Revenue Ambiguity
```yaml
test_case: revenue_disambiguation
input: "What was our revenue last quarter?"
expected_clarification:
  question: "Which type of revenue would you like to see?"
  options:
    - label: "Gross Revenue"
      description: "Total sales before any deductions"
      resolves_to: "fct_revenue.gross_amount"
    - label: "Net Revenue"
      description: "After returns, discounts, and credits"
      resolves_to: "fct_net_revenue.net_amount"
    - label: "Recurring Revenue (ARR)"
      description: "Annualized subscription revenue"
      resolves_to: "fct_arr.arr_value"
    - label: "Recognized Revenue"
      description: "Per GAAP accounting standards"
      resolves_to: "fct_revenue_recognition.recognized_amount"
expected_tables:
  - fct_revenue
  - fct_net_revenue
  - fct_arr
```

#### Test Case 2: Customer Identity Ambiguity
```yaml
test_case: customer_identity
input: "How many customers do we have?"
expected_clarification:
  question: "How would you like to count customers?"
  options:
    - label: "Billing Accounts"
      description: "Entities that pay us"
      resolves_to: "dim_customers.billing_account_id"
    - label: "Organizations"
      description: "Parent companies"
      resolves_to: "dim_organizations.org_id"
    - label: "Active Users"
      description: "Individual users with access"
      resolves_to: "dim_users.user_id"
    - label: "Active Subscriptions"
      description: "Currently paying subscriptions"
      resolves_to: "fct_mrr WHERE status = 'active'"
```

#### Test Case 3: Time Period Ambiguity
```yaml
test_case: quarter_ambiguity
input: "What's our Q3 performance?"
expected_clarification:
  question: "Which Q3 are you asking about?"
  options:
    - label: "Current Q3 (Jul-Sep 2026)"
      description: "Calendar year 2026"
      resolves_to: "WHERE quarter = '2026-Q3'"
    - label: "Fiscal Q3 (Oct-Dec)"
      description: "Company fiscal year"
      resolves_to: "WHERE fiscal_quarter = 'FY26-Q3'"
    - label: "Same Quarter Last Year"
      description: "Q3 2025 for comparison"
      resolves_to: "WHERE quarter = '2025-Q3'"
```

### 5.2 Synonym Resolution Tests

```yaml
synonym_tests:
  - input: "Show me our sales"
    expected_resolution: "revenue"
    expected_tables: ["fct_revenue"]

  - input: "What's our income?"
    expected_resolution: "revenue"
    expected_tables: ["fct_revenue", "fct_net_revenue"]

  - input: "List our clients"
    expected_resolution: "customer"
    expected_tables: ["dim_customers"]

  - input: "Show subscriber growth"
    expected_resolution: "customer"
    expected_tables: ["dim_customers", "fct_mrr"]

  - input: "What's our attrition rate?"
    expected_resolution: "churn"
    expected_tables: ["fct_churn", "fct_revenue_churn"]

  - input: "Show our spend"
    expected_resolution: "cost"
    expected_tables: ["fct_costs", "fct_opex"]

  - input: "Who are our top accounts?"
    expected_resolution: "best customers"
    expected_tables: ["dim_customers", "fct_revenue"]
    expected_order: "ORDER BY revenue DESC"
```

### 5.3 Hierarchy Navigation Tests

```yaml
hierarchy_tests:
  - input: "Show revenue by product line"
    expected_traversal:
      - "revenue" -> FINANCE domain
      - Navigate to PRODUCT domain via cross-domain relationship
      - Roll up to "product_line" level (not SKU)
    expected_grouping: "GROUP BY product_line"

  - input: "What's our Enterprise segment MRR?"
    expected_traversal:
      - "MRR" -> FINANCE/Revenue/Recurring Revenue
      - "Enterprise" -> CUSTOMER/Segmentation/By Size
      - Join via customer relationship
    expected_filter: "WHERE segment = 'Enterprise'"

  - input: "Compare Q4 revenue across regions"
    expected_traversal:
      - "revenue" -> FINANCE/Revenue
      - "regions" -> CUSTOMER/Segmentation/By Geography
      - "Q4" -> resolve fiscal vs calendar
    expected_grouping: "GROUP BY region"
```

---

## 6. Fixture Data Files

### 6.1 Glossary Fixture (glossary_fixture.py)

```python
"""
Rich glossary test fixture with ambiguous terms and ontology.
"""

GLOSSARY_TERMS = {
    # FINANCE DOMAIN
    "revenue": {
        "id": "term:revenue",
        "name": "Revenue",
        "domain": "FINANCE",
        "definition": "Income generated from business activities",
        "synonyms": ["sales", "income", "earnings", "bookings"],
        "children": ["gross_revenue", "net_revenue", "recurring_revenue"],
        "ambiguity_level": "HIGH",
        "disambiguation_required": True,
        "interpretations": [
            {
                "name": "Gross Revenue",
                "definition": "Total revenue before deductions",
                "table": "fct_revenue",
                "column": "gross_amount"
            },
            {
                "name": "Net Revenue",
                "definition": "Revenue after returns and credits",
                "table": "fct_net_revenue",
                "column": "net_amount"
            },
            {
                "name": "ARR",
                "definition": "Annualized recurring revenue",
                "table": "fct_arr",
                "column": "arr_value"
            }
        ]
    },

    "gross_revenue": {
        "id": "term:gross_revenue",
        "name": "Gross Revenue",
        "domain": "FINANCE",
        "parent": "revenue",
        "definition": "Total revenue before any deductions",
        "synonyms": ["total sales", "top line"],
        "table_mapping": "fct_revenue.gross_amount",
        "ambiguity_level": "LOW"
    },

    "net_revenue": {
        "id": "term:net_revenue",
        "name": "Net Revenue",
        "domain": "FINANCE",
        "parent": "revenue",
        "definition": "Revenue after returns, discounts, and credits",
        "synonyms": ["adjusted revenue"],
        "table_mapping": "fct_net_revenue.net_amount",
        "calculation": "gross_revenue - returns - discounts - credits",
        "ambiguity_level": "LOW"
    },

    "mrr": {
        "id": "term:mrr",
        "name": "Monthly Recurring Revenue",
        "domain": "FINANCE",
        "parent": "recurring_revenue",
        "definition": "Predictable revenue from subscriptions per month",
        "synonyms": ["monthly recurring", "subscription revenue"],
        "table_mapping": "fct_mrr.mrr_amount",
        "ambiguity_level": "LOW"
    },

    "arr": {
        "id": "term:arr",
        "name": "Annual Recurring Revenue",
        "domain": "FINANCE",
        "parent": "recurring_revenue",
        "definition": "MRR * 12, annualized subscription revenue",
        "synonyms": ["annual recurring", "annualized revenue"],
        "table_mapping": "fct_arr.arr_value",
        "calculation": "mrr * 12",
        "ambiguity_level": "LOW"
    },

    # CUSTOMER DOMAIN
    "customer": {
        "id": "term:customer",
        "name": "Customer",
        "domain": "CUSTOMER",
        "definition": "Entity that purchases products or services",
        "synonyms": ["client", "account", "buyer", "subscriber"],
        "ambiguity_level": "HIGH",
        "disambiguation_required": True,
        "interpretations": [
            {
                "name": "Billing Account",
                "definition": "Entity responsible for payment",
                "table": "dim_customers",
                "column": "customer_id"
            },
            {
                "name": "Organization",
                "definition": "Parent company entity",
                "table": "dim_organizations",
                "column": "org_id"
            },
            {
                "name": "User",
                "definition": "Individual user of the product",
                "table": "dim_users",
                "column": "user_id"
            }
        ]
    },

    "churn": {
        "id": "term:churn",
        "name": "Churn",
        "domain": "CUSTOMER",
        "definition": "Loss of customers or revenue",
        "synonyms": ["attrition", "turnover", "cancellation"],
        "ambiguity_level": "HIGH",
        "disambiguation_required": True,
        "interpretations": [
            {
                "name": "Logo Churn",
                "definition": "Percentage of customers lost",
                "table": "fct_churn",
                "calculation": "churned_count / total_count"
            },
            {
                "name": "Revenue Churn",
                "definition": "Percentage of MRR lost",
                "table": "fct_revenue_churn",
                "calculation": "lost_mrr / starting_mrr"
            },
            {
                "name": "Net Revenue Churn",
                "definition": "Churn minus expansion",
                "table": "fct_revenue_churn",
                "calculation": "(lost_mrr - expansion_mrr) / starting_mrr"
            }
        ]
    },

    "active_customer": {
        "id": "term:active_customer",
        "name": "Active Customer",
        "domain": "CUSTOMER",
        "definition": "Customer currently engaged with the product",
        "synonyms": ["current customer", "paying customer"],
        "ambiguity_level": "MEDIUM",
        "interpretations": [
            {
                "name": "Has Active Subscription",
                "condition": "subscription_status = 'active'"
            },
            {
                "name": "Recent Login",
                "condition": "last_login >= DATE_SUB(TODAY, 30)"
            },
            {
                "name": "Recent Purchase",
                "condition": "last_order >= DATE_SUB(TODAY, 90)"
            }
        ]
    }
}

# Cross-domain relationships
DOMAIN_RELATIONSHIPS = [
    {"from": "CUSTOMER", "to": "FINANCE", "type": "GENERATES", "label": "generates revenue"},
    {"from": "PRODUCT", "to": "CUSTOMER", "type": "USED_BY", "label": "used by customers"},
    {"from": "MARKETING", "to": "CUSTOMER", "type": "ACQUIRES", "label": "acquires customers"},
    {"from": "OPERATIONS", "to": "CUSTOMER", "type": "SUPPORTS", "label": "supports customers"},
]

def get_term_with_disambiguation(term_name: str) -> dict:
    """Get term data including disambiguation options if needed."""
    term = GLOSSARY_TERMS.get(term_name.lower())
    if not term:
        return None

    if term.get("disambiguation_required"):
        return {
            **term,
            "requires_clarification": True,
            "clarification_options": term.get("interpretations", [])
        }
    return term
```

### 6.2 Test Scenarios Fixture

```python
"""
Test scenarios for NL2SQL disambiguation and resolution.
"""

DISAMBIGUATION_SCENARIOS = [
    {
        "id": "revenue_ambiguous",
        "question": "What was our revenue last quarter?",
        "expected_behavior": "ASK_CLARIFICATION",
        "clarification": {
            "term": "revenue",
            "options": ["gross_revenue", "net_revenue", "arr"]
        },
        "after_clarification": {
            "gross_revenue": {
                "tables": ["fct_revenue"],
                "sql_contains": "gross_amount"
            },
            "net_revenue": {
                "tables": ["fct_net_revenue"],
                "sql_contains": "net_amount"
            },
            "arr": {
                "tables": ["fct_arr"],
                "sql_contains": "arr_value"
            }
        }
    },
    {
        "id": "customer_count_ambiguous",
        "question": "How many customers do we have?",
        "expected_behavior": "ASK_CLARIFICATION",
        "clarification": {
            "term": "customer",
            "options": ["billing_account", "organization", "user"]
        }
    },
    {
        "id": "churn_ambiguous",
        "question": "What's our churn rate?",
        "expected_behavior": "ASK_CLARIFICATION",
        "clarification": {
            "term": "churn",
            "options": ["logo_churn", "revenue_churn", "net_churn"]
        }
    },
    {
        "id": "synonym_resolution_sales",
        "question": "Show me our sales by region",
        "expected_behavior": "RESOLVE_SYNONYM",
        "resolved_term": "revenue",
        "then_behavior": "ASK_CLARIFICATION"  # revenue is still ambiguous
    },
    {
        "id": "synonym_resolution_clients",
        "question": "List our top clients",
        "expected_behavior": "RESOLVE_SYNONYM",
        "resolved_term": "customer",
        "then_behavior": "ASK_CLARIFICATION"  # customer is ambiguous
    },
    {
        "id": "unambiguous_mrr",
        "question": "What's our MRR this month?",
        "expected_behavior": "PROCEED",
        "expected_tables": ["fct_mrr"],
        "expected_sql_contains": ["mrr_amount", "DATE_TRUNC"]
    },
    {
        "id": "unambiguous_with_qualifier",
        "question": "What was our gross revenue last quarter?",
        "expected_behavior": "PROCEED",  # "gross" removes ambiguity
        "expected_tables": ["fct_revenue"],
        "expected_sql_contains": ["gross_amount"]
    }
]

NO_CLARIFICATION_SCENARIOS = [
    {
        "id": "specific_mrr",
        "question": "Show MRR trend",
        "reason": "MRR is unambiguous",
        "expected_tables": ["fct_mrr"]
    },
    {
        "id": "qualified_revenue",
        "question": "What's our net revenue?",
        "reason": "'net' qualifier removes ambiguity",
        "expected_tables": ["fct_net_revenue"]
    },
    {
        "id": "specific_metric",
        "question": "Calculate ARR by segment",
        "reason": "ARR is a specific metric",
        "expected_tables": ["fct_arr", "dim_customers"]
    }
]
```

---

## 7. Implementation Plan

### Phase 1: Glossary & Ontology (12 hours)
- [ ] Create comprehensive glossary fixture file
- [ ] Define all ambiguous terms with interpretations
- [ ] Build synonym mappings
- [ ] Create hierarchy structure
- [ ] Define cross-domain relationships
- [ ] Write unit tests for glossary resolution

### Phase 2: dbt Test Project (15 hours)
- [ ] Create enterprise_analytics dbt project structure
- [ ] Implement 15 staging models
- [ ] Implement 12 intermediate models
- [ ] Implement 23 mart models
- [ ] Add semantic layer definitions
- [ ] Add comprehensive documentation
- [ ] Create mock data for all tables

### Phase 3: Test Scenarios (8 hours)
- [ ] Document 30+ disambiguation scenarios
- [ ] Create expected output fixtures
- [ ] Implement scenario validation tests
- [ ] Add hierarchy navigation tests
- [ ] Add cross-domain resolution tests

### Phase 4: Integration (5 hours)
- [ ] Integrate fixtures with NL2SQL parse endpoint
- [ ] Update ambiguity detection logic
- [ ] Add clarification question generation
- [ ] End-to-end testing

---

## 8. Files to Create

```
tests/fixtures/
├── glossary_fixtures.py          # Existing - EXTEND
├── ontology_fixtures.py          # NEW - Full ontology
├── disambiguation_scenarios.py   # NEW - Test scenarios
├── synonym_mappings.py           # NEW - Synonym data
│
├── dbt/
│   └── enterprise_analytics/     # NEW - Complex dbt project
│       ├── dbt_project.yml
│       ├── models/
│       │   ├── staging/          # 15 models
│       │   ├── intermediate/     # 12 models
│       │   └── marts/            # 23 models
│       ├── semantic/
│       └── tests/
│
└── README.md                     # Update with new fixtures

tests/unit/
├── test_disambiguation.py        # NEW - Disambiguation tests
├── test_synonym_resolution.py    # NEW - Synonym tests
└── test_hierarchy_navigation.py  # NEW - Hierarchy tests
```

---

## 9. Success Metrics

| Metric | Current | Target |
|--------|---------|--------|
| Ambiguous glossary terms | 0 | 20+ |
| Synonym mappings | ~10 | 100+ |
| Ontology hierarchy depth | 1 | 3+ |
| dbt test models | 6 | 50+ |
| Disambiguation test cases | 0 | 30+ |
| Cross-domain relationships | 0 | 10+ |

---

**Document Status**: Draft
**Author**: Claude
**Created**: 2026-01-13
