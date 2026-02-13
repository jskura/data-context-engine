"""Context Package Assembly Evaluation Framework.

Evaluates the context generation pipeline (/deep/context/generate) across
40 questions × 6 persona roles, scoring on deterministic + LLM dimensions.
"""

from knowledge_extraction.eval.context.models import (
    COMPOSITE_WEIGHTS,
    ConfidenceExpectation,
    ContextEvalCategory,
    ContextEvalQuestion,
    ContextEvalReport,
    ContextEvalResult,
    DeterministicScores,
    Difficulty,
    DimensionScores,
    DisambiguationExpectation,
    E2EFeasibilityResult,
    ExpectedColumns,
    ExpectedConcept,
    ExpectedJoin,
    ExpectedSemantic,
    ExpectedTables,
    FeasibilityScore,
    LLMJudgeScores,
    RoleOverride,
)
from knowledge_extraction.eval.context.deterministic_evaluator import (
    DeterministicEvaluator,
)
from knowledge_extraction.eval.context.evaluator import ContextEvalEvaluator
from knowledge_extraction.eval.context.feedback import ContextFeedbackIngestor
from knowledge_extraction.eval.context.questions import ContextQuestionLoader
from knowledge_extraction.eval.context.reporter import ContextReportGenerator
from knowledge_extraction.eval.context.runner import ContextEvalRunner
from knowledge_extraction.eval.context.tracker import ContextScoreTracker

__all__ = [
    "COMPOSITE_WEIGHTS",
    "ConfidenceExpectation",
    "ContextEvalCategory",
    "ContextEvalEvaluator",
    "ContextEvalQuestion",
    "ContextEvalReport",
    "ContextEvalResult",
    "ContextEvalRunner",
    "ContextFeedbackIngestor",
    "ContextQuestionLoader",
    "ContextReportGenerator",
    "ContextScoreTracker",
    "DeterministicEvaluator",
    "DeterministicScores",
    "Difficulty",
    "DimensionScores",
    "DisambiguationExpectation",
    "E2EFeasibilityResult",
    "ExpectedColumns",
    "ExpectedConcept",
    "ExpectedJoin",
    "ExpectedSemantic",
    "ExpectedTables",
    "FeasibilityScore",
    "LLMJudgeScores",
    "RoleOverride",
]
