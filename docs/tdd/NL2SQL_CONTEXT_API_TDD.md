# NL2SQL Context API - Technical Design Document

**Component**: NL2SQL Context Generation API
**Author**: Knowledge Extraction Team
**Date**: 2026-01-10
**Status**: Design Phase
**Version**: 1.0
**Phase**: 14 (Intelligence Layer)

---

## 1. Overview

### 1.1 Problem Statement

LLMs need rich, structured context to generate accurate SQL queries from natural language questions. Without proper context, LLMs struggle with:

1. **Ambiguity Resolution**: "What are our top products?" means different things to Sales vs. Marketing
2. **Table Selection**: Choosing the right tables from hundreds of options
3. **Join Path Discovery**: Finding optimal paths between tables
4. **Column Mapping**: Matching business terms to physical column names
5. **Filter Application**: Understanding implicit filters ("active customers" excludes churned)
6. **Personalization**: Adapting queries to the user's context and permissions

Current approaches rely on static semantic layers or pre-built documentation, which cannot adapt dynamically to questions, users, or changing data landscapes.

### 1.2 Solution

The NL2SQL Context API solves this by **dynamically generating context packages** through intelligent graph traversal:

```
Business Question
       ↓
   NLP Extraction (concepts, intent)
       ↓
   Graph Traversal
   ├── Business Layer (glossary terms)
   ├── Semantic Layer (models, metrics)
   ├── Logical Layer (dbt models, views)
   └── Physical Layer (tables, columns)
       ↓
   Context Package Assembly
       ↓
   LLM-Optimized Prompt
```

### 1.3 Value Proposition

| Capability | Without Context API | With Context API |
|------------|---------------------|------------------|
| Table Selection Accuracy | 60-70% | 95%+ |
| Join Path Accuracy | 50-60% | 85%+ |
| Full Query Accuracy | 30-40% | 70%+ |
| Personalization | None | Role-based, historical |
| Disambiguation | Manual | Automatic with confidence |
| Context Freshness | Stale (days/weeks) | Real-time (sub-second) |

### 1.4 Key Design Principles

1. **Graph-First**: All context is derived from knowledge graph traversal
2. **Confidence-Scored**: Every recommendation includes confidence metrics
3. **Personalized**: Context adapts to user role, history, and permissions
4. **LLM-Optimized**: Output is structured for maximum LLM understanding
5. **Multi-Format**: Supports Google Conversational Analytics, OpenAI, Anthropic formats
6. **Explainable**: Every recommendation can explain "why this table/column?"

---

## 2. Context Package Schema

### 2.1 Core Data Model

```python
from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional
from enum import Enum
from datetime import datetime


class ConfidenceLevel(str, Enum):
    """Confidence level for recommendations."""
    HIGH = "high"       # > 0.85
    MEDIUM = "medium"   # 0.6 - 0.85
    LOW = "low"         # 0.4 - 0.6
    UNCERTAIN = "uncertain"  # < 0.4


class IntentType(str, Enum):
    """Types of query intent detected from natural language."""
    AGGREGATE = "aggregate"      # SUM, COUNT, AVG, etc.
    FILTER = "filter"            # WHERE conditions
    GROUP = "group"              # GROUP BY
    COMPARE = "compare"          # Year-over-year, A vs B
    TREND = "trend"              # Over time analysis
    LOOKUP = "lookup"            # Simple retrieval
    JOIN = "join"                # Multiple table combination
    RANK = "rank"                # TOP N, RANK, etc.


@dataclass
class BusinessConcept:
    """
    A business concept extracted from the question.

    Represents the semantic meaning that needs to be mapped
    to physical data structures.

    Attributes:
        concept: The extracted concept (e.g., "customer lifetime value")
        original_text: The original text span from the question
        position: Character position in the question
        type: Type of concept (metric, dimension, entity, filter)
        synonyms: Alternative terms for this concept
        confidence: Extraction confidence score
    """
    concept: str
    original_text: str
    position: int
    type: str  # "metric", "dimension", "entity", "filter", "temporal"
    synonyms: List[str] = field(default_factory=list)
    confidence: float = 1.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "concept": self.concept,
            "original_text": self.original_text,
            "position": self.position,
            "type": self.type,
            "synonyms": self.synonyms,
            "confidence": self.confidence,
        }


@dataclass
class GlossaryTermMatch:
    """
    A match between an extracted concept and a glossary term.

    Attributes:
        term_id: Canonical ID of the glossary term
        term_name: Display name of the term
        definition: Business definition
        match_type: How the match was found (exact, synonym, fuzzy)
        match_confidence: Confidence in this match
        related_terms: IDs of related glossary terms
    """
    term_id: str
    term_name: str
    definition: str
    match_type: str  # "exact", "synonym", "fuzzy", "related"
    match_confidence: float
    related_terms: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "term_id": self.term_id,
            "term_name": self.term_name,
            "definition": self.definition,
            "match_type": self.match_type,
            "match_confidence": self.match_confidence,
            "related_terms": self.related_terms,
        }


@dataclass
class SemanticMapping:
    """
    Mapping from a business concept to its semantic/logical implementation.

    This bridges the gap between business terms and physical data.

    Attributes:
        concept: The business concept being mapped
        glossary_term: Matched glossary term (if any)
        sql_expression: SQL expression implementing this concept
        column_references: Physical columns used in the expression
        model_references: Logical models (dbt/views) involved
        calculation_notes: Notes about how to calculate this
        confidence: Mapping confidence score
        disambiguation: Alternative interpretations with scores
    """
    concept: BusinessConcept
    glossary_term: Optional[GlossaryTermMatch]
    sql_expression: Optional[str]
    column_references: List[str]  # canonical_ids
    model_references: List[str]  # canonical_ids
    calculation_notes: str = ""
    confidence: float = 1.0
    disambiguation: Dict[str, float] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "concept": self.concept.to_dict(),
            "glossary_term": self.glossary_term.to_dict() if self.glossary_term else None,
            "sql_expression": self.sql_expression,
            "column_references": self.column_references,
            "model_references": self.model_references,
            "calculation_notes": self.calculation_notes,
            "confidence": self.confidence,
            "disambiguation": self.disambiguation,
        }


@dataclass
class ColumnInfo:
    """
    Detailed information about a column.

    Attributes:
        canonical_id: Unique column identifier
        name: Column name
        data_type: SQL data type
        description: Business description
        sample_values: Example values for context
        statistics: Column statistics (nulls, distinct, etc.)
        business_terms: Linked glossary terms
        is_primary_key: Whether this is a PK
        is_foreign_key: Whether this is a FK
        foreign_key_target: Target column for FK
    """
    canonical_id: str
    name: str
    data_type: str
    description: Optional[str] = None
    sample_values: List[str] = field(default_factory=list)
    statistics: Dict[str, Any] = field(default_factory=dict)
    business_terms: List[str] = field(default_factory=list)
    is_primary_key: bool = False
    is_foreign_key: bool = False
    foreign_key_target: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "canonical_id": self.canonical_id,
            "name": self.name,
            "data_type": self.data_type,
            "description": self.description,
            "sample_values": self.sample_values,
            "statistics": self.statistics,
            "business_terms": self.business_terms,
            "is_primary_key": self.is_primary_key,
            "is_foreign_key": self.is_foreign_key,
            "foreign_key_target": self.foreign_key_target,
        }


@dataclass
class TableRecommendation:
    """
    A table recommended for the query.

    Attributes:
        canonical_id: Unique table identifier
        name: Table name (schema.table)
        description: Business description
        relevance_score: How relevant to the question (0-1)
        relevance_reason: Why this table is relevant
        columns: Relevant columns in this table
        row_count: Approximate row count
        last_updated: When data was last updated
        quality_score: Data quality score
        usage_frequency: How often this table is used
        recommended_filters: Suggested WHERE clauses
        warnings: Any warnings about this table
    """
    canonical_id: str
    name: str
    description: Optional[str]
    relevance_score: float
    relevance_reason: str
    columns: List[ColumnInfo]
    row_count: Optional[int] = None
    last_updated: Optional[datetime] = None
    quality_score: Optional[float] = None
    usage_frequency: int = 0
    recommended_filters: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "canonical_id": self.canonical_id,
            "name": self.name,
            "description": self.description,
            "relevance_score": self.relevance_score,
            "relevance_reason": self.relevance_reason,
            "columns": [c.to_dict() for c in self.columns],
            "row_count": self.row_count,
            "last_updated": self.last_updated.isoformat() if self.last_updated else None,
            "quality_score": self.quality_score,
            "usage_frequency": self.usage_frequency,
            "recommended_filters": self.recommended_filters,
            "warnings": self.warnings,
        }


@dataclass
class JoinCondition:
    """
    A join condition between two tables.

    Attributes:
        left_column: Left side of join (canonical_id)
        right_column: Right side of join (canonical_id)
        join_type: Type of join (INNER, LEFT, etc.)
        confidence: Confidence in this join
        source: How this join was discovered
    """
    left_column: str
    right_column: str
    join_type: str = "INNER"
    confidence: float = 1.0
    source: str = "foreign_key"  # "foreign_key", "naming_convention", "usage_pattern"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "left_column": self.left_column,
            "right_column": self.right_column,
            "join_type": self.join_type,
            "confidence": self.confidence,
            "source": self.source,
        }


@dataclass
class JoinPath:
    """
    A complete join path between tables.

    Attributes:
        tables: Ordered list of table canonical_ids
        conditions: Join conditions connecting the tables
        path_confidence: Overall path confidence
        path_length: Number of joins
        estimated_fanout: Expected row multiplication factor
        alternative_paths: Other paths with their confidences
        recommended: Whether this is the recommended path
    """
    tables: List[str]
    conditions: List[JoinCondition]
    path_confidence: float
    path_length: int
    estimated_fanout: float = 1.0
    alternative_paths: List[Dict[str, Any]] = field(default_factory=list)
    recommended: bool = True

    def to_dict(self) -> Dict[str, Any]:
        return {
            "tables": self.tables,
            "conditions": [c.to_dict() for c in self.conditions],
            "path_confidence": self.path_confidence,
            "path_length": self.path_length,
            "estimated_fanout": self.estimated_fanout,
            "alternative_paths": self.alternative_paths,
            "recommended": self.recommended,
        }


@dataclass
class ExampleQuery:
    """
    An example SQL query for reference.

    Attributes:
        natural_language: The question this query answers
        sql: The SQL query
        similarity_score: How similar to the current question
        tables_used: Tables involved in this query
        verified: Whether this query has been validated
        success_rate: Historical success rate
    """
    natural_language: str
    sql: str
    similarity_score: float
    tables_used: List[str]
    verified: bool = False
    success_rate: Optional[float] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "natural_language": self.natural_language,
            "sql": self.sql,
            "similarity_score": self.similarity_score,
            "tables_used": self.tables_used,
            "verified": self.verified,
            "success_rate": self.success_rate,
        }


@dataclass
class UserContext:
    """
    Context about the user asking the question.

    Attributes:
        user_id: User identifier
        role: User's role (Sales, Marketing, Finance, etc.)
        department: User's department
        region: User's geographic region
        permissions: Data access permissions
        query_history: Recent query patterns
        preferred_tables: Frequently used tables
        implicit_filters: Filters always applied for this user
    """
    user_id: Optional[str] = None
    role: Optional[str] = None
    department: Optional[str] = None
    region: Optional[str] = None
    permissions: List[str] = field(default_factory=list)
    query_history: List[str] = field(default_factory=list)
    preferred_tables: List[str] = field(default_factory=list)
    implicit_filters: Dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "user_id": self.user_id,
            "role": self.role,
            "department": self.department,
            "region": self.region,
            "permissions": self.permissions,
            "query_history": self.query_history[-10:],  # Last 10
            "preferred_tables": self.preferred_tables[:5],  # Top 5
            "implicit_filters": self.implicit_filters,
        }


@dataclass
class ContextPackage:
    """
    Complete context package for NL2SQL generation.

    This is the core output of the Context API - a comprehensive
    package of everything an LLM needs to generate accurate SQL.

    Attributes:
        question: Original natural language question
        confidence: Overall context confidence (0-1)
        confidence_level: Categorical confidence level
        business_concepts: Extracted business concepts
        semantic_mappings: Mappings from concepts to data
        recommended_tables: Tables recommended for this query
        join_paths: Optimal join paths between tables
        example_queries: Similar example queries
        prompt_context: Pre-formatted context for LLM consumption
        user_context: Information about the asking user
        intents: Detected query intents
        warnings: Any warnings or caveats
        alternatives: Alternative interpretations
        metadata: Processing metadata
    """
    question: str
    confidence: float
    confidence_level: ConfidenceLevel
    business_concepts: List[BusinessConcept]
    semantic_mappings: List[SemanticMapping]
    recommended_tables: List[TableRecommendation]
    join_paths: List[JoinPath]
    example_queries: List[ExampleQuery]
    prompt_context: str  # Pre-formatted for LLM
    user_context: Optional[UserContext] = None
    intents: List[IntentType] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    alternatives: List[Dict[str, Any]] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "question": self.question,
            "confidence": self.confidence,
            "confidence_level": self.confidence_level.value,
            "business_concepts": [c.to_dict() for c in self.business_concepts],
            "semantic_mappings": [m.to_dict() for m in self.semantic_mappings],
            "recommended_tables": [t.to_dict() for t in self.recommended_tables],
            "join_paths": [j.to_dict() for j in self.join_paths],
            "example_queries": [e.to_dict() for e in self.example_queries],
            "prompt_context": self.prompt_context,
            "user_context": self.user_context.to_dict() if self.user_context else None,
            "intents": [i.value for i in self.intents],
            "warnings": self.warnings,
            "alternatives": self.alternatives,
            "metadata": self.metadata,
        }

    def to_json(self) -> str:
        """Convert to JSON string."""
        import json
        return json.dumps(self.to_dict(), indent=2, default=str)
```

