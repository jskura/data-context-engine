# Context Curator Platform - Use Cases

## Overview

This document details the primary use cases for the Context Curator Platform, focusing on practical scenarios that address real challenges in data engineering, analytics, and governance. Each use case includes user personas, detailed workflows, success criteria, and implementation requirements.

## Use Case Categories

1. **Data Engineering & ETL Development** - Preventing duplication and finding optimal sources
2. **Smart Data Catalog** - Intelligent table recommendations for analysis
3. **NL2SQL Agent Support** - Context provision for natural language queries
4. **Metadata Enrichment** - Similarity-based classification and documentation

---

## UC1: Data Engineering & ETL Development

### UC1.1: Duplicate Model Prevention

**Persona:** Sarah, Senior Data Engineer building dbt models

**Scenario:** Before creating a new dbt model for customer churn analysis, Sarah wants to check if similar transformations already exist in the organization.

**Workflow:**

```yaml
Step 1: Query Initiation
  Input: "I need to build a customer churn model with monthly cohorts"
  System Actions:
    - Extract concepts: [customer, churn, monthly, cohorts]
    - Identify intent: new_model_search

Step 2: Similarity Search
  Graph Traversal:
    - Find all nodes with tags: customer, churn
    - Expand to RELATED_TO edges (depth: 2)
    - Check IMPLEMENTS relationships
    - Analyze transformation logic
  
Step 3: Ranking Similar Models
  Scoring Factors:
    - Conceptual similarity: 40%
    - Schema overlap: 30%
    - Transformation similarity: 20%
    - Recency: 10%
  
Step 4: Present Results
  Output Format:
    - Similar model: customer_retention_monthly (85% match)
    - Location: analytics/dbt/models/marketing/
    - Owner: @john.smith
    - Key differences: Uses weekly vs monthly grain
    - Recommendation: Extend existing model with monthly option
```

**Success Criteria:**
- Prevented 60% of duplicate model creation
- Reduced development time by 40%
- Improved model consistency across teams

**Example Queries:**
- "Show me all models that calculate customer lifetime value"
- "Are there any existing transformations for product affinity?"
- "Find models similar to user_engagement_daily"

### UC1.2: Source Table Discovery

**Persona:** Mike, Analytics Engineer building a new data pipeline

**Scenario:** Mike needs to find the best source tables for a new revenue reporting pipeline, considering data quality, freshness, and existing usage patterns.

**Workflow:**

```yaml
Step 1: Requirement Analysis
  Input: "I need source tables for daily revenue reporting by product and region"
  Extraction:
    - Domain: revenue
    - Grain: daily
    - Dimensions: [product, region]
    - Type: reporting

Step 2: Candidate Identification
  Search Strategy:
    - Primary search: Tables with revenue-related columns
    - Filter: Update frequency >= daily
    - Expand: Include tables with JOINS to product, region dimensions
  
Step 3: Quality Assessment
  Evaluation Metrics:
    - Data freshness score (SLA adherence)
    - Completeness score (null ratios)
    - Usage score (query frequency)
    - Lineage score (proximity to source systems)
  
Step 4: Recommendation Generation
  Results:
    Primary Options:
      1. fact_sales (Score: 92/100)
         - Pros: Real-time updates, high completeness
         - Cons: Large table, needs aggregation
         - Sample query provided
      
      2. agg_daily_revenue (Score: 85/100)
         - Pros: Pre-aggregated, optimized
         - Cons: 2-hour lag, limited dimensions
         - Sample query provided
    
    Join Recommendations:
      - dim_product (Type: LEFT JOIN on product_id)
      - dim_geography (Type: INNER JOIN on region_code)
```

**Success Criteria:**
- 80% of recommended tables used in final implementation
- 50% reduction in time to identify sources
- Improved pipeline reliability

**Example Queries:**
- "What's the most reliable source for customer transactions?"
- "Find tables with product SKU that update hourly"
- "Which fact tables have both revenue and quantity fields?"

### UC1.3: Pattern-Based Development Assistant

**Persona:** Lisa, Junior Data Analyst learning the data infrastructure

**Scenario:** Lisa needs to create her first transformation following team best practices.

**Workflow:**

