# NL2SQL Test Scenarios

Comprehensive test suite with **70 test scenarios** for validating NL2SQL disambiguation, synonym resolution, role-based defaults, preference memory, and cross-domain joins.

## Overview

This test suite validates all aspects of the NL2SQL disambiguation system, from basic term resolution to complex multi-domain queries with temporal logic.

## Test Categories

### 1. Disambiguation Scenarios (20 tests)
Tests for identifying and clarifying ambiguous business terms.

**Categories:**
- Financial terms (5): revenue, cost, margin, profit, burn
- Customer terms (5): customer, active, churn, retention, new
- Product terms (3): usage, adoption, engagement
- Temporal terms (3): quarter, month, year, last, current
- Multi-term ambiguity (4): Complex queries with multiple ambiguous terms

**File:** `disambiguation.py`

**Example:**
```python
REVENUE_NO_QUALIFIER = DisambiguationScenario(
    id="revenue_no_qualifier",
    query="What was our revenue last quarter?",
    ambiguous_terms=["revenue", "quarter"],
    expected_behavior=ExpectedBehavior.CLARIFY_BOTH,
    clarification_options=["Gross Revenue", "Net Revenue", "MRR", "ARR", "Recognized Revenue"]
)
```

### 2. Synonym Resolution Tests (15 tests)
Tests for synonym matching across multiple resolution methods.

**Methods:**
- Explicit synonyms (3): sales→revenue, clients→customers
- Stemming/lemmatization (2): customers→customer, revenues→revenue
- Abbreviations (4): ARR, MRR, CAC, LTV
- Business jargon (2): top line→revenue, burn rate→cash burn
- LLM semantic matching (2): "how much did we make"→revenue
- Multi-word concepts (2): "customers who cancelled"→churned_customers

**File:** `synonyms.py`

**Example:**
```python
ARR_ABBREVIATION = SynonymTest(
    id="arr_abbreviation",
    input_text="What's our ARR?",
    synonym="ARR",
    resolves_to="annual_recurring_revenue",
    method=SynonymMethod.ABBREVIATION,
    confidence=0.98
)
```

### 3. Role-Based Default Tests (10 tests)
Tests for role-specific default interpretations.

**Roles:**
- Finance (3): Recognized revenue, fiscal quarters, net margin
- Sales (3): ARR, organizations, calendar quarters
- Product (2): Recent logins, feature adoption
- Operations (2): Open tickets, first response time

**File:** `role_based.py`

**Example:**
```python
FINANCE_REVENUE_DEFAULTS = RoleBasedTest(
    id="finance_revenue_defaults",
    user_role="FINANCE",
    query="Show me revenue by quarter",
    default_interpretations={
        "revenue": "recognized_revenue",  # Finance uses GAAP
        "quarter": "fiscal_quarter"  # Finance uses fiscal calendar
    }
)
```

### 4. Preference Memory Tests (10 tests)
Tests for user preference storage, reuse, and invalidation.

**Scenarios:**
- Basic storage (2): Same-session preference reuse
- Invalidation (2): SQL corrections, interpretation changes
- Cross-session (2): Preference persistence, high-usage confidence
- Role change (1): Preferences invalidated on role change
- Confidence decay (1): Old preferences expire
- Schema drift (1): Schema changes invalidate preferences
- Context resolution (1): Previous queries inform current

**File:** `memory.py`

**Example:**
```python
USER_CORRECTS_SQL = MemoryTest(
    id="user_corrects_sql",
    scenario="user_corrects_sql",
    system_uses="fct_revenue.gross_amount",
    user_edits_to="fct_net_revenue.net_amount",  # User changes to net!
    expected_action="INVALIDATE_PREFERENCE",
    next_query="What's Q2 revenue?",
    expected_behavior=ExpectedBehavior.RE_ASK
)
```

### 5. Cross-Domain Join Tests (10 tests)
Tests for discovering and executing joins across data domains.

**Domain Combinations:**
- Finance + Customer (3): Revenue by segment, ARR by cohort, churn by MRR
- Finance + Product (2): Revenue by product, ARR by plan tier
- Customer + Product (2): Churn by usage, adoption by segment
- Multi-domain (2): 3-4 domain joins
- Ambiguous paths (1): Multiple valid join paths

**File:** `cross_domain.py`

**Example:**
```python
REVENUE_BY_SEGMENT = CrossDomainTest(
    id="revenue_by_segment",
    query="Show me revenue by customer segment",
    domains=["FINANCE", "CUSTOMER"],
    entities_needed=["fct_revenue", "dim_customers"],
    join_paths_found=[
        JoinPath(
            path="fct_revenue.customer_id = dim_customers.customer_id",
            hops=1,
            confidence=0.95,
            reason="Direct foreign key relationship"
        )
    ]
)
```

### 6. Type 2 SCD / Temporal Tests (5 tests)
Tests for point-in-time queries using Type 2 Slowly Changing Dimensions.

