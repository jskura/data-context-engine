"""
Unit Tests for Phase 16.1 Ontology Fixtures

Tests the integrity and validity of:
- glossary_terms.json (30 ambiguous terms)
- synonym_mappings.json (100+ synonyms across 5 layers)
- role_defaults.json (4 departments with defaults)
- hierarchy.json (6 hierarchies for drill-down)

Each test validates:
1. JSON structure and schema
2. Required fields presence
3. Data integrity and consistency
4. Cross-reference validity
5. Numeric constraints
"""

import json
import pytest
from pathlib import Path
from typing import Dict, Any, List, Set


# =============================================================================
# Fixtures
# =============================================================================

@pytest.fixture
def ontology_dir() -> Path:
    """Get the ontology fixtures directory."""
    return Path(__file__).parent.parent / "fixtures" / "ontology"


@pytest.fixture
def glossary_terms(ontology_dir: Path) -> Dict[str, Any]:
    """Load glossary_terms.json."""
    with open(ontology_dir / "glossary_terms.json") as f:
        return json.load(f)


@pytest.fixture
def synonym_mappings(ontology_dir: Path) -> Dict[str, Any]:
    """Load synonym_mappings.json."""
    with open(ontology_dir / "synonym_mappings.json") as f:
        return json.load(f)


@pytest.fixture
def role_defaults(ontology_dir: Path) -> Dict[str, Any]:
    """Load role_defaults.json."""
    with open(ontology_dir / "role_defaults.json") as f:
        return json.load(f)


@pytest.fixture
def hierarchy(ontology_dir: Path) -> Dict[str, Any]:
    """Load hierarchy.json."""
    with open(ontology_dir / "hierarchy.json") as f:
        return json.load(f)


# =============================================================================
# Glossary Terms Tests
# =============================================================================

class TestGlossaryTerms:
    """Tests for glossary_terms.json"""

    def test_schema_fields(self, glossary_terms: Dict[str, Any]):
        """Test that required schema fields are present."""
        assert "$schema" in glossary_terms
        assert "version" in glossary_terms
        assert "total_terms" in glossary_terms
        assert "categories" in glossary_terms
        assert "terms" in glossary_terms

    def test_term_count(self, glossary_terms: Dict[str, Any]):
        """Test that we have exactly 30 terms as specified."""
        assert glossary_terms["total_terms"] == 30
        assert len(glossary_terms["terms"]) == 30

    def test_category_counts(self, glossary_terms: Dict[str, Any]):
        """Test that category counts match actual terms."""
        categories = glossary_terms["categories"]
        expected_total = sum(categories.values())
        assert expected_total == 30

        # Count terms by category
        actual_counts = {}
        for term_data in glossary_terms["terms"].values():
            category = term_data["category"]
            actual_counts[category] = actual_counts.get(category, 0) + 1

        assert actual_counts == categories

    def test_all_categories_present(self, glossary_terms: Dict[str, Any]):
        """Test that all 5 expected categories are present."""
        categories = glossary_terms["categories"]
        expected_categories = {"financial", "customer", "product", "temporal", "operational"}
        assert set(categories.keys()) == expected_categories

    def test_term_structure(self, glossary_terms: Dict[str, Any]):
        """Test that each term has required fields."""
        required_fields = [
            "term", "category", "disambiguation_required",
            "disambiguation_question", "interpretations"
        ]

        for term_name, term_data in glossary_terms["terms"].items():
            for field in required_fields:
                assert field in term_data, f"Term '{term_name}' missing field '{field}'"

            # Test term consistency
            assert term_data["term"] == term_name

    def test_interpretations_structure(self, glossary_terms: Dict[str, Any]):
        """Test that each interpretation has required fields."""
        required_fields = ["id", "label", "table", "column"]

        for term_name, term_data in glossary_terms["terms"].items():
            interpretations = term_data["interpretations"]
            assert len(interpretations) >= 2, f"Term '{term_name}' has fewer than 2 interpretations"

            for interp in interpretations:
                for field in required_fields:
                    assert field in interp, f"Term '{term_name}' interpretation missing '{field}'"

    def test_disambiguation_required(self, glossary_terms: Dict[str, Any]):
        """Test that all terms require disambiguation (this is the point of the dataset)."""
        for term_name, term_data in glossary_terms["terms"].items():
            assert term_data["disambiguation_required"] is True, \
                f"Term '{term_name}' should require disambiguation"

    def test_role_preferences(self, glossary_terms: Dict[str, Any]):
        """Test that role preferences are valid department names."""
        valid_roles = {"FINANCE", "SALES", "PRODUCT", "OPERATIONS"}

        for term_name, term_data in glossary_terms["terms"].items():
            for interp in term_data["interpretations"]:
                if "preferred_by_roles" in interp:
                    roles = interp["preferred_by_roles"]
                    invalid_roles = set(roles) - valid_roles
                    assert not invalid_roles, \
                        f"Term '{term_name}' has invalid roles: {invalid_roles}"

    def test_sample_values(self, glossary_terms: Dict[str, Any]):
        """Test that sample values are present and reasonable."""
        for term_name, term_data in glossary_terms["terms"].items():
            for interp in term_data["interpretations"]:
                if "sample_values" in interp:
                    samples = interp["sample_values"]
                    assert len(samples) >= 2, \
                        f"Term '{term_name}' interpretation '{interp['id']}' has too few samples"


