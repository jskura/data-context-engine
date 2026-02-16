"""Pydantic models for context assembly evaluation."""

from typing import Optional

from pydantic import BaseModel, Field

from ..models import PersonaRole, QuestionCategory


class ContextExpectedValues(BaseModel):
    """Expected values for a single question in context assembly eval.

    Loaded from eval/questions/context_expected.yaml.
    """

    question_id: str = Field(description="Question ID, e.g., 'Q1.1'")
    expected_tables: list[str] = Field(
        default_factory=list,
        description="Tables that should appear in context package",
    )
    expected_terms: dict[str, str] = Field(
        default_factory=dict,
        description="Ambiguous term -> expected resolution. "
        "E.g., {'revenue': 'gross_amount'} for Finance role.",
    )
    expected_relationships: list[list[str]] = Field(
        default_factory=list,
        description="Expected table pairs that should have a relationship. "
        "Each inner list is [source_table, target_table].",
    )
    role_sensitive: bool = Field(
        default=False,
        description="Whether this question should produce different context per role",
    )
    role_expected_tables: dict[str, list[str]] = Field(
        default_factory=dict,
        description="Per-role expected tables override. "
        "Keys are role names (FINANCE, SALES, etc.). "
        "If absent, falls back to expected_tables.",
    )
    role_expected_terms: dict[str, dict[str, str]] = Field(
        default_factory=dict,
        description="Per-role expected term resolutions. "
        "Keys are role names. If absent, falls back to expected_terms.",
    )
    min_columns: int = Field(
        default=0,
        description="Minimum total columns expected across all tables. "
        "0 means no assertion.",
    )


class ContextAssemblyResult(BaseModel):
    """Result of running context assembly for one question x one role."""

    # Identity
    question_id: str
    question_text: str
    category: QuestionCategory
    role: PersonaRole

    # Context package contents
    tables_in_context: list[str] = Field(default_factory=list)
    tables_expected: list[str] = Field(default_factory=list)
    table_coverage: float = Field(
        default=0.0,
        description="|intersection| / |expected|; 1.0 if no expected tables",
    )

    # Term resolution
    terms_resolved: dict[str, str] = Field(
        default_factory=dict,
        description="concept -> resolved glossary term name",
    )
    terms_expected: dict[str, str] = Field(default_factory=dict)
    term_resolution_accuracy: float = Field(
        default=0.0,
        description="Fraction of expected terms resolved correctly; "
        "1.0 if no expected terms",
    )

    # Schema completeness
    schema_entries: int = Field(
        default=0, description="Total columns across all tables in context"
    )
    min_columns_expected: int = Field(default=0)
    schema_complete: Optional[bool] = Field(
        default=None,
        description="True if schema_entries >= min_columns_expected",
    )

    # Relationships
    relationships_in_context: list[list[str]] = Field(
        default_factory=list,
        description="[source, target] pairs from join_paths",
    )
    relationships_expected: list[list[str]] = Field(default_factory=list)
    relationship_coverage: float = Field(
        default=0.0,
        description="|intersection| / |expected|; 1.0 if no expected relationships",
    )

    # Discovery provenance
    keyword_discoveries: int = 0
    embedding_discoveries: int = 0
    hybrid_discoveries: int = 0
    provenance_entries: dict[str, str] = Field(
        default_factory=dict,
        description="table_name -> discovery_source for provenance audit",
    )

    # Context package stats
    token_count: int = 0
    confidence: float = 0.0
    concepts_extracted: list[str] = Field(default_factory=list)
    relationship_count: int = 0

    # Timing
    pipeline_latency_ms: int = 0

    # Status
    status: str = "SUCCESS"  # SUCCESS or ERROR
    error_message: Optional[str] = None