### 2.2 Request/Response Models

```python
from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any


class ContextGenerateRequest(BaseModel):
    """Request to generate context for a question."""

    question: str = Field(
        ...,
        min_length=3,
        max_length=2000,
        description="Natural language question to generate context for"
    )
    user_context: Optional[Dict[str, Any]] = Field(
        default=None,
        description="User context (role, department, permissions)"
    )
    max_tables: int = Field(
        default=10,
        ge=1,
        le=50,
        description="Maximum tables to recommend"
    )
    max_examples: int = Field(
        default=5,
        ge=0,
        le=20,
        description="Maximum example queries to include"
    )
    include_sample_values: bool = Field(
        default=True,
        description="Include sample column values"
    )
    output_format: str = Field(
        default="standard",
        description="Output format: standard, google_ca, openai, anthropic"
    )

    class Config:
        json_schema_extra = {
            "example": {
                "question": "What is customer lifetime value by region for enterprise customers?",
                "user_context": {
                    "role": "Sales Analyst",
                    "department": "Sales",
                    "region": "North America"
                },
                "max_tables": 10,
                "max_examples": 5,
                "output_format": "standard"
            }
        }


class ContextGenerateResponse(BaseModel):
    """Response from context generation."""

    success: bool
    context: Optional[Dict[str, Any]]
    errors: List[str] = Field(default_factory=list)
    processing_time_ms: float

    class Config:
        json_schema_extra = {
            "example": {
                "success": True,
                "context": {"question": "...", "confidence": 0.92, "...": "..."},
                "errors": [],
                "processing_time_ms": 245.3
            }
        }


class TermLookupRequest(BaseModel):
    """Request to look up a business term."""

    term: str = Field(..., min_length=1, description="Term to look up")
    include_related: bool = Field(default=True, description="Include related terms")
    include_mappings: bool = Field(default=True, description="Include data mappings")


class TermLookupResponse(BaseModel):
    """Response from term lookup."""

    term: str
    found: bool
    matches: List[Dict[str, Any]]
    related_terms: List[Dict[str, Any]] = Field(default_factory=list)
    column_mappings: List[Dict[str, Any]] = Field(default_factory=list)


class SQLValidateRequest(BaseModel):
    """Request to validate generated SQL."""

    sql: str = Field(..., description="SQL query to validate")
    expected_tables: List[str] = Field(
        default_factory=list,
        description="Tables expected in the query"
    )
    question: Optional[str] = Field(
        default=None,
        description="Original question for semantic validation"
    )


class SQLValidateResponse(BaseModel):
    """Response from SQL validation."""

    valid: bool
    syntax_valid: bool
    tables_match: bool
    semantic_confidence: float
    issues: List[str] = Field(default_factory=list)
    suggestions: List[str] = Field(default_factory=list)
```

---

## 3. Graph Traversal Strategy

### 3.1 Overview

The context generation follows a **multi-layer traversal strategy** that moves from abstract business concepts to concrete physical data:

```
┌─────────────────────────────────────────────────────────────────┐
│                        NATURAL LANGUAGE                          │
│  "What is customer lifetime value by region for enterprise?"    │
└─────────────────────────────────────────────────────────────────┘
                                  │
                                  ▼
┌─────────────────────────────────────────────────────────────────┐
│              Step 1: CONCEPT EXTRACTION (NLP)                    │
│                                                                  │
│  Concepts:                                                       │
│  • "customer lifetime value" → metric                            │
│  • "region" → dimension                                          │
│  • "enterprise" → filter                                         │
│  • "customers" → entity                                          │
└─────────────────────────────────────────────────────────────────┘
                                  │
                                  ▼
┌─────────────────────────────────────────────────────────────────┐
│              Step 2: BUSINESS LAYER (Glossary)                   │
│                                                                  │
│  Glossary Matches:                                               │
│  • "Customer Lifetime Value" (CLV) → term:clv_definition         │
│  • "Region" → term:geographic_region                             │
│  • "Enterprise Customer" → term:enterprise_segment               │
│                                                                  │
│  Graph Pattern: MATCH (t:GLOSSARY_TERM) WHERE t.name =~ $concept│
└─────────────────────────────────────────────────────────────────┘
                                  │
                                  ▼
┌─────────────────────────────────────────────────────────────────┐
│              Step 3: SEMANTIC LAYER (Models)                     │
│                                                                  │
│  Term → Implementation Mapping:                                  │
│  • term:clv_definition DEFINES column:customers.clv              │
│  • term:geographic_region DEFINES column:customers.region        │
│  • term:enterprise_segment: "segment = 'enterprise'"             │
│                                                                  │
│  Graph Pattern: MATCH (t:GLOSSARY_TERM)-[:DEFINES]->(c:COLUMN)  │
└─────────────────────────────────────────────────────────────────┘
                                  │
                                  ▼
┌─────────────────────────────────────────────────────────────────┐
│              Step 4: LOGICAL LAYER (dbt/Views)                   │
│                                                                  │
│  Find Logical Models:                                            │
│  • column:customers.clv ← dbt_model:dim_customers               │
│  • column:customers.region ← dbt_model:dim_customers            │
│                                                                  │
│  Graph Pattern: MATCH (c:COLUMN)<-[:HAS_COLUMN]-(m:DBT_MODEL)   │
└─────────────────────────────────────────────────────────────────┘
                                  │
                                  ▼
┌─────────────────────────────────────────────────────────────────┐
│              Step 5: PHYSICAL LAYER (Tables)                     │
│                                                                  │
│  Trace to Physical Storage:                                      │
│  • dbt_model:dim_customers → table:analytics.customers          │
│  • Get column metadata, statistics, sample values               │
│                                                                  │
│  Graph Pattern: MATCH (m:DBT_MODEL)-[:DERIVES_FROM]->(t:TABLE)  │
└─────────────────────────────────────────────────────────────────┘
                                  │
                                  ▼
┌─────────────────────────────────────────────────────────────────┐
│              Step 6: JOIN PATH COMPUTATION                       │
│                                                                  │
│  Find Optimal Joins:                                             │
│  • If multiple tables: compute shortest paths                    │
│  • Prefer FK relationships, then naming patterns                 │
│  • Score by fanout, data quality, usage frequency                │
│                                                                  │
│  Graph Pattern: MATCH path = shortestPath((a)-[*..5]-(b))       │
└─────────────────────────────────────────────────────────────────┘
                                  │
                                  ▼
┌─────────────────────────────────────────────────────────────────┐
│              Step 7: CONTEXT ASSEMBLY                            │
│                                                                  │
│  Assemble ContextPackage:                                        │
│  • Merge all findings                                            │
│  • Apply user context (filters, permissions)                     │
│  • Add example queries from similar patterns                     │
│  • Generate LLM-optimized prompt                                 │
│  • Compute overall confidence                                    │
└─────────────────────────────────────────────────────────────────┘
```

### 3.2 Step-by-Step Implementation

#### Step 1: Concept Extraction

```python
class ConceptExtractor:
    """
    Extracts business concepts from natural language questions.

    Uses a combination of:
    - Named Entity Recognition (NER) for business terms
    - Keyword extraction for metrics and dimensions
    - Pattern matching for filters and conditions
    """

    # Common metric indicators
    METRIC_PATTERNS = [
        r"(total|sum|count|average|avg|mean|max|min|median)\s+(?:of\s+)?(\w+)",
        r"(revenue|sales|profit|cost|price|value|amount|quantity)",
        r"(\w+)\s+(rate|ratio|percentage|%)",
    ]

    # Dimension indicators
    DIMENSION_PATTERNS = [
        r"by\s+(\w+)",
        r"per\s+(\w+)",
        r"for\s+each\s+(\w+)",
        r"grouped?\s+by\s+(\w+)",
    ]

    # Filter indicators
    FILTER_PATTERNS = [
        r"for\s+(\w+)\s+customers?",
        r"where\s+(.+?)(?:\s+and|\s+or|\s*$)",
        r"only\s+(\w+)",
        r"(active|inactive|current|past|new|existing)\s+(\w+)",
    ]

    # Temporal patterns
    TEMPORAL_PATTERNS = [
        r"(this|last|next)\s+(day|week|month|quarter|year)",
        r"(yesterday|today|tomorrow)",
        r"in\s+(\d{4})",
        r"(ytd|mtd|qtd)",
        r"(last|past)\s+(\d+)\s+(days?|weeks?|months?|years?)",
    ]

    async def extract(self, question: str) -> List[BusinessConcept]:
        """Extract business concepts from question."""
        concepts = []

        # Normalize question
        question_lower = question.lower()

        # Extract metrics
        concepts.extend(self._extract_metrics(question, question_lower))

        # Extract dimensions
        concepts.extend(self._extract_dimensions(question, question_lower))

        # Extract filters
        concepts.extend(self._extract_filters(question, question_lower))

        # Extract temporal references
        concepts.extend(self._extract_temporal(question, question_lower))

        # Deduplicate and rank
        concepts = self._deduplicate_concepts(concepts)

        return concepts

    def _extract_metrics(self, question: str, question_lower: str) -> List[BusinessConcept]:
        """Extract metric-related concepts."""
        concepts = []
        for pattern in self.METRIC_PATTERNS:
            import re
            for match in re.finditer(pattern, question_lower):
                concepts.append(BusinessConcept(
                    concept=match.group(0),
                    original_text=question[match.start():match.end()],
                    position=match.start(),
                    type="metric",
                    confidence=0.8,
                ))
        return concepts

    # Similar implementations for dimensions, filters, temporal...
```

#### Step 2: Business Layer Matching