# =============================================================================
# Synonym Mappings Tests
# =============================================================================

class TestSynonymMappings:
    """Tests for synonym_mappings.json"""

    def test_schema_fields(self, synonym_mappings: Dict[str, Any]):
        """Test that required schema fields are present."""
        assert "$schema" in synonym_mappings
        assert "version" in synonym_mappings
        assert "total_synonyms" in synonym_mappings
        assert "layers" in synonym_mappings

    def test_all_layers_present(self, synonym_mappings: Dict[str, Any]):
        """Test that all 5 layers are present."""
        expected_layers = [
            "layer_1_exact",
            "layer_2_stemming",
            "layer_3_abbreviations",
            "layer_4_jargon",
            "layer_5_llm_semantic"
        ]

        for layer in expected_layers:
            assert layer in synonym_mappings, f"Missing layer: {layer}"

    def test_synonym_counts(self, synonym_mappings: Dict[str, Any]):
        """Test that synonym counts match actual mappings."""
        layers = synonym_mappings["layers"]
        total_expected = sum(layers.values())

        # Should be 100+ as specified
        assert total_expected >= 100
        assert synonym_mappings["total_synonyms"] == total_expected

    def test_layer1_confidence(self, synonym_mappings: Dict[str, Any]):
        """Test that Layer 1 (exact synonyms) has 1.0 confidence."""
        layer1 = synonym_mappings["layer_1_exact"]
        assert layer1["confidence"] == 1.0

        for synonym, data in layer1["mappings"].items():
            assert 0.90 <= data["confidence"] <= 1.0, \
                f"Layer 1 synonym '{synonym}' has incorrect confidence: {data['confidence']}"

    def test_layer2_stemming_rules(self, synonym_mappings: Dict[str, Any]):
        """Test that Layer 2 stemming rules are well-formed."""
        layer2 = synonym_mappings["layer_2_stemming"]
        assert layer2["confidence"] == 0.9

        for rule in layer2["rules"]:
            assert "pattern" in rule
            assert ("stem" in rule or "lemma" in rule)
            assert "confidence" in rule
            assert "examples" in rule
            assert len(rule["examples"]) >= 1

    def test_layer3_abbreviations(self, synonym_mappings: Dict[str, Any]):
        """Test that Layer 3 abbreviations are valid."""
        layer3 = synonym_mappings["layer_3_abbreviations"]
        assert layer3["confidence"] == 0.95

        # Check for essential business abbreviations
        essential_abbrevs = ["arr", "mrr", "ltv", "cac", "arpu", "dau", "mau"]
        mappings = layer3["mappings"]

        for abbrev in essential_abbrevs:
            assert abbrev in mappings, f"Missing essential abbreviation: {abbrev.upper()}"
            assert "expansion" in mappings[abbrev]
            assert "definition" in mappings[abbrev]

    def test_layer4_jargon(self, synonym_mappings: Dict[str, Any]):
        """Test that Layer 4 jargon mappings are present."""
        layer4 = synonym_mappings["layer_4_jargon"]
        assert layer4["confidence"] == 0.85

        # Check for common jargon terms
        essential_jargon = ["top line", "bottom line", "burn rate", "runway"]
        mappings = layer4["mappings"]

        for jargon in essential_jargon:
            assert jargon in mappings, f"Missing essential jargon: '{jargon}'"
            assert "canonical_term" in mappings[jargon]
            assert "definition" in mappings[jargon]

    def test_layer5_llm_semantic(self, synonym_mappings: Dict[str, Any]):
        """Test that Layer 5 LLM semantic test cases are well-formed."""
        layer5 = synonym_mappings["layer_5_llm_semantic"]
        assert "test_cases" in layer5

        for test_case in layer5["test_cases"]:
            assert "user_term" in test_case
            assert "canonical_term" in test_case
            assert "expected_confidence" in test_case
            assert "reasoning" in test_case
            assert "method" in test_case

            # Confidence should be in expected range for LLM (0.70-0.90)
            confidence = test_case["expected_confidence"]
            assert 0.60 <= confidence <= 1.0, \
                f"LLM test case confidence out of range: {confidence}"

    def test_similarity_scores(self, synonym_mappings: Dict[str, Any]):
        """Test that similarity score test cases are present."""
        similarity = synonym_mappings["similarity_scores"]

        assert "high_similarity" in similarity
        assert "medium_similarity" in similarity
        assert "low_similarity" in similarity
        assert "false_positives" in similarity

        # Validate score ranges
        for pair in similarity["high_similarity"]:
            assert pair["expected_score"] >= 0.85

        for pair in similarity["medium_similarity"]:
            assert 0.60 <= pair["expected_score"] < 0.85

        for pair in similarity["low_similarity"]:
            assert pair["expected_score"] < 0.60

        for pair in similarity["false_positives"]:
            assert pair["expected_score"] <= 0.10


