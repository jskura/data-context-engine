"""
Unit tests for Phase 23: Adaptive Signal Capture & Reasoning-Driven Personalization.

Covers:
- 23.1: Reasoning Event API models, service, router
- 23.2: Reasoning Event Processor (user choice, agent consensus, outcome)
- 23.3: Session Analyzer (FOLLOWED_BY, TOPICALLY_RELATED, query patterns)
- 23.4: Adaptive Personalization (cold-start guard, adaptive weights)
- 23.5: NL2SQL Agent Instrumentation (reasoning emitter, GraphAPIClient)
"""

import json
import math
import uuid
import pytest
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch

from pydantic import ValidationError


# =============================================================================
# 23.1: Reasoning Event API Models
# =============================================================================


class TestReasoningEventRequest:
    """Tests for ReasoningEventRequest Pydantic model."""

    def test_valid_event_all_fields(self):
        from knowledge_extraction.api.models.reasoning import ReasoningEventRequest

        event = ReasoningEventRequest(
            event_id="evt-123",
            event_type="disambiguation",
            agent_id="nl2sql_v1",
            timestamp="2026-02-08T10:00:00",
            session_id="sess-1",
            user_id="alice",
            user_role="sales",
            chosen_entity_ids=["t1", "t2"],
            rejected_entity_ids=["t3"],
            relationship_ids_used=["r1"],
            rationale="Selected tables matching revenue concepts",
            confidence=0.85,
            context_snapshot={"query": "top revenue"},
            user_accepted=True,
            user_correction=None,
        )
        assert event.event_type == "disambiguation"
        assert event.confidence == 0.85
        assert len(event.chosen_entity_ids) == 2

    def test_valid_event_minimal(self):
        from knowledge_extraction.api.models.reasoning import ReasoningEventRequest

        event = ReasoningEventRequest(
            event_id="evt-456",
            event_type="table_selection",
            agent_id="chat_v1",
        )
        assert event.session_id is None
        assert event.confidence == 0.5
        assert event.chosen_entity_ids == []

    def test_all_9_event_types_valid(self):
        from knowledge_extraction.api.models.reasoning import ReasoningEventRequest

        valid_types = [
            "disambiguation", "table_selection", "join_path",
            "metric_interpretation", "filter_application", "context_assembly",
            "query_generation", "query_correction", "outcome",
        ]
        for et in valid_types:
            event = ReasoningEventRequest(
                event_id=f"evt-{et}",
                event_type=et,
                agent_id="test_agent",
            )
            assert event.event_type == et

    def test_invalid_event_type_rejected(self):
        from knowledge_extraction.api.models.reasoning import ReasoningEventRequest

        with pytest.raises(ValidationError, match="Invalid event_type"):
            ReasoningEventRequest(
                event_id="evt-bad",
                event_type="invalid_type",
                agent_id="test_agent",
            )

    def test_confidence_bounds(self):
        from knowledge_extraction.api.models.reasoning import ReasoningEventRequest

        with pytest.raises(ValidationError):
            ReasoningEventRequest(
                event_id="evt-1",
                event_type="outcome",
                agent_id="a",
                confidence=1.5,
            )
        with pytest.raises(ValidationError):
            ReasoningEventRequest(
                event_id="evt-2",
                event_type="outcome",
                agent_id="a",
                confidence=-0.1,
            )

    def test_extra_fields_forbidden(self):
        from knowledge_extraction.api.models.reasoning import ReasoningEventRequest

        with pytest.raises(ValidationError):
            ReasoningEventRequest(
                event_id="evt-1",
                event_type="outcome",
                agent_id="a",
                extra_field="not allowed",
            )


class TestReasoningBatchRequest:
    """Tests for batch request validation."""

    def test_batch_min_one_event(self):
        from knowledge_extraction.api.models.reasoning import ReasoningEventBatchRequest

        with pytest.raises(ValidationError):
            ReasoningEventBatchRequest(events=[])

    def test_batch_max_100_events(self):
        from knowledge_extraction.api.models.reasoning import (
            ReasoningEventBatchRequest,
            ReasoningEventRequest,
        )

        events = [
            ReasoningEventRequest(
                event_id=f"evt-{i}",
                event_type="table_selection",
                agent_id="a",
            )
            for i in range(101)
        ]
        with pytest.raises(ValidationError):
            ReasoningEventBatchRequest(events=events)

    def test_batch_valid(self):
        from knowledge_extraction.api.models.reasoning import (
            ReasoningEventBatchRequest,
            ReasoningEventRequest,
        )

        events = [
            ReasoningEventRequest(
                event_id="evt-1",
                event_type="outcome",
                agent_id="nl2sql_v1",
            ),
            ReasoningEventRequest(
                event_id="evt-2",
                event_type="table_selection",
                agent_id="nl2sql_v1",
            ),
        ]
        batch = ReasoningEventBatchRequest(events=events)
        assert len(batch.events) == 2


