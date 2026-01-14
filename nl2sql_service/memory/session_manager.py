"""
Session Manager - Conversation context and behavioral graph storage

Manages conversation sessions, user profiles, and stores all queries
as entities in Neo4j for learning and analytics.
"""

import uuid
import time
from datetime import datetime, timedelta
from dataclasses import dataclass, field, asdict
from typing import Optional, List, Dict, Any, Set
from enum import Enum

from ..config import get_config, Neo4jConfig


class FeedbackType(str, Enum):
    """Types of user feedback."""
    THUMBS_UP = "THUMBS_UP"
    THUMBS_DOWN = "THUMBS_DOWN"
    EDITED = "EDITED"
    EXECUTED = "EXECUTED"
    ABANDONED = "ABANDONED"


@dataclass
class QueryRecord:
    """A single query in the session history."""
    query_id: str
    question: str
    generated_sql: Optional[str] = None
    confidence: float = 0.0
    tables_used: List[str] = field(default_factory=list)
    feedback: Optional[FeedbackType] = None
    feedback_comment: Optional[str] = None
    corrected_sql: Optional[str] = None
    execution_time_ms: int = 0
    timestamp: str = field(default_factory=lambda: datetime.utcnow().isoformat())


@dataclass
class SessionContext:
    """
    Context for a conversation session.

    Tracks all queries, tables referenced, filters applied, and clarifications.
    """
    session_id: str
    user_id: Optional[str] = None
    created_at: str = field(default_factory=lambda: datetime.utcnow().isoformat())
    last_activity: str = field(default_factory=lambda: datetime.utcnow().isoformat())
    queries: List[QueryRecord] = field(default_factory=list)
    tables_referenced: Set[str] = field(default_factory=set)
    filters_applied: Dict[str, Any] = field(default_factory=dict)
    clarifications_resolved: Dict[str, str] = field(default_factory=dict)
    context_carryover: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict:
        """Convert to dictionary, handling sets."""
        data = asdict(self)
        data['tables_referenced'] = list(self.tables_referenced)
        data['queries'] = [asdict(q) for q in self.queries]
        return data


@dataclass
class UserProfile:
    """
    User profile with preferences and patterns.

    Learned from user's query history and explicit preferences.
    """
    user_id: str
    preferred_tables: List[str] = field(default_factory=list)
    default_filters: Dict[str, Any] = field(default_factory=dict)
    vocabulary: Dict[str, str] = field(default_factory=dict)  # Personal term mappings
    sql_style: str = "readable"  # "readable" | "compact" | "performant"
    complexity_level: str = "intermediate"  # "simple" | "intermediate" | "advanced"
    total_queries: int = 0
    successful_queries: int = 0
    last_active: str = field(default_factory=lambda: datetime.utcnow().isoformat())
    created_at: str = field(default_factory=lambda: datetime.utcnow().isoformat())

    def to_dict(self) -> dict:
        """Convert to dictionary."""
        return asdict(self)


