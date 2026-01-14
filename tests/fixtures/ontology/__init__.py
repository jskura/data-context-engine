"""
Rich Test Dataset Ontology Package

This package provides a comprehensive ontology for NL2SQL disambiguation testing,
including 30 ambiguous business terms, 100+ synonym mappings, hierarchical structure,
and role-based defaults for 4 departments.

Usage:
    from tests.fixtures.ontology import ALL_TERMS, get_term, get_synonyms_for_term

    # Get a term definition
    revenue_term = get_term("revenue")

    # Get synonyms
    synonyms = get_synonyms_for_term("revenue")

    # Get role defaults
    finance_revenue = get_default_for_role("revenue", Department.FINANCE)
"""

# Core models and enums
from tests.fixtures.ontology.models import (
    # Enums
    AmbiguityLevel,
    ConfidenceThreshold,
    Domain,
    Department,

    # Core dataclasses
    GlossaryTerm,
    TermInterpretation,
    UserPreference,
    PreferenceInvalidationEvent,
    DomainRelationship,
    SynonymMapping,
    RoleDefault,

    # Helper functions
    calculate_preference_confidence,
    should_expire_preference,
)

# Glossary terms
from tests.fixtures.ontology.glossary_terms import (
    # Financial terms
    REVENUE,
    COST,
    MARGIN,
    GROWTH,
    PROFIT,
    BURN,
    BOOKINGS,
    PAYMENT,

    # Customer terms (partial)
    CUSTOMER,
    ACTIVE,
)

from tests.fixtures.ontology.glossary_terms_continued import (
    # Remaining Customer terms
    CHURN,
    RETENTION,
    LIFETIME_VALUE,
    SEGMENT,
    NEW_CUSTOMER,

    # Product terms
    PRODUCT,
    USAGE,
    ADOPTION,
    ENGAGEMENT,
    CONVERSION,

    # Temporal terms
    QUARTER,
    MONTH,
    YEAR,
    LAST,
    CURRENT,

    # Operations terms
    TICKET,
    RESPONSE_TIME,
    SATISFACTION,
    VOLUME,
    TREND,

    # Aggregated dictionary
    ALL_TERMS,

    # Helper functions
    get_term,
    get_ambiguous_terms,
    get_terms_by_domain,
    get_high_ambiguity_terms,
    get_terms_requiring_disambiguation,
)

# Synonym mappings
from tests.fixtures.ontology.synonyms import (
    EXPLICIT_SYNONYMS,
    ABBREVIATIONS,
    BUSINESS_JARGON,
    ALL_SYNONYMS,

    # Helper functions
    get_synonyms_for_term,
    find_term_from_synonym,
    get_all_mappings,
    get_mappings_by_method,
)

# Hierarchy structure
from tests.fixtures.ontology.hierarchy import (
    ONTOLOGY_HIERARCHY,

    # Navigation functions
    get_path_to_term,
    get_siblings,
    get_descendants,
    get_all_paths,

    # Statistics
    get_hierarchy_stats,
)

# Role-based defaults
from tests.fixtures.ontology.role_defaults import (
    FINANCE_DEFAULTS,
    SALES_DEFAULTS,
    PRODUCT_DEFAULTS,
    OPERATIONS_DEFAULTS,

    # Helper functions
    get_default_for_role,
    get_all_defaults_for_term,
    compare_role_defaults,
    get_role_conflicts,
    get_conflicting_terms,
)

# Public API
__all__ = [
    # Enums
    "AmbiguityLevel",
    "ConfidenceThreshold",
    "Domain",
    "Department",

    # Core models
    "GlossaryTerm",
    "TermInterpretation",
    "UserPreference",
    "PreferenceInvalidationEvent",
    "DomainRelationship",
    "SynonymMapping",
    "RoleDefault",

    # Preference helpers
    "calculate_preference_confidence",
    "should_expire_preference",

    # Individual terms
    "REVENUE", "COST", "MARGIN", "GROWTH", "PROFIT", "BURN", "BOOKINGS", "PAYMENT",
    "CUSTOMER", "ACTIVE", "CHURN", "RETENTION", "LIFETIME_VALUE", "SEGMENT", "NEW_CUSTOMER",
    "PRODUCT", "USAGE", "ADOPTION", "ENGAGEMENT", "CONVERSION",
    "QUARTER", "MONTH", "YEAR", "LAST", "CURRENT",
    "TICKET", "RESPONSE_TIME", "SATISFACTION", "VOLUME", "TREND",

    # Aggregated collections
    "ALL_TERMS",

    # Glossary helpers
    "get_term",
    "get_ambiguous_terms",
    "get_terms_by_domain",
    "get_high_ambiguity_terms",
    "get_terms_requiring_disambiguation",

    # Synonym collections
    "EXPLICIT_SYNONYMS",
    "ABBREVIATIONS",
    "BUSINESS_JARGON",
    "ALL_SYNONYMS",

    # Synonym helpers
    "get_synonyms_for_term",
    "find_term_from_synonym",
    "get_all_mappings",
    "get_mappings_by_method",

    # Hierarchy
    "ONTOLOGY_HIERARCHY",
    "get_path_to_term",
    "get_siblings",
    "get_descendants",
    "get_all_paths",
    "get_hierarchy_stats",

    # Role defaults
    "FINANCE_DEFAULTS",
    "SALES_DEFAULTS",
    "PRODUCT_DEFAULTS",
    "OPERATIONS_DEFAULTS",

    # Role default helpers
    "get_default_for_role",
    "get_all_defaults_for_term",
    "compare_role_defaults",
    "get_role_conflicts",
    "get_conflicting_terms",
]

