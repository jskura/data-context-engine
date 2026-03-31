"""YAML question loader for NL2Metadata test cases."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional

import yaml

from .models import NL2MetadataCategory, NL2MetadataQuestion

logger = logging.getLogger(__name__)

DEFAULT_QUESTIONS_PATH = "knowledge_extraction/eval/questions/nl2metadata.yaml"


class NL2MetadataQuestionLoader:
    """Load NL2Metadata questions from YAML files."""

    def __init__(self, questions_path: str = DEFAULT_QUESTIONS_PATH):
        self.path = Path(questions_path)

    def load_all(self) -> list[NL2MetadataQuestion]:
        """Load all questions from YAML."""
        if not self.path.exists():
            logger.warning(f"Questions file not found: {self.path}")
            return []

        return self._load_from_yaml(self.path)

    def load_by_category(
        self, category: NL2MetadataCategory
    ) -> list[NL2MetadataQuestion]:
        """Filter questions by category."""
        return [q for q in self.load_all() if q.category == category]

    def load_by_id(self, question_id: str) -> NL2MetadataQuestion:
        """Load a single question by ID."""
        for q in self.load_all():
            if q.id == question_id:
                return q
        raise ValueError(f"Question not found: {question_id}")

    def load_by_tags(self, tags: list[str]) -> list[NL2MetadataQuestion]:
        """Load questions that have any of the specified tags."""
        tag_set = set(tags)
        return [q for q in self.load_all() if tag_set & set(q.tags)]

    def _load_from_yaml(self, path: Path) -> list[NL2MetadataQuestion]:
        """Parse a YAML file into NL2MetadataQuestion objects."""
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
                q = NL2MetadataQuestion(**item)
                questions.append(q)
            except Exception as e:
                logger.warning(
                    f"Skipping invalid question in {path}: {e} "
                    f"(data: {item.get('id', '?')})"
                )

        logger.info(f"Loaded {len(questions)} NL2Metadata questions from {path}")
        return questions
