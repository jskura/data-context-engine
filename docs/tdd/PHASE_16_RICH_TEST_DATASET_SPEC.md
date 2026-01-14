# Phase 16: Rich Test Dataset & Ontology - Comprehensive Specification

**Status**: Final Specification - Ready for Implementation
**Created**: 2026-01-13
**Priority**: High (Critical for NL2SQL validation)
**Estimated Effort**: 50-60 hours (increased from 30-40 due to expanded scope)
**Dependencies**: Neo4j adapter, NL2SQL service, Context generation, LLM clients

---

## 1. Executive Summary

### 1.1 Vision
Create the **most comprehensive NL2SQL disambiguation test dataset** in the industry, focusing on **maximum ambiguity richness** to stress-test semantic understanding, role-based personalization, and multi-turn conversation flows.

### 1.2 Core Philosophy
**"Ambiguity is the feature, not the bug"** - This dataset intentionally creates scenarios where multiple valid interpretations exist, testing the system's ability to clarify, remember preferences, and adapt to user context.

### 1.3 Key Design Decisions (From Interview)

| Decision Area | Choice | Rationale |
|---------------|--------|-----------|
| **Memory Strategy** | Query pattern context with intelligent expiration | Balances UX (remembers) with safety (re-asks when risky) |
| **Multi-ambiguity** | Best guess with confidence + user refinement | Speed + transparency. 60% confidence threshold triggers clarification |
| **Role Defaults** | Simple departments (Finance/Sales/Product/Ops) | Practical, easy to implement, covers 80% of use cases |
| **Schema Drift** | Fail fast with clear error | Ontology is ground truth. No guessing on missing tables |
| **Performance** | No hard limit initially | Optimize later after establishing correctness baseline |
| **Synonym Handling** | Stemming/lemmatization + LLM semantic matching | Best of both: rule-based precision + ML flexibility |
| **Test Realism** | Realistic SaaS company (Stripe/Shopify-like) | Practical patterns, familiar to users, easier to understand |
| **Cross-Domain Joins** | Graph-based path discovery with FK analysis | Dynamic, flexible, uses relationship metadata |
| **Temporal Complexity** | Type 2 SCDs for customer attributes | Realistic historical tracking without over-complicating |
| **Success Metric** | **Ambiguity richness** (# of disambiguation scenarios) | Aligns with core value prop of the dataset |
| **Versioning** | Multiple parallel datasets (v1, v2, v3) | Enables regression testing across ontology versions |
| **Data Quality** | Pristine data only | Focus on semantic testing, not data quality testing |
| **Extensibility** | Reference implementation only | Others can learn from it, but we don't support extensions |

---

## 2. Functional Requirements

### 2.1 Memory & Preference Management

#### 2.1.1 Query Pattern Context Memory
**Behavior**: System remembers user clarifications within similar query patterns

**Storage**:
```python
{
  "user_id": "user123",
  "preference_id": "pref_revenue_001",
  "term": "revenue",
  "resolved_to": "gross_revenue",
  "query_pattern": "revenue + time_period",  # Generalized pattern
  "created_at": "2026-01-15T10:30:00Z",
  "expires_on": null,  # Set by expiration triggers
  "confidence": 0.85,  # How confident we are this preference is still valid
  "usage_count": 12,  # Times this preference was applied
  "corrections": 0  # Times user overrode this preference
}
```

#### 2.1.2 Intelligent Expiration Triggers

Preferences expire when ANY of these conditions met:

**Trigger 1: User Corrects SQL**
```yaml
scenario: user_correction
condition: |
  System generates SQL using fct_revenue.gross_amount (based on preference)
  User edits SQL to use fct_net_revenue.net_amount
action:
  - Invalidate "revenue = gross_revenue" preference
  - Ask for re-clarification on next "revenue" query
  - Track: user preference may have shifted
```

**Trigger 2: Role/Department Change**
```yaml
scenario: role_switch
condition: |
  User was in "Sales" department (preference: revenue = ARR)
  User switches to "Finance" department
action:
  - Invalidate all role-specific preferences
  - Re-ask clarifications for ambiguous terms
  - Load Finance department defaults
```

**Trigger 3: Schema Changes Detected**
```yaml
scenario: schema_drift
condition: |
  Preference maps to "fct_revenue.gross_amount"
  Column renamed to "fct_revenue.gross_revenue_amount"
action:
  - Mark preference as "needs_validation"
  - On next use, fail fast with error
  - Require admin to update ontology mappings
```

#### 2.1.3 Confidence Decay
```python
def calculate_preference_confidence(preference):
    """
    Confidence decreases over time and with corrections.

    Base confidence: 1.0 (100%)
    - Decay: -0.02 per week of inactivity
    - Penalty: -0.15 per user correction
    - Boost: +0.05 per successful use (max 0.95)

    Below 0.40: Preference expires automatically
    """
    age_weeks = (now() - preference.last_used).days / 7
    confidence = 1.0
    confidence -= (0.02 * age_weeks)  # Time decay
    confidence -= (0.15 * preference.corrections)  # Correction penalty
    confidence += min(0.05 * preference.usage_count, 0.30)  # Success boost

    return max(0.0, min(1.0, confidence))
```

### 2.2 Multi-Ambiguity Handling

#### 2.2.1 Confidence Scoring Model

**Formula**:
```python
def calculate_term_confidence(term, context):
    """
    Confidence = (Ontology Match * User History * Contextual Fit * Role Default)

    Returns: 0.0 to 1.0
    """
    scores = {
        'ontology_match': score_ontology_match(term),        # 0.4 weight
        'user_history': score_user_history(term, user_id),   # 0.3 weight
        'contextual_fit': score_context(term, query),        # 0.2 weight
        'role_default': score_role_default(term, user_role)  # 0.1 weight
    }

    confidence = (
        scores['ontology_match'] * 0.4 +
        scores['user_history'] * 0.3 +
        scores['contextual_fit'] * 0.2 +
        scores['role_default'] * 0.1
    )

    return confidence
```

**Scoring Components**:

1. **Ontology Match** (0.4 weight)
   - Direct term match: 1.0
   - Synonym match with stemming: 0.9
   - LLM semantic similarity >0.8: 0.85
   - Fuzzy match: 0.7
   - Multi-word partial match: 0.6

2. **User History** (0.3 weight)
   - Active preference exists: 1.0
   - Preference exists but low confidence: 0.6
   - Similar patterns in past: 0.5
   - No history: 0.3

3. **Contextual Fit** (0.2 weight)
   - Term appears with qualifiers ("gross revenue"): 1.0
   - Co-occurs with related terms ("revenue" + "COGS"): 0.8
   - In expected domain context (Finance query): 0.7
   - Generic context: 0.5

4. **Role Default** (0.1 weight)
   - Matches role's default interpretation: 1.0
   - Compatible with role: 0.7
   - No role-specific default: 0.5

#### 2.2.2 Confidence Threshold: 60%

**Decision Logic**:
```python
if confidence >= 0.60:
    # Proceed with best guess, show confidence badge
    proceed_with_interpretation(best_guess, confidence)
    show_confidence_ui("We're 75% confident you mean 'Gross Revenue'", allow_override=True)
else:
    # Trigger clarification
    ask_disambiguation_question(term, top_interpretations)
```

**Example Scenarios**:

| Query | Term | Confidence | Action |
|-------|------|------------|--------|
| "What's our gross revenue?" | revenue | 0.95 | Proceed (qualifier present) |
| "Show revenue by region" | revenue | 0.45 | **Clarify** (below threshold) |
| "What's our MRR?" | MRR | 1.0 | Proceed (unambiguous) |
| "Compare customer churn vs revenue" | customer | 0.55 | **Clarify** (below threshold) |
| "Compare customer churn vs revenue" | churn | 0.58 | **Clarify** (below threshold) |
| "Compare customer churn vs revenue" | revenue | 0.42 | **Clarify** (below threshold) |

**Multi-Term Query**:
```yaml
query: "Compare customer churn vs revenue growth"
ambiguous_terms: ["customer", "churn", "revenue"]
confidences: [0.55, 0.58, 0.42]

decision: "Best guess with confidence badges"
behavior:
  - Generate SQL using best guesses for all 3 terms
  - Show inline confidence indicators:
    * "customer" → "Billing Account" [55% confidence] [Change]
    * "churn" → "Logo Churn" [58% confidence] [Change]
    * "revenue" → "Gross Revenue" [42% confidence] [Change]
  - Allow user to click [Change] to refine any term
  - After user confirms/edits, save preferences for future
```

### 2.3 Role-Based Defaults

#### 2.3.1 Department Definitions

```python
DEPARTMENTS = {
    "FINANCE": {
        "name": "Finance",
        "aliases": ["finance", "accounting", "fp&a", "treasury"],
        "default_interpretations": {
            "revenue": "recognized_revenue",  # GAAP-compliant
            "cost": "fully_loaded_cost",      # Including overhead
            "customer": "billing_account",    # Who pays
            "margin": "net_margin"            # Bottom-line focus
        },
        "preferred_metrics": ["ARR", "gross_margin", "burn_rate"],
        "preferred_time_period": "fiscal_quarter"
    },

    "SALES": {
        "name": "Sales",
        "aliases": ["sales", "business_development", "revenue_team"],
        "default_interpretations": {
            "revenue": "arr",                 # Bookings focus
            "customer": "organization",       # Parent entity
            "active": "has_active_subscription",
            "churn": "logo_churn"            # Account count
        },
        "preferred_metrics": ["ARR", "pipeline", "win_rate"],
        "preferred_time_period": "calendar_quarter"
    },

    "PRODUCT": {
        "name": "Product",
        "aliases": ["product", "engineering", "product_management"],
        "default_interpretations": {
            "customer": "active_user",        # Individual users
            "usage": "feature_usage",         # Specific features
            "active": "recent_login",         # Engagement-based
            "adoption": "weekly_active_users"
        },
        "preferred_metrics": ["DAU", "retention", "feature_adoption"],
        "preferred_time_period": "week"
    },

    "OPERATIONS": {
        "name": "Operations",
        "aliases": ["operations", "support", "customer_success", "ops"],
        "default_interpretations": {
            "customer": "billing_account",    # Support tickets entity
            "active": "has_open_ticket",      # Support context
            "churn": "revenue_churn"          # Impact-based
        },
        "preferred_metrics": ["CSAT", "resolution_time", "ticket_volume"],
        "preferred_time_period": "month"
    }
}
```

#### 2.3.2 Transparent Role Indication

**UI Pattern**:
```
┌─────────────────────────────────────────────────────────┐
│ 🏢 Using Finance defaults                               │
│ Since you're in the Finance team, we assumed:           │
│ • "revenue" = Recognized Revenue (GAAP)                 │
│ • "quarter" = Fiscal Quarter (Oct-Dec for FY26-Q1)      │
│                                                          │
│ [✓ Looks good]  [Change defaults]                      │
└─────────────────────────────────────────────────────────┘
```

#### 2.3.3 Cross-Functional Query Handling

**Test Scenario**:
```yaml
user:
  id: "sarah_vp_sales"
  department: "SALES"
  secondary_roles: []

query: "What's our net margin by customer segment?"

analysis:
  - "net margin" is a FINANCE metric (not typical for Sales)
  - User's default for "customer" is "organization"
  - Finance default for "customer" is "billing_account"
  - Finance default for "margin" is "net_margin" (matches query)

behavior:
  show_role_mismatch_warning:
    title: "Using Finance Interpretation"
    message: |
      You asked about "net margin" which is typically a Finance metric.
      We'll use Finance's definition:
      • Net Margin = Net Income / Revenue (after all deductions)
      • Customer = Billing Account (not Organization)
    options:
      - "Use Finance definition" (recommended)
      - "Use Sales definition instead"
      - "Show both side-by-side"
```

### 2.4 Schema Drift Handling (Fail Fast)

#### 2.4.1 Validation on Query Execution

```python
def validate_ontology_mapping(term_mapping):
    """
    Validate that ontology mappings exist in actual database.
    Fail fast with clear error - NO GUESSING.
    """
    table_name = term_mapping.table
    column_name = term_mapping.column

    # Check table exists
    if not db_schema.table_exists(table_name):
        raise OntologyMismatchError(
            f"Ontology Error: Table '{table_name}' not found in database.\n"
            f"Term '{term_mapping.term}' maps to non-existent table.\n"
            f"Action: Contact data team to update ontology or restore table.\n"
            f"Error Code: ONTOLOGY_TABLE_MISSING"
        )

    # Check column exists
    if not db_schema.column_exists(table_name, column_name):
        raise OntologyMismatchError(
            f"Ontology Error: Column '{table_name}.{column_name}' not found.\n"
            f"Term '{term_mapping.term}' maps to non-existent column.\n"
            f"Available columns in {table_name}: {db_schema.list_columns(table_name)}\n"
            f"Action: Contact data team to update ontology or restore column.\n"
            f"Error Code: ONTOLOGY_COLUMN_MISSING"
        )

    # Check data type compatibility
    expected_type = term_mapping.data_type
    actual_type = db_schema.get_column_type(table_name, column_name)

    if not types_compatible(expected_type, actual_type):
        raise OntologyMismatchError(
            f"Ontology Error: Type mismatch for '{table_name}.{column_name}'.\n"
            f"Ontology expects: {expected_type}\n"
            f"Actual type: {actual_type}\n"
            f"Action: Contact data team to update ontology.\n"
            f"Error Code: ONTOLOGY_TYPE_MISMATCH"
        )

    return True  # Validation passed
```

#### 2.4.2 Error Messages to Users

**Good Error Message**:
```
❌ We couldn't complete your query

The business term "Revenue" in our glossary points to a database
column that no longer exists:

Expected: analytics.fct_revenue.gross_amount
Problem: Column 'gross_amount' not found in table 'fct_revenue'

This usually means the data model changed but the glossary wasn't
updated. Please contact the data team or try a different metric.

Available revenue metrics:
• MRR (Monthly Recurring Revenue) ✓
• ARR (Annual Recurring Revenue) ✓
• Net Revenue ✓

[Try ARR instead]  [Contact Data Team]
```

**Bad Error Message** (what we DON'T do):
```
Error: Column not found. Please try again.
```

#### 2.4.3 Test Dataset Coverage

**Ontology Validation Tests**:
```python
SCHEMA_DRIFT_TESTS = [
    {
        "id": "valid_mapping",
        "term": "mrr",
        "ontology_table": "fct_mrr",
        "ontology_column": "mrr_amount",
        "actual_schema_has_table": True,
        "actual_schema_has_column": True,
        "expected_result": "PROCEED"
    },
    {
        "id": "missing_table",
        "term": "ltv",
        "ontology_table": "fct_customer_ltv",  # Doesn't exist
        "ontology_column": "ltv_value",
        "actual_schema_has_table": False,
        "expected_error": "ONTOLOGY_TABLE_MISSING"
    },
    {
        "id": "missing_column",
        "term": "churn_rate",
        "ontology_table": "fct_churn",
        "ontology_column": "churn_pct",  # Column renamed to 'churn_rate'
        "actual_schema_has_table": True,
        "actual_schema_has_column": False,
        "expected_error": "ONTOLOGY_COLUMN_MISSING",
        "helpful_suggestion": "Did you mean 'churn_rate'?"
    },
    {
        "id": "type_mismatch",
        "term": "order_count",
        "ontology_table": "fct_orders",
        "ontology_column": "order_id",
        "ontology_expected_type": "INTEGER",
        "actual_type": "STRING",  # Changed to UUID string
        "expected_error": "ONTOLOGY_TYPE_MISMATCH"
    }
]
```

---

## 3. Synonym & Semantic Matching

### 3.1 Multi-Layer Matching Strategy

**Layer 1: Exact Match** (Confidence: 1.0)
```python
{"revenue": ["revenue"]}  # Direct hit
```

**Layer 2: Stemming/Lemmatization** (Confidence: 0.9)
```python
"revenues" → stem("revenues") → "revenue"
"customers" → lemma("customers") → "customer"
"sold" → lemma("sold") → "sell"
```

**Layer 3: Abbreviation Dictionary** (Confidence: 0.95)
```python
ABBREVIATIONS = {
    "arr": "annual_recurring_revenue",
    "mrr": "monthly_recurring_revenue",
    "ltv": "lifetime_value",
    "cac": "customer_acquisition_cost",
    "arpu": "average_revenue_per_user",
    "dau": "daily_active_users",
    "mau": "monthly_active_users",
    "gmv": "gross_merchandise_value",
    "aov": "average_order_value",
    "cogs": "cost_of_goods_sold"
}
```

**Layer 4: Business Jargon** (Confidence: 0.85)
```python
JARGON_MAPPINGS = {
    "top line": "revenue",
    "bottom line": "profit",
    "burn rate": "cash_burn",
    "runway": "months_of_cash",
    "stickiness": "retention",
    "land and expand": "expansion_revenue",
    "logo churn": "customer_churn",
    "seat expansion": "user_growth"
}
```

**Layer 5: LLM Semantic Similarity** (Confidence: 0.70-0.90)
```python
def llm_semantic_match(term, candidates):
    """
    Use LLM to compute semantic similarity.

    Prompt: "Which business term is most semantically similar to '{term}'?"
    Candidates: {candidates}

    Returns: [(candidate, similarity_score), ...]
    """
    prompt = f"""
    Given the user's query term: "{term}"

    Which of these business metrics is most similar?
    {json.dumps(candidates, indent=2)}

    Return JSON: {{"best_match": "<term>", "confidence": 0.0-1.0, "reasoning": "..."}}
    """

    response = llm_client.complete(prompt)
    return response
```

**Example LLM Matches**:
| User Term | LLM Best Match | Confidence | Reasoning |
|-----------|---------------|------------|-----------|
| "how much did we make" | revenue | 0.88 | Direct semantic equivalence |
| "customer loss" | churn | 0.92 | Loss implies attrition/churn |
| "best selling items" | top_products_by_revenue | 0.85 | 'Best' likely means revenue |
| "people who left" | churned_customers | 0.90 | 'Left' means churned |
| "income from subscriptions" | recurring_revenue | 0.87 | Subscription → recurring |

### 3.2 Multi-Word Concept Matching

**Test Cases**:
```yaml
multi_word_tests:
  - input: "customers who cancelled"
    expected_match: "churned_customers"
    confidence: 0.90
    method: "LLM semantic + context"

  - input: "products people buy most"
    expected_match: "top_products_by_quantity"
    confidence: 0.85
    method: "LLM multi-word understanding"

  - input: "revenue from new customers"
    expected_match: "new_customer_revenue"
    confidence: 0.88
    method: "Composite term resolution"

  - input: "average value per order"
    expected_match: "average_order_value"
    confidence: 0.92
    method: "Abbreviation expansion (AOV)"

  - input: "how fast are we growing"
    expected_match: "growth_rate"
    confidence: 0.80
    method: "LLM intent understanding"
```

### 3.3 Semantic Similarity Scoring

**Test Dataset Requirements**:
```python
SIMILARITY_TEST_CASES = [
    # High similarity (>0.85)
    ("income", "revenue", 0.95),
    ("sales", "revenue", 0.92),
    ("earnings", "revenue", 0.88),

    # Medium similarity (0.60-0.85)
    ("bookings", "revenue", 0.75),  # Related but different
    ("profit", "revenue", 0.65),    # Related but opposite side
    ("spend", "cost", 0.80),

    # Low similarity (<0.60)
    ("customer", "revenue", 0.40),  # Related via generates but different
    ("churn", "growth", 0.25),      # Opposite concepts
    ("product", "cost", 0.35),

    # False positives to avoid
    ("profit", "prophet", 0.05),    # Typo that shouldn't match
    ("cost", "coast", 0.05),        # Typo that shouldn't match
]
```

---

## 4. dbt Test Project: "ModernSaaS Analytics"

### 4.1 Company Persona

**ModernSaaS Inc.** - A fictional B2B SaaS company selling project management software
- 10,000+ customers
- $50M ARR
- Freemium + Paid tiers
- Multi-seat licensing
- Add-on modules (Time Tracking, Reporting, API Access)
- Data sources: Stripe (billing), Salesforce (CRM), Segment (product analytics), Zendesk (support)

### 4.2 Model Structure (50+ models)

```
models/
├── staging/                           # 15 models - Source-aligned
│   ├── _stg_sources.yml
│   ├── crm/
│   │   ├── stg_sfdc__accounts.sql         # Organizations
│   │   ├── stg_sfdc__contacts.sql         # Individual contacts
│   │   ├── stg_sfdc__opportunities.sql    # Sales pipeline
│   │   └── stg_sfdc__activities.sql       # Sales activities
│   │
│   ├── billing/
│   │   ├── stg_stripe__customers.sql      # Billing entities
│   │   ├── stg_stripe__subscriptions.sql  # Subscription records
│   │   ├── stg_stripe__invoices.sql       # Invoices & payments
│   │   └── stg_stripe__charges.sql        # Individual charges
│   │
│   ├── product/
│   │   ├── stg_segment__identifies.sql    # User identification
│   │   ├── stg_segment__tracks.sql        # Event tracking
│   │   ├── stg_segment__pages.sql         # Page views
│   │   └── stg_segment__users.sql         # User properties
│   │
│   └── support/
│       ├── stg_zendesk__tickets.sql       # Support tickets
│       ├── stg_zendesk__users.sql         # Support users
│       └── stg_zendesk__satisfaction.sql  # CSAT ratings
│
├── intermediate/                      # 12 models - Business logic
│   ├── customers/
│   │   ├── int_customer__spine.sql            # Master customer list
│   │   ├── int_customer__mrr_history.sql      # MRR over time (Type 2 SCD)
│   │   ├── int_customer__daily_usage.sql      # Daily aggregations
│   │   └── int_customer__health_signals.sql   # Churn risk indicators
│   │
│   ├── finance/
│   │   ├── int_revenue__daily.sql             # Daily revenue rollup
│   │   ├── int_revenue__cohorts.sql           # Cohort analysis
│   │   └── int_arr__movements.sql             # ARR changes (new/expansion/churn)
│   │
│   ├── product/
│   │   ├── int_feature__adoption.sql          # Feature usage metrics
│   │   ├── int_user__activity_daily.sql       # User engagement
│   │   └── int_session__facts.sql             # Session-level metrics
│   │
│   └── support/
│       ├── int_ticket__metrics.sql            # Ticket SLAs
│       └── int_csat__scores.sql               # Satisfaction trends
│
└── marts/                             # 23 models - Business-ready
    ├── core/                          # 6 models - Shared dimensions
    │   ├── dim_customers.sql              # Customer master (Type 2 SCD)
    │   ├── dim_users.sql                  # User master
    │   ├── dim_accounts.sql               # Account (org) master
    │   ├── dim_products.sql               # Product catalog
    │   ├── dim_plans.sql                  # Subscription plans
    │   └── dim_dates.sql                  # Date dimension
    │
    ├── finance/                       # 6 models
    │   ├── fct_revenue.sql                # Gross revenue (daily grain)
    │   ├── fct_net_revenue.sql            # Net revenue (after adjustments)
    │   ├── fct_mrr.sql                    # Monthly recurring revenue
    │   ├── fct_arr.sql                    # Annual recurring revenue
    │   ├── fct_revenue_recognition.sql    # GAAP revenue recognition
    │   └── rpt_revenue_waterfall.sql      # Revenue changes explained
    │
    ├── customer_success/              # 5 models
    │   ├── fct_customer_health.sql        # Customer health scores
    │   ├── fct_churn.sql                  # Logo churn events
    │   ├── fct_revenue_churn.sql          # Revenue churn metrics
    │   ├── fct_expansion.sql              # Expansion/upsell events
    │   └── rpt_customer_journey.sql       # Customer lifecycle view
    │
    ├── product/                       # 4 models
    │   ├── fct_usage.sql                  # Product usage events
    │   ├── fct_feature_usage.sql          # Feature-level usage
    │   ├── fct_adoption.sql               # Feature adoption funnel
    │   └── rpt_product_engagement.sql     # Engagement dashboard
    │
    └── support/                       # 2 models
        ├── fct_tickets.sql                # Support ticket facts
        └── rpt_support_metrics.sql        # Support KPIs
```

### 4.3 Type 2 SCD Implementation

**dim_customers.sql** (Slowly Changing Dimension):
```sql
{{
  config(
    materialized='incremental',
    unique_key='customer_key',
    on_schema_change='fail'
  )
}}

WITH customer_changes AS (
  SELECT
    customer_id,
    account_name,
    segment,              -- Can change: SMB → Enterprise
    industry,
    country,
    is_active,
    plan_tier,            -- Can change: Basic → Pro → Enterprise
    monthly_spend_tier,   -- Can change based on MRR
    valid_from,
    COALESCE(valid_to, '2099-12-31') AS valid_to,
    CASE
      WHEN valid_to IS NULL THEN TRUE
      ELSE FALSE
    END AS is_current
  FROM {{ ref('int_customer__spine') }}
)

SELECT
  {{ dbt_utils.generate_surrogate_key(['customer_id', 'valid_from']) }} AS customer_key,
  customer_id,
  account_name,
  segment,
  industry,
  country,
  is_active,
  plan_tier,
  monthly_spend_tier,
  valid_from,
  valid_to,
  is_current,

  -- Audit columns
  CURRENT_TIMESTAMP() AS _loaded_at
FROM customer_changes

{% if is_incremental() %}
WHERE valid_from > (SELECT MAX(valid_from) FROM {{ this }})
{% endif %}
```

**Test Query Using Type 2 SCD**:
```sql
-- "What was the customer segment distribution in Q1 2024?"
SELECT
  c.segment,
  COUNT(DISTINCT c.customer_id) AS customer_count,
  SUM(m.mrr_amount) AS total_mrr
FROM {{ ref('dim_customers') }} c
INNER JOIN {{ ref('fct_mrr') }} m
  ON c.customer_id = m.customer_id
  AND m.month_date BETWEEN c.valid_from AND c.valid_to  -- Point-in-time join
WHERE m.month_date BETWEEN '2024-01-01' AND '2024-03-31'
  AND c.is_active = TRUE
GROUP BY c.segment
ORDER BY total_mrr DESC
```

### 4.4 Deep Lineage Example (6+ hops)

**Question**: "Show me recognized revenue by customer segment"

**Lineage Path**:
```
[RAW] raw_stripe_invoices (BigQuery external table)
  ↓ (deduplicated, typed)
[STAGING] stg_stripe__invoices
  ↓ (joined with payments)
[STAGING] stg_stripe__charges
  ↓ (aggregated daily)
[INTERMEDIATE] int_revenue__daily
  ↓ (net of refunds/credits)
[MART] fct_net_revenue
  ↓ (GAAP adjustments, deferred revenue)
[MART] fct_revenue_recognition
  ↓ (joined with Type 2 SCD)
[DIMENSION] dim_customers (point-in-time segment)
  ↓ (final aggregation)
[RESULT] Revenue by Segment

Total Hops: 7
```

### 4.5 Non-Obvious Naming Patterns

**Challenge**: Test if NL2SQL can find the right table when naming isn't obvious

| User Asks | Obvious Name | Actual Model Name | Why Non-Obvious |
|-----------|--------------|-------------------|-----------------|
| "Show me customers" | `dim_customers` | `dim_customers` ✓ | (Actually obvious) |
| "Show me billing accounts" | `dim_billing_accounts` | `dim_customers` | Customers ARE billing accounts |
| "Show me companies" | `dim_companies` | `dim_accounts` | Salesforce calls them "accounts" |
| "Show me users" | `dim_users` | `dim_users` ✓ | (Obvious) |
| "Show me subscribers" | `dim_subscribers` | `dim_customers WHERE has_subscription` | Filtered view |
| "Show me monthly revenue" | `fct_monthly_revenue` | `fct_mrr` | Industry acronym |
| "Show me subscription revenue" | `fct_subscription_revenue` | `fct_arr` | Annual view used |
| "Show me total sales" | `fct_sales` | `fct_revenue` | Finance uses "revenue" |
| "Show me invoices sent" | `fct_invoices` | `fct_revenue` | Invoices = revenue events |
| "Show me customer cancellations" | `fct_cancellations` | `fct_churn` | Industry term is "churn" |
| "Show me ticket requests" | `fct_ticket_requests` | `fct_tickets` | "Request" implied |

---

## 5. Ambiguous Terms Catalog (Extended)

### 5.1 Financial Terms (8 terms)

| Term | Interpretations | Disambiguation Question |
|------|----------------|------------------------|
| **Revenue** | 1. Gross Revenue<br>2. Net Revenue<br>3. Recognized Revenue<br>4. ARR<br>5. MRR | "Which type of revenue?" |
| **Cost** | 1. COGS<br>2. CAC<br>3. Operating Expenses<br>4. Fully Loaded Cost | "What type of cost?" |
| **Margin** | 1. Gross Margin<br>2. Net Margin<br>3. Contribution Margin<br>4. EBITDA Margin | "Which margin calculation?" |
| **Growth** | 1. Revenue Growth<br>2. Customer Growth<br>3. User Growth<br>4. ARR Growth | "What metric's growth?" |
| **Profit** | 1. Gross Profit<br>2. Operating Profit<br>3. Net Income<br>4. EBITDA | "Which profitability metric?" |
| **Burn** | 1. Cash Burn<br>2. Net Burn<br>3. Gross Burn | "Which burn rate?" |
| **Bookings** | 1. New Bookings<br>2. Total Contract Value<br>3. Annual Contract Value | "How to measure bookings?" |
| **Payment** | 1. Payment Amount<br>2. Payment Count<br>3. Failed Payments | "What about payments?" |

### 5.2 Customer Terms (7 terms)

| Term | Interpretations | Disambiguation Question |
|------|----------------|------------------------|
| **Customer** | 1. Billing Account<br>2. Organization<br>3. User<br>4. Active Subscriber | "How do you define customer?" |
| **Active** | 1. Has Active Subscription<br>2. Recent Login (30d)<br>3. Recent Purchase (90d)<br>4. Not Churned | "What makes a customer active?" |
| **Churn** | 1. Logo Churn<br>2. Revenue Churn<br>3. Net Revenue Churn<br>4. User Churn | "How to measure churn?" |
| **Retention** | 1. Logo Retention<br>2. Revenue Retention<br>3. Net Dollar Retention<br>4. User Retention | "Which retention metric?" |
| **Lifetime Value** | 1. LTV (simple)<br>2. Predicted LTV<br>3. Cohort LTV | "How to calculate LTV?" |
| **Segment** | 1. By Size (SMB/Enterprise)<br>2. By Industry<br>3. By Geography<br>4. By Value (High/Med/Low) | "Which segmentation?" |
| **New Customer** | 1. New This Period<br>2. First-time Purchaser<br>3. Reactivated<br>4. Expansion | "What counts as new?" |

### 5.3 Product Terms (5 terms)

| Term | Interpretations | Disambiguation Question |
|------|----------------|------------------------|
| **Product** | 1. SKU<br>2. Product Line<br>3. Plan/Tier<br>4. Feature<br>5. Module | "Which product level?" |
| **Usage** | 1. API Calls<br>2. Feature Usage<br>3. Session Count<br>4. Storage<br>5. Seat Utilization | "What type of usage?" |
| **Adoption** | 1. Feature Adoption<br>2. Product Adoption<br>3. Plan Adoption | "Adoption of what?" |
| **Engagement** | 1. Login Frequency<br>2. Feature Touches<br>3. Time Spent<br>4. Actions Per Session | "How to measure engagement?" |
| **Conversion** | 1. Free to Paid<br>2. Trial to Paid<br>3. Tier Upgrade | "What conversion?" |

### 5.4 Temporal Terms (5 terms)

| Term | Interpretations | Disambiguation Question |
|------|----------------|------------------------|
| **Quarter** | 1. Calendar Quarter<br>2. Fiscal Quarter<br>3. Trailing 90 Days<br>4. Same Quarter Last Year | "Which quarter definition?" |
| **Month** | 1. Previous Calendar Month<br>2. Last 30 Days<br>3. Month-to-Date<br>4. Same Month Last Year | "Which month period?" |
| **Year** | 1. Calendar Year<br>2. Fiscal Year<br>3. Trailing 12 Months<br>4. Year-over-Year | "Which year definition?" |
| **Last** | 1. Most Recent Complete<br>2. Previous Period<br>3. Trailing N days | "Last how?" |
| **Current** | 1. Current Complete Period<br>2. Period-to-Date<br>3. Rolling Window | "Current as of when?" |

### 5.5 Operational Terms (5 terms)

| Term | Interpretations | Disambiguation Question |
|------|----------------|------------------------|
| **Ticket** | 1. All Tickets<br>2. Open Tickets<br>3. Resolved Tickets<br>4. By Priority | "Which tickets?" |
| **Response Time** | 1. First Response<br>2. Average Response<br>3. Time to Resolution | "Which time metric?" |
| **Satisfaction** | 1. CSAT Score<br>2. NPS<br>3. CES (Effort Score) | "Which satisfaction metric?" |
| **Volume** | 1. Ticket Volume<br>2. User Volume<br>3. Order Volume | "Volume of what?" |
| **Trend** | 1. Linear Trend<br>2. Moving Average<br>3. Year-over-Year<br>4. Period-over-Period | "Which trend calculation?" |

**Total**: 30 ambiguous terms

---

## 6. Test Scenarios (60+ scenarios)

### 6.1 Disambiguation Scenarios (20)

```yaml
disambiguation_tests:
  # FINANCIAL
  - id: "revenue_no_qualifier"
    query: "What was our revenue last quarter?"
    ambiguous_terms: ["revenue", "quarter"]
    expected_behavior: "CLARIFY_BOTH"

  - id: "revenue_with_qualifier"
    query: "What was our gross revenue last quarter?"
    ambiguous_terms: ["quarter"]  # "gross" resolves revenue
    expected_behavior: "CLARIFY_QUARTER_ONLY"

  - id: "cost_ambiguous"
    query: "Show me our cost breakdown"
    ambiguous_terms: ["cost"]
    clarification_options: ["COGS", "CAC", "Operating Expenses", "Fully Loaded"]

  - id: "margin_analysis"
    query: "Calculate margin by product"
    ambiguous_terms: ["margin", "product"]
    expected_behavior: "CLARIFY_BOTH"

  # CUSTOMER
  - id: "customer_count"
    query: "How many customers do we have?"
    ambiguous_terms: ["customer"]
    clarification_options: ["Billing Accounts", "Organizations", "Active Users"]

  - id: "active_customer"
    query: "Show me active customers"
    ambiguous_terms: ["active", "customer"]
    expected_behavior: "CLARIFY_BOTH"

  - id: "churn_rate"
    query: "What's our churn rate?"
    ambiguous_terms: ["churn"]
    clarification_options: ["Logo Churn", "Revenue Churn", "Net Churn"]

  # PRODUCT
  - id: "product_usage"
    query: "Show me product usage"
    ambiguous_terms: ["product", "usage"]
    expected_behavior: "CLARIFY_BOTH"

  - id: "adoption_metrics"
    query: "What's our adoption rate?"
    ambiguous_terms: ["adoption"]
    clarification_options: ["Feature Adoption", "Product Adoption", "Plan Adoption"]

  # TEMPORAL
  - id: "last_month_ambiguous"
    query: "Show revenue for last month"
    ambiguous_terms: ["revenue", "last month"]
    expected_behavior: "CLARIFY_BOTH"

  # MULTI-TERM AMBIGUITY
  - id: "complex_multi_term"
    query: "Compare customer churn vs revenue growth"
    ambiguous_terms: ["customer", "churn", "revenue", "growth"]
    expected_behavior: "BEST_GUESS_WITH_CONFIDENCE"
    confidence_thresholds: {
      "customer": 0.55,
      "churn": 0.58,
      "revenue": 0.42,
      "growth": 0.65
    }
    expected_clarifications: ["revenue"]  # Only this below 60%
```

### 6.2 Synonym Resolution Tests (15)

```yaml
synonym_tests:
  # Exact synonyms
  - input: "Show me our sales"
    synonym: "sales"
    resolves_to: "revenue"
    method: "EXPLICIT_SYNONYM"
    still_ambiguous: true  # revenue is ambiguous

  - input: "List our clients"
    synonym: "clients"
    resolves_to: "customer"
    method: "EXPLICIT_SYNONYM"
    still_ambiguous: true

  # Stemming
  - input: "How many customers did we lose?"
    synonym: "customers"
    resolves_to: "customer"
    method: "STEMMING"

  - input: "Show me revenues by region"
    synonym: "revenues"
    resolves_to: "revenue"
    method: "STEMMING"

  # Abbreviations
  - input: "What's our ARR?"
    synonym: "ARR"
    resolves_to: "annual_recurring_revenue"
    method: "ABBREVIATION"
    still_ambiguous: false  # ARR is specific

  - input: "Calculate MRR growth"
    synonym: "MRR"
    resolves_to: "monthly_recurring_revenue"
    method: "ABBREVIATION"

  # Business jargon
  - input: "Show me our top line"
    synonym: "top line"
    resolves_to: "revenue"
    method: "JARGON"
    still_ambiguous: true

  - input: "What's our burn rate?"
    synonym: "burn rate"
    resolves_to: "cash_burn"
    method: "JARGON"
    still_ambiguous: true  # gross vs net burn

  # LLM semantic matching
  - input: "How much did we make last month?"
    synonym: "how much did we make"
    resolves_to: "revenue"
    method: "LLM_SEMANTIC"
    confidence: 0.88

  - input: "Show me customer loss"
    synonym: "customer loss"
    resolves_to: "churn"
    method: "LLM_SEMANTIC"
    confidence: 0.92

  - input: "Best selling products"
    synonym: "best selling"
    resolves_to: "top_products_by_revenue"
    method: "LLM_MULTI_WORD"
    confidence: 0.85

  # Multi-word concepts
  - input: "Customers who cancelled their subscription"
    synonym: "customers who cancelled"
    resolves_to: "churned_customers"
    method: "LLM_MULTI_WORD"
    confidence: 0.90

  - input: "Revenue from new customers"
    synonym: "revenue from new customers"
    resolves_to: "new_customer_revenue"
    method: "COMPOSITE_TERM"
    confidence: 0.87
```

### 6.3 Role-Based Default Tests (10)

```yaml
role_tests:
  # Finance defaults
  - user_role: "FINANCE"
    query: "Show me revenue by quarter"
    default_interpretations:
      revenue: "recognized_revenue"
      quarter: "fiscal_quarter"
    ui_shows: "Using Finance defaults: Recognized Revenue, Fiscal Quarters"

  - user_role: "FINANCE"
    query: "Calculate customer lifetime value"
    default_interpretations:
      customer: "billing_account"
      lifetime_value: "ltv_simple"

  # Sales defaults
  - user_role: "SALES"
    query: "Show me revenue by quarter"
    default_interpretations:
      revenue: "arr"  # Different from Finance!
      quarter: "calendar_quarter"
    ui_shows: "Using Sales defaults: ARR, Calendar Quarters"

  - user_role: "SALES"
    query: "How many active customers do we have?"
    default_interpretations:
      customer: "organization"
      active: "has_active_subscription"

  # Cross-functional query warning
  - user_role: "SALES"
    query: "What's our net margin?"  # Finance metric
    expected_warning: true
    warning_message: |
      "Net margin" is typically a Finance metric.
      Using Finance definition: Net Income / Revenue
    options:
      - "Use Finance definition (recommended)"
      - "Cancel and rephrase"

  - user_role: "PRODUCT"
    query: "Show me customer churn"  # Customer Success metric
    expected_warning: true
    warning_message: "Churn is typically measured by Customer Success team"

  # Product defaults
  - user_role: "PRODUCT"
    query: "Show me active users"
    default_interpretations:
      active: "recent_login_30d"
      users: "individual_users"

  - user_role: "PRODUCT"
    query: "Feature adoption rate"
    default_interpretations:
      adoption: "feature_adoption"
      rate: "percent_users_using_feature"
```

### 6.4 Preference Memory Tests (10)

```yaml
memory_tests:
  # Basic preference storage
  - scenario: "user_clarifies_revenue"
    session_id: "sess_001"
    user_id: "user_123"
    query_1: "What was our revenue last quarter?"
    clarification: "Gross Revenue"
    query_2: "Show me revenue by region"  # Same session
    expected_behavior: "USE_PREFERENCE"  # No re-ask

  # Preference expiration on correction
  - scenario: "user_corrects_sql"
    session_id: "sess_002"
    user_id: "user_123"
    query: "Show me revenue"
    system_uses: "fct_revenue.gross_amount"  # Based on preference
    user_edits_to: "fct_net_revenue.net_amount"
    expected_action: "INVALIDATE_PREFERENCE"
    next_query: "What's Q2 revenue?"
    expected_behavior: "RE_ASK_CLARIFICATION"

  # Preference across sessions
  - scenario: "preference_persists"
    session_1:
      query: "Show revenue"
      clarification: "Gross Revenue"
    session_2:  # Different day
      query: "What's our revenue?"
      expected_behavior: "USE_PREFERENCE"
      ui_shows: "Using your preference: Gross Revenue [Change]"

  # Role change invalidates preferences
  - scenario: "role_change"
    user_id: "user_123"
    initial_role: "SALES"
    initial_preference: "revenue = ARR"
    role_changes_to: "FINANCE"
    next_query: "Show revenue"
    expected_behavior: "RE_ASK"  # Don't use Sales preference in Finance

  # Confidence decay
  - scenario: "old_preference_low_confidence"
    preference_age: "90 days"
    preference_usage_count: 0  # Not used in 90 days
    calculated_confidence: 0.28  # Below 0.40 threshold
    next_query: "Show revenue"
    expected_behavior: "RE_ASK"  # Preference too old
```

### 6.5 Cross-Domain Join Tests (10)

```yaml
cross_domain_tests:
  # Finance + Customer
  - query: "Show me revenue by customer segment"
    domains: ["FINANCE", "CUSTOMER"]
    entities_needed:
      - "fct_revenue" (Finance)
      - "dim_customers" (Customer)
    join_paths_found:
      - path: "fct_revenue.customer_id = dim_customers.customer_id"
        hops: 1
        confidence: 0.95
        reason: "Direct foreign key"
    expected_join: "via customer_id"

  # Finance + Product
  - query: "Revenue by product line"
    domains: ["FINANCE", "PRODUCT"]
    entities_needed:
      - "fct_revenue"
      - "dim_products"
    join_paths_found:
      - path_1: "fct_revenue.product_id = dim_products.product_id"
        hops: 1
        confidence: 0.98
      - path_2: "fct_revenue.order_id → fct_orders.order_id → dim_products"
        hops: 2
        confidence: 0.75
    expected_join: "path_1"  # Prefer direct FK

  # Customer + Product + Finance (3-way)
  - query: "Customer churn by product usage"
    domains: ["CUSTOMER", "PRODUCT", "FINANCE"]
    entities_needed:
      - "fct_churn"
      - "fct_usage"
      - "dim_customers"
    join_paths_found:
      - path: |
          fct_churn.customer_id = dim_customers.customer_id
          dim_customers.customer_id = fct_usage.customer_id
        hops: 2
        confidence: 0.92

  # Ambiguous join path
  - query: "Revenue per organization"
    domains: ["FINANCE", "CUSTOMER"]
    entities_needed:
      - "fct_revenue"
      - "dim_accounts" (organizations)
    join_paths_found:
      - path_1: "fct_revenue.customer_id → dim_customers.account_id = dim_accounts.account_id"
        hops: 2
        confidence: 0.88
        note: "Via billing account (1 customer per org)"
      - path_2: "fct_revenue.user_id → dim_users.account_id = dim_accounts.account_id"
        hops: 2
        confidence: 0.82
        note: "Via user's organization (many users per org)"
    expected_behavior: "SHOW_BOTH_OPTIONS"
    ui_shows: |
      Multiple ways to join:
      • Via Billing Account (recommended) - 1 account per org
      • Via Users - rollup all users in org
```

### 6.6 Type 2 SCD / Temporal Tests (5)

```yaml
type2_scd_tests:
  # Point-in-time customer attribute
  - query: "What was customer segment distribution in Q1 2024?"
    uses_type2: true
    entity: "dim_customers"
    join_condition: |
      m.month_date BETWEEN c.valid_from AND c.valid_to
    reason: "Customer segments change over time, need historical value"
    test_scenario:
      - customer_id: "cust_001"
        segment_in_q1_2024: "SMB"
        segment_in_q2_2024: "Enterprise"  # Upgraded
        query_result_q1: "SMB"  # Uses historical
        query_result_q2: "Enterprise"

  # Current vs historical
  - query: "Show current customers who were SMB last year"
    uses_type2: true
    logic: |
      Join current dim_customers (is_current = true)
      WITH historical dim_customers (valid_from in 2024)
      WHERE historical.segment = 'SMB'
      AND current.segment != 'SMB'
    expected_result: "Customers who upgraded from SMB"

  # Revenue attribution at point-in-time
  - query: "Revenue by customer segment in Q4 2023"
    uses_type2: true
    importance: |
      Must use customer's segment AS OF Q4 2023,
      not their current segment
    test_case:
      customer: "cust_002"
      segment_q4_2023: "SMB"
      segment_current: "Enterprise"
      revenue_q4_2023: "$5,000"
      expected_attribution: "SMB"  # Not Enterprise!
```

---

## 7. Implementation Specification

### 7.1 File Structure

```
tests/fixtures/
├── ontology/
│   ├── glossary_terms.py              # 30+ ambiguous terms
│   ├── synonyms.py                    # 100+ synonym mappings
│   ├── abbreviations.py               # Business acronyms
│   ├── jargon.py                      # Business jargon mappings
│   ├── domain_relationships.py        # Cross-domain connections
│   └── role_defaults.py               # Department-specific defaults
│
├── test_scenarios/
│   ├── disambiguation.py              # 20 disambiguation scenarios
│   ├── synonyms.py                    # 15 synonym tests
│   ├── role_based.py                  # 10 role tests
│   ├── memory.py                      # 10 preference tests
│   ├── cross_domain.py                # 10 join path tests
│   └── temporal.py                    # 5 Type 2 SCD tests
│
├── dbt/
│   └── modern_saas_analytics/         # 50+ model dbt project
│       ├── dbt_project.yml
│       ├── packages.yml
│       ├── models/
│       │   ├── staging/ (15 models)
│       │   ├── intermediate/ (12 models)
│       │   └── marts/ (23 models)
│       ├── semantic/
│       │   ├── metrics.yml            # Semantic layer metrics
│       │   ├── dimensions.yml
│       │   └── explores.yml
│       ├── seeds/
│       │   ├── country_codes.csv
│       │   ├── industry_codes.csv
│       │   └── plan_features.csv
│       └── tests/
│
└── mock_data/
    ├── generate_customers.py          # 10,000 customers
    ├── generate_subscriptions.py      # Subscription events
    ├── generate_usage.py              # Usage events
    └── generate_support.py            # Support tickets
```

### 7.2 Glossary Term Schema

```python
from dataclasses import dataclass
from typing import List, Dict, Optional
from enum import Enum

class AmbiguityLevel(Enum):
    LOW = "LOW"       # 1-2 interpretations
    MEDIUM = "MEDIUM" # 2-3 interpretations
    HIGH = "HIGH"     # 4+ interpretations

class ConfidenceThreshold(Enum):
    STRICT = 0.80     # Conservative, more clarifications
    BALANCED = 0.60   # Default
    RELAXED = 0.40    # Aggressive, fewer clarifications

@dataclass
class TermInterpretation:
    """One possible interpretation of an ambiguous term."""
    name: str
    definition: str
    table: str
    column: Optional[str]
    calculation: Optional[str]
    example_value: Optional[str]
    typical_use_case: str
    department_preference: Optional[str]  # Which dept prefers this

@dataclass
class GlossaryTerm:
    """Rich glossary term with disambiguation metadata."""
    id: str
    name: str
    domain: str  # FINANCE, CUSTOMER, PRODUCT, OPERATIONS, MARKETING
    definition: str
    synonyms: List[str]
    abbreviations: List[str]
    jargon_mappings: List[str]

    # Hierarchy
    parent: Optional[str]
    children: List[str]
    level: int  # 0=root, 1=category, 2=subcategory, 3=leaf

    # Ambiguity
    ambiguity_level: AmbiguityLevel
    disambiguation_required: bool
    interpretations: List[TermInterpretation]

    # Defaults
    default_interpretation: Optional[str]
    role_defaults: Dict[str, str]  # role → interpretation_name

    # Usage patterns
    common_qualifiers: List[str]  # "gross", "net", "annual"
    common_time_periods: List[str]  # "monthly", "quarterly"
    common_aggregations: List[str]  # "sum", "average", "count"

    # Cross-domain
    cross_domain_relationships: List[Dict]

    # Metadata
    created_at: str
    updated_at: str
    version: str
```

### 7.3 Preference Storage Schema

```python
@dataclass
class UserPreference:
    """User's clarification preference for an ambiguous term."""
    preference_id: str
    user_id: str
    term: str
    resolved_to: str
    query_pattern: str  # Generalized pattern

    # Context
    role_at_creation: str
    created_at: datetime
    last_used: datetime
    usage_count: int
    corrections: int

    # Expiration
    expires_on: Optional[datetime]
    confidence: float  # 0.0 to 1.0
    is_valid: bool

    # Triggers
    invalidation_reason: Optional[str]  # "user_corrected", "role_changed", "schema_changed"

    # Metadata
    schema_version: str  # Track if schema changed

@dataclass
class PreferenceInvalidationEvent:
    """Log when/why preference was invalidated."""
    event_id: str
    preference_id: str
    trigger: str  # "user_correction", "role_change", "schema_drift"
    timestamp: datetime
    details: Dict
```

### 7.4 Confidence Scoring Implementation

```python
class ConfidenceScorer:
    """Calculate confidence scores for term interpretations."""

    def __init__(self,
                 ontology: OntologyService,
                 user_prefs: PreferenceService,
                 llm_client: LLMClient):
        self.ontology = ontology
        self.prefs = user_prefs
        self.llm = llm_client

    def score_term(self, term: str, context: QueryContext) -> float:
        """
        Calculate confidence score for a term interpretation.

        Returns: 0.0 to 1.0
        """
        scores = {}

        # Component 1: Ontology match (weight: 0.4)
        scores['ontology'] = self._score_ontology_match(term, context)

        # Component 2: User history (weight: 0.3)
        scores['history'] = self._score_user_history(term, context.user_id)

        # Component 3: Contextual fit (weight: 0.2)
        scores['context'] = self._score_contextual_fit(term, context)

        # Component 4: Role default (weight: 0.1)
        scores['role'] = self._score_role_default(term, context.user_role)

        # Weighted average
        confidence = (
            scores['ontology'] * 0.4 +
            scores['history'] * 0.3 +
            scores['context'] * 0.2 +
            scores['role'] * 0.1
        )

        return round(confidence, 2)

    def _score_ontology_match(self, term: str, context: QueryContext) -> float:
        """Score based on ontology matching."""
        # Direct term match
        if self.ontology.has_exact_term(term):
            return 1.0

        # Synonym with stemming
        stemmed = stem(term)
        if self.ontology.has_synonym(stemmed):
            return 0.9

        # LLM semantic similarity
        best_match = self.ontology.find_best_match(term)
        if best_match:
            similarity = self.llm.compute_similarity(term, best_match.name)
            return similarity * 0.85  # Cap at 0.85 for LLM matches

        # Fuzzy match
        fuzzy_match = self.ontology.fuzzy_search(term, threshold=0.8)
        if fuzzy_match:
            return 0.7

        return 0.3  # No good match

    def _score_user_history(self, term: str, user_id: str) -> float:
        """Score based on user's past clarifications."""
        pref = self.prefs.get_preference(user_id, term)

        if not pref:
            return 0.3  # No history

        if pref.is_valid and pref.confidence > 0.70:
            return 1.0  # Strong active preference

        if pref.confidence > 0.40:
            return 0.6  # Weak preference

        # Check similar patterns
        similar = self.prefs.find_similar_patterns(user_id, term)
        if similar:
            return 0.5

        return 0.3

    def _score_contextual_fit(self, term: str, context: QueryContext) -> float:
        """Score based on query context."""
        score = 0.5  # Base

        # Has qualifier? ("gross revenue", "net margin")
        if self._has_qualifier(term, context.query):
            score = 1.0

        # Co-occurs with related terms?
        elif self._has_related_terms(term, context.query):
            score = 0.8

        # In expected domain?
        elif self._in_expected_domain(term, context):
            score = 0.7

        return score

    def _score_role_default(self, term: str, role: str) -> float:
        """Score based on role's default interpretation."""
        term_obj = self.ontology.get_term(term)
        if not term_obj:
            return 0.5

        if role in term_obj.role_defaults:
            return 1.0  # Role has explicit default

        return 0.5  # No role-specific default
```

---

## 8. Test Execution Framework

### 8.1 Test Runner

```python
class DisambiguationTestRunner:
    """Execute disambiguation test scenarios."""

    def run_scenario(self, scenario: DisambiguationScenario) -> TestResult:
        """
        Run a single disambiguation test scenario.

        Returns: TestResult with pass/fail and details
        """
        # Step 1: Parse query
        parsed = self.parser.parse(scenario.query)

        # Step 2: Identify ambiguous terms
        ambiguous = self.disambiguator.find_ambiguous_terms(parsed)

        # Step 3: Calculate confidence for each term
        confidences = {}
        for term in ambiguous:
            conf = self.scorer.score_term(term, scenario.context)
            confidences[term] = conf

        # Step 4: Determine behavior
        needs_clarification = [
            term for term, conf in confidences.items()
            if conf < 0.60  # Threshold
        ]

        # Step 5: Validate against expected
        result = TestResult(
            scenario_id=scenario.id,
            passed=self._validate_behavior(
                expected=scenario.expected_behavior,
                actual_clarifications=needs_clarification,
                actual_confidences=confidences
            ),
            details={
                'ambiguous_terms': ambiguous,
                'confidences': confidences,
                'clarifications_triggered': needs_clarification
            }
        )

        return result
```

### 8.2 Test Assertions

```python
def test_revenue_disambiguation():
    """Test: "What was our revenue last quarter?" should trigger clarification."""
    scenario = DisambiguationScenario(
        id="revenue_ambiguous",
        query="What was our revenue last quarter?",
        user_role="FINANCE",
        expected_behavior="CLARIFY",
        expected_terms=["revenue", "quarter"]
    )

    result = test_runner.run_scenario(scenario)

    # Assertions
    assert result.passed
    assert "revenue" in result.details['clarifications_triggered']
    assert result.details['confidences']['revenue'] < 0.60

def test_qualified_revenue_no_clarification():
    """Test: "What was our gross revenue?" should NOT clarify."""
    scenario = DisambiguationScenario(
        id="revenue_qualified",
        query="What was our gross revenue last quarter?",
        user_role="FINANCE",
        expected_behavior="PROCEED",
        expected_terms=[]  # No clarification
    )

    result = test_runner.run_scenario(scenario)

    assert result.passed
    assert "revenue" not in result.details['clarifications_triggered']
    assert result.details['confidences']['revenue'] >= 0.60
```

---

## 9. Success Metrics & Acceptance Criteria

### 9.1 Quantitative Metrics

| Metric | Target | Measurement |
|--------|--------|-------------|
| **Ambiguous Terms** | 30+ | Count of terms with 2+ interpretations |
| **Synonym Mappings** | 100+ | Total synonym entries across all layers |
| **Disambiguation Scenarios** | 60+ | Unique test scenarios documented |
| **dbt Models** | 50+ | Staging + Intermediate + Marts |
| **Lineage Depth** | 6+ hops | Longest dependency chain |
| **Cross-Domain Tests** | 10+ | Finance+Customer+Product scenarios |
| **Role Defaults** | 4 roles | Finance, Sales, Product, Ops |
| **Test Coverage** | 95%+ | % of disambiguation logic tested |
| **LLM Semantic Tests** | 20+ | Natural language variations |

### 9.2 Qualitative Criteria

**Criterion 1: Realistic Complexity**
- ✅ dbt project feels like real company (Stripe/Shopify-like)
- ✅ Naming patterns are non-obvious but not contrived
- ✅ Business terms match industry standards

**Criterion 2: Ambiguity Richness**
- ✅ Multiple valid interpretations for core business terms
- ✅ Cross-functional conflicts (Finance vs Sales definitions)
- ✅ Temporal ambiguity (fiscal vs calendar, point-in-time)
- ✅ Role-based perspective shifts

**Criterion 3: Edge Case Coverage**
- ✅ Multi-term ambiguous queries
- ✅ Preference memory and expiration
- ✅ Cross-domain join path discovery
- ✅ Type 2 SCD historical queries
- ✅ Schema drift detection

**Criterion 4: Testability**
- ✅ Every scenario has clear expected behavior
- ✅ Confidence thresholds are measurable
- ✅ Preference expiration is deterministic
- ✅ Role defaults are explicit

### 9.3 Phase Gate Criteria

**Phase Can Be Considered Complete When**:

1. **All 30 ambiguous terms documented** with:
   - At least 2 interpretations each
   - Clear disambiguation questions
   - Role-specific defaults where applicable

2. **100+ synonym mappings implemented** across:
   - Explicit synonyms
   - Abbreviations
   - Business jargon
   - LLM semantic tests

3. **60+ test scenarios passing**:
   - 20 disambiguation tests
   - 15 synonym tests
   - 10 role-based tests
   - 10 preference memory tests
   - 5 Type 2 SCD tests

4. **50+ dbt models deployed**:
   - 15 staging
   - 12 intermediate
   - 23 marts
   - All models documented
   - Lineage depth ≥6 hops

5. **Confidence scoring validated**:
   - 60% threshold correctly triggers clarification
   - All 4 score components (ontology, history, context, role) working
   - Preference decay formula tested

6. **Role-based defaults working**:
   - 4 departments configured
   - Cross-functional warnings shown
   - Transparent UI messaging

7. **Reference implementation documented**:
   - README with examples
   - Architecture diagrams
   - Test execution guide
   - Known limitations listed

---

## 10. Estimated Effort Breakdown

### Phase 1: Glossary & Ontology (15 hours)
- Define 30 ambiguous terms (6h)
- Create 100+ synonym mappings (4h)
- Build hierarchy structure (3h)
- Define role defaults (2h)

### Phase 2: dbt Test Project (18 hours)
- 15 staging models (4h)
- 12 intermediate models (5h)
- 23 mart models (7h)
- Type 2 SCD implementation (2h)

### Phase 3: Test Scenarios (12 hours)
- 20 disambiguation scenarios (4h)
- 15 synonym tests (3h)
- 10 role-based tests (2h)
- 10 preference memory tests (2h)
- 5 Type 2 SCD tests (1h)

### Phase 4: Confidence Scoring (8 hours)
- Implement scoring algorithm (4h)
- Integrate LLM semantic matching (2h)
- Validate threshold behavior (2h)

### Phase 5: Integration & Testing (7 hours)
- Wire up to NL2SQL service (3h)
- End-to-end testing (3h)
- Documentation (1h)

**Total: 60 hours**

---

## 11. Dependencies & Prerequisites

### 11.1 System Dependencies
- Neo4j adapter (Phase 2) ✅
- NL2SQL service parse endpoint
- LLM client (OpenAI, Claude, or Gemini)
- dbt CLI (for test project compilation)

### 11.2 Data Dependencies
- Mock data generation scripts
- Seed data files (countries, industries, plans)

### 11.3 Test Infrastructure
- pytest with fixtures
- Test runner framework
- Assertion utilities
- Mock LLM responses

---

## 12. Risks & Mitigations

| Risk | Likelihood | Impact | Mitigation |
|------|------------|--------|------------|
| LLM semantic matching too slow | Medium | High | Cache LLM results, use batch API |
| Confidence scoring too complex | Low | Medium | Start simple, add complexity iteratively |
| Test data too synthetic | Medium | Low | Review with real users, adjust based on feedback |
| 50+ dbt models hard to maintain | Medium | Medium | Auto-generate from templates where possible |
| Role defaults too rigid | Low | High | Always allow user override with clear UI |

---

## 13. Future Extensions (Phase 16a - Ontology Management Tools)

**Out of scope for initial Phase 16, but planned for future**:

- **Ontology Editor UI** - Visual tool to edit terms, add interpretations
- **Ontology Versioning** - Track changes over time, rollback capability
- **Import/Export** - OWL, SKOS, CSV formats for ontology management tools
- **Validation Linter** - Check for circular dependencies, missing mappings
- **Usage Analytics** - Track which terms are clarified most often
- **Collaborative Editing** - Multiple teams can contribute to ontology

---

## Appendix A: Interview Decisions Summary

| Question | Decision | Rationale |
|----------|----------|-----------|
| Memory scope | Query pattern context with expiration | Best UX without safety risks |
| Multi-ambiguity | Best guess + confidence badges (60%) | Speed + transparency |
| Role defaults | Simple dept tags (4 roles) | Practical, covers 80% of cases |
| Schema drift | Fail fast, no guessing | Ontology is source of truth |
| Performance | No hard limit initially | Correctness before optimization |
| Synonyms | Stemming + LLM semantic | Rule precision + ML flexibility |
| Test realism | Realistic SaaS company | Familiar, practical patterns |
| Cross-domain | Graph-based path discovery | Flexible, uses metadata |
| LLM integration | All semantic features (4/4) | Maximize disambiguation power |
| Join paths | Multiple paths with ranking | Show alternatives, user choice |
| Temporal | Type 2 SCDs | Realistic without over-complexity |
| Role conflicts | Yes, test cross-functional | Critical real-world scenario |
| Success metric | **Ambiguity richness** | Core value of this dataset |
| Versioning | Multiple parallel datasets | Regression testing |
| Data quality | Pristine only | Focus on semantics |
| Extensibility | Reference implementation | Learn from it, but no support |

---

**Document Status**: Final Specification - Ready for Implementation
**Author**: Claude (with extensive user interview)
**Created**: 2026-01-13
**Version**: 1.0
**Next Steps**: Begin Phase 1 - Glossary & Ontology implementation
