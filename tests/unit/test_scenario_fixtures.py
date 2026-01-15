"""
Unit tests for Phase 16.3 test scenario fixtures.

Tests validate JSON structure, completeness, and cross-references for all 6 test scenario fixtures:
1. disambiguation_scenarios.json (20 scenarios)
2. synonym_resolution_tests.json (15 tests)
3. role_based_tests.json (10 tests)
4. preference_memory_tests.json (10 tests)
5. cross_domain_join_tests.json (10 tests)
6. type2_scd_temporal_tests.json (5 tests)

Total: 70 test scenarios
"""

import json
import pytest
from pathlib import Path


# Fixture loading
@pytest.fixture(scope="module")
def fixtures_dir():
    """Get the test_scenarios fixtures directory."""
    return Path(__file__).parent.parent / "fixtures" / "test_scenarios"


@pytest.fixture(scope="module")
def disambiguation_scenarios(fixtures_dir):
    """Load disambiguation scenarios fixture."""
    with open(fixtures_dir / "disambiguation_scenarios.json", "r", encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture(scope="module")
def synonym_resolution_tests(fixtures_dir):
    """Load synonym resolution tests fixture."""
    with open(fixtures_dir / "synonym_resolution_tests.json", "r", encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture(scope="module")
def role_based_tests(fixtures_dir):
    """Load role-based tests fixture."""
    with open(fixtures_dir / "role_based_tests.json", "r", encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture(scope="module")
def preference_memory_tests(fixtures_dir):
    """Load preference memory tests fixture."""
    with open(fixtures_dir / "preference_memory_tests.json", "r", encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture(scope="module")
def cross_domain_join_tests(fixtures_dir):
    """Load cross-domain join tests fixture."""
    with open(fixtures_dir / "cross_domain_join_tests.json", "r", encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture(scope="module")
def type2_scd_temporal_tests(fixtures_dir):
    """Load Type 2 SCD temporal tests fixture."""
    with open(fixtures_dir / "type2_scd_temporal_tests.json", "r", encoding="utf-8") as f:
        return json.load(f)


# Test Class 1: Disambiguation Scenarios
class TestDisambiguationScenarios:
    """Tests for disambiguation_scenarios.json (20 scenarios)."""

    def test_total_scenario_count(self, disambiguation_scenarios):
        """Verify total scenario count is 20."""
        assert disambiguation_scenarios["total_scenarios"] == 20
        assert len(disambiguation_scenarios["scenarios"]) == 20

    def test_category_distribution(self, disambiguation_scenarios):
        """Verify scenario distribution across categories."""
        categories = disambiguation_scenarios["categories"]
        assert categories["single_term"] == 6
        assert categories["multi_term"] == 8
        assert categories["complex_multi_term"] == 6
        assert sum(categories.values()) == 20

    def test_all_scenarios_have_required_fields(self, disambiguation_scenarios):
        """Verify each scenario has required fields."""
        for scenario in disambiguation_scenarios["scenarios"]:
            assert "id" in scenario
            assert "category" in scenario
            assert "query" in scenario
            assert "ambiguous_terms" in scenario
            assert "expected_behavior" in scenario

    def test_confidence_scores_valid(self, disambiguation_scenarios):
        """Verify confidence scores are in valid range [0.0, 1.0]."""
        for scenario in disambiguation_scenarios["scenarios"]:
            for term in scenario["ambiguous_terms"]:
                if "confidence" in term:
                    assert 0.0 <= term["confidence"] <= 1.0

    def test_clarification_options_present(self, disambiguation_scenarios):
        """Verify scenarios requiring clarification have options."""
        for scenario in disambiguation_scenarios["scenarios"]:
            if scenario["expected_behavior"] in ["CLARIFY", "CLARIFY_BOTH"]:
                # Should have clarification_options or clarification_order
                has_options = "clarification_options" in scenario or "clarification_order" in scenario
                assert has_options, f"Scenario {scenario['id']} missing clarification options"

    def test_confidence_model_defined(self, disambiguation_scenarios):
        """Verify confidence model has 4 components."""
        model = disambiguation_scenarios["confidence_model"]
        assert model["threshold"] == 0.60

        components = model["components"]
        assert "ontology_match" in components
        assert "user_history" in components
        assert "contextual_fit" in components
        assert "role_default" in components

        # Verify weights sum to 1.0
        total_weight = sum(c["weight"] for c in components.values())
        assert abs(total_weight - 1.0) < 0.001

    def test_unique_scenario_ids(self, disambiguation_scenarios):
        """Verify all scenario IDs are unique."""
        ids = [s["id"] for s in disambiguation_scenarios["scenarios"]]
        assert len(ids) == len(set(ids)), "Duplicate scenario IDs found"

    def test_disambiguation_strategies_valid(self, disambiguation_scenarios):
        """Verify all disambiguation strategies are documented."""
        expected_strategies = set(disambiguation_scenarios["test_metadata"]["disambiguation_strategies"])

        for scenario in disambiguation_scenarios["scenarios"]:
            if "disambiguation_strategy" in scenario:
                assert scenario["disambiguation_strategy"] in expected_strategies


# Test Class 2: Synonym Resolution Tests
class TestSynonymResolutionTests:
    """Tests for synonym_resolution_tests.json (15 tests)."""

    def test_total_test_count(self, synonym_resolution_tests):
        """Verify total test count is 15."""
        assert synonym_resolution_tests["total_tests"] == 15
        assert len(synonym_resolution_tests["tests"]) == 15

    def test_layer_distribution(self, synonym_resolution_tests):
        """Verify test distribution across 5 layers."""
        layers = synonym_resolution_tests["layers"]
        assert layers["layer_1_exact"] == 2
        assert layers["layer_2_stemming"] == 2
        assert layers["layer_3_abbreviations"] == 3
        assert layers["layer_4_jargon"] == 3
        assert layers["layer_5_llm_semantic"] == 5
        assert sum(layers.values()) == 15

    def test_all_tests_have_required_fields(self, synonym_resolution_tests):
        """Verify each test has required fields."""
        for test in synonym_resolution_tests["tests"]:
            assert "id" in test
            assert "layer" in test
            assert "input_query" in test
            assert "synonym" in test
            assert "resolves_to" in test
            assert "method" in test
            assert "confidence" in test

    def test_confidence_ranges_by_layer(self, synonym_resolution_tests):
        """Verify confidence scores match layer definitions."""
        layer_defs = synonym_resolution_tests["layer_definitions"]

        for test in synonym_resolution_tests["tests"]:
            layer = test["layer"]
            confidence = test["confidence"]

            if layer == "layer_1_exact":
                assert confidence == 1.0
            elif layer == "layer_2_stemming":
                assert 0.95 <= confidence <= 0.98
            elif layer == "layer_3_abbreviations":
                assert 0.95 <= confidence <= 0.98
            elif layer == "layer_4_jargon":
                assert 0.85 <= confidence <= 0.92
            elif layer == "layer_5_llm_semantic":
                assert 0.70 <= confidence <= 0.92

    def test_fallback_strategy_order(self, synonym_resolution_tests):
        """Verify fallback strategy processes layers in order."""
        fallback = synonym_resolution_tests["fallback_strategy"]
        expected_order = ["layer_1_exact", "layer_2_stemming", "layer_3_abbreviations",
                         "layer_4_jargon", "layer_5_llm_semantic"]
        assert fallback["order"] == expected_order

    def test_clarification_logic(self, synonym_resolution_tests):
        """Verify tests that resolve but still need clarification."""
        for test in synonym_resolution_tests["tests"]:
            if test.get("still_ambiguous"):
                assert test["clarification_needed"], f"Test {test['id']} is ambiguous but doesn't require clarification"

    def test_unique_test_ids(self, synonym_resolution_tests):
        """Verify all test IDs are unique."""
        ids = [t["id"] for t in synonym_resolution_tests["tests"]]
        assert len(ids) == len(set(ids)), "Duplicate test IDs found"


# Test Class 3: Role-Based Tests
class TestRoleBasedTests:
    """Tests for role_based_tests.json (10 tests)."""

    def test_total_test_count(self, role_based_tests):
        """Verify total test count is 10."""
        assert role_based_tests["total_tests"] == 10
        assert len(role_based_tests["tests"]) == 10

    def test_department_distribution(self, role_based_tests):
        """Verify test distribution across departments."""
        depts = role_based_tests["departments"]
        assert depts["FINANCE"] == 3
        assert depts["SALES"] == 3
        assert depts["PRODUCT"] == 2
        assert depts["cross_functional"] == 2
        assert sum(depts.values()) == 10

    def test_all_tests_have_required_fields(self, role_based_tests):
        """Verify each test has required fields."""
        for test in role_based_tests["tests"]:
            assert "id" in test
            assert "department" in test
            assert "query" in test

            if test["department"] != "cross_functional":
                assert "user_role" in test
                assert "default_interpretations" in test

    def test_cross_functional_warnings(self, role_based_tests):
        """Verify cross-functional tests have warning messages."""
        for test in role_based_tests["tests"]:
            if test["department"] == "cross_functional":
                assert test["expected_warning"] is True
                assert "warning_message" in test
                assert "options" in test

    def test_role_default_matrix(self, role_based_tests):
        """Verify role default matrix has all departments."""
        matrix = role_based_tests["role_default_matrix"]
        terms = matrix["terms"]

        for term, interpretations in terms.items():
            # Check all departments have interpretations
            assert "FINANCE" in interpretations
            assert "SALES" in interpretations
            assert "PRODUCT" in interpretations
            assert "OPERATIONS" in interpretations

    def test_confidence_scores_present(self, role_based_tests):
        """Verify default interpretations have confidence scores."""
        for test in role_based_tests["tests"]:
            if "default_interpretations" in test:
                for term, interp in test["default_interpretations"].items():
                    assert "confidence" in interp
                    assert 0.0 <= interp["confidence"] <= 1.0

    def test_unique_test_ids(self, role_based_tests):
        """Verify all test IDs are unique."""
        ids = [t["id"] for t in role_based_tests["tests"]]
        assert len(ids) == len(set(ids)), "Duplicate test IDs found"


# Test Class 4: Preference Memory Tests
class TestPreferenceMemoryTests:
    """Tests for preference_memory_tests.json (10 tests)."""

    def test_total_test_count(self, preference_memory_tests):
        """Verify total test count is 10."""
        assert preference_memory_tests["total_tests"] == 10
        assert len(preference_memory_tests["tests"]) == 10

    def test_category_distribution(self, preference_memory_tests):
        """Verify test distribution across categories."""
        cats = preference_memory_tests["test_categories"]
        assert cats["basic_storage"] == 2
        assert cats["expiration_triggers"] == 3
        assert cats["confidence_decay"] == 2
        assert cats["cross_session"] == 2
        assert cats["role_based"] == 1
        assert sum(cats.values()) == 10

    def test_confidence_decay_formula(self, preference_memory_tests):
        """Verify confidence decay formula is defined."""
        formula = preference_memory_tests["confidence_decay_formula"]

        assert formula["expiration_threshold"] == 0.40
        assert formula["components"]["base_confidence"] == 1.0
        assert formula["components"]["time_decay"]["rate"] == 0.02
        assert formula["components"]["correction_penalty"]["rate"] == 0.15
        assert formula["components"]["success_boost"]["rate"] == 0.05
        assert formula["components"]["success_boost"]["max"] == 0.30

    def test_invalidation_triggers_defined(self, preference_memory_tests):
        """Verify all invalidation triggers are documented."""
        triggers = preference_memory_tests["invalidation_triggers"]

        assert "USER_CORRECTION" in triggers
        assert "ROLE_CHANGE" in triggers
        assert "SCHEMA_DRIFT" in triggers
        assert "CONFIDENCE_TOO_LOW" in triggers

    def test_expiration_scenarios(self, preference_memory_tests):
        """Verify expiration trigger tests exist."""
        expiration_tests = [t for t in preference_memory_tests["tests"]
                           if t["category"] == "expiration_triggers"]
        assert len(expiration_tests) == 3

    def test_confidence_calculations(self, preference_memory_tests):
        """Verify confidence decay calculations in test scenarios."""
        for test in preference_memory_tests["tests"]:
            if "confidence_calculation" in test:
                calc = test["confidence_calculation"]
                assert "calculated_confidence" in calc

    def test_unique_test_ids(self, preference_memory_tests):
        """Verify all test IDs are unique."""
        ids = [t["id"] for t in preference_memory_tests["tests"]]
        assert len(ids) == len(set(ids)), "Duplicate test IDs found"


# Test Class 5: Cross-Domain Join Tests
class TestCrossDomainJoinTests:
    """Tests for cross_domain_join_tests.json (10 tests)."""

    def test_total_test_count(self, cross_domain_join_tests):
        """Verify total test count is 10."""
        assert cross_domain_join_tests["total_tests"] == 10
        assert len(cross_domain_join_tests["tests"]) == 10

    def test_category_distribution(self, cross_domain_join_tests):
        """Verify test distribution across categories."""
        cats = cross_domain_join_tests["test_categories"]
        assert cats["simple_joins"] == 3
        assert cats["multi_hop_joins"] == 3
        assert cats["ambiguous_paths"] == 2
        assert cats["three_way_joins"] == 2
        assert sum(cats.values()) == 10

    def test_all_tests_have_domains(self, cross_domain_join_tests):
        """Verify each test specifies domains."""
        for test in cross_domain_join_tests["tests"]:
            assert "domains" in test
            assert len(test["domains"]) >= 2  # Cross-domain requires at least 2

    def test_join_paths_discovered(self, cross_domain_join_tests):
        """Verify each test has join paths with confidence scores."""
        for test in cross_domain_join_tests["tests"]:
            assert "join_paths_discovered" in test
            assert len(test["join_paths_discovered"]) >= 1

            for path in test["join_paths_discovered"]:
                assert "hops" in path
                assert "confidence" in path
                assert 0.0 <= path["confidence"] <= 1.0

    def test_path_discovery_algorithm(self, cross_domain_join_tests):
        """Verify path discovery algorithm is documented."""
        algo = cross_domain_join_tests["path_discovery_algorithm"]

        assert "steps" in algo
        assert len(algo["steps"]) >= 5

        scoring = algo["scoring_factors"]
        assert "hop_count" in scoring
        assert "fk_quality" in scoring
        assert "cardinality" in scoring

        # Verify weights sum to 1.0
        total_weight = sum(factor["weight"] for factor in scoring.values())
        assert abs(total_weight - 1.0) < 0.001

    def test_unique_test_ids(self, cross_domain_join_tests):
        """Verify all test IDs are unique."""
        ids = [t["id"] for t in cross_domain_join_tests["tests"]]
        assert len(ids) == len(set(ids)), "Duplicate test IDs found"

    def test_hop_counts_valid(self, cross_domain_join_tests):
        """Verify hop counts are reasonable (1-5)."""
        for test in cross_domain_join_tests["tests"]:
            for path in test["join_paths_discovered"]:
                assert 1 <= path["hops"] <= 5


# Test Class 6: Type 2 SCD Temporal Tests
class TestType2SCDTemporalTests:
    """Tests for type2_scd_temporal_tests.json (5 tests)."""

    def test_total_test_count(self, type2_scd_temporal_tests):
        """Verify total test count is 5."""
        assert type2_scd_temporal_tests["total_tests"] == 5
        assert len(type2_scd_temporal_tests["tests"]) == 5

    def test_all_use_type2_scd(self, type2_scd_temporal_tests):
        """Verify all tests use Type 2 SCD."""
        for test in type2_scd_temporal_tests["tests"]:
            assert test["uses_type2"] is True
            assert test["entity"] == "dim_customers"

    def test_scd_schema_defined(self, type2_scd_temporal_tests):
        """Verify Type 2 SCD schema is documented."""
        schema = type2_scd_temporal_tests["type2_scd_schema"]

        assert schema["table"] == "dim_customers"

        # Check key columns
        assert "customer_key" in schema["key_columns"]
        assert "customer_id" in schema["key_columns"]

        # Check SCD columns
        scd_cols = schema["scd_columns"]
        assert "valid_from" in scd_cols
        assert "valid_to" in scd_cols
        assert "is_current" in scd_cols

        # Check tracked attributes
        attrs = schema["tracked_attributes"]
        assert "segment" in attrs
        assert "plan_tier" in attrs
        assert attrs["segment"]["can_change"] is True

    def test_temporal_join_patterns(self, type2_scd_temporal_tests):
        """Verify temporal join patterns are documented."""
        patterns = type2_scd_temporal_tests["temporal_join_patterns"]

        assert "basic_point_in_time" in patterns
        assert "current_only" in patterns
        assert "all_versions" in patterns
        assert "version_comparison" in patterns

    def test_common_mistakes_documented(self, type2_scd_temporal_tests):
        """Verify common mistakes are documented."""
        mistakes = type2_scd_temporal_tests["common_mistakes"]

        assert len(mistakes) >= 3

        for mistake in mistakes.values():
            assert "description" in mistake
            assert "wrong_sql" in mistake
            assert "correct_sql" in mistake

    def test_test_scenarios_have_temporal_logic(self, type2_scd_temporal_tests):
        """Verify tests include temporal join logic."""
        for test in type2_scd_temporal_tests["tests"]:
            # Should have either join_condition or expected_sql
            has_temporal = "join_condition" in test or "expected_sql" in test
            assert has_temporal, f"Test {test['id']} missing temporal join logic"

    def test_unique_test_ids(self, type2_scd_temporal_tests):
        """Verify all test IDs are unique."""
        ids = [t["id"] for t in type2_scd_temporal_tests["tests"]]
        assert len(ids) == len(set(ids)), "Duplicate test IDs found"


# Integration Tests
class TestIntegration:
    """Integration tests across all fixtures."""

    def test_total_scenario_count(
        self,
        disambiguation_scenarios,
        synonym_resolution_tests,
        role_based_tests,
        preference_memory_tests,
        cross_domain_join_tests,
        type2_scd_temporal_tests
    ):
        """Verify total test scenario count is 70."""
        total = (
            disambiguation_scenarios["total_scenarios"] +
            synonym_resolution_tests["total_tests"] +
            role_based_tests["total_tests"] +
            preference_memory_tests["total_tests"] +
            cross_domain_join_tests["total_tests"] +
            type2_scd_temporal_tests["total_tests"]
        )
        assert total == 70

    def test_all_fixtures_have_metadata(
        self,
        disambiguation_scenarios,
        synonym_resolution_tests,
        role_based_tests,
        preference_memory_tests,
        cross_domain_join_tests,
        type2_scd_temporal_tests
    ):
        """Verify all fixtures have test_metadata."""
        assert "test_metadata" in disambiguation_scenarios
        assert "test_metadata" in synonym_resolution_tests
        assert "test_metadata" in role_based_tests
        assert "test_metadata" in preference_memory_tests
        assert "test_metadata" in cross_domain_join_tests
        assert "test_metadata" in type2_scd_temporal_tests

    def test_all_fixtures_have_version(
        self,
        disambiguation_scenarios,
        synonym_resolution_tests,
        role_based_tests,
        preference_memory_tests,
        cross_domain_join_tests,
        type2_scd_temporal_tests
    ):
        """Verify all fixtures have version field."""
        fixtures = [
            disambiguation_scenarios,
            synonym_resolution_tests,
            role_based_tests,
            preference_memory_tests,
            cross_domain_join_tests,
            type2_scd_temporal_tests
        ]

        for fixture in fixtures:
            assert "version" in fixture
            assert fixture["version"] == "1.0"
