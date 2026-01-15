"""
Tests for Model Chat Question Parser

Tests the question parser for intent detection in Talk to My Data Model (Phase 19).
"""

import pytest

from nl2sql_service.model.parser import QuestionParser, parse_question
from nl2sql_service.model.models import ModelIntent


class TestQuestionParserSchemaDiscovery:
    """Tests for schema discovery intent detection."""

    @pytest.fixture
    def parser(self):
        """Create parser instance."""
        return QuestionParser()

    def test_detect_what_tables_contain(self, parser):
        """Test detecting 'what tables contain' pattern."""
        result = parser.parse("What tables contain customer data?")

        assert result.intent == ModelIntent.SCHEMA_DISCOVERY
        assert result.confidence >= 0.8

    def test_detect_which_tables_have(self, parser):
        """Test detecting 'which tables have' pattern."""
        result = parser.parse("Which tables have order information?")

        assert result.intent == ModelIntent.SCHEMA_DISCOVERY

    def test_detect_find_tables_with(self, parser):
        """Test detecting 'find tables with' pattern."""
        result = parser.parse("Find tables with revenue columns")

        assert result.intent == ModelIntent.SCHEMA_DISCOVERY

    def test_detect_show_me_tables(self, parser):
        """Test detecting 'show me tables' pattern."""
        result = parser.parse("Show me tables with sales data")

        assert result.intent == ModelIntent.SCHEMA_DISCOVERY

    def test_detect_list_all_tables(self, parser):
        """Test detecting 'list all tables' pattern."""
        result = parser.parse("List all tables with customer_id")

        assert result.intent == ModelIntent.SCHEMA_DISCOVERY


class TestQuestionParserLineageQuery:
    """Tests for lineage query intent detection."""

    @pytest.fixture
    def parser(self):
        """Create parser instance."""
        return QuestionParser()

    def test_detect_where_does_come_from(self, parser):
        """Test detecting 'where does X come from' pattern."""
        result = parser.parse("Where does dim_customers come from?")

        assert result.intent == ModelIntent.LINEAGE_QUERY

    def test_detect_how_is_populated(self, parser):
        """Test detecting 'how is X populated' pattern."""
        result = parser.parse("How is fct_orders populated?")

        assert result.intent == ModelIntent.LINEAGE_QUERY

    def test_detect_what_feeds_into(self, parser):
        """Test detecting 'what feeds into' pattern."""
        result = parser.parse("What feeds into the customer dimension?")

        assert result.intent == ModelIntent.LINEAGE_QUERY

    def test_detect_show_lineage_for(self, parser):
        """Test detecting 'show lineage for' pattern."""
        result = parser.parse("Show lineage for stg_transactions")

        assert result.intent == ModelIntent.LINEAGE_QUERY

    def test_detect_upstream_of(self, parser):
        """Test detecting 'upstream of' pattern."""
        result = parser.parse("What's upstream of dim_customers?")

        assert result.intent == ModelIntent.LINEAGE_QUERY

    def test_detect_downstream_of(self, parser):
        """Test detecting 'downstream of' pattern."""
        result = parser.parse("Show downstream of raw_orders")

        assert result.intent == ModelIntent.LINEAGE_QUERY


class TestQuestionParserRelationshipQuery:
    """Tests for relationship query intent detection."""

    @pytest.fixture
    def parser(self):
        """Create parser instance."""
        return QuestionParser()

    def test_detect_what_joins_to(self, parser):
        """Test detecting 'what joins to' pattern."""
        result = parser.parse("What joins to fct_orders?")

        assert result.intent == ModelIntent.RELATIONSHIP_QUERY

    def test_detect_how_to_join(self, parser):
        """Test detecting 'how to join' pattern."""
        result = parser.parse("How do I join customers and orders?")

        assert result.intent == ModelIntent.RELATIONSHIP_QUERY

    def test_detect_relationships_for(self, parser):
        """Test detecting 'relationships for' pattern."""
        result = parser.parse("Show relationships for dim_products")

        assert result.intent == ModelIntent.RELATIONSHIP_QUERY

    def test_detect_what_relates_to(self, parser):
        """Test detecting 'what relates to' pattern."""
        result = parser.parse("What relates to dim_customers?")

        assert result.intent == ModelIntent.RELATIONSHIP_QUERY