```python
class GlossaryMatcher:
    """
    Matches extracted concepts to glossary terms in the knowledge graph.

    Uses multiple matching strategies:
    1. Exact match on term name
    2. Synonym matching
    3. Fuzzy matching for misspellings
    4. Related term expansion
    """

    async def match_concepts(
        self,
        concepts: List[BusinessConcept],
        storage: "Neo4jAdapter",
    ) -> Dict[str, List[GlossaryTermMatch]]:
        """
        Match concepts to glossary terms.

        Returns dict mapping concept text to list of term matches.
        """
        matches = {}

        for concept in concepts:
            concept_matches = await self._match_single_concept(concept, storage)
            matches[concept.concept] = concept_matches

        return matches

    async def _match_single_concept(
        self,
        concept: BusinessConcept,
        storage: "Neo4jAdapter",
    ) -> List[GlossaryTermMatch]:
        """Match a single concept to glossary terms."""

        # Strategy 1: Exact match
        query_exact = """
        MATCH (t:GLOSSARY_TERM)
        WHERE toLower(t.display_name) = toLower($concept)
           OR toLower(t.name) CONTAINS toLower($concept)
        RETURN t.canonical_id as term_id,
               t.display_name as term_name,
               t.description as definition,
               'exact' as match_type,
               1.0 as confidence
        LIMIT 5
        """

        exact_results = storage.execute_query(query_exact, {"concept": concept.concept})

        if exact_results:
            return [self._result_to_match(r) for r in exact_results]

        # Strategy 2: Synonym match
        query_synonym = """
        MATCH (t1:GLOSSARY_TERM)-[:SYNONYM_OF]-(t2:GLOSSARY_TERM)
        WHERE toLower(t1.display_name) = toLower($concept)
        RETURN t2.canonical_id as term_id,
               t2.display_name as term_name,
               t2.description as definition,
               'synonym' as match_type,
               0.9 as confidence
        LIMIT 5
        """

        synonym_results = storage.execute_query(query_synonym, {"concept": concept.concept})

        if synonym_results:
            return [self._result_to_match(r) for r in synonym_results]

        # Strategy 3: Fuzzy match
        query_fuzzy = """
        CALL db.index.fulltext.queryNodes('glossary_term_search', $concept)
        YIELD node, score
        WHERE score > 0.5
        RETURN node.canonical_id as term_id,
               node.display_name as term_name,
               node.description as definition,
               'fuzzy' as match_type,
               score * 0.8 as confidence
        LIMIT 5
        """

        fuzzy_results = storage.execute_query(query_fuzzy, {"concept": concept.concept})

        return [self._result_to_match(r) for r in fuzzy_results]

    def _result_to_match(self, result: Dict) -> GlossaryTermMatch:
        return GlossaryTermMatch(
            term_id=result["term_id"],
            term_name=result["term_name"],
            definition=result["definition"] or "",
            match_type=result["match_type"],
            match_confidence=result["confidence"],
        )
```

#### Step 3: Semantic Layer Traversal

```python
class SemanticResolver:
    """
    Resolves glossary terms to their data implementations.

    Traverses DEFINES relationships from terms to columns,
    collecting calculation logic and data references.
    """

    async def resolve_terms(
        self,
        term_matches: Dict[str, List[GlossaryTermMatch]],
        storage: "Neo4jAdapter",
    ) -> List[SemanticMapping]:
        """Resolve term matches to semantic mappings."""

        mappings = []

        for concept_text, terms in term_matches.items():
            for term in terms:
                mapping = await self._resolve_term(concept_text, term, storage)
                if mapping:
                    mappings.append(mapping)

        return mappings

    async def _resolve_term(
        self,
        concept_text: str,
        term: GlossaryTermMatch,
        storage: "Neo4jAdapter",
    ) -> Optional[SemanticMapping]:
        """Resolve a single term to its data implementation."""

        # Find columns/tables defined by this term
        query = """
        MATCH (t:GLOSSARY_TERM {canonical_id: $term_id})
        OPTIONAL MATCH (t)-[:DEFINES]->(c:COLUMN)
        OPTIONAL MATCH (c)<-[:HAS_COLUMN]-(table)
        RETURN t.display_name as term_name,
               t.description as definition,
               collect(DISTINCT c.canonical_id) as columns,
               collect(DISTINCT table.canonical_id) as tables,
               collect(DISTINCT c.name) as column_names
        """

        results = storage.execute_query(query, {"term_id": term.term_id})

        if not results or not results[0]["columns"]:
            return None

        result = results[0]

        # Build SQL expression from column mapping
        sql_expr = None
        if result["column_names"]:
            # Simple case: single column
            if len(result["column_names"]) == 1:
                sql_expr = result["column_names"][0]
            else:
                # Multiple columns - might be a calculation
                sql_expr = ", ".join(result["column_names"])

        return SemanticMapping(
            concept=BusinessConcept(
                concept=concept_text,
                original_text=concept_text,
                position=0,
                type="metric",
            ),
            glossary_term=term,
            sql_expression=sql_expr,
            column_references=result["columns"],
            model_references=result["tables"],
            confidence=term.match_confidence,
        )
```

#### Step 4-5: Logical to Physical Layer

```python
class PhysicalResolver:
    """
    Resolves semantic references to physical tables and columns.

    Traces through dbt models, views, and transformations
    to find the actual tables to query.
    """

    async def resolve_to_physical(
        self,
        mappings: List[SemanticMapping],
        storage: "Neo4jAdapter",
    ) -> List[TableRecommendation]:
        """Resolve semantic mappings to physical tables."""

        # Collect all column/model references
        all_refs = set()
        for mapping in mappings:
            all_refs.update(mapping.column_references)
            all_refs.update(mapping.model_references)

        if not all_refs:
            return []

        # Trace to physical tables
        query = """
        UNWIND $refs as ref_id
        MATCH (ref {canonical_id: ref_id})

        // Follow different paths based on entity type
        OPTIONAL MATCH (ref)<-[:HAS_COLUMN]-(table:TABLE)
        OPTIONAL MATCH (ref)-[:DERIVES_FROM*1..3]->(source:TABLE)
        OPTIONAL MATCH (ref)-[:DEPENDS_ON*1..3]->(:DBT_SOURCE)-[:SOURCES_FROM]->(source2:TABLE)

        WITH coalesce(table, ref, source, source2) as physical_table
        WHERE physical_table:TABLE OR physical_table:VIEW

        MATCH (physical_table)-[:HAS_COLUMN]->(col:COLUMN)

        RETURN physical_table.canonical_id as table_id,
               physical_table.name as table_name,
               physical_table.description as description,
               physical_table.row_count as row_count,
               collect({
                   canonical_id: col.canonical_id,
                   name: col.name,
                   data_type: col.data_type,
                   description: col.description,
                   is_pk: coalesce(col.is_primary_key, false),
                   is_fk: coalesce(col.is_foreign_key, false)
               }) as columns
        """

        results = storage.execute_query(query, {"refs": list(all_refs)})

        # Build table recommendations
        recommendations = []
        for result in results:
            columns = [
                ColumnInfo(
                    canonical_id=c["canonical_id"],
                    name=c["name"],
                    data_type=c["data_type"],
                    description=c.get("description"),
                    is_primary_key=c.get("is_pk", False),
                    is_foreign_key=c.get("is_fk", False),
                )
                for c in result["columns"]
            ]

            recommendations.append(TableRecommendation(
                canonical_id=result["table_id"],
                name=result["table_name"],
                description=result.get("description"),
                relevance_score=0.9,  # High relevance since directly mapped
                relevance_reason="Directly mapped from glossary term",
                columns=columns,
                row_count=result.get("row_count"),
            ))

        return recommendations
```

#### Step 6: Join Path Computation

```python
class JoinPathFinder:
    """
    Finds optimal join paths between tables.

    Uses multiple strategies:
    1. Foreign key relationships
    2. Column naming conventions
    3. Historical query patterns
    4. Graph shortest path
    """

    async def find_join_paths(
        self,
        tables: List[str],
        storage: "Neo4jAdapter",
    ) -> List[JoinPath]:
        """Find optimal join paths between tables."""

        if len(tables) <= 1:
            return []

        paths = []

        # Find paths between each pair of tables
        for i, table1 in enumerate(tables):
            for table2 in tables[i+1:]:
                path = await self._find_path_between(table1, table2, storage)
                if path:
                    paths.append(path)

        # If we have multiple tables, find a combined path
        if len(tables) > 2:
            combined = await self._find_spanning_path(tables, storage)
            if combined:
                paths.insert(0, combined)  # Prioritize combined path

        return paths

    async def _find_path_between(
        self,
        table1: str,
        table2: str,
        storage: "Neo4jAdapter",
    ) -> Optional[JoinPath]:
        """Find join path between two tables."""

        # Strategy 1: Direct FK relationship
        query_fk = """
        MATCH (t1 {canonical_id: $table1})-[:HAS_COLUMN]->(c1:COLUMN)
              -[:FOREIGN_KEY]->(c2:COLUMN)<-[:HAS_COLUMN]-(t2 {canonical_id: $table2})
        RETURN c1.canonical_id as left_col,
               c2.canonical_id as right_col,
               c1.name as left_name,
               c2.name as right_name,
               'foreign_key' as source
        LIMIT 1
        """

        fk_results = storage.execute_query(query_fk, {
            "table1": table1,
            "table2": table2,
        })

        if fk_results:
            r = fk_results[0]
            return JoinPath(
                tables=[table1, table2],
                conditions=[JoinCondition(
                    left_column=r["left_col"],
                    right_column=r["right_col"],
                    join_type="INNER",
                    confidence=1.0,
                    source="foreign_key",
                )],
                path_confidence=1.0,
                path_length=1,
            )

        # Strategy 2: Column naming convention
        query_naming = """
        MATCH (t1 {canonical_id: $table1})-[:HAS_COLUMN]->(c1:COLUMN)
        MATCH (t2 {canonical_id: $table2})-[:HAS_COLUMN]->(c2:COLUMN)
        WHERE c1.name = c2.name
          AND (c1.name ENDS WITH '_id' OR c1.name ENDS WITH '_key')
        RETURN c1.canonical_id as left_col,
               c2.canonical_id as right_col,
               c1.name as column_name,
               'naming_convention' as source
        LIMIT 1
        """

        naming_results = storage.execute_query(query_naming, {
            "table1": table1,
            "table2": table2,
        })

        if naming_results:
            r = naming_results[0]
            return JoinPath(
                tables=[table1, table2],
                conditions=[JoinCondition(
                    left_column=r["left_col"],
                    right_column=r["right_col"],
                    join_type="INNER",
                    confidence=0.8,
                    source="naming_convention",
                )],
                path_confidence=0.8,
                path_length=1,
            )

        # Strategy 3: Graph shortest path (through intermediate tables)
        query_shortest = """
        MATCH path = shortestPath(
            (t1 {canonical_id: $table1})-[:HAS_COLUMN|FOREIGN_KEY|REFERENCES*..6]-
            (t2 {canonical_id: $table2})
        )
        RETURN [n in nodes(path) | n.canonical_id] as node_ids,
               length(path) as path_length
        LIMIT 1
        """

        shortest_results = storage.execute_query(query_shortest, {
            "table1": table1,
            "table2": table2,
        })

        if shortest_results:
            r = shortest_results[0]
            # Lower confidence for longer paths
            confidence = max(0.3, 1.0 - (r["path_length"] * 0.15))
            return JoinPath(
                tables=[table1, table2],
                conditions=[],  # Would need more complex extraction
                path_confidence=confidence,
                path_length=r["path_length"],
            )

        return None

    async def _find_spanning_path(
        self,
        tables: List[str],
        storage: "Neo4jAdapter",
    ) -> Optional[JoinPath]:
        """Find a path that connects all tables."""
        # Implementation would use minimum spanning tree algorithm
        # on the table relationship graph
        pass
```

#### Step 7: Context Assembly

