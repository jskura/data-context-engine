# Dataplex Business Glossary

Business glossary definitions for the E-Commerce Analytics demo.

## Structure

```
dataplex/
├── glossary_config.yaml      # Main config
├── categories/
│   ├── finance_terms.yaml    # 12 finance terms
│   ├── customer_terms.yaml   # 12 customer terms
│   └── product_terms.yaml    # 12 product terms
├── term_relationships.yaml   # Synonyms, related terms
├── column_mappings.yaml      # BigQuery/dbt mappings
└── load_dataplex_glossary.py # Loader script
```

## Usage

```bash
# Validate YAML
python load_dataplex_glossary.py --validate

# Generate mock JSON
python load_dataplex_glossary.py --mock --output glossary.json

# Load to Dataplex (requires GCP)
python load_dataplex_glossary.py
```

## Terms Summary

| Category | Terms |
|----------|-------|
| Finance | Revenue, MRR, ARR, Net Revenue, CLV, AOV, CAC, ARPU, Gross Margin, Net Profit Margin, Payback Period, LTV:CAC Ratio |
| Customer | Enterprise/Mid-Market/SMB/Consumer Segments, Churn Rate, Retention Rate, NPS, NRR, Active Users, DAU, MAU, Repeat Purchase Rate |
| Product | Conversion Rate, Cart Abandonment, Return Rate, Feature Adoption, Time to Value, Units Sold, Revenue per Product, Inventory Turnover, Order Fulfillment Time, On-Time Delivery, CSAT, Usage Frequency |

**Total: 36 terms across 4 categories**
