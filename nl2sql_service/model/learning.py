"""
Model Learning Module - Feedback and question tracking for Talk to My Data Model

Phase 19.4: Implements learning features for metadata exploration:
- Popular question tracking
- Feedback integration (thumbs up/down)
- Question-entity correlation learning

Design Principle:
- Learn which questions are commonly asked about specific entities
- Track feedback to improve response quality
- Share learnings across users exploring similar metadata
"""

import logging
from datetime import datetime
from dataclasses import dataclass, field, asdict
from typing import Optional, List, Dict, Any
from collections import defaultdict
from enum import Enum

logger = logging.getLogger(__name__)


# =============================================================================
# Data Models
# =============================================================================

class FeedbackType(str, Enum):
    """Type of user feedback."""
    THUMBS_UP = "thumbs_up"
    THUMBS_DOWN = "thumbs_down"
    SUGGESTION_CLICKED = "suggestion_clicked"
    ENTITY_SELECTED = "entity_selected"


@dataclass
class QuestionPattern:
    """
    A tracked question pattern for an entity type.

    Tracks popular questions by entity type to provide better suggestions.
    """
    pattern: str  # e.g., "Show lineage for {entity}"
    entity_type: str  # e.g., "table"
    ask_count: int = 1
    success_rate: float = 1.0  # Based on positive feedback

    # Metadata
    first_asked: str = field(default_factory=lambda: datetime.utcnow().isoformat())
    last_asked: str = field(default_factory=lambda: datetime.utcnow().isoformat())

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "QuestionPattern":
        return cls(**data)