```python
class ContextAssembler:
    """
    Assembles all components into a complete ContextPackage.

    Responsible for:
    - Merging results from all traversal steps
    - Applying user context (personalization)
    - Finding similar example queries
    - Computing overall confidence
    - Generating LLM-optimized prompt
    """

    async def assemble(
        self,
        question: str,
        concepts: List[BusinessConcept],
        mappings: List[SemanticMapping],
        tables: List[TableRecommendation],
        join_paths: List[JoinPath],
        user_context: Optional[UserContext],
        storage: "Neo4jAdapter",
    ) -> ContextPackage:
        """Assemble complete context package."""

        # Find example queries
        examples = await self._find_example_queries(question, tables, storage)

        # Apply user context
        if user_context:
            tables = self._apply_user_context(tables, user_context)

        # Detect intents
        intents = self._detect_intents(question, concepts)

        # Compute overall confidence
        confidence = self._compute_confidence(mappings, tables, join_paths)
        confidence_level = self._categorize_confidence(confidence)

        # Generate LLM prompt
        prompt_context = self._generate_prompt_context(
            question, concepts, mappings, tables, join_paths, examples
        )

        # Collect warnings
        warnings = self._collect_warnings(mappings, tables, join_paths)

        return ContextPackage(
            question=question,
            confidence=confidence,
            confidence_level=confidence_level,
            business_concepts=concepts,
            semantic_mappings=mappings,
            recommended_tables=tables,
            join_paths=join_paths,
            example_queries=examples,
            prompt_context=prompt_context,
            user_context=user_context,
            intents=intents,
            warnings=warnings,
            metadata={
                "generated_at": datetime.utcnow().isoformat(),
                "tables_considered": len(tables),
                "concepts_extracted": len(concepts),
            },
        )

    async def _find_example_queries(
        self,
        question: str,
        tables: List[TableRecommendation],
        storage: "Neo4jAdapter",
    ) -> List[ExampleQuery]:
        """Find similar historical queries."""

        # Query for similar questions from query log
        table_ids = [t.canonical_id for t in tables]

        query = """
        MATCH (q:QUERY)-[:READS_FROM]->(t:TABLE)
        WHERE t.canonical_id IN $table_ids
          AND q.natural_language IS NOT NULL
        RETURN q.natural_language as question,
               q.sql as sql,
               q.success_rate as success_rate,
               collect(t.canonical_id) as tables_used
        ORDER BY q.execution_count DESC
        LIMIT 10
        """

        results = storage.execute_query(query, {"table_ids": table_ids})

        examples = []
        for r in results:
            # Compute similarity score (simple keyword overlap)
            similarity = self._compute_similarity(question, r["question"])
            if similarity > 0.3:
                examples.append(ExampleQuery(
                    natural_language=r["question"],
                    sql=r["sql"],
                    similarity_score=similarity,
                    tables_used=r["tables_used"],
                    verified=True,
                    success_rate=r.get("success_rate"),
                ))

        # Sort by similarity and return top N
        examples.sort(key=lambda e: e.similarity_score, reverse=True)
        return examples[:5]

    def _generate_prompt_context(
        self,
        question: str,
        concepts: List[BusinessConcept],
        mappings: List[SemanticMapping],
        tables: List[TableRecommendation],
        join_paths: List[JoinPath],
        examples: List[ExampleQuery],
    ) -> str:
        """Generate LLM-optimized prompt context."""

        lines = [
            "# Database Context for SQL Generation",
            "",
            "## Question",
            f'"{question}"',
            "",
            "## Business Terms Identified",
        ]

        for concept in concepts:
            lines.append(f"- **{concept.concept}** ({concept.type})")
            for mapping in mappings:
                if mapping.concept.concept == concept.concept:
                    if mapping.glossary_term:
                        lines.append(f"  - Definition: {mapping.glossary_term.definition}")
                    if mapping.sql_expression:
                        lines.append(f"  - Maps to: `{mapping.sql_expression}`")

        lines.extend([
            "",
            "## Available Tables",
        ])

        for table in tables[:5]:  # Top 5 tables
            lines.append(f"### {table.name}")
            lines.append(f"Relevance: {table.relevance_score:.0%} - {table.relevance_reason}")
            if table.description:
                lines.append(f"Description: {table.description}")
            lines.append("Columns:")
            for col in table.columns[:10]:  # Top 10 columns
                col_info = f"  - `{col.name}` ({col.data_type})"
                if col.description:
                    col_info += f" - {col.description}"
                lines.append(col_info)
            lines.append("")

        if join_paths:
            lines.extend([
                "## Recommended Joins",
            ])
            for path in join_paths[:3]:
                if path.conditions:
                    for cond in path.conditions:
                        lines.append(
                            f"- JOIN ON `{cond.left_column}` = `{cond.right_column}` "
                            f"(confidence: {cond.confidence:.0%})"
                        )

        if examples:
            lines.extend([
                "",
                "## Similar Query Examples",
            ])
            for ex in examples[:3]:
                lines.append(f"Q: {ex.natural_language}")
                lines.append(f"```sql")
                lines.append(ex.sql)
                lines.append("```")
                lines.append("")

        return "\n".join(lines)

    def _compute_confidence(
        self,
        mappings: List[SemanticMapping],
        tables: List[TableRecommendation],
        join_paths: List[JoinPath],
    ) -> float:
        """Compute overall context confidence."""

        if not mappings and not tables:
            return 0.0

        scores = []

        # Mapping confidence (40% weight)
        if mappings:
            avg_mapping = sum(m.confidence for m in mappings) / len(mappings)
            scores.append(avg_mapping * 0.4)

        # Table relevance (40% weight)
        if tables:
            avg_table = sum(t.relevance_score for t in tables) / len(tables)
            scores.append(avg_table * 0.4)

        # Join path confidence (20% weight)
        if join_paths:
            avg_join = sum(j.path_confidence for j in join_paths) / len(join_paths)
            scores.append(avg_join * 0.2)
        elif len(tables) == 1:
            scores.append(0.2)  # Single table, no joins needed

        return sum(scores)

    def _categorize_confidence(self, confidence: float) -> ConfidenceLevel:
        """Categorize confidence into levels."""
        if confidence > 0.85:
            return ConfidenceLevel.HIGH
        elif confidence > 0.6:
            return ConfidenceLevel.MEDIUM
        elif confidence > 0.4:
            return ConfidenceLevel.LOW
        else:
            return ConfidenceLevel.UNCERTAIN
```

---

## 4. API Design

### 4.1 Endpoint Specification

```
/api/v1/context/
├── POST /generate              # Generate context for a question
├── GET  /terms/{term}          # Look up a business term
├── POST /sql/validate          # Validate generated SQL
├── GET  /tables/recommend      # Get table recommendations
├── POST /explain               # Explain a recommendation
└── GET  /health                # API health check
```

### 4.2 POST /api/v1/context/generate

**Description**: Generate a complete context package for a natural language question.

**Request Body**:
```json
{
  "question": "What is customer lifetime value by region for enterprise customers?",
  "user_context": {
    "user_id": "analyst-123",
    "role": "Sales Analyst",
    "department": "Sales",
    "region": "North America",
    "permissions": ["analytics.*", "customers.*"]
  },
  "max_tables": 10,
  "max_examples": 5,
  "include_sample_values": true,
  "output_format": "standard"
}
```

**Response** (200 OK):
```json
{
  "success": true,
  "context": {
    "question": "What is customer lifetime value by region for enterprise customers?",
    "confidence": 0.92,
    "confidence_level": "high",
    "business_concepts": [
      {
        "concept": "customer lifetime value",
        "original_text": "customer lifetime value",
        "position": 8,
        "type": "metric",
        "synonyms": ["CLV", "LTV", "lifetime value"],
        "confidence": 0.95
      },
      {
        "concept": "region",
        "original_text": "by region",
        "position": 38,
        "type": "dimension",
        "synonyms": ["geography", "territory"],
        "confidence": 0.98
      },
      {
        "concept": "enterprise customers",
        "original_text": "enterprise customers",
        "position": 51,
        "type": "filter",
        "synonyms": ["enterprise segment", "large accounts"],
        "confidence": 0.90
      }
    ],
    "semantic_mappings": [
      {
        "concept": {
          "concept": "customer lifetime value",
          "type": "metric"
        },
        "glossary_term": {
          "term_id": "dataplex:term:project/us-central1/business-glossary/clv",
          "term_name": "Customer Lifetime Value",
          "definition": "Total revenue expected from a customer over their entire relationship with the company, calculated as average purchase value * purchase frequency * customer lifespan.",
          "match_type": "exact",
          "match_confidence": 1.0
        },
        "sql_expression": "clv",
        "column_references": ["bigquery:analytics.customers.clv"],
        "model_references": ["dbt:dim_customers"],
        "calculation_notes": "Pre-calculated field in dim_customers table",
        "confidence": 0.95
      },
      {
        "concept": {
          "concept": "region",
          "type": "dimension"
        },
        "glossary_term": {
          "term_id": "dataplex:term:project/us-central1/business-glossary/region",
          "term_name": "Geographic Region",
          "definition": "Sales territory classification based on customer location.",
          "match_type": "exact",
          "match_confidence": 1.0
        },
        "sql_expression": "region",
        "column_references": ["bigquery:analytics.customers.region"],
        "model_references": ["dbt:dim_customers"],
        "confidence": 0.98
      },
      {
        "concept": {
          "concept": "enterprise customers",
          "type": "filter"
        },
        "glossary_term": {
          "term_id": "dataplex:term:project/us-central1/business-glossary/enterprise",
          "term_name": "Enterprise Segment",
          "definition": "Customer segment for accounts with ARR > $100,000",
          "match_type": "exact",
          "match_confidence": 0.95
        },
        "sql_expression": "segment = 'enterprise'",
        "column_references": ["bigquery:analytics.customers.segment"],
        "model_references": ["dbt:dim_customers"],
        "confidence": 0.90
      }
    ],
    "recommended_tables": [
      {
        "canonical_id": "bigquery:analytics.customers",
        "name": "analytics.customers",
        "description": "Customer dimension table with demographic and financial metrics",
        "relevance_score": 0.98,
        "relevance_reason": "Contains CLV, region, and segment columns directly mapped from glossary",
        "columns": [
          {
            "canonical_id": "bigquery:analytics.customers.customer_id",
            "name": "customer_id",
            "data_type": "STRING",
            "description": "Unique customer identifier",
            "is_primary_key": true
          },
          {
            "canonical_id": "bigquery:analytics.customers.clv",
            "name": "clv",
            "data_type": "FLOAT64",
            "description": "Customer Lifetime Value",
            "sample_values": ["1234.56", "5678.90", "9012.34"],
            "business_terms": ["Customer Lifetime Value"]
          },
          {
            "canonical_id": "bigquery:analytics.customers.region",
            "name": "region",
            "data_type": "STRING",
            "description": "Geographic region",
            "sample_values": ["North America", "EMEA", "APAC"],
            "business_terms": ["Geographic Region"]
          },
          {
            "canonical_id": "bigquery:analytics.customers.segment",
            "name": "segment",
            "data_type": "STRING",
            "description": "Customer segment classification",
            "sample_values": ["enterprise", "mid-market", "smb"],
            "business_terms": ["Enterprise Segment"]
          }
        ],
        "row_count": 150000,
        "quality_score": 0.95,
        "usage_frequency": 1250,
        "recommended_filters": ["segment = 'enterprise'"],
        "warnings": []
      }
    ],
    "join_paths": [],
    "example_queries": [
      {
        "natural_language": "What is the average CLV by customer segment?",
        "sql": "SELECT segment, AVG(clv) as avg_clv FROM analytics.customers GROUP BY segment ORDER BY avg_clv DESC",
        "similarity_score": 0.75,
        "tables_used": ["bigquery:analytics.customers"],
        "verified": true,
        "success_rate": 0.98
      },
      {
        "natural_language": "Show me CLV distribution across regions",
        "sql": "SELECT region, COUNT(*) as customer_count, AVG(clv) as avg_clv, SUM(clv) as total_clv FROM analytics.customers GROUP BY region",
        "similarity_score": 0.82,
        "tables_used": ["bigquery:analytics.customers"],
        "verified": true,
        "success_rate": 0.95
      }
    ],
    "prompt_context": "# Database Context for SQL Generation\n\n## Question\n\"What is customer lifetime value by region for enterprise customers?\"\n\n## Business Terms Identified\n- **customer lifetime value** (metric)\n  - Definition: Total revenue expected from a customer over their entire relationship...\n  - Maps to: `clv`\n- **region** (dimension)\n  - Definition: Sales territory classification based on customer location.\n  - Maps to: `region`\n- **enterprise customers** (filter)\n  - Definition: Customer segment for accounts with ARR > $100,000\n  - Maps to: `segment = 'enterprise'`\n\n## Available Tables\n### analytics.customers\nRelevance: 98% - Contains CLV, region, and segment columns directly mapped from glossary\nColumns:\n  - `customer_id` (STRING) - Unique customer identifier\n  - `clv` (FLOAT64) - Customer Lifetime Value\n  - `region` (STRING) - Geographic region\n  - `segment` (STRING) - Customer segment classification\n\n## Similar Query Examples\nQ: What is the average CLV by customer segment?\n```sql\nSELECT segment, AVG(clv) as avg_clv FROM analytics.customers GROUP BY segment ORDER BY avg_clv DESC\n```",
    "user_context": {
      "user_id": "analyst-123",
      "role": "Sales Analyst",
      "department": "Sales",
      "region": "North America"
    },
    "intents": ["aggregate", "group", "filter"],
    "warnings": [],
    "alternatives": [],
    "metadata": {
      "generated_at": "2026-01-10T14:30:00Z",
      "tables_considered": 1,
      "concepts_extracted": 3,
      "processing_time_ms": 245
    }
  },
  "errors": [],
  "processing_time_ms": 245.3
}
```

**Error Response** (400 Bad Request):
```json
{
  "success": false,
  "context": null,
  "errors": [
    "Question is too short (minimum 3 characters)",
    "Invalid output_format: 'xml' (valid: standard, google_ca, openai, anthropic)"
  ],
  "processing_time_ms": 12.5
}
```

### 4.3 GET /api/v1/context/terms/{term}

**Description**: Look up a specific business term and its mappings.

**Path Parameters**:
- `term` (string, required): The term to look up (URL-encoded)

**Query Parameters**:
- `include_related` (bool, default: true): Include related terms
- `include_mappings` (bool, default: true): Include data mappings

**Example Request**:
```
GET /api/v1/context/terms/customer%20lifetime%20value?include_related=true
```

**Response** (200 OK):
```json
{
  "term": "customer lifetime value",
  "found": true,
  "matches": [
    {
      "term_id": "dataplex:term:project/us-central1/business-glossary/clv",
      "term_name": "Customer Lifetime Value",
      "definition": "Total revenue expected from a customer over their entire relationship with the company",
      "category": "Financial Metrics",
      "synonyms": ["CLV", "LTV", "lifetime value"],
      "match_confidence": 1.0
    }
  ],
  "related_terms": [
    {
      "term_id": "dataplex:term:project/us-central1/business-glossary/arpu",
      "term_name": "Average Revenue Per User",
      "relationship": "RELATED_TO",
      "definition": "Average revenue generated per active user"
    },
    {
      "term_id": "dataplex:term:project/us-central1/business-glossary/churn",
      "term_name": "Customer Churn Rate",
      "relationship": "RELATED_TO",
      "definition": "Percentage of customers who stop using the product"
    }
  ],
  "column_mappings": [
    {
      "column_id": "bigquery:analytics.customers.clv",
      "column_name": "clv",
      "table_name": "analytics.customers",
      "data_type": "FLOAT64",
      "confidence": 1.0
    },
    {
      "column_id": "bigquery:analytics.customer_metrics.lifetime_value",
      "column_name": "lifetime_value",
      "table_name": "analytics.customer_metrics",
      "data_type": "FLOAT64",
      "confidence": 0.9
    }
  ]
}
```

**Response** (404 Not Found):
```json
{
  "term": "nonexistent term",
  "found": false,
  "matches": [],
  "related_terms": [],
  "column_mappings": [],
  "suggestions": [
    "Did you mean: 'customer value'?",
    "Did you mean: 'lifetime revenue'?"
  ]
}
```

### 4.4 POST /api/v1/context/sql/validate

**Description**: Validate generated SQL against the context.

**Request Body**:
```json
{
  "sql": "SELECT region, AVG(clv) as avg_clv FROM analytics.customers WHERE segment = 'enterprise' GROUP BY region ORDER BY avg_clv DESC",
  "expected_tables": ["bigquery:analytics.customers"],
  "question": "What is customer lifetime value by region for enterprise customers?"
}
```

**Response** (200 OK):
```json
{
  "valid": true,
  "syntax_valid": true,
  "tables_match": true,
  "semantic_confidence": 0.95,
  "issues": [],
  "suggestions": [
    "Consider adding LIMIT clause for performance",
    "Consider using SUM(clv) in addition to AVG(clv) for total CLV"
  ],
  "table_coverage": {
    "expected": ["bigquery:analytics.customers"],
    "found": ["analytics.customers"],
    "missing": [],
    "unexpected": []
  },
  "column_coverage": {
    "referenced": ["region", "clv", "segment"],
    "mapped_to_concepts": {
      "region": "Geographic Region",
      "clv": "Customer Lifetime Value",
      "segment": "Enterprise Segment"
    }
  }
}
```

**Response** (200 OK - with issues):
```json
{
  "valid": false,
  "syntax_valid": true,
  "tables_match": false,
  "semantic_confidence": 0.45,
  "issues": [
    "ERROR: Table 'analytics.customer' not found (did you mean 'analytics.customers'?)",
    "WARNING: Column 'lifetime_value' not found in analytics.customers (did you mean 'clv'?)"
  ],
  "suggestions": [
    "Replace 'analytics.customer' with 'analytics.customers'",
    "Replace 'lifetime_value' with 'clv'"
  ],
  "table_coverage": {
    "expected": ["bigquery:analytics.customers"],
    "found": ["analytics.customer"],
    "missing": ["analytics.customers"],
    "unexpected": ["analytics.customer"]
  }
}
```

---

## 5. Integration Formats

### 5.1 Google Conversational Analytics Format

```python
class GoogleConversationalAnalyticsFormatter:
    """
    Formats context for Google's Conversational Analytics API.

    Google CA expects a specific schema with:
    - dataSource: Database connection info
    - schema: Table and column definitions
    - semanticModel: Metrics, dimensions, relationships
    - sampleQueries: Example SQL patterns
    """

    def format(self, context: ContextPackage) -> Dict[str, Any]:
        """Format context for Google CA."""

        return {
            "dataSource": {
                "type": "BIGQUERY",
                "projectId": self._extract_project_id(context),
            },
            "schema": {
                "tables": [
                    {
                        "name": table.name,
                        "description": table.description,
                        "columns": [
                            {
                                "name": col.name,
                                "type": col.data_type,
                                "description": col.description,
                                "isPrimaryKey": col.is_primary_key,
                                "isForeignKey": col.is_foreign_key,
                                "semanticType": self._get_semantic_type(col),
                            }
                            for col in table.columns
                        ]
                    }
                    for table in context.recommended_tables
                ],
                "relationships": [
                    {
                        "fromTable": path.tables[0],
                        "toTable": path.tables[1],
                        "joinCondition": self._format_join_condition(path),
                    }
                    for path in context.join_paths
                    if len(path.tables) == 2
                ],
            },
            "semanticModel": {
                "metrics": [
                    {
                        "name": mapping.glossary_term.term_name if mapping.glossary_term else mapping.concept.concept,
                        "description": mapping.glossary_term.definition if mapping.glossary_term else "",
                        "expression": mapping.sql_expression,
                        "aggregationType": self._infer_aggregation(mapping),
                    }
                    for mapping in context.semantic_mappings
                    if mapping.concept.type == "metric"
                ],
                "dimensions": [
                    {
                        "name": mapping.glossary_term.term_name if mapping.glossary_term else mapping.concept.concept,
                        "description": mapping.glossary_term.definition if mapping.glossary_term else "",
                        "expression": mapping.sql_expression,
                    }
                    for mapping in context.semantic_mappings
                    if mapping.concept.type == "dimension"
                ],
                "filters": [
                    {
                        "name": mapping.concept.concept,
                        "expression": mapping.sql_expression,
                    }
                    for mapping in context.semantic_mappings
                    if mapping.concept.type == "filter"
                ],
            },
            "sampleQueries": [
                {
                    "question": ex.natural_language,
                    "sql": ex.sql,
                }
                for ex in context.example_queries
            ],
            "businessContext": context.prompt_context,
        }
