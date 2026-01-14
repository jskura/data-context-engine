"""
Preference Memory Test Cases (10 tests)

Tests for user preference storage, reuse, and invalidation.
"""

from tests.fixtures.test_scenarios.models import (
    MemoryTest,
    ExpectedBehavior,
)


# Basic Preference Storage (2 tests)

USER_CLARIFIES_REVENUE = MemoryTest(
    id="user_clarifies_revenue",
    scenario="user_clarifies_revenue",
    description="User clarifies revenue once, system remembers for same session",
    session_id="sess_001",
    user_id="user_123",
    query_1="What was our revenue last quarter?",
    clarification="Gross Revenue",
    query_2="Show me revenue by region",  # Same session
    expected_behavior=ExpectedBehavior.USE_PREFERENCE,
    ui_shows="Using your preference: Gross Revenue [Change]",
    tags=["preference", "same_session"]
)

USER_CLARIFIES_CUSTOMER = MemoryTest(
    id="user_clarifies_customer",
    scenario="user_clarifies_customer",
    description="User clarifies customer definition, remembered within session",
    session_id="sess_002",
    user_id="user_456",
    query_1="How many customers do we have?",
    clarification="Organizations",
    query_2="Show me customer growth",
    expected_behavior=ExpectedBehavior.USE_PREFERENCE,
    ui_shows="Using your preference: Organizations [Change]",
    tags=["preference", "same_session"]
)


# Preference Expiration on Correction (2 tests)

USER_CORRECTS_SQL = MemoryTest(
    id="user_corrects_sql",
    scenario="user_corrects_sql",
    description="User edits generated SQL, invalidating the preference",
    session_id="sess_003",
    user_id="user_123",
    query_1="Show me revenue",
    clarification="Gross Revenue",
    system_uses="fct_revenue.gross_amount",
    user_edits_to="fct_net_revenue.net_amount",  # User changes to net!
    expected_action="INVALIDATE_PREFERENCE",
    next_query="What's Q2 revenue?",
    expected_behavior=ExpectedBehavior.RE_ASK,
    ui_shows="What type of revenue? (Previous preference was updated based on your edit)",
    tags=["preference", "invalidation", "sql_correction"]
)

USER_CHANGES_INTERPRETATION = MemoryTest(
    id="user_changes_interpretation",
    scenario="user_changes_interpretation",
    description="User selects different interpretation, invalidating previous preference",
    session_id="sess_004",
    user_id="user_789",
    query_1="Show churn rate",
    clarification="Logo Churn",
    query_2="Actually show me revenue churn",  # Different churn!
    clarification="Revenue Churn",
    expected_action="INVALIDATE_PREFERENCE",
    expected_behavior=ExpectedBehavior.USE_PREFERENCE,  # New preference
    tags=["preference", "change"]
)


# Preference Across Sessions (2 tests)

PREFERENCE_PERSISTS = MemoryTest(
    id="preference_persists",
    scenario="preference_persists",
    description="Preference persists across different sessions",
    session_id="sess_005",
    session_2_id="sess_006",  # Different session
    user_id="user_123",
    query_1="Show revenue",
    clarification="Gross Revenue",
    query_2="What's our revenue?",  # Different day
    expected_behavior=ExpectedBehavior.USE_PREFERENCE,
    ui_shows="Using your preference: Gross Revenue [Change]",
    tags=["preference", "cross_session"]
)

PREFERENCE_WITH_HIGH_USAGE = MemoryTest(
    id="preference_with_high_usage",
    scenario="preference_with_high_usage",
    description="Frequently used preference has high confidence",
    session_id="sess_007",
    user_id="user_999",
    query_1="Show ARR",  # Already has preference from 20 previous queries
    preference_usage_count=20,
    calculated_confidence=0.95,  # High confidence from frequent use
    expected_behavior=ExpectedBehavior.USE_PREFERENCE,
    tags=["preference", "confidence", "high_usage"]
)


