# Phase 16.7: LLM Semantic Matching - Testing Strategy

**Status**: In Progress
**Created**: 2026-01-14
**Phase Owner**: Testing & Quality Assurance

---

## Executive Summary

Phase 16.7 focuses on comprehensive testing of LLM semantic matching capabilities within the confidence scoring system. This includes hybrid invocation strategy, caching, error handling, performance optimization, and integration with multiple LLM providers.

### Objectives

1. **Validate hybrid invocation logic** - Ensure LLM is only called when needed
2. **Test caching mechanisms** - Verify cache effectiveness and correctness
3. **Ensure graceful error handling** - No failures when LLM unavailable
4. **Measure performance** - Track latency, token usage, and cost
5. **Verify provider compatibility** - Test with Gemini, OpenAI, Anthropic
6. **Integration testing** - End-to-end validation with NL2SQL pipeline

---

## Current Test Coverage

### Existing Tests (18 tests - 100% passing)

**File**: `tests/unit/test_llm_semantic_matching.py`

#### 1. Hybrid Invocation Logic (5 tests)
- ✅ `test_should_invoke_llm_fuzzy_failed` - LLM invoked when fuzzy fails
- ✅ `test_should_invoke_llm_ambiguous_term` - LLM invoked for ambiguous terms
- ✅ `test_should_not_invoke_llm_fuzzy_good` - LLM skipped when fuzzy ≥0.85
- ✅ `test_should_invoke_llm_medium_fuzzy` - LLM invoked for medium fuzzy (0.70-0.85)
- ✅ `test_is_ambiguous_term` - Detects terms with multiple interpretations

#### 2. LLM Semantic Matching (7 tests)
- ✅ `test_semantic_match_success` - Successful LLM match
- ✅ `test_semantic_match_invalid_term` - LLM returns term not in ontology
- ✅ `test_semantic_match_low_confidence` - LLM returns low confidence
- ✅ `test_semantic_match_null_result` - LLM returns null (no match)
- ✅ `test_semantic_match_caching` - Results are cached correctly
- ✅ `test_semantic_match_error_handling` - Graceful failure on LLM error
- ✅ `test_semantic_match_invalid_json` - Handles malformed JSON response

#### 3. Integration with score() (3 tests)
- ✅ `test_score_with_llm_fallback` - score() uses LLM as fallback
- ✅ `test_score_with_llm_disabled` - score() skips LLM when disabled
- ✅ `test_score_llm_filtered_by_confidence` - Low confidence results filtered

#### 4. Prompt Building & Caching (3 tests)
- ✅ `test_build_semantic_match_prompt` - Prompt contains all necessary elements
- ✅ `test_cache_key_format` - Cache key includes term + query
- ✅ `test_cache_persists_across_score_calls` - Cache works across multiple calls

---

## Test Gaps & Planned Additions

### Gap Analysis

| Area | Current Coverage | Gaps | Priority |
|------|------------------|------|----------|
| **Hybrid Invocation** | Strong (5 tests) | User preference bypass | Medium |
| **LLM Matching** | Strong (7 tests) | Timeout handling, retries | High |
| **Error Handling** | Basic (2 tests) | Network errors, rate limits | High |
| **Performance** | None | Latency, token usage | High |
| **Multi-Provider** | None | Gemini, OpenAI, Anthropic | Medium |
| **Cost Tracking** | None | Token counting, cost estimation | Medium |
| **Integration** | None | Real LLM, E2E pipeline | High |
| **Concurrency** | None | Parallel requests, race conditions | Low |

---

## Planned Test Additions

### 1. Performance & Benchmarking Tests (5 tests)

**File**: `tests/unit/test_llm_performance.py`

```python
def test_llm_latency_under_threshold():
    """Test LLM response time is acceptable (<2 seconds)."""

def test_cache_hit_ratio():
    """Test cache hit ratio meets target (>70% for repeated terms)."""

def test_token_usage_tracking():
    """Test token usage is tracked accurately."""

def test_cost_estimation():
    """Test cost estimation per query."""

def test_batch_processing_efficiency():
    """Test batch LLM calls more efficient than sequential."""
```