```yaml
Step 1: Pattern Recognition
  Input: "I want to create a customer segmentation model"
  System Response:
    - Found 5 similar implementations
    - Common patterns identified:
      - Always include is_active filter
      - Use standardized customer_id
      - Apply data quality checks

Step 2: Template Generation
  Generated Structure:
    - Base CTE with standard filters
    - Dimension joins using approved patterns
    - Aggregation with team conventions
    - Standard naming conventions applied

Step 3: Validation Suggestions
  Recommended Tests:
    - Unique key validation
    - Referential integrity checks
    - Business rule validations
    - Historical comparison tests
```

**Success Criteria:**
- 90% of new models follow best practices
- 70% reduction in code review iterations
- Faster onboarding for new team members

---

## UC2: Smart Data Catalog

### UC2.1: Context-Aware Table Discovery

**Persona:** Jennifer, Product Analyst needing data for analysis

**Scenario:** Jennifer needs to analyze user engagement but doesn't know the data infrastructure well.

**Workflow:**

```yaml
Step 1: Natural Language Query
  Input: "I need to analyze how users interact with our premium features"
  
Step 2: Contextual Understanding
  User Context:
    - Department: Product
    - Previous queries: Feature adoption, user journeys
    - Access level: Tier 2 (PII restricted)
  
  Concept Mapping:
    - "users" → customer, account, subscriber
    - "interact" → events, clicks, sessions
    - "premium features" → subscription_tier = 'premium'

Step 3: Intelligent Recommendations
  Recommended Tables (Personalized):
    1. user_events_daily
       - Why: You've used this for feature analysis before
       - Contains: All user interactions
       - Freshness: Updates every hour
       
    2. feature_usage_summary
       - Why: Pre-filtered for premium features
       - Contains: Aggregated engagement metrics
       - Freshness: Daily snapshot
       
    3. dim_features
       - Why: Contains feature metadata and tiers
       - Contains: Feature definitions and categories
       - Freshness: On change

Step 4: Query Assistance
  Suggested Starting Query:
    SELECT 
      f.feature_name,
      f.feature_category,
      COUNT(DISTINCT e.user_id) as unique_users,
      COUNT(*) as total_interactions
    FROM user_events_daily e
    JOIN dim_features f ON e.feature_id = f.feature_id
    WHERE f.tier = 'premium'
      AND e.event_date >= CURRENT_DATE - 30
    GROUP BY 1, 2
```

**Success Criteria:**
- 75% first-choice table acceptance rate
- 60% reduction in time to find right data
- Increased self-service analytics adoption

### UC2.2: Quality-Based Table Selection

**Persona:** Robert, Data Scientist building ML models

**Scenario:** Robert needs training data with specific quality requirements for a predictive model.

**Workflow:**

```yaml
Step 1: Quality Requirements Definition
  Input Requirements:
    - Completeness: >95% for key features
    - Freshness: Daily updates
    - History: At least 2 years
    - Volume: >1M records
    
Step 2: Multi-Criteria Evaluation
  Scoring Matrix:
    Table: customer_behavior_daily
      - Completeness: 98% ✓
      - Freshness: 6-hour lag ✓
      - History: 3 years ✓
      - Volume: 45M records ✓
      - Overall Score: 94/100
    
    Table: customer_transactions
      - Completeness: 92% ⚠
      - Freshness: Real-time ✓
      - History: 5 years ✓
      - Volume: 120M records ✓
      - Overall Score: 87/100

Step 3: Detailed Quality Report
  Selected: customer_behavior_daily
  Quality Metrics:
    - Null percentage by column
    - Update frequency histogram
    - Data drift detection results
    - Anomaly detection flags
    - Schema stability score
```

**Success Criteria:**
- 90% model performance improvement with recommended data
- 50% reduction in data quality issues
- Automated quality monitoring enabled

### UC2.3: Semantic Search Enhancement

**Persona:** Emma, Business Analyst using business terminology

**Scenario:** Emma searches using business terms that don't directly match table names.

**Workflow:**