```

**Example Output**:
```json
{
  "dataSource": {
    "type": "BIGQUERY",
    "projectId": "analytics-prod"
  },
  "schema": {
    "tables": [
      {
        "name": "analytics.customers",
        "description": "Customer dimension table",
        "columns": [
          {
            "name": "customer_id",
            "type": "STRING",
            "description": "Unique customer identifier",
            "isPrimaryKey": true,
            "isForeignKey": false,
            "semanticType": "IDENTIFIER"
          },
          {
            "name": "clv",
            "type": "FLOAT64",
            "description": "Customer Lifetime Value",
            "isPrimaryKey": false,
            "isForeignKey": false,
            "semanticType": "MEASURE"
          },
          {
            "name": "region",
            "type": "STRING",
            "description": "Geographic region",
            "isPrimaryKey": false,
            "isForeignKey": false,
            "semanticType": "DIMENSION"
          }
        ]
      }
    ],
    "relationships": []
  },
  "semanticModel": {
    "metrics": [
      {
        "name": "Customer Lifetime Value",
        "description": "Total revenue expected from a customer over their relationship",
        "expression": "clv",
        "aggregationType": "SUM"
      }
    ],
    "dimensions": [
      {
        "name": "Geographic Region",
        "description": "Sales territory classification",
        "expression": "region"
      }
    ],
    "filters": [
      {
        "name": "enterprise customers",
        "expression": "segment = 'enterprise'"
      }
    ]
  },
  "sampleQueries": [
    {
      "question": "What is the average CLV by customer segment?",
      "sql": "SELECT segment, AVG(clv) as avg_clv FROM analytics.customers GROUP BY segment"
    }
  ],
  "businessContext": "# Database Context..."
}
```

### 5.2 OpenAI Function Calling Format

```python
class OpenAIFunctionFormatter:
    """
    Formats context for OpenAI's function calling API.

    Creates a tool definition that describes the database
    schema and available operations.
    """

    def format(self, context: ContextPackage) -> Dict[str, Any]:
        """Format context for OpenAI function calling."""

        return {
            "tools": [
                {
                    "type": "function",
                    "function": {
                        "name": "query_database",
                        "description": f"Query the database to answer: {context.question}",
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "sql": {
                                    "type": "string",
                                    "description": "SQL query to execute"
                                }
                            },
                            "required": ["sql"]
                        }
                    }
                }
            ],
            "context": {
                "available_tables": [
                    {
                        "name": table.name,
                        "description": table.description,
                        "columns": {
                            col.name: {
                                "type": col.data_type,
                                "description": col.description,
                                "sample_values": col.sample_values[:3],
                            }
                            for col in table.columns
                        }
                    }
                    for table in context.recommended_tables
                ],
                "business_definitions": {
                    mapping.concept.concept: {
                        "definition": mapping.glossary_term.definition if mapping.glossary_term else None,
                        "sql_expression": mapping.sql_expression,
                    }
                    for mapping in context.semantic_mappings
                },
                "join_hints": [
                    f"JOIN {path.tables[0]} with {path.tables[1]} using {self._describe_join(path)}"
                    for path in context.join_paths
                ],
                "examples": [
                    {"question": ex.natural_language, "sql": ex.sql}
                    for ex in context.example_queries[:3]
                ],
            },
            "system_prompt": self._build_system_prompt(context),
        }

    def _build_system_prompt(self, context: ContextPackage) -> str:
        """Build system prompt for OpenAI."""
        return f"""You are a SQL expert. Generate SQL to answer the user's question.

{context.prompt_context}

Important:
- Use only the tables and columns provided
- Apply the business definitions exactly as specified
- Consider the join hints for multi-table queries
- Follow the patterns shown in the examples
- Return only valid SQL, no explanations

Confidence: {context.confidence:.0%}
Warnings: {', '.join(context.warnings) if context.warnings else 'None'}
"""
```

**Example Output**:
```json
{
  "tools": [
    {
      "type": "function",
      "function": {
        "name": "query_database",
        "description": "Query the database to answer: What is customer lifetime value by region for enterprise customers?",
        "parameters": {
          "type": "object",
          "properties": {
            "sql": {
              "type": "string",
              "description": "SQL query to execute"
            }
          },
          "required": ["sql"]
        }
      }
    }
  ],
  "context": {
    "available_tables": [
      {
        "name": "analytics.customers",
        "description": "Customer dimension table",
        "columns": {
          "customer_id": {
            "type": "STRING",
            "description": "Unique customer identifier",
            "sample_values": ["C001", "C002", "C003"]
          },
          "clv": {
            "type": "FLOAT64",
            "description": "Customer Lifetime Value",
            "sample_values": ["1234.56", "5678.90", "9012.34"]
          },
          "region": {
            "type": "STRING",
            "description": "Geographic region",
            "sample_values": ["North America", "EMEA", "APAC"]
          },
          "segment": {
            "type": "STRING",
            "description": "Customer segment",
            "sample_values": ["enterprise", "mid-market", "smb"]
          }
        }
      }
    ],
    "business_definitions": {
      "customer lifetime value": {
        "definition": "Total revenue expected from a customer over their relationship",
        "sql_expression": "clv"
      },
      "region": {
        "definition": "Sales territory classification",
        "sql_expression": "region"
      },
      "enterprise customers": {
        "definition": "Accounts with ARR > $100,000",
        "sql_expression": "segment = 'enterprise'"
      }
    },
    "join_hints": [],
    "examples": [
      {
        "question": "What is the average CLV by customer segment?",
        "sql": "SELECT segment, AVG(clv) as avg_clv FROM analytics.customers GROUP BY segment"
      }
    ]
  },
  "system_prompt": "You are a SQL expert. Generate SQL to answer the user's question..."
}
```

### 5.3 Anthropic Tool Use Format

```python
class AnthropicToolFormatter:
    """
    Formats context for Anthropic's tool use API.

    Creates tool definitions compatible with Claude's
    tool use capabilities.
    """

    def format(self, context: ContextPackage) -> Dict[str, Any]:
        """Format context for Anthropic tool use."""

        return {
            "tools": [
                {
                    "name": "execute_sql",
                    "description": "Execute a SQL query against the analytics database. Use this to answer questions about customer data.",
                    "input_schema": {
                        "type": "object",
                        "properties": {
                            "sql_query": {
                                "type": "string",
                                "description": "The SQL query to execute. Must use tables and columns from the provided schema."
                            },
                            "explanation": {
                                "type": "string",
                                "description": "Brief explanation of what this query does and why it answers the question."
                            }
                        },
                        "required": ["sql_query"]
                    }
                },
                {
                    "name": "lookup_term",
                    "description": "Look up the definition of a business term to understand its meaning and SQL mapping.",
                    "input_schema": {
                        "type": "object",
                        "properties": {
                            "term": {
                                "type": "string",
                                "description": "The business term to look up"
                            }
                        },
                        "required": ["term"]
                    }
                }
            ],
            "system": self._build_system_prompt(context),
            "context_document": context.prompt_context,
        }

    def _build_system_prompt(self, context: ContextPackage) -> str:
        """Build system prompt for Anthropic."""
        return f"""You are a SQL query generator. Your task is to convert natural language questions into accurate SQL queries.

## Database Schema

The following tables are available:

{self._format_tables(context.recommended_tables)}

## Business Glossary

{self._format_glossary(context.semantic_mappings)}

## Instructions

1. Analyze the user's question carefully
2. Map business terms to their SQL equivalents using the glossary
3. Use the execute_sql tool to run your query
4. If unsure about a term, use lookup_term first

Context Confidence: {context.confidence:.0%}

{f"Warnings: {chr(10).join(context.warnings)}" if context.warnings else ""}
"""
```

**Example Output**:
```json
{
  "tools": [
    {
      "name": "execute_sql",
      "description": "Execute a SQL query against the analytics database.",
      "input_schema": {
        "type": "object",
        "properties": {
          "sql_query": {
            "type": "string",
            "description": "The SQL query to execute."
          },
          "explanation": {
            "type": "string",
            "description": "Brief explanation of what this query does."
          }
        },
        "required": ["sql_query"]
      }
    },
    {
      "name": "lookup_term",
      "description": "Look up the definition of a business term.",
      "input_schema": {
        "type": "object",
        "properties": {
          "term": {
            "type": "string",
            "description": "The business term to look up"
          }
        },
        "required": ["term"]
      }
    }
  ],
  "system": "You are a SQL query generator...",
  "context_document": "# Database Context for SQL Generation..."
}
```

---

## 6. Implementation

### 6.1 Project Structure

```
knowledge_extraction/context/
├── __init__.py
├── generator.py          # Main ContextGenerator class
├── traversal.py          # Graph traversal logic
├── extraction.py         # Concept extraction (NLP)
├── packaging.py          # Context package assembly
├── models.py             # Data models (ContextPackage, etc.)
├── formatters/           # Output format adapters
│   ├── __init__.py
│   ├── base.py           # Base formatter interface
│   ├── google_ca.py      # Google Conversational Analytics
│   ├── openai.py         # OpenAI function calling
│   └── anthropic.py      # Anthropic tool use
└── api/                  # API layer (if separate from main API)
    ├── __init__.py
    ├── router.py         # FastAPI router
    └── dependencies.py   # DI for context API
