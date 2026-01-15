"""
Chat Service - Core conversation management for Talk to My Data

Orchestrates conversations, integrates with NL2SQL pipeline, and manages
streaming responses.

Design Principles (from Requirements Interview):
1. Honesty over polish - Admit uncertainty, show confidence scores
2. User sovereignty - User preferences override org defaults
3. Non-intrusive intelligence - Suggestions at end, never interrupt
4. Role-aware defaults - Adapt interpretation based on user role
5. Read-only safety - Never modify data
"""

import asyncio
import uuid
import time
from datetime import datetime
from typing import Optional, List, Dict, Any, AsyncGenerator
from dataclasses import dataclass

from .models import (
    Message,
    MessageRole,
    MessageType,
    Conversation,
    ConversationStatus,
    ChatRequest,
    ChatResponse,
    SQLResult,
    Clarification,
    ClarificationOption,
    StreamChunk,
    StreamChunkType,
)
from .memory import (
    MemoryManager,
    SessionMemory,
    UserMemory,
    FilterContext,
    get_memory_manager,
    initialize_memory_manager,
)
from .context import (
    ContextBuilder,
    ConversationContext,
    ConversationSummarizer,
    get_context_builder,
)
from .learning import (
    LearningManager,
    LearningResult,
    LearningSource,
    TokenBudget,
    get_learning_manager,
    initialize_learning_manager,
)
from ..api.models.requests import PipelineRequest
from ..api.models.responses import ResponseStatus
from ..memory.session_manager import get_session_manager, SessionManager
from ..config import get_config


# =============================================================================
# Constants
# =============================================================================

CONFIDENCE_THRESHOLD = 0.60  # Ask for clarification below this
MAX_CLARIFICATION_ROUNDS = 3
CONTEXT_WINDOW_MESSAGES = 10


# =============================================================================
# Chat Service
# =============================================================================

