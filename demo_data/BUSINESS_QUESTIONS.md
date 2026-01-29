# Ambiguous Business Questions for Demo Data

This document contains business questions designed to test the Knowledge Graph's ability to:
1. **Disambiguate** terms that have multiple valid interpretations
2. **Navigate complex joins** across multiple tables via graph relationships
3. **Apply role-based context** for personalized query generation
4. **Discover non-obvious paths** through the entity graph

---

## Table of Contents

1. [Question Categories](#question-categories)
2. [Term Disambiguation Questions](#1-term-disambiguation-questions)
3. [Multi-Hop Join Questions](#2-multi-hop-join-questions)
4. [Role-Dependent Questions](#3-role-dependent-questions)
5. [Temporal Ambiguity Questions](#4-temporal-ambiguity-questions)
6. [Cross-Domain Questions](#5-cross-domain-questions)
7. [Aggregation Ambiguity Questions](#6-aggregation-ambiguity-questions)
8. [Question Complexity Matrix](#question-complexity-matrix)

---

## Question Categories

| Category | Count | Primary Challenge |
|----------|-------|-------------------|
| Term Disambiguation | 15 | Same word, different metrics |
| Multi-Hop Joins | 12 | Non-obvious table paths |
| Role-Dependent | 10 | Context changes meaning |
| Temporal Ambiguity | 8 | Time range interpretation |
| Cross-Domain | 10 | Bridging business areas |
| Aggregation Ambiguity | 8 | Granularity decisions |

---

## 1. Term Disambiguation Questions

Questions where business terms have multiple valid interpretations.

### 1.1 Revenue Ambiguity

**Question:** "What was our revenue last quarter?"

**Ambiguous Term:** `revenue`

**Possible Interpretations:**
| Interpretation | Table Path | SQL Expression |
|----------------|------------|----------------|
| Gross Revenue | `orders.total_amount` | `SUM(total_amount)` |
| Net Revenue | `orders.net_amount` | `SUM(net_amount)` |
| ARR | `subscriptions.arr` | `SUM(arr) WHERE status='active'` |
| MRR × 3 | `subscriptions.mrr` | `SUM(mrr) * 3` |
| Captured Payments | `payments.amount` | `SUM(amount) WHERE status='captured'` |

**Graph Navigation Required:**
```
glossary:revenue → RESOLVES_TO → [multiple interpretations]
                 → PREFERRED_BY_ROLE → role context
                 → MAPS_TO_COLUMN → physical tables
```

**Disambiguation Prompt:** "Do you mean gross revenue (before discounts), net revenue (after discounts), or recurring revenue (ARR/MRR)?"

---

### 1.2 Customer Count Ambiguity

**Question:** "How many customers do we have?"

**Ambiguous Term:** `customers`

**Possible Interpretations:**
| Interpretation | Filter | Business Meaning |
|----------------|--------|------------------|
| Total Customers | `COUNT(*)` | All records ever |
| Active Customers | `is_active = TRUE` | Currently paying |
| Paying Customers | Has order in period | Made a purchase |
| Subscribed Customers | Has active subscription | Recurring revenue |
| New Customers | `signup_date` in period | Recently acquired |

**Graph Navigation Required:**
```
glossary:customer → HAS_STATE → [active, churned, prospect]
                  → MEASURED_BY → customers.is_active
                  → LINKED_VIA → orders (for paying)
                  → LINKED_VIA → subscriptions (for subscribed)
```

**Disambiguation Prompt:** "Do you mean all customers, currently active customers, or customers with recent purchases?"

---

### 1.3 Churn Ambiguity

**Question:** "What's our churn rate?"

**Ambiguous Term:** `churn`

**Possible Interpretations:**
| Interpretation | Calculation | Join Path |
|----------------|-------------|-----------|
| Logo Churn | Lost customers / Total customers | `customers` only |
| Revenue Churn | Lost MRR / Total MRR | `customers → subscriptions` |
| Gross Churn | All lost revenue | `subscriptions WHERE status='churned'` |
| Net Churn | Lost - Expansion | `subscriptions` with period comparison |
| Order Churn | No orders in 90 days | `customers → orders` with date filter |

**Graph Navigation Required:**
```
glossary:churn → CALCULATION_TYPE → [logo, revenue, gross, net]
              → REQUIRES_JOIN → subscriptions
              → TIME_WINDOW → [30, 60, 90 days]
              → COMPARE_PERIODS → current vs previous
```

---

### 1.4 Cost Ambiguity

**Question:** "What are our costs by product?"

**Ambiguous Term:** `costs`

**Possible Interpretations:**
| Interpretation | Source | Calculation |
|----------------|--------|-------------|
| Product COGS | `products.cost` | Direct unit cost |
| Order-weighted COGS | `order_items → products` | `SUM(quantity * cost)` |
| Fulfillment Cost | `orders.shipping_amount` | Delivery costs |
| Payment Processing | `payments` | Fee calculations |
| Customer Acquisition | Marketing attribution | `customers.lead_source` |

**Graph Navigation Required:**
```
glossary:cost → COST_TYPE → [direct, indirect, allocated]
             → APPLIES_TO → products | orders | customers
             → JOINED_VIA → order_items (for product-order link)
```

---

### 1.5 Performance Ambiguity

**Question:** "Show me product performance"

**Ambiguous Term:** `performance`

**Possible Interpretations:**
| Interpretation | Metrics Needed | Tables |
|----------------|----------------|--------|
| Sales Performance | Revenue, units sold | `orders → order_items → products` |
| Margin Performance | Revenue - Cost | `order_items → products` |
| Velocity | Units per time period | `order_items` with dates |
| Conversion | Views to purchases | External data needed |
| Return Rate | Returns / Sales | `orders` with status filter |

---

### 1.6 Value Ambiguity

**Question:** "Who are our high-value customers?"

**Ambiguous Term:** `high-value`

**Possible Interpretations:**
| Interpretation | Metric | Threshold |
|----------------|--------|-----------|
| Total Spend | `SUM(orders.net_amount)` | Top 20%? Top 100? |
| ARR | `customers.arr_amount` | > $10K? $50K? |
| Frequency | Order count | > 10 orders? |
| Recency | Days since last order | Within 30 days? |
| LTV Prediction | Calculated metric | Model-based |

**Multi-table Path:**
```
customers → orders → order_items → products (for margin)
customers → subscriptions (for ARR)
customers → payments (for payment behavior)
```

---

### 1.7 Sales Ambiguity

**Question:** "What were sales last month?"

**Ambiguous Term:** `sales`

**Possible Interpretations:**
| Interpretation | Table | Filter |
|----------------|-------|--------|
| Order Value | `orders.net_amount` | `order_date` in month |
| Shipped Orders | `orders` | `status = 'shipped'` |
| Collected Revenue | `payments.amount` | `status = 'captured'` |
| Units Sold | `order_items.quantity` | Via order date |
| New ARR | `subscriptions.arr` | `start_date` in month |

---

### 1.8 Discount Ambiguity

**Question:** "How much did we discount?"

**Ambiguous Term:** `discount`

**Possible Interpretations:**
| Interpretation | Source | Calculation |
|----------------|--------|-------------|
| Order Discounts | `orders.discount_amount` | `SUM(discount_amount)` |
| Line Item Discounts | `order_items.discount_percent` | Percentage applied |
| Promo Code Usage | `orders.promo_code` | Count of promo orders |
| Effective Discount | Derived | `1 - (net/gross)` |

---

## 2. Multi-Hop Join Questions

Questions requiring traversal through multiple tables with non-obvious paths.

### 2.1 Product-to-Payment Path (3 hops)

**Question:** "Which products have the highest payment failure rates?"

**Required Path:**
```
products → order_items → orders → payments
         ↓              ↓        ↓
   product_id    →  order_id → order_id
```

**Join Complexity:**
- Products don't directly link to payments
- Must traverse through order_items and orders
- Aggregation at product level with payment status filter

**SQL Pattern:**
```sql
SELECT
    p.product_name,
    COUNT(CASE WHEN pay.status = 'failed' THEN 1 END) as failures,
    COUNT(*) as total_payments,
    SAFE_DIVIDE(failures, total_payments) as failure_rate
FROM products p
JOIN order_items oi ON p.product_id = oi.product_id
JOIN orders o ON oi.order_id = o.order_id
JOIN payments pay ON o.order_id = pay.order_id
GROUP BY p.product_name
ORDER BY failure_rate DESC
```

---

### 2.2 Customer Segment to Product Category (3 hops)

**Question:** "What product categories do Enterprise customers buy most?"

**Required Path:**
```
customers → orders → order_items → products
    ↓         ↓          ↓           ↓
 segment  customer_id  order_id   category_name
```

**Why Graph Helps:**
- Direct question about customers and products
- No direct FK between customers and products
- Graph shows the path: `CUSTOMER --places--> ORDER --contains--> ITEM --is--> PRODUCT`

---

### 2.3 Geographic Revenue by Product (3 hops)

**Question:** "Which products sell best in EMEA?"

**Required Path:**
```
customers (region) → orders → order_items → products
        ↓               ↓          ↓           ↓
    region='EMEA'   customer_id  quantities  product_name
```

**Ambiguity Layer:**
- "Sell best" = highest revenue? most units? most orders?
- EMEA = customer region or shipping country?

---

### 2.4 Subscription Renewal with Order History (4 hops)

**Question:** "Do customers who bought hardware renew subscriptions at higher rates?"

**Required Path:**
```
customers → orders → order_items → products (filter: Hardware)
    ↓
customers → subscriptions → (compare renewal rates)
```

**Complex Join Pattern:**
- Requires two paths from customers
- One path filters by product category
- Other path calculates renewal metrics
- Final comparison between groups

---

### 2.5 Payment Method by Customer Segment (3 hops with aggregation)

**Question:** "What payment methods do SMB customers prefer?"

**Required Path:**
```
customers → orders → payments
    ↓          ↓         ↓
 segment   customer_id  payment_method
```

**Aggregation Needed:**
```sql
SELECT
    pay.payment_method,
    COUNT(*) as usage_count,
    SUM(pay.amount) as total_amount
FROM customers c
JOIN orders o ON c.customer_id = o.customer_id
JOIN payments pay ON o.order_id = pay.order_id
WHERE c.segment = 'SMB'
GROUP BY pay.payment_method
```

---

### 2.6 Product Affinity (Self-join via orders)

**Question:** "What products are frequently bought together?"

**Required Path:**
```
order_items (item 1) → orders ← order_items (item 2)
         ↓                           ↓
    product_id                  product_id (different)
```

**Why Non-Obvious:**
- Requires self-join pattern on order_items
- Graph shows: `PRODUCT --in_order_with--> PRODUCT`
- This is a discovered relationship, not explicit FK

---

### 2.7 Customer Lifetime Value Calculation (4 tables)

**Question:** "Calculate customer lifetime value"

**Required Tables:**
```
customers
    ├→ orders → order_items → products (for margin calculation)
    │              └→ (revenue and COGS)
    └→ subscriptions (for recurring revenue)
         └→ (MRR/ARR contribution)
```

**Why Complex:**
- LTV combines one-time and recurring revenue
- Margin calculation requires product costs
- Time-to-first-value needs order dates
- Graph must show all paths from customer to revenue

---

### 2.8 Regional Subscription Performance

**Question:** "Which region has the best subscription retention?"

**Required Path:**
```
customers (region) → subscriptions (status, dates)
        ↓                   ↓
      region          calculate retention
```

**Graph Insight:**
- Customer region is NOT on subscriptions table
- Must join to get geographic dimension
- Retention calculation needs cohort logic

---

## 3. Role-Dependent Questions

Same question, different answers based on who's asking.

### 3.1 "What's our conversion rate?"

| Role | Interpretation | Calculation |
|------|----------------|-------------|
| **Sales** | Lead to Customer | `new_customers / leads` |
| **Product** | Trial to Paid | `paid_subscriptions / trials` |
| **Marketing** | Click to Order | `orders / click_count` |
| **Finance** | Quote to Cash | `paid_orders / quotes` |

**Graph Navigation:**
```
glossary:conversion → CONTEXT_FOR_ROLE → [Sales, Product, Marketing, Finance]
                    → CALCULATION → role-specific formula
                    → REQUIRES_DATA → role-specific tables
```

---

### 3.2 "Show me top performers"

| Role | Subject | Metric |
|------|---------|--------|
| **Sales** | Sales reps | Revenue closed |
| **Product** | Features | Usage/engagement |
| **Operations** | Suppliers/vendors | Fulfillment rate |
| **Marketing** | Campaigns | ROI/conversions |
| **Finance** | Products | Margin contribution |

---

### 3.3 "What's driving growth?"

| Role | Focus Area | Tables Needed |
|------|------------|---------------|
| **Sales** | New logos, upsells | `customers`, `subscriptions` |
| **Product** | Feature adoption | Usage data |
| **Marketing** | Channel performance | `customers.lead_source`, attribution |
| **Finance** | ARR/MRR expansion | `subscriptions` with cohort |

---

### 3.4 "Which customers need attention?"

| Role | Criteria | Query Logic |
|------|----------|-------------|
| **Sales** | Renewal coming up | `subscriptions.renewal_date` soon |
| **Support** | Many tickets | Support data |
| **Success** | Declining usage | Usage trend down |
| **Finance** | Payment issues | `payments.status = 'failed'` |

**Multi-table for Finance interpretation:**
```sql
SELECT DISTINCT c.*
FROM customers c
JOIN orders o ON c.customer_id = o.customer_id
JOIN payments p ON o.order_id = p.order_id
WHERE p.status = 'failed'
  AND p.payment_date > DATE_SUB(CURRENT_DATE(), INTERVAL 30 DAY)
```

---

### 3.5 "What's our risk exposure?"

| Role | Risk Type | Analysis |
|------|-----------|----------|
| **Finance** | Revenue concentration | Top customer % |
| **Sales** | Churn risk | At-risk accounts |
| **Operations** | Fulfillment | Delayed orders |
| **Product** | Technical debt | (Non-data) |

---

## 4. Temporal Ambiguity Questions

Questions where time range interpretation varies.

### 4.1 "What were sales last month?"

**Ambiguities:**
- Calendar month vs. 30 days rolling?
- Completed month or month-to-date?
- Order date, ship date, or payment date?

**Time Columns in Schema:**
| Table | Date Columns |
|-------|--------------|
| orders | `order_date`, `order_timestamp`, `created_at` |
| payments | `payment_date`, `payment_timestamp` |
| subscriptions | `start_date`, `end_date`, `renewal_date` |
| customers | `signup_date`, `created_at` |

---

### 4.2 "Show me YTD performance"

**Ambiguities:**
- Fiscal year or calendar year?
- Fiscal year start: Jan 1? Apr 1? Jul 1?
- Include current period or completed only?

---

### 4.3 "What's our quarterly trend?"

**Ambiguities:**
- How many quarters to show?
- Current quarter included (incomplete)?
- Quarter definition (calendar vs fiscal)?

---

### 4.4 "Compare to same period last year"

**Ambiguities:**
- Same calendar dates or same business days?
- Account for holidays?
- Leap year handling?

---

### 4.5 "What's our growth rate?"

**Ambiguities:**
- Period-over-period (MoM, QoQ, YoY)?
- Compound annual growth rate (CAGR)?
- Point-to-point vs. average?

---

## 5. Cross-Domain Questions

Questions spanning multiple business areas.

### 5.1 "Impact of discounts on customer lifetime"

**Domains Crossed:** Finance → Customer Success

**Required Analysis:**
1. Identify customers who used discounts (`orders.promo_code`, `orders.discount_amount`)
2. Track their subsequent behavior (`orders` over time)
3. Compare to non-discount customers
4. Calculate LTV difference

**Tables Needed:**
```
customers → orders (with discount info) → subsequent orders (behavior)
         → subscriptions (for recurring impact)
```

---

### 5.2 "Does product category affect subscription retention?"

**Domains Crossed:** Product → Subscription/Finance

**Required Path:**
```
products → order_items → orders → customers → subscriptions
    ↓           ↓          ↓          ↓            ↓
 category    link      link      link      retention calc
```

**Analysis Steps:**
1. Categorize customers by first product category purchased
2. Track subscription status over time
3. Compare retention by category

---

### 5.3 "Which channels bring highest-value subscribers?"

**Domains Crossed:** Marketing → Sales → Finance

**Required Tables:**
```
customers.lead_source (Marketing)
    → subscriptions.arr (Finance)
    → cohort analysis (comparison)
```

---

### 5.4 "Payment failures by customer segment and product"

**Domains Crossed:** Finance → Customer → Product

**3-way Analysis:**
```
                    payments (failures)
                          ↓
customers ← orders → order_items → products
    ↓                                  ↓
 segment                          category
```

---

### 5.5 "Seasonal patterns by region and category"

**Domains Crossed:** Geographic → Product → Temporal

**Complex Query:**
```sql
SELECT
    c.region,
    p.category_name,
    EXTRACT(MONTH FROM o.order_date) as month,
    SUM(oi.line_total) as revenue
FROM customers c
JOIN orders o ON c.customer_id = o.customer_id
JOIN order_items oi ON o.order_id = oi.order_id
JOIN products p ON oi.product_id = p.product_id
GROUP BY c.region, p.category_name, month
```

---

## 6. Aggregation Ambiguity Questions

Questions where the level of aggregation is unclear.

### 6.1 "What's our average order value?"

**Granularity Options:**
| Level | Calculation |
|-------|-------------|
| Overall | `SUM(net_amount) / COUNT(orders)` |
| Per Customer | Average of customer AOVs |
| Per Segment | By customer segment |
| Per Channel | By sales channel |
| Per Period | Monthly/quarterly AOV |

---

### 6.2 "What's our best-selling product?"

**Metric Options:**
| Metric | Ranking Basis |
|--------|---------------|
| Revenue | `SUM(line_total)` |
| Units | `SUM(quantity)` |
| Orders | `COUNT(DISTINCT order_id)` |
| Customers | `COUNT(DISTINCT customer_id)` |

**Ambiguity:** "Best-selling" could mean any of these.

---

### 6.3 "Show customer distribution"

**Dimension Options:**
- By segment
- By region
- By signup cohort
- By order frequency
- By revenue tier
- By subscription plan

---

### 6.4 "What's our payment success rate?"

**Denominator Ambiguity:**
| Approach | Denominator |
|----------|-------------|
| By payment | All payment attempts |
| By order | Orders with payments |
| By customer | Unique customers |
| By amount | Dollar-weighted |

---

## Question Complexity Matrix

| Question ID | Disambiguation | Joins | Role-Dep | Temporal | Difficulty |
|-------------|----------------|-------|----------|----------|------------|
| 1.1 | Yes (5 interpretations) | 1 | Yes | Yes | High |
| 1.2 | Yes (5 interpretations) | 0-2 | Partial | No | Medium |
| 1.3 | Yes (5 interpretations) | 1-2 | Yes | Yes | High |
| 2.1 | No | 4 | No | No | High |
| 2.2 | Partial | 4 | Partial | No | Medium |
| 2.4 | No | 5+ | No | Yes | Very High |
| 3.1 | Yes (by role) | Variable | Yes | No | High |
| 4.1 | No | 1 | No | Yes | Medium |
| 5.1 | Partial | 3+ | No | Yes | Very High |
| 6.1 | Yes (aggregation) | 1 | Partial | Optional | Medium |

---

## Graph Relationship Types Needed

For the Knowledge Graph to navigate these questions, it needs these relationship types:

### Entity Relationships
```
CUSTOMER --places--> ORDER
ORDER --contains--> ORDER_ITEM
ORDER_ITEM --for_product--> PRODUCT
ORDER --paid_via--> PAYMENT
CUSTOMER --subscribes_to--> SUBSCRIPTION
```

### Semantic Relationships
```
GLOSSARY_TERM --resolves_to--> TABLE_COLUMN
GLOSSARY_TERM --preferred_by--> ROLE
GLOSSARY_TERM --requires_join--> TABLE_PATH
METRIC --calculated_from--> [COLUMNS]
METRIC --aggregation_level--> DIMENSION
```

### Discovered Relationships
```
PRODUCT --bought_with--> PRODUCT (affinity)
CUSTOMER_SEGMENT --prefers--> PAYMENT_METHOD
REGION --seasonal_pattern--> PRODUCT_CATEGORY
DISCOUNT_USER --lifetime_value--> COMPARISON
```

---

## Using These Questions

### For Testing NL2SQL

1. Input the raw question without context
2. Verify system identifies ambiguity
3. Check disambiguation prompt is appropriate
4. Provide clarification
5. Verify correct join path is selected
6. Validate generated SQL

### For Demonstrating Graph Value

1. Show how graph navigation identifies paths
2. Demonstrate role-based interpretation switching
3. Highlight non-obvious join paths the graph reveals
4. Compare with naive direct-table approach

### For Evaluating Accuracy

| Category | Target Accuracy |
|----------|-----------------|
| Ambiguity Detection | 95% |
| Correct Disambiguation | 85% |
| Join Path Selection | 80% |
| Role Context Application | 90% |
| Full Query Correctness | 70% |

---

## Appendix: Expected SQL Patterns

### Pattern A: Multi-hop Revenue by Dimension
```sql
-- Revenue by product category for a customer segment
SELECT
    p.category_name,
    SUM(oi.line_total) as revenue
FROM customers c
JOIN orders o ON c.customer_id = o.customer_id
JOIN order_items oi ON o.order_id = oi.order_id
JOIN products p ON oi.product_id = p.product_id
WHERE c.segment = :segment
  AND o.order_date BETWEEN :start_date AND :end_date
GROUP BY p.category_name
ORDER BY revenue DESC
```

### Pattern B: Customer Cohort Analysis
```sql
-- Retention by signup cohort
WITH cohorts AS (
    SELECT
        customer_id,
        DATE_TRUNC(signup_date, MONTH) as cohort_month
    FROM customers
)
SELECT
    c.cohort_month,
    COUNT(DISTINCT CASE WHEN s.status = 'active' THEN c.customer_id END) as active,
    COUNT(DISTINCT c.customer_id) as total
FROM cohorts c
LEFT JOIN subscriptions s ON c.customer_id = s.customer_id
GROUP BY c.cohort_month
```

### Pattern C: Cross-Domain Aggregation
```sql
-- Payment failures by customer segment and product category
SELECT
    c.segment,
    p.category_name,
    COUNT(CASE WHEN pay.status = 'failed' THEN 1 END) as failures,
    COUNT(*) as attempts
FROM customers c
JOIN orders o ON c.customer_id = o.customer_id
JOIN order_items oi ON o.order_id = oi.order_id
JOIN products p ON oi.product_id = p.product_id
JOIN payments pay ON o.order_id = pay.order_id
GROUP BY c.segment, p.category_name
HAVING failures > 0
ORDER BY failures DESC
```

---

**Last Updated:** 2025-01-28
**Questions Count:** 63
**Complexity Distribution:** Low (15%), Medium (35%), High (35%), Very High (15%)