# Package metadata
__version__ = "1.0.0"
__description__ = "Rich Test Dataset Ontology for NL2SQL Disambiguation"
__stats__ = {
    "total_terms": 30,
    "domains": 5,
    "synonym_mappings": 102,
    "role_defaults": 116,
    "hierarchy_levels": 4,
}


def get_ontology_summary() -> dict:
    """
    Get a summary of the entire ontology package.

    Returns:
        Dictionary with ontology statistics and metadata
    """
    return {
        "version": __version__,
        "description": __description__,
        "statistics": {
            **__stats__,
            "ambiguous_terms": len(get_ambiguous_terms()),
            "high_ambiguity_terms": len(get_high_ambiguity_terms()),
            "disambiguation_required": len(get_terms_requiring_disambiguation()),
            "conflicting_terms": len(get_conflicting_terms()),
        },
        "domains": {
            "FINANCE": len(get_terms_by_domain(Domain.FINANCE)),
            "CUSTOMER": len(get_terms_by_domain(Domain.CUSTOMER)),
            "PRODUCT": len(get_terms_by_domain(Domain.PRODUCT)),
            "TEMPORAL": len(get_terms_by_domain(Domain.TEMPORAL)),
            "OPERATIONS": len(get_terms_by_domain(Domain.OPERATIONS)),
        },
        "departments": {
            "FINANCE": len(FINANCE_DEFAULTS),
            "SALES": len(SALES_DEFAULTS),
            "PRODUCT": len(PRODUCT_DEFAULTS),
            "OPERATIONS": len(OPERATIONS_DEFAULTS),
        },
        "synonym_methods": {
            "EXPLICIT": len(EXPLICIT_SYNONYMS),
            "ABBREVIATION": len(ABBREVIATIONS),
            "JARGON": len(BUSINESS_JARGON),
        },
    }


# Convenience function for quick testing
def demo_ontology():
    """
    Print a quick demo of the ontology capabilities.
    """
    print("=" * 80)
    print("RICH TEST DATASET ONTOLOGY - DEMO")
    print("=" * 80)

    # Summary
    summary = get_ontology_summary()
    print(f"\nVersion: {summary['version']}")
    print(f"Total Terms: {summary['statistics']['total_terms']}")
    print(f"Synonym Mappings: {summary['statistics']['synonym_mappings']}")
    print(f"Role Defaults: {summary['statistics']['role_defaults']}")

    # Show a high-ambiguity term
    print("\n" + "-" * 80)
    print("EXAMPLE: High-Ambiguity Term 'REVENUE'")
    print("-" * 80)
    revenue = get_term("revenue")
    print(f"Name: {revenue.name}")
    print(f"Domain: {revenue.domain.value}")
    print(f"Ambiguity Level: {revenue.ambiguity_level.value}")
    print(f"Interpretations: {len(revenue.interpretations)}")
    for i, interp in enumerate(revenue.interpretations, 1):
        print(f"  {i}. {interp.name} ({interp.table})")

    # Show synonyms
    print("\n" + "-" * 80)
    print("SYNONYMS for 'revenue'")
    print("-" * 80)
    synonyms = get_synonyms_for_term("revenue")
    print(f"Explicit: {', '.join(synonyms.get('EXPLICIT', []))}")
    print(f"Abbreviations: {', '.join(synonyms.get('ABBREVIATION', []))}")
    print(f"Jargon: {', '.join(synonyms.get('JARGON', []))}")

    # Show role conflicts
    print("\n" + "-" * 80)
    print("ROLE CONFLICTS for 'revenue'")
    print("-" * 80)
    conflicts = compare_role_defaults("revenue")
    for role, default in conflicts.items():
        print(f"  {role}: {default.default_interpretation} (confidence: {default.confidence})")

    # Show hierarchy path
    print("\n" + "-" * 80)
    print("HIERARCHY PATH to 'ARR'")
    print("-" * 80)
    path = get_path_to_term("term:revenue")  # ARR is under revenue
    print(" → ".join(path))

    print("\n" + "=" * 80)
    print("For more details, see docs/tdd/PHASE_16_RICH_TEST_DATASET_SPEC.md")
    print("=" * 80)


if __name__ == "__main__":
    # Run demo if executed directly
    demo_ontology()
