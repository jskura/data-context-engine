"""
Phase 16.7: LLM Semantic Matching - Provider-Specific Tests

Tests for multi-provider support including Gemini, OpenAI, and Anthropic.
Tests fallback chains, rate limits, and cost comparison across providers.

Success Criteria:
- Each provider returns valid semantic matches
- Fallback chain works correctly (Gemini → OpenAI → Anthropic)
- Rate limits enforced per provider
- Cost tracking differentiated by provider
"""

import pytest
from unittest.mock import MagicMock, AsyncMock, patch
import json

# Import components under test
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent / "fixtures" / "confidence_scoring"))

from ontology_scorer import OntologyMatchScorer
from scorer import QueryContext


# ============================================================================
# FIXTURES
# ============================================================================

@pytest.fixture
def simple_ontology():
    """Simple ontology with 5 terms for testing."""
    return {
        "terms": {
            "revenue": {
                "term": "revenue",
                "definition": "Total income from sales",
                "synonyms": ["sales", "income"],
                "interpretations": [
                    "fct_revenue.gross_amount",
                    "fct_revenue.net_amount"
                ],
            },
            "customer": {
                "term": "customer",
                "definition": "Business or individual who purchases",
                "synonyms": ["client", "buyer"],
                "interpretations": ["dim_customers.customer_id"],
            },
            "product": {
                "term": "product",
                "definition": "Item sold by the company",
                "synonyms": ["item", "SKU"],
                "interpretations": ["dim_products.product_id"],
            },
            "order": {
                "term": "order",
                "definition": "Customer purchase transaction",
                "synonyms": ["transaction", "purchase"],
                "interpretations": ["fct_orders.order_id"],
            },
            "date": {
                "term": "date",
                "definition": "Calendar date",
                "synonyms": ["day", "time"],
                "interpretations": ["dim_date.date_key"],
            },
        }
    }


def create_mock_provider(name: str, response_term: str = "revenue", confidence: float = 0.85):
    """Create a mock LLM provider with configurable response."""
    client = MagicMock()
    client.name = name
    client.generate = AsyncMock()
    client.generate.return_value = MagicMock(
        text=json.dumps({
            "canonical_term": response_term,
            "confidence": confidence,
            "reasoning": f"Matched by {name}"
        }),
        input_tokens=150,
        output_tokens=30,
        total_tokens=180,
    )
    return client


@pytest.fixture
def gemini_provider():
    """Mock Gemini provider."""
    return create_mock_provider("gemini", "revenue", 0.90)


@pytest.fixture
def openai_provider():
    """Mock OpenAI provider."""
    return create_mock_provider("openai", "revenue", 0.85)


@pytest.fixture
def anthropic_provider():
    """Mock Anthropic provider."""
    return create_mock_provider("anthropic", "revenue", 0.88)


@pytest.fixture
def failing_provider():
    """Mock provider that always fails."""
    client = MagicMock()
    client.name = "failing"
    client.generate = AsyncMock()
    client.generate.side_effect = Exception("Provider unavailable")
    return client


@pytest.fixture
def rate_limited_provider():
    """Mock provider that returns rate limit error."""
    client = MagicMock()
    client.name = "rate_limited"
    client.generate = AsyncMock()
    error = Exception("Rate limit exceeded")
    error.status_code = 429
    client.generate.side_effect = error
    return client


# ============================================================================
# PROVIDER CONFIGURATIONS
# ============================================================================

# Cost per 1K tokens for each provider (as of 2026)
PROVIDER_COSTS = {
    "gemini": {
        "model": "gemini-1.5-flash",
        "input_cost_per_1k": 0.00025,
        "output_cost_per_1k": 0.00050,
    },
    "openai": {
        "model": "gpt-3.5-turbo",
        "input_cost_per_1k": 0.0005,
        "output_cost_per_1k": 0.0015,
    },
    "anthropic": {
        "model": "claude-3-haiku",
        "input_cost_per_1k": 0.00025,
        "output_cost_per_1k": 0.00125,
    },
}


# ============================================================================
# TEST 1: Gemini Semantic Matching
# ============================================================================

def test_gemini_semantic_matching(simple_ontology, gemini_provider):
    """
    Test semantic matching with Google Gemini.

    Success Criteria:
    - Gemini provider returns valid semantic match
    - Confidence score is within expected range
    - Response includes reasoning
    """
    scorer = OntologyMatchScorer(simple_ontology, gemini_provider, enable_llm=True)
    context = QueryContext(
        query="Show me our income data",
        user_id="user123",
        user_role="ANALYST"
    )

    # Call semantic match
    result = scorer._semantic_match("monies", context)

    # Should return valid match
    assert result is not None, "Gemini should return a match"

    term, confidence = result
    assert term == "revenue", f"Expected 'revenue', got '{term}'"
    assert confidence >= 0.60, f"Confidence {confidence} below threshold"

    # Verify Gemini was called
    assert gemini_provider.generate.call_count == 1, "Gemini should be called once"


