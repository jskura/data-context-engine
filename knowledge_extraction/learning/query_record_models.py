"""Data models for QueryRecord and RESOLVES_TO learning.

Phase 24: Query Intent Reconstruction & Adaptive Concept Resolution.
"""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional


class NLSource(str, Enum):
    """How the natural language question was obtained."""

    USER_INPUT = "user_input"
    LLM_RECONSTRUCTED = "llm_reconstructed"
    TEMPLATE = "template"


class SQLSource(str, Enum):
    """Where the SQL came from."""

    PIPELINE = "pipeline"
    USER_CORRECTION = "user_correction"
    AUDIT_LOG = "audit_log"
    EXTERNAL = "external"


class QueryOutcome(str, Enum):
    """Outcome of the query interaction."""

    ACCEPTED = "accepted"
    CORRECTED = "corrected"
    ABANDONED = "abandoned"


class IntentType(str, Enum):
    """Inferred query intent from structural SQL analysis."""

    AGGREGATE = "aggregate"
    FILTER = "filter"
    TREND = "trend"
    LOOKUP = "lookup"
    RANK = "rank"
    COMPARE = "compare"
    COMPARE_TEMPORAL = "compare_temporal"


@dataclass
class ConceptResolution:
    """A concept resolved to a graph entity."""

    concept_text: str
    resolved_to: str  # entity_id
    resolution_method: str  # "glossary_exact", "glossary_fuzzy", "embedding", "learned"


@dataclass
class QueryRecord:
    """A single query interaction — the atomic unit of learning."""

    query_id: str
    nl_question: str
    nl_source: NLSource
    sql: str
    sql_source: SQLSource
    timestamp: datetime
    confidence: float

    # Optional context
    intent_type: Optional[IntentType] = None
    user_id: Optional[str] = None
    user_role: Optional[str] = None
    session_id: Optional[str] = None
    request_id: Optional[str] = None
    processing_time_ms: Optional[int] = None
    reconstruction_confidence: Optional[float] = None

    # Outcome (set later via feedback)
    outcome: Optional[QueryOutcome] = None
    outcome_timestamp: Optional[datetime] = None

    # Resolved data (not stored as node properties — stored as edges)
    offered_table_ids: List[str] = field(default_factory=list)
    used_table_ids: List[str] = field(default_factory=list)
    concepts: List[ConceptResolution] = field(default_factory=list)

    def to_neo4j_properties(self) -> Dict[str, Any]:
        """Convert to Neo4j-safe property dict (no nested objects)."""
        return {
            "query_id": self.query_id,
            "nl_question": self.nl_question,
            "nl_source": self.nl_source.value,
            "sql": self.sql,
            "sql_source": self.sql_source.value,
            "timestamp": self.timestamp.isoformat(),
            "confidence": self.confidence,
            "intent_type": self.intent_type.value if self.intent_type else None,
            "user_id": self.user_id,
            "user_role": self.user_role or "global",
            "session_id": self.session_id,
            "request_id": self.request_id,
            "processing_time_ms": self.processing_time_ms,
            "reconstruction_confidence": self.reconstruction_confidence,
            "outcome": self.outcome.value if self.outcome else None,
            "outcome_timestamp": (
                self.outcome_timestamp.isoformat()
                if self.outcome_timestamp
                else None
            ),
        }

    @classmethod
    def from_neo4j(cls, data: Dict[str, Any]) -> "QueryRecord":
        """Create from Neo4j query result dict."""
        return cls(
            query_id=data["query_id"],
            nl_question=data["nl_question"],
            nl_source=NLSource(data["nl_source"]),
            sql=data["sql"],
            sql_source=SQLSource(data["sql_source"]),
            timestamp=(
                datetime.fromisoformat(str(data["timestamp"]))
                if isinstance(data.get("timestamp"), str)
                else data.get("timestamp", datetime.utcnow())
            ),
            confidence=data.get("confidence", 0.5),
            intent_type=(
                IntentType(data["intent_type"]) if data.get("intent_type") else None
            ),
            user_id=data.get("user_id"),
            user_role=data.get("user_role"),
            session_id=data.get("session_id"),
            request_id=data.get("request_id"),
            processing_time_ms=data.get("processing_time_ms"),
            reconstruction_confidence=data.get("reconstruction_confidence"),
            outcome=(
                QueryOutcome(data["outcome"]) if data.get("outcome") else None
            ),
            outcome_timestamp=(
                datetime.fromisoformat(str(data["outcome_timestamp"]))
                if data.get("outcome_timestamp")
                else None
            ),
        )


@dataclass
class ResolutionEdge:
    """A RESOLVES_TO edge from BusinessTerm to Entity."""

    concept_name: str
    entity_id: str
    entity_name: str
    entity_type: str
    role: str
    confidence: float
    resolution_count: int
    success_count: int
    correction_count: int
    distinct_users: int
    last_resolved: datetime
    source: str  # "query_record" | "disambiguation" | "migration"