```

### 6.2 Core Components

#### generator.py

```python
"""
Main context generation orchestrator.

This is the primary entry point for generating context packages.
It coordinates concept extraction, graph traversal, and assembly.
"""

from typing import Optional, Dict, Any
import time

from .models import ContextPackage, UserContext
from .extraction import ConceptExtractor
from .traversal import (
    GlossaryMatcher,
    SemanticResolver,
    PhysicalResolver,
    JoinPathFinder,
)
from .packaging import ContextAssembler
from .formatters import get_formatter

from knowledge_extraction.storage import Neo4jAdapter
from knowledge_extraction.utils.logging import get_logger

logger = get_logger(__name__)


class ContextGenerator:
    """
    Main class for generating NL2SQL context packages.

    Orchestrates the full context generation pipeline:
    1. Concept extraction from natural language
    2. Business term matching (glossary)
    3. Semantic resolution (term to column mapping)
    4. Physical table resolution
    5. Join path computation
    6. Context assembly and formatting

    Example:
        ```python
        generator = ContextGenerator(storage=neo4j_adapter)

        context = await generator.generate(
            question="What is CLV by region for enterprise customers?",
            user_context=UserContext(role="Sales Analyst"),
        )

        print(f"Confidence: {context.confidence}")
        print(f"Tables: {[t.name for t in context.recommended_tables]}")
        ```
    """

    def __init__(
        self,
        storage: Neo4jAdapter,
        concept_extractor: Optional[ConceptExtractor] = None,
        glossary_matcher: Optional[GlossaryMatcher] = None,
        semantic_resolver: Optional[SemanticResolver] = None,
        physical_resolver: Optional[PhysicalResolver] = None,
        join_path_finder: Optional[JoinPathFinder] = None,
        context_assembler: Optional[ContextAssembler] = None,
    ):
        """
        Initialize the context generator.

        Args:
            storage: Neo4j storage adapter
            concept_extractor: Optional custom concept extractor
            glossary_matcher: Optional custom glossary matcher
            semantic_resolver: Optional custom semantic resolver
            physical_resolver: Optional custom physical resolver
            join_path_finder: Optional custom join path finder
            context_assembler: Optional custom context assembler
        """
        self.storage = storage

        # Initialize components with defaults
        self.concept_extractor = concept_extractor or ConceptExtractor()
        self.glossary_matcher = glossary_matcher or GlossaryMatcher()
        self.semantic_resolver = semantic_resolver or SemanticResolver()
        self.physical_resolver = physical_resolver or PhysicalResolver()
        self.join_path_finder = join_path_finder or JoinPathFinder()
        self.context_assembler = context_assembler or ContextAssembler()

    async def generate(
        self,
        question: str,
        user_context: Optional[UserContext] = None,
        max_tables: int = 10,
        max_examples: int = 5,
        include_sample_values: bool = True,
        output_format: str = "standard",
    ) -> ContextPackage:
        """
        Generate a complete context package for a question.

        Args:
            question: Natural language question
            user_context: Optional user context for personalization
            max_tables: Maximum tables to recommend
            max_examples: Maximum example queries to include
            include_sample_values: Whether to include sample column values
            output_format: Output format (standard, google_ca, openai, anthropic)

        Returns:
            ContextPackage with all context information

        Raises:
            ValueError: If question is invalid
            ExtractionError: If context generation fails
        """
        start_time = time.time()

        logger.info(
            "Generating context",
            extra={"question": question[:100], "format": output_format}
        )

        try:
            # Step 1: Extract concepts from question
            concepts = await self.concept_extractor.extract(question)
            logger.debug(f"Extracted {len(concepts)} concepts")

            # Step 2: Match concepts to glossary terms
            term_matches = await self.glossary_matcher.match_concepts(
                concepts, self.storage
            )
            logger.debug(f"Found {sum(len(m) for m in term_matches.values())} term matches")

            # Step 3: Resolve terms to semantic mappings
            semantic_mappings = await self.semantic_resolver.resolve_terms(
                term_matches, self.storage
            )
            logger.debug(f"Created {len(semantic_mappings)} semantic mappings")

            # Step 4: Resolve to physical tables
            tables = await self.physical_resolver.resolve_to_physical(
                semantic_mappings, self.storage
            )
            tables = tables[:max_tables]
            logger.debug(f"Found {len(tables)} physical tables")

            # Step 5: Find join paths
            table_ids = [t.canonical_id for t in tables]
            join_paths = await self.join_path_finder.find_join_paths(
                table_ids, self.storage
            )
            logger.debug(f"Found {len(join_paths)} join paths")

            # Step 6: Assemble context package
            context = await self.context_assembler.assemble(
                question=question,
                concepts=concepts,
                mappings=semantic_mappings,
                tables=tables,
                join_paths=join_paths,
                user_context=user_context,
                storage=self.storage,
            )

            # Add processing time
            context.metadata["processing_time_ms"] = (time.time() - start_time) * 1000

            logger.info(
                "Context generated",
                extra={
                    "confidence": context.confidence,
                    "tables": len(context.recommended_tables),
                    "time_ms": context.metadata["processing_time_ms"],
                }
            )

            return context

        except Exception as e:
            logger.error(f"Context generation failed: {e}", exc_info=True)
            raise

    async def format_for_provider(
        self,
        context: ContextPackage,
        provider: str,
    ) -> Dict[str, Any]:
        """
        Format context for a specific LLM provider.

        Args:
            context: The context package to format
            provider: Provider name (google_ca, openai, anthropic)

        Returns:
            Formatted context dictionary
        """
        formatter = get_formatter(provider)
        return formatter.format(context)
```

#### traversal.py

```python
"""
Graph traversal components for context generation.

Contains classes for traversing different layers of the knowledge graph:
- GlossaryMatcher: Business layer (glossary terms)
- SemanticResolver: Semantic layer (term to column mapping)
- PhysicalResolver: Physical layer (tables and columns)
- JoinPathFinder: Relationship layer (join paths)
"""

# Full implementations as shown in Section 3.2
```

#### extraction.py

```python
"""
Natural language concept extraction.

Extracts business concepts from natural language questions
using a combination of:
- Pattern matching for common structures
- Named entity recognition for business terms
- Intent detection for query types
"""

# Full implementation as shown in Section 3.2, Step 1
```

#### packaging.py

```python
"""
Context package assembly.

Assembles all traversal results into a complete ContextPackage,
including:
- Confidence scoring
- Warning collection
- Prompt generation
- Example query matching
"""

# Full implementation as shown in Section 3.2, Step 7
```

### 6.3 API Router

```python
"""
FastAPI router for the Context API.

File: knowledge_extraction/context/api/router.py
"""

from fastapi import APIRouter, HTTPException, Depends
from typing import Optional
import time

from knowledge_extraction.context.generator import ContextGenerator
from knowledge_extraction.context.models import UserContext
from knowledge_extraction.context.api.dependencies import get_context_generator
from knowledge_extraction.api.models.requests import (
    ContextGenerateRequest,
    TermLookupRequest,
    SQLValidateRequest,
)
from knowledge_extraction.api.models.responses import (
    ContextGenerateResponse,
    TermLookupResponse,
    SQLValidateResponse,
)

router = APIRouter(prefix="/context", tags=["context"])