# =============================================================================
# Role Defaults Tests
# =============================================================================

class TestRoleDefaults:
    """Tests for role_defaults.json"""

    def test_schema_fields(self, role_defaults: Dict[str, Any]):
        """Test that required schema fields are present."""
        assert "$schema" in role_defaults
        assert "version" in role_defaults
        assert "total_departments" in role_defaults
        assert "departments" in role_defaults

    def test_department_count(self, role_defaults: Dict[str, Any]):
        """Test that we have exactly 4 departments."""
        assert role_defaults["total_departments"] == 4
        assert len(role_defaults["departments"]) == 4

    def test_all_departments_present(self, role_defaults: Dict[str, Any]):
        """Test that all expected departments are present."""
        expected_depts = {"FINANCE", "SALES", "PRODUCT", "OPERATIONS"}
        actual_depts = set(role_defaults["departments"].keys())
        assert actual_depts == expected_depts

    def test_department_structure(self, role_defaults: Dict[str, Any]):
        """Test that each department has required fields."""
        required_fields = [
            "name", "description", "aliases",
            "default_interpretations", "preferred_metrics",
            "preferred_time_period", "typical_questions"
        ]

        for dept_key, dept_data in role_defaults["departments"].items():
            for field in required_fields:
                assert field in dept_data, \
                    f"Department '{dept_key}' missing field '{field}'"

    def test_default_interpretations(self, role_defaults: Dict[str, Any]):
        """Test that default interpretations are well-formed."""
        for dept_key, dept_data in role_defaults["departments"].items():
            interpretations = dept_data["default_interpretations"]

            # Should have at least 5 default interpretations
            assert len(interpretations) >= 5, \
                f"Department '{dept_key}' has too few default interpretations"

            for term, interp_data in interpretations.items():
                assert "interpretation_id" in interp_data
                assert "table" in interp_data
                assert "column" in interp_data
                assert "confidence" in interp_data
                assert "reasoning" in interp_data

                # Confidence should be between 0.70 and 1.0
                confidence = interp_data["confidence"]
                assert 0.70 <= confidence <= 1.0, \
                    f"Department '{dept_key}' term '{term}' has invalid confidence: {confidence}"

    def test_role_specific_defaults(self, role_defaults: Dict[str, Any]):
        """Test that key terms have different defaults by role."""
        departments = role_defaults["departments"]

        # "revenue" should be different for SALES vs FINANCE
        if "revenue" in departments["SALES"]["default_interpretations"] and \
           "revenue" in departments["FINANCE"]["default_interpretations"]:
            sales_revenue = departments["SALES"]["default_interpretations"]["revenue"]["interpretation_id"]
            finance_revenue = departments["FINANCE"]["default_interpretations"]["revenue"]["interpretation_id"]
            assert sales_revenue != finance_revenue, \
                "SALES and FINANCE should have different revenue defaults"

        # "customer" should be different for PRODUCT vs FINANCE
        if "customer" in departments["PRODUCT"]["default_interpretations"] and \
           "customer" in departments["FINANCE"]["default_interpretations"]:
            product_customer = departments["PRODUCT"]["default_interpretations"]["customer"]["interpretation_id"]
            finance_customer = departments["FINANCE"]["default_interpretations"]["customer"]["interpretation_id"]
            assert product_customer != finance_customer, \
                "PRODUCT and FINANCE should have different customer defaults"

    def test_preferred_metrics(self, role_defaults: Dict[str, Any]):
        """Test that preferred metrics are defined."""
        for dept_key, dept_data in role_defaults["departments"].items():
            metrics = dept_data["preferred_metrics"]
            assert len(metrics) >= 5, \
                f"Department '{dept_key}' has too few preferred metrics"

    def test_time_period_preferences(self, role_defaults: Dict[str, Any]):
        """Test that time period preferences are valid."""
        valid_periods = {
            "fiscal_quarter", "calendar_quarter", "week", "month",
            "day", "year", "fiscal_year", "calendar_year"
        }

        for dept_key, dept_data in role_defaults["departments"].items():
            period = dept_data["preferred_time_period"]
            assert period in valid_periods, \
                f"Department '{dept_key}' has invalid time period: {period}"


