# Confidence Scoring System

4-component confidence scoring algorithm for NL2SQL disambiguation decisions.

## Overview

The confidence scoring system determines whether to proceed with automatic interpretation or ask the user for clarification. It combines 4 weighted components to calculate overall confidence:

```
Confidence = (Ontology × 0.4) + (History × 0.3) + (Context × 0.2) + (Role × 0.1)

Threshold: ≥ 0.60 → Proceed without clarification
           < 0.60 → Ask for clarification
```

## Components

### 1. Ontology Match Scorer (40% weight)

**Purpose:** Score how well a term matches the ontology

**File:** `ontology_scorer.py`

**Matching Strategies:**
1. **Exact match** (1.0) - Direct match in ontology
2. **Synonym match** (0.95) - Matches known synonym
3. **Stemming match** (0.85) - Stemmed/lemmatized match
4. **Fuzzy match** (0.70-0.85) - String similarity > 80%
5. **LLM semantic match** (0.60-0.95) - Semantic similarity via LLM

**Example:**
```python
from tests.fixtures.confidence_scoring import OntologyMatchScorer

scorer = OntologyMatchScorer(ontology, llm_client)
score = scorer.score("revenue", context)

# score.score = 1.0 (exact match)
# score.details["best_match"] = "revenue"
# score.details["interpretations"] = ["gross_revenue", "net_revenue", "arr", "mrr"]
```

### 2. User History Scorer (30% weight)

**Purpose:** Score based on user's past clarifications and preferences

**File:** `history_scorer.py`

**Confidence Calculation:**
```
Base = 0.95 (strong preference baseline)
- Recency decay: -0.05 per month since last use
+ Usage boost: +0.02 per usage (max +0.10)
+ Role match bonus: +0.05 if created in same role
Final = clamp(Base + adjustments, 0.30, 1.0)
```

**Example:**
```python
from tests.fixtures.confidence_scoring import UserHistoryScorer

scorer = UserHistoryScorer(preferences)
score = scorer.score("revenue", context)

# If user previously chose "net_revenue":
# score.score = 0.85-0.95 (depending on recency and usage)
# score.details["resolved_to"] = "net_revenue"
# score.details["usage_count"] = 5
```

**Preference Storage:**
```python
# Store user's clarification
scorer.store_preference(
    user_id="user_123",
    term="revenue",
    resolved_to="net_revenue",
    user_role="FINANCE"
)

# Invalidate preference (e.g., after SQL correction)
scorer.invalidate_preference(user_id="user_123", term="revenue")
```

### 3. Contextual Fit Scorer (20% weight)

**Purpose:** Score how well query context helps resolve ambiguity

**File:** `context_scorer.py`

**Context Signals:**
1. **Referenced tables** (+0.40) - Query explicitly references related tables
2. **Active filters** (+0.20) - Filters imply specific interpretation
3. **Previous queries** (+0.15) - Session history provides hints
4. **Query structure** (+0.15) - Syntax patterns suggest interpretation

**Example:**
```python
from tests.fixtures.confidence_scoring import ContextualFitScorer

scorer = ContextualFitScorer(ontology)
score = scorer.score("revenue", context)

# If query references "fct_mrr" table:
# score.score = 0.40 (strong table signal)
# score.explanation = "Query references fct_mrr"

# If query has "subscription_id" filter:
# score.score = 0.60 (table + filter signals)
# score.explanation = "Query references fct_mrr; subscription filter suggests MRR/ARR"
```

### 4. Role Default Scorer (10% weight)

**Purpose:** Score based on user's role and role-specific defaults

**File:** `role_scorer.py`

**Confidence Levels:**
- **0.75**: Explicit default defined for role
- **0.40**: Inferred from related role defaults
- **0.0**: No role-specific guidance

**Example:**
```python
from tests.fixtures.confidence_scoring import RoleDefaultScorer

scorer = RoleDefaultScorer(ontology)
score = scorer.score("revenue", context)

# For FINANCE role:
# score.score = 0.75
# score.details["default_interpretation"] = "recognized_revenue"
# score.explanation = "FINANCE role defaults to recognized_revenue"

# For SALES role:
# score.score = 0.75
# score.details["default_interpretation"] = "arr"
# score.explanation = "SALES role defaults to arr"
```

## Main Scorer

**File:** `scorer.py`

**Class:** `ConfidenceScorer`

