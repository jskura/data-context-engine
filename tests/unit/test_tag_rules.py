"""Tests for tag propagation rules."""

import pytest
from knowledge_extraction.tags.rules import (
    get_propagation_rule,
    PROPAGATION_RULES,
    PropagationRuleResult,
)
from knowledge_extraction.tags.models import TagCategory, TransformationType


class TestPropagationRules:
    """Tests for propagation rule lookup."""

    def test_exact_copy_preserves_pii(self):
        """EXACT_COPY preserves PII unchanged."""
        result = get_propagation_rule(TransformationType.EXACT_COPY, TagCategory.PII)
        assert result.output_category == TagCategory.PII
        assert result.confidence_multiplier == 1.0

    def test_exact_copy_preserves_financial(self):
        """EXACT_COPY preserves FINANCIAL unchanged."""
        result = get_propagation_rule(TransformationType.EXACT_COPY, TagCategory.FINANCIAL)
        assert result.output_category == TagCategory.FINANCIAL
        assert result.confidence_multiplier == 1.0

    def test_exact_copy_preserves_all_categories(self):
        """EXACT_COPY preserves all defined categories."""
        for cat in [TagCategory.PII, TagCategory.FINANCIAL, TagCategory.COMPLIANCE,
                     TagCategory.SENSITIVITY, TagCategory.DOMAIN]:
            result = get_propagation_rule(TransformationType.EXACT_COPY, cat)
            assert result.output_category == cat
            assert result.confidence_multiplier == 1.0
            assert result.rule_name == "EXACT_COPY"

    def test_hash_encrypt_converts_pii_to_anonymized(self):
        """HASH_ENCRYPT converts PII to PII_ANONYMIZED."""
        result = get_propagation_rule(TransformationType.HASH_ENCRYPT, TagCategory.PII)
        assert result.output_category == TagCategory.PII_ANONYMIZED
        assert result.confidence_multiplier == 0.8

    def test_hash_encrypt_financial_passes(self):
        """HASH_ENCRYPT passes FINANCIAL with 0.8 multiplier."""
        result = get_propagation_rule(TransformationType.HASH_ENCRYPT, TagCategory.FINANCIAL)
        assert result.output_category == TagCategory.FINANCIAL
        assert result.confidence_multiplier == 0.8

    def test_aggregate_removes_pii(self):
        """AGGREGATE removes PII (output_category is None)."""
        result = get_propagation_rule(TransformationType.AGGREGATE, TagCategory.PII)
        assert result.output_category is None
        assert result.confidence_multiplier == 0.0

    def test_aggregate_removes_pii_anonymized(self):
        """AGGREGATE removes PII_ANONYMIZED too."""
        result = get_propagation_rule(TransformationType.AGGREGATE, TagCategory.PII_ANONYMIZED)
        assert result.output_category is None

    def test_aggregate_converts_financial_to_summary(self):
        """AGGREGATE converts FINANCIAL to FINANCIAL_SUMMARY."""
        result = get_propagation_rule(TransformationType.AGGREGATE, TagCategory.FINANCIAL)
        assert result.output_category == TagCategory.FINANCIAL_SUMMARY
        assert result.confidence_multiplier == 0.7

    def test_aggregate_converts_sensitivity_to_statistical(self):
        """AGGREGATE converts SENSITIVITY to STATISTICAL."""
        result = get_propagation_rule(TransformationType.AGGREGATE, TagCategory.SENSITIVITY)
        assert result.output_category == TagCategory.STATISTICAL
        assert result.confidence_multiplier == 0.5

    def test_filter_passes_with_slight_reduction(self):
        """FILTER passes tags through with 0.9 multiplier."""
        result = get_propagation_rule(TransformationType.FILTER, TagCategory.PII)
        assert result.output_category == TagCategory.PII
        assert result.confidence_multiplier == 0.9

    def test_join_passes_security_tags(self):
        """JOIN passes security tags with 0.85 multiplier."""
        result = get_propagation_rule(TransformationType.JOIN, TagCategory.PII)
        assert result.output_category == TagCategory.PII
        assert result.confidence_multiplier == 0.85

    def test_join_domain_tag(self):
        """JOIN passes DOMAIN tags with 0.85 multiplier."""
        result = get_propagation_rule(TransformationType.JOIN, TagCategory.DOMAIN)
        assert result.output_category == TagCategory.DOMAIN
        assert result.confidence_multiplier == 0.85

    def test_unknown_transformation_defaults_to_passthrough(self):
        """UNKNOWN transformation defaults to 0.7 passthrough."""
        result = get_propagation_rule(TransformationType.UNKNOWN, TagCategory.PII)
        assert result.output_category == TagCategory.PII
        assert result.confidence_multiplier == 0.7
        assert result.rule_name == "UNKNOWN_PASSTHROUGH"

    def test_missing_rule_defaults_to_passthrough(self):
        """Unmapped (transformation, category) pair defaults to 0.7."""
        # FILTER + DOMAIN is not explicitly mapped
        result = get_propagation_rule(TransformationType.FILTER, TagCategory.DOMAIN)
        assert result.output_category == TagCategory.DOMAIN
        assert result.confidence_multiplier == 0.7

    def test_confidence_multipliers_are_valid(self):
        """All rules have confidence multipliers between 0.0 and 1.0."""
        for key, rule in PROPAGATION_RULES.items():
            assert 0.0 <= rule.confidence_multiplier <= 1.0, (
                f"Invalid multiplier {rule.confidence_multiplier} for {key}"
            )
