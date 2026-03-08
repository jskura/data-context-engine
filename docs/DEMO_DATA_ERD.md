# Demo Data ERD — Modern SaaS Analytics

## How to View

Paste any Mermaid block into [mermaid.live](https://mermaid.live) or use a VS Code Mermaid extension.

---

## Full ERD — Source → Staging → Intermediate → Marts

### Source Systems (Raw Tables)

```mermaid
erDiagram
    %% ============ SALESFORCE ============
    sfdc_accounts {
        string id PK
        string name
        string industry
        float annual_revenue
        int employee_count
        date created_date
        datetime updated_at
    }
    sfdc_contacts {
        string id PK
        string account_id FK
        string email
        string first_name
        string last_name
        string title
        date created_date
    }
    sfdc_opportunities {
        string id PK
        string account_id FK
        string name
        string stage
        float amount
        date close_date
        boolean is_won
    }
    sfdc_activities {
        string id PK
        string account_id FK
        string contact_id FK
        string activity_type
        string subject
        date activity_date
    }

    sfdc_accounts ||--o{ sfdc_contacts : "has"
    sfdc_accounts ||--o{ sfdc_opportunities : "has"
    sfdc_accounts ||--o{ sfdc_activities : "has"
    sfdc_contacts ||--o{ sfdc_activities : "logged by"

    %% ============ STRIPE ============
    stripe_customers {
        string id PK
        string email
        string name
        boolean delinquent
        datetime created
    }
    stripe_subscriptions {
        string id PK
        string customer_id FK
        string plan_id
        int quantity
        string status
        date current_period_start
        date current_period_end
        boolean cancel_at_period_end
    }
    stripe_invoices {
        string id PK
        string customer_id FK
        string subscription_id FK
        int amount_due
        int amount_paid
        string status
        date invoice_date
        date due_date
    }
    stripe_charges {
        string id PK
        string customer_id FK
        string invoice_id FK
        int amount
        string currency
        string status
        boolean paid
        boolean refunded
    }

    stripe_customers ||--o{ stripe_subscriptions : "owns"
    stripe_customers ||--o{ stripe_invoices : "billed"
    stripe_customers ||--o{ stripe_charges : "charged"
    stripe_subscriptions ||--o{ stripe_invoices : "generates"
    stripe_invoices ||--o{ stripe_charges : "paid via"

    %% ============ SEGMENT ============
    segment_users {
        string id PK
        string email
        json traits
        datetime created_at
    }
    segment_identifies {
        string id PK
        string user_id FK
        string anonymous_id
        string email
        json traits
        datetime timestamp
    }
    segment_tracks {
        string id PK
        string user_id FK
        string anonymous_id
        string event
        json properties
        datetime timestamp
    }
    segment_pages {
        string id PK
        string user_id FK
        string anonymous_id
        string path
        string title
        datetime timestamp
    }

    segment_users ||--o{ segment_identifies : "identified by"
    segment_users ||--o{ segment_tracks : "tracked"
    segment_users ||--o{ segment_pages : "viewed"

    %% ============ ZENDESK ============
    zendesk_users {
        string id PK
        string email
        string name
        string role
    }
    zendesk_tickets {
        string id PK
        string requester_id FK
        string assignee_id FK
        string subject
        string status
        string priority
        string type
        datetime solved_at
    }
    zendesk_satisfaction_ratings {
        string id PK
        string ticket_id FK
        string assignee_id FK
        string requester_id FK
        string score
        string comment
    }

    zendesk_users ||--o{ zendesk_tickets : "submits"
    zendesk_users ||--o{ zendesk_tickets : "assigned to"
    zendesk_tickets ||--o{ zendesk_satisfaction_ratings : "rated"
```

---

### Marts Layer (Fact & Dimension Tables)

```mermaid
erDiagram
    %% ============ DIMENSIONS ============
    dim_customers {
        string customer_key PK
        string customer_id
        string customer_name
        string customer_email
        string segment
        string plan_tier
        string monthly_spend_tier
        float mrr_amount
        boolean is_active
        boolean has_churned
        date valid_from
        date valid_to
        boolean is_current
    }
    dim_accounts {
        string account_id PK
        string account_name
        string industry
        float annual_revenue
        int employee_count
        string account_segment
        int total_opportunities
        int won_opportunities
        float total_won_amount
    }
    dim_users {
        string user_id PK
        string user_email
        date first_active_date
        date last_active_date
        int total_active_days
        int lifetime_events
        boolean is_active_30d
        boolean is_active_90d
    }
    dim_dates {
        date date_key PK
        int year
        int month
        int day
        int quarter
        string day_name
        string month_name
        boolean is_weekend
        int fiscal_year
        int fiscal_quarter
    }
    dim_products {
        string product_id PK
        string product_name
        string product_type
        string product_tier
        float base_price
        string billing_frequency
    }

    %% ============ FINANCE FACTS ============
    fct_revenue {
        string revenue_key PK
        string customer_id FK
        date revenue_date FK
        string customer_key FK
        string segment
        string plan_tier
        float gross_amount
        int invoice_count
    }
    fct_net_revenue {
        string net_revenue_key PK
        string customer_id FK
        date revenue_date FK
        string customer_key FK
        float net_amount
        float gross_amount
        float refund_amount
        int invoice_count
        int refund_count
    }
    fct_mrr {
        string mrr_key PK
        string customer_id FK
        date month_date FK
        string customer_key FK
        float mrr_amount
        int subscription_count
        boolean has_active_subscription
    }
    fct_arr {
        string arr_key PK
        string customer_id FK
        date month_date FK
        string customer_key FK
        float arr_value
        float mrr_amount
        string movement_type
        float arr_change
    }
    fct_revenue_recognition {
        string recognition_key PK
        string customer_id FK
        date month_date FK
        string customer_key FK
        float recognized_amount
        float billing_amount
        float deferred_amount
    }

    %% ============ PRODUCT FACTS ============
    fct_usage {
        string usage_key PK
        string user_id FK
        date activity_date FK
        int tasks_created
        int api_calls
        int report_views
        int total_events
        int page_views
        float engagement_score
    }
    fct_feature_usage {
        string feature_usage_key PK
        string feature_name
        date month_date FK
        int users_using_feature
        float adoption_rate
        float avg_usage_per_user
    }
    fct_adoption {
        string user_id PK
        boolean adopted_api_access
        boolean adopted_reporting
        boolean adopted_time_tracking
        int features_adopted_count
    }

    %% ============ CUSTOMER SUCCESS FACTS ============
    fct_customer_health {
        string customer_id PK
        string customer_key FK
        float mrr_amount
        int usage_last_30d
        float usage_trend_pct
        int health_score
        string risk_category
    }
    fct_churn {
        string churn_key PK
        string customer_id FK
        date churn_date FK
        string customer_key FK
        string segment_at_churn
        float churned_arr
        string churn_size
    }
    fct_revenue_churn {
        string revenue_churn_key PK
        date month_date FK
        float beginning_arr
        float gross_revenue_churn
        float net_revenue_churn
        float net_dollar_retention
        float logo_churn_rate
    }

    %% ============ SUPPORT FACTS ============
    fct_tickets {
        string ticket_id PK
        string requester_user_id FK
        string assignee_user_id FK
        string ticket_status
        string ticket_priority
        float resolution_time_hours
        boolean met_response_sla
        boolean met_resolution_sla
    }

    %% ============ REPORTS ============
    rpt_revenue_waterfall {
        date month_date PK
        float beginning_arr
        float new_arr
        float expansion_arr
        float contraction_arr
        float churn_arr
        float ending_arr
        float growth_rate
    }
    rpt_customer_journey {
        string customer_id PK
        string customer_key FK
        date acquisition_date
        float lifetime_gross_revenue
        float current_arr
        float ltv_actual
        float ltv_projected
        int health_score
        string risk_category
    }
    rpt_support_metrics {
        date month_date PK
        int total_tickets
        float avg_resolution_hours
        float csat_score
        float response_sla_compliance_rate
        int support_health_score
    }

    %% ============ RELATIONSHIPS ============
    dim_customers ||--o{ fct_revenue : "customer_key"
    dim_customers ||--o{ fct_net_revenue : "customer_key"
    dim_customers ||--o{ fct_mrr : "customer_key"
    dim_customers ||--o{ fct_arr : "customer_key"
    dim_customers ||--o{ fct_revenue_recognition : "customer_key"
    dim_customers ||--o{ fct_churn : "customer_key"
    dim_customers ||--o{ fct_customer_health : "customer_key"
    dim_customers ||--o{ rpt_customer_journey : "customer_key"

    dim_users ||--o{ fct_usage : "user_id"
    dim_users ||--o{ fct_adoption : "user_id"

    dim_dates ||--o{ fct_revenue : "revenue_date"
    dim_dates ||--o{ fct_net_revenue : "revenue_date"
    dim_dates ||--o{ fct_mrr : "month_date"
    dim_dates ||--o{ fct_arr : "month_date"
    dim_dates ||--o{ fct_usage : "activity_date"
    dim_dates ||--o{ fct_churn : "churn_date"
    dim_dates ||--o{ rpt_revenue_waterfall : "month_date"
    dim_dates ||--o{ rpt_support_metrics : "month_date"
```

---

### Cross-System Identity Resolution

```mermaid
graph LR
    subgraph "Identity Resolution (Email-Based)"
        SFDC["sfdc.contacts<br/>contact_email"]
        STRIPE["stripe.customers<br/>email"]
        SEGMENT["segment.users<br/>email"]
        ZENDESK["zendesk.users<br/>email"]
        SPINE["int_customer__spine<br/>customer_email"]
    end

    SFDC -->|email match| SPINE
    STRIPE -->|email match| SPINE
    SEGMENT -->|email match| SPINE
    ZENDESK -->|email match| SPINE

    SPINE --> DIM_CUST["dim_customers"]
```

---

### Data Flow: Source → Staging → Intermediate → Marts

```mermaid
graph TD
    subgraph "Sources"
        S1[sfdc.accounts]
        S2[sfdc.contacts]
        S3[sfdc.opportunities]
        S4[sfdc.activities]
        S5[stripe.customers]
        S6[stripe.subscriptions]
        S7[stripe.invoices]
        S8[stripe.charges]
        S9[segment.users]
        S10[segment.tracks]
        S11[segment.pages]
        S12[zendesk.tickets]
        S13[zendesk.users]
        S14[zendesk.satisfaction_ratings]
    end

    subgraph "Staging"
        STG1[stg_sfdc__accounts]
        STG2[stg_sfdc__contacts]
        STG3[stg_sfdc__opportunities]
        STG4[stg_sfdc__activities]
        STG5[stg_stripe__customers]
        STG6[stg_stripe__subscriptions]
        STG7[stg_stripe__invoices]
        STG8[stg_stripe__charges]
        STG9[stg_segment__users]
        STG10[stg_segment__tracks]
        STG11[stg_segment__pages]
        STG12[stg_zendesk__tickets]
        STG13[stg_zendesk__users]
        STG14[stg_zendesk__satisfaction]
    end

    subgraph "Intermediate"
        INT1[int_customer__spine]
        INT2[int_customer__daily_usage]
        INT3[int_customer__health_signals]
        INT4[int_customer__mrr_history]
        INT5[int_arr__movements]
        INT6[int_revenue__daily]
        INT7[int_feature__adoption]
        INT8[int_session__facts]
        INT9[int_ticket__metrics]
        INT10[int_csat__scores]
    end

    subgraph "Marts - Dimensions"
        D1[dim_customers]
        D2[dim_accounts]
        D3[dim_users]
        D4[dim_dates]
        D5[dim_products]
    end

    subgraph "Marts - Finance"
        F1[fct_revenue]
        F2[fct_net_revenue]
        F3[fct_mrr]
        F4[fct_arr]
        F5[fct_revenue_recognition]
        F6[rpt_revenue_waterfall]
    end

    subgraph "Marts - Product"
        P1[fct_usage]
        P2[fct_feature_usage]
        P3[fct_adoption]
    end

    subgraph "Marts - Customer Success"
        C1[fct_customer_health]
        C2[fct_churn]
        C3[fct_revenue_churn]
        C4[rpt_customer_journey]
    end

    subgraph "Marts - Support"
        T1[fct_tickets]
        T2[rpt_support_metrics]
    end

    S1 --> STG1
    S2 --> STG2
    S3 --> STG3
    S4 --> STG4
    S5 --> STG5
    S6 --> STG6
    S7 --> STG7
    S8 --> STG8
    S9 --> STG9
    S10 --> STG10
    S11 --> STG11
    S12 --> STG12
    S13 --> STG13
    S14 --> STG14

    STG5 & STG6 & STG9 --> INT1
    STG10 & STG11 --> INT2
    INT1 & INT2 --> INT3
    STG6 & STG7 --> INT4
    INT4 --> INT5
    STG7 & STG8 --> INT6
    STG10 --> INT7
    STG10 & STG11 --> INT8
    STG12 --> INT9
    STG14 & INT9 --> INT10

    INT1 --> D1
    STG1 & STG3 --> D2
    STG9 & INT2 --> D3
    STG6 --> D5

    INT6 & D1 --> F1
    INT6 & D1 --> F2
    INT4 & D1 --> F3
    INT5 & D1 --> F4
    F3 --> F5
    INT5 --> F6

    INT2 & D3 --> P1
    INT7 --> P2
    STG10 & D3 --> P3

    INT3 & D1 --> C1
    INT5 & D1 --> C2
    INT5 --> C3
    D1 & F1 & F2 & C1 & C2 --> C4

    INT9 --> T1
    INT9 & INT10 --> T2
```

---

## Key Ambiguities for Testing

| Concept | Tables | Disambiguation |
|---------|--------|----------------|
| **"Revenue"** | `fct_revenue`, `fct_net_revenue`, `fct_mrr`, `fct_arr`, `fct_revenue_recognition` | 5 interpretations depending on role/context |
| **"Churn"** | `fct_churn`, `fct_revenue_churn` | Logo (customer count) vs Revenue (dollar) |
| **"Usage"** | `fct_usage`, `fct_feature_usage` | General events vs feature-specific adoption |
| **"Customer"** | `dim_customers`, `dim_accounts`, `dim_users` | Billing account vs CRM org vs product user |
| **"Adoption"** | `fct_adoption` | Feature adoption only, not product or plan |

## Undocumented Tables (Wizard Showcase Targets)

These tables exist but are intentionally undocumented to test the graph's discovery capabilities:
- `dim_plans`
- `stg_segment__pages`
- `int_revenue__cohorts`
- `rpt_product_engagement`
- `fct_expansion`