class TestQuestionParserComparison:
    """Tests for comparison intent detection."""

    @pytest.fixture
    def parser(self):
        """Create parser instance."""
        return QuestionParser()

    def test_detect_difference_between(self, parser):
        """Test detecting 'difference between' pattern."""
        result = parser.parse("What's the difference between customers_v1 and customers_v2?")

        assert result.intent == ModelIntent.COMPARISON

    def test_detect_compare_tables(self, parser):
        """Test detecting 'compare' pattern."""
        result = parser.parse("Compare fct_sales with fct_revenue")

        assert result.intent == ModelIntent.COMPARISON

    def test_detect_vs_comparison(self, parser):
        """Test detecting 'vs' pattern."""
        result = parser.parse("dim_date vs dim_calendar - which should I use?")

        assert result.intent == ModelIntent.COMPARISON

    def test_detect_how_differs(self, parser):
        """Test detecting 'how differs' pattern."""
        result = parser.parse("How does dim_customers differ from stg_customers?")

        assert result.intent == ModelIntent.COMPARISON


class TestQuestionParserImpactAnalysis:
    """Tests for impact analysis intent detection."""

    @pytest.fixture
    def parser(self):
        """Create parser instance."""
        return QuestionParser()

    def test_detect_what_breaks_if(self, parser):
        """Test detecting 'what breaks if' pattern."""
        result = parser.parse("What would break if I change customer_id?")

        assert result.intent == ModelIntent.IMPACT_ANALYSIS

    def test_detect_impact_of_changing(self, parser):
        """Test detecting 'impact of changing' pattern."""
        result = parser.parse("What's the impact of modifying the orders table?")

        assert result.intent == ModelIntent.IMPACT_ANALYSIS

    def test_detect_what_depends_on(self, parser):
        """Test detecting 'what depends on' pattern."""
        result = parser.parse("What depends on the product_sku column?")

        assert result.intent == ModelIntent.IMPACT_ANALYSIS

    def test_detect_what_uses(self, parser):
        """Test detecting 'what uses' pattern."""
        result = parser.parse("What uses dim_customers?")

        assert result.intent == ModelIntent.IMPACT_ANALYSIS


class TestQuestionParserDefinition:
    """Tests for definition lookup intent detection."""

    @pytest.fixture
    def parser(self):
        """Create parser instance."""
        return QuestionParser()

    def test_detect_what_does_mean(self, parser):
        """Test detecting 'what does X mean' pattern."""
        result = parser.parse("What does customer_lifetime_value mean?")

        assert result.intent == ModelIntent.DEFINITION_LOOKUP

    def test_detect_definition_of(self, parser):
        """Test detecting 'definition of' pattern."""
        result = parser.parse("Definition of revenue")

        assert result.intent == ModelIntent.DEFINITION_LOOKUP

    def test_detect_what_is_the(self, parser):
        """Test detecting 'what is the' pattern."""
        result = parser.parse("What is a dim_customer?")

        assert result.intent == ModelIntent.DEFINITION_LOOKUP


class TestQuestionParserNegation:
    """Tests for negation intent detection."""

    @pytest.fixture
    def parser(self):
        """Create parser instance."""
        return QuestionParser()

    def test_detect_dont_have(self, parser):
        """Test detecting 'don't have' negation."""
        result = parser.parse("What tables don't have customer_id?")

        assert result.intent == ModelIntent.NEGATION
        assert result.is_negation is True

    def test_detect_without(self, parser):
        """Test detecting 'without' negation."""
        result = parser.parse("Tables without descriptions")

        assert result.intent == ModelIntent.NEGATION
        assert result.is_negation is True

    def test_detect_missing(self, parser):
        """Test detecting 'missing' negation."""
        result = parser.parse("Tables missing owner")

        assert result.intent == ModelIntent.NEGATION


class TestQuestionParserEntityExtraction:
    """Tests for entity extraction from questions."""

    @pytest.fixture
    def parser(self):
        """Create parser instance."""
        return QuestionParser()

    def test_extract_dim_prefix_table(self, parser):
        """Test extracting table names with dim_ prefix."""
        result = parser.parse("Show lineage for dim_customers")

        # dim_* tables should be extracted
        entity_names = [e.name for e in result.entities]
        assert "dim_customers" in entity_names

    def test_extract_fct_prefix_table(self, parser):
        """Test extracting table names with fct_ prefix."""
        result = parser.parse("What joins to fct_orders?")

        entity_names = [e.name for e in result.entities]
        assert "fct_orders" in entity_names

    def test_extract_stg_prefix_table(self, parser):
        """Test extracting table names with stg_ prefix."""
        result = parser.parse("Where does stg_customers come from?")

        entity_names = [e.name for e in result.entities]
        assert "stg_customers" in entity_names

    def test_extract_backtick_quoted_entity(self, parser):
        """Test extracting backtick-quoted entities."""
        result = parser.parse("Show me the `customer_orders` table")

        entity_names = [e.name for e in result.entities]
        assert "customer_orders" in entity_names

    def test_extract_double_quoted_entity(self, parser):
        """Test extracting double-quoted entities."""
        result = parser.parse('What is "my_custom_table"?')

        entity_names = [e.name for e in result.entities]
        assert "my_custom_table" in entity_names


