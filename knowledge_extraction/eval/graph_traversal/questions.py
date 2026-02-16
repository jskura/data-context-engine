"""YAML question loader for graph traversal test cases."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional

import yaml

from .models import GraphTraversalQuestion, TraversalCategory

logger = logging.getLogger(__name__)

# Default paths relative to project root
DEFAULT_FIXED_PATH = "knowledge_extraction/eval/questions/graph_traversal.yaml"
DEFAULT_AUTO_PATH = "knowledge_extraction/eval/questions/graph_traversal_auto.yaml"


class GraphTraversalQuestionLoader:
    """Load graph traversal questions from YAML files."""

    def __init__(
        self,
        fixed_questions_path: str = DEFAULT_FIXED_PATH,
        auto_questions_path: Optional[str] = DEFAULT_AUTO_PATH,
    ):
        self.fixed_path = Path(fixed_questions_path)
        self.auto_path = Path(auto_questions_path) if auto_questions_path else None

    def load_all(self) -> list[GraphTraversalQuestion]:
        """Load questions from all sources, deduplicate by ID."""
        questions = {}

        # Load fixed (hand-curated) questions first
        if self.fixed_path.exists():
            fixed = self._load_from_yaml(self.fixed_path)
            for q in fixed:
                questions[q.id] = q
            logger.info(f"Loaded {len(fixed)} fixed questions from {self.fixed_path}")
        else:
            logger.warning(f"Fixed questions file not found: {self.fixed_path}")

        # Load auto-generated questions (do not overwrite fixed)
        if self.auto_path and self.auto_path.exists():
            auto = self._load_from_yaml(self.auto_path)
            added = 0
            for q in auto:
                if q.id not in questions:
                    questions[q.id] = q
                    added += 1
            logger.info(
                f"Loaded {len(auto)} auto-generated questions "
                f"({added} new, {len(auto) - added} duplicates skipped)"
            )

        return list(questions.values())

    def load_by_category(
        self, category: TraversalCategory
    ) -> list[GraphTraversalQuestion]:
        """Filter questions by category."""
        return [q for q in self.load_all() if q.category == category]

    def load_by_id(self, question_id: str) -> GraphTraversalQuestion:
        """Load a single question by ID."""
        for q in self.load_all():
            if q.id == question_id:
                return q
        raise ValueError(f"Question not found: {question_id}")

    def load_by_tags(self, tags: list[str]) -> list[GraphTraversalQuestion]:
        """Load questions that have any of the specified tags."""
        tag_set = set(tags)
        return [q for q in self.load_all() if tag_set & set(q.tags)]

    def _load_from_yaml(self, path: Path) -> list[GraphTraversalQuestion]:
        """Parse a YAML file into GraphTraversalQuestion objects."""
        try:
            data = yaml.safe_load(path.read_text())
        except Exception as e:
            logger.error(f"Failed to parse {path}: {e}")
            return []

        if not data or "questions" not in data:
            logger.warning(f"No 'questions' key in {path}")
            return []

        questions = []
        for item in data["questions"]:
            try:
                q = GraphTraversalQuestion(**item)
                questions.append(q)
            except Exception as e:
                logger.warning(
                    f"Skipping invalid question in {path}: {e} "
                    f"(data: {item.get('id', '?')})"
                )

        return questions
