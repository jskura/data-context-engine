"""Pydantic models for ADK output_schema — constrains the Formatter Agent's response."""

from pydantic import BaseModel, Field
from typing import Dict, List, Optional


class SearchColumnSchema(BaseModel):
    name: str
    data_type: Optional[str] = None
    description: Optional[str] = None
    is_key: bool = False
    relevance: Optional[str] = None


class SearchTableSchema(BaseModel):
    entity_id: str
    name: str
    description: Optional[str] = None
    dataset: Optional[str] = None
    columns: List[SearchColumnSchema] = Field(default_factory=list)
    relevance_reasoning: str = ""
    confidence: float = 0.0


class SearchJoinSchema(BaseModel):
    from_table: str
    to_table: str
    join_condition: str
    confidence: float = 0.0
    source: str = "agent"


class SearchConceptSchema(BaseModel):
    concept: str
    resolved_entity_id: Optional[str] = None
    resolved_name: Optional[str] = None
    definition: Optional[str] = None
    confidence: float = 0.0


class ExampleQuerySchema(BaseModel):
    natural_language: str
    sql: str
    tables_used: List[str] = Field(default_factory=list)


class ContextSearchResultSchema(BaseModel):
    """Schema for ADK output_schema — used by the Formatter Agent only."""

    tables: List[SearchTableSchema]
    joins: List[SearchJoinSchema] = Field(default_factory=list)
    concepts: List[SearchConceptSchema] = Field(default_factory=list)
    example_queries: List[ExampleQuerySchema] = Field(default_factory=list)
    sql_guidance: Dict[str, str] = Field(default_factory=dict)
    confidence: float = Field(ge=0.0, le=1.0)
    reasoning: str = ""