@router.post("/generate", response_model=ContextGenerateResponse)
async def generate_context(
    request: ContextGenerateRequest,
    generator: ContextGenerator = Depends(get_context_generator),
) -> ContextGenerateResponse:
    """
    Generate context package for a natural language question.

    This endpoint is the main entry point for NL2SQL context generation.
    It traverses the knowledge graph to find relevant tables, columns,
    and business definitions for the given question.
    """
    start_time = time.time()

    try:
        # Build user context
        user_context = None
        if request.user_context:
            user_context = UserContext(**request.user_context)

        # Generate context
        context = await generator.generate(
            question=request.question,
            user_context=user_context,
            max_tables=request.max_tables,
            max_examples=request.max_examples,
            include_sample_values=request.include_sample_values,
            output_format=request.output_format,
        )

        # Format output
        if request.output_format != "standard":
            formatted = await generator.format_for_provider(
                context, request.output_format
            )
            return ContextGenerateResponse(
                success=True,
                context=formatted,
                errors=[],
                processing_time_ms=(time.time() - start_time) * 1000,
            )

        return ContextGenerateResponse(
            success=True,
            context=context.to_dict(),
            errors=[],
            processing_time_ms=(time.time() - start_time) * 1000,
        )

    except ValueError as e:
        return ContextGenerateResponse(
            success=False,
            context=None,
            errors=[str(e)],
            processing_time_ms=(time.time() - start_time) * 1000,
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/terms/{term}", response_model=TermLookupResponse)
async def lookup_term(
    term: str,
    include_related: bool = True,
    include_mappings: bool = True,
    generator: ContextGenerator = Depends(get_context_generator),
) -> TermLookupResponse:
    """
    Look up a business term and its mappings.

    Returns the term definition, synonyms, related terms,
    and column mappings from the knowledge graph.
    """
    # Implementation...
    pass


@router.post("/sql/validate", response_model=SQLValidateResponse)
async def validate_sql(
    request: SQLValidateRequest,
    generator: ContextGenerator = Depends(get_context_generator),
) -> SQLValidateResponse:
    """
    Validate generated SQL against the context.

    Checks:
    - SQL syntax validity
    - Table and column existence
    - Semantic alignment with the original question
    """
    # Implementation...
    pass
```

---

## 7. Example Walkthrough

### 7.1 Full Example: "What is customer lifetime value by region for enterprise customers?"

This section provides a complete walkthrough of context generation for a real question, showing the actual graph paths traversed and data returned at each step.

#### Step 1: Concept Extraction

**Input**: `"What is customer lifetime value by region for enterprise customers?"`

**Process**:
```python
# Pattern matching results:
concepts = [
    BusinessConcept(
        concept="customer lifetime value",
        original_text="customer lifetime value",
        position=8,
        type="metric",
        synonyms=["CLV", "LTV"],
        confidence=0.95
    ),
    BusinessConcept(
        concept="region",
        original_text="by region",
        position=38,
        type="dimension",
        synonyms=["geography", "territory"],
        confidence=0.98
    ),
    BusinessConcept(
        concept="enterprise customers",
        original_text="for enterprise customers",
        position=48,
        type="filter",
        synonyms=["enterprise segment", "enterprise accounts"],
        confidence=0.90
    ),
]
```

#### Step 2: Glossary Matching (Business Layer)

**Graph Query**:
```cypher
// For each concept, find matching glossary terms
MATCH (t:GLOSSARY_TERM)
WHERE toLower(t.display_name) CONTAINS 'customer lifetime value'
   OR EXISTS {
       MATCH (t)-[:SYNONYM_OF]-(syn:GLOSSARY_TERM)
       WHERE toLower(syn.display_name) IN ['clv', 'ltv']
   }
RETURN t.canonical_id, t.display_name, t.description
```

**Graph Path Visualization**:
```
┌─────────────────────────────────────────────────────────────────┐
│                     GLOSSARY: Business Glossary                  │
│                                                                  │
│  ┌──────────────────────┐      SYNONYM_OF      ┌────────────┐  │
│  │ Customer Lifetime    │◄────────────────────►│    CLV     │  │
│  │ Value                │                       │            │  │
│  │ term:clv_definition  │                       │ term:clv   │  │
│  │                      │                       │            │  │
│  │ "Total revenue       │                       │ "Synonym   │  │
│  │  expected from a     │                       │  for       │  │
│  │  customer..."        │                       │  lifetime  │  │
│  └──────────┬───────────┘                       │  value"    │  │
│             │                                    └────────────┘  │
│             │ DEFINES                                            │
│             ▼                                                    │
│  ┌──────────────────────┐                                       │
│  │ bigquery:analytics   │                                       │
│  │ .customers.clv       │                                       │
│  │ (COLUMN)             │                                       │
│  └──────────────────────┘                                       │
│                                                                  │
│  ┌──────────────────────┐      DEFINES      ┌────────────────┐  │
│  │ Geographic Region    │──────────────────►│ bigquery:      │  │
│  │ term:region          │                   │ analytics      │  │
│  │                      │                   │ .customers     │  │
│  │ "Sales territory     │                   │ .region        │  │
│  │  classification..."  │                   │ (COLUMN)       │  │
│  └──────────────────────┘                   └────────────────┘  │
│                                                                  │
│  ┌──────────────────────┐      DEFINES      ┌────────────────┐  │
│  │ Enterprise Segment   │──────────────────►│ bigquery:      │  │
│  │ term:enterprise      │                   │ analytics      │  │
│  │                      │                   │ .customers     │  │
│  │ "Accounts with ARR   │                   │ .segment       │  │
│  │  > $100,000"         │                   │ (COLUMN)       │  │
│  │                      │                   │ Filter:        │  │
│  │                      │                   │ ='enterprise'  │  │
│  └──────────────────────┘                   └────────────────┘  │
└─────────────────────────────────────────────────────────────────┘
```

**Output**:
```python
term_matches = {
    "customer lifetime value": [
        GlossaryTermMatch(
            term_id="dataplex:term:proj/us-central1/biz-glossary/clv",
            term_name="Customer Lifetime Value",
            definition="Total revenue expected from a customer over their entire relationship with the company",
            match_type="exact",
            match_confidence=1.0,
            related_terms=["term:arpu", "term:churn_rate"]
        )
    ],
    "region": [
        GlossaryTermMatch(
            term_id="dataplex:term:proj/us-central1/biz-glossary/region",
            term_name="Geographic Region",
            definition="Sales territory classification based on customer location",
            match_type="exact",
            match_confidence=1.0,
            related_terms=["term:country", "term:territory"]
        )
    ],
    "enterprise customers": [
        GlossaryTermMatch(
            term_id="dataplex:term:proj/us-central1/biz-glossary/enterprise",
            term_name="Enterprise Segment",
            definition="Customer segment for accounts with ARR > $100,000",
            match_type="exact",
            match_confidence=0.95,
            related_terms=["term:mid_market", "term:smb"]
        )
    ]
}
```

#### Step 3: Semantic Resolution (Semantic Layer)

**Graph Query**:
```cypher
// Follow DEFINES relationships from terms to columns
MATCH (t:GLOSSARY_TERM {canonical_id: $term_id})
      -[:DEFINES]->(c:COLUMN)
      <-[:HAS_COLUMN]-(table)
RETURN t.display_name as term,
       c.canonical_id as column_id,
       c.name as column_name,
       table.canonical_id as table_id,
       table.name as table_name
```

**Graph Path Visualization**:
```
┌────────────────────────────────────────────────────────────────────────┐
│                          SEMANTIC LAYER                                 │
│                                                                         │
│  GLOSSARY_TERM                  COLUMN                   TABLE          │
│  ┌──────────────┐   DEFINES   ┌──────────────┐   HAS_COLUMN            │
│  │ Customer     │────────────►│ clv          │◄──────────────┐         │
│  │ Lifetime     │             │ FLOAT64      │               │         │
│  │ Value        │             │              │               │         │
│  └──────────────┘             └──────────────┘               │         │
│                                                               │         │
│  ┌──────────────┐   DEFINES   ┌──────────────┐               │         │
│  │ Geographic   │────────────►│ region       │◄──────────────┤         │
│  │ Region       │             │ STRING       │               │         │
│  └──────────────┘             └──────────────┘               │         │
│                                                               │         │
│  ┌──────────────┐   DEFINES   ┌──────────────┐               │         │
│  │ Enterprise   │────────────►│ segment      │◄──────────────┤         │
│  │ Segment      │             │ STRING       │               │         │
│  │              │             │ ='enterprise'│               │         │
│  └──────────────┘             └──────────────┘               │         │
│                                                               │         │
│                                               ┌───────────────┴───────┐│
│                                               │ analytics.customers   ││
│                                               │ (TABLE)               ││
│                                               │ dbt:dim_customers     ││
│                                               │ 150,000 rows          ││
│                                               └───────────────────────┘│
└────────────────────────────────────────────────────────────────────────┘
```

**Output**:
```python
semantic_mappings = [
    SemanticMapping(
        concept=concepts[0],  # customer lifetime value
        glossary_term=term_matches["customer lifetime value"][0],
        sql_expression="clv",
        column_references=["bigquery:analytics.customers.clv"],
        model_references=["dbt:dim_customers"],
        calculation_notes="Pre-calculated field in dim_customers",
        confidence=0.95,
    ),
    SemanticMapping(
        concept=concepts[1],  # region
        glossary_term=term_matches["region"][0],
        sql_expression="region",
        column_references=["bigquery:analytics.customers.region"],
        model_references=["dbt:dim_customers"],
        confidence=0.98,
    ),
    SemanticMapping(
        concept=concepts[2],  # enterprise customers
        glossary_term=term_matches["enterprise customers"][0],
        sql_expression="segment = 'enterprise'",
        column_references=["bigquery:analytics.customers.segment"],
        model_references=["dbt:dim_customers"],
        calculation_notes="Filter condition for enterprise segment",
        confidence=0.90,
    ),
]
```

#### Step 4-5: Physical Layer Resolution

**Graph Query**:
```cypher
// Trace from dbt models to physical BigQuery tables
MATCH (model:DBT_MODEL {canonical_id: "dbt:dim_customers"})
      -[:DERIVES_FROM|DEPENDS_ON*1..3]->(table:TABLE)
MATCH (table)-[:HAS_COLUMN]->(col:COLUMN)
RETURN table.canonical_id as table_id,
       table.name as table_name,
       table.description as description,
       table.row_count as row_count,
       collect({
           id: col.canonical_id,
           name: col.name,
           type: col.data_type,
           description: col.description
       }) as columns
```

**Graph Path Visualization**:
```
┌────────────────────────────────────────────────────────────────────────┐
│                   LOGICAL TO PHYSICAL LAYER                             │
│                                                                         │
│  DBT_MODEL                              BIGQUERY TABLE                  │
│  ┌─────────────────────┐  DERIVES_FROM  ┌─────────────────────────┐    │
│  │ dbt:dim_customers   │───────────────►│ analytics.customers     │    │
│  │                     │                │                          │    │
│  │ materialized: table │                │ project: analytics-prod  │    │
│  │ schema: analytics   │                │ dataset: analytics       │    │
│  │                     │                │ rows: 150,000            │    │
│  │ columns:            │                │ size: 2.5 GB             │    │
│  │ - customer_id       │                │ last_modified: 2026-01-10│    │
│  │ - clv               │                │                          │    │
│  │ - region            │                │ COLUMNS:                 │    │
│  │ - segment           │                │ ├── customer_id (STRING) │    │
│  │ - ...               │                │ │   PK, NOT NULL         │    │
│  └─────────────────────┘                │ ├── clv (FLOAT64)        │    │
│                                          │ │   CLV metric           │    │
│  ┌─────────────────────┐  DEPENDS_ON    │ ├── region (STRING)      │    │
│  │ dbt:stg_customers   │────────────────┤ │   geographic region    │    │
│  │ (staging model)     │                │ ├── segment (STRING)     │    │
│  └─────────────────────┘                │ │   customer segment     │    │
│                                          │ ├── created_at (TIMESTAMP)    │
│  ┌─────────────────────┐  SOURCES_FROM  │ └── updated_at (TIMESTAMP)    │
│  │ raw_data.customers  │◄───────────────┤                          │    │
│  │ (source table)      │                └─────────────────────────┘    │
│  └─────────────────────┘                                               │
└────────────────────────────────────────────────────────────────────────┘
```

**Output**:
```python
recommended_tables = [
    TableRecommendation(
        canonical_id="bigquery:analytics-prod.analytics.customers",
        name="analytics.customers",
        description="Customer dimension table with demographic and financial metrics",
        relevance_score=0.98,
        relevance_reason="Contains CLV, region, and segment columns directly mapped from glossary terms",
        columns=[
            ColumnInfo(
                canonical_id="bigquery:analytics.customers.customer_id",
                name="customer_id",
                data_type="STRING",
                description="Unique customer identifier",
                is_primary_key=True,
            ),
            ColumnInfo(
                canonical_id="bigquery:analytics.customers.clv",
                name="clv",
                data_type="FLOAT64",
                description="Customer Lifetime Value",
                sample_values=["1234.56", "5678.90", "9012.34"],
                business_terms=["Customer Lifetime Value"],
            ),
            ColumnInfo(
                canonical_id="bigquery:analytics.customers.region",
                name="region",
                data_type="STRING",
                description="Geographic region",
                sample_values=["North America", "EMEA", "APAC"],
                business_terms=["Geographic Region"],
            ),
            ColumnInfo(
                canonical_id="bigquery:analytics.customers.segment",
                name="segment",
                data_type="STRING",
                description="Customer segment classification",
                sample_values=["enterprise", "mid-market", "smb"],
                business_terms=["Enterprise Segment"],
            ),
        ],
        row_count=150000,
        quality_score=0.95,
        usage_frequency=1250,
        recommended_filters=["segment = 'enterprise'"],
        warnings=[],
    )
]
```

#### Step 6: Join Path Computation

Since all required columns are in a single table (`analytics.customers`), no join paths are needed for this query.

**Output**:
```python
join_paths = []  # No joins needed - single table query
```

#### Step 7: Context Assembly

**Final Context Package**:
```python
context = ContextPackage(
    question="What is customer lifetime value by region for enterprise customers?",
    confidence=0.94,
    confidence_level=ConfidenceLevel.HIGH,
    business_concepts=concepts,
    semantic_mappings=semantic_mappings,
    recommended_tables=recommended_tables,
    join_paths=[],
    example_queries=[
        ExampleQuery(
            natural_language="What is the average CLV by customer segment?",
            sql="SELECT segment, AVG(clv) as avg_clv FROM analytics.customers GROUP BY segment ORDER BY avg_clv DESC",
            similarity_score=0.75,
            tables_used=["bigquery:analytics.customers"],
            verified=True,
            success_rate=0.98,
        ),
        ExampleQuery(
            natural_language="Show me CLV distribution across regions",
            sql="SELECT region, COUNT(*) as customer_count, AVG(clv) as avg_clv, SUM(clv) as total_clv FROM analytics.customers GROUP BY region",
            similarity_score=0.82,
            tables_used=["bigquery:analytics.customers"],
            verified=True,
            success_rate=0.95,
        ),
    ],
    prompt_context="""# Database Context for SQL Generation

## Question
"What is customer lifetime value by region for enterprise customers?"

## Business Terms Identified
- **customer lifetime value** (metric)
  - Definition: Total revenue expected from a customer over their entire relationship with the company
  - Maps to: `clv`
- **region** (dimension)
  - Definition: Sales territory classification based on customer location
  - Maps to: `region`
- **enterprise customers** (filter)
  - Definition: Customer segment for accounts with ARR > $100,000
  - Maps to: `segment = 'enterprise'`

## Available Tables
### analytics.customers
Relevance: 98% - Contains CLV, region, and segment columns directly mapped from glossary
Description: Customer dimension table with demographic and financial metrics
Columns:
  - `customer_id` (STRING) - Unique customer identifier [PK]
  - `clv` (FLOAT64) - Customer Lifetime Value
  - `region` (STRING) - Geographic region
  - `segment` (STRING) - Customer segment classification

## Similar Query Examples
Q: What is the average CLV by customer segment?
```sql
SELECT segment, AVG(clv) as avg_clv FROM analytics.customers GROUP BY segment ORDER BY avg_clv DESC
```

Q: Show me CLV distribution across regions
```sql
SELECT region, COUNT(*) as customer_count, AVG(clv) as avg_clv, SUM(clv) as total_clv FROM analytics.customers GROUP BY region
```
""",
    user_context=None,
    intents=[IntentType.AGGREGATE, IntentType.GROUP, IntentType.FILTER],
    warnings=[],
    alternatives=[],
    metadata={
        "generated_at": "2026-01-10T14:30:00Z",
        "tables_considered": 1,
        "concepts_extracted": 3,
        "processing_time_ms": 245,
    },
)
```

#### Expected SQL Output

Given this context, an LLM should generate:

```sql
SELECT
    region,
    SUM(clv) as total_clv,
    AVG(clv) as avg_clv,
    COUNT(*) as customer_count
FROM analytics.customers
WHERE segment = 'enterprise'
GROUP BY region
ORDER BY total_clv DESC
```

---

## 8. Testing Strategy

### 8.1 Unit Tests

```
tests/unit/context/
├── test_concept_extractor.py      # Concept extraction tests
├── test_glossary_matcher.py       # Glossary matching tests
├── test_semantic_resolver.py      # Semantic resolution tests
├── test_physical_resolver.py      # Physical resolution tests
├── test_join_path_finder.py       # Join path tests
├── test_context_assembler.py      # Assembly tests
├── test_generator.py              # Full pipeline tests
└── test_formatters/
    ├── test_google_ca.py          # Google CA format tests
    ├── test_openai.py             # OpenAI format tests
    └── test_anthropic.py          # Anthropic format tests
```

### 8.2 Test Scenarios

| Category | Test Case | Expected Outcome |
|----------|-----------|------------------|
| Concept Extraction | Simple metric query | Extract 1 metric, 1 dimension |
| Concept Extraction | Complex multi-filter query | Extract all filters correctly |
| Concept Extraction | Ambiguous term | Multiple concept candidates |
| Glossary Matching | Exact term match | 100% confidence match |
| Glossary Matching | Synonym match | 90% confidence match |
| Glossary Matching | Fuzzy match | <80% confidence match |
| Semantic Resolution | Direct column mapping | Column reference found |
| Semantic Resolution | Calculated field | SQL expression generated |
| Physical Resolution | Single table | One table recommendation |
| Physical Resolution | Multi-table | Multiple tables with join paths |
| Join Paths | FK relationship | High confidence join |
| Join Paths | Naming convention | Medium confidence join |
| Join Paths | No path exists | Empty or warning |
| Format | Google CA output | Valid Google CA schema |
| Format | OpenAI output | Valid function schema |
| Format | Anthropic output | Valid tool schema |

### 8.3 Integration Tests

```python
@pytest.mark.integration
async def test_full_context_generation_workflow():
    """Test complete context generation with real Neo4j."""

    # Setup: Ensure test data in Neo4j
    generator = ContextGenerator(storage=test_neo4j_adapter)

    # Generate context
    context = await generator.generate(
        question="What is CLV by region for enterprise customers?",
        max_tables=5,
    )

    # Verify context
    assert context.confidence > 0.8
    assert len(context.recommended_tables) >= 1
    assert any("clv" in str(m.column_references) for m in context.semantic_mappings)
    assert context.prompt_context is not None
    assert len(context.prompt_context) > 100
```

---

## 9. Success Criteria

### 9.1 Functional Requirements

| Requirement | Target | Validation |
|-------------|--------|------------|
| Concept extraction accuracy | >90% | Unit tests with labeled data |
| Glossary term matching | >95% exact, >80% fuzzy | Integration tests |
| Table recommendation accuracy | >95% | E2E tests with known queries |
| Join path accuracy | >85% | Integration tests |
| Context generation time | <500ms p95 | Performance tests |
| API response time | <1s p99 | Load tests |

### 9.2 Quality Metrics

| Metric | Target |
|--------|--------|
| Code coverage | >80% |
| Unit test count | >100 tests |
| Integration test count | >20 tests |
| API documentation | 100% endpoint coverage |
| Error handling | All exceptions handled gracefully |

### 9.3 Performance Targets

| Operation | Target |
|-----------|--------|
| Concept extraction | <50ms |
| Glossary matching | <100ms |
| Graph traversal (5 hops) | <200ms |
| Join path computation | <100ms |
| Context assembly | <50ms |
| Total generation | <500ms |

---

## 10. Implementation Plan

### 10.1 Phase Breakdown

| Phase | Tasks | Hours | Dependencies |
|-------|-------|-------|--------------|
| 1 | Data models (models.py) | 8 | None |
| 2 | Concept extraction (extraction.py) | 12 | Phase 1 |
| 3 | Glossary matching (traversal.py) | 10 | Phase 1 |
| 4 | Semantic resolution (traversal.py) | 10 | Phase 3 |
| 5 | Physical resolution (traversal.py) | 8 | Phase 4 |
| 6 | Join path finder (traversal.py) | 10 | Phase 5 |
| 7 | Context assembly (packaging.py) | 10 | All above |
| 8 | Main generator (generator.py) | 8 | Phase 7 |
| 9 | Formatters (formatters/) | 12 | Phase 8 |
| 10 | API router | 8 | Phase 8 |
| 11 | Unit tests | 16 | All phases |
| 12 | Integration tests | 12 | Phase 11 |
| 13 | Documentation | 6 | All phases |

**Total: 120 hours (~3 weeks)**

### 10.2 Deliverables

**Source Files**:
- `knowledge_extraction/context/models.py` (~400 lines)
- `knowledge_extraction/context/extraction.py` (~300 lines)
- `knowledge_extraction/context/traversal.py` (~600 lines)
- `knowledge_extraction/context/packaging.py` (~400 lines)
- `knowledge_extraction/context/generator.py` (~300 lines)
- `knowledge_extraction/context/formatters/*.py` (~500 lines total)
- `knowledge_extraction/context/api/router.py` (~200 lines)

**Test Files**:
- `tests/unit/context/*.py` (~1500 lines)
- `tests/integration/context/*.py` (~500 lines)

**Documentation**:
- This TDD document
- API documentation (auto-generated OpenAPI)
- Usage guide with examples

---

## 11. Risks and Mitigations

### 11.1 Technical Risks

| Risk | Probability | Impact | Mitigation |
|------|-------------|--------|------------|
| Concept extraction accuracy | Medium | High | Start with pattern matching, add ML later |
| Graph traversal performance | Medium | High | Add caching, limit depth, use indexes |
| Glossary data quality | Medium | Medium | Provide fallback to direct column matching |
| Join path complexity | Low | Medium | Limit to 3-hop paths, provide alternatives |

### 11.2 Dependencies

| Dependency | Risk | Mitigation |
|------------|------|------------|
| Glossary data populated | High | Can work without glossary, use column names |
| Neo4j indexes optimized | Medium | Document required indexes |
| Existing API infrastructure | Low | Build on proven patterns |

---

## 12. Appendices

### 12.1 Neo4j Indexes Required

```cypher
// Required indexes for context generation performance
CREATE INDEX glossary_term_name IF NOT EXISTS
FOR (t:GLOSSARY_TERM) ON (t.display_name);

CREATE INDEX glossary_term_canonical IF NOT EXISTS
FOR (t:GLOSSARY_TERM) ON (t.canonical_id);

CREATE FULLTEXT INDEX glossary_term_search IF NOT EXISTS
FOR (t:GLOSSARY_TERM) ON EACH [t.display_name, t.description];

CREATE INDEX column_canonical IF NOT EXISTS
FOR (c:COLUMN) ON (c.canonical_id);

CREATE INDEX table_canonical IF NOT EXISTS
FOR (t:TABLE) ON (t.canonical_id);
```

### 12.2 Sample Cypher Queries

```cypher
// Find all tables related to a business term
MATCH (term:GLOSSARY_TERM {display_name: "Customer Lifetime Value"})
      -[:DEFINES]->(col:COLUMN)
      <-[:HAS_COLUMN]-(table)
RETURN table.name, collect(col.name) as columns

// Find join paths between two tables
MATCH path = shortestPath(
    (t1:TABLE {name: "customers"})-[:HAS_COLUMN|FOREIGN_KEY*..6]-(t2:TABLE {name: "orders"})
)
RETURN [n in nodes(path) | n.name] as path_nodes,
       length(path) as path_length

// Find similar historical queries
MATCH (q:QUERY)-[:READS_FROM]->(t:TABLE {name: "customers"})
WHERE q.natural_language IS NOT NULL
RETURN q.natural_language, q.sql
ORDER BY q.execution_count DESC
LIMIT 10
```

### 12.3 Related Documents

- `GRAPH_EXPLORATION_API_TDD.md` - Graph API foundation
- `DATAPLEX_GLOSSARY_EXTRACTOR_TDD.md` - Glossary data source
- `PHASE_13_RELATIONSHIP_DISCOVERY_TDD.md` - Relationship patterns

---

**Document History**

| Version | Date | Author | Changes |
|---------|------|--------|---------|
| 1.0 | 2026-01-10 | Knowledge Extraction Team | Initial version |
