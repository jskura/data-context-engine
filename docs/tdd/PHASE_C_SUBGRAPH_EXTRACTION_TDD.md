# Phase C: Subgraph Extraction — Technical Design

**PRD:** `docs/design/GRAPH_CONTEXT_PRD.md`
**Depends on:** Phase A (join paths), Phase B (column pruning)
**Status:** Ready for implementation
**Files to create:** `context/subgraph.py`, `tests/unit/test_subgraph.py`
**Files to modify:** `packaging.py`, `traversal.py`

## Problem

The prompt context is a flat list of tables and columns. No relational structure is communicated — the LLM doesn't know that `fct_mrr` joins to `dim_customers` via `customer_id`, or that `total_mrr` is a metric computed from `fct_mrr.mrr_amount`. The graph has this structure, but it's lost during packaging.

## Design

### ContextSubgraph Data Model

```python
# context/subgraph.py

@dataclass
class SubgraphNode:
    """A node in the context subgraph."""
    id: str
    label: str                    # Display name
    node_type: str                # table, column, metric, semantic_model
    properties: Dict[str, Any]    # role, data_type, agg, etc.

@dataclass
class SubgraphEdge:
    """An edge in the context subgraph."""
    source_id: str
    target_id: str
    edge_type: str                # JOIN, HAS_COLUMN, DEPENDS_ON, USES_MEASURE, etc.
    label: str                    # Human-readable: "customer_id", "SUM(mrr_amount)"
    confidence: float = 1.0
    properties: Dict[str, Any] = field(default_factory=dict)

@dataclass
class ContextSubgraph:
    """A relevant subgraph extracted for context generation."""
    nodes: List[SubgraphNode]
    edges: List[SubgraphEdge]
    focus_node_ids: Set[str]      # Tables/entities most relevant to the query
```

### SubgraphExtractor

```python
class SubgraphExtractor:
    """Extracts a relevant subgraph from traversal results."""

    def extract(
        self,
        tables: List[TableRecommendation],
        join_paths: List[JoinPath],
        metric_definitions: List[MetricDefinition],
        concepts: List[BusinessConcept],
    ) -> ContextSubgraph:
        """Build a context subgraph from traversal results."""
```

**Algorithm:**

1. **Add table nodes** — one node per recommended table
2. **Add relevant column nodes** — only `is_relevant=True` columns (from Phase B)
3. **Add HAS_COLUMN edges** — table → relevant columns, with role annotation
4. **Add JOIN edges** — from Phase A join paths, with join column labels
5. **Add metric nodes** — one node per resolved metric definition
6. **Add USES_MEASURE edges** — metric → table/column for measure columns
7. **Query lineage edges** — 1-hop `DEPENDS_ON` between recommended tables:
   ```cypher
   MATCH (t1:Entity)-[r]->(t2:Entity)
   WHERE t1.id IN $table_ids AND t2.id IN $table_ids
     AND type(r) CONTAINS 'DEPENDS_ON'
   RETURN t1.id, t2.id
   ```

### Prompt Rendering: Graph Triples

New section in `_generate_prompt_context()` inserted **before** the detailed table section:

```markdown
# Schema Graph
fct_mrr --[HAS_COLUMN]--> mrr_amount [MEASURE: SUM]
fct_mrr --[HAS_COLUMN]--> customer_id [KEY]
fct_mrr --[HAS_COLUMN]--> date_month [TEMPORAL]
fct_mrr --[JOIN: customer_id = customer_id]--> dim_customers
fct_mrr --[DEPENDS_ON]--> stg_stripe__subscriptions
dim_customers --[HAS_COLUMN]--> customer_id [KEY]
dim_customers --[HAS_COLUMN]--> customer_segment [DIMENSION]
total_mrr (metric) --[COMPUTED_FROM]--> fct_mrr.mrr_amount [SUM]
```

**Rendering rules:**
- Tables: plain name
- Columns: `name [ROLE]` or `name [ROLE: AGG]`
- Joins: `--[JOIN: left_col = right_col]-->`
- Lineage: `--[DEPENDS_ON]-->`
- Metrics: `name (metric) --[COMPUTED_FROM]--> table.column [AGG]`

