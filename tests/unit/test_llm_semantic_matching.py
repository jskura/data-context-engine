"""
Unit Tests for LLM Semantic Matching (Phase 16.6.3)

Tests hybrid LLM invocation logic, caching, and semantic matching.
"""

import pytest
import json
from unittest.mock import MagicMock, AsyncMock
from dataclasses import dataclass

from tests.fixtures.confidence_scoring import (
    OntologyMatchScorer,
    QueryContext,
    MatchType,
)


# =============================================================================
# Fixtures
# =============================================================================

@dataclass
class MockGenerationResult:
    """Mock result from LLM generation."""
    text: str
    input_tokens: int = 100
    output_tokens: int = 50
    total_tokens: int = 150
    time_ms: int = 1000


@pytest.fixture
def simple_ontology():
    """Create a simple ontology for testing."""
    return {
        "terms": {
            "revenue": {
                "term": "revenue",
                "definition": "Money received from business activities",
                "synonyms": ["sales", "income"],
                "interpretations": [
                    "fct_revenue.gross_amount",
                    "fct_revenue.net_amount",
                ],
            },
            "customer": {
                "term": "customer",
                "definition": "Business or individual who purchases products",
                "synonyms": ["client"],
                "interpretations": ["dim_customers.customer_id"],
            },
            "profit": {
                "term": "profit",
                "definition": "Revenue minus costs",
                "synonyms": [],
                "interpretations": [
                    "fct_profit.gross_profit",
                    "fct_profit.net_profit",
                ],
            },
        }
    }


@pytest.fixture
def mock_llm_client():
    """Create a mock LLM client."""
    client = MagicMock()
    client.generate = AsyncMock()
    return client


@pytest.fixture
def query_context():
    """Create a basic query context."""
    return QueryContext(
        query="What is our revenue?",
        user_id="user123",
        user_role="FINANCE",
    )


# =============================================================================
# Hybrid Invocation Logic Tests
# =============================================================================

def test_should_invoke_llm_fuzzy_failed(simple_ontology):
    """Test LLM invoked when fuzzy match fails completely."""
    scorer = OntologyMatchScorer(simple_ontology, llm_client=None, enable_llm=True)
    context = QueryContext(query="What is our revenue?", user_id="user123")

    # Case 1: Fuzzy failed (None)
    should_invoke = scorer._should_invoke_llm("unknown_term", None, context)
    assert should_invoke is True

    # Case 1: Fuzzy very low (<0.70)
    should_invoke = scorer._should_invoke_llm("unknown_term", ("revenue", 0.65), context)
    assert should_invoke is True


def test_should_invoke_llm_ambiguous_term(simple_ontology):
    """Test LLM invoked for ambiguous terms."""
    scorer = OntologyMatchScorer(simple_ontology, llm_client=None, enable_llm=True)
    context = QueryContext(query="What is our revenue?", user_id="user123")

    # "revenue" has 2 interpretations → ambiguous
    should_invoke = scorer._should_invoke_llm("revenue", None, context)
    assert should_invoke is True


def test_should_not_invoke_llm_fuzzy_good(simple_ontology):
    """Test LLM skipped when fuzzy match is good enough."""
    scorer = OntologyMatchScorer(simple_ontology, llm_client=None, enable_llm=True)
    context = QueryContext(query="What is our revenue?", user_id="user123")

    # Case 4: Fuzzy good (≥0.85) → Skip LLM
    should_invoke = scorer._should_invoke_llm("revenues", ("revenue", 0.90), context)
    assert should_invoke is False


def test_should_invoke_llm_medium_fuzzy(simple_ontology):
    """Test LLM invoked for medium fuzzy confidence."""
    scorer = OntologyMatchScorer(simple_ontology, llm_client=None, enable_llm=True)
    context = QueryContext(query="What is our revenue?", user_id="user123")

    # Case 5: Medium fuzzy (0.70-0.85) → Use LLM
    should_invoke = scorer._should_invoke_llm("revenues", ("revenue", 0.75), context)
    assert should_invoke is True


def test_is_ambiguous_term(simple_ontology):
    """Test ambiguous term detection."""
    scorer = OntologyMatchScorer(simple_ontology, llm_client=None, enable_llm=True)

    # revenue has 2 interpretations
    assert scorer._is_ambiguous_term("revenue") is True

    # customer has 1 interpretation
    assert scorer._is_ambiguous_term("customer") is False

    # unknown term
    assert scorer._is_ambiguous_term("unknown") is False


# =============================================================================
# LLM Semantic Matching Tests
# =============================================================================

