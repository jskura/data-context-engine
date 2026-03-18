# Schema Vocabulary Enrichment — Technical Design Document

**Status:** Proposed
**PRD:** `docs/design/SCHEMA_VOCABULARY_ENRICHMENT_PRD.md`
**Last Updated:** 2026-03-12

---

## 1. Overview

This TDD specifies the implementation of offline LLM-based schema vocabulary enrichment. The feature generates `search_aliases[]` and `business_questions[]` properties for table and column entities in the knowledge graph, bridging the vocabulary gap between user queries and schema metadata.

**Key files created/modified:**

| File | Action | Purpose |
|------|--------|---------|
| `knowledge_extraction/enrichment/__init__.py` | Create | Package init |
| `knowledge_extraction/enrichment/vocabulary_enricher.py` | Create | Core enrichment logic |
| `knowledge_extraction/enrichment/prompts.py` | Create | LLM prompt templates |
| `knowledge_extraction/enrichment/models.py` | Create | Data models (TableVocabulary, EnrichmentResult) |
| `knowledge_extraction/llm/models.py` | Modify | Add GEMINI_FLASH_LITE model |
| `knowledge_extraction/llm/providers/google.py` | Modify | Add model name mapping + cost |
| `knowledge_extraction/cli.py` | Modify | Add `--strategy vocabulary` to `enrich` command |
| `knowledge_extraction/storage/neo4j_adapter.py` | Modify | Add full-text index in `_initialize_schema()` |
| `knowledge_extraction/context/traversal.py` | Modify | Add vocabulary search in `_query_tables_by_concepts()` |
| `knowledge_extraction/embeddings/gemini_adapter.py` | Modify | Include `search_aliases` in embedding text |
| `scripts/daily_intelligence.sh` | Modify | Add step 5b for vocabulary enrichment |
| `knowledge_extraction/context/extraction.py` | Modify | Remove hardcoded `CONCEPT_SYNONYMS` |
| `tests/unit/test_vocabulary_enricher.py` | Create | Unit tests |
| `tests/integration/test_vocabulary_enrichment.py` | Create | Integration tests |

---

## 2. Data Models

### 2.1 `knowledge_extraction/enrichment/models.py`

```python
"""Data models for vocabulary enrichment."""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, List, Optional


@dataclass
class TableVocabulary:
    """Generated vocabulary for a table and its columns."""
    table_id: str
    table_name: str
    table_aliases: List[str] = field(default_factory=list)       # 5-8 aliases
    table_questions: List[str] = field(default_factory=list)     # 3-5 business questions
    column_aliases: Dict[str, List[str]] = field(default_factory=dict)  # column_name → [aliases]
    model_used: str = ""
    generated_at: str = ""

    @property
    def total_aliases(self) -> int:
        return len(self.table_aliases) + sum(len(v) for v in self.column_aliases.values())


@dataclass
class EnrichmentResult:
    """Result of a vocabulary enrichment run."""
    tables_enriched: int = 0
    tables_skipped: int = 0           # already fresh
    tables_failed: int = 0
    columns_enriched: int = 0
    total_aliases_generated: int = 0
    total_questions_generated: int = 0
    llm_calls: int = 0
    total_tokens_used: int = 0
    total_cost_usd: float = 0.0
    duration_seconds: float = 0.0
    errors: List[str] = field(default_factory=list)

    @property
    def tables_processed(self) -> int:
        return self.tables_enriched + self.tables_skipped + self.tables_failed
```

### 2.2 LLM Model Addition — `knowledge_extraction/llm/models.py`

Add to `LLMModel` enum:

```python
# Google models
GEMINI_FLASH_LITE = "gemini-2.5-flash-lite"  # Stable GA — cheapest option
```

Add to `MODEL_PROVIDER_MAP`:

```python
LLMModel.GEMINI_FLASH_LITE: LLMProvider.GOOGLE,
```

### 2.3 Google Provider Update — `knowledge_extraction/llm/providers/google.py`

Add to `GoogleClient.COSTS`:

```python
LLMModel.GEMINI_FLASH_LITE: (0.000038, 0.00015),  # Preview pricing
```

Add to `GoogleClient.MODEL_NAMES`:

```python
LLMModel.GEMINI_FLASH_LITE: "gemini-2.5-flash-lite",
```

---

## 3. LLM Prompt Templates

### 3.1 `knowledge_extraction/enrichment/prompts.py`