**Success Criteria**:
- LLM calls complete in <2 seconds (95th percentile)
- Cache hit ratio >70% for repeated queries
- Token usage tracked within 5% accuracy
- Cost estimation within 10% of actual

---

### 2. Timeout & Retry Tests (4 tests)

**File**: `tests/unit/test_llm_timeout.py`

```python
def test_llm_timeout_graceful_fallback():
    """Test graceful fallback when LLM times out."""

def test_llm_retry_on_transient_error():
    """Test retry logic for transient errors."""

def test_llm_max_retries_respected():
    """Test max retry limit is enforced."""

def test_llm_circuit_breaker():
    """Test circuit breaker prevents repeated failures."""
```

**Success Criteria**:
- Timeout triggers fallback to NO_MATCH
- Transient errors retried up to 3 times
- Circuit breaker opens after 5 consecutive failures
- Circuit breaker closes after cool-down period

---

### 3. Provider-Specific Tests (6 tests)

**File**: `tests/integration/test_llm_providers.py`

```python
def test_gemini_semantic_matching():
    """Test semantic matching with Google Gemini."""

def test_openai_semantic_matching():
    """Test semantic matching with OpenAI GPT."""

def test_anthropic_semantic_matching():
    """Test semantic matching with Anthropic Claude."""

def test_provider_fallback_chain():
    """Test fallback from primary to secondary provider."""

def test_provider_specific_rate_limits():
    """Test provider-specific rate limit handling."""

def test_provider_cost_comparison():
    """Compare cost across providers for same query."""
```

**Success Criteria**:
- Each provider returns valid semantic matches
- Fallback chain works correctly (Gemini → OpenAI → Anthropic)
- Rate limits enforced per provider
- Cost tracking differentiated by provider

---

### 4. Advanced Error Handling (5 tests)

**File**: `tests/unit/test_llm_error_handling.py`

```python
def test_llm_network_error():
    """Test handling of network connectivity errors."""

def test_llm_rate_limit_error():
    """Test handling of rate limit errors (429)."""

def test_llm_authentication_error():
    """Test handling of authentication failures."""

def test_llm_malformed_request():
    """Test handling of malformed request errors."""

def test_llm_partial_response():
    """Test handling of incomplete responses."""
```

**Success Criteria**:
- Network errors cached as failures for 5 minutes
- Rate limit errors trigger exponential backoff
- Authentication errors logged and escalated
- Malformed requests don't retry infinitely
- Partial responses rejected gracefully

---

### 5. Cost Optimization Tests (4 tests)

**File**: `tests/unit/test_llm_cost_optimization.py`

```python
def test_prompt_compression():
    """Test prompt size minimization."""

def test_token_limit_enforcement():
    """Test enforcement of max token limits."""

def test_cost_tracking_per_session():
    """Test cost accumulation across session."""

def test_budget_enforcement():
    """Test query rejection when budget exceeded."""
```

**Success Criteria**:
- Prompts optimized to <500 tokens
- Max tokens enforced (2000 input, 200 output)
- Cost tracked per user/session
- Budget alerts triggered at 80% usage

---

### 6. Integration Tests with Real LLM (3 tests)

**File**: `tests/integration/test_llm_real.py`

**Prerequisites**:
- Set `ENABLE_LLM_INTEGRATION_TESTS=true`
- Configure API keys for test accounts
- Use low-cost models for testing

```python
@pytest.mark.integration
@pytest.mark.skipif(not ENABLE_LLM_TESTS, reason="LLM integration tests disabled")
def test_gemini_real_semantic_match():
    """Test real Gemini API for semantic matching."""

@pytest.mark.integration
def test_demo_provider_semantic_match():
    """Test demo provider (no API key required)."""

@pytest.mark.integration
def test_semantic_match_quality_metrics():
    """Test semantic match quality on benchmark dataset."""
```

**Success Criteria**:
- Real Gemini API returns valid matches
- Demo provider works without API keys
- Quality metrics: >75% accuracy on test set

---

### 7. E2E Pipeline Tests (3 tests)

**File**: `tests/e2e/test_nl2sql_with_llm.py`

