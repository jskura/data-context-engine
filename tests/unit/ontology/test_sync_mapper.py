"""
Unit tests for sync/mapper.py — DataplexMapper and split_description.
"""

import pytest

from knowledge_extraction.ontology.models import OntologyCategory, OntologyTerm
from knowledge_extraction.ontology.sync.mapper import (
    CATEGORY_ASPECT,
    CATEGORY_ENTRY_TYPE,
    CONTACTS_ASPECT,
    OVERVIEW_ASPECT,
    TERM_ASPECT,
    TERM_ENTRY_TYPE,
    DataplexMapper,
    split_description,
)
from knowledge_extraction.ontology.sync.models import SyncConfig


@pytest.fixture
def config():
    return SyncConfig(
        project_id="my-project",
        location="us-central1",
        glossary_mapping={"saas-gl": "saas-gl"},
    )


@pytest.fixture
def mapper(config):
    return DataplexMapper(config, "saas-gl")


# =========================================================================
# split_description tests
# =========================================================================


class TestSplitDescription:
    """5 cases per TDD spec."""

    def test_short_text_returns_text_only(self):
        """Short text (< 1KB): returns (text, None)."""
        text = "A short description."
        gist, overview = split_description(text)
        assert gist == text
        assert overview is None

    def test_exactly_1kb_returns_text_only(self):
        """Text at exactly 1KB: returns (text, None)."""
        # Build a string that's exactly 1000 bytes
        text = "x" * 1000
        gist, overview = split_description(text)
        assert gist == text
        assert overview is None

    def test_over_1kb_with_sentence_boundary(self):
        """Text > 1KB with sentence boundary: splits at last period."""
        # 900 bytes of first sentence + ". " + more text to exceed 1KB
        first_sentence = "A" * 900
        second_sentence = "B" * 200
        text = f"{first_sentence}. {second_sentence}"
        gist, overview = split_description(text)
        assert gist == f"{first_sentence}."
        assert overview == text

    def test_over_1kb_without_sentence_boundary(self):
        """Text > 1KB without sentence boundary: truncates with ellipsis."""
        text = "x" * 1200  # No periods
        gist, overview = split_description(text)
        assert gist.endswith("\u2026")
        assert len(gist.encode("utf-8")) <= 1004  # 1000 + ellipsis bytes
        assert overview == text

    def test_unicode_multibyte_chars(self):
        """Unicode text: respects byte limit, not char limit."""
        # Each emoji is 4 bytes — 250 emojis = 1000 bytes exactly
        text = "\U0001f600" * 250
        gist, overview = split_description(text)
        assert gist == text
        assert overview is None

        # 251 emojis = 1004 bytes — exceeds
        text_over = "\U0001f600" * 251
        gist, overview = split_description(text_over)
        assert overview == text_over
        assert len(gist.encode("utf-8")) <= 1004

    def test_empty_text(self):
        gist, overview = split_description("")
        assert gist == ""
        assert overview is None


# =========================================================================
# DataplexMapper.term_to_entry tests
# =========================================================================