# =============================================================================
# 23.1: Reasoning Event Service
# =============================================================================


class TestReasoningService:
    """Tests for ReasoningService."""

    @pytest.fixture
    def mock_storage(self):
        return MagicMock()

    @pytest.fixture
    def service(self, mock_storage):
        from knowledge_extraction.api.services.reasoning_service import ReasoningService
        return ReasoningService(mock_storage)

    @pytest.mark.asyncio
    async def test_ingest_batch_single_event(self, service, mock_storage):
        """Single event is stored and returns accepted=1."""
        mock_storage.query.return_value = [{"event_id": "evt-1", "was_created": True}]

        result = await service.ingest_batch([{
            "event_id": "evt-1",
            "event_type": "table_selection",
            "agent_id": "nl2sql_v1",
            "timestamp": "2026-02-08T10:00:00",
            "chosen_entity_ids": [],
            "rejected_entity_ids": [],
        }])

        assert result.accepted == 1
        assert result.duplicates_skipped == 0
        assert "evt-1" in result.event_ids

    @pytest.mark.asyncio
    async def test_ingest_batch_duplicate_skipped(self, service, mock_storage):
        """Duplicate event_id returns duplicates_skipped=1."""
        mock_storage.query.return_value = [{"event_id": "evt-1", "was_created": False}]

        result = await service.ingest_batch([{
            "event_id": "evt-1",
            "event_type": "table_selection",
            "agent_id": "nl2sql_v1",
        }])

        assert result.accepted == 0
        assert result.duplicates_skipped == 1

    @pytest.mark.asyncio
    async def test_ingest_batch_creates_about_edges(self, service, mock_storage):
        """Events with entity IDs create :ABOUT edges."""
        # First call: MERGE event; second call: ABOUT edges
        mock_storage.query.side_effect = [
            [{"event_id": "evt-1", "was_created": True}],
            [],  # ABOUT edges
        ]

        result = await service.ingest_batch([{
            "event_id": "evt-1",
            "event_type": "disambiguation",
            "agent_id": "nl2sql_v1",
            "chosen_entity_ids": ["t1"],
            "rejected_entity_ids": ["t2"],
        }])

        assert result.accepted == 1
        # Second call should be the ABOUT edge creation
        about_call = mock_storage.query.call_args_list[1]
        assert "ABOUT" in about_call[0][0]
        assert about_call[0][1]["entity_ids"] == ["t1", "t2"]

    @pytest.mark.asyncio
    async def test_ingest_batch_handles_error(self, service, mock_storage):
        """Errors during storage are captured in result.errors."""
        mock_storage.query.side_effect = Exception("Connection failed")

        result = await service.ingest_batch([{
            "event_id": "evt-1",
            "event_type": "outcome",
            "agent_id": "a",
        }])

        assert result.accepted == 0
        assert len(result.errors) == 1

    @pytest.mark.asyncio
    async def test_get_stats(self, service, mock_storage):
        """get_stats returns aggregated statistics."""
        mock_storage.query.side_effect = [
            [{"total_events": 42, "unique_sessions": 5, "unique_users": 3}],
            [{"event_type": "table_selection", "agent_id": "nl2sql_v1", "cnt": 30}],
            [{"unprocessed_count": 10}],
        ]

        stats = await service.get_stats(days=7)

        assert stats["total_events"] == 42
        assert stats["unique_sessions"] == 5
        assert stats["unique_users"] == 3
        assert stats["unprocessed_count"] == 10
        assert stats["period_days"] == 7

    @pytest.mark.asyncio
    async def test_query_events(self, service, mock_storage):
        """query_events returns filtered events."""
        mock_storage.query.side_effect = [
            [{"total": 1}],
            [{
                "event_id": "evt-1",
                "event_type": "outcome",
                "agent_id": "nl2sql_v1",
                "timestamp": "2026-02-08T10:00:00",
                "session_id": "s1",
                "user_id": "alice",
                "user_role": "sales",
                "chosen_entity_ids": ["t1"],
                "rejected_entity_ids": [],
                "rationale": "test",
                "confidence": 0.9,
                "user_accepted": True,
                "processed": False,
            }],
        ]

        result = await service.query_events(agent_id="nl2sql_v1", limit=10)

        assert result["total"] == 1
        assert len(result["events"]) == 1
        assert result["events"][0]["event_id"] == "evt-1"

    @pytest.mark.asyncio
    async def test_ensure_indexes(self, service, mock_storage):
        """ensure_indexes creates 6 indexes."""
        mock_storage.query.return_value = []

        await service.ensure_indexes()

        assert mock_storage.query.call_count == 6
        # First should be uniqueness constraint
        first_call = mock_storage.query.call_args_list[0][0][0]
        assert "CONSTRAINT" in first_call
        assert "event_id" in first_call


