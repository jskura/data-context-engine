"""YAML-based question loader for context package evaluation."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional

import yaml

from .models import (
    ConfidenceExpectation,
    ContextEvalCategory,
    ContextEvalQuestion,
    Difficulty,
    DisambiguationExpectation,
    ExpectedColumns,
    ExpectedConcept,
    ExpectedJoin,
    ExpectedSemantic,
    ExpectedTables,
    RoleOverride,
)

logger = logging.getLogger(__name__)

DEFAULT_QUESTIONS_PATH = Path(__file__).parent.parent / "context_questions.yaml"


class ContextQuestionLoader:
    """Load evaluation questions from YAML file."""

    def __init__(self, questions_path: str | Path = DEFAULT_QUESTIONS_PATH):
        self.questions_path = Path(questions_path)

    def load_all(self) -> list[ContextEvalQuestion]:
        """Parse all questions from YAML."""
        if not self.questions_path.exists():
            raise FileNotFoundError(f"Questions file not found: {self.questions_path}")

        with open(self.questions_path) as f:
            data = yaml.safe_load(f)

        questions = []
        for q_data in data.get("questions", []):
            try:
                question = self._parse_question(q_data)
                questions.append(question)
            except Exception as e:
                logger.warning("Failed to parse question %s: %s", q_data.get("id", "?"), e)

        logger.info("Loaded %d context eval questions from %s", len(questions), self.questions_path)
        return questions

    def load_by_category(self, category: ContextEvalCategory) -> list[ContextEvalQuestion]:
        """Filter questions by category."""
        return [q for q in self.load_all() if q.category == category]

    def load_by_difficulty(self, difficulty: Difficulty) -> list[ContextEvalQuestion]:
        """Filter questions by difficulty."""
        return [q for q in self.load_all() if q.difficulty == difficulty]

    def load_by_id(self, question_id: str) -> ContextEvalQuestion:
        """Load single question by ID."""
        for q in self.load_all():
            if q.id == question_id:
                return q
        raise KeyError(f"Question not found: {question_id}")

    def _parse_question(self, data: dict) -> ContextEvalQuestion:
        """Parse a single question dict into a ContextEvalQuestion."""
        return ContextEvalQuestion(
            id=data["id"],
            text=data["text"],
            category=ContextEvalCategory(data["category"]),
            difficulty=Difficulty(data["difficulty"]),
            expected_concepts=[
                ExpectedConcept(
                    text=c["text"],
                    type=c.get("type", "metric"),
                    required=c.get("required", True),
                )
                for c in data.get("expected_concepts", [])
            ],
            expected_tables=self._parse_expected_tables(data.get("expected_tables", {})),
            expected_columns={
                table: ExpectedColumns(
                    required=cols.get("required", []),
                    expected=cols.get("expected", []),
                    irrelevant=cols.get("irrelevant", []),
                )
                for table, cols in data.get("expected_columns", {}).items()
            },
            expected_joins=[
                ExpectedJoin(
                    from_table=j["from_table"],
                    to_table=j["to_table"],
                    join_keys=j.get("join_keys", []),
                    required=j.get("required", True),
                )
                for j in data.get("expected_joins", [])
            ],
            expected_semantic=self._parse_semantic(data.get("expected_semantic", {})),
            disambiguation=self._parse_disambiguation(data.get("disambiguation", {})),
            expected_confidence=self._parse_confidence(data.get("expected_confidence", {})),
            role_overrides=self._parse_role_overrides(data.get("role_overrides") or {}),
            latency_sla_ms=data.get("latency_sla_ms", 5000),
            expected_warnings_min=data.get("expected_warnings_min", 0),
            reference_sql=data.get("reference_sql"),
            tags=data.get("tags", []),
            source_systems=data.get("source_systems", []),
        )

    @staticmethod
    def _parse_expected_tables(data: dict) -> ExpectedTables:
        return ExpectedTables(
            primary=data.get("primary", []),
            acceptable=data.get("acceptable", []),
            unacceptable=data.get("unacceptable", []),
        )

    @staticmethod
    def _parse_semantic(data: dict) -> ExpectedSemantic:
        return ExpectedSemantic(
            metric_match=data.get("metric_match", []),
            saved_query_match=data.get("saved_query_match"),
            glossary_terms=data.get("glossary_terms", []),
        )

    @staticmethod
    def _parse_disambiguation(data: dict) -> DisambiguationExpectation:
        return DisambiguationExpectation(
            should_detect=data.get("should_detect", False),
            ambiguous_terms=data.get("ambiguous_terms", []),
            min_alternatives=data.get("min_alternatives", 0),
        )

    @staticmethod
    def _parse_confidence(data: dict) -> ConfidenceExpectation:
        return ConfidenceExpectation(
            min=data.get("min", 0.0),
            max=data.get("max", 1.0),
        )

    @staticmethod
    def _parse_role_overrides(data: dict) -> dict[str, RoleOverride]:
        overrides = {}
        for role_name, override_data in data.items():
            tables = override_data.get("expected_tables")
            overrides[role_name] = RoleOverride(
                expected_tables=ExpectedTables(
                    primary=tables.get("primary", []),
                    acceptable=tables.get("acceptable", []),
                    unacceptable=tables.get("unacceptable", []),
                ) if tables else None,
                expected_concepts=[
                    ExpectedConcept(
                        text=c["text"],
                        type=c.get("type", "metric"),
                        required=c.get("required", True),
                    )
                    for c in override_data.get("expected_concepts", [])
                ],
                expected_columns={
                    table: ExpectedColumns(
                        required=cols.get("required", []),
                        expected=cols.get("expected", []),
                        irrelevant=cols.get("irrelevant", []),
                    )
                    for table, cols in override_data.get("expected_columns", {}).items()
                },
                expected_confidence=ContextQuestionLoader._parse_confidence(
                    override_data.get("expected_confidence", {})
                ) if "expected_confidence" in override_data else None,
            )
        return overrides