class ChatService:
    """
    Core chat service for Talk to My Data.

    Manages conversations, integrates with NL2SQL pipeline, and handles
    streaming responses with full transparency.

    Memory Architecture (Phase 17.2):
    - SessionMemory: Ephemeral, tracks current conversation context
    - UserMemory: Persistent preferences and learned patterns
    - OrganizationMemory: Shared knowledge across users

    Learning Architecture (Phase 17.3):
    - Role-based learning: Corrections apply to similar roles
    - Feedback integration: Skip clarification after learning
    - Token budget tracking with warnings
    """

    def __init__(self):
        self._conversations: Dict[str, Conversation] = {}
        self._session_manager: Optional[SessionManager] = None
        self._memory_manager: Optional[MemoryManager] = None
        self._context_builder: Optional[ContextBuilder] = None
        self._summarizer: Optional[ConversationSummarizer] = None
        self._learning_manager: Optional[LearningManager] = None
        self._initialized = False

    async def initialize(self) -> bool:
        """Initialize the chat service with memory, context, and learning components."""
        try:
            # Initialize session manager (Neo4j)
            self._session_manager = get_session_manager()

            # Initialize memory manager (3-layer architecture)
            self._memory_manager = get_memory_manager()
            await self._memory_manager.initialize()

            # Initialize context builder
            self._context_builder = get_context_builder()
            await self._context_builder.initialize()

            # Initialize conversation summarizer
            self._summarizer = ConversationSummarizer()

            # Initialize learning manager (Phase 17.3)
            self._learning_manager = get_learning_manager()
            await self._learning_manager.initialize()

            self._initialized = True
            print("Chat service initialized with memory, context, and learning support")
            return True
        except Exception as e:
            print(f"Warning: Chat service initialization failed: {e}")
            # Graceful degradation - service still works without memory/learning
            self._initialized = True
            return False

    async def close(self):
        """Cleanup resources."""
        self._initialized = False

    # =========================================================================
    # Conversation Management
    # =========================================================================

    async def create_conversation(
        self,
        user_id: Optional[str] = None,
        user_role: Optional[str] = None
    ) -> Conversation:
        """
        Create a new conversation.

        Args:
            user_id: Optional user identifier
            user_role: User's business role for role-based defaults

        Returns:
            New Conversation instance
        """
        conversation = Conversation(
            user_id=user_id,
            user_role=user_role
        )

        # Add system welcome message
        welcome = Message(
            role=MessageRole.SYSTEM,
            type=MessageType.TEXT,
            content="I'm ready to help you explore your data. Ask me anything about your data, and I'll generate SQL queries to answer your questions. I'll always show you the SQL I generate so you can verify it."
        )
        conversation.add_message(welcome)

        self._conversations[conversation.id] = conversation

        # Persist to Neo4j if available
        await self._persist_conversation(conversation)

        return conversation

    async def get_conversation(self, conversation_id: str) -> Optional[Conversation]:
        """
        Get a conversation by ID.

        Args:
            conversation_id: Conversation identifier

        Returns:
            Conversation or None if not found
        """
        # Check memory cache
        if conversation_id in self._conversations:
            return self._conversations[conversation_id]

        # Try to load from Neo4j
        conversation = await self._load_conversation(conversation_id)
        if conversation:
            self._conversations[conversation_id] = conversation

        return conversation

    async def list_conversations(
        self,
        user_id: Optional[str] = None,
        limit: int = 20
    ) -> List[Dict[str, Any]]:
        """
        List conversations, optionally filtered by user.

        Args:
            user_id: Filter by user (None for all)
            limit: Maximum number to return

        Returns:
            List of conversation summaries
        """
        conversations = []

        for conv in self._conversations.values():
            if user_id and conv.user_id != user_id:
                continue
            conversations.append(conv.to_summary())

        # Sort by updated_at descending
        conversations.sort(key=lambda x: x["updated_at"], reverse=True)

        return conversations[:limit]

    async def fork_conversation(
        self,
        conversation_id: str,
        fork_point_message_id: Optional[str] = None
    ) -> Optional[Conversation]:
        """
        Fork a conversation for "what-if" exploration.

        Args:
            conversation_id: Conversation to fork
            fork_point_message_id: Message to fork from (None = latest)

        Returns:
            New forked Conversation
        """
        original = await self.get_conversation(conversation_id)
        if not original:
            return None

        # Find fork point
        if fork_point_message_id:
            fork_index = next(
                (i for i, m in enumerate(original.messages) if m.id == fork_point_message_id),
                len(original.messages)
            )
        else:
            fork_index = len(original.messages)

        # Create forked conversation
        forked = Conversation(
            user_id=original.user_id,
            user_role=original.user_role,
            messages=original.messages[:fork_index].copy(),
            tables_in_context=original.tables_in_context.copy(),
            filters_in_context=original.filters_in_context.copy(),
            resolved_terms=original.resolved_terms.copy(),
            forked_from=original.id,
            fork_point_message_id=fork_point_message_id,
            status=ConversationStatus.ACTIVE
        )

        forked.message_count = len(forked.messages)
        self._conversations[forked.id] = forked

        # Mark original as forked
        original.status = ConversationStatus.FORKED
        await self._persist_conversation(original)
        await self._persist_conversation(forked)

        return forked

    # =========================================================================
    # Message Processing
    # =========================================================================

    async def process_message(
        self,
        request: ChatRequest
    ) -> ChatResponse:
        """
        Process a user message and generate response.

        Non-streaming version - returns complete response.

        Args:
            request: Chat request with message

        Returns:
            ChatResponse with assistant's response
        """
        start_time = time.time()

        # Get or create conversation
        if request.conversation_id:
            conversation = await self.get_conversation(request.conversation_id)
            if not conversation:
                conversation = await self.create_conversation(
                    request.user_id,
                    request.user_role
                )
        else:
            conversation = await self.create_conversation(
                request.user_id,
                request.user_role
            )

        # Build rich context using memory layers
        context = await self._build_conversation_context(
            conversation, request.message, request.user_id, request.user_role
        )

        # Add user message
        user_message = Message(
            role=MessageRole.USER,
            type=MessageType.TEXT,
            content=request.message,
            clarification_response=request.clarification_response
        )
        conversation.add_message(user_message)

        # Handle clarification response
        if request.clarification_response and conversation.status == ConversationStatus.WAITING_CLARIFICATION:
            response_message = await self._handle_clarification_response(
                conversation,
                request,
                context
            )
        else:
            # Process as new question with context
            response_message = await self._process_question(
                conversation,
                request,
                context
            )

        # Add response to conversation
        response_message.processing_time_ms = int((time.time() - start_time) * 1000)
        conversation.add_message(response_message)

        # Update memory layers after response
        await self._update_memory_after_response(
            conversation, request, response_message, context
        )

        # Persist
        await self._persist_conversation(conversation)

        return ChatResponse(
            conversation_id=conversation.id,
            message=response_message,
            status=conversation.status,
            context_summary={
                "tables_in_context": conversation.tables_in_context,
                "message_count": conversation.message_count,
                "resolved_terms": conversation.resolved_terms,
                "active_filters": context.active_filters if context else [],
                "temporal_context": context.temporal.detected_period if context and context.temporal else None
            }
        )

    async def process_message_stream(
        self,
        request: ChatRequest
    ) -> AsyncGenerator[StreamChunk, None]:
        """
        Process a user message with streaming response.

        Yields chunks as processing progresses for real-time UI updates.

        Args:
            request: Chat request with message

        Yields:
            StreamChunk updates
        """
        # Get or create conversation
        if request.conversation_id:
            conversation = await self.get_conversation(request.conversation_id)
            if not conversation:
                conversation = await self.create_conversation(
                    request.user_id,
                    request.user_role
                )
        else:
            conversation = await self.create_conversation(
                request.user_id,
                request.user_role
            )

        # Add user message
        user_message = Message(
            role=MessageRole.USER,
            type=MessageType.TEXT,
            content=request.message,
            clarification_response=request.clarification_response
        )
        conversation.add_message(user_message)

        # Stream processing
        async for chunk in self._stream_question_processing(conversation, request):
            yield chunk

        # Persist
        await self._persist_conversation(conversation)

    # =========================================================================
    # Question Processing (Internal)
    # =========================================================================

    async def _process_question(
        self,
        conversation: Conversation,
        request: ChatRequest,
        context: Optional[ConversationContext] = None
    ) -> Message:
        """
        Process a user question through the NL2SQL pipeline.

        Args:
            conversation: Current conversation
            request: User's request
            context: Rich conversation context from memory layers

        Returns:
            Assistant's response message
        """
        try:
            # Import pipeline function
            from ..api.routers.pipeline import run_pipeline

            # Build preferences from context
            preferences = {
                "user_role": request.user_role or conversation.user_role,
                "tables_in_context": conversation.tables_in_context,
                "resolved_terms": conversation.resolved_terms
            }

            # Enhance preferences with context (Phase 17.2)
            if context:
                # Add user's term preferences
                preferences["resolved_terms"].update(context.resolved_terms)

                # Add active filters
                if context.active_filters:
                    preferences["active_filters"] = context.active_filters

                # Add excluded segments
                if context.excluded_segments:
                    preferences["excluded_segments"] = context.excluded_segments

                # Add temporal context
                if context.temporal and context.temporal.detected_period:
                    preferences["temporal"] = {
                        "period": context.temporal.detected_period,
                        "start": context.temporal.period_start,
                        "end": context.temporal.period_end
                    }

                # Add role defaults
                if context.role_context and context.role_context.default_metrics:
                    preferences["default_metrics"] = context.role_context.default_metrics

                # Add context summary for prompt enhancement
                preferences["context_summary"] = context.context_summary

            # Build pipeline request with conversation context
            pipeline_request = PipelineRequest(
                question=request.message,
                session_id=conversation.id,
                user_id=request.user_id,
                include_trace=request.include_pipeline_trace,
                validate_sql=False,  # Don't auto-validate
                preferences=preferences
            )

            # Run pipeline
            pipeline_response = await run_pipeline(pipeline_request)

            # Handle different response statuses
            if pipeline_response.status == ResponseStatus.CLARIFICATION_NEEDED:
                return self._build_clarification_message(pipeline_response, conversation)

            elif pipeline_response.status == ResponseStatus.LOW_CONFIDENCE:
                return self._build_low_confidence_message(pipeline_response)

            elif pipeline_response.status == ResponseStatus.SUCCESS:
                return self._build_success_message(pipeline_response, request.include_pipeline_trace)

            else:
                return self._build_error_message(
                    f"Pipeline returned unexpected status: {pipeline_response.status}"
                )

        except Exception as e:
            # Honest failure - admit we can't do it
            return self._build_error_message(str(e))

    async def _stream_question_processing(
        self,
        conversation: Conversation,
        request: ChatRequest
    ) -> AsyncGenerator[StreamChunk, None]:
        """
        Stream question processing with progressive updates.

        Args:
            conversation: Current conversation
            request: User's request

        Yields:
            StreamChunk updates
        """
        try:
            # Stage 1: Thinking
            yield StreamChunk(
                type=StreamChunkType.THINKING,
                content="Understanding your question...",
                progress=0.1
            )
            await asyncio.sleep(0.1)  # Allow UI to update

            # Import pipeline components
            from ..api.routers.parse import parse_question
            from ..api.routers.traverse import traverse_graph
            from ..api.routers.context import build_context
            from ..api.routers.generate import generate_sql
            from ..api.models.requests import (
                ParseRequest, TraverseRequest, ContextRequest,
                GenerateRequest, TraversalStrategy
            )

            # Stage 2: Parse
            yield StreamChunk(
                type=StreamChunkType.THINKING,
                content="Extracting concepts from your question...",
                progress=0.2
            )

            parse_request = ParseRequest(
                question=request.message,
                session_id=conversation.id,
                user_id=request.user_id
            )
            parse_result = await parse_question(parse_request)

            # Check for clarification
            if parse_result.status == ResponseStatus.CLARIFICATION_NEEDED:
                message = self._build_clarification_message_from_parse(parse_result, conversation)
                conversation.add_message(message)
                yield StreamChunk(
                    type=StreamChunkType.DONE,
                    message_id=message.id
                )
                return

            # Stage 3: Traverse
            yield StreamChunk(
                type=StreamChunkType.THINKING,
                content=f"Finding relevant tables for: {', '.join(c.text for c in parse_result.concepts[:3])}...",
                progress=0.4
            )

            traverse_request = TraverseRequest(
                request_id=parse_result.request_id,
                question=request.message,
                user_id=request.user_id,
                concepts=[
                    {"text": c.text, "type": c.type.value, "confidence": c.confidence}
                    for c in parse_result.concepts
                ],
                strategy=TraversalStrategy.SEMANTIC_FIRST
            )
            traverse_result = await traverse_graph(traverse_request)

            if not traverse_result.tables_found:
                message = self._build_error_message(
                    "I couldn't find any relevant tables for your question. "
                    "Could you rephrase or provide more context?"
                )
                conversation.add_message(message)
                yield StreamChunk(
                    type=StreamChunkType.ERROR,
                    content=message.content
                )
                yield StreamChunk(type=StreamChunkType.DONE, message_id=message.id)
                return

            # Stage 4: Context
            yield StreamChunk(
                type=StreamChunkType.THINKING,
                content=f"Building context from {len(traverse_result.tables_found)} tables...",
                tables=[t.name for t in traverse_result.tables_found],
                progress=0.6
            )

            context_request = ContextRequest(
                request_id=traverse_result.request_id,
                tables=[
                    {
                        "id": t.id,
                        "name": t.name,
                        "relevance_score": t.relevance_score,
                        "columns": t.columns
                    }
                    for t in traverse_result.tables_found
                ],
                join_paths=[
                    {
                        "tables": j.tables,
                        "condition": j.condition,
                        "type": j.type,
                        "confidence": j.confidence
                    }
                    for j in traverse_result.join_paths
                ],
                user_preferences={"user_role": request.user_role}
            )
            context_result = await build_context(context_request)

            # Stage 5: Generate SQL
            yield StreamChunk(
                type=StreamChunkType.THINKING,
                content="Generating SQL query...",
                progress=0.8
            )

            generate_request = GenerateRequest(
                request_id=context_result.request_id,
                question=request.message,
                context_package=context_result.context_package.model_dump()
            )
            generate_result = await generate_sql(generate_request)

            # Stream SQL draft
            yield StreamChunk(
                type=StreamChunkType.SQL_DRAFT,
                sql=generate_result.sql,
                content="Query generated, reviewing...",
                progress=0.9
            )
            await asyncio.sleep(0.2)

            # Final SQL
            yield StreamChunk(
                type=StreamChunkType.SQL_FINAL,
                sql=generate_result.sql,
                confidence=generate_result.confidence,
                tables=[t.name for t in traverse_result.tables_found]
            )

            # Explanation
            yield StreamChunk(
                type=StreamChunkType.EXPLANATION,
                content=generate_result.explanation
            )

            # Build final message
            message = self._build_success_message_from_results(
                generate_result,
                traverse_result,
                request.include_pipeline_trace
            )
            conversation.add_message(message)

            # Suggestions (at end, never interrupt)
            suggestions = self._generate_suggestions(
                request.message,
                traverse_result.tables_found
            )
            for suggestion in suggestions:
                yield StreamChunk(
                    type=StreamChunkType.SUGGESTION,
                    content=suggestion
                )

            yield StreamChunk(
                type=StreamChunkType.DONE,
                message_id=message.id
            )

        except Exception as e:
            message = self._build_error_message(str(e))
            conversation.add_message(message)
            yield StreamChunk(
                type=StreamChunkType.ERROR,
                content=f"I encountered an error: {str(e)}"
            )
            yield StreamChunk(type=StreamChunkType.DONE, message_id=message.id)

    async def _handle_clarification_response(
        self,
        conversation: Conversation,
        request: ChatRequest,
        context: Optional[ConversationContext] = None
    ) -> Message:
        """
        Handle user's response to clarification request.

        Also learns the user's preference for future queries.
        Phase 17.2: Personal preference learning
        Phase 17.3: Role-based learning (corrections apply to similar roles)
        """
        # Store the resolved term
        # Find the last clarification message
        last_clarification = None
        for msg in reversed(conversation.messages):
            if msg.clarification:
                last_clarification = msg
                break

        term_resolved = None
        meaning_resolved = None

        if last_clarification and last_clarification.clarification:
            # Extract the term that was being clarified from the question
            # and store the resolution
            clarification = last_clarification.clarification
            # Store resolution - the option ID maps to the resolved value
            if request.clarification_response:
                # Find the selected option
                for opt in clarification.options:
                    if opt.id == request.clarification_response:
                        # Store in conversation's resolved terms
                        term_resolved = opt.label.lower()
                        meaning_resolved = opt.id
                        conversation.resolved_terms[term_resolved] = meaning_resolved
                        break

        # Learn user preference using LearningManager (Phase 17.3)
        # This enables both personal and role-based learning
        if term_resolved and meaning_resolved and request.user_id:
            if self._learning_manager:
                await self._learning_manager.record_learning(
                    term=term_resolved,
                    preferred_meaning=meaning_resolved,
                    user_id=request.user_id,
                    user_role=request.user_role or conversation.user_role,
                    source=LearningSource.USER_CLARIFICATION
                )
            elif self._memory_manager:
                # Fallback to memory manager if learning not available
                user_memory = await self._memory_manager.get_user_memory(request.user_id)
                user_memory.learn_term_preference(term_resolved, meaning_resolved)
                await self._memory_manager.save_user_memory(user_memory)

        # Now process the original question with the clarification
        conversation.status = ConversationStatus.ACTIVE
        return await self._process_question(conversation, request, context)

    # =========================================================================
    # Memory & Context Helpers (Phase 17.2)
    # =========================================================================

    async def _build_conversation_context(
        self,
        conversation: Conversation,
        question: str,
        user_id: Optional[str],
        user_role: Optional[str]
    ) -> Optional[ConversationContext]:
        """
        Build rich context from memory layers.

        Uses 3-layer priority: Session > User > Organization

        Args:
            conversation: Current conversation
            question: User's question
            user_id: User identifier
            user_role: User's business role

        Returns:
            ConversationContext with all relevant context
        """
        if not self._context_builder:
            return None

        try:
            return await self._context_builder.build_context(
                conversation=conversation,
                question=question,
                user_id=user_id,
                user_role=user_role
            )
        except Exception as e:
            print(f"Warning: Failed to build context: {e}")
            return None

    async def _update_memory_after_response(
        self,
        conversation: Conversation,
        request: ChatRequest,
        response: Message,
        context: Optional[ConversationContext]
    ):
        """
        Update memory layers after processing a response.

        Updates:
        - Session memory (turn count, filters, tables)
        - User memory (query patterns, success rate)
        - Organization memory (popular queries)
        """
        if not self._memory_manager:
            return

        try:
            # Get session memory
            session_memory = self._memory_manager.get_session_memory(
                session_id=conversation.id,
                conversation_id=conversation.id
            )

            # Extract SQL and tables from response
            sql = None
            tables = []
            filters = []

            if response.sql_result:
                sql = response.sql_result.sql
                tables = response.sql_result.tables_used or []

            # Update session memory
            self._memory_manager.update_session_from_response(
                session_memory=session_memory,
                question=request.message,
                answer=response.content[:500],  # Truncate for storage
                sql=sql,
                tables=tables,
                filters=filters
            )

            # Update user memory if user_id provided
            if request.user_id:
                user_memory = await self._memory_manager.get_user_memory(request.user_id)

                # Update role if provided
                if request.user_role and not user_memory.role:
                    user_memory.role = request.user_role

                # Record query pattern for learning
                pattern = self._extract_query_pattern(request.message)
                confidence = response.sql_result.confidence if response.sql_result else 0.5
                success = response.type != MessageType.ERROR

                user_memory.record_query(pattern, confidence, success)

                await self._memory_manager.save_user_memory(user_memory)

            # Update organization memory with popular queries
            if response.type == MessageType.SQL_RESULT and response.sql_result:
                pattern = self._extract_query_pattern(request.message)
                self._memory_manager.add_popular_query(
                    pattern,
                    response.sql_result.confidence
                )

        except Exception as e:
            print(f"Warning: Failed to update memory: {e}")

    def _extract_query_pattern(self, question: str) -> str:
        """
        Extract a generalized pattern from a question.

        E.g., "Top 10 customers by revenue" -> "top {n} {entity} by {metric}"
        """
        import re

        pattern = question.lower()

        # Replace numbers with placeholders
        pattern = re.sub(r'\b\d+\b', '{n}', pattern)

        # Replace common entity names with placeholders
        entities = ["customers", "orders", "products", "users", "sales", "revenue", "profit"]
        for entity in entities:
            if entity in pattern:
                pattern = pattern.replace(entity, '{entity}')
                break

        # Replace time expressions
        time_phrases = ["this quarter", "last quarter", "this month", "last month",
                        "this year", "last year", "ytd", "year to date"]
        for phrase in time_phrases:
            if phrase in pattern:
                pattern = pattern.replace(phrase, '{time_period}')
                break

        return pattern

    # =========================================================================
    # Learning Helpers (Phase 17.3)
    # =========================================================================

    async def _check_learned_term(
        self,
        term: str,
        user_id: Optional[str],
        user_role: Optional[str]
    ) -> LearningResult:
        """
        Check if we've learned the meaning of a term.

        Uses LearningManager to check:
        1. User's personal preference
        2. Role-based learning
        """
        if not self._learning_manager:
            return LearningResult()

        return await self._learning_manager.check_term_learned(
            term=term,
            user_id=user_id,
            user_role=user_role
        )

    async def _get_personalized_defaults(
        self,
        user_id: Optional[str],
        user_role: Optional[str]
    ) -> Dict[str, Any]:
        """Get personalized defaults from learning manager."""
        if not self._learning_manager:
            return {}

        return await self._learning_manager.get_personalized_defaults(
            user_id=user_id,
            user_role=user_role
        )

    def _update_token_budget(
        self,
        conversation: Conversation,
        context: Optional[ConversationContext]
    ) -> Optional[TokenBudget]:
        """
        Update and check token budget for conversation.

        Returns TokenBudget with warning if near limit.
        """
        if not self._learning_manager:
            return None

        # Estimate tokens from context
        tokens = 0
        if context:
            tokens += self._learning_manager.estimate_tokens(context.context_summary)

        # Estimate from conversation messages
        for msg in conversation.messages[-10:]:  # Last 10 messages
            tokens += self._learning_manager.estimate_tokens(msg.content)

        return self._learning_manager.update_token_budget(
            conversation_id=conversation.id,
            tokens=tokens,
            messages=len(conversation.messages),
            tables=len(conversation.tables_in_context)
        )

    async def process_feedback(
        self,
        conversation_id: str,
        message_id: str,
        feedback_type: str,
        feedback_data: Optional[Dict[str, Any]] = None,
        user_id: Optional[str] = None,
        user_role: Optional[str] = None
    ) -> bool:
        """
        Process user feedback on a response.

        Args:
            conversation_id: Conversation containing the message
            message_id: Message being given feedback
            feedback_type: "thumbs_up", "thumbs_down", or "correction"
            feedback_data: Additional data for corrections
            user_id: User giving feedback
            user_role: User's role

        Returns:
            True if feedback was processed successfully
        """
        if not self._learning_manager:
            return False

        try:
            await self._learning_manager.process_feedback(
                conversation_id=conversation_id,
                message_id=message_id,
                feedback_type=feedback_type,
                feedback_data=feedback_data,
                user_id=user_id,
                user_role=user_role
            )
            return True
        except Exception as e:
            print(f"Warning: Failed to process feedback: {e}")
            return False

    # =========================================================================
    # Message Builders
    # =========================================================================

    def _build_clarification_message(self, pipeline_response, conversation: Conversation) -> Message:
        """Build a clarification request message."""
        clarification = pipeline_response.clarification

        options = [
            ClarificationOption(
                id=opt.value,
                label=opt.label,
                description=opt.description
            )
            for opt in clarification.options
        ]

        conversation.status = ConversationStatus.WAITING_CLARIFICATION

        return Message(
            role=MessageRole.ASSISTANT,
            type=MessageType.CLARIFICATION,
            content=clarification.question,
            clarification=Clarification(
                question=clarification.question,
                options=options,
                reason="I want to make sure I understand exactly what you're looking for.",
                confidence_without=0.5
            )
        )

    def _build_clarification_message_from_parse(self, parse_result, conversation: Conversation) -> Message:
        """Build clarification message from parse result."""
        clarification = parse_result.clarification

        options = [
            ClarificationOption(
                id=opt.value,
                label=opt.label,
                description=opt.description
            )
            for opt in clarification.options
        ]

        conversation.status = ConversationStatus.WAITING_CLARIFICATION

        return Message(
            role=MessageRole.ASSISTANT,
            type=MessageType.CLARIFICATION,
            content=clarification.question,
            clarification=Clarification(
                question=clarification.question,
                options=options,
                reason="I found multiple possible interpretations and want to give you the right answer.",
                confidence_without=0.4
            )
        )

    def _build_low_confidence_message(self, pipeline_response) -> Message:
        """Build message for low confidence result (honest failure)."""
        return Message(
            role=MessageRole.ASSISTANT,
            type=MessageType.ERROR,
            content=(
                f"I'm not confident I can answer this correctly. "
                f"{pipeline_response.explanation or 'I could not find the relevant data.'} "
                f"Could you provide more context or rephrase your question?"
            )
        )

    def _build_success_message(self, pipeline_response, include_trace: bool) -> Message:
        """Build success message with SQL result."""
        sql_result = SQLResult(
            sql=pipeline_response.sql,
            explanation=pipeline_response.explanation,
            confidence=pipeline_response.confidence,
            tables_used=[
                t.name for t in (pipeline_response.traverse_result.tables_found if pipeline_response.traverse_result else [])
            ],
            pipeline_trace=(
                {
                    "parse": pipeline_response.parse_result.model_dump() if pipeline_response.parse_result else None,
                    "traverse": pipeline_response.traverse_result.model_dump() if pipeline_response.traverse_result else None,
                    "generate": pipeline_response.generate_result.model_dump() if pipeline_response.generate_result else None,
                }
                if include_trace else None
            )
        )

        suggestions = pipeline_response.follow_up_suggestions or []

        return Message(
            role=MessageRole.ASSISTANT,
            type=MessageType.SQL_RESULT,
            content=pipeline_response.explanation,
            sql_result=sql_result,
            suggestions=suggestions[:3]  # Max 3 suggestions
        )

    def _build_success_message_from_results(
        self,
        generate_result,
        traverse_result,
        include_trace: bool
    ) -> Message:
        """Build success message from individual results."""
        sql_result = SQLResult(
            sql=generate_result.sql,
            explanation=generate_result.explanation,
            confidence=generate_result.confidence,
            tables_used=[t.name for t in traverse_result.tables_found]
        )

        return Message(
            role=MessageRole.ASSISTANT,
            type=MessageType.SQL_RESULT,
            content=generate_result.explanation,
            sql_result=sql_result
        )

    def _build_error_message(self, error: str) -> Message:
        """Build error message (honest failure)."""
        return Message(
            role=MessageRole.ASSISTANT,
            type=MessageType.ERROR,
            content=f"I can't complete this request: {error}. Please try rephrasing your question or provide more details."
        )

    def _generate_suggestions(
        self,
        question: str,
        tables_found: list
    ) -> List[str]:
        """
        Generate proactive follow-up suggestions.

        Based on the question and tables found, suggest related explorations.
        Shown at end of response (never interrupt).
        """
        suggestions = []
        question_lower = question.lower()
        table_names = [t.name.lower() for t in tables_found]

        # Pattern-based suggestions
        if "top" in question_lower:
            suggestions.append("Show the bottom performers for comparison")

        if "revenue" in question_lower or any("revenue" in t for t in table_names):
            suggestions.append("Break down by time period")
            suggestions.append("Show trend over the last 6 months")

        if "customer" in question_lower or any("customer" in t for t in table_names):
            suggestions.append("Segment by customer type")
            suggestions.append("Show geographic distribution")

        if any("order" in t for t in table_names):
            suggestions.append("Show order volume trend")

        # Limit to 3 most relevant
        return suggestions[:3]

    # =========================================================================
    # Persistence (Neo4j)
    # =========================================================================

    async def _persist_conversation(self, conversation: Conversation):
        """Persist conversation to Neo4j."""
        if not self._session_manager or not self._session_manager.is_available:
            return

        try:
            driver = self._session_manager._driver
            if not driver:
                return

            with driver.session() as session:
                # Store conversation
                session.run("""
                    MERGE (c:Conversation {id: $conv_id})
                    SET c.user_id = $user_id,
                        c.user_role = $user_role,
                        c.status = $status,
                        c.title = $title,
                        c.message_count = $message_count,
                        c.tables_in_context = $tables,
                        c.created_at = $created_at,
                        c.updated_at = $updated_at,
                        c.forked_from = $forked_from
                """,
                    conv_id=conversation.id,
                    user_id=conversation.user_id,
                    user_role=conversation.user_role,
                    status=conversation.status.value,
                    title=conversation.title or conversation._generate_title(),
                    message_count=conversation.message_count,
                    tables=conversation.tables_in_context,
                    created_at=conversation.created_at.isoformat(),
                    updated_at=conversation.updated_at.isoformat(),
                    forked_from=conversation.forked_from
                )

                # Store latest messages (not full history for performance)
                for msg in conversation.messages[-5:]:
                    session.run("""
                        MERGE (m:ChatMessage {id: $msg_id})
                        SET m.role = $role,
                            m.type = $type,
                            m.content = $content,
                            m.timestamp = $timestamp
                        WITH m
                        MATCH (c:Conversation {id: $conv_id})
                        MERGE (m)-[:IN_CONVERSATION]->(c)
                    """,
                        msg_id=msg.id,
                        role=msg.role.value,
                        type=msg.type.value,
                        content=msg.content[:1000],  # Truncate for storage
                        timestamp=msg.timestamp.isoformat(),
                        conv_id=conversation.id
                    )

        except Exception as e:
            print(f"Warning: Failed to persist conversation: {e}")

    async def _load_conversation(self, conversation_id: str) -> Optional[Conversation]:
        """Load conversation from Neo4j."""
        if not self._session_manager or not self._session_manager.is_available:
            return None

        try:
            driver = self._session_manager._driver
            if not driver:
                return None

            with driver.session() as session:
                result = session.run("""
                    MATCH (c:Conversation {id: $conv_id})
                    RETURN c
                """, conv_id=conversation_id)

                record = result.single()
                if not record:
                    return None

                node = record["c"]

                # Load messages
                msg_result = session.run("""
                    MATCH (m:ChatMessage)-[:IN_CONVERSATION]->(c:Conversation {id: $conv_id})
                    RETURN m
                    ORDER BY m.timestamp
                """, conv_id=conversation_id)

                messages = []
                for msg_record in msg_result:
                    msg_node = msg_record["m"]
                    messages.append(Message(
                        id=msg_node["id"],
                        role=MessageRole(msg_node["role"]),
                        type=MessageType(msg_node["type"]),
                        content=msg_node["content"],
                        timestamp=datetime.fromisoformat(msg_node["timestamp"])
                    ))

                return Conversation(
                    id=node["id"],
                    user_id=node.get("user_id"),
                    user_role=node.get("user_role"),
                    status=ConversationStatus(node.get("status", "active")),
                    title=node.get("title"),
                    messages=messages,
                    tables_in_context=node.get("tables_in_context", []),
                    message_count=node.get("message_count", len(messages)),
                    forked_from=node.get("forked_from"),
                    created_at=datetime.fromisoformat(node.get("created_at", datetime.utcnow().isoformat())),
                    updated_at=datetime.fromisoformat(node.get("updated_at", datetime.utcnow().isoformat()))
                )

        except Exception as e:
            print(f"Warning: Failed to load conversation: {e}")
            return None


# =============================================================================
# Singleton
# =============================================================================

_chat_service: Optional[ChatService] = None


def get_chat_service() -> ChatService:
    """Get or create chat service singleton."""
    global _chat_service
    if _chat_service is None:
        _chat_service = ChatService()
    return _chat_service


async def initialize_chat_service() -> bool:
    """Initialize the chat service."""
    service = get_chat_service()
    return await service.initialize()