```python
"""LLM prompt templates for vocabulary enrichment."""

VOCABULARY_SYSTEM_PROMPT = """You are a data catalog enrichment assistant. \
You generate searchable metadata for database schema elements. \
Your output helps users find tables and columns using natural business language."""

VOCABULARY_TABLE_PROMPT = """\
Given a database table and its columns, generate searchable metadata.

## Table
Name: {table_name}
Description: {table_description}
Tags: {table_tags}
Source system: {source_system}
Dataset: {dataset}

## Columns
{columns_text}

## Instructions

For THE TABLE, generate:
1. table_aliases: 5-8 alternative names or phrases a business user might use to refer \
to this table. Include domain synonyms, abbreviations, and natural language descriptions.
2. table_questions: 3-5 natural language questions that this table would help answer.

For EACH COLUMN, generate:
1. aliases: 2-4 alternative names a business user might use. Include the business \
concept the column represents.

Rules:
- Aliases must be lowercase, no underscores
- Include both technical and business terminology
- Include the domain area (e.g., "support", "billing", "product usage")
- Questions must be realistic business questions, not technical queries
- Keep aliases concise (1-4 words each)
- Do NOT repeat the original name as an alias

Respond in JSON:
{{
  "table_aliases": ["..."],
  "table_questions": ["..."],
  "columns": {{
    "column_name": ["alias1", "alias2"],
    ...
  }}
}}"""


def build_table_context(
    table_name: str,
    table_description: str,
    table_tags: list[str],
    source_system: str,
    dataset: str,
    columns: list[dict],
) -> str:
    """Build the LLM prompt for a table + columns enrichment call.

    Args:
        table_name: Table name (e.g., "fct_tickets")
        table_description: Table description from metadata
        table_tags: Tags assigned to the table
        source_system: Source system name (e.g., "zendesk")
        dataset: Parent dataset name
        columns: List of column dicts with keys: name, data_type, description

    Returns:
        Formatted prompt string ready for LLM call.
    """
    columns_lines = []
    for col in columns:
        name = col.get("name", "")
        dtype = col.get("data_type", col.get("type", ""))
        desc = col.get("description", "")
        line = f"  - {name} ({dtype})"
        if desc:
            line += f": {desc}"
        columns_lines.append(line)

    columns_text = "\n".join(columns_lines) if columns_lines else "  (no columns)"

    return VOCABULARY_TABLE_PROMPT.format(
        table_name=table_name,
        table_description=table_description or "(no description)",
        table_tags=", ".join(table_tags) if table_tags else "(none)",
        source_system=source_system or "(unknown)",
        dataset=dataset or "(unknown)",
        columns_text=columns_text,
    )
```

---

## 4. Core Enricher Implementation

### 4.1 `knowledge_extraction/enrichment/vocabulary_enricher.py`