```yaml
Step 1: Business Term Translation
  Input: "Show me all customer touchpoints for our loyalty program members"
  
  Translation Process:
    - "customer touchpoints" → interactions, events, contacts
    - "loyalty program members" → loyalty_status = 'active'
    
Step 2: Semantic Expansion
  Ontology Traversal:
    - Customer → User → Account → Subscriber
    - Touchpoint → Event → Interaction → Engagement
    - Loyalty Program → Rewards → Tier → Membership

Step 3: Results with Business Context
  Found Tables:
    1. unified_customer_interactions
       Business Context: "Complete view of customer touchpoints"
       Includes: Email, chat, phone, app interactions
       
    2. loyalty_member_activity
       Business Context: "Loyalty program member behaviors"
       Includes: Point earnings, redemptions, tier changes
```

**Success Criteria:**
- 85% successful business term resolution
- 70% improvement in search relevance
- Reduced dependency on technical knowledge

---

## UC3: NL2SQL Agent Support

### UC3.1: Personalized Query Context

**Persona:** AI Agent serving different user types

**Scenario:** The AI agent receives the same question from different users and needs to provide personalized context.

**Workflow:**

```yaml
Question: "What were our top performing products last month?"

For Sales Manager (Northeast Region):
  Context Package:
    Primary Table: sales_fact
    Filters: 
      - region = 'Northeast' (auto-applied based on user)
      - date_range = last_month
    Metrics:
      - revenue (default for sales)
      - units_sold
      - growth_rate
    Dimensions:
      - product_name
      - product_category
      - sales_region (pre-filtered)
    
For Marketing Analyst (Global):
  Context Package:
    Primary Table: marketing_performance
    Filters:
      - date_range = last_month
      - channel = 'all' (their typical view)
    Metrics:
      - campaign_roi (default for marketing)
      - conversion_rate
      - customer_acquisition_cost
    Dimensions:
      - product_name
      - campaign_name
      - marketing_channel

For Finance Director (Company-wide):
  Context Package:
    Primary Table: financial_summary
    Filters:
      - date_range = last_month
      - include_all_regions = true
    Metrics:
      - gross_margin (default for finance)
      - net_revenue
      - profitability_index
    Dimensions:
      - product_line
      - cost_center
      - revenue_category
```

**Success Criteria:**
- 90% query relevance based on user role
- 80% reduction in follow-up clarifications
- Improved query result satisfaction

### UC3.2: Ontology-Based Object Resolution

**Persona:** NL2SQL System resolving ambiguous terms

**Scenario:** System needs to map ambiguous business terms to specific database objects.

**Workflow:**

```yaml
Step 1: Ambiguous Term Detection
  Query: "Show me customer growth"
  Ambiguous Terms:
    - "customer" → Could be: users, accounts, subscribers, clients
    - "growth" → Could be: count increase, revenue growth, percentage change

Step 2: Ontology Navigation
  Ontology Tree:
    Customer (concept)
    ├── Active Customer (refined)
    │   ├── Paying Customer (specific)
    │   │   └── Maps to: dim_customers WHERE status = 'active'
    │   └── Trial Customer (specific)
    │       └── Maps to: dim_customers WHERE status = 'trial'
    └── Churned Customer (refined)
        └── Maps to: dim_customers WHERE status = 'churned'
    
    Growth (concept)
    ├── Count Growth (refined)
    │   └── Calculation: COUNT(DISTINCT customer_id) over time
    ├── Revenue Growth (refined)
    │   └── Calculation: SUM(revenue) period-over-period
    └── Percentage Growth (refined)
        └── Calculation: ((current - previous) / previous) * 100

Step 3: Disambiguation Strategy
  Using Context Clues:
    - User's department: Sales → Likely "paying customers"
    - Recent queries: Revenue focused → Likely "revenue growth"
    - Time of month: End of month → Likely reporting context
  
  Resolution:
    - Primary: paying_customers revenue growth
    - Alternative: Offer both count and revenue options
```

**Success Criteria:**
- 85% correct term resolution
- 70% reduction in ambiguous queries
- Improved agent confidence scores

### UC3.3: Intelligent Join Path Discovery

**Persona:** Query Generation System building complex queries

**Scenario:** System needs to connect disparate tables mentioned in natural language.

**Workflow:**