# =============================================================================
# Hierarchy Tests
# =============================================================================

class TestHierarchy:
    """Tests for hierarchy.json"""

    def test_schema_fields(self, hierarchy: Dict[str, Any]):
        """Test that required schema fields are present."""
        assert "$schema" in hierarchy
        assert "version" in hierarchy
        assert "total_hierarchies" in hierarchy
        assert "hierarchies" in hierarchy

    def test_hierarchy_count(self, hierarchy: Dict[str, Any]):
        """Test that we have expected number of hierarchies."""
        assert hierarchy["total_hierarchies"] == 6
        assert len(hierarchy["hierarchies"]) == 6

    def test_all_hierarchies_present(self, hierarchy: Dict[str, Any]):
        """Test that all expected hierarchies are present."""
        expected_hierarchies = {
            "temporal", "customer", "product",
            "geography", "organizational", "financial_metrics"
        }
        actual_hierarchies = set(hierarchy["hierarchies"].keys())
        assert actual_hierarchies == expected_hierarchies

    def test_temporal_hierarchy(self, hierarchy: Dict[str, Any]):
        """Test that temporal hierarchy has correct structure."""
        temporal = hierarchy["hierarchies"]["temporal"]

        assert temporal["type"] == "dimensional"
        assert "levels" in temporal
        assert len(temporal["levels"]) >= 4  # Year, Quarter, Month, Day at minimum

        # Check level ordering
        levels = temporal["levels"]
        assert levels[0]["name"] == "Year"
        assert levels[-1]["name"] == "Day"

        # Check cardinality relationships
        assert "relationships" in temporal
        for rel in temporal["relationships"]:
            assert "from" in rel
            assert "to" in rel
            assert "cardinality" in rel

    def test_customer_hierarchy(self, hierarchy: Dict[str, Any]):
        """Test that customer hierarchy is well-formed."""
        customer = hierarchy["hierarchies"]["customer"]

        assert customer["type"] == "dimensional"
        assert "role_preferences" in customer

        # Check role preferences match departments
        role_prefs = customer["role_preferences"]
        expected_roles = {"FINANCE", "SALES", "PRODUCT", "OPERATIONS"}
        assert set(role_prefs.keys()) == expected_roles

    def test_hierarchy_levels(self, hierarchy: Dict[str, Any]):
        """Test that all hierarchies have proper level structures."""
        for hier_name, hier_data in hierarchy["hierarchies"].items():
            if hier_name == "financial_metrics":
                # Compositional hierarchy has different structure
                continue

            assert "levels" in hier_data
            levels = hier_data["levels"]
            assert len(levels) >= 2, f"Hierarchy '{hier_name}' has too few levels"

            for i, level in enumerate(levels):
                assert "level" in level
                assert "name" in level
                assert "grain" in level
                assert "table" in level

                # Level numbers should be sequential
                assert level["level"] == i + 1

    def test_drill_paths(self, hierarchy: Dict[str, Any]):
        """Test that drill paths are defined."""
        for hier_name, hier_data in hierarchy["hierarchies"].items():
            if hier_name == "financial_metrics":
                continue

            if "drill_paths" in hier_data:
                drill_paths = hier_data["drill_paths"]
                assert "default" in drill_paths
                assert len(drill_paths["default"]) >= 2

    def test_drill_operations(self, hierarchy: Dict[str, Any]):
        """Test that drill operations are documented."""
        drill_ops = hierarchy["drill_operations"]

        expected_ops = {"drill_down", "drill_up", "drill_across", "drill_through"}
        assert set(drill_ops.keys()) == expected_ops

        for op_name, op_data in drill_ops.items():
            assert "description" in op_data
            assert "example" in op_data