```python
"""
Vocabulary enricher — generates search aliases and business questions
for graph entities using LLM-based metadata expansion.

Usage:
    enricher = VocabularyEnricher(storage, llm_client)
    result = await enricher.enrich_all()
"""

import asyncio
import json
import logging
import time
from datetime import datetime
from typing import Any, Dict, List, Optional

from ..llm.client import BaseLLMClient
from ..llm.models import LLMModel
from ..storage.neo4j_adapter import Neo4jAdapter
from .models import EnrichmentResult, TableVocabulary
from .prompts import VOCABULARY_SYSTEM_PROMPT, build_table_context

logger = logging.getLogger(__name__)


class VocabularyEnricher:
    """
    Generates searchable aliases and business questions for graph entities
    using LLM-based metadata expansion.

    Follows the ColumnPatternTagger pattern:
    1. Query entities from Neo4j
    2. Process each entity (LLM call instead of regex match)
    3. Write results back to Neo4j as node properties
    """

    # Validation limits
    MAX_ALIAS_WORDS = 5
    MAX_TABLE_ALIASES = 10
    MAX_COLUMN_ALIASES = 6
    MAX_TABLE_QUESTIONS = 8

    def __init__(
        self,
        storage: Neo4jAdapter,
        llm_client: BaseLLMClient,
        model: LLMModel = LLMModel.GEMINI_FLASH_LITE,
        batch_size: int = 5,
        skip_if_fresh: bool = True,
    ) -> None:
        self._storage = storage
        self._llm_client = llm_client
        self._model = model
        self._batch_size = batch_size
        self._skip_if_fresh = skip_if_fresh

    async def enrich_all(
        self,
        dry_run: bool = False,
        force: bool = False,
    ) -> EnrichmentResult:
        """Enrich all tables and their columns in the graph.

        Args:
            dry_run: If True, report what would be enriched without making LLM calls.
            force: If True, re-enrich all entities regardless of freshness.

        Returns:
            EnrichmentResult with counts and cost summary.
        """
        start = time.perf_counter()
        result = EnrichmentResult()

        tables = self._get_enrichable_tables(force=force)
        logger.info(f"Found {len(tables)} tables to enrich (force={force})")

        if dry_run:
            result.tables_skipped = 0
            result.tables_enriched = len(tables)
            result.duration_seconds = time.perf_counter() - start
            return result

        # Process in batches for rate limiting
        for i in range(0, len(tables), self._batch_size):
            batch = tables[i : i + self._batch_size]
            tasks = [self._enrich_single_table(t, result) for t in batch]
            await asyncio.gather(*tasks)

        result.duration_seconds = time.perf_counter() - start
        return result

    async def enrich_table(self, table_id: str) -> Optional[TableVocabulary]:
        """Enrich a single table by ID. Returns None if table not found."""
        tables = self._storage.query(
            """
            MATCH (t:Entity)
            WHERE (t.canonical_id = $id OR t.id = $id)
              AND t.type IN ['table', 'view']
            RETURN t.canonical_id AS id, t.id AS node_id, t.name AS name,
                   t.description AS description, t.tags AS tags,
                   t.source_system AS source_system, t.dataset AS dataset
            LIMIT 1
            """,
            {"id": table_id},
        )
        if not tables:
            return None

        table = tables[0]
        columns = self._get_columns_for_table(table["id"] or table["node_id"])
        vocab = await self._generate_vocabulary(table, columns)
        if vocab:
            await self._write_to_graph(vocab)
        return vocab

    # ── Private Methods ──────────────────────────────────────────────

    def _get_enrichable_tables(self, force: bool = False) -> List[Dict[str, Any]]:
        """Query tables that need vocabulary enrichment.

        Skips tables where vocabulary_enriched_at >= last_updated unless force=True.
        """
        if force or not self._skip_if_fresh:
            query = """
                MATCH (t:Entity)
                WHERE t.type IN ['table', 'view']
                RETURN t.canonical_id AS id, t.id AS node_id, t.name AS name,
                       t.description AS description, t.tags AS tags,
                       t.source_system AS source_system, t.dataset AS dataset
                ORDER BY t.name
            """
        else:
            query = """
                MATCH (t:Entity)
                WHERE t.type IN ['table', 'view']
                  AND (
                    t.vocabulary_enriched_at IS NULL
                    OR t.vocabulary_enriched_at < coalesce(t.last_updated, datetime())
                  )
                RETURN t.canonical_id AS id, t.id AS node_id, t.name AS name,
                       t.description AS description, t.tags AS tags,
                       t.source_system AS source_system, t.dataset AS dataset
                ORDER BY t.name
            """
        return self._storage.query(query, {})

    def _get_columns_for_table(self, table_id: str) -> List[Dict[str, Any]]:
        """Get all columns for a table entity."""
        query = """
            MATCH (t:Entity)-[r]->(c:Entity)
            WHERE (t.canonical_id = $id OR t.id = $id)
              AND type(r) CONTAINS 'HAS_COLUMN'
              AND c.type = 'column'
            RETURN c.canonical_id AS id, c.id AS node_id, c.name AS name,
                   c.data_type AS data_type, c.description AS description,
                   c.is_primary_key AS is_pk, c.is_foreign_key AS is_fk,
                   c.sample_values AS sample_values
            ORDER BY c.name
        """
        return self._storage.query(query, {"id": table_id})

    async def _enrich_single_table(
        self,
        table: Dict[str, Any],
        result: EnrichmentResult,
    ) -> None:
        """Enrich a single table, updating the result object."""
        table_name = table.get("name", "unknown")
        try:
            columns = self._get_columns_for_table(
                table.get("id") or table.get("node_id", "")
            )
            vocab = await self._generate_vocabulary(table, columns)
            if vocab:
                await self._write_to_graph(vocab)
                result.tables_enriched += 1
                result.columns_enriched += len(vocab.column_aliases)
                result.total_aliases_generated += vocab.total_aliases
                result.total_questions_generated += len(vocab.table_questions)
                result.llm_calls += 1
                logger.info(
                    f"Enriched {table_name}: {len(vocab.table_aliases)} table aliases, "
                    f"{len(vocab.table_questions)} questions, "
                    f"{len(vocab.column_aliases)} columns"
                )
            else:
                result.tables_failed += 1
                result.errors.append(f"No vocabulary generated for {table_name}")
        except Exception as e:
            result.tables_failed += 1
            result.errors.append(f"Error enriching {table_name}: {str(e)}")
            logger.error(f"Failed to enrich {table_name}: {e}")

    async def _generate_vocabulary(
        self,
        table: Dict[str, Any],
        columns: List[Dict[str, Any]],
    ) -> Optional[TableVocabulary]:
        """Call LLM to generate vocabulary for a table + columns.

        Uses Gemini JSON mode for structured output.
        """
        prompt = build_table_context(
            table_name=table.get("name", ""),
            table_description=table.get("description", ""),
            table_tags=table.get("tags") or [],
            source_system=table.get("source_system", ""),
            dataset=table.get("dataset", ""),
            columns=columns,
        )

        try:
            response_text = await self._llm_call_json(prompt)
            vocab = self._parse_response(
                response_text,
                table_id=table.get("id") or table.get("node_id", ""),
                table_name=table.get("name", ""),
                columns=columns,
            )
            return vocab
        except Exception as e:
            logger.error(f"LLM call failed for {table.get('name')}: {e}")
            return None

    async def _llm_call_json(self, prompt: str) -> str:
        """Make an LLM call with JSON mode enabled.

        Uses the google-genai SDK directly for JSON mode support,
        falling back to generate_text() + manual JSON parsing.
        """
        # Try JSON mode via google-genai directly
        try:
            from google.genai import types as genai_types
        except ImportError:
            genai_types = None

        if genai_types and hasattr(self._llm_client, "_client"):
            model_name = self._llm_client.MODEL_NAMES.get(
                self._model,
                self._llm_client.MODEL_NAMES.get(
                    self._llm_client.get_default_model(), "gemini-2.5-flash"
                ),
            )
            config = genai_types.GenerateContentConfig(
                response_mime_type="application/json",
                max_output_tokens=1024,
                temperature=0.2,
            )
            full_prompt = f"{VOCABULARY_SYSTEM_PROMPT}\n\n{prompt}"

            loop = asyncio.get_event_loop()
            response = await loop.run_in_executor(
                None,
                lambda: self._llm_client._client.models.generate_content(
                    model=model_name,
                    contents=full_prompt,
                    config=config,
                ),
            )
            return response.text if response.text else ""

        # Fallback: use generate_text() without JSON mode
        return await self._llm_client.generate_text(
            prompt=prompt,
            system_prompt=VOCABULARY_SYSTEM_PROMPT,
            max_tokens=1024,
            temperature=0.2,
        )

    def _parse_response(
        self,
        response_text: str,
        table_id: str,
        table_name: str,
        columns: List[Dict[str, Any]],
    ) -> Optional[TableVocabulary]:
        """Parse LLM JSON response into TableVocabulary.

        Applies validation:
        - Rejects aliases identical to entity name
        - Rejects aliases longer than MAX_ALIAS_WORDS words
        - Truncates lists exceeding max counts
        - Lowercases all aliases
        """
        try:
            data = json.loads(response_text)
        except json.JSONDecodeError:
            logger.warning(f"Invalid JSON from LLM for {table_name}: {response_text[:200]}")
            return None

        table_name_lower = table_name.lower().replace("_", " ")

        # Parse and validate table aliases
        raw_aliases = data.get("table_aliases", [])
        table_aliases = self._validate_aliases(raw_aliases, table_name_lower)
        table_aliases = table_aliases[: self.MAX_TABLE_ALIASES]

        # Parse table questions
        table_questions = [
            q.strip() for q in data.get("table_questions", [])
            if isinstance(q, str) and q.strip()
        ]
        table_questions = table_questions[: self.MAX_TABLE_QUESTIONS]

        # Parse column aliases
        column_data = data.get("columns", {})
        column_names = {c.get("name", ""): c for c in columns}
        column_aliases: Dict[str, List[str]] = {}

        for col_name, aliases in column_data.items():
            if col_name not in column_names:
                continue  # LLM hallucinated a column name
            if not isinstance(aliases, list):
                continue
            col_name_lower = col_name.lower().replace("_", " ")
            validated = self._validate_aliases(aliases, col_name_lower)
            if validated:
                column_aliases[col_name] = validated[: self.MAX_COLUMN_ALIASES]

        return TableVocabulary(
            table_id=table_id,
            table_name=table_name,
            table_aliases=table_aliases,
            table_questions=table_questions,
            column_aliases=column_aliases,
            model_used=self._model.value,
            generated_at=datetime.utcnow().isoformat(),
        )

    def _validate_aliases(self, aliases: list, original_name_lower: str) -> List[str]:
        """Validate and clean a list of aliases.

        Rules:
        - Lowercase, stripped
        - Not identical to the original name
        - Not longer than MAX_ALIAS_WORDS words
        - Not empty or purely numeric
        - No duplicates
        """
        seen = set()
        validated = []
        for alias in aliases:
            if not isinstance(alias, str):
                continue
            clean = alias.strip().lower()
            if not clean or clean in seen:
                continue
            if clean == original_name_lower:
                continue  # No value in repeating the name
            if len(clean.split()) > self.MAX_ALIAS_WORDS:
                continue  # Too specific
            if clean.isnumeric():
                continue
            seen.add(clean)
            validated.append(clean)
        return validated

    async def _write_to_graph(self, vocab: TableVocabulary) -> None:
        """Write vocabulary properties to Neo4j nodes.

        Sets search_aliases, business_questions, vocabulary_enriched_at,
        and vocabulary_model on table and column entities.
        """
        # Write table properties
        self._storage.query(
            """
            MATCH (t:Entity)
            WHERE t.canonical_id = $id OR t.id = $id
            SET t.search_aliases = $aliases,
                t.business_questions = $questions,
                t.vocabulary_enriched_at = datetime(),
                t.vocabulary_model = $model
            """,
            {
                "id": vocab.table_id,
                "aliases": vocab.table_aliases,
                "questions": vocab.table_questions,
                "model": vocab.model_used,
            },
        )

        # Write column properties
        for col_name, aliases in vocab.column_aliases.items():
            self._storage.query(
                """
                MATCH (t:Entity)-[r]->(c:Entity)
                WHERE (t.canonical_id = $table_id OR t.id = $table_id)
                  AND type(r) CONTAINS 'HAS_COLUMN'
                  AND c.type = 'column'
                  AND c.name = $col_name
                SET c.search_aliases = $aliases,
                    c.vocabulary_enriched_at = datetime(),
                    c.vocabulary_model = $model
                """,
                {
                    "table_id": vocab.table_id,
                    "col_name": col_name,
                    "aliases": aliases,
                    "model": vocab.model_used,
                },
            )
```