```yaml
Step 1: Entity Recognition
  Query: "Compare customer orders with their support tickets"
  Entities Identified:
    - customer: dim_customers
    - orders: fact_orders
    - support tickets: fact_support_tickets

Step 2: Join Path Analysis
  Graph Traversal:
    Path 1 (Direct):
      fact_orders.customer_id → dim_customers.customer_id
      fact_support_tickets.customer_id → dim_customers.customer_id
      Distance: 2 hops
      Cardinality: 1:many, 1:many
    
    Path 2 (Through Account):
      fact_orders → dim_account → dim_customers
      fact_support_tickets → dim_account → dim_customers
      Distance: 4 hops
      Cardinality: Preserved
      Advantage: Includes account-level metadata

Step 3: Optimal Path Selection
  Factors Considered:
    - Shortest path preferred
    - Cardinality preservation
    - Index availability
    - Historical query patterns
  
  Selected Path:
    WITH customer_orders AS (
      SELECT customer_id, COUNT(*) as order_count, SUM(amount) as total_spent
      FROM fact_orders
      GROUP BY customer_id
    ),
    customer_tickets AS (
      SELECT customer_id, COUNT(*) as ticket_count, AVG(resolution_time) as avg_resolution
      FROM fact_support_tickets
      GROUP BY customer_id
    )
    SELECT 
      c.customer_name,
      co.order_count,
      co.total_spent,
      ct.ticket_count,
      ct.avg_resolution
    FROM dim_customers c
    LEFT JOIN customer_orders co ON c.customer_id = co.customer_id
    LEFT JOIN customer_tickets ct ON c.customer_id = ct.customer_id
```

**Success Criteria:**
- 95% valid join paths generated
- 60% improvement in query performance
- Reduced cartesian products

---

## UC4: Metadata Enrichment & Governance

### UC4.1: Rule-Based Classification with Inheritance

**Persona:** David, Data Governance Officer implementing classifications

**Scenario:** David needs to classify hundreds of new tables using predefined rules and propagate classifications through lineage.

**Workflow:**

```yaml
Step 1: Rule Engine Execution
  New Table: raw_user_analytics
  
  Applied Rules:
    PII Detection Rule:
      Condition: column_name MATCHES ['email', 'phone', 'ip_address']
      Triggered: YES
      Actions:
        - ADD_TAG: PII
        - ADD_TAG: GDPR_RELEVANT
        - SET_RETENTION: 90_days
        - SET_ACCESS_LEVEL: restricted
    
    Financial Rule:
      Condition: table contains payment or transaction data
      Triggered: NO
    
    Metric Rule:
      Condition: column starts with 'calc_' or 'metric_'
      Triggered: YES (for calc_engagement_score)
      Actions:
        - ADD_TAG: CALCULATED_FIELD
        - REQUIRE_DOCUMENTATION: metric_template

Step 2: Lineage-Based Tag Propagation
  Upstream Analysis:
    Source Tables:
      - user_events (tags: PII, BEHAVIORAL)
      - user_profiles (tags: PII, GDPR, SENSITIVE)
    
  Inheritance Rules Applied:
    EXACT_COPY relationships:
      - user_id → Inherits all tags (PII)
      - email → Inherits all tags (PII, GDPR)
    
    TRANSFORMED relationships:
      - HASH(email) → Inherits SENSITIVE, adds ANONYMIZED
      - UPPER(user_name) → Inherits PII
      - COUNT(event_id) → Inherits BEHAVIORAL, removes PII
    
    AGGREGATED relationships:
      - SUM(engagement_time) → Inherits BEHAVIORAL
      - COUNT(DISTINCT user_id) → Removes PII (no longer identifiable)

Step 3: Similarity-Based Suggestions
  Similar Tables Found:
    - user_behavior_daily (87% similarity)
    - customer_analytics_raw (82% similarity)
  
  Suggested Classifications:
    From Similar Tables:
      - DATA_PRODUCT: Customer360
      - DOMAIN: User_Analytics
      - TEAM: Growth_Analytics
      - QUALITY_TIER: Bronze (raw data)
  
  Confidence Scores:
    - PII Classifications: 95% (rule-based)
    - GDPR_RELEVANT: 95% (rule-based)
    - CALCULATED_FIELD: 100% (rule-based)
    - Domain Classification: 85% (similarity-based)

Step 4: Validation and Override
  Manual Review Required:
    - Review tags with confidence < 80%
    - Validate inherited sensitive tags
    - Confirm retention policies
  
  Override Options:
    - Add exception rules for specific columns
    - Adjust inheritance strength
    - Add custom tags for business context
```

