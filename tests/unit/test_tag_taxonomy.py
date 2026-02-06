"""Tests for tag taxonomy mapping."""

import pytest
from knowledge_extraction.tags.taxonomy import (
    SDP_INFOTYPE_MAPPING,
    map_infotype_to_categories,
)
from knowledge_extraction.tags.models import TagCategory


class TestMapInfotypeToCategories:
    """Tests for map_infotype_to_categories function."""

    def test_known_infotype_email(self):
        """EMAIL_ADDRESS maps to [PII]."""
        result = map_infotype_to_categories("EMAIL_ADDRESS")
        assert result == [TagCategory.PII]

    def test_dual_category_credit_card(self):
        """CREDIT_CARD_NUMBER maps to both PII and FINANCIAL."""
        result = map_infotype_to_categories("CREDIT_CARD_NUMBER")
        assert TagCategory.PII in result
        assert TagCategory.FINANCIAL in result
        assert len(result) == 2

    def test_pii_compliance_ssn(self):
        """US_SOCIAL_SECURITY_NUMBER maps to PII and COMPLIANCE."""
        result = map_infotype_to_categories("US_SOCIAL_SECURITY_NUMBER")
        assert TagCategory.PII in result
        assert TagCategory.COMPLIANCE in result

    def test_unknown_infotype_defaults_to_sensitivity(self):
        """Unknown infotype defaults to [SENSITIVITY]."""
        result = map_infotype_to_categories("TOTALLY_UNKNOWN_TYPE")
        assert result == [TagCategory.SENSITIVITY]

    def test_case_insensitive_lookup(self):
        """Lookup should be case-insensitive."""
        result = map_infotype_to_categories("email_address")
        assert result == [TagCategory.PII]

        result = map_infotype_to_categories("Email_Address")
        assert result == [TagCategory.PII]

    def test_all_mapped_infotypes_return_non_empty(self):
        """Every mapped infotype returns at least one category."""
        for infotype, categories in SDP_INFOTYPE_MAPPING.items():
            assert len(categories) > 0, f"Empty categories for {infotype}"

    def test_financial_infotypes(self):
        """Financial-only infotypes map correctly."""
        result = map_infotype_to_categories("IBAN_CODE")
        assert result == [TagCategory.FINANCIAL]

    def test_sensitivity_infotypes(self):
        """Sensitivity infotypes map correctly."""
        result = map_infotype_to_categories("LOCATION")
        assert result == [TagCategory.SENSITIVITY]