---

## 5. Neo4j Schema Changes

### 5.1 Full-Text Index — `knowledge_extraction/storage/neo4j_adapter.py`

Add to `_initialize_schema()` indexes list:

```python
# Full-text index for vocabulary search
"CREATE FULLTEXT INDEX entity_vocabulary IF NOT EXISTS "
"FOR (n:Entity) ON EACH [n.name, n.description]"
```

**Note on `search_aliases`:** Neo4j full-text indexes require properties to be strings, not arrays. The `search_aliases` property is a `string[]`. Two options:

1. **Option A (recommended):** Store a flattened `search_aliases_text` string property alongside the array, indexed by the full-text index. Updated in `_write_to_graph()`:
   ```python
   SET t.search_aliases_text = apoc.text.join($aliases, ' ')
   ```
   Or without APOC:
   ```python
   SET t.search_aliases_text = reduce(s = '', a IN $aliases | s + ' ' + a)
   ```

2. **Option B:** Use the existing full-text index on `name` + `description` only. Search `search_aliases` via explicit `any()` in Cypher WHERE clause. Simpler, no extra property.

**Decision: Option B for POC.** The `any(alias IN t.search_aliases WHERE ...)` Cypher clause is sufficient for the current graph size (~120 tables). Full-text index can be added later if performance requires it.

The full-text index on `name` + `description` already exists via `search_repository.py`. No schema changes needed for POC.

### 5.2 Properties Added to Entity Nodes

