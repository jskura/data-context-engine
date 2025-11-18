# ADR-001: Columns as Separate Graph Nodes

**Status**: Accepted
**Date**: 2024-01-XX
**Decision Makers**: Architecture Team
**Stakeholders**: Data Engineering, Analytics, Data Governance

## Context

Our knowledge extraction platform builds a comprehensive graph of data assets across BigQuery, dbt, Dataform, and Dataplex. The initial design represented tables and datasets as nodes, with column information stored as properties within table nodes.

However, we identified several requirements that demand more granular representation:

1. **Column-Level Lineage**: Data engineers need to trace how individual columns flow through transformations (e.g., `raw.customers.email` → `staging.customers.email_address` → `analytics.dim_customers.customer_email`)

2. **Business Glossary Mapping**: Business analysts want to map glossary terms to specific columns (e.g., "Customer Identifier" → `customers.customer_id`)

3. **Data Classification**: Compliance teams need to tag individual columns with sensitivity levels (PII, confidential, public) and track those tags through lineage

4. **Foreign Key Relationships**: Understanding referential integrity requires explicit column-to-column relationships (e.g., `orders.customer_id` → `customers.id`)

5. **Column-Specific Metadata**: Data quality metrics, profiling statistics, and business context are often column-specific

6. **Impact Analysis**: When a source column changes, we need to identify all downstream columns affected

## Decision

**We will represent columns as separate nodes in the graph, connected to their parent tables via HAS_COLUMN relationships.**

### Graph Model

```
(Dataset) -[:CONTAINS]-> (Table) -[:HAS_COLUMN]-> (Column)
```

### Node Structure

**Column Node**:
```json
{
  "id": "bigquery:project.dataset.table.column_name",
  "type": "column",
  "properties": {
    "name": "customer_id",
    "data_type": "INT64",
    "mode": "REQUIRED",
    "description": "Unique identifier for customers",
    "ordinal_position": 1,
    "is_nullable": false,
    "is_partition_column": false
  },
  "metadata": {
    "extraction_timestamp": "2024-01-01T00:00:00Z",
    "source_plugin": "BigQueryExtractor"
  }
}
```

### Relationship Types

#### Structural Relationships
- **HAS_COLUMN**: `(Table) -[:HAS_COLUMN]-> (Column)`
  - Links columns to their parent tables
  - Properties: `ordinal_position`

#### Column-Level Lineage
- **DERIVED_FROM**: `(Column) -[:DERIVED_FROM]-> (Column)`
  - Traces granular data derivation
  - Properties: `transformation_logic`, `confidence_score`
  - Example: `dbt_model.customer_id -[:DERIVED_FROM {transformation_logic: "SELECT id AS customer_id"}]-> bigquery.raw_customers.id`

#### Referential Integrity
- **FOREIGN_KEY**: `(Column) -[:FOREIGN_KEY]-> (Column)`
  - Documents foreign key constraints
  - Properties: `constraint_name`, `on_delete`, `on_update`
  - Example: `orders.customer_id -[:FOREIGN_KEY]-> customers.id`

#### Business Glossary (Logical Layer)
- **APPLIES_TO**: `(GlossaryTerm) -[:APPLIES_TO]-> (Column)`
  - Maps business terms to physical columns
  - Properties: `confidence`, `approved_by`, `approved_date`
  - Example: `"Customer Identifier" -[:APPLIES_TO]-> customers.customer_id`

#### Data Classification
- **HAS_TAG**: `(Column) -[:HAS_TAG]-> (Tag)`
  - Attaches metadata tags (PII, sensitivity, classification)
  - Properties: `applied_by`, `applied_date`
  - Example: `email_column -[:HAS_TAG]-> PII_High`

#### Data Quality
- **HAS_ASSERTION**: `(Column) -[:HAS_ASSERTION]-> (Assertion)`
  - Links columns to data quality tests
  - Example: `revenue_column -[:HAS_ASSERTION]-> not_null_assertion`