# =============================================================================
# 23.1: Reasoning Event Router (FastAPI endpoint tests)
# =============================================================================


class TestReasoningRouter:
    """Tests for the reasoning API router endpoints."""

    @pytest.fixture
    def mock_service(self):
        from knowledge_extraction.api.services.reasoning_service import ReasoningService
        service = MagicMock(spec=ReasoningService)
        return service

    @pytest.fixture
    def test_app(self, mock_service):
        from fastapi import FastAPI
        from knowledge_extraction.api.routers.reasoning import router
        from knowledge_extraction.api.dependencies import get_reasoning_service

        app = FastAPI()
        app.include_router(router)
        app.dependency_overrides[get_reasoning_service] = lambda: mock_service
        return app

    def test_ingest_events_201(self, test_app, mock_service):
        from fastapi.testclient import TestClient
        from knowledge_extraction.learning.models import ReasoningEventBatchResult

        mock_service.ingest_batch = AsyncMock(
            return_value=ReasoningEventBatchResult(
                accepted=1,
                duplicates_skipped=0,
                event_ids=["evt-1"],
            )
        )

        client = TestClient(test_app)
        response = client.post("/reasoning/events", json={
            "events": [{
                "event_id": "evt-1",
                "event_type": "table_selection",
                "agent_id": "nl2sql_v1",
            }]
        })

        assert response.status_code == 201
        data = response.json()
        assert data["accepted"] == 1
        assert data["event_ids"] == ["evt-1"]
        assert data["status"] == "accepted"

    def test_ingest_events_invalid_type_422(self, test_app, mock_service):
        from fastapi.testclient import TestClient

        client = TestClient(test_app)
        response = client.post("/reasoning/events", json={
            "events": [{
                "event_id": "evt-1",
                "event_type": "bad_type",
                "agent_id": "nl2sql_v1",
            }]
        })

        assert response.status_code == 422

    def test_get_stats(self, test_app, mock_service):
        from fastapi.testclient import TestClient

        mock_service.get_stats = AsyncMock(return_value={
            "total_events": 100,
            "by_type": {"table_selection": 50},
            "by_agent": {"nl2sql_v1": 100},
            "unique_sessions": 10,
            "unique_users": 3,
            "unprocessed_count": 5,
            "processing_stats": {},
            "period_days": 30,
        })

        client = TestClient(test_app)
        response = client.get("/reasoning/stats")

        assert response.status_code == 200
        data = response.json()
        assert data["total_events"] == 100

    def test_query_events(self, test_app, mock_service):
        from fastapi.testclient import TestClient

        mock_service.query_events = AsyncMock(return_value={
            "events": [{
                "event_id": "evt-1",
                "event_type": "outcome",
                "agent_id": "nl2sql_v1",
                "timestamp": "2026-02-08T10:00:00",
                "confidence": 0.9,
            }],
            "total": 1,
            "offset": 0,
            "limit": 50,
            "has_more": False,
        })

        client = TestClient(test_app)
        response = client.get("/reasoning/events?agent_id=nl2sql_v1")

        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 1
        assert len(data["events"]) == 1


# =============================================================================
# 23.2: Reasoning Event Processor
# =============================================================================


class TestReasoningEventProcessor:
    """Tests for ReasoningEventProcessor."""

    @pytest.fixture
    def mock_storage(self):
        return MagicMock()

    @pytest.fixture
    def processor(self, mock_storage):
        from knowledge_extraction.learning.reasoning_processor import (
            ReasoningEventProcessor,
        )
        return ReasoningEventProcessor(mock_storage)

    @pytest.mark.asyncio
    async def test_process_batch_empty(self, processor, mock_storage):
        """Empty batch returns zero stats."""
        mock_storage.query.return_value = []

        stats = await processor.process_batch()

        assert stats["processed"] == 0

    @pytest.mark.asyncio
    async def test_dispatch_query_correction(self, processor, mock_storage):
        """query_correction events are dispatched to UserChoiceProcessor."""
        # First call: fetch unprocessed events
        mock_storage.query.side_effect = [
            [{
                "event_id": "evt-1",
                "event_type": "query_correction",
                "agent_id": "nl2sql_v1",
                "timestamp": "2026-02-08T10:00:00",
                "session_id": None,
                "user_id": None,
                "user_role": None,
                "chosen_entity_ids": ["t1"],
                "rejected_entity_ids": ["t2"],
                "relationship_ids_used": [],
                "rationale": "test",
                "confidence": 1.0,
                "context_snapshot": None,
                "user_accepted": None,
                "user_correction": "SELECT * FROM correct_table",
            }],
            # PREFERRED_OVER edge creation
            [],
            # mark processed
            [{"updated": 1}],
        ]

        stats = await processor.process_batch(batch_size=1)

        assert stats["processed"] == 1
        assert stats["user_choices_processed"] == 1

    @pytest.mark.asyncio
    async def test_dispatch_query_generation_no_op(self, processor, mock_storage):
        """query_generation events are informational, no graph update."""
        mock_storage.query.side_effect = [
            [{
                "event_id": "evt-1",
                "event_type": "query_generation",
                "agent_id": "nl2sql_v1",
                "timestamp": "2026-02-08T10:00:00",
                "session_id": None,
                "user_id": None,
                "user_role": None,
                "chosen_entity_ids": [],
                "rejected_entity_ids": [],
                "relationship_ids_used": [],
                "rationale": None,
                "confidence": 0.7,
                "context_snapshot": None,
                "user_accepted": None,
                "user_correction": None,
            }],
            # mark processed
            [{"updated": 1}],
        ]

        stats = await processor.process_batch(batch_size=1)

        assert stats["processed"] == 1
        assert stats["agent_events_processed"] == 1