| Property | Type | Applied To | Description |
|----------|------|------------|-------------|
| `search_aliases` | `string[]` | table, view, column | LLM-generated alternative names |
| `business_questions` | `string[]` | table, view | Synthetic business questions |
| `vocabulary_enriched_at` | `datetime` | table, view, column | Enrichment timestamp for incremental |
| `vocabulary_model` | `string` | table, view, column | LLM model used |
| `search_aliases_text` | `string` | (future) | Flattened aliases for full-text index |

---

## 6. Traversal Integration

### 6.1 Modify `_query_tables_by_concepts()` — `knowledge_extraction/context/traversal.py`

Expand the Cypher WHERE clause to search `search_aliases`:

**Current** (line 1558-1563):
```cypher
MATCH (t:Entity)
WHERE t.type IN ['table', 'view', 'dataset']
  AND any(name IN $names WHERE
      toLower(t.name) CONTAINS name
      OR any(tag IN t.tags WHERE toLower(tag) CONTAINS name)
  )
```

**After:**
```cypher
MATCH (t:Entity)
WHERE t.type IN ['table', 'view', 'dataset']
  AND any(name IN $names WHERE
      toLower(t.name) CONTAINS name
      OR any(tag IN t.tags WHERE toLower(tag) CONTAINS name)
      OR any(alias IN coalesce(t.search_aliases, []) WHERE alias CONTAINS name)
  )
```

The `coalesce(t.search_aliases, [])` handles entities that haven't been enriched yet (property is `null`).

### 6.2 Relevance Scoring for Vocabulary Matches

In the Python code after the Cypher query (lines 1592-1629), add vocabulary match detection:

```python
# After existing relevance scoring logic
# Check if match came from vocabulary alias
if not any(name in table_name_lower for name in all_names):
    # Not a name match — check if alias matched
    table_aliases = [a.lower() for a in (r.get("search_aliases") or [])]
    for c in (concepts or []):
        cword = c.concept.lower()
        concept_names = [cword] + [s.lower() for s in (c.synonyms or [])]
        if any(name in alias for name in concept_names for alias in table_aliases):
            if relevance < 0.80:
                relevance = 0.80
                reason = f"Vocabulary match: '{c.concept}'"
            break
```

Update the Cypher RETURN clause to include `search_aliases`:

```cypher
RETURN t.id as id,
       t.name as name,
       t.description as description,
       t.search_aliases as search_aliases,
       ...
```

---

## 7. Embedding Text Update

### 7.1 Modify `build_embedding_text()` — `knowledge_extraction/embeddings/gemini_adapter.py`

After the tags section (line 363), add aliases:

```python
# After tags block
aliases = entity.get("search_aliases", [])
if aliases:
    parts.append(f"Aliases: {', '.join(aliases[:10])}")
```

This ensures the semantic embedding vector for `fct_tickets` includes "support tickets", "help desk tickets", etc., making it close to "support" in embedding space.

---

## 8. CLI Integration

### 8.1 Modify `enrich` command — `knowledge_extraction/cli.py`

**Change the strategy `click.Choice`** (line 1038):

```python
type=click.Choice(["usage", "tags", "vocabulary", "all"]),
```

**Add `--force` option** after `--dry-run`:

```python
@click.option("--force", is_flag=True, help="Re-enrich all entities regardless of freshness")
```

**Add vocabulary strategy block** (after the `tags` block, before `usage`):

```python
if strategy in ("vocabulary", "all"):
    from knowledge_extraction.enrichment.vocabulary_enricher import VocabularyEnricher
    from knowledge_extraction.llm.providers.google import GoogleClient
    from knowledge_extraction.llm.models import LLMModel

    with console.status("[bold green]Initializing vocabulary enricher...", spinner="dots"):
        llm_client = GoogleClient()
        enricher = VocabularyEnricher(
            storage=storage,
            llm_client=llm_client,
            model=LLMModel.GEMINI_FLASH_LITE,
            skip_if_fresh=not force,
        )

    with console.status("[bold green]Enriching vocabulary...", spinner="dots"):
        import asyncio
        vocab_result = asyncio.run(enricher.enrich_all(dry_run=dry_run, force=force))

    console.print(
        f"[green]✓ Vocabulary enrichment: "
        f"{vocab_result.tables_enriched} tables, "
        f"{vocab_result.columns_enriched} columns, "
        f"{vocab_result.total_aliases_generated} aliases, "
        f"{vocab_result.total_questions_generated} questions "
        f"({vocab_result.duration_seconds:.1f}s, "
        f"${vocab_result.total_cost_usd:.4f})[/green]"
    )

    if vocab_result.errors:
        for err in vocab_result.errors[:5]:
            console.print(f"[yellow]  ⚠ {err}[/yellow]")
```

**Update function signature:**

```python
def enrich(ctx, strategy, dry_run, force):
```

### 8.2 Daily Pipeline — `scripts/daily_intelligence.sh`

Add after the existing tag enrichment step (step 5), before embeddings (step 6):

```bash
# Step 5b: Schema vocabulary enrichment (LLM-based alias generation)
echo "Step 5b: Vocabulary enrichment..."
knowledge-extract enrich --strategy vocabulary
```

---

## 9. Remove Hardcoded CONCEPT_SYNONYMS

### 9.1 `knowledge_extraction/context/extraction.py`

After vocabulary enrichment is verified working:

1. Delete the `CONCEPT_SYNONYMS` dict
2. Revert `_normalize_concept()` to return `(lower_text, [lower_text])` without synonym expansion
3. The graph traversal now finds tables via `search_aliases` instead