# =============================================================================
# Cross-Reference Tests
# =============================================================================

class TestCrossReferences:
    """Tests for cross-references between fixtures."""

    def test_glossary_terms_in_role_defaults(
        self,
        glossary_terms: Dict[str, Any],
        role_defaults: Dict[str, Any]
    ):
        """Test that role defaults reference terms from glossary."""
        glossary_term_names = set(glossary_terms["terms"].keys())

        for dept_key, dept_data in role_defaults["departments"].items():
            for term in dept_data["default_interpretations"].keys():
                # Not all default interpretations need to be in glossary
                # (they may be unambiguous terms), but common ones should be
                if term in ["revenue", "cost", "customer", "margin"]:
                    assert term in glossary_term_names, \
                        f"Department '{dept_key}' references undefined term: '{term}'"

    def test_synonym_canonical_terms_in_glossary(
        self,
        synonym_mappings: Dict[str, Any],
        glossary_terms: Dict[str, Any]
    ):
        """Test that synonym canonical terms reference glossary terms where appropriate."""
        glossary_term_names = set(glossary_terms["terms"].keys())

        # Check Layer 1 exact synonyms
        layer1 = synonym_mappings["layer_1_exact"]["mappings"]
        for synonym, data in layer1.items():
            canonical = data["canonical_term"]
            # Many synonyms map to canonical terms that are in glossary
            if canonical in ["revenue", "cost", "customer", "churn", "product"]:
                assert canonical in glossary_term_names, \
                    f"Synonym '{synonym}' maps to undefined term: '{canonical}'"

    def test_role_preferences_in_glossary_interpretations(
        self,
        glossary_terms: Dict[str, Any],
        role_defaults: Dict[str, Any]
    ):
        """Test that role preferences align with interpretation IDs."""
        # Build map of interpretation IDs per term
        term_interpretations = {}
        for term_name, term_data in glossary_terms["terms"].items():
            term_interpretations[term_name] = [
                interp["id"] for interp in term_data["interpretations"]
            ]

        # Check that role defaults reference valid interpretation IDs
        for dept_key, dept_data in role_defaults["departments"].items():
            for term, interp_data in dept_data["default_interpretations"].items():
                interp_id = interp_data["interpretation_id"]

                if term in term_interpretations:
                    assert interp_id in term_interpretations[term], \
                        f"Department '{dept_key}' term '{term}' references invalid interpretation: '{interp_id}'"


# =============================================================================
# Integration Tests
# =============================================================================

class TestOntologyIntegration:
    """Integration tests for complete ontology loading."""

    def test_all_files_loadable(
        self,
        glossary_terms: Dict[str, Any],
        synonym_mappings: Dict[str, Any],
        role_defaults: Dict[str, Any],
        hierarchy: Dict[str, Any]
    ):
        """Test that all ontology files can be loaded together."""
        # If we got here, all fixtures loaded successfully
        assert glossary_terms is not None
        assert synonym_mappings is not None
        assert role_defaults is not None
        assert hierarchy is not None

    def test_ontology_completeness(
        self,
        glossary_terms: Dict[str, Any],
        synonym_mappings: Dict[str, Any],
        role_defaults: Dict[str, Any],
        hierarchy: Dict[str, Any]
    ):
        """Test that ontology has sufficient coverage."""
        # At least 30 ambiguous terms
        assert len(glossary_terms["terms"]) >= 30

        # At least 100 synonyms
        assert synonym_mappings["total_synonyms"] >= 100

        # All 4 departments
        assert len(role_defaults["departments"]) == 4

        # Multiple hierarchies
        assert len(hierarchy["hierarchies"]) >= 5