class TestUserChoiceProcessor:
    """Tests for UserChoiceProcessor."""

    @pytest.fixture
    def mock_storage(self):
        return MagicMock()

    @pytest.fixture
    def processor(self, mock_storage):
        from knowledge_extraction.learning.reasoning_processor import UserChoiceProcessor
        from knowledge_extraction.learning.confidence_adjuster import ConfidenceAdjuster
        adjuster = ConfidenceAdjuster(mock_storage)
        return UserChoiceProcessor(mock_storage, adjuster)

    @pytest.mark.asyncio
    async def test_process_correction_creates_preferred_over(self, processor, mock_storage):
        """Correction creates PREFERRED_OVER edges for chosen->rejected pairs."""
        mock_storage.query.return_value = []

        event = {
            "event_id": "evt-1",
            "event_type": "query_correction",
            "chosen_entity_ids": ["t1", "t2"],
            "rejected_entity_ids": ["t3"],
            "context_snapshot": None,
        }

        stats = await processor.process_correction(event)

        # t1->t3 and t2->t3 = 2 edges
        assert stats["edges_created"] == 2
        assert mock_storage.query.call_count == 2
        # Check PREFERRED_OVER is in the query
        for call in mock_storage.query.call_args_list:
            assert "PREFERRED_OVER" in call[0][0]

    @pytest.mark.asyncio
    async def test_process_disambiguation_learns_synonym(self, processor, mock_storage):
        """Disambiguation with term in context creates LearnedSynonym."""
        mock_storage.query.return_value = []

        event = {
            "event_id": "evt-1",
            "event_type": "disambiguation",
            "chosen_entity_ids": ["t1"],
            "rejected_entity_ids": ["t2"],
            "context_snapshot": json.dumps({"term": "revenue"}),
        }

        stats = await processor.process_disambiguation(event)

        assert stats["edges_created"] == 1
        # PREFERRED_OVER + LearnedSynonym = 2 queries
        assert mock_storage.query.call_count == 2
        synonym_call = mock_storage.query.call_args_list[1]
        assert "LearnedSynonym" in synonym_call[0][0]
        assert synonym_call[0][1]["term"] == "revenue"


class TestAgentReasoningProcessor:
    """Tests for AgentReasoningProcessor."""

    @pytest.fixture
    def mock_storage(self):
        return MagicMock()

    @pytest.fixture
    def processor(self, mock_storage):
        from knowledge_extraction.learning.reasoning_processor import AgentReasoningProcessor
        from knowledge_extraction.learning.confidence_adjuster import ConfidenceAdjuster
        adjuster = ConfidenceAdjuster(mock_storage)
        return AgentReasoningProcessor(mock_storage, adjuster, consensus_threshold=5)

    @pytest.mark.asyncio
    async def test_no_edge_below_threshold(self, processor, mock_storage):
        """No PREFERRED_OVER edge created when consensus count < threshold."""
        mock_storage.query.return_value = [{"consensus_count": 3}]

        event = {
            "event_type": "table_selection",
            "chosen_entity_ids": ["t1"],
            "rejected_entity_ids": ["t2"],
        }

        stats = await processor.process_agent_event(event)

        assert stats["edges_created"] == 0

    @pytest.mark.asyncio
    async def test_edge_created_at_threshold(self, processor, mock_storage):
        """PREFERRED_OVER edge created when consensus count >= threshold."""
        mock_storage.query.side_effect = [
            [{"consensus_count": 5}],  # consensus check
            [],  # PREFERRED_OVER creation
        ]

        event = {
            "event_type": "table_selection",
            "chosen_entity_ids": ["t1"],
            "rejected_entity_ids": ["t2"],
        }

        stats = await processor.process_agent_event(event)

        assert stats["edges_created"] == 1

    @pytest.mark.asyncio
    async def test_used_with_for_co_occurrence(self, processor, mock_storage):
        """USED_WITH edge created for entities frequently chosen together."""
        mock_storage.query.side_effect = [
            [{"consensus_count": 0}],  # t1 vs t3 consensus (no match)
            [{"consensus_count": 0}],  # t2 vs t3 consensus (no match)
            [{"co_count": 5}],  # t1+t2 co-occurrence (meets threshold)
            [],  # USED_WITH creation
        ]

        event = {
            "event_type": "table_selection",
            "chosen_entity_ids": ["t1", "t2"],
            "rejected_entity_ids": ["t3"],
        }

        stats = await processor.process_agent_event(event)

        assert stats["edges_created"] == 1
        # Last query should be USED_WITH
        used_with_call = mock_storage.query.call_args_list[-1]
        assert "USED_WITH" in used_with_call[0][0]