This is Step 10 in the implementation sequence — done last, after eval confirms enrichment works.

---

## 10. Test Specifications

### 10.1 Unit Tests — `tests/unit/test_vocabulary_enricher.py`

```python
"""Tests for VocabularyEnricher."""

import json
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from knowledge_extraction.enrichment.models import EnrichmentResult, TableVocabulary
from knowledge_extraction.enrichment.vocabulary_enricher import VocabularyEnricher
from knowledge_extraction.enrichment.prompts import build_table_context


class TestBuildTableContext:
    """Test prompt construction."""

    def test_basic_table(self):
        prompt = build_table_context(
            table_name="fct_tickets",
            table_description="Support ticket fact table",
            table_tags=["support", "fact"],
            source_system="zendesk",
            dataset="analytics",
            columns=[
                {"name": "ticket_id", "data_type": "STRING", "description": "Primary key"},
                {"name": "status", "data_type": "STRING", "description": "Ticket status"},
            ],
        )
        assert "fct_tickets" in prompt
        assert "Support ticket fact table" in prompt
        assert "ticket_id (STRING): Primary key" in prompt
        assert "zendesk" in prompt

    def test_missing_description(self):
        prompt = build_table_context(
            table_name="dim_dates",
            table_description="",
            table_tags=[],
            source_system="",
            dataset="",
            columns=[],
        )
        assert "(no description)" in prompt
        assert "(no columns)" in prompt

    def test_no_columns(self):
        prompt = build_table_context(
            table_name="t",
            table_description="desc",
            table_tags=[],
            source_system="",
            dataset="",
            columns=[],
        )
        assert "(no columns)" in prompt


class TestParseResponse:
    """Test LLM response parsing and validation."""

    def setup_method(self):
        self.enricher = VocabularyEnricher(
            storage=MagicMock(),
            llm_client=MagicMock(),
        )

    def test_valid_response(self):
        response = json.dumps({
            "table_aliases": ["support tickets", "help desk cases"],
            "table_questions": ["How many tickets opened?"],
            "columns": {
                "ticket_id": ["case id", "support id"],
            },
        })
        vocab = self.enricher._parse_response(
            response, table_id="t1", table_name="fct_tickets",
            columns=[{"name": "ticket_id"}],
        )
        assert vocab is not None
        assert "support tickets" in vocab.table_aliases
        assert len(vocab.table_questions) == 1
        assert "ticket_id" in vocab.column_aliases

    def test_rejects_alias_matching_name(self):
        response = json.dumps({
            "table_aliases": ["fct tickets", "support tickets"],
            "table_questions": [],
            "columns": {},
        })
        vocab = self.enricher._parse_response(
            response, table_id="t1", table_name="fct_tickets",
            columns=[],
        )
        assert "fct tickets" not in vocab.table_aliases
        assert "support tickets" in vocab.table_aliases

    def test_rejects_long_aliases(self):
        response = json.dumps({
            "table_aliases": [
                "this is a very long alias with too many words in it",
                "short alias",
            ],
            "table_questions": [],
            "columns": {},
        })
        vocab = self.enricher._parse_response(
            response, table_id="t1", table_name="t",
            columns=[],
        )
        assert len(vocab.table_aliases) == 1
        assert vocab.table_aliases[0] == "short alias"

    def test_invalid_json(self):
        vocab = self.enricher._parse_response(
            "not json", table_id="t1", table_name="t", columns=[],
        )
        assert vocab is None

    def test_hallucinated_column_ignored(self):
        response = json.dumps({
            "table_aliases": [],
            "table_questions": [],
            "columns": {
                "real_col": ["alias1"],
                "fake_col": ["alias2"],
            },
        })
        vocab = self.enricher._parse_response(
            response, table_id="t1", table_name="t",
            columns=[{"name": "real_col"}],
        )
        assert "real_col" in vocab.column_aliases
        assert "fake_col" not in vocab.column_aliases

    def test_deduplication(self):
        response = json.dumps({
            "table_aliases": ["support", "support", "SUPPORT"],
            "table_questions": [],
            "columns": {},
        })
        vocab = self.enricher._parse_response(
            response, table_id="t1", table_name="t", columns=[],
        )
        assert len(vocab.table_aliases) == 1

    def test_truncation(self):
        response = json.dumps({
            "table_aliases": [f"alias{i}" for i in range(20)],
            "table_questions": [f"question {i}?" for i in range(20)],
            "columns": {},
        })
        vocab = self.enricher._parse_response(
            response, table_id="t1", table_name="t", columns=[],
        )
        assert len(vocab.table_aliases) <= VocabularyEnricher.MAX_TABLE_ALIASES
        assert len(vocab.table_questions) <= VocabularyEnricher.MAX_TABLE_QUESTIONS


class TestValidateAliases:
    """Test alias validation rules."""

    def setup_method(self):
        self.enricher = VocabularyEnricher(
            storage=MagicMock(),
            llm_client=MagicMock(),
        )

    def test_lowercases(self):
        result = self.enricher._validate_aliases(["Support Tickets"], "fct tickets")
        assert result == ["support tickets"]

    def test_rejects_numeric(self):
        result = self.enricher._validate_aliases(["123", "real alias"], "t")
        assert result == ["real alias"]

    def test_rejects_empty(self):
        result = self.enricher._validate_aliases(["", "  ", "valid"], "t")
        assert result == ["valid"]

    def test_rejects_name_match(self):
        result = self.enricher._validate_aliases(["fct tickets", "support"], "fct tickets")
        assert result == ["support"]


class TestEnrichAll:
    """Test the full enrichment pipeline."""

    @pytest.mark.asyncio
    async def test_enrich_all_dry_run(self):
        storage = MagicMock()
        storage.query.return_value = [
            {"id": "t1", "node_id": "t1", "name": "table1"},
            {"id": "t2", "node_id": "t2", "name": "table2"},
        ]
        enricher = VocabularyEnricher(storage=storage, llm_client=MagicMock())
        result = await enricher.enrich_all(dry_run=True)
        assert result.tables_enriched == 2
        assert result.llm_calls == 0

    @pytest.mark.asyncio
    async def test_enrich_all_with_llm(self):
        storage = MagicMock()
        storage.query.side_effect = [
            # _get_enrichable_tables
            [{"id": "t1", "node_id": "t1", "name": "fct_tickets",
              "description": "Support tickets", "tags": ["support"],
              "source_system": "zendesk", "dataset": "analytics"}],
            # _get_columns_for_table
            [{"id": "c1", "node_id": "c1", "name": "ticket_id",
              "data_type": "STRING", "description": "Primary key"}],
            # _write_to_graph (table)
            [],
            # _write_to_graph (column)
            [],
        ]

        llm_client = MagicMock()
        llm_response = json.dumps({
            "table_aliases": ["support tickets", "help desk"],
            "table_questions": ["How many tickets?"],
            "columns": {"ticket_id": ["case id"]},
        })

        enricher = VocabularyEnricher(storage=storage, llm_client=llm_client)
        # Mock the LLM call
        enricher._llm_call_json = AsyncMock(return_value=llm_response)

        result = await enricher.enrich_all()
        assert result.tables_enriched == 1
        assert result.total_aliases_generated == 3  # 2 table + 1 column
        assert result.total_questions_generated == 1

    @pytest.mark.asyncio
    async def test_llm_failure_counted(self):
        storage = MagicMock()
        storage.query.side_effect = [
            [{"id": "t1", "node_id": "t1", "name": "table1",
              "description": "", "tags": [], "source_system": "", "dataset": ""}],
            [],  # no columns
        ]

        enricher = VocabularyEnricher(storage=storage, llm_client=MagicMock())
        enricher._llm_call_json = AsyncMock(side_effect=Exception("API error"))

        result = await enricher.enrich_all()
        assert result.tables_failed == 1
        assert len(result.errors) == 1
        assert "API error" in result.errors[0]
```