### Triple Renderer

```python
def render_triples(self, subgraph: ContextSubgraph) -> str:
    """Render subgraph as graph triples for LLM prompt."""
    lines = []

    # Group edges by source for readability
    edges_by_source = defaultdict(list)
    for edge in subgraph.edges:
        edges_by_source[edge.source_id].append(edge)

    node_lookup = {n.id: n for n in subgraph.nodes}

    for source_id in sorted(edges_by_source.keys()):
        source = node_lookup.get(source_id)
        if not source:
            continue

        for edge in edges_by_source[source_id]:
            target = node_lookup.get(edge.target_id)
            if not target:
                continue

            source_label = self._format_node(source)
            target_label = self._format_node(target)
            edge_label = self._format_edge(edge)

            lines.append(f"{source_label} --[{edge_label}]--> {target_label}")

    return "\n".join(lines)
```

### Integration

In `ContextPackager.package()`:

```python
# After join paths and column pruning:
subgraph = self._subgraph_extractor.extract(
    tables=tables,
    join_paths=join_paths,
    metric_definitions=metric_definitions,
    concepts=concepts,
)
graph_triples = self._subgraph_extractor.render_triples(subgraph)

# Pass to prompt generation
prompt_context = self._generate_prompt_context(
    ...,
    graph_triples=graph_triples,
)
```

In `_generate_prompt_context()`:
```python
# Insert graph triples before Available Tables
if graph_triples:
    sections.append(f"# Schema Graph\n{graph_triples}")
```

### ContextPackage Extension

Add optional `subgraph` field to `ContextPackage`:

```python
@dataclass
class ContextPackage:
    # ... existing fields ...
    subgraph: Optional[Dict[str, Any]] = None  # {nodes: [...], edges: [...]}
```

This allows the UI to render the subgraph as a dedicated visualization.

## Tests

### Unit Tests (`test_subgraph.py`)

```python
class TestSubgraphExtraction:
    """Tests for context subgraph extraction."""

    def test_extract_tables_as_nodes(self):
        """Each recommended table becomes a node."""

    def test_extract_relevant_columns_only(self):
        """Only is_relevant columns become nodes."""

    def test_extract_join_edges(self):
        """Join paths become JOIN edges with column labels."""

    def test_extract_metric_nodes(self):
        """Metric definitions become metric nodes."""

    def test_extract_uses_measure_edges(self):
        """Metrics connect to their measure columns."""

    def test_empty_inputs(self):
        """Empty tables/joins/metrics returns empty subgraph."""


class TestTripleRendering:
    """Tests for graph triple prompt rendering."""

    def test_render_has_column(self):
        """HAS_COLUMN renders as: table --[HAS_COLUMN]--> col [ROLE]."""

    def test_render_join(self):
        """JOIN renders as: t1 --[JOIN: col = col]--> t2."""

    def test_render_depends_on(self):
        """DEPENDS_ON renders as: t1 --[DEPENDS_ON]--> t2."""

    def test_render_metric(self):
        """Metric renders as: metric (metric) --[COMPUTED_FROM]--> table.col."""

    def test_render_grouped_by_source(self):
        """Edges grouped by source node for readability."""

    def test_render_empty_subgraph(self):
        """Empty subgraph returns empty string."""


class TestPromptIntegration:
    """Tests for graph triples in prompt context."""

    def test_prompt_includes_schema_graph(self):
        """Prompt has # Schema Graph section when subgraph exists."""

    def test_prompt_schema_graph_before_tables(self):
        """Schema Graph section appears before Available Tables."""

    def test_prompt_no_schema_graph_when_empty(self):
        """No Schema Graph section when subgraph is empty."""
```

## Acceptance Criteria

- [ ] Subgraph extracted from tables, columns, joins, and metrics
- [ ] Graph triples rendered in prompt context
- [ ] Triples are human-readable and LLM-parseable
- [ ] Schema Graph section appears before Available Tables
- [ ] Empty subgraph gracefully omitted
- [ ] ContextPackage includes optional `subgraph` dict for UI
- [ ] All existing tests pass