@dataclass
class EntityLearning:
    """
    Learning data for a specific entity.

    Tracks what questions are commonly asked about this entity
    and which are most successful.
    """
    entity_id: str
    entity_name: str
    entity_type: str

    # Question history
    questions_asked: List[str] = field(default_factory=list)
    question_count: int = 0

    # Feedback
    positive_feedback_count: int = 0
    negative_feedback_count: int = 0

    # Popular follow-ups from this entity
    popular_followups: List[str] = field(default_factory=list)

    # Related entities commonly explored together
    related_entities: List[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class ModelFeedback:
    """
    Feedback record for a model chat response.
    """
    conversation_id: str
    message_id: str
    feedback_type: FeedbackType
    entity_ids: List[str] = field(default_factory=list)
    question: str = ""
    timestamp: str = field(default_factory=lambda: datetime.utcnow().isoformat())

    # Optional correction
    correction_text: Optional[str] = None


# =============================================================================
# Model Learning Manager
# =============================================================================

class ModelLearningManager:
    """
    Manages learning for model chat / metadata exploration.

    Tracks:
    - Popular questions by entity type
    - Feedback on responses
    - Question-entity correlations
    """

    def __init__(self):
        self._storage = None
        self._initialized = False

        # In-memory caches
        self._question_patterns: Dict[str, List[QuestionPattern]] = defaultdict(list)
        self._entity_learnings: Dict[str, EntityLearning] = {}
        self._feedback_history: List[ModelFeedback] = []

        # Popular questions by entity type (built-in defaults)
        self._default_questions: Dict[str, List[str]] = {
            "table": [
                "Show lineage for this table",
                "What columns does this table have?",
                "Who owns this table?",
                "What tables depend on this?",
                "Show relationships for this table"
            ],
            "column": [
                "Where does this column come from?",
                "What tables use this column?",
                "What does this column mean?"
            ],
            "model": [
                "Show upstream dependencies",
                "What does this model create?",
                "Show the SQL for this model"
            ],
            "glossary_term": [
                "Which tables implement this term?",
                "Show related terms"
            ]
        }

    async def initialize(self, storage=None) -> bool:
        """Initialize learning manager."""
        try:
            self._storage = storage
            if storage:
                await self._load_learnings()
            self._initialized = True
            logger.info("ModelLearningManager initialized")
            return True
        except Exception as e:
            logger.error(f"Failed to initialize learning manager: {e}")
            return False

    # =========================================================================
    # Popular Questions
    # =========================================================================

    def get_popular_questions(
        self,
        entity_type: str,
        entity_id: Optional[str] = None,
        limit: int = 5
    ) -> List[str]:
        """
        Get popular questions for an entity type or specific entity.

        Args:
            entity_type: Type of entity (table, column, etc.)
            entity_id: Optional specific entity ID
            limit: Maximum questions to return

        Returns:
            List of popular question strings
        """
        questions = []

        # Check entity-specific learnings first
        if entity_id and entity_id in self._entity_learnings:
            learning = self._entity_learnings[entity_id]
            questions.extend(learning.popular_followups[:limit])

        # Add learned patterns for this type
        if entity_type in self._question_patterns:
            patterns = sorted(
                self._question_patterns[entity_type],
                key=lambda p: p.ask_count * p.success_rate,
                reverse=True
            )
            for pattern in patterns[:limit]:
                if pattern.pattern not in questions:
                    questions.append(pattern.pattern)

        # Fill with defaults if needed
        defaults = self._default_questions.get(entity_type, [])
        for q in defaults:
            if len(questions) >= limit:
                break
            if q not in questions:
                questions.append(q)

        return questions[:limit]

    # =========================================================================
    # Question Tracking
    # =========================================================================

    async def track_question(
        self,
        question: str,
        entity_type: str,
        entity_ids: List[str],
        intent: str
    ):
        """
        Track a question asked about entities.

        Args:
            question: The question text
            entity_type: Primary entity type
            entity_ids: IDs of entities involved
            intent: Detected intent
        """
        # Create pattern from question (simplified - remove specific names)
        pattern = self._generalize_question(question)

        # Update question pattern count
        found = False
        for p in self._question_patterns[entity_type]:
            if p.pattern == pattern:
                p.ask_count += 1
                p.last_asked = datetime.utcnow().isoformat()
                found = True
                break

        if not found:
            self._question_patterns[entity_type].append(QuestionPattern(
                pattern=pattern,
                entity_type=entity_type
            ))

        # Update entity-specific learning
        for entity_id in entity_ids:
            if entity_id not in self._entity_learnings:
                self._entity_learnings[entity_id] = EntityLearning(
                    entity_id=entity_id,
                    entity_name=entity_id,  # Will be updated with real name
                    entity_type=entity_type
                )

            learning = self._entity_learnings[entity_id]
            if question not in learning.questions_asked:
                learning.questions_asked.append(question)
            learning.question_count += 1

        # Track co-occurrence of entities
        if len(entity_ids) > 1:
            for i, eid in enumerate(entity_ids):
                if eid in self._entity_learnings:
                    others = [e for e in entity_ids if e != eid]
                    for other in others:
                        if other not in self._entity_learnings[eid].related_entities:
                            self._entity_learnings[eid].related_entities.append(other)

    def _generalize_question(self, question: str) -> str:
        """
        Generalize a question by removing specific entity names.

        "What tables contain customer data?" -> "What tables contain {term} data?"
        """
        # Simple generalization - replace quoted terms
        import re
        # Replace backtick-quoted terms
        pattern = re.sub(r'`[^`]+`', '{entity}', question)
        # Replace double-quoted terms
        pattern = re.sub(r'"[^"]+"', '{entity}', pattern)
        # Replace common table prefixes
        pattern = re.sub(r'\b(dim_|fct_|stg_|raw_)\w+', '{entity}', pattern)
        return pattern

    # =========================================================================
    # Feedback Integration
    # =========================================================================

    async def record_feedback(
        self,
        conversation_id: str,
        message_id: str,
        feedback_type: FeedbackType,
        question: str = "",
        entity_ids: Optional[List[str]] = None,
        correction_text: Optional[str] = None
    ):
        """
        Record user feedback on a response.

        Args:
            conversation_id: Conversation identifier
            message_id: Message that received feedback
            feedback_type: Type of feedback
            question: Original question
            entity_ids: Entities involved
            correction_text: User's correction if applicable
        """
        feedback = ModelFeedback(
            conversation_id=conversation_id,
            message_id=message_id,
            feedback_type=feedback_type,
            entity_ids=entity_ids or [],
            question=question,
            correction_text=correction_text
        )

        self._feedback_history.append(feedback)

        # Update entity learning based on feedback
        if entity_ids:
            for entity_id in entity_ids:
                if entity_id in self._entity_learnings:
                    learning = self._entity_learnings[entity_id]
                    if feedback_type == FeedbackType.THUMBS_UP:
                        learning.positive_feedback_count += 1
                    elif feedback_type == FeedbackType.THUMBS_DOWN:
                        learning.negative_feedback_count += 1

        # Update question pattern success rate
        if question:
            pattern = self._generalize_question(question)
            for patterns in self._question_patterns.values():
                for p in patterns:
                    if p.pattern == pattern:
                        total = p.ask_count
                        if feedback_type == FeedbackType.THUMBS_UP:
                            p.success_rate = min(1.0, p.success_rate + 0.1 / total)
                        elif feedback_type == FeedbackType.THUMBS_DOWN:
                            p.success_rate = max(0.0, p.success_rate - 0.1 / total)
                        break

        # Persist if storage available
        await self._persist_feedback(feedback)

    async def track_suggestion_click(
        self,
        conversation_id: str,
        suggestion: str,
        entity_ids: List[str]
    ):
        """
        Track when a user clicks on a suggested question.

        This helps us learn which suggestions are most valuable.
        """
        await self.record_feedback(
            conversation_id=conversation_id,
            message_id="",
            feedback_type=FeedbackType.SUGGESTION_CLICKED,
            question=suggestion,
            entity_ids=entity_ids
        )

        # Boost this question pattern's popularity
        pattern = self._generalize_question(suggestion)
        for patterns in self._question_patterns.values():
            for p in patterns:
                if p.pattern == pattern:
                    p.ask_count += 1  # Suggestion clicks count toward popularity
                    break

    # =========================================================================
    # Learning Insights
    # =========================================================================

    def get_related_entities(self, entity_id: str, limit: int = 5) -> List[str]:
        """
        Get entities commonly explored together with this one.

        Args:
            entity_id: Entity to find related entities for
            limit: Maximum related entities to return

        Returns:
            List of related entity IDs
        """
        if entity_id not in self._entity_learnings:
            return []

        return self._entity_learnings[entity_id].related_entities[:limit]

    def get_feedback_stats(self) -> Dict[str, Any]:
        """Get overall feedback statistics."""
        total = len(self._feedback_history)
        if total == 0:
            return {"total": 0, "positive_rate": 0.0}

        positive = sum(
            1 for f in self._feedback_history
            if f.feedback_type == FeedbackType.THUMBS_UP
        )
        negative = sum(
            1 for f in self._feedback_history
            if f.feedback_type == FeedbackType.THUMBS_DOWN
        )

        return {
            "total": total,
            "positive": positive,
            "negative": negative,
            "positive_rate": positive / (positive + negative) if (positive + negative) > 0 else 0.0,
            "suggestion_clicks": sum(
                1 for f in self._feedback_history
                if f.feedback_type == FeedbackType.SUGGESTION_CLICKED
            )
        }

    # =========================================================================
    # Persistence
    # =========================================================================

    async def _load_learnings(self):
        """Load learnings from storage."""
        if not self._storage:
            return

        try:
            # Load question patterns
            query = """
                MATCH (qp:ModelQuestionPattern)
                RETURN qp
            """
            results = await self._storage.execute_query(query, {})
            for record in results:
                node = record.get("qp", {})
                pattern = QuestionPattern(
                    pattern=node.get("pattern", ""),
                    entity_type=node.get("entity_type", ""),
                    ask_count=node.get("ask_count", 1),
                    success_rate=node.get("success_rate", 1.0),
                    first_asked=node.get("first_asked", ""),
                    last_asked=node.get("last_asked", "")
                )
                self._question_patterns[pattern.entity_type].append(pattern)

            logger.info(f"Loaded {sum(len(p) for p in self._question_patterns.values())} question patterns")
        except Exception as e:
            logger.warning(f"Failed to load learnings: {e}")

    async def _persist_feedback(self, feedback: ModelFeedback):
        """Persist feedback to storage."""
        if not self._storage:
            return

        try:
            query = """
                CREATE (f:ModelFeedback {
                    conversation_id: $conversation_id,
                    message_id: $message_id,
                    feedback_type: $feedback_type,
                    entity_ids: $entity_ids,
                    question: $question,
                    timestamp: $timestamp,
                    correction_text: $correction_text
                })
            """
            await self._storage.execute_query(query, {
                "conversation_id": feedback.conversation_id,
                "message_id": feedback.message_id,
                "feedback_type": feedback.feedback_type.value,
                "entity_ids": feedback.entity_ids,
                "question": feedback.question,
                "timestamp": feedback.timestamp,
                "correction_text": feedback.correction_text
            })
        except Exception as e:
            logger.warning(f"Failed to persist feedback: {e}")


# =============================================================================
# Singleton
# =============================================================================

_model_learning_manager: Optional[ModelLearningManager] = None


def get_model_learning_manager() -> ModelLearningManager:
    """Get or create model learning manager singleton."""
    global _model_learning_manager
    if _model_learning_manager is None:
        _model_learning_manager = ModelLearningManager()
    return _model_learning_manager


async def initialize_model_learning_manager(storage=None) -> bool:
    """Initialize the model learning manager."""
    manager = get_model_learning_manager()
    return await manager.initialize(storage)
