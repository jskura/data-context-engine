"""Tests for ColumnPatternTagger."""

from unittest.mock import MagicMock

import pytest

from knowledge_extraction.storage.neo4j_adapter import Neo4jAdapter
from knowledge_extraction.tags.column_pattern_tagger import ColumnPatternTagger
from knowledge_extraction.tags.models import TagAssignment, TagCategory


def make_mock_storage(query_responses=None):
    """Create a mock Neo4jAdapter with configurable query responses."""
    storage = MagicMock(spec=Neo4jAdapter)
    if query_responses is not None:
        storage.query.side_effect = query_responses
    else:
        storage.query.return_value = []
    return storage


class TestMatchPatterns:
    """Test pattern matching against column names."""

    def setup_method(self):
        self.tagger = ColumnPatternTagger(make_mock_storage())

    def test_pii_email(self):
        matches = self.tagger._match_patterns("email_address")
        categories = [m[0] for m in matches]
        assert TagCategory.PII in categories
        infotypes = [m[1] for m in matches if m[0] == TagCategory.PII]
        assert "EMAIL_ADDRESS" in infotypes

    def test_pii_phone(self):
        matches = self.tagger._match_patterns("phone_number")
        categories = [m[0] for m in matches]
        assert TagCategory.PII in categories

    def test_pii_ssn(self):
        matches = self.tagger._match_patterns("ssn")
        categories = [m[0] for m in matches]
        assert TagCategory.PII in categories

    def test_financial_revenue(self):
        matches = self.tagger._match_patterns("total_revenue")
        categories = [m[0] for m in matches]
        assert TagCategory.FINANCIAL in categories
        infotypes = [m[1] for m in matches if m[0] == TagCategory.FINANCIAL]
        assert "REVENUE" in infotypes

    def test_financial_price(self):
        matches = self.tagger._match_patterns("unit_price")
        categories = [m[0] for m in matches]
        assert TagCategory.FINANCIAL in categories

    def test_compliance_gdpr(self):
        matches = self.tagger._match_patterns("gdpr_consent")
        categories = [m[0] for m in matches]
        assert TagCategory.COMPLIANCE in categories

    def test_sensitivity_password(self):
        matches = self.tagger._match_patterns("password_hash")
        categories = [m[0] for m in matches]
        assert TagCategory.SENSITIVITY in categories

    def test_domain_customer(self):
        matches = self.tagger._match_patterns("customer_id")
        categories = [m[0] for m in matches]
        assert TagCategory.DOMAIN in categories
        # customer_id also matches PII IDENTIFIER
        assert TagCategory.PII in categories

    def test_no_match(self):
        matches = self.tagger._match_patterns("random_column_xyz")
        assert matches == []

    def test_case_insensitive(self):
        matches = self.tagger._match_patterns("EMAIL_ADDRESS")
        categories = [m[0] for m in matches]
        assert TagCategory.PII in categories

    def test_multiple_matches(self):
        """customer_email should match both PII (EMAIL) and DOMAIN (CUSTOMER)."""
        matches = self.tagger._match_patterns("customer_email")
        categories = set(m[0] for m in matches)
        assert TagCategory.PII in categories
        assert TagCategory.DOMAIN in categories

    def test_common_columns_no_false_positive(self):
        """Common non-sensitive columns should not match."""
        for name in ["id", "created_at", "updated_at", "status", "type", "is_active"]:
            matches = self.tagger._match_patterns(name)
            assert matches == [], f"Unexpected match for '{name}': {matches}"

    def test_sensitivity_credit_card(self):
        matches = self.tagger._match_patterns("credit_card_number")
        categories = [m[0] for m in matches]
        assert TagCategory.SENSITIVITY in categories

    def test_financial_saas_metric(self):
        matches = self.tagger._match_patterns("arr")
        categories = [m[0] for m in matches]
        assert TagCategory.FINANCIAL in categories


class TestCreateTagAssignment:
    """Test TagAssignment creation."""

    def setup_method(self):
        self.tagger = ColumnPatternTagger(make_mock_storage())

    def test_creates_valid_assignment(self):
        tag = self.tagger._create_tag_assignment(
            "bigquery:proj.ds.table.email",
            TagCategory.PII,
            "EMAIL_ADDRESS",
            0.95,
        )
        assert isinstance(tag, TagAssignment)
        assert tag.id == "tag:bigquery:proj.ds.table.email:PII:EMAIL_ADDRESS"
        assert tag.entity_id == "bigquery:proj.ds.table.email"
        assert tag.infotype == "EMAIL_ADDRESS"
        assert tag.category == TagCategory.PII
        assert tag.confidence == 0.95
        assert tag.source == "column_pattern_tagger"
        assert tag.is_propagated is False

    def test_tag_id_uniqueness(self):
        tag1 = self.tagger._create_tag_assignment("e1", TagCategory.PII, "EMAIL", 0.9)
        tag2 = self.tagger._create_tag_assignment("e1", TagCategory.DOMAIN, "CUSTOMER", 0.7)
        assert tag1.id != tag2.id


class TestScanAndTag:
    """Test the full scan_and_tag pipeline."""

    def test_integration_with_mock_graph(self):
        columns = [
            {"id": "bigquery:proj.ds.table.email", "name": "email", "description": None},
            {"id": "bigquery:proj.ds.table.amount", "name": "amount", "description": None},
            {"id": "bigquery:proj.ds.table.status", "name": "status", "description": None},
        ]
        storage = make_mock_storage([columns])
        tagger = ColumnPatternTagger(storage)
        tags = tagger.scan_and_tag()

        # email -> PII, amount -> FINANCIAL
        assert len(tags) >= 2

        entity_ids = {t.entity_id for t in tags}
        assert "bigquery:proj.ds.table.email" in entity_ids
        assert "bigquery:proj.ds.table.amount" in entity_ids
        # status should NOT produce tags
        assert "bigquery:proj.ds.table.status" not in entity_ids

    def test_empty_graph(self):
        storage = make_mock_storage([[]])
        tagger = ColumnPatternTagger(storage)
        tags = tagger.scan_and_tag()
        assert tags == []

    def test_skip_already_tagged(self):
        """The Cypher query filters out already-tagged columns."""
        storage = make_mock_storage([[]])
        tagger = ColumnPatternTagger(storage)
        tags = tagger.scan_and_tag()
        assert tags == []

        # Verify the query contains HAS_TAG filter
        call_args = storage.query.call_args
        query = call_args[0][0]
        assert "HAS_TAG" in query

    def test_tags_are_compatible_with_propagation_engine(self):
        """TagAssignment objects should be serializable via to_dict()."""
        columns = [
            {"id": "bigquery:proj.ds.t.salary", "name": "salary", "description": None},
        ]
        storage = make_mock_storage([columns])
        tagger = ColumnPatternTagger(storage)
        tags = tagger.scan_and_tag()

        assert len(tags) > 0
        for tag in tags:
            d = tag.to_dict()
            assert "id" in d
            assert "entity_id" in d
            assert "category" in d
            assert "confidence" in d
            roundtrip = TagAssignment.from_dict(d)
            assert roundtrip.id == tag.id

    def test_missing_name_skipped(self):
        columns = [
            {"id": "e1", "name": "", "description": None},
            {"id": "", "name": "email", "description": None},
        ]
        storage = make_mock_storage([columns])
        tagger = ColumnPatternTagger(storage)
        tags = tagger.scan_and_tag()
        assert tags == []