- **HAS_QUALITY_METRIC**: `(Column) -[:HAS_QUALITY_METRIC]-> (QualityMetric)`
  - Tracks quality scores over time
  - Example: `date_column -[:HAS_QUALITY_METRIC]-> completeness_metric`

- **HAS_POLICY**: `(Column) -[:HAS_POLICY]-> (Policy)`
  - Documents access control or masking policies
  - Example: `ssn_column -[:HAS_POLICY]-> masking_policy`

## Use Cases Enabled

### 1. Column-Level Impact Analysis

**Query**: "If I change the data type of `raw.customers.email`, what downstream columns are affected?"

```cypher
MATCH path = (source:Column {id: "bigquery:project.raw.customers.email"})
             -[:DERIVED_FROM*]->(target:Column)
RETURN target.id, target.name, target.data_type
```

### 2. PII Data Discovery

**Query**: "Show me all columns tagged as PII and their downstream dependencies"

```cypher
MATCH (col:Column)-[:HAS_TAG]->(tag:Tag {name: "PII"})
OPTIONAL MATCH (col)<-[:DERIVED_FROM*]-(downstream:Column)
RETURN col.id, collect(downstream.id) as affected_columns
```

### 3. Business Glossary to Physical Mapping

**Query**: "Which physical columns implement the 'Customer Identifier' business term?"

```cypher
MATCH (term:GlossaryTerm {name: "Customer Identifier"})
      -[:APPLIES_TO]->(col:Column)
      <-[:HAS_COLUMN]-(table:Table)
RETURN table.name, col.name, col.description
```

### 4. Foreign Key Lineage

**Query**: "Trace the lineage of all foreign key relationships from `orders` table"

```cypher
MATCH (orders:Table {name: "orders"})-[:HAS_COLUMN]->(fk_col:Column)
      -[:FOREIGN_KEY]->(pk_col:Column)
      <-[:HAS_COLUMN]-(pk_table:Table)
RETURN fk_col.name, pk_table.name, pk_col.name
```

### 5. Complete Column Lineage with Business Context

**Query**: "Show the full lineage of `analytics.customers.email` including transformations, business terms, and quality tests"

```cypher
MATCH path = (source:Column)-[:DERIVED_FROM*]->(target:Column {id: "bigquery:project.analytics.customers.email"})
OPTIONAL MATCH (target)-[:APPLIES_TO]-(term:GlossaryTerm)
OPTIONAL MATCH (target)-[:HAS_ASSERTION]->(assertion:Assertion)
OPTIONAL MATCH (target)-[:HAS_TAG]->(tag:Tag)
RETURN path, term, assertion, tag
```

## Consequences

### Benefits

1. **Granular Lineage**: Full column-level data lineage for precise impact analysis
2. **Business Context**: Direct mapping from business terms to physical columns
3. **Compliance**: Clear visibility into PII/sensitive data flow
4. **Data Quality**: Column-specific quality metrics and assertions
5. **Rich Metadata**: Detailed profiling and statistics per column
6. **Flexible Querying**: Graph queries can traverse at table or column level

### Costs

1. **Increased Node Count**:
   - A table with 50 columns creates 51 nodes (1 table + 50 columns)
   - Typical BigQuery project with 1,000 tables × 30 columns average = 30,000 column nodes
   - Mitigation: Batch operations and optimized Neo4j queries

2. **Query Complexity**:
   - Some queries need to traverse through column nodes
   - Example: Table-to-table lineage now requires `(Table)-[:HAS_COLUMN]->(Column)-[:DERIVED_FROM]->(Column)<-[:HAS_COLUMN]-(Table)`
   - Mitigation: Create convenience methods in adapter for common patterns

3. **Storage Requirements**:
   - Each column node requires ~1-2KB (properties + relationships)
   - 30,000 columns ≈ 30-60MB additional storage
   - Mitigation: Neo4j compression, minimal baseline

