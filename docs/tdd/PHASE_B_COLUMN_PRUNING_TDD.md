# Phase B: Column Pruning — Technical Design

**PRD:** `docs/design/GRAPH_CONTEXT_PRD.md`
**Depends on:** Phase A (join key columns must be identified)
**Status:** Ready for implementation
**Files to modify:** `packaging.py`, `models.py`, `test_context_enrichment.py`

## Problem

The prompt context includes every column of every recommended table with full descriptions, types, and sample values. For a typical query this produces 150-200+ lines of column information, most of it irrelevant. The LLM has to wade through `_fivetran_synced`, `is_deleted`, `updated_at` to find the 5 columns that actually matter.

## Design

### Column Relevance Classification

Add an `is_relevant` boolean to `ColumnInfo` (default `False`) and a method to classify columns:

```python
@dataclass
class ColumnInfo:
    # ... existing fields ...
    is_relevant: bool = False  # Set during pruning
```

**Classification rules (in order of priority):**

| Rule | is_relevant | Reason |
|------|-------------|--------|
| Column name matches an extracted concept | True | Direct query relevance |
| Column role is `measure`, `dimension`, `key`, or `temporal` | True | Semantic layer role |
| Column is PK or FK | True | Join key |
| Column is used in a discovered join path | True | Needed for JOIN |
| Column name matches a glossary term | True | Business term |
| Everything else | False | Background schema |

### Prompt Rendering (Two-Tier)

Modify `_generate_prompt_context()` table rendering:

**Tier 1 — Relevant columns (full detail):**
```
- customer_id (STRING) [KEY]: Unique customer identifier
- mrr_amount (FLOAT64) [MEASURE: SUM]: Monthly recurring revenue in dollars
- date_month (DATE) [TEMPORAL]: The month this MRR is attributed to
```

**Tier 2 — Background columns (compact, one line):**
```
Other columns: mrr_id (STRING), plan_id (STRING), account_id (STRING),
  billing_interval (STRING), is_churned (BOOL), created_at (TIMESTAMP), ...
```

### Configuration

Add to `PackagingConfig`:

```python
@dataclass
class PackagingConfig:
    # ... existing fields ...
    max_relevant_columns: int = 15       # Max relevant columns shown in full
    show_background_columns: bool = True # Show compact list of remaining
    prune_columns: bool = True           # Enable/disable pruning
```

### Column Relevance Marking

New method in `ContextPackager`:

```python
def _mark_relevant_columns(
    self,
    tables: List[TableRecommendation],
    concepts: List[BusinessConcept],
    join_paths: List[JoinPath],
    glossary_matches: List[GlossaryTermMatch],
) -> None:
    """Mark columns as relevant based on concepts, roles, and joins."""

    # Build sets for fast lookup
    concept_terms = {c.concept.lower() for c in concepts}
    concept_terms |= {syn.lower() for c in concepts for syn in c.synonyms}

    join_columns = set()
    for jp in join_paths:
        for cond in jp.conditions:
            join_columns.add(cond.left_column_name.lower())
            join_columns.add(cond.right_column_name.lower())

    glossary_terms = set()
    if glossary_matches:
        glossary_terms = {g.term_name.lower() for g in glossary_matches}

    for table in tables:
        for col in table.columns:
            col_lower = col.name.lower()

            # Rule 1: Concept match
            if any(term in col_lower or col_lower in term for term in concept_terms):
                col.is_relevant = True
                continue

            # Rule 2: Semantic role
            role = getattr(col, 'role', None)
            if role and role != ColumnRole.ATTRIBUTE:
                col.is_relevant = True
                continue

            # Rule 3: PK/FK
            if col.is_primary_key or col.is_foreign_key:
                col.is_relevant = True
                continue

            # Rule 4: Join column
            if col_lower in join_columns:
                col.is_relevant = True
                continue

            # Rule 5: Glossary match
            if col_lower in glossary_terms:
                col.is_relevant = True
                continue
```

### Updated Prompt Rendering

```python
# In _generate_prompt_context(), replace the table columns section:

# Relevant columns (full detail)
relevant_cols = [c for c in t.columns if c.is_relevant][:self._config.max_relevant_columns]
if relevant_cols:
    table_lines.append("\nColumns:")
    for col in relevant_cols:
        col_desc = f"- {col.name} ({col.data_type})"
        # ... existing role/PK/FK annotation logic ...
        if col.description:
            col_desc += f": {col.description}"
        table_lines.append(col_desc)

# Background columns (compact)
background_cols = [c for c in t.columns if not c.is_relevant]
if background_cols and self._config.show_background_columns:
    names = ", ".join(f"{c.name} ({c.data_type})" for c in background_cols)
    table_lines.append(f"\nOther columns: {names}")
```

## Integration Point

`_mark_relevant_columns()` is called in `ContextPackager.package()` after join path discovery:

```python
def package(self, ...):
    # ... existing code ...
    # After join paths are available:
    self._mark_relevant_columns(tables, concepts, join_paths, glossary_matches)
    # ... generate prompt context ...
```

## Tests

### Unit Tests

```python
class TestColumnPruning:
    """Tests for column relevance marking and prompt pruning."""

    def test_concept_match_marks_relevant(self):
        """Column matching a concept is marked relevant."""

    def test_role_marks_relevant(self):
        """Columns with measure/dimension/key/temporal roles are relevant."""

    def test_pk_fk_marks_relevant(self):
        """PK and FK columns are always relevant."""

    def test_join_column_marks_relevant(self):
        """Columns in join conditions are relevant."""

    def test_glossary_match_marks_relevant(self):
        """Columns matching glossary terms are relevant."""

    def test_attribute_columns_not_relevant(self):
        """Plain attribute columns are not marked relevant."""

    def test_prompt_relevant_full_detail(self):
        """Relevant columns render with description and type."""

    def test_prompt_background_compact(self):
        """Background columns render as compact name list."""

    def test_prompt_pruning_disabled(self):
        """When prune_columns=False, all columns shown in full."""

    def test_pruning_reduces_token_count(self):
        """Pruned prompt is significantly shorter than unpruned."""

    def test_concept_substring_match(self):
        """'revenue' concept matches 'total_revenue' column."""
```

## Acceptance Criteria

- [ ] Columns classified into relevant/background tiers
- [ ] Relevant columns shown with full description, type, role annotation
- [ ] Background columns shown as compact `name (type)` list
- [ ] Prompt token count reduced 40-60% for typical queries
- [ ] Pruning configurable (can be disabled)
- [ ] All existing tests pass (backward compatible)
- [ ] Sample values only shown for relevant columns
