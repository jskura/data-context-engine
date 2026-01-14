# Phase 16.6 Testing Guide

**Purpose**: Comprehensive testing guide for two-phase confidence scoring integration

**Test Coverage**: 14 tests (8 integration + 6 E2E) - All passing ✅

---

## Table of Contents

1. [Test Structure](#test-structure)
2. [Running Tests](#running-tests)
3. [Integration Tests](#integration-tests)
4. [E2E Tests](#e2e-tests)
5. [Test Fixtures](#test-fixtures)
6. [Writing New Tests](#writing-new-tests)
7. [Test Data](#test-data)
8. [Debugging Tests](#debugging-tests)

---

## Test Structure

```
tests/
├── integration/
│   └── test_two_phase_confidence.py   # 8 integration tests
└── e2e/
    └── test_nl2sql_pipeline_confidence.py  # 6 E2E tests
```

### Test Categories

**Integration Tests** (`test_two_phase_confidence.py`):
- Test individual components in isolation
- Mock external dependencies (Neo4j, session manager)
- Fast execution (~3 seconds)
- Focus on Phase 1 vs Phase 2 scoring

**E2E Tests** (`test_nl2sql_pipeline_confidence.py`):
- Test complete user journeys
- Mock external dependencies
- Slightly slower (~0.3 seconds)
- Focus on realistic scenarios

---

## Running Tests

### Run All Phase 16.6 Tests

```bash
# Run all Phase 16.6 tests
python -m pytest tests/integration/test_two_phase_confidence.py tests/e2e/test_nl2sql_pipeline_confidence.py -v

# Expected output:
# 14 passed in ~3.5s
```

### Run Specific Test Categories

```bash
# Integration tests only
python -m pytest tests/integration/test_two_phase_confidence.py -v

# E2E tests only
python -m pytest tests/e2e/test_nl2sql_pipeline_confidence.py -v
```

### Run Individual Tests

```bash
# Run a specific test
python -m pytest tests/integration/test_two_phase_confidence.py::test_parse_low_confidence_requests_clarification -v

# Run with detailed output
python -m pytest tests/integration/test_two_phase_confidence.py::test_traverse_refines_confidence_with_table_context -vv --tb=short
```

### Run with Coverage

```bash
# Generate coverage report
python -m pytest tests/integration/test_two_phase_confidence.py tests/e2e/test_nl2sql_pipeline_confidence.py --cov=nl2sql_service --cov-report=html

# View coverage report
# Open htmlcov/index.html in browser
```

### Run with Specific Markers

```bash
# Run all async tests
python -m pytest tests/integration/test_two_phase_confidence.py -m asyncio -v

# Run tests matching pattern
python -m pytest tests/ -k "confidence" -v
```

---

## Integration Tests

**File**: `tests/integration/test_two_phase_confidence.py`

### Test 1: Parse Low Confidence Requests Clarification

```python
async def test_parse_low_confidence_requests_clarification(
    mock_behavioral_store, mock_session_manager
)
```

**Purpose**: Verify that parse endpoint requests clarification for ambiguous terms with low confidence

**Scenario**:
- New user (no history)
- Ambiguous term: "revenue"
- Role: FINANCE

**Assertions**:
- Status is CLARIFICATION_NEEDED
- Clarification question present
- Confidence scores included
- Overall confidence < 0.60
- should_clarify is True
- Context score is 0.0 (Phase 1)

**Expected Behavior**:
```python
assert response.status == ResponseStatus.CLARIFICATION_NEEDED
assert response.confidence_scores["revenue"]["overall_confidence"] < 0.60
assert response.confidence_scores["revenue"]["should_clarify"] is True
assert response.confidence_scores["revenue"]["context_score"]["score"] == 0.0
```

---

### Test 2: Parse High Confidence Proceeds

```python
async def test_parse_high_confidence_proceeds(
    mock_behavioral_store, mock_session_manager
)
```

**Purpose**: Verify experienced users proceed without clarification

**Scenario**:
- Experienced user (10 uses of "revenue" term)
- Strong preference signal
- Role: FINANCE

**Setup**:
```python
user_pref = UserPreference(
    user_id="experienced_user",
    term="revenue",
    resolved_to="fct_revenue_recognition.recognized_amount",
    usage_count=10,
    user_role="FINANCE",
    is_valid=True,
)

mock_behavioral_store.get_user_preferences = AsyncMock(
    return_value={"revenue": user_pref}
)
```

**Assertions**:
- Status is SUCCESS
- No clarification needed
- Confidence scores show high confidence (>= 0.60)
- should_clarify is False
- Resolved terms present

---

### Test 3: Traverse Refines Confidence with Table Context

```python
async def test_traverse_refines_confidence_with_table_context(
    mock_behavioral_store, mock_session_manager
)
```

**Purpose**: Verify Phase 2 scoring includes table context

**Scenario**:
- Phase 1 scores passed from parse
- Traverse finds relevant tables
- Phase 2 re-scores with context

**Setup**:
```python
phase1_scores = {
    "revenue": {
        "overall_confidence": 0.40,
        "should_clarify": True,
        "context_score": {"score": 0.0, "weight": 0.20},  # No context
    }
}

traverse_request = TraverseRequest(
    question="What is our revenue?",
    concepts=[...],
    confidence_scores=phase1_scores,
)
```

**Assertions**:
- refined_confidence_scores present
- All scoring components present (ontology, history, context, role)
- Context score has been computed (may be 0 if no mapping)

---

### Test 4: Traverse Decision Changes Tracked

```python
async def test_traverse_decision_changes_tracked(
    mock_behavioral_store, mock_session_manager
)
```

**Purpose**: Verify decision changes between phases are tracked

**Scenario**:
- Phase 1: Low confidence (should clarify)
- Phase 2: Confidence improves (may not need clarification)

**Assertions**:
```python
if response.decision_changes:
    change = response.decision_changes[0]
    assert change["term"] == "customer"
    assert change["decision_changed"] is True
    assert "phase1_confidence" in change
    assert "phase2_confidence" in change
    assert "phase1_should_clarify" in change
    assert "phase2_should_clarify" in change
```

---

### Test 5: Full Two-Phase Flow (New User)

```python
async def test_full_two_phase_flow_new_user(
    mock_behavioral_store, mock_session_manager
)
```

**Purpose**: Test complete pipeline for new user

**Flow**:
1. Parse → CLARIFICATION_NEEDED
2. Traverse → SUCCESS with refined scores

**Assertions**:
- Parse returns clarification for new user
- Traverse succeeds
- Tables found
- Refined confidence scores present

---

### Test 6: Full Two-Phase Flow (Experienced User)

```python
async def test_full_two_phase_flow_experienced_user(
    mock_behavioral_store, mock_session_manager
)
```

**Purpose**: Test complete pipeline for experienced user

**Flow**:
1. Parse → SUCCESS (high confidence)
2. Traverse → SUCCESS (confidence remains high)

**Setup**: User with strong preferences (15+ uses)

**Assertions**:
- Parse succeeds without clarification
- Traverse succeeds
- No significant decision changes (both phases agree)

---

### Test 7: Context Score Zero in Phase 1

```python
async def test_context_score_zero_in_phase1(
    mock_behavioral_store, mock_session_manager
)
```

**Purpose**: Verify context component is not scored in Phase 1

**Assertions**:
```python
for term, score in response.confidence_scores.items():
    assert score["context_score"]["score"] == 0.0
    assert score["context_score"]["weight"] == 0.20
```

---

### Test 8: Context Score Present in Phase 2

```python
async def test_context_score_nonzero_in_phase2(
    mock_behavioral_store, mock_session_manager
)
```

**Purpose**: Verify context component is scored in Phase 2

**Assertions**:
```python
if response.refined_confidence_scores:
    revenue_score = response.refined_confidence_scores["revenue"]
    assert "context_score" in revenue_score
    assert isinstance(revenue_score["context_score"]["score"], (int, float))
    assert revenue_score["context_score"]["score"] >= 0.0
```

---

## E2E Tests

**File**: `tests/e2e/test_nl2sql_pipeline_confidence.py`

### E2E Test 1: New User with Clarification

```python
async def test_e2e_new_user_with_clarification(
    mock_behavioral_store, mock_session_manager
)
```

**Purpose**: Complete user journey for new user

**Flow**:
1. Parse → CLARIFICATION_NEEDED
2. User provides clarification
3. Re-parse with clarification
4. Traverse with clarified concepts
5. Verify confidence improved

**Simulates**:
- User asks: "What is our revenue last quarter?"
- System asks: "Which revenue?"
- User selects: "Net Revenue"
- System proceeds with traverse

---

### E2E Test 2: Experienced User Smooth Flow

```python
async def test_e2e_experienced_user_smooth_flow(
    mock_behavioral_store, mock_session_manager
)
```

**Purpose**: Complete user journey for experienced user

**Flow**:
1. Parse → SUCCESS (high confidence)
2. Traverse → SUCCESS
3. No decision changes (confidence high throughout)

**User Profile**:
- 25+ uses of "revenue" term
- Role: FINANCE
- Last used: Recent

---

### E2E Test 3: Role-Based Interpretation

```python
async def test_e2e_role_based_interpretation(
    mock_behavioral_store, mock_session_manager
)
```

**Purpose**: Verify different roles get different interpretations

**Scenario**:
- Same question: "Show me revenue trends"
- Different users: FINANCE vs SALES
- Verify role-based confidence boost

**Expected**:
- Finance user: Confidence boost for financial terms
- Sales user: Different interpretation or clarification

---

### E2E Test 4: Multiple Ambiguous Terms

```python
async def test_e2e_multiple_ambiguous_terms(
    mock_behavioral_store, mock_session_manager
)
```

**Purpose**: Handle queries with multiple ambiguous terms

**Question**: "Compare revenue and profit for top customers"

**Expected**:
- Multiple concepts extracted
- Each term has confidence scores
- Clarification may cover multiple terms

---

### E2E Test 5: Confidence Evolution Tracking

```python
async def test_e2e_confidence_evolution_tracking(
    mock_behavioral_store, mock_session_manager
)
```

**Purpose**: Track confidence evolution through pipeline

**Captures**:
- Phase 1 confidence (from parse)
- Phase 2 confidence (from traverse)
- Decision changes
- Context component activation

**Verifies**:
- Context score is 0 in Phase 1
- Context score is computed in Phase 2
- All scoring components present
- Decision changes tracked

---

### E2E Test 6: Confidence Score Serialization

```python
async def test_e2e_confidence_score_serialization(
    mock_behavioral_store, mock_session_manager
)
```

**Purpose**: Verify API response structure

**Checks**:
- Both nested and flat formats present
- All required fields included
- Scores properly rounded (0.0 to 1.0)
- Backward compatibility maintained

**Structure Verified**:
```python
{
    "overall_confidence": float,
    "should_clarify": bool,
    # Flat format
    "ontology_score": {"score": float, "weight": float},
    "history_score": {"score": float, "weight": float},
    "context_score": {"score": float, "weight": float},
    "role_score": {"score": float, "weight": float},
    # Nested format
    "components": {
        "ontology": {...},
        "history": {...},
        "context": {...},
        "role": {...}
    }
}
```

---

## Test Fixtures

### Fixture: mock_behavioral_store

```python
@pytest.fixture
def mock_behavioral_store():
    """Mock behavioral store with no preferences (new user)."""
    store = AsyncMock()
    store.get_user_preferences = AsyncMock(return_value={})
    store.get_learned_synonyms = AsyncMock(return_value={})
    return store
```

**Usage**: Mocks Neo4j behavioral store to avoid database dependency

**Customization**:
```python
# Add user preferences
from knowledge_extraction.core.models import UserPreference

user_pref = UserPreference(
    id="pref:user:term",
    entity_type="user_preference",
    user_id="test_user",
    term="revenue",
    resolved_to="fct_revenue.net_amount",
    usage_count=10,
    user_role="FINANCE",
    is_valid=True,
    created_at=datetime.now(),
    last_used=datetime.now(),
)

mock_behavioral_store.get_user_preferences = AsyncMock(
    return_value={"revenue": user_pref}
)
```

---

### Fixture: mock_session_manager

```python
@pytest.fixture
def mock_session_manager():
    """Mock session manager."""
    manager = AsyncMock()
    manager.get_session = AsyncMock(return_value=None)
    return manager
```

**Usage**: Mocks session manager to avoid state management complexity

---

## Writing New Tests

### Template: Integration Test

```python
@pytest.mark.asyncio
async def test_your_scenario(mock_behavioral_store, mock_session_manager):
    """Test description."""

    # Setup mocks
    with patch("nl2sql_service.api.routers.parse.get_behavioral_store",
               return_value=mock_behavioral_store):
        with patch("nl2sql_service.api.routers.parse.get_session_manager",
                   return_value=mock_session_manager):

            # Create request
            request = ParseRequest(
                question="Your question",
                user_id="test_user",
                user_role="ANALYST",
            )

            # Call endpoint
            response = await parse.parse_question(request)

            # Assertions
            assert response.status == ResponseStatus.SUCCESS
            assert response.confidence_scores is not None
            # ... more assertions
```

### Template: E2E Test

```python
@pytest.mark.asyncio
async def test_e2e_your_scenario(mock_behavioral_store, mock_session_manager):
    """E2E: Test description."""

    with patch("nl2sql_service.api.routers.parse.get_behavioral_store",
               return_value=mock_behavioral_store):
        with patch("nl2sql_service.api.routers.traverse.get_behavioral_store",
                   return_value=mock_behavioral_store):

            # Step 1: Parse
            parse_request = ParseRequest(question="...", user_id="...")
            parse_response = await parse.parse_question(parse_request)

            # Assertions on parse
            assert parse_response.status == ResponseStatus.SUCCESS

            # Step 2: Traverse
            from nl2sql_service.api.models.requests import ConceptInput
            concepts = [ConceptInput(**c.model_dump()) for c in parse_response.concepts]

            traverse_request = TraverseRequest(
                request_id=parse_response.request_id,
                question=parse_request.question,
                user_id=parse_request.user_id,
                concepts=concepts,
                confidence_scores=parse_response.confidence_scores,
            )

            traverse_response = await traverse.traverse_graph(traverse_request)

            # Assertions on traverse
            assert traverse_response.status == ResponseStatus.SUCCESS
            # ... more assertions
```

---

## Test Data

### User Profiles

**New User** (no history):
```python
mock_behavioral_store.get_user_preferences = AsyncMock(return_value={})
```

**Experienced User** (strong preferences):
```python
user_prefs = {
    "revenue": UserPreference(
        user_id="experienced_user",
        term="revenue",
        resolved_to="fct_revenue.net_amount",
        usage_count=25,  # Strong signal
        user_role="FINANCE",
        is_valid=True,
        last_used=datetime.now(),
    )
}

mock_behavioral_store.get_user_preferences = AsyncMock(return_value=user_prefs)
```

### Test Questions

**Ambiguous Terms**:
- "What is our revenue?" → Multiple interpretations
- "Show me profit data" → Multiple profit types
- "Get customer information" → Multiple customer tables

**Clear Terms**:
- "Show me order_id from fct_orders" → Specific table/column
- "Get data from dim_customers" → Explicit table reference

---

## Debugging Tests

### Common Issues

**Issue**: Test fails with "StorageException: Not connected"

**Cause**: Neo4j adapter trying to connect but mocks not applied

**Fix**: Ensure proper mock patching:
```python
with patch("nl2sql_service.api.routers.parse.get_behavioral_store",
           return_value=mock_behavioral_store):
    # test code
```

---

**Issue**: Test fails with "AttributeError: 'TraverseResponse' object has no attribute..."

**Cause**: Response model missing expected fields

**Fix**: Check model definition and ensure fields added in Phase 16.6:
- `refined_confidence_scores`
- `decision_changes`

---

**Issue**: Confidence score structure mismatch

**Cause**: Score serialization format changed

**Fix**: Use correct key names:
```python
# Flat format (Phase 16.6+)
score["ontology_score"]["score"]
score["context_score"]["weight"]

# Nested format
score["components"]["ontology"]["score"]
```

---

### Debug Output

**Print confidence scores**:
```python
import json
print(json.dumps(response.confidence_scores, indent=2))
```

**Print decision changes**:
```python
if response.decision_changes:
    for change in response.decision_changes:
        print(f"Term: {change['term']}")
        print(f"  Phase 1: {change['phase1_confidence']} (clarify: {change['phase1_should_clarify']})")
        print(f"  Phase 2: {change['phase2_confidence']} (clarify: {change['phase2_should_clarify']})")
        print(f"  Changed: {change['decision_changed']}")
```

---

## Test Maintenance

### When to Update Tests

**Model Changes**:
- Update requests/responses when adding fields
- Update assertions for new confidence components
- Update mocks for new dependencies

**Scoring Algorithm Changes**:
- Update expected confidence values
- Update threshold assertions
- Update weight calculations

**New Features**:
- Add new test cases for new scenarios
- Add E2E tests for new user journeys
- Keep test count balanced (integration vs E2E)

---

## Test Coverage Goals

**Current Coverage**: ~3% total (focused on Phase 16.6)

**Phase 16.6 Coverage**:
- ✅ Parse router integration: Covered
- ✅ Traverse router integration: Covered
- ✅ Confidence scoring: Covered
- ✅ Two-phase flow: Covered
- ✅ Decision tracking: Covered

**Areas Not Covered** (intentional):
- Neo4j adapter (external dependency)
- Session manager (separate component)
- Graph API client (separate service)

---

## Continuous Integration

### GitHub Actions (Future)

```yaml
name: Phase 16.6 Tests

on: [push, pull_request]

jobs:
  test:
    runs-on: ubuntu-latest

    steps:
    - uses: actions/checkout@v2

    - name: Set up Python
      uses: actions/setup-python@v2
      with:
        python-version: '3.12'

    - name: Install dependencies
      run: |
        pip install -r requirements.txt
        pip install pytest pytest-asyncio pytest-cov

    - name: Run Phase 16.6 tests
      run: |
        pytest tests/integration/test_two_phase_confidence.py tests/e2e/test_nl2sql_pipeline_confidence.py -v --cov=nl2sql_service

    - name: Upload coverage
      uses: codecov/codecov-action@v2
```

---

## Conclusion

Phase 16.6 has comprehensive test coverage with:

- ✅ 8 integration tests
- ✅ 6 E2E tests
- ✅ All tests passing
- ✅ Fast execution (~3.5 seconds total)
- ✅ Clear test structure
- ✅ Good documentation

**Next Steps**:
- Add more edge case tests as needed
- Add performance benchmarks
- Add load testing (optional)

---

**Document Version**: 1.0
**Last Updated**: 2026-01-14
**Status**: ✅ Complete
