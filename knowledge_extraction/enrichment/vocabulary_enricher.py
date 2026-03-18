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
        """Query tables that need vocabulary enrichment."""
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
        """Call LLM to generate vocabulary for a table + columns."""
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
        """Make an LLM call with JSON mode enabled."""
        try:
            from google.genai import types as genai_types
        except ImportError:
            genai_types = None

        # Use google-genai JSON mode directly if available
        if genai_types and hasattr(self._llm_client, "_client"):
            model_name = self._llm_client.MODEL_NAMES.get(
                self._model,
                self._llm_client.MODEL_NAMES.get(
                    self._llm_client.get_default_model(), "gemini-2.5-flash"
                ),
            )
            config = genai_types.GenerateContentConfig(
                response_mime_type="application/json",
                max_output_tokens=2048,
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
            max_tokens=2048,
            temperature=0.2,
        )

    def _parse_response(
        self,
        response_text: str,
        table_id: str,
        table_name: str,
        columns: List[Dict[str, Any]],
    ) -> Optional[TableVocabulary]:
        """Parse LLM JSON response into TableVocabulary with validation."""
        try:
            data = json.loads(response_text)
        except json.JSONDecodeError:
            logger.warning(
                f"Invalid JSON from LLM for {table_name}: {response_text[:200]}"
            )
            return None

        table_name_lower = table_name.lower().replace("_", " ")

        # Parse and validate table aliases
        raw_aliases = data.get("table_aliases", [])
        table_aliases = self._validate_aliases(raw_aliases, table_name_lower)
        table_aliases = table_aliases[: self.MAX_TABLE_ALIASES]

        # Parse table questions
        table_questions = [
            q.strip()
            for q in data.get("table_questions", [])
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

    def _validate_aliases(
        self, aliases: list, original_name_lower: str
    ) -> List[str]:
        """Validate and clean a list of aliases."""
        seen: set = set()
        validated: List[str] = []
        for alias in aliases:
            if not isinstance(alias, str):
                continue
            clean = alias.strip().lower()
            if not clean or clean in seen:
                continue
            if clean == original_name_lower:
                continue
            if len(clean.split()) > self.MAX_ALIAS_WORDS:
                continue
            if clean.isnumeric():
                continue
            seen.add(clean)
            validated.append(clean)
        return validated

    async def _write_to_graph(self, vocab: TableVocabulary) -> None:
        """Write vocabulary properties to Neo4j nodes."""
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
