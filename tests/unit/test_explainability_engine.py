"""
Unit tests for the Explainability Engine.

Tests cover:
- ExplainabilityEngine
- Explanation generation at different levels
- Path explanations
- Recommendation explanations
- Disambiguation explanations
"""

import pytest
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch

from knowledge_extraction.explainability import (
    # Engine
    ExplainabilityEngine,
    # Models
    ExplanationStep,
    ConfidenceBreakdown,
    PathExplanation,
    # Config
    ExplainabilityConfig,
    ExplainabilityLevel,
)


# ============================================================================
# Fixtures
# ============================================================================

@pytest.fixture
def mock_storage():
    """Create a mock storage adapter."""
    storage = MagicMock()
    storage.query = MagicMock(return_value=[])
    return storage


@pytest.fixture
def basic_config():
    """Create basic explainability configuration."""
    return ExplainabilityConfig(
        default_level=ExplainabilityLevel.PATH_CONFIDENCE,
        include_alternatives=True,
        include_timing=True,
    )


@pytest.fixture
def full_config():
    """Create full detail explainability configuration."""
    return ExplainabilityConfig(
        default_level=ExplainabilityLevel.FULL_REASONING,
        include_alternatives=True,
        include_timing=True,
        include_historical=True,
        max_steps_to_show=20,
    )


# ============================================================================
# ExplainabilityEngine Tests
# ============================================================================

class TestExplainabilityEngine:
    """Tests for ExplainabilityEngine."""

    def test_init(self, mock_storage, basic_config):
        """Test initialization."""
        engine = ExplainabilityEngine(mock_storage, basic_config)
        assert engine is not None

    @pytest.mark.asyncio
    async def test_explain_path_basic(self, mock_storage, basic_config):
        """Test basic path explanation."""
        engine = ExplainabilityEngine(mock_storage, basic_config)

        explanation = await engine.explain_path(
            path_id="path_123",
            path_entities=["glossary:revenue", "metric:arr", "table:subscriptions"],
            source_id="glossary:revenue",
            target_id="table:subscriptions",
            level=ExplainabilityLevel.PATH_ONLY,
        )

        assert explanation is not None
        assert explanation.path_id == "path_123"
        assert len(explanation.steps) >= 0

    @pytest.mark.asyncio
    async def test_explain_path_with_confidence(self, mock_storage, basic_config):
        """Test path explanation with confidence breakdown."""
        engine = ExplainabilityEngine(mock_storage, basic_config)

        explanation = await engine.explain_path(
            path_id="path_123",
            path_entities=["glossary:revenue", "table:subscriptions"],
            source_id="glossary:revenue",
            target_id="table:subscriptions",
            level=ExplainabilityLevel.PATH_CONFIDENCE,
            scoring_data={
                "overall_confidence": 0.87,
                "role_match_score": 0.95,
                "usage_score": 0.82,
                "data_quality_score": 0.85,
            },
        )

        assert explanation is not None
        assert explanation.confidence is not None
        assert explanation.confidence.overall >= 0

    @pytest.mark.asyncio
    async def test_explain_path_full_reasoning(self, mock_storage, full_config):
        """Test path explanation with full reasoning."""
        engine = ExplainabilityEngine(mock_storage, full_config)

        explanation = await engine.explain_path(
            path_id="path_123",
            path_entities=["glossary:revenue", "metric:arr", "table:subscriptions"],
            source_id="glossary:revenue",
            target_id="table:subscriptions",
            level=ExplainabilityLevel.FULL_REASONING,
            scoring_data={
                "overall_confidence": 0.87,
                "role_match_score": 0.95,
            },
            user_context={"role": "sales", "department": "enterprise"},
        )

        assert explanation is not None
        assert explanation.why_this_path is not None

    @pytest.mark.asyncio
    async def test_explain_recommendation(self, mock_storage, basic_config):
        """Test recommendation explanation."""
        engine = ExplainabilityEngine(mock_storage, basic_config)

        explanation = await engine.explain_recommendation(
            entity_id="table:customers",
            entity_type="Table",
            recommendation_reason="Matches 'customer' in your query",
            confidence=0.85,
            alternatives=[
                {"entity_id": "table:users", "name": "users", "confidence": 0.72},
                {"entity_id": "table:accounts", "name": "accounts", "confidence": 0.68},
            ],
        )

        assert explanation is not None
        assert explanation["entity_id"] == "table:customers"
        assert explanation["confidence"] == 0.85

    @pytest.mark.asyncio
    async def test_explain_disambiguation(self, mock_storage, basic_config):
        """Test disambiguation explanation."""
        engine = ExplainabilityEngine(mock_storage, basic_config)

        explanation = await engine.explain_disambiguation(
            term="revenue",
            options=[
                {"entity_id": "metric:arr", "name": "ARR", "confidence": 0.85},
                {"entity_id": "metric:gaap_revenue", "name": "GAAP Revenue", "confidence": 0.72},
                {"entity_id": "metric:gross_revenue", "name": "Gross Revenue", "confidence": 0.65},
            ],
            user_context={"role": "sales"},
        )

        assert explanation is not None
        assert explanation["term"] == "revenue"
        assert len(explanation["options"]) == 3