```python
@pytest.mark.e2e
def test_full_pipeline_with_llm():
    """Test complete NL2SQL pipeline with LLM semantic matching."""

@pytest.mark.e2e
def test_pipeline_without_llm():
    """Test pipeline degrades gracefully without LLM."""

@pytest.mark.e2e
def test_pipeline_llm_vs_no_llm_comparison():
    """Compare pipeline accuracy with and without LLM."""
```

**Success Criteria**:
- Full pipeline with LLM achieves >85% accuracy
- Pipeline without LLM achieves >70% accuracy
- LLM improves accuracy by >15 percentage points

---

## Test Organization

### Directory Structure

```
tests/
├── unit/
│   ├── test_llm_semantic_matching.py      # ✅ 18 tests (COMPLETE)
│   ├── test_llm_performance.py            # ⏳ 5 tests (PLANNED)
│   ├── test_llm_timeout.py                # ⏳ 4 tests (PLANNED)
│   ├── test_llm_error_handling.py         # ⏳ 5 tests (PLANNED)
│   └── test_llm_cost_optimization.py      # ⏳ 4 tests (PLANNED)
├── integration/
│   ├── test_llm_providers.py              # ⏳ 6 tests (PLANNED)
│   └── test_llm_real.py                   # ⏳ 3 tests (PLANNED)
└── e2e/
    └── test_nl2sql_with_llm.py            # ⏳ 3 tests (PLANNED)

TOTAL: 18 existing + 30 planned = 48 tests
```

---

## Test Data & Fixtures

### Shared Fixtures

**File**: `tests/fixtures/llm_test_data.py`

```python
@pytest.fixture
def benchmark_queries():
    """100 benchmark queries with expected semantic matches."""
    return [
        {
            "query": "Show me our income",
            "ambiguous_term": "income",
            "expected_match": "revenue",
            "confidence_range": (0.75, 0.95)
        },
        # ... 99 more
    ]

@pytest.fixture
def cost_limits():
    """Cost limits for budget enforcement tests."""
    return {
        "per_query": 0.01,  # $0.01 per query
        "per_session": 0.50,  # $0.50 per session
        "per_day": 10.00,    # $10/day per user
    }

@pytest.fixture
def provider_configs():
    """Configurations for all LLM providers."""
    return {
        "gemini": {
            "model": "gemini-1.5-flash",
            "cost_per_1k_tokens": {"input": 0.00025, "output": 0.00050}
        },
        "openai": {
            "model": "gpt-3.5-turbo",
            "cost_per_1k_tokens": {"input": 0.0005, "output": 0.0015}
        },
        "anthropic": {
            "model": "claude-3-haiku",
            "cost_per_1k_tokens": {"input": 0.00025, "output": 0.00125}
        }
    }
```

---

## Success Metrics

### Test Coverage

| Component | Unit Tests | Integration | E2E | Target |
|-----------|-----------|-------------|-----|--------|
| **Hybrid Strategy** | 5 | 0 | 0 | ✅ 100% |
| **LLM Matching** | 7 + 5 | 6 | 3 | ⏳ 90% |
| **Error Handling** | 2 + 5 | 3 | 1 | ⏳ 85% |
| **Performance** | 0 + 5 | 2 | 1 | ⏳ 80% |
| **Cost Tracking** | 0 + 4 | 1 | 0 | ⏳ 75% |

**Overall Target**: >85% code coverage

### Quality Metrics

| Metric | Current | Target | Status |
|--------|---------|--------|--------|
| **Test Pass Rate** | 100% (18/18) | 100% | ✅ Met |
| **Code Coverage** | 75% (ontology_scorer.py) | 85% | ⏳ In Progress |
| **Semantic Match Accuracy** | TBD | 80% | ⏳ Pending |
| **LLM Invocation Rate** | TBD | <20% | ⏳ Pending |
| **Cache Hit Rate** | TBD | >70% | ⏳ Pending |
| **Avg Response Time** | TBD | <2s | ⏳ Pending |
| **Cost per Query** | TBD | <$0.01 | ⏳ Pending |

---

## Test Execution Strategy

### Local Development

```bash
# Run all LLM unit tests
pytest tests/unit/test_llm*.py -v

# Run with coverage
pytest tests/unit/test_llm*.py --cov=tests/fixtures/confidence_scoring/ontology_scorer

# Run fast tests only (skip integration)
pytest tests/unit/test_llm*.py -v -m "not integration"
```