4. **Migration Effort**:
   - Existing extractors must be updated to create column nodes
   - Graph queries must be adapted for new structure
   - Mitigation: Phased rollout, backward-compatible queries where possible

### Performance Considerations

**Optimization Strategies**:

1. **Batch Creation**: Create column nodes in batches of 500 using `UNWIND`
   ```cypher
   UNWIND $columns AS col
   MERGE (c:Column {id: col.id})
   SET c += col.properties
   ```

2. **Indexes**: Create indexes on frequently queried properties
   ```cypher
   CREATE INDEX column_id FOR (c:Column) ON (c.id)
   CREATE INDEX column_name FOR (c:Column) ON (c.name)
   CREATE INDEX column_type FOR (c:Column) ON (c.data_type)
   ```

3. **Relationship Direction**: Optimize for common traversal patterns
   - `DERIVED_FROM` points from target to source (query: "what are my sources?")
   - `HAS_COLUMN` points from table to column (query: "list all columns")

4. **Lazy Loading**: Load column details only when needed
   - Initial queries fetch table-level information
   - Column details loaded on-demand for detailed analysis

## Implementation Notes

### Entity Types Added

```python
class EntityType(str, Enum):
    COLUMN = "column"  # New: Column as separate node
```

### Relationship Types Added

```python
class RelationshipType(str, Enum):
    HAS_COLUMN = "HAS_COLUMN"          # Table → Column
    DERIVED_FROM = "DERIVED_FROM"      # Column → Column (lineage)
    FOREIGN_KEY = "FOREIGN_KEY"        # Column → Column (FK)
    APPLIES_TO = "APPLIES_TO"          # GlossaryTerm → Column
    HAS_TAG = "HAS_TAG"                # Column → Tag
    HAS_ASSERTION = "HAS_ASSERTION"    # Column → Assertion
    HAS_QUALITY_METRIC = "HAS_QUALITY_METRIC"  # Column → Metric
    HAS_POLICY = "HAS_POLICY"          # Column → Policy
```

### Extractor Updates Required

1. **BigQueryExtractor**: Extract column metadata from INFORMATION_SCHEMA.COLUMNS
2. **dbt Extractor**: Parse column-level lineage from dbt models
3. **Dataform Extractor**: Extract column definitions and dependencies
4. **Dataplex Lineage Extractor**: Process column-level lineage events
5. **Dataplex Glossary Extractor**: Create APPLIES_TO relationships

## Alternatives Considered

### Alternative 1: Columns as Properties

**Approach**: Store columns as JSON/array properties within table nodes

**Rejected Because**:
- Cannot create relationships to/from individual columns
- No column-level lineage
- No business glossary mapping to specific columns
- Difficult to query column-specific information

### Alternative 2: Hybrid Approach

**Approach**: Store basic columns as properties, create nodes only for "important" columns

**Rejected Because**:
- Adds complexity (two different representations)
- "Important" is subjective and changes over time
- Inconsistent graph model

### Alternative 3: Column Group Nodes

**Approach**: Group related columns into nodes (e.g., "PII columns", "key columns")

**Rejected Because**:
- Loses granularity
- Still cannot represent column-to-column relationships
- Arbitrary grouping criteria

## References

- [Neo4j Best Practices for Data Lineage](https://neo4j.com/docs/graph-data-science/)
- [Google Dataplex Column-Level Lineage](https://cloud.google.com/dataplex/docs/lineage)
- [dbt Column-Level Lineage](https://docs.getdbt.com/docs/collaborate/column-level-lineage)
- IMPLEMENTATION_PLAN.md - Phase 1, 2, 3 requirements
- CLAUDE.md - Graph layers and architecture

## Decision Log

- **2024-01-XX**: Decision proposed during Phase 1 implementation
- **2024-01-XX**: Approved after discussion of use cases and performance implications
- **2024-01-XX**: Implementation started with models.py updates
