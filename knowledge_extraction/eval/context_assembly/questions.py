"""Load expected values from context_expected.yaml."""

from pathlib import Path
from typing import Optional

import yaml

from .models import ContextExpectedValues


class ContextExpectedLoader:
    """Load per-question expected values from YAML overlay file.

    The YAML file contains expected tables, terms, relationships,
    and role-specific overrides for each business question.
    """

    def __init__(
        self,
        yaml_path: str | None = None,
    ):
        if yaml_path is None:
            # Default path relative to the knowledge_extraction/eval/ directory
            self.yaml_path = (
                Path(__file__).parent.parent / "questions" / "context_expected.yaml"
            )
        else:
            self.yaml_path = Path(yaml_path)

    def load_all(self) -> dict[str, ContextExpectedValues]:
        """Load all expected values, keyed by question_id."""
        if not self.yaml_path.exists():
            return {}

        with open(self.yaml_path) as f:
            data = yaml.safe_load(f)

        if not data or "questions" not in data:
            return {}

        result: dict[str, ContextExpectedValues] = {}
        for entry in data["questions"]:
            ev = ContextExpectedValues(**entry)
            result[ev.question_id] = ev

        return result

    def load_for_question(
        self, question_id: str
    ) -> Optional[ContextExpectedValues]:
        """Load expected values for a single question."""
        all_expected = self.load_all()
        return all_expected.get(question_id)

    def get_expected_tables(
        self,
        question_id: str,
        role: str,
    ) -> list[str]:
        """Get expected tables for a question+role, with role override fallback."""
        ev = self.load_for_question(question_id)
        if ev is None:
            return []

        # Check for role-specific override first
        if role in ev.role_expected_tables:
            return ev.role_expected_tables[role]

        return ev.expected_tables

    def get_expected_terms(
        self,
        question_id: str,
        role: str,
    ) -> dict[str, str]:
        """Get expected term resolutions for a question+role."""
        ev = self.load_for_question(question_id)
        if ev is None:
            return {}

        if role in ev.role_expected_terms:
            return ev.role_expected_terms[role]

        return ev.expected_terms