### 10.2 Integration Tests — `tests/integration/test_vocabulary_enrichment.py`

```python
"""Integration tests for vocabulary enrichment with Neo4j.

Requires Neo4j running. Mark with @pytest.mark.requires_neo4j.
"""

import pytest
import json
from unittest.mock import AsyncMock, MagicMock

from knowledge_extraction.enrichment.vocabulary_enricher import VocabularyEnricher
from knowledge_extraction.enrichment.models import TableVocabulary


@pytest.mark.requires_neo4j
class TestVocabularyEnrichmentIntegration:
    """Tests against live Neo4j with demo data loaded."""

    @pytest.fixture
    def storage(self, neo4j_adapter):
        """Use the shared neo4j_adapter fixture."""
        return neo4j_adapter

    @pytest.fixture
    def mock_llm(self):
        """Mock LLM that returns realistic vocabulary."""
        llm = MagicMock()
        return llm

    @pytest.mark.asyncio
    async def test_enrichment_writes_properties(self, storage, mock_llm):
        """Verify properties are written to Neo4j nodes."""
        enricher = VocabularyEnricher(storage=storage, llm_client=mock_llm)

        # Get a real table from the graph
        tables = storage.query(
            "MATCH (t:Entity) WHERE t.type = 'table' RETURN t.canonical_id AS id LIMIT 1",
            {},
        )
        if not tables:
            pytest.skip("No tables in graph")

        table_id = tables[0]["id"]

        # Write vocabulary directly
        vocab = TableVocabulary(
            table_id=table_id,
            table_name="test_table",
            table_aliases=["test alias one", "test alias two"],
            table_questions=["What is the test?"],
            column_aliases={},
            model_used="test-model",
            generated_at="2026-03-08T00:00:00",
        )
        await enricher._write_to_graph(vocab)

        # Verify properties were written
        result = storage.query(
            """
            MATCH (t:Entity)
            WHERE t.canonical_id = $id
            RETURN t.search_aliases AS aliases,
                   t.business_questions AS questions,
                   t.vocabulary_model AS model
            """,
            {"id": table_id},
        )
        assert len(result) == 1
        assert result[0]["aliases"] == ["test alias one", "test alias two"]
        assert result[0]["questions"] == ["What is the test?"]
        assert result[0]["model"] == "test-model"

    @pytest.mark.asyncio
    async def test_traversal_finds_enriched_table(self, storage, mock_llm):
        """Verify that _query_tables_by_concepts finds tables via search_aliases."""
        # Write aliases to fct_tickets (if it exists)
        tables = storage.query(
            "MATCH (t:Entity) WHERE t.name = 'fct_tickets' RETURN t.canonical_id AS id",
            {},
        )
        if not tables:
            pytest.skip("fct_tickets not in graph")

        # Set search_aliases
        storage.query(
            """
            MATCH (t:Entity) WHERE t.canonical_id = $id
            SET t.search_aliases = $aliases
            """,
            {"id": tables[0]["id"], "aliases": ["support tickets", "help desk"]},
        )

        # Query using concept "support" — should match via alias
        results = storage.query(
            """
            MATCH (t:Entity)
            WHERE t.type IN ['table', 'view']
              AND any(name IN $names WHERE
                  toLower(t.name) CONTAINS name
                  OR any(tag IN t.tags WHERE toLower(tag) CONTAINS name)
                  OR any(alias IN coalesce(t.search_aliases, []) WHERE alias CONTAINS name)
              )
            RETURN t.name AS name
            """,
            {"names": ["support"]},
        )
        names = [r["name"] for r in results]
        assert "fct_tickets" in names

    @pytest.mark.asyncio
    async def test_incremental_skips_fresh(self, storage, mock_llm):
        """Verify freshness check skips already-enriched tables."""
        enricher = VocabularyEnricher(
            storage=storage, llm_client=mock_llm, skip_if_fresh=True,
        )

        # Mark all tables as freshly enriched
        storage.query(
            """
            MATCH (t:Entity)
            WHERE t.type IN ['table', 'view']
            SET t.vocabulary_enriched_at = datetime(),
                t.last_updated = datetime({epochMillis: 0})
            """,
            {},
        )

        tables = enricher._get_enrichable_tables(force=False)
        assert len(tables) == 0
```

