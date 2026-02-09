"""Question parser for BUSINESS_QUESTIONS.md."""

import re
from pathlib import Path

from .models import Complexity, EvalQuestion, QuestionCategory

# Section number → category mapping
SECTION_CATEGORY_MAP: dict[int, QuestionCategory] = {
    1: QuestionCategory.REVENUE_DISAMBIGUATION,
    2: QuestionCategory.CHURN_RETENTION,
    3: QuestionCategory.CROSS_SYSTEM_JOIN,
    4: QuestionCategory.ROLE_DEPENDENT,
    5: QuestionCategory.TEMPORAL_AMBIGUITY,
    6: QuestionCategory.AGGREGATION_AMBIGUITY,
    7: QuestionCategory.CUSTOMER_IDENTITY,
    8: QuestionCategory.DEFINITION_AMBIGUITY,
}

# Regex patterns
QUESTION_PATTERN = re.compile(r"###\s+(\d+)\.(\d+)\s+\"([^\"]+)\"")
AMBIGUITY_PATTERN = re.compile(r"\*\*Ambiguous Term:\*\*\s*`([^`]+)`")
TABLE_PATTERN = re.compile(r"\|\s*[^|]+\|\s*`(\w+)`\s*\|")
TABLES_INVOLVED_PATTERN = re.compile(r"\*\*Tables(?:\s+Involved)?:\*\*\s*(.+)")
TABLE_REF_PATTERN = re.compile(r"`(\w+)`")

# Source system keywords
SOURCE_SYSTEMS = {"Stripe", "Salesforce", "SFDC", "Segment", "Zendesk"}


class QuestionLoader:
    """Load and parse business questions from BUSINESS_QUESTIONS.md."""

    def __init__(self, questions_path: str = "demo/data/BUSINESS_QUESTIONS.md"):
        self.questions_path = Path(questions_path)

    def load_all(self) -> list[EvalQuestion]:
        """Parse all questions from markdown."""
        content = self.questions_path.read_text()
        questions: list[EvalQuestion] = []

        # Split into sections by ## N. headers
        section_splits = re.split(r"(?=^## \d+\.)", content, flags=re.MULTILINE)

        for section_text in section_splits:
            section_match = re.match(r"## (\d+)\.", section_text)
            if not section_match:
                continue
            section_num = int(section_match.group(1))
            category = SECTION_CATEGORY_MAP.get(section_num)
            if not category:
                continue

            # Split section into question blocks by ### N.M
            question_blocks = re.split(
                r"(?=^### \d+\.\d+)", section_text, flags=re.MULTILINE
            )

            for block in question_blocks:
                q_match = QUESTION_PATTERN.search(block)
                if not q_match:
                    continue

                q_section = int(q_match.group(1))
                q_number = int(q_match.group(2))
                q_text = q_match.group(3)
                q_id = f"Q{q_section}.{q_number}"

                # Extract ambiguous term
                ambig_match = AMBIGUITY_PATTERN.search(block)
                ambiguous_term = ambig_match.group(1) if ambig_match else None

                # Extract expected tables from interpretation tables
                expected_tables = self._extract_tables(block)

                # Count interpretations from table rows
                interpretation_count = max(len(expected_tables), 1)

                # Extract source systems
                source_systems = self._extract_source_systems(block)

                # Determine complexity from the complexity matrix or heuristics
                complexity = self._determine_complexity(
                    interpretation_count, len(source_systems)
                )

                questions.append(
                    EvalQuestion(
                        id=q_id,
                        text=q_text,
                        category=category,
                        section_number=section_num,
                        ambiguous_term=ambiguous_term,
                        expected_tables=expected_tables,
                        interpretation_count=interpretation_count,
                        source_systems=source_systems,
                        complexity=complexity,
                    )
                )

        return questions

    def load_by_category(self, category: QuestionCategory) -> list[EvalQuestion]:
        """Filter questions by category."""
        return [q for q in self.load_all() if q.category == category]

    def load_by_id(self, question_id: str) -> EvalQuestion:
        """Load a single question by ID."""
        for q in self.load_all():
            if q.id == question_id:
                return q
        raise ValueError(f"Question not found: {question_id}")

    def _extract_tables(self, block: str) -> list[str]:
        """Extract expected dbt table names from a question block."""
        tables: set[str] = set()

        # From interpretation table rows (| ... | `table_name` | ... |)
        for match in TABLE_PATTERN.finditer(block):
            table_name = match.group(1)
            # Filter out non-table names (columns, keywords)
            if self._is_table_name(table_name):
                tables.add(table_name)

        # From **Tables Involved:** lines
        for match in TABLES_INVOLVED_PATTERN.finditer(block):
            for ref in TABLE_REF_PATTERN.finditer(match.group(1)):
                table_name = ref.group(1)
                if self._is_table_name(table_name):
                    tables.add(table_name)

        return sorted(tables)

    def _is_table_name(self, name: str) -> bool:
        """Check if a string looks like a dbt table name."""
        prefixes = (
            "fct_",
            "dim_",
            "stg_",
            "int_",
            "rpt_",
        )
        return name.startswith(prefixes)

    def _extract_source_systems(self, block: str) -> list[str]:
        """Extract source system references from block text."""
        found = set()
        for system in SOURCE_SYSTEMS:
            if system in block:
                # Normalize SFDC → Salesforce
                if system == "SFDC":
                    found.add("Salesforce")
                else:
                    found.add(system)
        return sorted(found)

    def _determine_complexity(
        self, interpretation_count: int, system_count: int
    ) -> Complexity:
        """Determine question complexity from characteristics."""
        if system_count >= 3 or interpretation_count >= 5:
            return Complexity.VERY_HIGH
        if system_count >= 2 or interpretation_count >= 3:
            return Complexity.HIGH
        return Complexity.MEDIUM