class SessionManager:
    """
    Manages conversation sessions and user profiles.

    Stores everything in Neo4j as a behavioral graph for learning and analytics.
    Designed for full transparency and continuous improvement.
    """

    def __init__(self, config: Optional[Neo4jConfig] = None):
        self.config = config or get_config().neo4j
        self._driver = None
        self._initialized = False
        self._initialization_error: Optional[str] = None

        # In-memory session cache for fast access
        self._sessions: Dict[str, SessionContext] = {}
        self._profiles: Dict[str, UserProfile] = {}

    async def initialize(self) -> bool:
        """
        Initialize Neo4j connection.

        Returns:
            True if initialization successful, False otherwise.
        """
        try:
            from neo4j import GraphDatabase

            self._driver = GraphDatabase.driver(
                self.config.uri,
                auth=(self.config.user, self.config.password)
            )

            # Verify connection
            with self._driver.session() as session:
                session.run("RETURN 1")

            self._initialized = True
            print(f"Session manager initialized with Neo4j: {self.config.uri}")
            return True

        except ImportError:
            self._initialization_error = "neo4j package not installed"
            print(f"Warning: {self._initialization_error}")
            return False

        except Exception as e:
            self._initialization_error = str(e)
            print(f"Warning: Failed to initialize session manager: {e}")
            return False

    async def close(self):
        """Close Neo4j connection."""
        if self._driver:
            self._driver.close()
            self._initialized = False

    @property
    def is_available(self) -> bool:
        """Check if Neo4j is available."""
        return self._initialized and self._driver is not None

    # =========================================================================
    # Session Management
    # =========================================================================

    async def create_session(self, user_id: Optional[str] = None) -> SessionContext:
        """
        Create a new session.

        Args:
            user_id: Optional user identifier.

        Returns:
            New SessionContext.
        """
        session_id = f"session_{uuid.uuid4().hex[:12]}"
        session = SessionContext(
            session_id=session_id,
            user_id=user_id
        )

        # Cache in memory
        self._sessions[session_id] = session

        # Store in Neo4j if available
        if self.is_available:
            await self._store_session_neo4j(session)

        return session

    async def get_session(self, session_id: str) -> Optional[SessionContext]:
        """
        Get session by ID.

        Args:
            session_id: Session identifier.

        Returns:
            SessionContext or None if not found.
        """
        # Check cache first
        if session_id in self._sessions:
            return self._sessions[session_id]

        # Try Neo4j if available
        if self.is_available:
            session = await self._load_session_neo4j(session_id)
            if session:
                self._sessions[session_id] = session
                return session

        return None

    async def update_session(self, session: SessionContext):
        """
        Update session in storage.

        Args:
            session: SessionContext to update.
        """
        session.last_activity = datetime.utcnow().isoformat()
        self._sessions[session.session_id] = session

        if self.is_available:
            await self._store_session_neo4j(session)

    async def add_query_to_session(
        self,
        session_id: str,
        question: str,
        sql: Optional[str] = None,
        confidence: float = 0.0,
        tables: List[str] = None,
        execution_time_ms: int = 0
    ) -> QueryRecord:
        """
        Add a query to session history.

        Args:
            session_id: Session identifier.
            question: Natural language question.
            sql: Generated SQL.
            confidence: Confidence score.
            tables: Tables used in query.
            execution_time_ms: Time to generate.

        Returns:
            QueryRecord for the new query.
        """
        session = await self.get_session(session_id)
        if not session:
            session = await self.create_session()

        query = QueryRecord(
            query_id=f"query_{uuid.uuid4().hex[:12]}",
            question=question,
            generated_sql=sql,
            confidence=confidence,
            tables_used=tables or [],
            execution_time_ms=execution_time_ms
        )

        session.queries.append(query)
        session.tables_referenced.update(tables or [])
        await self.update_session(session)

        # Store query as entity in behavioral graph
        if self.is_available:
            await self._store_query_neo4j(query, session)

        return query

    async def record_feedback(
        self,
        session_id: str,
        query_id: str,
        feedback: FeedbackType,
        comment: Optional[str] = None,
        corrected_sql: Optional[str] = None
    ):
        """
        Record user feedback for a query.

        Args:
            session_id: Session identifier.
            query_id: Query identifier.
            feedback: Type of feedback.
            comment: Optional feedback comment.
            corrected_sql: Optional corrected SQL if user edited.
        """
        session = await self.get_session(session_id)
        if not session:
            return

        for query in session.queries:
            if query.query_id == query_id:
                query.feedback = feedback
                query.feedback_comment = comment
                query.corrected_sql = corrected_sql
                break

        await self.update_session(session)

        # Update in Neo4j
        if self.is_available:
            await self._update_query_feedback_neo4j(query_id, feedback, comment, corrected_sql)

    # =========================================================================
    # User Profile Management
    # =========================================================================

    async def get_user_profile(self, user_id: str) -> UserProfile:
        """
        Get user profile, creating if doesn't exist.

        Args:
            user_id: User identifier.

        Returns:
            UserProfile for the user.
        """
        # Check cache first
        if user_id in self._profiles:
            return self._profiles[user_id]

        # Try Neo4j if available
        if self.is_available:
            profile = await self._load_profile_neo4j(user_id)
            if profile:
                self._profiles[user_id] = profile
                return profile

        # Create new profile
        profile = UserProfile(user_id=user_id)
        self._profiles[user_id] = profile

        if self.is_available:
            await self._store_profile_neo4j(profile)

        return profile

    async def update_user_profile(self, profile: UserProfile):
        """
        Update user profile.

        Args:
            profile: UserProfile to update.
        """
        profile.last_active = datetime.utcnow().isoformat()
        self._profiles[profile.user_id] = profile

        if self.is_available:
            await self._store_profile_neo4j(profile)

    async def learn_from_query(self, user_id: str, query: QueryRecord):
        """
        Update user profile based on query patterns.

        Args:
            user_id: User identifier.
            query: Query to learn from.
        """
        profile = await self.get_user_profile(user_id)

        # Update query counts
        profile.total_queries += 1
        if query.feedback == FeedbackType.THUMBS_UP or query.feedback == FeedbackType.EXECUTED:
            profile.successful_queries += 1

        # Learn preferred tables
        for table in query.tables_used:
            if table not in profile.preferred_tables:
                profile.preferred_tables.append(table)
            else:
                # Move to front if used again (most recently used)
                profile.preferred_tables.remove(table)
                profile.preferred_tables.insert(0, table)

        # Keep only top 20 preferred tables
        profile.preferred_tables = profile.preferred_tables[:20]

        await self.update_user_profile(profile)

    # =========================================================================
    # Behavioral Graph Queries
    # =========================================================================

    async def find_similar_queries(
        self,
        question: str,
        limit: int = 5
    ) -> List[Dict[str, Any]]:
        """
        Find similar past queries for few-shot learning.

        Args:
            question: Question to find similar queries for.
            limit: Maximum number of results.

        Returns:
            List of similar queries with their SQL.
        """
        if not self.is_available:
            return []

        try:
            with self._driver.session() as session:
                # Simple text similarity using full-text search
                # In production, would use embedding similarity
                result = session.run("""
                    MATCH (q:NL2SQLQuery)
                    WHERE q.feedback IN ['THUMBS_UP', 'EXECUTED']
                    AND toLower(q.question) CONTAINS toLower($search_terms)
                    RETURN q.question as question,
                           q.generated_sql as sql,
                           q.confidence as confidence
                    ORDER BY q.confidence DESC
                    LIMIT $limit
                """, search_terms=question.split()[0], limit=limit)

                return [dict(record) for record in result]
        except Exception as e:
            print(f"Warning: Failed to find similar queries: {e}")
            return []

    async def get_query_statistics(self, user_id: Optional[str] = None) -> Dict[str, Any]:
        """
        Get query statistics for analytics.

        Args:
            user_id: Optional user to filter by.

        Returns:
            Dictionary of statistics.
        """
        if not self.is_available:
            return {
                "total_queries": 0,
                "successful_queries": 0,
                "success_rate": 0.0,
                "top_tables": [],
                "avg_confidence": 0.0
            }

        try:
            with self._driver.session() as session:
                if user_id:
                    result = session.run("""
                        MATCH (q:NL2SQLQuery)-[:ASKED_BY]->(u:User {id: $user_id})
                        WITH count(q) as total,
                             count(CASE WHEN q.feedback IN ['THUMBS_UP', 'EXECUTED'] THEN 1 END) as successful,
                             avg(q.confidence) as avg_conf
                        RETURN total, successful,
                               CASE WHEN total > 0 THEN toFloat(successful) / total ELSE 0 END as rate,
                               avg_conf
                    """, user_id=user_id)
                else:
                    result = session.run("""
                        MATCH (q:NL2SQLQuery)
                        WITH count(q) as total,
                             count(CASE WHEN q.feedback IN ['THUMBS_UP', 'EXECUTED'] THEN 1 END) as successful,
                             avg(q.confidence) as avg_conf
                        RETURN total, successful,
                               CASE WHEN total > 0 THEN toFloat(successful) / total ELSE 0 END as rate,
                               avg_conf
                    """)

                record = result.single()
                if record:
                    return {
                        "total_queries": record["total"],
                        "successful_queries": record["successful"],
                        "success_rate": record["rate"],
                        "avg_confidence": record["avg_conf"] or 0.0
                    }
        except Exception as e:
            print(f"Warning: Failed to get query statistics: {e}")

        return {"total_queries": 0, "successful_queries": 0, "success_rate": 0.0}

    # =========================================================================
    # Neo4j Storage Implementation
    # =========================================================================

    async def _store_session_neo4j(self, session: SessionContext):
        """Store session in Neo4j."""
        try:
            with self._driver.session() as db_session:
                db_session.run("""
                    MERGE (s:NL2SQLSession {id: $session_id})
                    SET s.user_id = $user_id,
                        s.created_at = $created_at,
                        s.last_activity = $last_activity,
                        s.tables_referenced = $tables,
                        s.query_count = $query_count
                """,
                    session_id=session.session_id,
                    user_id=session.user_id,
                    created_at=session.created_at,
                    last_activity=session.last_activity,
                    tables=list(session.tables_referenced),
                    query_count=len(session.queries)
                )
        except Exception as e:
            print(f"Warning: Failed to store session: {e}")

    async def _load_session_neo4j(self, session_id: str) -> Optional[SessionContext]:
        """Load session from Neo4j."""
        try:
            with self._driver.session() as db_session:
                result = db_session.run("""
                    MATCH (s:NL2SQLSession {id: $session_id})
                    RETURN s
                """, session_id=session_id)

                record = result.single()
                if record:
                    node = record["s"]
                    return SessionContext(
                        session_id=node["id"],
                        user_id=node.get("user_id"),
                        created_at=node.get("created_at", datetime.utcnow().isoformat()),
                        last_activity=node.get("last_activity", datetime.utcnow().isoformat()),
                        tables_referenced=set(node.get("tables_referenced", []))
                    )
        except Exception as e:
            print(f"Warning: Failed to load session: {e}")
        return None

    async def _store_query_neo4j(self, query: QueryRecord, session: SessionContext):
        """Store query as entity in Neo4j behavioral graph."""
        try:
            with self._driver.session() as db_session:
                # Create query node
                db_session.run("""
                    MERGE (q:NL2SQLQuery {id: $query_id})
                    SET q.question = $question,
                        q.generated_sql = $sql,
                        q.confidence = $confidence,
                        q.execution_time_ms = $exec_time,
                        q.timestamp = $timestamp,
                        q.tables_used = $tables

                    WITH q
                    MATCH (s:NL2SQLSession {id: $session_id})
                    MERGE (q)-[:IN_SESSION]->(s)
                """,
                    query_id=query.query_id,
                    question=query.question,
                    sql=query.generated_sql,
                    confidence=query.confidence,
                    exec_time=query.execution_time_ms,
                    timestamp=query.timestamp,
                    tables=query.tables_used,
                    session_id=session.session_id
                )

                # Link to user if available
                if session.user_id:
                    db_session.run("""
                        MATCH (q:NL2SQLQuery {id: $query_id})
                        MERGE (u:User {id: $user_id})
                        MERGE (q)-[:ASKED_BY]->(u)
                    """, query_id=query.query_id, user_id=session.user_id)

                # Link to referenced tables
                for table in query.tables_used:
                    db_session.run("""
                        MATCH (q:NL2SQLQuery {id: $query_id})
                        MERGE (t:Table {name: $table_name})
                        MERGE (q)-[:REFERENCES]->(t)
                    """, query_id=query.query_id, table_name=table)

        except Exception as e:
            print(f"Warning: Failed to store query: {e}")

    async def _update_query_feedback_neo4j(
        self,
        query_id: str,
        feedback: FeedbackType,
        comment: Optional[str],
        corrected_sql: Optional[str]
    ):
        """Update query feedback in Neo4j."""
        try:
            with self._driver.session() as db_session:
                db_session.run("""
                    MATCH (q:NL2SQLQuery {id: $query_id})
                    SET q.feedback = $feedback,
                        q.feedback_comment = $comment,
                        q.corrected_sql = $corrected_sql,
                        q.feedback_at = datetime()
                """,
                    query_id=query_id,
                    feedback=feedback.value,
                    comment=comment,
                    corrected_sql=corrected_sql
                )
        except Exception as e:
            print(f"Warning: Failed to update query feedback: {e}")

    async def _store_profile_neo4j(self, profile: UserProfile):
        """Store user profile in Neo4j."""
        try:
            with self._driver.session() as db_session:
                db_session.run("""
                    MERGE (u:User {id: $user_id})
                    SET u.preferred_tables = $preferred_tables,
                        u.default_filters = $default_filters,
                        u.sql_style = $sql_style,
                        u.complexity_level = $complexity_level,
                        u.total_queries = $total_queries,
                        u.successful_queries = $successful_queries,
                        u.last_active = $last_active,
                        u.created_at = $created_at
                """,
                    user_id=profile.user_id,
                    preferred_tables=profile.preferred_tables,
                    default_filters=str(profile.default_filters),
                    sql_style=profile.sql_style,
                    complexity_level=profile.complexity_level,
                    total_queries=profile.total_queries,
                    successful_queries=profile.successful_queries,
                    last_active=profile.last_active,
                    created_at=profile.created_at
                )
        except Exception as e:
            print(f"Warning: Failed to store profile: {e}")

    async def _load_profile_neo4j(self, user_id: str) -> Optional[UserProfile]:
        """Load user profile from Neo4j."""
        try:
            with self._driver.session() as db_session:
                result = db_session.run("""
                    MATCH (u:User {id: $user_id})
                    RETURN u
                """, user_id=user_id)

                record = result.single()
                if record:
                    node = record["u"]
                    return UserProfile(
                        user_id=node["id"],
                        preferred_tables=node.get("preferred_tables", []),
                        sql_style=node.get("sql_style", "readable"),
                        complexity_level=node.get("complexity_level", "intermediate"),
                        total_queries=node.get("total_queries", 0),
                        successful_queries=node.get("successful_queries", 0),
                        last_active=node.get("last_active", datetime.utcnow().isoformat()),
                        created_at=node.get("created_at", datetime.utcnow().isoformat())
                    )
        except Exception as e:
            print(f"Warning: Failed to load profile: {e}")
        return None


# Singleton instance
_session_manager: Optional[SessionManager] = None


def get_session_manager() -> SessionManager:
    """Get or create session manager singleton."""
    global _session_manager
    if _session_manager is None:
        _session_manager = SessionManager()
    return _session_manager


async def initialize_session_manager() -> bool:
    """Initialize the session manager."""
    manager = get_session_manager()
    return await manager.initialize()
