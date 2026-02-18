"""Pydantic models for CA API evaluation."""

from typing import Optional

from pydantic import BaseModel, Field


class CAEvalRunResult(BaseModel):
    """Result of a single CA API evaluation (one question x one role)."""

    eval_type: str = "conversational_analytics"
    question_id: str
    question_text: str
    category: str
    role: str

    # Agent configuration
    agent_id: str = ""
    context_mode: str = "none"  # none, role_personalized, question_aware

    # CA API response
    pipeline_status: str = "PENDING"  # SUCCESS, ERROR, TIMEOUT
    ca_sql: Optional[str] = None
    ca_explanation: Optional[str] = None
    ca_reasoning_steps: list[str] = Field(default_factory=list)
    ca_tables_used: list[str] = Field(default_factory=list)
    ca_response_type: str = "text"  # text, data, chart, error
    has_chart: bool = False
    total_time_ms: int = 0

    # Context quality metrics
    context_tables_provided: int = 0
    context_columns_described: int = 0
    context_glossary_terms: int = 0
    context_example_queries: int = 0
    context_relationships: int = 0

    # Evaluation scores
    table_match: Optional[bool] = None
    sql_valid: Optional[bool] = None
    disambiguation_correct: Optional[bool] = None

    # Error info
    error_message: Optional[str] = None


class CAEvalReport(BaseModel):
    """Complete CA API evaluation report."""

    eval_type: str = "conversational_analytics"
    eval_version: str = "1.0"

    metadata: dict = Field(default_factory=dict)
    summary: dict = Field(default_factory=dict)
    by_category: dict = Field(default_factory=dict)
    by_role: dict = Field(default_factory=dict)
    by_context_mode: dict = Field(default_factory=dict)
    results: list[CAEvalRunResult] = Field(default_factory=list)
