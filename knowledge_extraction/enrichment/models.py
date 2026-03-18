"""Data models for vocabulary enrichment."""

from dataclasses import dataclass, field
from typing import Dict, List


@dataclass
class TableVocabulary:
    """Generated vocabulary for a table and its columns."""

    table_id: str
    table_name: str
    table_aliases: List[str] = field(default_factory=list)
    table_questions: List[str] = field(default_factory=list)
    column_aliases: Dict[str, List[str]] = field(default_factory=dict)
    model_used: str = ""
    generated_at: str = ""

    @property
    def total_aliases(self) -> int:
        return len(self.table_aliases) + sum(
            len(v) for v in self.column_aliases.values()
        )


@dataclass
class EnrichmentResult:
    """Result of a vocabulary enrichment run."""

    tables_enriched: int = 0
    tables_skipped: int = 0
    tables_failed: int = 0
    columns_enriched: int = 0
    total_aliases_generated: int = 0
    total_questions_generated: int = 0
    llm_calls: int = 0
    total_tokens_used: int = 0
    total_cost_usd: float = 0.0
    duration_seconds: float = 0.0
    errors: List[str] = field(default_factory=list)

    @property
    def tables_processed(self) -> int:
        return self.tables_enriched + self.tables_skipped + self.tables_failed
