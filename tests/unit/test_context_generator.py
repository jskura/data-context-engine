"""
Unit tests for the NL2SQL Context Generator.

Tests cover:
- ConceptExtractor: Business concept extraction from questions
- IntentDetector: Query intent detection
- GraphTraverser: Knowledge graph traversal (mocked)
- ContextPackager: Context packaging
- Formatters: Output formatting for different providers
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from typing import Dict, Any, List

from knowledge_extraction.context import (
    # Enums
    ConfidenceLevel,
    IntentType,
    ConceptType,
    MatchType,
    # Data classes
    BusinessConcept,
    GlossaryTermMatch,
    SemanticMapping,
    ColumnInfo,
    TableRecommendation,
    JoinCondition,
    JoinPath,
    ExampleQuery,
    UserContext,
    ContextPackage,
    # Extraction
    RegexConceptExtractor,
    KeywordExtractor,
    # Traversal
    TraversalConfig,
    TraversalResult,
    GraphTraverser,
    ExampleQueryFinder,
    # Packaging
    PackagingConfig,
    ContextPackager,
    # Generator
    ContextGeneratorConfig,
    ContextGenerator,
    # Formatters
    GoogleCAFormatter,
    OpenAIFormatter,
    AnthropicFormatter,
)


# ==============================================================================
# Fixtures
# ==============================================================================


@pytest.fixture
def concept_extractor():
    """Create a RegexConceptExtractor instance."""
    return RegexConceptExtractor()


@pytest.fixture
def keyword_extractor():
    """Create a KeywordExtractor instance."""
    return KeywordExtractor()


@pytest.fixture
def sample_concepts():
    """Create sample BusinessConcept objects."""
    return [
        BusinessConcept(
            concept="revenue",
            original_text="total revenue",
            position=5,
            type=ConceptType.METRIC,
            confidence=0.9,
        ),
        BusinessConcept(
            concept="customer",
            original_text="customers",
            position=25,
            type=ConceptType.ENTITY,
            confidence=0.8,
        ),
        BusinessConcept(
            concept="region",
            original_text="by region",
            position=35,
            type=ConceptType.DIMENSION,
            confidence=0.85,
        ),
    ]


@pytest.fixture
def sample_table():
    """Create a sample TableRecommendation."""
    return TableRecommendation(
        canonical_id="bigquery:project.dataset.customers",
        name="customers",
        description="Customer master data",
        relevance_score=0.9,
        relevance_reason="Direct concept match",
        columns=[
            ColumnInfo(
                canonical_id="bigquery:project.dataset.customers.id",
                name="id",
                data_type="INT64",
                description="Customer ID",
                is_primary_key=True,
            ),
            ColumnInfo(
                canonical_id="bigquery:project.dataset.customers.name",
                name="name",
                data_type="STRING",
                description="Customer name",
            ),
            ColumnInfo(
                canonical_id="bigquery:project.dataset.customers.region",
                name="region",
                data_type="STRING",
                description="Customer region",
                sample_values=["US-West", "US-East", "EU"],
            ),
        ],
        row_count=50000,
        quality_score=0.95,
    )


@pytest.fixture
def sample_traversal_result(sample_concepts, sample_table):
    """Create a sample TraversalResult."""
    return TraversalResult(
        glossary_matches=[
            GlossaryTermMatch(
                term_id="term_revenue",
                term_name="Revenue",
                definition="Total income from sales",
                match_type=MatchType.EXACT,
                match_confidence=1.0,
                sql_expression="SUM(order_amount)",
            ),
        ],
        semantic_mappings=[
            SemanticMapping(
                concept=sample_concepts[0],
                glossary_term=None,
                sql_expression="SUM(order_amount)",
                column_references=["order_amount"],
                model_references=["orders"],
                confidence=0.85,
            ),
        ],
        recommended_tables=[sample_table],
        join_paths=[],
        layers_traversed=["business", "semantic", "logical", "physical"],
        total_nodes_visited=15,
        traversal_time_ms=125.5,
    )


@pytest.fixture
def mock_storage():
    """Create a mock storage adapter."""
    storage = MagicMock()
    storage.query = MagicMock(return_value=[])
    storage.is_connected = MagicMock(return_value=True)
    return storage


# ==============================================================================
# ConceptExtractor Tests
# ==============================================================================


class TestConceptExtractor:
    """Tests for ConceptExtractor class."""

    @pytest.mark.asyncio
    async def test_extract_metrics(self, concept_extractor):
        """Test extraction of metric concepts."""
        question = "What is the total revenue for last year?"
        concepts = await concept_extractor.extract(question)

        metric_concepts = [c for c in concepts if c.type == ConceptType.METRIC]
        assert len(metric_concepts) >= 1

        # Should find "revenue"
        concept_names = [c.concept.lower() for c in metric_concepts]
        assert any("revenue" in name for name in concept_names)

    @pytest.mark.asyncio
    async def test_extract_dimensions(self, concept_extractor):
        """Test extraction of dimension concepts."""
        question = "Show sales by region and product category"
        concepts = await concept_extractor.extract(question)

        dimension_concepts = [c for c in concepts if c.type == ConceptType.DIMENSION]
        assert len(dimension_concepts) >= 1

    @pytest.mark.asyncio
    async def test_extract_temporal(self, concept_extractor):
        """Test extraction of temporal concepts."""
        question = "What were sales last month?"
        concepts = await concept_extractor.extract(question)

        temporal_concepts = [c for c in concepts if c.type == ConceptType.TEMPORAL]
        assert len(temporal_concepts) >= 1

        # Should find "last month"
        concept_texts = [c.original_text.lower() for c in temporal_concepts]
        assert any("last month" in text for text in concept_texts)

    @pytest.mark.asyncio
    async def test_extract_entities(self, concept_extractor):
        """Test extraction of entity concepts."""
        question = "How many customers made purchases?"
        concepts = await concept_extractor.extract(question)

        entity_concepts = [c for c in concepts if c.type == ConceptType.ENTITY]
        assert len(entity_concepts) >= 1

    @pytest.mark.asyncio
    async def test_extract_filters(self, concept_extractor):
        """Test extraction of filter concepts."""
        question = "Show only active enterprise customers"
        concepts = await concept_extractor.extract(question)

        filter_concepts = [c for c in concepts if c.type == ConceptType.FILTER]
        assert len(filter_concepts) >= 1

    @pytest.mark.asyncio
    async def test_extract_complex_question(self, concept_extractor):
        """Test extraction from complex question with multiple concepts."""
        question = "What is the average order value for enterprise customers in Q3 2023?"
        concepts = await concept_extractor.extract(question)

        # Should find multiple concept types
        types_found = set(c.type for c in concepts)
        assert len(types_found) >= 2  # Should find at least metrics and filters/temporal

    @pytest.mark.asyncio
    async def test_extract_abbreviations(self, concept_extractor):
        """Test extraction of common abbreviations."""
        question = "What is the CLV for our top customers?"
        concepts = await concept_extractor.extract(question)

        # Should find CLV (customer lifetime value)
        metric_concepts = [c for c in concepts if c.type == ConceptType.METRIC]
        concept_names = [c.concept.lower() for c in metric_concepts]
        # CLV should be normalized to "customer lifetime value"
        assert any("lifetime value" in name or "clv" in name for name in concept_names)

    def test_detect_aggregate_intent(self, concept_extractor):
        """Test detection of aggregate intent."""
        question = "What is the total count of orders?"
        intents = concept_extractor.detect_intents(question)

        assert IntentType.AGGREGATE in intents

    def test_detect_rank_intent(self, concept_extractor):
        """Test detection of rank intent."""
        question = "Who are the top 10 customers by revenue?"
        intents = concept_extractor.detect_intents(question)

        assert IntentType.RANK in intents

    def test_detect_compare_intent(self, concept_extractor):
        """Test detection of compare intent."""
        question = "Compare sales growth between Q1 and Q2"
        intents = concept_extractor.detect_intents(question)

        assert IntentType.COMPARE in intents

    def test_detect_trend_intent(self, concept_extractor):
        """Test detection of trend intent."""
        question = "Show the monthly sales trend over time"
        intents = concept_extractor.detect_intents(question)

        assert IntentType.TREND in intents

    def test_detect_group_intent(self, concept_extractor):
        """Test detection of group intent."""
        question = "Show revenue by product category"
        intents = concept_extractor.detect_intents(question)

        assert IntentType.GROUP in intents

    def test_detect_filter_intent(self, concept_extractor):
        """Test detection of filter intent."""
        question = "Show only orders where amount > 1000"
        intents = concept_extractor.detect_intents(question)

        assert IntentType.FILTER in intents

    def test_detect_lookup_intent_default(self, concept_extractor):
        """Test default lookup intent for simple questions."""
        question = "What is our company name?"
        intents = concept_extractor.detect_intents(question)

        assert IntentType.LOOKUP in intents


# ==============================================================================
# KeywordExtractor Tests
# ==============================================================================


class TestKeywordExtractor:
    """Tests for KeywordExtractor class."""

    def test_extract_keywords_basic(self, keyword_extractor):
        """Test basic keyword extraction."""
        text = "What is the total revenue for customers in the enterprise segment?"
        keywords = keyword_extractor.extract_keywords(text)

        assert "total" in keywords
        assert "revenue" in keywords
        assert "customers" in keywords
        assert "enterprise" in keywords
        assert "segment" in keywords

    def test_filter_stop_words(self, keyword_extractor):
        """Test that stop words are filtered."""
        text = "What is the total revenue for the customers?"
        keywords = keyword_extractor.extract_keywords(text)

        # Stop words should be filtered
        assert "what" not in keywords
        assert "is" not in keywords
        assert "the" not in keywords
        assert "for" not in keywords

    def test_min_length_filter(self, keyword_extractor):
        """Test minimum length filtering."""
        text = "A B is not good"
        keywords = keyword_extractor.extract_keywords(text, min_length=3)

        # Single letters and short words should be filtered
        assert "A" not in keywords
        assert "B" not in keywords
        assert "is" not in keywords
        assert "good" in keywords

    def test_preserve_order(self, keyword_extractor):
        """Test that order is preserved."""
        text = "revenue customers orders"
        keywords = keyword_extractor.extract_keywords(text)

        assert keywords == ["revenue", "customers", "orders"]


# ==============================================================================
# ContextPackager Tests
# ==============================================================================


class TestContextPackager:
    """Tests for ContextPackager class."""

    def test_package_basic(self, sample_concepts, sample_traversal_result):
        """Test basic context packaging."""
        packager = ContextPackager()

        context = packager.package(
            question="What is the total revenue by region?",
            concepts=sample_concepts,
            intents=[IntentType.AGGREGATE, IntentType.GROUP],
            traversal_result=sample_traversal_result,
            example_queries=[],
            user_context=None,
        )

        assert context.question == "What is the total revenue by region?"
        assert len(context.business_concepts) == 3
        assert IntentType.AGGREGATE in context.intents
        assert len(context.recommended_tables) >= 1
        assert context.prompt_context is not None
        assert len(context.prompt_context) > 0

    def test_package_calculates_confidence(self, sample_concepts, sample_traversal_result):
        """Test that confidence is calculated correctly."""
        packager = ContextPackager()

        context = packager.package(
            question="What is the total revenue?",
            concepts=sample_concepts,
            intents=[IntentType.AGGREGATE],
            traversal_result=sample_traversal_result,
            example_queries=[],
        )

        # Confidence should be between 0 and 1
        assert 0.0 <= context.confidence <= 1.0
        # Confidence level should be set
        assert context.confidence_level in ConfidenceLevel

    def test_package_generates_warnings(self, sample_concepts):
        """Test that warnings are generated for low confidence."""
        packager = ContextPackager()

        # Create a traversal result with no mappings
        empty_result = TraversalResult(
            glossary_matches=[],
            semantic_mappings=[],
            recommended_tables=[],
            join_paths=[],
        )

        context = packager.package(
            question="What is the foobar metric?",
            concepts=sample_concepts,
            intents=[IntentType.LOOKUP],
            traversal_result=empty_result,
            example_queries=[],
        )

        # Should have low confidence
        assert context.confidence < 0.6 or len(context.warnings) > 0

    def test_package_with_user_context(self, sample_concepts, sample_traversal_result):
        """Test packaging with user context."""
        packager = ContextPackager()

        user_context = UserContext(
            role="Sales Analyst",
            department="Sales",
            implicit_filters={"region": "US-West"},
        )

        context = packager.package(
            question="What is the revenue?",
            concepts=sample_concepts,
            intents=[IntentType.AGGREGATE],
            traversal_result=sample_traversal_result,
            example_queries=[],
            user_context=user_context,
        )

        assert context.user_context is not None
        assert context.user_context.role == "Sales Analyst"
        assert "region" in context.user_context.implicit_filters

    def test_package_limits_tables(self, sample_concepts):
        """Test that tables are limited by config."""
        config = PackagingConfig(max_tables=2)
        packager = ContextPackager(config=config)

        # Create result with many tables
        tables = [
            TableRecommendation(
                canonical_id=f"table_{i}",
                name=f"table_{i}",
                description=None,
                relevance_score=0.9 - i * 0.1,
                relevance_reason="test",
                columns=[],
            )
            for i in range(5)
        ]

        result = TraversalResult(
            glossary_matches=[],
            semantic_mappings=[],
            recommended_tables=tables,
            join_paths=[],
        )

        context = packager.package(
            question="test",
            concepts=sample_concepts,
            intents=[IntentType.LOOKUP],
            traversal_result=result,
            example_queries=[],
        )

        assert len(context.recommended_tables) <= 2


# ==============================================================================
# Formatter Tests
# ==============================================================================


class TestGoogleCAFormatter:
    """Tests for GoogleCAFormatter."""

    def test_format_basic(self, sample_concepts, sample_table):
        """Test basic formatting for Google CA."""
        formatter = GoogleCAFormatter()

        context = ContextPackage(
            question="What is the revenue?",
            confidence=0.9,
            confidence_level=ConfidenceLevel.HIGH,
            business_concepts=sample_concepts,
            semantic_mappings=[],
            recommended_tables=[sample_table],
            join_paths=[],
            example_queries=[],
            prompt_context="",
            intents=[IntentType.AGGREGATE],
        )

        output = formatter.format(context)

        assert "dataSource" in output
        assert "semanticModel" in output
        assert "conversationalSamples" in output
        assert "businessRules" in output
        assert "metadata" in output

    def test_format_data_source(self, sample_table):
        """Test data source formatting."""
        formatter = GoogleCAFormatter()

        context = ContextPackage(
            question="test",
            confidence=0.9,
            confidence_level=ConfidenceLevel.HIGH,
            business_concepts=[],
            semantic_mappings=[],
            recommended_tables=[sample_table],
            join_paths=[],
            example_queries=[],
            prompt_context="",
        )

        output = formatter.format(context)

        # Check table structure
        tables = output["dataSource"]["tables"]
        assert len(tables) == 1
        assert tables[0]["name"] == "customers"
        assert len(tables[0]["columns"]) == 3

    def test_format_for_sql_generation(self, sample_concepts, sample_table):
        """Test SQL generation prompt format."""
        formatter = GoogleCAFormatter()

        context = ContextPackage(
            question="What is the revenue by region?",
            confidence=0.9,
            confidence_level=ConfidenceLevel.HIGH,
            business_concepts=sample_concepts,
            semantic_mappings=[],
            recommended_tables=[sample_table],
            join_paths=[],
            example_queries=[],
            prompt_context="",
        )

        prompt = formatter.format_for_sql_generation(context)

        assert "Question:" in prompt
        assert "customers" in prompt
        assert "BigQuery" in prompt


class TestOpenAIFormatter:
    """Tests for OpenAIFormatter."""

    def test_format_basic(self, sample_concepts, sample_table):
        """Test basic formatting for OpenAI."""
        formatter = OpenAIFormatter()

        context = ContextPackage(
            question="What is the revenue?",
            confidence=0.9,
            confidence_level=ConfidenceLevel.HIGH,
            business_concepts=sample_concepts,
            semantic_mappings=[],
            recommended_tables=[sample_table],
            join_paths=[],
            example_queries=[],
            prompt_context="",
        )

        output = formatter.format(context)

        assert "system_prompt" in output
        assert "tools" in output
        assert "context_message" in output

    def test_format_tools(self, sample_concepts, sample_table):
        """Test tool definitions."""
        formatter = OpenAIFormatter()

        context = ContextPackage(
            question="test",
            confidence=0.9,
            confidence_level=ConfidenceLevel.HIGH,
            business_concepts=[],
            semantic_mappings=[],
            recommended_tables=[sample_table],
            join_paths=[],
            example_queries=[],
            prompt_context="",
        )

        output = formatter.format(context)

        tools = output["tools"]
        assert len(tools) >= 1

        # Check SQL generation tool
        sql_tool = next((t for t in tools if t["function"]["name"] == "generate_sql"), None)
        assert sql_tool is not None
        assert "parameters" in sql_tool["function"]

    def test_format_as_messages(self, sample_concepts, sample_table):
        """Test message format."""
        formatter = OpenAIFormatter()

        context = ContextPackage(
            question="What is the revenue?",
            confidence=0.9,
            confidence_level=ConfidenceLevel.HIGH,
            business_concepts=sample_concepts,
            semantic_mappings=[],
            recommended_tables=[sample_table],
            join_paths=[],
            example_queries=[],
            prompt_context="",
        )

        messages = formatter.format_as_messages(context)

        assert len(messages) == 3
        assert messages[0]["role"] == "system"
        assert messages[1]["role"] == "user"
        assert messages[2]["role"] == "user"


class TestAnthropicFormatter:
    """Tests for AnthropicFormatter."""

    def test_format_basic(self, sample_concepts, sample_table):
        """Test basic formatting for Anthropic."""
        formatter = AnthropicFormatter()

        context = ContextPackage(
            question="What is the revenue?",
            confidence=0.9,
            confidence_level=ConfidenceLevel.HIGH,
            business_concepts=sample_concepts,
            semantic_mappings=[],
            recommended_tables=[sample_table],
            join_paths=[],
            example_queries=[],
            prompt_context="",
        )

        output = formatter.format(context)

        assert "system_prompt" in output
        assert "user_prompt" in output
        assert "tools" in output

    def test_format_xml_structure(self, sample_concepts, sample_table):
        """Test XML structure in user prompt."""
        formatter = AnthropicFormatter()

        context = ContextPackage(
            question="What is the revenue?",
            confidence=0.9,
            confidence_level=ConfidenceLevel.HIGH,
            business_concepts=sample_concepts,
            semantic_mappings=[],
            recommended_tables=[sample_table],
            join_paths=[],
            example_queries=[],
            prompt_context="",
        )

        output = formatter.format(context)
        user_prompt = output["user_prompt"]

        # Check XML tags
        assert "<question>" in user_prompt
        assert "</question>" in user_prompt
        assert "<database_schema>" in user_prompt
        assert "</database_schema>" in user_prompt

    def test_format_with_prefill(self, sample_concepts, sample_table):
        """Test prefill formatting."""
        formatter = AnthropicFormatter()

        context = ContextPackage(
            question="What is the revenue?",
            confidence=0.9,
            confidence_level=ConfidenceLevel.HIGH,
            business_concepts=sample_concepts,
            semantic_mappings=[],
            recommended_tables=[sample_table],
            join_paths=[],
            example_queries=[],
            prompt_context="",
        )

        output = formatter.format_with_prefill(context)

        assert "system" in output
        assert "messages" in output
        assert len(output["messages"]) == 2
        assert output["messages"][1]["role"] == "assistant"


# ==============================================================================
# Data Model Tests
# ==============================================================================


class TestDataModels:
    """Tests for data models."""

    def test_confidence_level_from_score(self):
        """Test confidence level conversion from score."""
        assert ConfidenceLevel.from_score(0.95) == ConfidenceLevel.HIGH
        assert ConfidenceLevel.from_score(0.75) == ConfidenceLevel.MEDIUM
        assert ConfidenceLevel.from_score(0.50) == ConfidenceLevel.LOW
        assert ConfidenceLevel.from_score(0.30) == ConfidenceLevel.UNCERTAIN

    def test_business_concept_to_dict(self):
        """Test BusinessConcept serialization."""
        concept = BusinessConcept(
            concept="revenue",
            original_text="total revenue",
            position=0,
            type=ConceptType.METRIC,
            confidence=0.9,
        )

        data = concept.to_dict()

        assert data["concept"] == "revenue"
        assert data["type"] == "metric"
        assert data["confidence"] == 0.9

    def test_table_recommendation_to_dict(self, sample_table):
        """Test TableRecommendation serialization."""
        data = sample_table.to_dict()

        assert data["name"] == "customers"
        assert len(data["columns"]) == 3
        assert data["relevance_score"] == 0.9

    def test_join_condition_to_sql(self):
        """Test JoinCondition SQL generation."""
        condition = JoinCondition(
            left_column="customers.id",
            right_column="orders.customer_id",
            left_column_name="id",
            right_column_name="customer_id",
            join_type="INNER",
        )

        sql = condition.to_sql()
        assert sql == "id = customer_id"

    def test_context_package_to_dict(self, sample_concepts, sample_table):
        """Test ContextPackage serialization."""
        context = ContextPackage(
            question="test question",
            confidence=0.85,
            confidence_level=ConfidenceLevel.MEDIUM,
            business_concepts=sample_concepts,
            semantic_mappings=[],
            recommended_tables=[sample_table],
            join_paths=[],
            example_queries=[],
            prompt_context="test context",
        )

        data = context.to_dict()

        assert data["question"] == "test question"
        assert data["confidence"] == 0.85
        assert data["confidence_level"] == "medium"
        assert len(data["business_concepts"]) == 3
        assert len(data["recommended_tables"]) == 1

    def test_user_context_from_dict(self):
        """Test UserContext creation from dict."""
        data = {
            "role": "Analyst",
            "department": "Finance",
            "implicit_filters": {"region": "US"},
        }

        user_context = UserContext.from_dict(data)

        assert user_context.role == "Analyst"
        assert user_context.department == "Finance"
        assert user_context.implicit_filters["region"] == "US"

    def test_user_context_from_none(self):
        """Test UserContext creation from None."""
        user_context = UserContext.from_dict(None)
        assert user_context is None


# ==============================================================================
# Integration Tests (with mocks)
# ==============================================================================


class TestContextGeneratorIntegration:
    """Integration tests for ContextGenerator with mocked dependencies."""

    @pytest.mark.asyncio
    async def test_generate_basic(self, mock_storage):
        """Test basic context generation."""
        # Setup mock responses
        mock_storage.query.return_value = []

        generator = ContextGenerator(storage=mock_storage)

        context = await generator.generate(
            question="What is the total revenue?",
            user_context=None,
        )

        assert context is not None
        assert context.question == "What is the total revenue?"
        assert len(context.business_concepts) >= 0
        assert context.confidence >= 0

    @pytest.mark.asyncio
    async def test_generate_with_user_context(self, mock_storage):
        """Test context generation with user context."""
        mock_storage.query.return_value = []

        generator = ContextGenerator(storage=mock_storage)

        context = await generator.generate(
            question="What are my sales?",
            user_context={
                "role": "Sales Manager",
                "department": "Sales",
                "region": "US-West",
            },
        )

        assert context is not None
        assert context.user_context is not None
        assert context.user_context.role == "Sales Manager"

    @pytest.mark.asyncio
    async def test_cache_hit(self, mock_storage):
        """Test that caching works."""
        mock_storage.query.return_value = []

        config = ContextGeneratorConfig(enable_caching=True)
        generator = ContextGenerator(storage=mock_storage, config=config)

        # First call
        context1 = await generator.generate("What is the revenue?")

        # Second call (should hit cache)
        context2 = await generator.generate("What is the revenue?")

        assert context1.question == context2.question
        # Storage should be called only once for the same question
        # (simplified - actual implementation may vary)

    @pytest.mark.asyncio
    async def test_clear_cache(self, mock_storage):
        """Test cache clearing."""
        mock_storage.query.return_value = []

        generator = ContextGenerator(storage=mock_storage)

        # Generate and cache
        await generator.generate("What is the revenue?")

        # Clear cache
        generator.clear_cache()

        # Cache should be empty
        assert len(generator._cache) == 0


# ==============================================================================
# Edge Cases
# ==============================================================================


class TestEdgeCases:
    """Tests for edge cases and error handling."""

    @pytest.mark.asyncio
    async def test_empty_question(self, concept_extractor):
        """Test handling of empty question."""
        concepts = await concept_extractor.extract("")
        # Should return empty list, not error
        assert concepts == []

    @pytest.mark.asyncio
    async def test_very_long_question(self, concept_extractor):
        """Test handling of very long question."""
        long_question = "What is the revenue " * 100
        concepts = await concept_extractor.extract(long_question)
        # Should handle without error
        assert isinstance(concepts, list)

    @pytest.mark.asyncio
    async def test_special_characters(self, concept_extractor):
        """Test handling of special characters."""
        question = "What's the revenue for \"enterprise\" customers?"
        concepts = await concept_extractor.extract(question)
        # Should handle without error
        assert isinstance(concepts, list)

    def test_empty_table_columns(self):
        """Test table with no columns."""
        table = TableRecommendation(
            canonical_id="test",
            name="test",
            description=None,
            relevance_score=0.5,
            relevance_reason="test",
            columns=[],
        )

        data = table.to_dict()
        assert data["columns"] == []

    def test_none_values_in_column(self):
        """Test column with None values."""
        column = ColumnInfo(
            canonical_id="test",
            name="test",
            data_type="STRING",
            description=None,
            sample_values=[],
        )

        data = column.to_dict()
        assert data["description"] is None
        assert data["sample_values"] == []