### 10.3 Eval Comparison Test

After implementation, run:

```bash
# Baseline (before enrichment)
python scripts/eval_loop.py --run-name "pre-vocabulary" --save

# Run enrichment
knowledge-extract enrich --strategy vocabulary

# Post-enrichment
python scripts/eval_loop.py --run-name "post-vocabulary" --save

# Compare
python scripts/eval_loop.py --compare "pre-vocabulary" "post-vocabulary"
```

Target: table recall +15%, no increase in false positives.

---

## 11. Implementation Sequence

| Step | Task | Files | Dependencies |
|------|------|-------|-------------|
| **1** | Add `GEMINI_FLASH_LITE` model | `llm/models.py`, `llm/providers/google.py` | None |
| **2** | Create `enrichment/models.py` | New file | None |
| **3** | Create `enrichment/prompts.py` | New file | None |
| **4** | Create `enrichment/vocabulary_enricher.py` | New file | Steps 1-3 |
| **5** | Create `enrichment/__init__.py` | New file | Step 4 |
| **6** | Add `--strategy vocabulary` to CLI | `cli.py` | Step 4 |
| **7** | Unit tests | `tests/unit/test_vocabulary_enricher.py` | Steps 2-4 |
| **8** | Run first enrichment + manual spot check | CLI | Steps 6-7 |
| **9** | Expand traversal Cypher | `context/traversal.py` | Step 8 verified |
| **10** | Update embedding text | `embeddings/gemini_adapter.py` | Step 8 verified |
| **11** | Integration tests | `tests/integration/test_vocabulary_enrichment.py` | Steps 9-10 |
| **12** | Add to daily pipeline | `scripts/daily_intelligence.sh` | Step 8 verified |
| **13** | Run eval comparison | `scripts/eval_loop.py` | Steps 9-10 |
| **14** | Remove `CONCEPT_SYNONYMS` | `context/extraction.py` | Step 13 confirms improvement |

---

## 12. Error Handling & Resilience

### 12.1 LLM Failures

- Individual table failures logged + counted in `EnrichmentResult.errors` but don't halt the batch
- `_enrich_single_table()` catches all exceptions per table
- If LLM returns invalid JSON, `_parse_response()` returns `None` and the table is counted as failed

### 12.2 Rate Limiting

- `batch_size` parameter controls concurrent LLM calls (default 5)
- `asyncio.gather()` within batches, sequential between batches
- Google API rate limits handled by the existing `google-genai` SDK retry logic

### 12.3 Neo4j Write Failures

- Individual write failures bubble up and are caught by `_enrich_single_table()`
- No partial writes — table + columns written sequentially, but each `query()` call is atomic
- Idempotent: re-running overwrites previous aliases (SET, not append)

### 12.4 Cost Controls

- `EnrichmentResult` tracks `total_cost_usd` per run
- CLI displays cost summary after completion
- `--dry-run` shows what would be enriched without making LLM calls
- Incremental processing prevents re-enrichment of unchanged entities

---

## 13. Performance Expectations

| Operation | Expected | Bottleneck |
|-----------|----------|-----------|
| Full enrichment (120 tables) | ~3 minutes | LLM API latency (~1.5s/call) |
| Incremental (5 new tables) | ~15 seconds | LLM API latency |
| No changes | <1 second | Single Neo4j query |
| Traversal with alias search | +2-5ms | `any()` on `search_aliases` array per entity |
| Embedding generation | No change | `search_aliases` adds ~20 tokens per entity |

---

## 14. Open Questions

1. **Gemini Flash Lite 3.1 stability** — Model `gemini-3.1-flash-lite-preview` is confirmed available via Vertex AI (verified 2026-03-12). As a preview model it may change. Fallback: `gemini-2.5-flash-lite` (stable GA).

2. **Full-text index on arrays** — Neo4j full-text indexes don't natively index array properties. If the `any()` Cypher clause becomes a performance bottleneck, migrate to a flattened `search_aliases_text` string property with full-text indexing.

3. **Cross-entity alias collision** — Multiple tables may generate the same alias (e.g., "revenue"). The existing relevance scoring handles this, but monitoring alias uniqueness in production is advisable.
