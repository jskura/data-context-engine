"""Abstract base classes for pluggable evaluation runners and evaluators."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Callable, Optional

from .models import EvalReport, EvalRunResult, EvalType


class BaseRunner(ABC):
    """Abstract base class for evaluation runners.

    Each eval type implements a runner that knows how to:
    1. Execute a single test case (run_single)
    2. Execute a batch of test cases (run_all)
    3. Check that the target service is reachable (health_check)

    Runners are async context managers -- use them with `async with`.
    """

    @property
    @abstractmethod
    def eval_type(self) -> EvalType:
        """Return the evaluation type this runner handles."""
        ...

    @abstractmethod
    async def run_single(self, question: Any, **kwargs) -> EvalRunResult:
        """Run a single evaluation question.

        Args:
            question: The question/test case to evaluate. Type varies by eval type.
            **kwargs: Additional parameters (e.g., role for NL2SQL).

        Returns:
            EvalRunResult with eval_type populated.
        """
        ...

    @abstractmethod
    async def run_all(
        self,
        questions: list[Any],
        progress_callback: Optional[Callable] = None,
        **kwargs,
    ) -> list[EvalRunResult]:
        """Run all evaluation questions.

        Args:
            questions: List of questions/test cases.
            progress_callback: Optional callback(completed, total, question_id, detail).
            **kwargs: Additional parameters passed through to run_single.

        Returns:
            List of EvalRunResult instances.
        """
        ...

    @abstractmethod
    async def health_check(self) -> bool:
        """Check if the target service is reachable.

        Returns:
            True if the service is healthy and ready.
        """
        ...

    async def __aenter__(self):
        """Async context manager entry."""
        return self

    async def __aexit__(self, *args):
        """Async context manager exit."""
        pass


class BaseEvaluator(ABC):
    """Abstract base class for evaluation scorers.

    Each eval type implements an evaluator that knows how to:
    1. Score individual results against expected outcomes
    2. Build aggregate statistics into an EvalReport

    Evaluators are synchronous -- no I/O needed for scoring.
    """

    @property
    @abstractmethod
    def eval_type(self) -> EvalType:
        """Return the evaluation type this evaluator handles."""
        ...

    @abstractmethod
    def evaluate(
        self, results: list[EvalRunResult], questions: list[Any]
    ) -> EvalReport:
        """Evaluate all results and produce a report.

        Args:
            results: List of run results to evaluate.
            questions: List of questions (for expected-value lookup).

        Returns:
            EvalReport with eval_type and eval_version populated.
        """
        ...