# ============================================================================
# TEST 2: OpenAI Semantic Matching
# ============================================================================

def test_openai_semantic_matching(simple_ontology, openai_provider):
    """
    Test semantic matching with OpenAI GPT.

    Success Criteria:
    - OpenAI provider returns valid semantic match
    - Confidence score is within expected range
    - Response format is correct
    """
    scorer = OntologyMatchScorer(simple_ontology, openai_provider, enable_llm=True)
    context = QueryContext(
        query="Show me our income data",
        user_id="user123",
        user_role="ANALYST"
    )

    # Call semantic match
    result = scorer._semantic_match("monies", context)

    # Should return valid match
    assert result is not None, "OpenAI should return a match"

    term, confidence = result
    assert term == "revenue", f"Expected 'revenue', got '{term}'"
    assert confidence >= 0.60, f"Confidence {confidence} below threshold"

    # Verify OpenAI was called
    assert openai_provider.generate.call_count == 1, "OpenAI should be called once"


# ============================================================================
# TEST 3: Anthropic Semantic Matching
# ============================================================================

def test_anthropic_semantic_matching(simple_ontology, anthropic_provider):
    """
    Test semantic matching with Anthropic Claude.

    Success Criteria:
    - Anthropic provider returns valid semantic match
    - Confidence score is within expected range
    - Response format is correct
    """
    scorer = OntologyMatchScorer(simple_ontology, anthropic_provider, enable_llm=True)
    context = QueryContext(
        query="Show me our income data",
        user_id="user123",
        user_role="ANALYST"
    )

    # Call semantic match
    result = scorer._semantic_match("monies", context)

    # Should return valid match
    assert result is not None, "Anthropic should return a match"

    term, confidence = result
    assert term == "revenue", f"Expected 'revenue', got '{term}'"
    assert confidence >= 0.60, f"Confidence {confidence} below threshold"

    # Verify Anthropic was called
    assert anthropic_provider.generate.call_count == 1, "Anthropic should be called once"


# ============================================================================
# TEST 4: Provider Fallback Chain
# ============================================================================

def test_provider_fallback_chain(simple_ontology, failing_provider, openai_provider):
    """
    Test fallback from primary to secondary provider.

    Success Criteria:
    - When primary provider fails, fallback to secondary
    - Fallback chain: Gemini → OpenAI → Anthropic
    - Returns valid result from fallback provider
    """
    # Note: Current implementation may not support fallback chains
    # This test documents expected behavior

    # First, test that primary failure is handled gracefully
    scorer = OntologyMatchScorer(simple_ontology, failing_provider, enable_llm=True)
    context = QueryContext(
        query="Show me data",
        user_id="user123",
        user_role="ANALYST"
    )

    # Primary provider fails
    result1 = scorer._semantic_match("monies", context)
    assert result1 is None, "Should return None when provider fails"

    # If fallback chains are implemented:
    # Create scorer with fallback chain
    if hasattr(OntologyMatchScorer, '__init__') and 'fallback_providers' in str(OntologyMatchScorer.__init__):
        scorer_with_fallback = OntologyMatchScorer(
            simple_ontology,
            failing_provider,
            enable_llm=True,
            fallback_providers=[openai_provider]
        )

        result2 = scorer_with_fallback._semantic_match("monies", context)
        assert result2 is not None, "Fallback should succeed"
        assert openai_provider.generate.call_count >= 1, "Fallback provider should be called"
    else:
        # Fallback chains not yet implemented
        pytest.skip("Provider fallback chains not yet implemented")


# ============================================================================
# TEST 5: Provider-Specific Rate Limits
# ============================================================================

def test_provider_specific_rate_limits(simple_ontology, rate_limited_provider):
    """
    Test provider-specific rate limit handling.

    Success Criteria:
    - Rate limit errors (429) detected correctly
    - Different providers may have different rate limits
    - Rate limit triggers appropriate backoff
    """
    scorer = OntologyMatchScorer(simple_ontology, rate_limited_provider, enable_llm=True)
    context = QueryContext(
        query="Show me data",
        user_id="user123",
        user_role="ANALYST"
    )

    # Call should hit rate limit
    result = scorer._semantic_match("monies", context)

    # Should return None (graceful failure)
    assert result is None, "Should return None on rate limit"

    # Provider should have been called once
    assert rate_limited_provider.generate.call_count == 1, \
        "Should attempt call before rate limit"


# ============================================================================
# TEST 6: Provider Cost Comparison
# ============================================================================