**Success Criteria:**
- 95% auto-classification accuracy for PII
- 80% reduction in manual classification time
- 100% lineage-based propagation coverage
- Complete audit trail for compliance

### UC4.2: Business Term Auto-Mapping

**Persona:** Anna, Business Analyst maintaining business glossary

**Scenario:** Anna needs to map technical fields to business terms across the data warehouse.

**Workflow:**

```yaml
Step 1: Term Extraction and Analysis
  Business Glossary Terms:
    - "Customer Lifetime Value" (CLV)
    - "Monthly Recurring Revenue" (MRR)
    - "Churn Rate"
    
  Technical Field Discovery:
    Found Candidates:
      - calc_customer_ltv → 92% match to CLV
      - monthly_recurring_rev → 95% match to MRR
      - customer_churn_rate → 98% match to Churn Rate

Step 2: Validation Through Usage
  Usage Analysis:
    - calc_customer_ltv used in executive dashboards ✓
    - Calculation matches business definition ✓
    - Historical naming patterns confirm mapping ✓
  
Step 3: Automated Documentation
  Generated Mappings:
    Business Term: "Customer Lifetime Value"
    Technical Implementation:
      - Primary: financial_metrics.calc_customer_ltv
      - Alternative: analytics.customer_lifetime_value_v2
      - Legacy: legacy_reports.cust_ltv (deprecated)
    
    Documentation:
      - Definition: Total revenue expected from customer
      - Calculation: SUM(revenue) by customer over lifetime
      - Update Frequency: Daily
      - Owner: Finance Team
```

**Success Criteria:**
- 75% of business terms auto-mapped
- 95% mapping accuracy after validation
- Improved business-IT alignment

### UC4.3: Documentation Generation

**Persona:** Tom, Data Engineer maintaining documentation

**Scenario:** Tom needs to document dozens of tables created through automated pipelines.

**Workflow:**

```yaml
Step 1: Context Gathering
  Table: fact_user_engagement
  
  Information Sources:
    - DDL and column definitions
    - Upstream transformation logic
    - Query patterns (how it's used)
    - Similar table documentation
    - Lineage relationships

Step 2: Documentation Generation
  Generated Documentation:
    Table Description:
      "This table contains daily user engagement metrics aggregated from 
      raw event streams. It serves as the primary source for product 
      analytics and user behavior analysis. Updates daily at 2 AM UTC."
    
    Column Descriptions:
      - user_id: "Unique identifier for users, links to dim_users"
      - engagement_score: "Calculated metric (0-100) based on user actions"
      - session_count: "Number of distinct user sessions per day"
      - last_active_time: "Timestamp of most recent user activity"
    
    Usage Notes:
      - "Join with dim_users for demographic analysis"
      - "Filter on date_partition for performance"
      - "Engagement_score=0 indicates inactive users"

Step 3: Quality and Completeness Check
  Documentation Score:
    - Completeness: 85% (missing: sample queries)
    - Clarity: 92% (technical terms explained)
    - Accuracy: 95% (validated against actual usage)
    - Suggestions: Add example queries, clarify calculation logic
```

**Success Criteria:**
- 100% of tables have basic documentation
- 80% reduction in documentation effort
- Improved onboarding speed for new users

### UC4.4: LLM-Optimized Documentation Generation

**Persona:** Alex, ML Engineer building NL2SQL capabilities

**Scenario:** Alex needs to enhance table documentation to improve LLM understanding and query generation accuracy.

**Workflow:**

