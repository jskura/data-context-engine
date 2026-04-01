"""Data models for the Context Package Assembly evaluation framework.

Contains enums, dataclasses for question specifications, and Pydantic models
for evaluation results and reports.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field

from knowledge_extraction.eval.models import PersonaRole


# ---------------------------------------------------------------------------
# 4.1 Enums
# ---------------------------------------------------------------------------


class ContextEvalCategory(str, Enum):
    """Categories for context package evaluation questions."""

    SINGLE_METRIC_LOOKUP = "single_metric_lookup"
    DIMENSION_JOINS = "dimension_joins"
    CROSS_SYSTEM_ANALYSIS = "cross_system_analysis"
    REVENUE_DISAMBIGUATION = "revenue_disambiguation"
    ROLE_PERSONALIZATION = "role_personalization"
    TEMPORAL_REASONING = "temporal_reasoning"
    SEMANTIC_LAYER = "semantic_layer"
    DEFINITION_AMBIGUITY = "definition_ambiguity"


class Difficulty(str, Enum):
    """Question difficulty levels."""

    EASY = "easy"
    MEDIUM = "medium"
    HARD = "hard"
    EXPERT = "expert"


class FeasibilityScore(str, Enum):
    """End-to-end feasibility test outcomes."""

    FULLY_FEASIBLE = "fully_feasible"
    PARTIALLY_FEASIBLE = "partially_feasible"
    NOT_FEASIBLE = "not_feasible"


# ---------------------------------------------------------------------------
# 4.2 Question Specification Models
# ---------------------------------------------------------------------------


@dataclass
class ExpectedConcept:
    """A business concept expected to be extracted."""

    text: str  # e.g., "mrr"
    type: str  # metric | dimension | entity | filter | temporal
    required: bool = True  # False = bonus if found, not penalized if missed


@dataclass
class ExpectedTables:
    """Three-tier table expectations for nuanced scoring."""

    primary: list[str] = field(default_factory=list)  # Must be selected
    acceptable: list[str] = field(default_factory=list)  # Also correct
    unacceptable: list[str] = field(default_factory=list)  # Should NOT be selected


@dataclass
class ExpectedColumns:
    """Per-table column expectations."""

    required: list[str] = field(default_factory=list)  # Must be marked relevant
    expected: list[str] = field(default_factory=list)  # Should be marked relevant
    irrelevant: list[str] = field(default_factory=list)  # Should NOT be marked relevant


@dataclass
class ExpectedJoin:
    """An expected join path between tables."""

    from_table: str
    to_table: str
    join_keys: list[str] = field(default_factory=list)  # e.g., ["customer_id = customer_id"]
    required: bool = True


@dataclass
class ExpectedSemantic:
    """Expected semantic layer matches."""

    metric_match: list[str] = field(default_factory=list)  # Semantic metric names
    saved_query_match: Optional[str] = None  # Saved query name
    glossary_terms: list[str] = field(default_factory=list)  # Business glossary terms


@dataclass
class DisambiguationExpectation:
    """Disambiguation behavior expectations."""

    should_detect: bool = False
    ambiguous_terms: list[str] = field(default_factory=list)
    min_alternatives: int = 0


@dataclass
class ConfidenceExpectation:
    """Expected confidence range."""

    min: float = 0.0
    max: float = 1.0


@dataclass
class RoleOverride:
    """Role-specific expected answer overrides."""

    expected_tables: Optional[ExpectedTables] = None
    expected_concepts: list[ExpectedConcept] = field(default_factory=list)
    expected_columns: dict[str, ExpectedColumns] = field(default_factory=dict)
    expected_confidence: Optional[ConfidenceExpectation] = None


@dataclass
class ContextEvalQuestion:
    """A single context package evaluation question with expected answers."""

    id: str  # CPE-01
    text: str  # Natural language question
    category: ContextEvalCategory
    difficulty: Difficulty

    # Expected outputs
    expected_concepts: list[ExpectedConcept] = field(default_factory=list)
    expected_tables: ExpectedTables = field(default_factory=ExpectedTables)
    expected_columns: dict[str, ExpectedColumns] = field(default_factory=dict)  # keyed by table name
    expected_joins: list[ExpectedJoin] = field(default_factory=list)
    expected_semantic: ExpectedSemantic = field(default_factory=ExpectedSemantic)
    disambiguation: DisambiguationExpectation = field(default_factory=DisambiguationExpectation)
    expected_confidence: ConfidenceExpectation = field(default_factory=ConfidenceExpectation)

    # Role-specific overrides (only for role-dependent questions)
    role_overrides: dict[str, RoleOverride] = field(default_factory=dict)  # keyed by PersonaRole value

    # Constraints
    latency_sla_ms: int = 5000
    expected_warnings_min: int = 0

    # Reference SQL for E2E feasibility test
    reference_sql: Optional[str] = None

    # Tags for filtering
    tags: list[str] = field(default_factory=list)
    source_systems: list[str] = field(default_factory=list)

    def get_expectations_for_role(
        self, role: str
    ) -> tuple[ExpectedTables, list[ExpectedConcept], dict[str, ExpectedColumns], ConfidenceExpectation]:
        """Return role-specific expectations, merging with defaults.

        Concepts are merged (defaults + role-specific) so that role overrides
        add additional expectations rather than replacing the base ones.
        Tables, columns, and confidence use the override if present, else default.
        """
        override = self.role_overrides.get(role)
        if override is None:
            return (
                self.expected_tables,
                self.expected_concepts,
                self.expected_columns,
                self.expected_confidence,
            )
        # Merge concepts: role-specific first, then defaults (deduplicated by text)
        if override.expected_concepts:
            merged_concepts = list(override.expected_concepts)
            existing_texts = {c.text.lower() for c in merged_concepts}
            for c in self.expected_concepts:
                if c.text.lower() not in existing_texts:
                    merged_concepts.append(c)
        else:
            merged_concepts = list(self.expected_concepts)
        return (
            override.expected_tables or self.expected_tables,
            merged_concepts,
            override.expected_columns or self.expected_columns,
            override.expected_confidence or self.expected_confidence,
        )


# ---------------------------------------------------------------------------
# 4.3 Result Models
# ---------------------------------------------------------------------------


class DimensionScores(BaseModel):
    """Scores for a single evaluation dimension."""

    precision: float = 0.0
    recall: float = 0.0
    f1: float = 0.0


class DeterministicScores(BaseModel):
    """All deterministic evaluation scores for a single run."""

    concept_extraction: DimensionScores = Field(default_factory=DimensionScores)
    table_selection: DimensionScores = Field(default_factory=DimensionScores)
    column_relevance: DimensionScores = Field(default_factory=DimensionScores)
    join_coverage: float = 0.0  # 0.0 - 1.0
    semantic_coverage: float = 0.0  # 0.0 - 1.0
    disambiguation_correct: Optional[bool] = None  # None if not applicable
    confidence_calibration: float = 0.0  # 0.0 - 1.0 (1.0 = perfectly calibrated)
    latency_pass: bool = True
    latency_ms: int = 0


class LLMJudgeScores(BaseModel):
    """LLM-as-judge evaluation scores for a single run."""

    prompt_completeness: int = 0  # 1-5
    prompt_completeness_reasoning: str = ""
    sql_guidance_quality: int = 0  # 1-5
    sql_guidance_quality_reasoning: str = ""
    warning_quality: int = 0  # 1-5
    warning_quality_reasoning: str = ""
    overall_utility: int = 0  # 1-5
    overall_utility_reasoning: str = ""
    judge_error: Optional[str] = None  # Error message if judge failed


class E2EFeasibilityResult(BaseModel):
    """End-to-end feasibility test result for a single run."""

    generated_sql: Optional[str] = None
    feasibility_score: Optional[FeasibilityScore] = None
    tables_correct: Optional[bool] = None
    columns_correct: Optional[bool] = None
    joins_correct: Optional[bool] = None
    aggregation_correct: Optional[bool] = None
    reasoning: str = ""
    e2e_error: Optional[str] = None


class ContextEvalResult(BaseModel):
    """Complete evaluation result for a single question × role run."""

    # Identifiers
    question_id: str
    question_text: str
    category: ContextEvalCategory
    difficulty: Difficulty
    role: PersonaRole

    # Pipeline output summary
    pipeline_status: str = "SUCCESS"  # SUCCESS, ERROR, TIMEOUT
    confidence: Optional[float] = None
    confidence_level: Optional[str] = None
    tables_selected: list[str] = Field(default_factory=list)
    concepts_extracted: list[str] = Field(default_factory=list)
    join_paths_found: int = 0
    warnings_generated: list[str] = Field(default_factory=list)
    discovery_sources: dict[str, str] = Field(default_factory=dict)  # table → KEYWORD|EMBEDDING|HYBRID
    processing_time_ms: int = 0
    error_message: Optional[str] = None

    # Scores
    deterministic: DeterministicScores = Field(default_factory=DeterministicScores)
    llm_judge: Optional[LLMJudgeScores] = None
    e2e_feasibility: Optional[E2EFeasibilityResult] = None

    # Composite
    composite_score: float = 0.0  # Weighted combination of all dimensions

    # Feedback tracking
    feedback_submitted: bool = False

    # Full context package for debugging (optional, excluded from reports by default)
    raw_context_package: Optional[dict] = Field(default=None, exclude=True)


class ContextEvalReport(BaseModel):
    """Complete evaluation report."""

    metadata: dict = Field(default_factory=dict)
    summary: dict = Field(default_factory=dict)
    by_category: dict = Field(default_factory=dict)
    by_difficulty: dict = Field(default_factory=dict)
    by_role: dict = Field(default_factory=dict)
    by_strategy: dict = Field(default_factory=dict)
    results: list[ContextEvalResult] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# 4.4 Composite Score Weights
# ---------------------------------------------------------------------------

COMPOSITE_WEIGHTS = {
    "concept_extraction": 0.15,
    "table_selection": 0.25,
    "column_relevance": 0.15,
    "join_coverage": 0.15,
    "semantic_coverage": 0.10,
    "disambiguation": 0.10,
    "confidence_calibration": 0.10,
}
