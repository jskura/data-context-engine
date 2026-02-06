# Shared Module

Consolidated mock data and utilities for all Context Engine demos.

## Overview

This module provides a single source of truth for demo data, eliminating duplication and ensuring consistency across all demos.

## Files

| File | Purpose |
|------|---------|
| `mock-data.js` | All mock data and helper functions |

## Data Structures

### Tables (Physical Layer)
```javascript
{
  id: 'customers',
  name: 'customers',
  schema: 'demo_raw',
  layer: 'physical',
  description: 'Core customer master data...',
  rows: 15420,
  sizeBytes: 2456000,
  lastUpdated: '2026-01-29T08:30:00Z',
  freshnessHours: 4,
  qualityScore: 95,
  queryCountWeek: 342,
  columns: [
    { name: 'customer_id', type: 'STRING', isPrimaryKey: true, isPII: false, description: '...' },
    // ...
  ],
  tags: ['master-data', 'customer-360']
}
```

### Foreign Keys
```javascript
{
  from: 'orders.customer_id',
  to: 'customers.customer_id',
  confidence: 0.99,
  joinType: 'INNER'
}
```

### Glossary Terms (Business Layer)
```javascript
{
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
      // ...
    ]
  }
}
```

### Role Defaults
```javascript
{
  FINANCE: {
    name: 'Finance',
    description: 'Finance, Accounting, FP&A...',
    defaultInterpretations: {
      revenue: 'recognized_revenue',
      customer: 'billing_account',
      // ...
    },
    preferredMetrics: ['ARR', 'MRR', ...],
    preferredTimePeriod: 'fiscal_quarter',
    color: '#22d3ee'
  }
}
```

### Graph Nodes
```javascript
{
  id: 'customers',
  label: 'customers',
  layer: 'physical',
  nodeType: 'table',
  accentColor: '#22d3ee'
}
```

### Graph Edges
```javascript
{
  source: 'customers',
  target: 'stg_customers',
  relationshipType: 'TRANSFORMED',
  edgeType: 'lineage'
}
```

## Helper Functions

### getRoleDefault(term, role)
Get the default interpretation for a term based on user role.

```javascript
import { getRoleDefault } from './shared/mock-data.js';

const interpretation = getRoleDefault('revenue', 'SALES');
// Returns: { id: 'arr', label: 'ARR', table: 'subscriptions', ... }
```

### disambiguateTerm(term)
Get all interpretations for an ambiguous term.

```javascript
import { disambiguateTerm } from './shared/mock-data.js';

const term = disambiguateTerm('revenue');
// Returns full glossary term with all interpretations
```

### getTable(tableId)
Find a table by ID.

```javascript
import { getTable } from './shared/mock-data.js';

const table = getTable('customers');
// Returns full table definition
```

### getTableColumns(tableId)
Get all columns for a table.

```javascript
import { getTableColumns } from './shared/mock-data.js';

const columns = getTableColumns('customers');
// Returns array of column definitions
```

### findJoinPath(fromTable, toTable)
Find foreign key relationship between two tables.

```javascript
import { findJoinPath } from './shared/mock-data.js';

const fk = findJoinPath('orders', 'customers');
// Returns: { from: 'orders.customer_id', to: 'customers.customer_id', ... }
```

### getPIIColumns(tableId)
Get PII columns for a table.

```javascript
import { getPIIColumns } from './shared/mock-data.js';

const piiCols = getPIIColumns('customers');
// Returns: ['email', 'name']
```

### getNodesByLayer(layer)
Get graph nodes filtered by layer.

```javascript
import { getNodesByLayer } from './shared/mock-data.js';

const physical = getNodesByLayer('physical');
// Returns nodes in physical layer
```

### getEdgesByType(edgeType)
Get graph edges filtered by type.

```javascript
import { getEdgesByType } from './shared/mock-data.js';

const lineage = getEdgesByType('lineage');
// Returns lineage edges
```

## Usage

```javascript
// ES Module import
import {
  MOCK_DATA,
  TABLES,
  GLOSSARY_TERMS,
  ROLE_DEFAULTS,
  getRoleDefault,
  disambiguateTerm
} from './shared/mock-data.js';

// Or import the consolidated object
import MOCK_DATA from './shared/mock-data.js';
```

## Data Categories

### Tables (6)
- `customers` - Customer master data
- `orders` - Transaction data
- `products` - Product catalog
- `subscriptions` - Recurring revenue
- `user_activity` - Engagement events
- `support_tickets` - Support data

### Glossary Terms (8)
- `revenue` - Financial (5 interpretations)
- `customer` - Customer (4 interpretations)
- `active` - Customer (3 interpretations)
- `churn` - Customer (3 interpretations)
- `margin` - Financial (3 interpretations)
- `segment` - Customer (3 interpretations)
- `growth` - Financial (3 interpretations)
- `top` - Operational (3 interpretations)

### Roles (4)
- `FINANCE` - Cyan (#22d3ee)
- `SALES` - Purple (#a78bfa)
- `PRODUCT` - Green (#34d399)
- `OPERATIONS` - Pink (#f472b6)

### Graph Layers
- `physical` - Raw tables (6 nodes)
- `logical` - dbt models (5 nodes)
- `semantic` - Metrics (4 nodes)
- `business` - Glossary terms (4 nodes)

### Edge Types
- `lineage` - Data transformation flow
- `semantic` - IMPLEMENTS/MATERIALIZES
- `usage` - QUERIED_TOGETHER patterns

## Related Documentation

- [../DEMO_INDEX.md](../DEMO_INDEX.md) - Complete demo inventory
- [../ASSUMPTIONS.md](../ASSUMPTIONS.md) - Detailed data model assumptions
