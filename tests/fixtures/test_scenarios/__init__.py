"""
Test Scenarios Package

This package contains 60+ test scenarios for validating NL2SQL disambiguation,
synonym resolution, role-based defaults, preference memory, and cross-domain joins.

Usage:
    from tests.fixtures.test_scenarios import (
        DISAMBIGUATION_SCENARIOS,
        SYNONYM_TESTS,
        ROLE_TESTS,
        MEMORY_TESTS,
        CROSS_DOMAIN_TESTS,
        TYPE2_SCD_TESTS
    )

    # Run all disambiguation scenarios
    for scenario in DISAMBIGUATION_SCENARIOS:
        result = run_test(scenario)
        assert result.passed
"""

from tests.fixtures.test_scenarios.models import (
    DisambiguationScenario,
    SynonymTest,
    RoleBasedTest,
    MemoryTest,
    CrossDomainTest,
    Type2SCDTest,
    QueryContext,
    ExpectedBehavior,
)

from tests.fixtures.test_scenarios.disambiguation import DISAMBIGUATION_SCENARIOS
from tests.fixtures.test_scenarios.synonyms import SYNONYM_TESTS
from tests.fixtures.test_scenarios.role_based import ROLE_TESTS
from tests.fixtures.test_scenarios.memory import MEMORY_TESTS
from tests.fixtures.test_scenarios.cross_domain import CROSS_DOMAIN_TESTS
from tests.fixtures.test_scenarios.temporal import TYPE2_SCD_TESTS

__all__ = [
    # Models
    "DisambiguationScenario",
    "SynonymTest",
    "RoleBasedTest",
    "MemoryTest",
    "CrossDomainTest",
    "Type2SCDTest",
    "QueryContext",
    "ExpectedBehavior",

    # Test collections
    "DISAMBIGUATION_SCENARIOS",
    "SYNONYM_TESTS",
    "ROLE_TESTS",
    "MEMORY_TESTS",
    "CROSS_DOMAIN_TESTS",
    "TYPE2_SCD_TESTS",
]

# Package metadata
__version__ = "1.0.0"
__test_count__ = {
    "disambiguation": 20,
    "synonym": 15,
    "role_based": 10,
    "memory": 10,
    "cross_domain": 10,
    "type2_scd": 5,
    "total": 70,
}