### Usage

```python
from tests.fixtures.confidence_scoring import ConfidenceScorer, QueryContext

# Initialize with dependencies
scorer = ConfidenceScorer(
    ontology=ontology,
    preferences=user_preferences,
    llm_client=gemini_client
)

# Create query context
context = QueryContext(
    query="What was our revenue last quarter?",
    user_id="user_123",
    user_role="FINANCE",
    referenced_tables=["fct_revenue"],
    previous_queries=["Show me MRR trends"]
)

# Score a term
confidence = scorer.score_term("revenue", context, threshold=0.60)

# Check result
if confidence.should_clarify:
    # Ask for clarification
    print(confidence.explanation)
    # → "revenue is ambiguous (confidence: 45%). Please clarify which interpretation you mean."
else:
    # Proceed with best interpretation
    print(f"Using {confidence.best_interpretation}")
    # → "Using net_revenue for 'revenue' (confidence: 85%, based on your preference)"
```

### Scoring Multiple Terms

```python
# Score multiple terms in a query
terms = ["revenue", "quarter", "customer"]
scores = scorer.score_multiple_terms(terms, context)

for term, confidence in scores.items():
    if confidence.should_clarify:
        print(f"Need clarification for: {term}")
```

### Component Breakdown

```python
confidence = scorer.score_term("revenue", context)

# Overall confidence
print(f"Overall: {confidence.overall_confidence:.2f}")  # 0.72

# Component scores
print(f"Ontology: {confidence.ontology_score.score:.2f} (weight: 0.4)")  # 1.0
print(f"History:  {confidence.history_score.score:.2f} (weight: 0.3)")   # 0.85
print(f"Context:  {confidence.context_score.score:.2f} (weight: 0.2)")   # 0.40
print(f"Role:     {confidence.role_score.score:.2f} (weight: 0.1)")      # 0.75

# Weighted contributions
print(f"Ontology contribution: {confidence.ontology_score.weighted_score:.2f}")  # 0.40
print(f"History contribution:  {confidence.history_score.weighted_score:.2f}")   # 0.26
print(f"Context contribution:  {confidence.context_score.weighted_score:.2f}")   # 0.08
print(f"Role contribution:     {confidence.role_score.weighted_score:.2f}")      # 0.08
print(f"Total:                 {confidence.overall_confidence:.2f}")             # 0.82
```

## Data Models

**File:** `models.py`

### ConfidenceScore

Complete confidence score for a term disambiguation.

```python
@dataclass
class ConfidenceScore:
    term: str
    overall_confidence: float  # 0.0 to 1.0
    threshold: float  # Threshold used (typically 0.60)
    should_clarify: bool  # True if confidence < threshold

    # Component scores
    ontology_score: ComponentScore
    history_score: ComponentScore
    context_score: ComponentScore
    role_score: ComponentScore

    # Best interpretation (if confidence >= threshold)
    best_interpretation: Optional[str] = None
    interpretation_confidence: float = 0.0

    # Alternative interpretations
    alternatives: List[Dict] = field(default_factory=list)

    # Explanation for user
    explanation: str = ""
```

### ComponentScore

Score from one component of the confidence algorithm.

```python
@dataclass
class ComponentScore:
    component: str  # "ontology", "history", "context", "role"
    score: float  # 0.0 to 1.0
    weight: float  # Component weight in overall score
    weighted_score: float  # score * weight
    explanation: str  # Human-readable explanation
    details: Dict = field(default_factory=dict)  # Additional details
```

### QueryContext

Context for a query (user, role, session, etc.).

```python
@dataclass
class QueryContext:
    query: str
    user_id: Optional[str] = None
    session_id: Optional[str] = None
    user_role: Optional[str] = None  # FINANCE, SALES, PRODUCT, OPERATIONS
    previous_queries: List[str] = field(default_factory=list)
    active_filters: Dict = field(default_factory=dict)
    referenced_tables: List[str] = field(default_factory=list)
    timestamp: Optional[str] = None
```

## Example Scenarios

### Scenario 1: High Confidence (No Clarification)