```yaml
Step 1: Traditional to LLM-Optimized Enhancement
  Original Documentation:
    Table: customer_lifetime_value
    Description: "Contains CLV calculations"
    Update_Frequency: "Daily"
    Owner: "Analytics Team"
  
  Enhanced for LLM:
    Semantic_Description: |
      This table represents the total economic value each customer 
      brings throughout their relationship with the company. Think of 
      it as a "customer profitability score" - higher values indicate 
      customers who generate more revenue over time.
    
    Business_Context: |
      Marketing uses this for campaign targeting (focus on CLV > $5000).
      Finance uses it for revenue forecasting. Sales prioritizes accounts
      where CLV > $10,000 as enterprise opportunities.
    
    Natural_Language_Mappings:
      "best customers": "WHERE clv > PERCENTILE(clv, 0.9)"
      "high value": "WHERE clv > 10000"
      "at risk": "WHERE clv > 5000 AND days_since_purchase > 90"
      "growing accounts": "WHERE clv_trend = 'increasing'"

Step 2: Usage Pattern Documentation
  Extracted from Query History:
    Common_Questions:
      - pattern: "top customers by value"
        frequency: 145 times/month
        sql_template: "SELECT * FROM customer_lifetime_value ORDER BY clv DESC LIMIT 100"
      
      - pattern: "customer value by segment"
        frequency: 89 times/month
        sql_template: "SELECT segment, AVG(clv), COUNT(*) GROUP BY segment"
    
    Typical_Filters:
      - "clv > 0" (exclude inactive)
      - "calculation_date = CURRENT_DATE" (latest values)
      - "confidence_score > 0.8" (reliable predictions only)
    
    Common_Joins:
      - "JOIN dim_customers ON customer_id" (demographics)
      - "JOIN purchase_history ON customer_id" (transaction details)

Step 3: Relationship Context for LLMs
  Graph_Relationships_Explained:
    Primary_Relationships:
      - "Derives from purchase_history through SUM(revenue) per customer"
      - "Enriched by customer_segments for demographic context"
      - "Validates against finance_revenue_report for accuracy"
    
    Semantic_Connections:
      - "Implements the business concept of Customer Lifetime Value"
      - "Contradicts simple_revenue_sum due to predictive components"
      - "Correlates 0.73 with customer_satisfaction_score"
    
    Usage_Relationships:
      - "Frequently queried together with retention_metrics (85% co-occurrence)"
      - "Preferred over total_customer_spend for forward-looking analysis"
      - "Substitutable with clv_simplified for quick estimates"

Step 4: Example Values with Meaning
  Contextual_Examples:
    - value: {customer_id: "C-10001", clv: 50000, segment: "enterprise"}
      meaning: "Large enterprise customer with annual contract, top 1%"
    
    - value: {customer_id: "C-23456", clv: 500, segment: "smb"}  
      meaning: "Small business customer, monthly subscription, typical value"
    
    - value: {customer_id: "C-99999", clv: 25, segment: "trial"}
      meaning: "Trial user with minimal engagement, likely to churn"

Step 5: Warnings and Disambiguation
  LLM_Guidance:
    Gotchas:
      - "CLV is NULL for prospects (not 0) - filter these out"
      - "Calculation assumes 3-year horizon - not lifetime"
      - "Updated daily but has 24-hour lag from transactions"
    
    Disambiguation:
      - "Not the same as total_revenue (historical only, no prediction)"
      - "Different from customer_score (includes non-monetary value)"
      - "More accurate than clv_quick_estimate but 10x slower to query"
    
    Query_Optimization_Hints:
      - "Pre-filtered view clv_current available for today's values"
      - "Use clv_by_segment materialized view for segment analysis"
      - "Partition on calculation_date for time-based queries"
```

**Success Criteria:**
- 50% improvement in LLM query generation accuracy
- 70% reduction in ambiguous query interpretations
- 90% of common questions handled without clarification
- 80% faster context retrieval for NL2SQL

---

## Cross-Functional Use Cases

### UC5.1: Impact Analysis for Schema Changes

**Scenario:** Understanding the full impact of proposed schema changes

**Workflow:**

```yaml
Proposed Change: Add NOT NULL constraint to customer_email field

Impact Analysis:
  Direct Impacts:
    - 15 dbt models require modification
    - 8 ETL pipelines need null handling
    - 23 dashboards may show errors
  
  Indirect Impacts:
    - 45 downstream tables affected
    - 12 ML models need retraining
    - 200+ saved queries may fail
  
  Risk Assessment:
    - High: Core reporting affected
    - Medium: Some data quality checks will fail
    - Low: Historical data backfill needed
  
  Recommendations:
    - Phase 1: Add warning for nulls
    - Phase 2: Backfill missing emails
    - Phase 3: Enforce constraint
```

### UC5.2: Automated Semantic Layer Generation

**Scenario:** Automatically generating a semantic model for a new business domain

**Workflow:**