class TestOutcomeProcessor:
    """Tests for OutcomeProcessor."""

    @pytest.fixture
    def mock_storage(self):
        return MagicMock()

    @pytest.fixture
    def processor(self, mock_storage):
        from knowledge_extraction.learning.reasoning_processor import OutcomeProcessor
        from knowledge_extraction.learning.confidence_adjuster import ConfidenceAdjuster
        adjuster = ConfidenceAdjuster(mock_storage)
        return OutcomeProcessor(mock_storage, adjuster)

    @pytest.mark.asyncio
    async def test_no_op_without_session(self, processor):
        """Outcome without session_id is a no-op."""
        event = {
            "user_accepted": True,
            "session_id": None,
        }

        stats = await processor.process_outcome(event)

        assert stats["confidence_adjustments"] == 0

    @pytest.mark.asyncio
    async def test_no_op_without_acceptance(self, processor):
        """Outcome without user_accepted is a no-op."""
        event = {
            "user_accepted": None,
            "session_id": "s1",
        }

        stats = await processor.process_outcome(event)

        assert stats["confidence_adjustments"] == 0


# =============================================================================
# 23.2: Signal Weights
# =============================================================================


class TestSignalWeights:
    """Tests for the signal weight hierarchy."""

    def test_weight_hierarchy(self):
        from knowledge_extraction.learning.reasoning_processor import SIGNAL_WEIGHTS

        assert SIGNAL_WEIGHTS["query_correction"] == 1.0
        assert SIGNAL_WEIGHTS["disambiguation"] == 0.8
        assert SIGNAL_WEIGHTS["outcome_positive"] == 0.5
        assert SIGNAL_WEIGHTS["outcome_negative"] == 0.5
        assert SIGNAL_WEIGHTS["agent_consensus"] == 0.3

    def test_user_signals_dominate(self):
        from knowledge_extraction.learning.reasoning_processor import SIGNAL_WEIGHTS

        assert SIGNAL_WEIGHTS["query_correction"] > SIGNAL_WEIGHTS["agent_consensus"]
        assert SIGNAL_WEIGHTS["disambiguation"] > SIGNAL_WEIGHTS["agent_consensus"]


# =============================================================================
# 23.3: Session Analyzer
# =============================================================================