### CI/CD Pipeline

```yaml
# .github/workflows/test.yml
test_llm_unit:
  runs-on: ubuntu-latest
  steps:
    - pytest tests/unit/test_llm*.py
    - upload coverage

test_llm_integration:
  runs-on: ubuntu-latest
  env:
    ENABLE_LLM_INTEGRATION_TESTS: false  # Disabled in CI (cost)
  steps:
    - pytest tests/integration/test_llm*.py -m "not real_api"

test_llm_e2e:
  runs-on: ubuntu-latest
  env:
    USE_DEMO_PROVIDER: true
  steps:
    - pytest tests/e2e/test_nl2sql*.py
```

### Pre-Release Testing

```bash
# Full test suite including real API calls
export ENABLE_LLM_INTEGRATION_TESTS=true
export GOOGLE_CLOUD_PROJECT=test-project
export OPENAI_API_KEY=sk-test-...
export ANTHROPIC_API_KEY=sk-ant-test-...

pytest tests/ -v --cov --cov-report=html
```

---

## Risk Mitigation

### Known Risks

| Risk | Impact | Mitigation |
|------|--------|------------|
| **LLM API costs** | High | Use demo provider for most tests, cap daily spend |
| **Rate limits** | Medium | Implement retry with backoff, use test accounts |
| **Flaky tests** | Medium | Mock external calls, use deterministic responses |
| **Slow tests** | Low | Cache responses, parallelize execution |
| **Provider changes** | Medium | Version pin models, test multiple providers |

### Cost Controls

- **Unit tests**: Mock LLM responses (no API calls)
- **Integration tests**: Use `demo` provider by default
- **Real API tests**: Manual execution only, require explicit flag
- **Daily budget**: $10 cap for test accounts
- **Alert threshold**: Warning at $8/day

---

## Implementation Timeline

### Week 1: Performance & Error Handling
- ✅ Day 1: Review existing tests (18 tests passing)
- ⏳ Day 2: Implement performance tests (5 tests)
- ⏳ Day 3: Implement timeout & retry tests (4 tests)
- ⏳ Day 4: Implement error handling tests (5 tests)
- ⏳ Day 5: Review and refactor

### Week 2: Multi-Provider & Integration
- ⏳ Day 1: Implement cost optimization tests (4 tests)
- ⏳ Day 2-3: Implement provider-specific tests (6 tests)
- ⏳ Day 4: Implement real LLM integration tests (3 tests)
- ⏳ Day 5: Review and refactor

### Week 3: E2E & Documentation
- ⏳ Day 1-2: Implement E2E pipeline tests (3 tests)
- ⏳ Day 3: Benchmark and measure quality metrics
- ⏳ Day 4: Documentation and test guides
- ⏳ Day 5: Final review and Phase 16.7 completion

**Total Effort**: 15 days (~3 weeks)

---

## Documentation Deliverables

1. **Test Strategy** (this document) - Testing approach and plan
2. **Test Coverage Report** - Detailed coverage analysis
3. **Performance Benchmarks** - Latency, token usage, cost metrics
4. **Provider Comparison** - Side-by-side comparison of providers
5. **Best Practices Guide** - LLM usage recommendations
6. **Phase 16.7 README** - Completion summary

---

## Next Steps

1. ✅ Review existing 18 tests - COMPLETE
2. ⏳ Create performance tests (5 tests)
3. ⏳ Create timeout/retry tests (4 tests)
4. ⏳ Create error handling tests (5 tests)
5. ⏳ Create cost optimization tests (4 tests)
6. ⏳ Create provider-specific tests (6 tests)
7. ⏳ Create integration tests (3 tests)
8. ⏳ Create E2E tests (3 tests)
9. ⏳ Measure and document metrics
10. ⏳ Complete Phase 16.7 documentation

---

**Phase 16.7 Testing Status**: 🟡 In Progress (18/48 tests complete - 37.5%)

**Next Milestone**: Complete performance & error handling tests (14 additional tests)

**Estimated Completion**: 3 weeks from 2026-01-14