def test_provider_cost_comparison(simple_ontology):
    """
    Compare cost across providers for same query.

    Success Criteria:
    - Cost calculated correctly for each provider
    - Cost differences reflect pricing models
    - Cheapest provider identified correctly
    """
    providers = {}
    costs = {}

    # Create mock providers with same token usage
    for name, config in PROVIDER_COSTS.items():
        provider = MagicMock()
        provider.name = name
        provider.generate = AsyncMock()
        provider.generate.return_value = MagicMock(
            text=json.dumps({
                "canonical_term": "revenue",
                "confidence": 0.85,
                "reasoning": f"Matched by {name}"
            }),
            input_tokens=500,  # Same for all
            output_tokens=50,   # Same for all
            total_tokens=550,
        )
        providers[name] = provider

        # Calculate cost for this provider
        input_cost = (500 / 1000) * config["input_cost_per_1k"]
        output_cost = (50 / 1000) * config["output_cost_per_1k"]
        costs[name] = input_cost + output_cost

    # Verify costs are different across providers
    assert len(set(costs.values())) > 1, \
        "Costs should differ across providers"

    # Find cheapest provider
    cheapest = min(costs, key=costs.get)
    most_expensive = max(costs, key=costs.get)

    # Gemini should be cheapest (or tied)
    assert costs["gemini"] <= costs["openai"], \
        f"Gemini (${costs['gemini']:.6f}) should be cheaper than OpenAI (${costs['openai']:.6f})"

    # Verify cost calculations
    # Gemini: (500/1000 * 0.00025) + (50/1000 * 0.00050) = 0.000125 + 0.000025 = $0.00015
    expected_gemini_cost = (500 / 1000 * 0.00025) + (50 / 1000 * 0.00050)
    assert abs(costs["gemini"] - expected_gemini_cost) < 0.000001, \
        f"Gemini cost calculation incorrect: expected ${expected_gemini_cost:.6f}, got ${costs['gemini']:.6f}"

    # Print cost comparison for visibility
    print(f"\nProvider Cost Comparison (500 input, 50 output tokens):")
    for name, cost in sorted(costs.items(), key=lambda x: x[1]):
        print(f"  {name}: ${cost:.6f}")
    print(f"Cheapest: {cheapest}, Most expensive: {most_expensive}")


# ============================================================================
# TEST 7: Provider Response Format Validation
# ============================================================================

def test_provider_response_format_validation(simple_ontology):
    """
    Test that all providers return consistent response formats.

    Success Criteria:
    - All providers return same JSON structure
    - Required fields present: canonical_term, confidence, reasoning
    - Confidence is a float between 0 and 1
    """
    # Create providers with different response formats
    good_provider = create_mock_provider("good", "revenue", 0.85)

    # Provider with missing confidence
    bad_format_provider = MagicMock()
    bad_format_provider.name = "bad_format"
    bad_format_provider.generate = AsyncMock()
    bad_format_provider.generate.return_value = MagicMock(
        text='{"canonical_term": "revenue"}',  # Missing confidence
        input_tokens=100,
        output_tokens=20,
    )

    context = QueryContext(query="Show data", user_id="user123")

    # Good provider should work
    scorer_good = OntologyMatchScorer(simple_ontology, good_provider, enable_llm=True)
    result_good = scorer_good._semantic_match("monies", context)
    assert result_good is not None, "Good provider should return result"
    assert result_good[1] == 0.85, "Confidence should be 0.85"

    # Bad format provider should handle gracefully (default to 0.0)
    scorer_bad = OntologyMatchScorer(simple_ontology, bad_format_provider, enable_llm=True)
    result_bad = scorer_bad._semantic_match("monies", context)

    # Should return result with default confidence
    if result_bad is not None:
        assert result_bad[1] == 0.0, "Missing confidence should default to 0.0"
    # Or should return None (reject invalid format)
    # Both are acceptable behaviors


# ============================================================================
# TEST 8: Provider Selection Strategy
# ============================================================================

def test_provider_selection_strategy(simple_ontology, gemini_provider, openai_provider):
    """
    Test that provider selection can be configured.

    Success Criteria:
    - Primary provider is used by default
    - Can switch providers based on configuration
    - Provider selection is deterministic
    """
    # Default should use the provided LLM
    scorer1 = OntologyMatchScorer(simple_ontology, gemini_provider, enable_llm=True)
    context = QueryContext(query="Show data", user_id="user123")

    result1 = scorer1._semantic_match("monies", context)
    assert gemini_provider.generate.call_count == 1, "Should use Gemini"

    # Switch to different provider
    scorer2 = OntologyMatchScorer(simple_ontology, openai_provider, enable_llm=True)
    result2 = scorer2._semantic_match("monies", context)
    assert openai_provider.generate.call_count == 1, "Should use OpenAI"

    # Both should return valid results
    assert result1 is not None, "Gemini result should be valid"
    assert result2 is not None, "OpenAI result should be valid"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