class TestTermToEntry:
    """Test term_to_entry produces correct Dataplex entry format."""

    def test_basic_term(self, mapper, config):
        term = OntologyTerm(
            id="revenue",
            glossary_id="saas-gl",
            display_name="Revenue",
            description="Total income from operations.",
        )
        entry_group, entry_id, body = mapper.term_to_entry(term)

        # Entry group is the @dataplex entry group path
        assert "entryGroups/@dataplex/entries" in entry_group

        # Entry ID includes glossary path
        assert "glossaries/saas-gl/terms/revenue" in entry_id

        # Body structure
        assert body["entryType"] == TERM_ENTRY_TYPE
        assert TERM_ASPECT in body["aspects"]
        assert body["entrySource"]["displayName"] == "Revenue"
        assert body["entrySource"]["description"] == "Total income from operations."

    def test_term_with_abbreviation(self, mapper):
        term = OntologyTerm(
            id="clv",
            glossary_id="saas-gl",
            display_name="Customer Lifetime Value",
            description="Total revenue expected from a customer.",
            abbreviation="CLV",
        )
        _, _, body = mapper.term_to_entry(term)
        assert body["aspects"][TERM_ASPECT]["data"]["abbreviation"] == "CLV"

    def test_term_with_category(self, mapper, config):
        term = OntologyTerm(
            id="revenue",
            glossary_id="saas-gl",
            display_name="Revenue",
            description="desc",
            category_id="finance-metrics",
        )
        _, _, body = mapper.term_to_entry(term)
        # parentEntry should reference the category, not the glossary
        assert "categories/finance-metrics" in body["parentEntry"]

    def test_term_without_category(self, mapper, config):
        term = OntologyTerm(
            id="revenue",
            glossary_id="saas-gl",
            display_name="Revenue",
            description="desc",
        )
        _, _, body = mapper.term_to_entry(term)
        # parentEntry should reference the glossary itself
        assert "glossaries/saas-gl" in body["parentEntry"]
        assert "/categories/" not in body["parentEntry"]

    def test_term_with_explicit_overview(self, mapper):
        term = OntologyTerm(
            id="revenue",
            glossary_id="saas-gl",
            display_name="Revenue",
            description="Short desc.",
            overview="<h1>Full documentation</h1>",
        )
        _, _, body = mapper.term_to_entry(term)
        assert body["aspects"][OVERVIEW_ASPECT]["data"]["content"] == (
            "<h1>Full documentation</h1>"
        )

    def test_term_with_description_auto_split(self, mapper):
        """Long description auto-splits into gist + overview."""
        long_desc = "First sentence. " + "X" * 1100
        term = OntologyTerm(
            id="revenue",
            glossary_id="saas-gl",
            display_name="Revenue",
            description=long_desc,
        )
        _, _, body = mapper.term_to_entry(term)
        # Description should be the gist (truncated)
        assert len(body["entrySource"]["description"].encode("utf-8")) <= 1004
        # Overview should have the full text
        assert body["aspects"][OVERVIEW_ASPECT]["data"]["content"] == long_desc

    def test_term_with_contacts(self, mapper):
        term = OntologyTerm(
            id="revenue",
            glossary_id="saas-gl",
            display_name="Revenue",
            description="desc",
            contacts=[{"name": "Alice", "email": "alice@co.com", "role": "steward"}],
        )
        _, _, body = mapper.term_to_entry(term)
        assert CONTACTS_ASPECT in body["aspects"]
        identities = body["aspects"][CONTACTS_ASPECT]["data"]["identities"]
        assert len(identities) == 1
        assert identities[0]["name"] == "Alice"
        assert identities[0]["id"] == "alice@co.com"


# =========================================================================
# DataplexMapper.category_to_entry tests
# =========================================================================


class TestCategoryToEntry:
    """Test category_to_entry with hierarchy."""

    def test_top_level_category(self, mapper):
        cat = OntologyCategory(
            id="finance",
            glossary_id="saas-gl",
            display_name="Finance",
            description="Financial terms.",
        )
        entry_group, entry_id, body = mapper.category_to_entry(cat)
        assert body["entryType"] == CATEGORY_ENTRY_TYPE
        assert CATEGORY_ASPECT in body["aspects"]
        assert body["entrySource"]["displayName"] == "Finance"
        # Parent is the glossary
        assert "glossaries/saas-gl" in body["parentEntry"]

    def test_nested_category(self, mapper):
        cat = OntologyCategory(
            id="revenue-metrics",
            glossary_id="saas-gl",
            display_name="Revenue Metrics",
            parent_category_id="finance",
            nesting_level=1,
        )
        _, _, body = mapper.category_to_entry(cat)
        assert "categories/finance" in body["parentEntry"]


# =========================================================================
# DataplexMapper.term_update_fields tests
# =========================================================================


class TestTermUpdateFields:
    """Test term_update_fields generates correct body and mask."""

    def test_basic_update(self, mapper):
        term = OntologyTerm(
            id="revenue",
            glossary_id="saas-gl",
            display_name="Revenue (Updated)",
            description="Updated description.",
        )
        body, mask = mapper.term_update_fields(term)
        assert "entrySource.displayName" in mask
        assert "entrySource.description" in mask
        assert body["entrySource"]["displayName"] == "Revenue (Updated)"

    def test_update_with_overview(self, mapper):
        term = OntologyTerm(
            id="revenue",
            glossary_id="saas-gl",
            display_name="Revenue",
            description="desc",
            overview="Full docs.",
        )
        body, mask = mapper.term_update_fields(term)
        assert f"aspects.{OVERVIEW_ASPECT}" in mask
        assert body["aspects"][OVERVIEW_ASPECT]["data"]["content"] == "Full docs."

    def test_update_with_abbreviation(self, mapper):
        term = OntologyTerm(
            id="clv",
            glossary_id="saas-gl",
            display_name="CLV",
            description="desc",
            abbreviation="CLV",
        )
        body, mask = mapper.term_update_fields(term)
        assert f"aspects.{TERM_ASPECT}" in mask