```python
# User: Finance analyst who frequently uses "net_revenue"
context = QueryContext(
    query="What was revenue last quarter?",
    user_id="finance_user_001",
    user_role="FINANCE",
    referenced_tables=["fct_net_revenue"],
    previous_queries=["Show me net revenue trends"]
)

confidence = scorer.score_term("revenue", context)

# Component scores:
# - Ontology: 1.0 (exact match)
# - History: 0.90 (user preference for "net_revenue")
# - Context: 0.40 (table reference)
# - Role: 0.75 (Finance defaults to recognized_revenue)
#
# Overall: (1.0 × 0.4) + (0.90 × 0.3) + (0.40 × 0.2) + (0.75 × 0.1) = 0.78
# → Proceed with "net_revenue" (based on user preference)
```

### Scenario 2: Low Confidence (Ask for Clarification)

```python
# User: New user with no history, ambiguous context
context = QueryContext(
    query="Show me revenue",  # Vague query
    user_id="new_user_001",
    user_role=None,  # Role unknown
    referenced_tables=[],  # No table hints
    previous_queries=[]  # No history
)

confidence = scorer.score_term("revenue", context)

# Component scores:
# - Ontology: 1.0 (exact match, but multiple interpretations)
# - History: 0.0 (no user preference)
# - Context: 0.0 (no contextual clues)
# - Role: 0.0 (no role information)
#
# Overall: (1.0 × 0.4) + (0.0 × 0.3) + (0.0 × 0.2) + (0.0 × 0.1) = 0.40
# → Ask for clarification
```

### Scenario 3: Medium Confidence (Role Default Helps)

```python
# User: Sales rep with no history, but strong role default
context = QueryContext(
    query="What's our revenue?",
    user_id="sales_user_001",
    user_role="SALES",
    referenced_tables=[],
    previous_queries=[]
)

confidence = scorer.score_term("revenue", context)

# Component scores:
# - Ontology: 1.0 (exact match)
# - History: 0.0 (no user preference)
# - Context: 0.0 (no contextual clues)
# - Role: 0.75 (SALES defaults to "arr")
#
# Overall: (1.0 × 0.4) + (0.0 × 0.3) + (0.0 × 0.2) + (0.75 × 0.1) = 0.48
# → Still below threshold, ask for clarification
# (But show "arr" as recommended option for SALES role)
```

## Threshold Tuning

The default threshold is 0.60, but can be adjusted:

```python
# Conservative (more clarifications)
confidence = scorer.score_term("revenue", context, threshold=0.80)

# Balanced (default)
confidence = scorer.score_term("revenue", context, threshold=0.60)

# Aggressive (fewer clarifications)
confidence = scorer.score_term("revenue", context, threshold=0.40)
```

**Recommended Thresholds:**
- **0.80 (STRICT)**: Conservative, more clarifications
- **0.60 (BALANCED)**: Default, good balance
- **0.40 (RELAXED)**: Aggressive, fewer clarifications

## Integration with NL2SQL Pipeline

```python
from tests.fixtures.confidence_scoring import ConfidenceScorer, QueryContext

# In NL2SQL pipeline (parse step)
def parse_query(query, user_id, user_role):
    # Extract terms
    terms = extract_terms(query)

    # Create context
    context = QueryContext(
        query=query,
        user_id=user_id,
        user_role=user_role
    )

    # Score all terms
    clarifications_needed = []

    for term in terms:
        confidence = scorer.score_term(term, context)

        if confidence.should_clarify:
            clarifications_needed.append({
                "term": term,
                "confidence": confidence.overall_confidence,
                "options": confidence.alternatives,
                "explanation": confidence.explanation
            })

    if clarifications_needed:
        return {"status": "CLARIFY", "terms": clarifications_needed}
    else:
        return {"status": "PROCEED", "interpretations": {...}}
```

## Testing

See `tests/fixtures/test_scenarios/` for comprehensive test scenarios that exercise the confidence scoring system.

**Test Categories:**
- Disambiguation scenarios (20 tests)
- Synonym resolution (15 tests)
- Role-based defaults (10 tests)
- Preference memory (10 tests)
- Cross-domain joins (10 tests)
- Type 2 SCD temporal (5 tests)

## Related Documentation

- **Ontology:** `tests/fixtures/ontology/` - Business term definitions
- **Test Scenarios:** `tests/fixtures/test_scenarios/` - 70 test scenarios
- **dbt Project:** `tests/fixtures/dbt/modern_saas_analytics/` - Test data models
- **Phase 16 Spec:** `docs/tdd/PHASE_16_RICH_TEST_DATASET_SPEC.md` - Complete specification