```yaml
Domain: Product Analytics

Automated Generation:
  Identified Entities:
    Facts:
      - product_events (core events)
      - product_usage (aggregated metrics)
    
    Dimensions:
      - dim_products (product catalog)
      - dim_users (user attributes)
      - dim_time (time hierarchy)
    
  Generated Model:
    Metrics:
      - daily_active_users
      - feature_adoption_rate
      - user_retention_rate
    
    Calculated Fields:
      - usage_intensity_score
      - feature_complexity_index
    
    Relationships:
      - Standard star schema
      - Optimal join paths identified
```

### UC5.3: Dense Graph Navigation for Complex Queries

**Scenario:** Leveraging the enriched graph with multiple relationship types to answer complex analytical questions

**Workflow:**

```yaml
Complex Query: "How do seasonal weather patterns affect customer purchasing behavior 
                compared to our marketing campaigns?"

Step 1: Multi-Domain Entity Recognition
  Identified Domains:
    - Weather (external data)
    - Customer Behavior (transactions)
    - Marketing (campaigns)
    - Time (seasonal patterns)
  
  Graph Starting Points:
    - weather_data (external enrichment)
    - customer_purchases (transactional)
    - marketing_campaigns (promotional)
    - date_dimension (temporal)

Step 2: Dense Graph Traversal
  Relationship Path Discovery:
    
    Path 1 - Weather Influence:
      weather_data →[ENRICHES]→ store_locations
      store_locations →[CONTAINS]→ transactions
      transactions →[AGGREGATES_TO]→ purchase_patterns
      Confidence: 85% (validated by usage)
    
    Path 2 - Marketing Impact:
      marketing_campaigns →[INFLUENCES]→ customer_segments
      customer_segments →[CONTAINS]→ customers
      customers →[GENERATES]→ transactions
      Confidence: 78% (correlation-based)
    
    Path 3 - Temporal Correlation:
      date_dimension →[DEFINES_PERIOD]→ seasonal_patterns
      seasonal_patterns →[CORRELATES_WITH]→ weather_data (0.89)
      seasonal_patterns →[CORRELATES_WITH]→ purchase_patterns (0.67)
      Confidence: 72% (statistical relationship)

Step 3: Context Assembly Using Rich Relationships
  Primary Context:
    Core_Tables:
      - fact_purchases (transactional base)
      - weather_daily (enrichment data)
      - campaign_performance (marketing data)
    
    Discovered_Relationships:
      - weather_daily ENRICHES fact_purchases via location
      - campaign_performance EXPLAINS_VARIANCE in purchase_volume (35%)
      - weather_patterns CORRELATES_WITH product_category_sales (0.71)
    
    Usage_Patterns:
      - Similar query found: "weather impact on sales" (82% match)
      - Suggested approach: Use pre-aggregated weather_impact_summary
      - Alternative: Use fact_purchases_enriched (has weather pre-joined)

Step 4: Intelligent Recommendation
  Recommended_Query_Structure:
    WITH weather_impact AS (
      -- Use ENRICHES relationship
      SELECT location_id, date, temperature, precipitation
      FROM weather_daily
    ),
    marketing_effect AS (
      -- Use EXPLAINS_VARIANCE relationship  
      SELECT campaign_id, date, estimated_impact
      FROM campaign_performance
    ),
    purchase_patterns AS (
      -- Core transactional data
      SELECT date, location_id, product_category, 
             SUM(amount) as revenue
      FROM fact_purchases
      GROUP BY 1,2,3
    )
    -- Combine using discovered relationships
    SELECT 
      p.product_category,
      w.temperature_range,
      m.campaign_type,
      p.revenue,
      m.estimated_impact as marketing_contribution,
      (p.revenue - m.estimated_impact) as weather_attributed
    FROM purchase_patterns p
    JOIN weather_impact w USING (location_id, date)
    LEFT JOIN marketing_effect m USING (date)

Step 5: Confidence and Alternative Paths
  Confidence_Score: 76%
  
  Alternative_Approaches:
    Option 1: Pre-computed
      Table: analytics.weather_marketing_impact
      Pros: Fast, validated
      Cons: 1-day lag
      Confidence: 92%
    
    Option 2: Statistical Model
      Table: ml.purchase_attribution_model
      Pros: Accounts for interactions
      Cons: Complex interpretation
      Confidence: 84%
    
  Explanation:
    "The recommended query leverages ENRICHES relationships to combine 
    weather data with purchases through location, and uses the 
    EXPLAINS_VARIANCE relationship to separate marketing impact from 
    weather effects. The correlation scores suggest weather has strong 
    influence on certain categories (0.71) while marketing explains 
    about 35% of variance."
```

