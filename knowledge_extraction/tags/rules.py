"""
Tag propagation rules.

Each rule defines how a tag category transforms when it crosses
a specific type of lineage edge (e.g., aggregation removes PII,
hashing converts PII to PII_ANONYMIZED).
"""

from dataclasses import dataclass
from typing import Dict, Optional, Tuple
from .models import TagCategory, TransformationType


@dataclass
class PropagationRuleResult:
    """Result of applying a propagation rule."""
    output_category: Optional[TagCategory]  # None means tag is removed
    confidence_multiplier: float
    rule_name: str


# Rule definitions: (transformation_type, input_category) -> result
PROPAGATION_RULES: Dict[
    Tuple[TransformationType, TagCategory],
    PropagationRuleResult
] = {
    # EXACT_COPY: All tags pass through unchanged
    (TransformationType.EXACT_COPY, TagCategory.PII):
        PropagationRuleResult(TagCategory.PII, 1.0, "EXACT_COPY"),
    (TransformationType.EXACT_COPY, TagCategory.FINANCIAL):
        PropagationRuleResult(TagCategory.FINANCIAL, 1.0, "EXACT_COPY"),
    (TransformationType.EXACT_COPY, TagCategory.COMPLIANCE):
        PropagationRuleResult(TagCategory.COMPLIANCE, 1.0, "EXACT_COPY"),
    (TransformationType.EXACT_COPY, TagCategory.SENSITIVITY):
        PropagationRuleResult(TagCategory.SENSITIVITY, 1.0, "EXACT_COPY"),
    (TransformationType.EXACT_COPY, TagCategory.DOMAIN):
        PropagationRuleResult(TagCategory.DOMAIN, 1.0, "EXACT_COPY"),

    # HASH_ENCRYPT: PII becomes PII_ANONYMIZED, others pass through
    (TransformationType.HASH_ENCRYPT, TagCategory.PII):
        PropagationRuleResult(TagCategory.PII_ANONYMIZED, 0.8, "HASH_ENCRYPT"),
    (TransformationType.HASH_ENCRYPT, TagCategory.FINANCIAL):
        PropagationRuleResult(TagCategory.FINANCIAL, 0.8, "HASH_ENCRYPT"),
    (TransformationType.HASH_ENCRYPT, TagCategory.COMPLIANCE):
        PropagationRuleResult(TagCategory.COMPLIANCE, 0.8, "HASH_ENCRYPT"),

    # AGGREGATE: PII removed, financial becomes summary, sensitivity becomes statistical
    (TransformationType.AGGREGATE, TagCategory.PII):
        PropagationRuleResult(None, 0.0, "AGGREGATE"),  # PII removed
    (TransformationType.AGGREGATE, TagCategory.PII_ANONYMIZED):
        PropagationRuleResult(None, 0.0, "AGGREGATE"),  # Anonymized PII also removed
    (TransformationType.AGGREGATE, TagCategory.FINANCIAL):
        PropagationRuleResult(TagCategory.FINANCIAL_SUMMARY, 0.7, "AGGREGATE"),
    (TransformationType.AGGREGATE, TagCategory.SENSITIVITY):
        PropagationRuleResult(TagCategory.STATISTICAL, 0.5, "AGGREGATE"),

    # FILTER: Tags pass through with slight confidence reduction
    (TransformationType.FILTER, TagCategory.PII):
        PropagationRuleResult(TagCategory.PII, 0.9, "FILTER"),
    (TransformationType.FILTER, TagCategory.FINANCIAL):
        PropagationRuleResult(TagCategory.FINANCIAL, 0.9, "FILTER"),
    (TransformationType.FILTER, TagCategory.COMPLIANCE):
        PropagationRuleResult(TagCategory.COMPLIANCE, 0.9, "FILTER"),
    (TransformationType.FILTER, TagCategory.SENSITIVITY):
        PropagationRuleResult(TagCategory.SENSITIVITY, 0.9, "FILTER"),

    # JOIN: Security tags use most-restrictive-wins, domain tags use union
    (TransformationType.JOIN, TagCategory.PII):
        PropagationRuleResult(TagCategory.PII, 0.85, "JOIN"),
    (TransformationType.JOIN, TagCategory.FINANCIAL):
        PropagationRuleResult(TagCategory.FINANCIAL, 0.85, "JOIN"),
    (TransformationType.JOIN, TagCategory.COMPLIANCE):
        PropagationRuleResult(TagCategory.COMPLIANCE, 0.85, "JOIN"),
    (TransformationType.JOIN, TagCategory.DOMAIN):
        PropagationRuleResult(TagCategory.DOMAIN, 0.85, "JOIN"),
}


def get_propagation_rule(
    transformation: TransformationType,
    category: TagCategory,
) -> PropagationRuleResult:
    """
    Look up the propagation rule for a given transformation and category.

    Args:
        transformation: Type of transformation on the lineage edge
        category: Input tag category

    Returns:
        PropagationRuleResult. If no specific rule exists, defaults to
        passing the tag through with confidence multiplier 0.7 for
        UNKNOWN transformations, or the tag is dropped (None output).
    """
    result = PROPAGATION_RULES.get((transformation, category))
    if result:
        return result

    # Default for UNKNOWN transformation: pass through with degraded confidence
    if transformation == TransformationType.UNKNOWN:
        return PropagationRuleResult(category, 0.7, "UNKNOWN_PASSTHROUGH")

    # Default: pass through with moderate confidence
    return PropagationRuleResult(category, 0.7, "DEFAULT_PASSTHROUGH")