def test_semantic_match_success(simple_ontology, mock_llm_client, query_context):
    """Test successful LLM semantic match."""
    # Setup mock LLM response
    mock_llm_client.generate.return_value = MockGenerationResult(
        text=json.dumps({
            "canonical_term": "revenue",
            "confidence": 0.85,
            "reasoning": "Query asks about money received"
        })
    )

    scorer = OntologyMatchScorer(simple_ontology, mock_llm_client, enable_llm=True)

    # Call semantic match
    result = scorer._semantic_match("income", query_context)

    # Verify result
    assert result is not None
    assert result[0] == "revenue"  # matched_term
    assert result[1] == 0.85  # confidence

    # Verify LLM was called
    mock_llm_client.generate.assert_called_once()
    call_args = mock_llm_client.generate.call_args[1]
    assert "income" in call_args["prompt"]
    assert "revenue" in call_args["prompt"]
    assert call_args["temperature"] == 0.0  # Deterministic


def test_semantic_match_invalid_term(simple_ontology, mock_llm_client, query_context):
    """Test LLM returns term not in ontology."""
    # Setup mock LLM response with invalid term
    mock_llm_client.generate.return_value = MockGenerationResult(
        text=json.dumps({
            "canonical_term": "invalid_term",
            "confidence": 0.90,
            "reasoning": "Some reasoning"
        })
    )

    scorer = OntologyMatchScorer(simple_ontology, mock_llm_client, enable_llm=True)

    # Call semantic match
    result = scorer._semantic_match("something", query_context)

    # Should return None (invalid term)
    assert result is None


def test_semantic_match_low_confidence(simple_ontology, mock_llm_client, query_context):
    """Test LLM returns low confidence."""
    # Setup mock LLM response with low confidence
    mock_llm_client.generate.return_value = MockGenerationResult(
        text=json.dumps({
            "canonical_term": "revenue",
            "confidence": 0.55,  # Below 0.60 threshold
            "reasoning": "Uncertain match"
        })
    )

    scorer = OntologyMatchScorer(simple_ontology, mock_llm_client, enable_llm=True)

    # Call semantic match
    result = scorer._semantic_match("something", query_context)

    # Returns result (filtering happens in score() method)
    assert result is not None
    assert result[1] == 0.55


def test_semantic_match_null_result(simple_ontology, mock_llm_client, query_context):
    """Test LLM returns null (no match)."""
    # Setup mock LLM response with null
    mock_llm_client.generate.return_value = MockGenerationResult(
        text=json.dumps({
            "canonical_term": None,
            "confidence": 0.0,
            "reasoning": "No good match found"
        })
    )

    scorer = OntologyMatchScorer(simple_ontology, mock_llm_client, enable_llm=True)

    # Call semantic match
    result = scorer._semantic_match("totally_unrelated", query_context)

    # Should return None
    assert result is None


def test_semantic_match_caching(simple_ontology, mock_llm_client, query_context):
    """Test LLM results are cached."""
    # Setup mock LLM response
    mock_llm_client.generate.return_value = MockGenerationResult(
        text=json.dumps({
            "canonical_term": "revenue",
            "confidence": 0.85,
            "reasoning": "Match"
        })
    )

    scorer = OntologyMatchScorer(simple_ontology, mock_llm_client, enable_llm=True)

    # First call - should invoke LLM
    result1 = scorer._semantic_match("income", query_context)
    assert result1 == ("revenue", 0.85)
    assert mock_llm_client.generate.call_count == 1

    # Second call - should use cache
    result2 = scorer._semantic_match("income", query_context)
    assert result2 == ("revenue", 0.85)
    assert mock_llm_client.generate.call_count == 1  # Still 1 (cached)

    # Different term - should invoke LLM again
    result3 = scorer._semantic_match("profit", query_context)
    assert mock_llm_client.generate.call_count == 2  # New call


def test_semantic_match_error_handling(simple_ontology, mock_llm_client, query_context):
    """Test graceful error handling when LLM fails."""
    # Setup mock LLM to raise exception
    mock_llm_client.generate.side_effect = Exception("LLM API error")

    scorer = OntologyMatchScorer(simple_ontology, mock_llm_client, enable_llm=True)

    # Call semantic match
    result = scorer._semantic_match("something", query_context)

    # Should return None (graceful failure)
    assert result is None

    # Error should be cached
    cache_key = "something:What is our revenue?"
    assert cache_key in scorer.llm_cache
    assert scorer.llm_cache[cache_key] == (None, 0.0)


def test_semantic_match_invalid_json(simple_ontology, mock_llm_client, query_context):
    """Test handling of invalid JSON response."""
    # Setup mock LLM response with invalid JSON
    mock_llm_client.generate.return_value = MockGenerationResult(
        text="This is not valid JSON"
    )

    scorer = OntologyMatchScorer(simple_ontology, mock_llm_client, enable_llm=True)

    # Call semantic match
    result = scorer._semantic_match("something", query_context)

    # Should return None (graceful failure)
    assert result is None