**Success Criteria:**
- Navigate graphs with 100+ edges per node efficiently
- 80% of complex multi-domain queries answered accurately
- Sub-second graph traversal for 5-hop paths
- Provide confidence scores for all recommendations

---

## Implementation Priorities

### Phase 1: Foundation (Highest Priority)
1. UC1.1 - Duplicate Model Prevention
2. UC2.1 - Context-Aware Table Discovery
3. UC4.1 - Rule-Based Classification with Inheritance
4. Core graph with basic relationships (lineage, containment)

### Phase 2: Intelligence & Enrichment
1. UC3.1 - Personalized Query Context
2. UC1.2 - Source Table Discovery
3. UC4.2 - Business Term Auto-Mapping
4. Usage pattern capture and analysis
5. Dense graph relationships (QUERIED_TOGETHER, CORRELATES_WITH)

### Phase 3: Advanced Features
1. UC3.2 - Ontology-Based Object Resolution
2. UC2.2 - Quality-Based Table Selection
3. UC4.4 - LLM-Optimized Documentation Generation
4. UC5.1 - Impact Analysis
5. Semantic relationships (ENRICHES, VALIDATES, EXPLAINS_VARIANCE)

### Phase 4: Automation & Scale
1. UC3.3 - Intelligent Join Path Discovery
2. UC4.3 - Documentation Generation
3. UC5.2 - Semantic Layer Generation
4. UC5.3 - Dense Graph Navigation
5. Statistical correlation discovery
6. Automated relationship inference

---

## Success Metrics Summary

### Efficiency Metrics
- 50-70% reduction in development time
- 60-90% reduction in manual tasks
- 40-80% improvement in query performance

### Quality Metrics
- 80-95% accuracy in recommendations
- 85-98% classification accuracy
- 90-95% user satisfaction

### Adoption Metrics
- 75% of queries use recommended objects
- 80% of new models follow suggested patterns
- 90% of tables have complete metadata

### Business Impact
- Reduced duplicate work
- Improved data governance
- Faster time to insights
- Better cross-team collaboration

---

## Technical Requirements per Use Case

### Data Engineering Use Cases
- Real-time schema monitoring
- Code parsing capabilities (SQL, dbt, Python)
- Git integration
- Similarity scoring algorithms
- Rule engine for classification
- Tag propagation through lineage

### Smart Catalog Use Cases
- Full-text search
- Faceted filtering
- Usage analytics
- Quality scoring engine
- Personalization based on user context
- Query pattern recognition

### NL2SQL Support Use Cases
- Natural language processing
- Semantic understanding
- Query optimization
- Personalization engine
- LLM-optimized documentation format
- Context assembly with confidence scoring

### Metadata Enrichment Use Cases
- Pattern recognition
- Classification algorithms
- Automated validation
- Bulk update capabilities
- Rule-based tag application
- Lineage-aware inheritance

### Graph Density Requirements
- **Target Metrics:**
  - Average 15+ edges per node (vs. traditional 2-3)
  - Support for 20+ relationship types
  - Sub-second traversal for 5-hop queries
  - Handle graphs with 1M+ nodes and 15M+ edges

- **Relationship Categories:**
  - Lineage relationships (10+ types)
  - Usage patterns (5+ types)
  - Semantic connections (8+ types)
  - Statistical correlations (discovered)
  - Business rules (user-defined)
  - Temporal evolution (versioning)

- **Performance Requirements:**
  - Graph updates within 1 minute of source changes
  - Parallel traversal for multiple path discovery
  - Caching of frequent traversal patterns
  - Incremental graph updates without full rebuild

---

## Conclusion

These use cases demonstrate the Context Curator Platform's potential to transform how organizations manage, discover, and utilize their data assets. By addressing real pain points in data engineering, analytics, and governance, the platform can deliver immediate value while building toward a more intelligent and automated data infrastructure.

The success of these use cases depends on:
1. Comprehensive metadata collection
2. Intelligent graph traversal algorithms
3. Strong personalization capabilities
4. Continuous learning from usage patterns
5. Seamless integration with existing tools

Each use case builds upon the platform's core capabilities, creating a network effect where improvements in one area benefit all others.