**Use Cases:**
- Point-in-time queries (2): Segment/plan distribution at specific date
- Current vs historical (1): Customers who upgraded
- Revenue attribution (2): Historical attribute attribution

**File:** `temporal.py`

**Example:**
```python
SEGMENT_DISTRIBUTION_Q1_2024 = Type2SCDTest(
    id="segment_distribution_q1_2024",
    query="What was customer segment distribution in Q1 2024?",
    uses_type2=True,
    entity="dim_customers",
    join_condition="m.month_date BETWEEN c.valid_from AND c.valid_to",
    reason="Customer segments change over time, need historical value"
)
```

## Usage

### Running All Tests
```python
from tests.fixtures.test_scenarios import (
    DISAMBIGUATION_SCENARIOS,
    SYNONYM_TESTS,
    ROLE_TESTS,
    MEMORY_TESTS,
    CROSS_DOMAIN_TESTS,
    TYPE2_SCD_TESTS
)

# Run disambiguation tests
for scenario in DISAMBIGUATION_SCENARIOS:
    result = run_disambiguation_test(scenario)
    assert result.passed, f"Test {scenario.id} failed"

# Run synonym tests
for test in SYNONYM_TESTS:
    result = run_synonym_test(test)
    assert result.passed, f"Test {test.id} failed"

# ... etc
```

### Running Specific Category
```python
from tests.fixtures.test_scenarios import DISAMBIGUATION_SCENARIOS

# Run only financial disambiguation tests
financial_tests = [s for s in DISAMBIGUATION_SCENARIOS if "financial" in s.tags]
for scenario in financial_tests:
    result = run_disambiguation_test(scenario)
```

### Filtering by Tag
```python
# Get all multi-term ambiguity tests
multi_term_tests = [
    s for s in DISAMBIGUATION_SCENARIOS
    if "multi-term-ambiguity" in s.tags
]
```

## Test Statistics

| Category | Count | File |
|----------|-------|------|
| Disambiguation | 20 | `disambiguation.py` |
| Synonym Resolution | 15 | `synonyms.py` |
| Role-Based Defaults | 10 | `role_based.py` |
| Preference Memory | 10 | `memory.py` |
| Cross-Domain Joins | 10 | `cross_domain.py` |
| Type 2 SCD Temporal | 5 | `temporal.py` |
| **Total** | **70** | |

## Integration with NL2SQL Pipeline

These test scenarios are designed to integrate with the NL2SQL service pipeline:

1. **Parse** → Identify ambiguous terms (disambiguation tests)
2. **Synonym Resolution** → Match user terms to ontology (synonym tests)
3. **Role Context** → Apply role-based defaults (role tests)
4. **Memory Check** → Use stored preferences (memory tests)
5. **Graph Traversal** → Find join paths (cross-domain tests)
6. **Temporal Logic** → Handle Type 2 SCDs (temporal tests)

## Related Documentation

- **Ontology Definitions:** `tests/fixtures/ontology/`
- **dbt Test Project:** `tests/fixtures/dbt/modern_saas_analytics/`
- **Full Specification:** `docs/tdd/PHASE_16_RICH_TEST_DATASET_SPEC.md`

## Example Test Execution

```python
# Example: Test disambiguation with role defaults
scenario = REVENUE_NO_QUALIFIER
context = QueryContext(user_role="FINANCE")

# System should clarify revenue type
result = disambiguator.identify_ambiguous_terms(
    query=scenario.query,
    context=context
)

assert "revenue" in result.ambiguous_terms
assert "quarter" in result.ambiguous_terms
assert result.needs_clarification == True

# Finance user gets Recognized Revenue as default option
assert result.default_for_role["revenue"] == "recognized_revenue"
```

## Coverage

This test suite provides comprehensive coverage of:

- ✅ **30 ambiguous business terms** from ontology
- ✅ **102 synonym mappings** (explicit, abbreviations, jargon, LLM)
- ✅ **116 role-based defaults** (4 departments × 29+ terms)
- ✅ **5 different disambiguation behaviors** (clarify, proceed, best-guess, etc.)
- ✅ **10+ preference invalidation triggers**
- ✅ **Multiple domain combinations** (2-4 domains)
- ✅ **Type 2 SCD temporal queries**

## Success Criteria

Tests pass when:
1. **Disambiguation:** Correct ambiguous terms identified, appropriate clarification triggered
2. **Synonyms:** Terms correctly resolved with expected confidence
3. **Role Defaults:** Role-appropriate defaults applied
4. **Memory:** Preferences stored, reused, and invalidated correctly
5. **Joins:** Correct join paths discovered with confidence scores
6. **Temporal:** Type 2 SCD joins produce historically accurate results

## Next Steps

After implementing test execution framework:
1. Phase 16.4: Confidence Scoring Implementation
2. Phase 16.5: Integration & End-to-End Testing
3. Connect to actual NL2SQL service pipeline
4. Validate against real BigQuery execution