class TestSessionAnalyzer:
    """Tests for SessionAnalyzer."""

    @pytest.fixture
    def mock_storage(self):
        return MagicMock()

    @pytest.fixture
    def analyzer(self, mock_storage):
        from knowledge_extraction.learning.session_analyzer import SessionAnalyzer
        return SessionAnalyzer(
            mock_storage, min_occurrences=5, min_users=2, session_window_minutes=30
        )

    @pytest.mark.asyncio
    async def test_detect_followed_by_empty(self, analyzer, mock_storage):
        """No FOLLOWED_BY edges created when no results."""
        mock_storage.query.return_value = []

        count = await analyzer.detect_followed_by_from_reasoning()

        assert count == 0

    @pytest.mark.asyncio
    async def test_detect_followed_by_below_threshold(self, analyzer, mock_storage):
        """Pairs below min_occurrences or min_users don't produce edges."""
        mock_storage.query.return_value = [
            {"from_id": "t1", "to_id": "t2", "user_id": "alice", "pair_count": 3},
        ]

        count = await analyzer.detect_followed_by_from_reasoning()

        assert count == 0

    @pytest.mark.asyncio
    async def test_detect_followed_by_meets_threshold(self, analyzer, mock_storage):
        """Pairs meeting thresholds create FOLLOWED_BY edges."""
        mock_storage.query.side_effect = [
            [
                {"from_id": "t1", "to_id": "t2", "user_id": "alice", "pair_count": 3},
                {"from_id": "t1", "to_id": "t2", "user_id": "bob", "pair_count": 3},
            ],
            [],  # edge creation
        ]

        count = await analyzer.detect_followed_by_from_reasoning()

        assert count == 1
        edge_call = mock_storage.query.call_args_list[1]
        assert "FOLLOWED_BY" in edge_call[0][0]

    @pytest.mark.asyncio
    async def test_detect_topically_related_empty(self, analyzer, mock_storage):
        """No TOPICALLY_RELATED edges when no results."""
        mock_storage.query.return_value = []

        count = await analyzer.detect_topically_related()

        assert count == 0

    @pytest.mark.asyncio
    async def test_detect_topically_related(self, analyzer, mock_storage):
        """Session co-occurrence creates TOPICALLY_RELATED edges."""
        mock_storage.query.side_effect = [
            [{"id_a": "t1", "id_b": "t2", "session_count": 6, "user_count": 3}],
            [],  # edge creation
        ]

        count = await analyzer.detect_topically_related()

        assert count == 1
        edge_call = mock_storage.query.call_args_list[1]
        assert "TOPICALLY_RELATED" in edge_call[0][0]

    @pytest.mark.asyncio
    async def test_extract_query_patterns_empty(self, analyzer, mock_storage):
        """No patterns extracted from empty results."""
        mock_storage.query.return_value = []

        count = await analyzer.extract_query_patterns()

        assert count == 0

    @pytest.mark.asyncio
    async def test_extract_query_patterns(self, analyzer, mock_storage):
        """Keyword-to-entity patterns are extracted and stored."""
        mock_storage.query.side_effect = [
            # 5 identical events (meets threshold)
            [
                {
                    "context_snapshot": json.dumps({"query": "show revenue breakdown"}),
                    "chosen_entity_ids": ["orders"],
                    "user_role": "sales",
                    "event_type": "table_selection",
                }
            ] * 5,
            [],  # store pattern for "revenue"
            [],  # store pattern for "breakdown"
            [],  # store pattern for "show" (4 chars, passes)
        ]

        count = await analyzer.extract_query_patterns()

        assert count >= 1

    @pytest.mark.asyncio
    async def test_analyze_sessions_runs_all(self, analyzer, mock_storage):
        """analyze_sessions runs all three detectors."""
        mock_storage.query.return_value = []

        result = await analyzer.analyze_sessions()

        assert result.followed_by_created == 0
        assert result.topically_related_created == 0
        assert result.query_patterns_extracted == 0


# =============================================================================
# 23.4: Adaptive Personalization
# =============================================================================


class TestAdaptiveWeighting:
    """Tests for adaptive weighting in RoleRelevanceScore."""

    def test_cold_start_guard_below_5(self):
        """Below 5 events, use static 40/30/30 weights."""
        from knowledge_extraction.personalization.models import (
            RoleRelevanceScore,
            RoleType,
        )

        score = RoleRelevanceScore(
            entity_id="t1",
            role=RoleType.SALES,
            name_pattern_score=1.0,
            domain_match_score=1.0,
            user_preference_score=1.0,
            feedback_count=4,  # Below threshold
        )
        total = score.calculate_total()

        # Static weights: 0.4*1 + 0.3*1 + 0.3*1 = 1.0
        assert abs(total - 1.0) < 0.001

    def test_cold_start_guard_at_0(self):
        """Zero feedback uses static weights."""
        from knowledge_extraction.personalization.models import (
            RoleRelevanceScore,
            RoleType,
        )

        score = RoleRelevanceScore(
            entity_id="t1",
            role=RoleType.SALES,
            name_pattern_score=1.0,
            domain_match_score=0.0,
            user_preference_score=0.5,
            feedback_count=0,
        )
        total = score.calculate_total()

        assert abs(total - 0.55) < 0.001  # 0.4*1 + 0.3*0 + 0.3*0.5

    def test_adaptive_kicks_in_at_5(self):
        """At 5 events, adaptive formula applies."""
        from knowledge_extraction.personalization.models import (
            RoleRelevanceScore,
            RoleType,
        )

        score = RoleRelevanceScore(
            entity_id="t1",
            role=RoleType.SALES,
            name_pattern_score=1.0,
            domain_match_score=1.0,
            user_preference_score=1.0,
            feedback_count=5,
        )
        total = score.calculate_total()

        # preference_weight = min(0.7, 0.3 + 0.05 * log2(6)) ≈ 0.4292
        pref_w = min(0.7, 0.3 + 0.05 * math.log2(6))
        remaining = 1.0 - pref_w
        expected = remaining * (4/7) * 1.0 + remaining * (3/7) * 1.0 + pref_w * 1.0
        assert abs(total - expected) < 0.001

    def test_adaptive_preference_weight_increases(self):
        """More feedback -> higher preference weight."""
        from knowledge_extraction.personalization.models import (
            RoleRelevanceScore,
            RoleType,
        )

        # With 10 feedback events
        score10 = RoleRelevanceScore(
            entity_id="t1", role=RoleType.SALES,
            name_pattern_score=0.0,
            domain_match_score=0.0,
            user_preference_score=1.0,
            feedback_count=10,
        )
        # With 100 feedback events
        score100 = RoleRelevanceScore(
            entity_id="t1", role=RoleType.SALES,
            name_pattern_score=0.0,
            domain_match_score=0.0,
            user_preference_score=1.0,
            feedback_count=100,
        )
        total10 = score10.calculate_total()
        total100 = score100.calculate_total()

        assert total100 > total10

    def test_preference_weight_capped_at_70(self):
        """Preference weight never exceeds 0.7."""
        from knowledge_extraction.personalization.models import (
            RoleRelevanceScore,
            RoleType,
        )

        score = RoleRelevanceScore(
            entity_id="t1", role=RoleType.SALES,
            name_pattern_score=0.0,
            domain_match_score=0.0,
            user_preference_score=1.0,
            feedback_count=1_000_000,
        )
        total = score.calculate_total()

        # Max: pref_weight = 0.7, so total = 0.7 * 1.0 = 0.7
        assert abs(total - 0.7) < 0.001