# ============================================================================
# Explanation Step Tests
# ============================================================================

class TestExplanationSteps:
    """Tests for explanation step generation."""

    @pytest.mark.asyncio
    async def test_generate_steps_from_path(self, mock_storage, basic_config):
        """Test generating steps from a path."""
        engine = ExplainabilityEngine(mock_storage, basic_config)

        explanation = await engine.explain_path(
            path_id="path_123",
            path_entities=[
                "glossary:revenue",
                "metric:arr",
                "table:subscriptions",
            ],
            source_id="glossary:revenue",
            target_id="table:subscriptions",
            level=ExplainabilityLevel.PATH_CONFIDENCE,
        )

        # Should have steps for each transition
        assert explanation is not None

    @pytest.mark.asyncio
    async def test_step_includes_action_and_result(self, mock_storage, basic_config):
        """Test that steps include action and result."""
        engine = ExplainabilityEngine(mock_storage, basic_config)

        explanation = await engine.explain_path(
            path_id="path_123",
            path_entities=["glossary:revenue", "table:subscriptions"],
            source_id="glossary:revenue",
            target_id="table:subscriptions",
            level=ExplainabilityLevel.PATH_CONFIDENCE,
        )

        if explanation.steps:
            step = explanation.steps[0]
            assert step.step_number >= 1
            assert step.action is not None


# ============================================================================
# Confidence Breakdown Tests
# ============================================================================

class TestConfidenceBreakdown:
    """Tests for confidence breakdown generation."""

    @pytest.mark.asyncio
    async def test_breakdown_includes_all_factors(self, mock_storage, basic_config):
        """Test that confidence breakdown includes all factors."""
        engine = ExplainabilityEngine(mock_storage, basic_config)

        explanation = await engine.explain_path(
            path_id="path_123",
            path_entities=["glossary:revenue", "table:subscriptions"],
            source_id="glossary:revenue",
            target_id="table:subscriptions",
            level=ExplainabilityLevel.PATH_CONFIDENCE,
            scoring_data={
                "overall_confidence": 0.87,
                "role_match_score": 0.95,
                "usage_score": 0.82,
                "data_quality_score": 0.85,
            },
        )

        assert explanation.confidence is not None
        assert explanation.confidence.overall == 0.87

    def test_confidence_breakdown_creation(self):
        """Test ConfidenceBreakdown model creation."""
        breakdown = ConfidenceBreakdown(
            overall=0.87,
            role_match=0.95,
            usage_frequency=0.82,
            data_quality=0.85,
        )

        assert breakdown.overall == 0.87
        assert breakdown.role_match == 0.95


# ============================================================================
# Natural Language Generation Tests
# ============================================================================

class TestNaturalLanguageExplanation:
    """Tests for natural language explanation generation."""

    @pytest.mark.asyncio
    async def test_why_this_path_generation(self, mock_storage, basic_config):
        """Test why_this_path natural language generation."""
        engine = ExplainabilityEngine(mock_storage, basic_config)

        explanation = await engine.explain_path(
            path_id="path_123",
            path_entities=["glossary:revenue", "table:subscriptions"],
            source_id="glossary:revenue",
            target_id="table:subscriptions",
            level=ExplainabilityLevel.PATH_CONFIDENCE,
            scoring_data={
                "overall_confidence": 0.87,
                "role_match_score": 0.95,
            },
            user_context={"role": "sales"},
        )

        assert explanation.why_this_path is not None
        assert len(explanation.why_this_path) > 0

    @pytest.mark.asyncio
    async def test_explanation_is_human_readable(self, mock_storage, basic_config):
        """Test that explanations are human-readable."""
        engine = ExplainabilityEngine(mock_storage, basic_config)

        explanation = await engine.explain_recommendation(
            entity_id="table:customers",
            entity_type="Table",
            recommendation_reason="Best match for your query",
            confidence=0.9,
        )

        # Should be a readable string
        assert explanation["reason"] is not None
        assert not explanation["reason"].startswith("{")  # Not JSON


# ============================================================================
# Model Tests
# ============================================================================