class TestQuestionParserConfidence:
    """Tests for confidence scoring."""

    @pytest.fixture
    def parser(self):
        """Create parser instance."""
        return QuestionParser()

    def test_high_confidence_exact_match(self, parser):
        """Test high confidence for exact pattern match."""
        result = parser.parse("What tables contain customer data?")

        assert result.confidence >= 0.8

    def test_confidence_preserved_in_result(self, parser):
        """Test confidence is preserved in result."""
        result = parser.parse("Show lineage for dim_orders")

        assert 0.0 <= result.confidence <= 1.0


class TestParseQuestionFunction:
    """Tests for the parse_question helper function."""

    def test_parse_question_returns_parsed_intent(self):
        """Test parse_question returns ParsedIntent."""
        result = parse_question("What tables contain customer data?")

        assert result.intent == ModelIntent.SCHEMA_DISCOVERY
        assert result.original_question == "What tables contain customer data?"

    def test_parse_question_handles_unknown_intent(self):
        """Test parse_question handles questions it can't classify."""
        result = parse_question("Hello there")

        # Should return UNKNOWN or a low-confidence result
        assert result.intent is not None


class TestQuestionParserEdgeCases:
    """Tests for edge cases."""

    @pytest.fixture
    def parser(self):
        """Create parser instance."""
        return QuestionParser()

    def test_very_long_question(self, parser):
        """Test handling very long question."""
        long_question = "What tables " + "contain customer data " * 50 + "?"
        result = parser.parse(long_question)

        # Should still work without errors
        assert result.intent is not None

    def test_case_insensitive(self, parser):
        """Test case insensitivity."""
        result1 = parser.parse("WHAT TABLES CONTAIN CUSTOMER DATA?")
        result2 = parser.parse("what tables contain customer data?")

        assert result1.intent == result2.intent
        assert result1.intent == ModelIntent.SCHEMA_DISCOVERY

    def test_multiple_intents_picks_strongest(self, parser):
        """Test that when multiple intents match, strongest is picked."""
        # This question could match both lineage and schema discovery
        result = parser.parse("Where does the customer table come from?")

        # Should pick lineage as it's more specific
        assert result.intent == ModelIntent.LINEAGE_QUERY


class TestQuestionParserGraphStats:
    """Tests for graph statistics intent detection."""

    @pytest.fixture
    def parser(self):
        """Create parser instance."""
        return QuestionParser()

    def test_detect_how_many_tables(self, parser):
        """Test detecting 'how many tables' pattern."""
        result = parser.parse("How many tables are in the graph?")

        assert result.intent == ModelIntent.GRAPH_STATS

    def test_detect_statistics(self, parser):
        """Test detecting 'statistics' pattern."""
        result = parser.parse("Show me graph statistics")

        assert result.intent == ModelIntent.GRAPH_STATS

    def test_detect_most_connected(self, parser):
        """Test detecting 'most connected' pattern."""
        result = parser.parse("What are the most connected tables?")

        assert result.intent == ModelIntent.GRAPH_STATS


class TestQuestionParserOwnerLookup:
    """Tests for owner lookup intent detection."""

    @pytest.fixture
    def parser(self):
        """Create parser instance."""
        return QuestionParser()

    def test_detect_who_owns(self, parser):
        """Test detecting 'who owns' pattern."""
        result = parser.parse("Who owns dim_customers?")

        assert result.intent == ModelIntent.OWNER_LOOKUP

    def test_detect_who_is_responsible(self, parser):
        """Test detecting 'who is responsible' pattern."""
        result = parser.parse("Who is responsible for the orders table?")

        assert result.intent == ModelIntent.OWNER_LOOKUP

    def test_detect_ownership_of(self, parser):
        """Test detecting 'ownership of' pattern."""
        result = parser.parse("Show ownership of fct_revenue")

        assert result.intent == ModelIntent.OWNER_LOOKUP