class TestRoleScorerWithFeedback:
    """Tests for RoleScorer integration with feedback_count."""

    @pytest.fixture
    def mock_storage(self):
        return MagicMock()

    def test_score_entities_passes_feedback_count(self, mock_storage):
        """RoleScorer fetches feedback count and passes to score."""
        from knowledge_extraction.personalization.role_scorer import RoleScorer
        from knowledge_extraction.personalization.models import RoleType

        scorer = RoleScorer(mock_storage)

        mock_storage.query.side_effect = [
            # Entity data
            [{"id": "t1", "name": "sales_orders", "dataset_id": "", "domain": "", "schema": "", "description": ""}],
            # User preferences
            [],
            # Feedback count
            [{"feedback_count": 20}],
        ]

        scores = scorer.score_entities(["t1"], RoleType.SALES, user_id="alice")

        assert len(scores) == 1
        assert scores[0].feedback_count == 20


class TestUserProfilePhase23Fields:
    """Tests for Phase 23.4 additions to UserProfile."""

    def test_profile_includes_new_fields(self):
        from knowledge_extraction.personalization.models import UserProfile

        profile = UserProfile(
            user_id="alice@example.com",
            feedback_count=42,
            learned_role="finance",
            concept_affinities={"revenue": 0.9},
        )

        assert profile.feedback_count == 42
        assert profile.learned_role == "finance"
        assert profile.concept_affinities["revenue"] == 0.9

    def test_to_dict_includes_new_fields(self):
        from knowledge_extraction.personalization.models import UserProfile

        profile = UserProfile(
            user_id="alice",
            feedback_count=10,
            learned_role="engineering",
        )
        d = profile.to_dict()

        assert d["feedback_count"] == 10
        assert d["learned_role"] == "engineering"

    def test_from_dict_includes_new_fields(self):
        from knowledge_extraction.personalization.models import UserProfile

        data = {
            "user_id": "alice",
            "feedback_count": 15,
            "learned_role": "sales",
        }
        profile = UserProfile.from_dict(data)

        assert profile.feedback_count == 15
        assert profile.learned_role == "sales"


# =============================================================================
# 23.5: NL2SQL Agent Instrumentation
# =============================================================================


class TestReasoningEmitter:
    """Tests for the NL2SQL reasoning event emitter helper."""

    def test_build_reasoning_event_structure(self):
        from nl2sql_service.api.reasoning_emitter import build_reasoning_event

        event = build_reasoning_event(
            event_type="table_selection",
            chosen_entity_ids=["t1", "t2"],
            rejected_entity_ids=["t3"],
            confidence=0.85,
            rationale="Selected revenue tables",
            session_id="sess-1",
            user_id="alice",
        )

        assert event["event_type"] == "table_selection"
        assert event["agent_id"] == "nl2sql_v1"
        assert event["chosen_entity_ids"] == ["t1", "t2"]
        assert event["rejected_entity_ids"] == ["t3"]
        assert event["confidence"] == 0.85
        assert "event_id" in event
        assert "timestamp" in event

    def test_build_reasoning_event_defaults(self):
        from nl2sql_service.api.reasoning_emitter import build_reasoning_event

        event = build_reasoning_event(event_type="outcome")

        assert event["chosen_entity_ids"] == []
        assert event["rejected_entity_ids"] == []
        assert event["relationship_ids_used"] == []
        assert event["confidence"] == 0.5
        assert event["context_snapshot"] == {}

    @pytest.mark.asyncio
    async def test_emit_events_calls_client(self):
        from nl2sql_service.api.reasoning_emitter import emit_events

        mock_client = AsyncMock()
        events = [{"event_id": "evt-1"}]

        await emit_events(mock_client, events)

        mock_client.emit_reasoning_events.assert_called_once_with(events)

    @pytest.mark.asyncio
    async def test_emit_events_empty_list_noop(self):
        from nl2sql_service.api.reasoning_emitter import emit_events

        mock_client = AsyncMock()

        await emit_events(mock_client, [])

        mock_client.emit_reasoning_events.assert_not_called()

    @pytest.mark.asyncio
    async def test_emit_events_swallows_exception(self):
        from nl2sql_service.api.reasoning_emitter import emit_events

        mock_client = AsyncMock()
        mock_client.emit_reasoning_events.side_effect = Exception("Connection refused")

        # Should not raise
        await emit_events(mock_client, [{"event_id": "evt-1"}])