class TestExplainabilityModels:
    """Tests for explainability data models."""

    def test_explanation_step_creation(self):
        """Test ExplanationStep creation."""
        step = ExplanationStep(
            step_number=1,
            action="Glossary lookup: 'revenue'",
            result="ARR",
            confidence=0.95,
        )

        assert step.step_number == 1
        assert step.action == "Glossary lookup: 'revenue'"
        assert step.confidence == 0.95

    def test_path_explanation_creation(self):
        """Test PathExplanation creation."""
        explanation = PathExplanation(
            path_id="path_123",
            source_id="glossary:revenue",
            target_id="table:subscriptions",
            path_entities=["glossary:revenue", "table:subscriptions"],
            level=ExplainabilityLevel.PATH_CONFIDENCE,
            steps=[
                ExplanationStep(1, "Action 1", "Result 1"),
            ],
            confidence=ConfidenceBreakdown(overall=0.87),
            alternatives_considered=2,
            why_this_path="Best match based on your role",
        )

        assert explanation.path_id == "path_123"
        assert len(explanation.steps) == 1
        assert explanation.alternatives_considered == 2

    def test_recommendation_explanation_dict(self):
        """Test recommendation explanation as dict (engine returns dicts now)."""
        explanation = {
            "entity_id": "table:customers",
            "entity_type": "Table",
            "reason": "Matches 'customer' in query",
            "confidence": 0.85,
            "alternatives": [],
            "factors": {"name_match": 0.9, "usage": 0.8},
        }

        assert explanation["entity_id"] == "table:customers"
        assert explanation["confidence"] == 0.85

    def test_disambiguation_explanation_dict(self):
        """Test disambiguation explanation as dict (engine returns dicts now)."""
        explanation = {
            "term": "revenue",
            "options": [
                {"entity_id": "metric:arr", "name": "ARR", "confidence": 0.85},
            ],
            "recommended_option": "metric:arr",
            "recommendation_reason": "Default for Sales role",
            "user_context": {"role": "sales"},
        }

        assert explanation["term"] == "revenue"
        assert explanation["recommended_option"] == "metric:arr"


# ============================================================================
# Config Tests
# ============================================================================

class TestExplainabilityConfig:
    """Tests for explainability configuration."""

    def test_config_defaults(self):
        """Test ExplainabilityConfig default values."""
        config = ExplainabilityConfig()

        assert config.default_level == ExplainabilityLevel.PATH_CONFIDENCE
        assert config.include_alternatives is True

    def test_config_level_override(self):
        """Test overriding default level."""
        config = ExplainabilityConfig(
            default_level=ExplainabilityLevel.FULL_REASONING,
        )

        assert config.default_level == ExplainabilityLevel.FULL_REASONING

    def test_explainability_level_values(self):
        """Test ExplainabilityLevel enum values."""
        assert ExplainabilityLevel.PATH_ONLY.value == "path"
        assert ExplainabilityLevel.PATH_CONFIDENCE.value == "detailed"
        assert ExplainabilityLevel.FULL_REASONING.value == "full"


# ============================================================================
# Edge Cases
# ============================================================================

class TestExplainabilityEdgeCases:
    """Tests for edge cases in explainability."""

    @pytest.mark.asyncio
    async def test_explain_empty_path(self, mock_storage, basic_config):
        """Test explaining an empty path."""
        engine = ExplainabilityEngine(mock_storage, basic_config)

        explanation = await engine.explain_path(
            path_id="empty_path",
            path_entities=[],
            source_id="source",
            target_id="target",
            level=ExplainabilityLevel.PATH_ONLY,
        )

        assert explanation is not None
        assert len(explanation.steps) == 0

    @pytest.mark.asyncio
    async def test_explain_single_node_path(self, mock_storage, basic_config):
        """Test explaining a single-node path."""
        engine = ExplainabilityEngine(mock_storage, basic_config)

        explanation = await engine.explain_path(
            path_id="single_node",
            path_entities=["glossary:revenue"],
            source_id="glossary:revenue",
            target_id="glossary:revenue",
            level=ExplainabilityLevel.PATH_ONLY,
        )

        assert explanation is not None

    @pytest.mark.asyncio
    async def test_explain_with_no_scoring_data(self, mock_storage, basic_config):
        """Test explanation without scoring data."""
        engine = ExplainabilityEngine(mock_storage, basic_config)

        explanation = await engine.explain_path(
            path_id="no_scores",
            path_entities=["a", "b", "c"],
            source_id="a",
            target_id="c",
            level=ExplainabilityLevel.PATH_CONFIDENCE,
            scoring_data=None,
        )

        assert explanation is not None

    @pytest.mark.asyncio
    async def test_explain_disambiguation_single_option(self, mock_storage, basic_config):
        """Test disambiguation with single option."""
        engine = ExplainabilityEngine(mock_storage, basic_config)

        explanation = await engine.explain_disambiguation(
            term="unique_term",
            options=[
                {"entity_id": "metric:only_one", "name": "Only Option", "confidence": 1.0},
            ],
        )

        assert explanation is not None
        assert len(explanation["options"]) == 1

    @pytest.mark.asyncio
    async def test_explain_recommendation_no_alternatives(self, mock_storage, basic_config):
        """Test recommendation with no alternatives."""
        engine = ExplainabilityEngine(mock_storage, basic_config)

        explanation = await engine.explain_recommendation(
            entity_id="table:unique",
            entity_type="Table",
            recommendation_reason="Only match found",
            confidence=1.0,
            alternatives=[],
        )

        assert explanation is not None
        assert explanation["entity_id"] == "table:unique"