# Role Change Invalidates Preferences (1 test)

ROLE_CHANGE = MemoryTest(
    id="role_change",
    scenario="role_change",
    description="User's role change invalidates preferences",
    session_id="sess_008",
    user_id="user_123",
    initial_role="SALES",
    role_changes_to="FINANCE",
    initial_preference="revenue = ARR",
    next_query="Show revenue",
    expected_behavior=ExpectedBehavior.RE_ASK,
    ui_shows="Your role changed to Finance. Which revenue metric? (Finance typically uses Recognized Revenue)",
    tags=["preference", "role_change", "invalidation"]
)


# Confidence Decay (1 test)

OLD_PREFERENCE_LOW_CONFIDENCE = MemoryTest(
    id="old_preference_low_confidence",
    scenario="old_preference_low_confidence",
    description="Old unused preference has decayed confidence",
    session_id="sess_009",
    user_id="user_456",
    preference_age="90 days",
    preference_usage_count=0,  # Not used in 90 days
    calculated_confidence=0.28,  # Below 0.40 threshold
    next_query="Show revenue",
    expected_behavior=ExpectedBehavior.RE_ASK,
    ui_shows="Which type of revenue? (It's been a while since you specified this)",
    tags=["preference", "decay", "expiration"]
)


# Schema Change Invalidates (1 test)

SCHEMA_DRIFT = MemoryTest(
    id="schema_drift",
    scenario="schema_drift",
    description="Schema changes invalidate ontology-based preferences",
    session_id="sess_010",
    user_id="user_789",
    query_1="Show customer LTV",
    clarification="Predicted LTV",
    system_uses="fct_customer_ltv.predicted_ltv",
    # Later: fct_customer_ltv table renamed to fct_ltv_predictions
    next_query="Show customer LTV again",
    expected_action="INVALIDATE_PREFERENCE",
    expected_behavior=ExpectedBehavior.RE_ASK,
    ui_shows="The data model changed. Which LTV calculation?",
    tags=["preference", "schema_drift", "invalidation"]
)


# Ambiguity Resolved by Context (1 test)

CONTEXT_RESOLVES_AMBIGUITY = MemoryTest(
    id="context_resolves_ambiguity",
    scenario="context_resolves_ambiguity",
    description="Previous query context helps resolve current ambiguity",
    session_id="sess_011",
    user_id="user_555",
    query_1="Show me ARR by customer segment",  # ARR is specific
    query_2="Now show me revenue trend",  # "revenue" can use ARR from context
    expected_behavior=ExpectedBehavior.USE_PREFERENCE,
    ui_shows="Using ARR (from your previous query) [Change]",
    tags=["preference", "context", "carryover"]
)


# All memory tests
MEMORY_TESTS = [
    # Basic storage (2)
    USER_CLARIFIES_REVENUE,
    USER_CLARIFIES_CUSTOMER,

    # Invalidation (2)
    USER_CORRECTS_SQL,
    USER_CHANGES_INTERPRETATION,

    # Cross-session (2)
    PREFERENCE_PERSISTS,
    PREFERENCE_WITH_HIGH_USAGE,

    # Role change (1)
    ROLE_CHANGE,

    # Decay (1)
    OLD_PREFERENCE_LOW_CONFIDENCE,

    # Schema drift (1)
    SCHEMA_DRIFT,

    # Context resolution (1)
    CONTEXT_RESOLVES_AMBIGUITY,
]

# Statistics
MEMORY_STATS = {
    "total": len(MEMORY_TESTS),
    "by_scenario": {
        "basic_storage": 2,
        "invalidation": 2,
        "cross_session": 2,
        "role_change": 1,
        "confidence_decay": 1,
        "schema_drift": 1,
        "context_resolution": 1,
    },
    "invalidation_triggers": {
        "sql_correction": 1,
        "role_change": 1,
        "schema_drift": 1,
        "confidence_decay": 1,
    }
}