class TestGraphAPIClientReasoningMethods:
    """Tests for the emit_reasoning_events method on GraphAPIClient."""

    def test_reasoning_enabled_flag(self):
        from nl2sql_service.api.dependencies import GraphAPIClient

        client = GraphAPIClient(base_url="http://localhost:8000")
        assert client._reasoning_enabled is True

    @pytest.mark.asyncio
    async def test_emit_disabled_noop(self):
        from nl2sql_service.api.dependencies import GraphAPIClient

        client = GraphAPIClient(base_url="http://localhost:8000")
        client._reasoning_enabled = False

        # Should return immediately without making HTTP calls
        await client.emit_reasoning_events([{"event_id": "evt-1"}])

    @pytest.mark.asyncio
    async def test_emit_empty_events_noop(self):
        from nl2sql_service.api.dependencies import GraphAPIClient

        client = GraphAPIClient(base_url="http://localhost:8000")

        # Empty list: should return immediately
        await client.emit_reasoning_events([])


# =============================================================================
# 23.3: DiscoveredRelationshipType additions
# =============================================================================


class TestDiscoveredRelationshipType:
    """Tests for new relationship types added in Phase 23."""

    def test_topically_related_exists(self):
        from knowledge_extraction.discovery.models import DiscoveredRelationshipType

        assert hasattr(DiscoveredRelationshipType, "TOPICALLY_RELATED")
        assert DiscoveredRelationshipType.TOPICALLY_RELATED.value == "topically_related"


# =============================================================================
# Learning Models (ReasoningEvent, Config, BatchResult)
# =============================================================================


class TestLearningModels:
    """Tests for learning/models.py Phase 23 additions."""

    def test_reasoning_event_type_enum(self):
        from knowledge_extraction.learning.models import ReasoningEventType

        assert len(ReasoningEventType) == 9
        assert ReasoningEventType.DISAMBIGUATION.value == "disambiguation"
        assert ReasoningEventType.QUERY_CORRECTION.value == "query_correction"
        assert ReasoningEventType.OUTCOME.value == "outcome"

    def test_processing_status_enum(self):
        from knowledge_extraction.learning.models import ProcessingStatus

        assert ProcessingStatus.PENDING.value == "pending"
        assert ProcessingStatus.COMPLETED.value == "completed"

    def test_reasoning_event_batch_result_defaults(self):
        from knowledge_extraction.learning.models import ReasoningEventBatchResult

        result = ReasoningEventBatchResult()
        assert result.accepted == 0
        assert result.duplicates_skipped == 0
        assert result.errors == []
        assert result.event_ids == []

    def test_reasoning_config_defaults(self):
        from knowledge_extraction.learning.models import ReasoningConfig

        config = ReasoningConfig()
        assert config.agent_consensus_threshold == 5
        assert config.session_window_minutes == 30

    def test_reasoning_config_validation(self):
        from knowledge_extraction.learning.models import ReasoningConfig

        with pytest.raises(ValidationError):
            ReasoningConfig(agent_consensus_threshold=1)  # ge=2

    def test_reasoning_event_to_neo4j(self):
        from knowledge_extraction.learning.models import (
            ReasoningEvent,
            ReasoningEventType,
        )

        event = ReasoningEvent(
            event_id="evt-1",
            event_type=ReasoningEventType.TABLE_SELECTION,
            agent_id="nl2sql_v1",
            timestamp=datetime(2026, 2, 8, 10, 0, 0),
            session_id="sess-1",
            user_id="alice",
            chosen_entity_ids=["t1"],
            confidence=0.85,
        )
        props = event.to_neo4j_properties()

        assert props["event_id"] == "evt-1"
        assert props["event_type"] == "table_selection"
        assert props["agent_id"] == "nl2sql_v1"
        assert props["confidence"] == 0.85