# =============================================================================
# Integration with score() method
# =============================================================================

def test_score_with_llm_fallback(simple_ontology, mock_llm_client):
    """Test score() uses LLM as fallback when other strategies fail."""
    # Setup mock LLM response
    mock_llm_client.generate.return_value = MockGenerationResult(
        text=json.dumps({
            "canonical_term": "revenue",
            "confidence": 0.75,
            "reasoning": "Semantic match"
        })
    )

    scorer = OntologyMatchScorer(simple_ontology, mock_llm_client, enable_llm=True)
    context = QueryContext(query="What is our income?", user_id="user123")

    # "income" is a synonym of "revenue", so should match at 0.95
    # But let's test with a term that would fail other strategies
    result = scorer.score("monies", context)

    # Should have used LLM semantic matching
    assert result.score == 0.75
    assert result.details["match_type"] == MatchType.SEMANTIC.value
    assert result.details["best_match"] == "revenue"


def test_score_with_llm_disabled(simple_ontology, mock_llm_client):
    """Test score() skips LLM when enable_llm=False."""
    scorer = OntologyMatchScorer(simple_ontology, mock_llm_client, enable_llm=False)
    context = QueryContext(query="What is our monies?", user_id="user123")

    # Should not use LLM even though it's available
    result = scorer.score("monies", context)

    # Should return NO_MATCH
    assert result.score == 0.0
    assert result.details["match_type"] == MatchType.NO_MATCH.value

    # LLM should not be called
    mock_llm_client.generate.assert_not_called()


def test_score_llm_filtered_by_confidence(simple_ontology, mock_llm_client):
    """Test score() filters out low-confidence LLM results."""
    # Setup mock LLM response with low confidence
    mock_llm_client.generate.return_value = MockGenerationResult(
        text=json.dumps({
            "canonical_term": "revenue",
            "confidence": 0.55,  # Below 0.60 threshold
            "reasoning": "Uncertain"
        })
    )

    scorer = OntologyMatchScorer(simple_ontology, mock_llm_client, enable_llm=True)
    context = QueryContext(query="What is our stuff?", user_id="user123")

    result = scorer.score("stuff", context)

    # Should filter out low confidence and return NO_MATCH
    assert result.score == 0.0
    assert result.details["match_type"] == MatchType.NO_MATCH.value


# =============================================================================
# Prompt Building Tests
# =============================================================================

def test_build_semantic_match_prompt(simple_ontology):
    """Test semantic match prompt construction."""
    scorer = OntologyMatchScorer(simple_ontology, llm_client=None, enable_llm=True)
    context = QueryContext(query="Show me our income", user_id="user123")

    prompt = scorer._build_semantic_match_prompt("income", context)

    # Verify prompt contains key elements
    assert "income" in prompt
    assert "Show me our income" in prompt
    assert "revenue" in prompt
    assert "customer" in prompt
    assert "profit" in prompt
    assert "canonical_term" in prompt
    assert "confidence" in prompt
    assert "JSON" in prompt


# =============================================================================
# Cache Management Tests
# =============================================================================

def test_cache_key_format(simple_ontology, mock_llm_client):
    """Test cache key format includes term and query."""
    scorer = OntologyMatchScorer(simple_ontology, mock_llm_client, enable_llm=True)

    mock_llm_client.generate.return_value = MockGenerationResult(
        text=json.dumps({"canonical_term": "revenue", "confidence": 0.80, "reasoning": "test"})
    )

    context1 = QueryContext(query="Query A", user_id="user123")
    context2 = QueryContext(query="Query B", user_id="user123")

    # Same term, different queries → different cache keys
    scorer._semantic_match("income", context1)
    scorer._semantic_match("income", context2)

    # Should have 2 cache entries
    assert len(scorer.llm_cache) == 2
    assert "income:Query A" in scorer.llm_cache
    assert "income:Query B" in scorer.llm_cache


def test_cache_persists_across_score_calls(simple_ontology, mock_llm_client):
    """Test cache persists across multiple score() calls."""
    mock_llm_client.generate.return_value = MockGenerationResult(
        text=json.dumps({"canonical_term": "revenue", "confidence": 0.80, "reasoning": "test"})
    )

    scorer = OntologyMatchScorer(simple_ontology, mock_llm_client, enable_llm=True)
    context = QueryContext(query="What is our stuff?", user_id="user123")

    # First score call
    result1 = scorer.score("stuff", context)
    initial_call_count = mock_llm_client.generate.call_count

    # Second score call with same term and query
    result2 = scorer.score("stuff", context)

    # Should use cached result
    assert mock_llm_client.generate.call_count == initial_call_count
    assert result1.score == result2.score
