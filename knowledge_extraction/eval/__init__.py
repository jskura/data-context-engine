"""NL2SQL Evaluation Loop — evaluate business questions against the pipeline."""

from .base import BaseEvaluator, BaseRunner
from .evaluator import Evaluator, NL2SQLEvaluator
from .models import (
    EvalQuestion,
    EvalReport,
    EvalRunResult,
    EvalType,
    PersonaRole,
    QuestionCategory,
)
from .reporter import ReportGenerator
from .runner import EvalRunner
from .storage import EvalStorageAdapter
from .tracker import ScoreTracker

__all__ = [
    "BaseEvaluator",
    "BaseRunner",
    "Evaluator",
    "EvalQuestion",
    "EvalReport",
    "EvalRunner",
    "EvalRunResult",
    "EvalStorageAdapter",
    "EvalType",
    "NL2SQLEvaluator",
    "PersonaRole",
    "QuestionCategory",
    "ReportGenerator",
    "ScoreTracker",
]
