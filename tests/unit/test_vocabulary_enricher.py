"""Tests for VocabularyEnricher."""

import json
import pytest
from unittest.mock import AsyncMock, MagicMock

from knowledge_extraction.enrichment.models import TableVocabulary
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

    def test_column_without_description(self):
        prompt = build_table_context(
            table_name="t",
            table_description="desc",
            table_tags=[],
            source_system="",
            dataset="",
            columns=[{"name": "col1", "data_type": "INT64"}],
        )
        assert "col1 (INT64)" in prompt
        # No trailing colon when description is absent
        assert "col1 (INT64):" not in prompt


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

    def test_total_aliases_property(self):
        response = json.dumps({
            "table_aliases": ["a1", "a2"],
            "table_questions": [],
            "columns": {"col1": ["c1", "c2", "c3"]},
        })
        vocab = self.enricher._parse_response(
            response, table_id="t1", table_name="t",
            columns=[{"name": "col1"}],
        )
        assert vocab.total_aliases == 5  # 2 table + 3 column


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

    def test_rejects_non_string(self):
        result = self.enricher._validate_aliases([123, None, "valid"], "t")
        assert result == ["valid"]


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
            # _write_to_graph (table SET)
            [],
            # _write_to_graph (column SET)
            [],
        ]

        llm_response = json.dumps({
            "table_aliases": ["support tickets", "help desk"],
            "table_questions": ["How many tickets?"],
            "columns": {"ticket_id": ["case id"]},
        })

        enricher = VocabularyEnricher(storage=storage, llm_client=MagicMock())
        enricher._llm_call_json = AsyncMock(return_value=llm_response)

        result = await enricher.enrich_all()
        assert result.tables_enriched == 1
        assert result.total_aliases_generated == 3  # 2 table + 1 column
        assert result.total_questions_generated == 1
        assert result.llm_calls == 1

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
        assert "table1" in result.errors[0]

    @pytest.mark.asyncio
    async def test_batch_processing(self):
        """Verify tables are processed in batches."""
        storage = MagicMock()
        tables = [
            {"id": f"t{i}", "node_id": f"t{i}", "name": f"table{i}",
             "description": "", "tags": [], "source_system": "", "dataset": ""}
            for i in range(7)
        ]
        storage.query.side_effect = [tables] + [[] for _ in range(14)]  # tables + columns + writes

        llm_response = json.dumps({
            "table_aliases": ["alias"],
            "table_questions": [],
            "columns": {},
        })

        enricher = VocabularyEnricher(
            storage=storage, llm_client=MagicMock(), batch_size=3,
        )
        enricher._llm_call_json = AsyncMock(return_value=llm_response)

        result = await enricher.enrich_all()
        assert result.tables_enriched == 7
