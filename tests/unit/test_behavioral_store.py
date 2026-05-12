"""
Unit Tests for BehavioralStore (Phase 16.6.2)

Tests Neo4j persistence for user preferences and learned synonyms.
Tests democratic synonym learning with confidence tiers.
"""

import pytest
from typing import Dict
from unittest.mock import AsyncMock, MagicMock

from knowledge_extraction.core.models import UserPreference, LearnedSynonym
from nl2sql_service.memory.behavioral_store import BehavioralStore


# =============================================================================
# Fixtures
# =============================================================================

@pytest.fixture
def mock_neo4j():
    """Mock Neo4j adapter."""
    neo4j = MagicMock()
    neo4j.execute_write = AsyncMock()
    neo4j.execute_read = AsyncMock()
    neo4j.query = MagicMock()
    return neo4j


@pytest.fixture
def behavioral_store(mock_neo4j):
    """Create BehavioralStore with mocked Neo4j."""
    return BehavioralStore(mock_neo4j)


# =============================================================================
# UserPreference Tests
# =============================================================================

@pytest.mark.asyncio
async def test_store_preference_new(behavioral_store, mock_neo4j):
    """Test storing a new user preference."""
    # Setup mock response
    mock_neo4j.execute_write.return_value = [
        {
            "p": {
                "id": "pref:user123:revenue",
                "entity_type": "user_preference",
                "user_id": "user123",
                "term": "revenue",
                "resolved_to": "fct_revenue.gross_amount",
                "usage_count": 1,
                "user_role": "FINANCE",
                "is_valid": True,
                "created_at": "2026-01-14T10:00:00",
                "last_used": "2026-01-14T10:00:00",
            }
        }
    ]

    # Store preference
    result = await behavioral_store.store_preference(
        user_id="user123",
        term="revenue",
        resolved_to="fct_revenue.gross_amount",
        user_role="FINANCE",
    )

    # Verify result
    assert result.user_id == "user123"
    assert result.term == "revenue"
    assert result.resolved_to == "fct_revenue.gross_amount"
    assert result.usage_count == 1
    assert result.is_valid is True
    assert result.user_role == "FINANCE"

    # Verify Neo4j was called with correct query
    mock_neo4j.execute_write.assert_called_once()
    call_args = mock_neo4j.execute_write.call_args
    query = call_args[0][0]
    assert "MERGE" in query
    assert "UserPreference" in query


@pytest.mark.asyncio
async def test_store_preference_update_existing(behavioral_store, mock_neo4j):
    """Test updating an existing preference (increments usage_count)."""
    # Setup mock response (simulating ON MATCH)
    mock_neo4j.execute_write.return_value = [
        {
            "p": {
                "id": "pref:user123:revenue",
                "entity_type": "user_preference",
                "user_id": "user123",
                "term": "revenue",
                "resolved_to": "fct_revenue.gross_amount",
                "usage_count": 5,  # Incremented from 4
                "user_role": "FINANCE",
                "is_valid": True,
                "created_at": "2026-01-10T10:00:00",
                "last_used": "2026-01-14T10:00:00",
            }
        }
    ]

    # Store preference again
    result = await behavioral_store.store_preference(
        user_id="user123",
        term="revenue",
        resolved_to="fct_revenue.gross_amount",
        user_role="FINANCE",
    )

    # Verify usage_count incremented
    assert result.usage_count == 5
    assert "14" in result.last_used.isoformat()  # Updated


@pytest.mark.asyncio
async def test_get_user_preferences(behavioral_store, mock_neo4j):
    """Test loading all preferences for a user."""
    # Setup mock response - get_user_preferences uses neo4j.query() (sync)
    mock_neo4j.query.return_value = [
        {
            "p": {
                "id": "pref:user123:revenue",
                "entity_type": "user_preference",
                "user_id": "user123",
                "term": "revenue",
                "resolved_to": "fct_revenue.gross_amount",
                "usage_count": 5,
                "user_role": "FINANCE",
                "is_valid": True,
                "created_at": "2026-01-10T10:00:00",
                "last_used": "2026-01-14T10:00:00",
            }
        },
        {
            "p": {
                "id": "pref:user123:customer",
                "entity_type": "user_preference",
                "user_id": "user123",
                "term": "customer",
                "resolved_to": "dim_customers.customer_id",
                "usage_count": 2,
                "user_role": "FINANCE",
                "is_valid": True,
                "created_at": "2026-01-12T10:00:00",
                "last_used": "2026-01-13T10:00:00",
            }
        },
    ]

    # Get preferences
    result = await behavioral_store.get_user_preferences("user123")

    # Verify result
    assert len(result) == 2
    assert "revenue" in result
    assert "customer" in result
    assert result["revenue"].usage_count == 5
    assert result["customer"].usage_count == 2

    # Verify Neo4j was called
    mock_neo4j.query.assert_called_once()
    call_args = mock_neo4j.query.call_args
    query = call_args[0][0]
    assert "MATCH" in query
    assert "is_valid: true" in query


@pytest.mark.asyncio
async def test_get_user_preferences_empty(behavioral_store, mock_neo4j):
    """Test loading preferences when user has none."""
    # Setup mock response (empty) - get_user_preferences uses neo4j.query() (sync)
    mock_neo4j.query.return_value = []

    # Get preferences
    result = await behavioral_store.get_user_preferences("new_user")

    # Verify empty result
    assert len(result) == 0


@pytest.mark.asyncio
async def test_invalidate_preference(behavioral_store, mock_neo4j):
    """Test invalidating a user preference."""
    # Setup mock response
    mock_neo4j.execute_write.return_value = [
        {
            "p": {
                "id": "pref:user123:revenue",
                "is_valid": False,
                "invalidated_at": "2026-01-14T10:00:00",
            }
        }
    ]

    # Invalidate preference
    result = await behavioral_store.invalidate_preference(
        user_id="user123",
        term="revenue"
    )

    # Verify success
    assert result is True

    # Verify Neo4j was called
    mock_neo4j.execute_write.assert_called_once()
    call_args = mock_neo4j.execute_write.call_args
    query = call_args[0][0]
    assert "is_valid = false" in query


@pytest.mark.asyncio
async def test_invalidate_preference_not_found(behavioral_store, mock_neo4j):
    """Test invalidating a preference that doesn't exist."""
    # Setup mock response (empty)
    mock_neo4j.execute_write.return_value = []

    # Invalidate preference
    result = await behavioral_store.invalidate_preference(
        user_id="user123",
        term="nonexistent"
    )

    # Verify failure
    assert result is False


# =============================================================================
# LearnedSynonym Tests
# =============================================================================

@pytest.mark.asyncio
async def test_learn_synonym_new(behavioral_store, mock_neo4j):
    """Test learning a new synonym."""
    # Setup mock response
    mock_neo4j.execute_write.return_value = [
        {
            "s": {
                "id": "synonym:sales:revenue",
                "entity_type": "learned_synonym",
                "from_term": "sales",
                "to_term": "revenue",
                "confidence": 0.70,  # Initial confidence (1 user)
                "user_count": 1,
                "is_approved": True,
                "created_at": "2026-01-14T10:00:00",
                "last_confirmed": "2026-01-14T10:00:00",
            }
        }
    ]

    # Learn synonym
    result = await behavioral_store.learn_synonym(
        from_term="sales",
        to_term="revenue",
        user_id="user123",
    )

    # Verify result
    assert result.from_term == "sales"
    assert result.to_term == "revenue"
    assert result.confidence == 0.70  # 1 user
    assert result.user_count == 1
    assert result.is_approved is True

    # Verify Neo4j was called
    mock_neo4j.execute_write.assert_called_once()
    call_args = mock_neo4j.execute_write.call_args
    query = call_args[0][0]
    assert "MERGE" in query
    assert "LearnedSynonym" in query


@pytest.mark.asyncio
async def test_learn_synonym_democratic_confidence_2_users(behavioral_store, mock_neo4j):
    """Test synonym confidence increases with 2 users."""
    # Setup mock response (2 users)
    mock_neo4j.execute_write.return_value = [
        {
            "s": {
                "id": "synonym:sales:revenue",
                "entity_type": "learned_synonym",
                "from_term": "sales",
                "to_term": "revenue",
                "confidence": 0.75,  # 2 users
                "user_count": 2,
                "is_approved": True,
                "created_at": "2026-01-10T10:00:00",
                "last_confirmed": "2026-01-14T10:00:00",
            }
        }
    ]

    # Learn synonym (second user)
    result = await behavioral_store.learn_synonym(
        from_term="sales",
        to_term="revenue",
        user_id="user456",
    )

    # Verify confidence increased
    assert result.confidence == 0.75
    assert result.user_count == 2


@pytest.mark.asyncio
async def test_learn_synonym_democratic_confidence_3_users(behavioral_store, mock_neo4j):
    """Test synonym confidence increases with 3 users."""
    # Setup mock response (3 users)
    mock_neo4j.execute_write.return_value = [
        {
            "s": {
                "id": "synonym:sales:revenue",
                "entity_type": "learned_synonym",
                "from_term": "sales",
                "to_term": "revenue",
                "confidence": 0.85,  # 3 users (strong)
                "user_count": 3,
                "is_approved": True,
                "created_at": "2026-01-10T10:00:00",
                "last_confirmed": "2026-01-14T10:00:00",
            }
        }
    ]

    # Learn synonym (third user)
    result = await behavioral_store.learn_synonym(
        from_term="sales",
        to_term="revenue",
        user_id="user789",
    )

    # Verify confidence increased to strong
    assert result.confidence == 0.85
    assert result.user_count == 3


@pytest.mark.asyncio
async def test_learn_synonym_democratic_confidence_5plus_users(behavioral_store, mock_neo4j):
    """Test synonym confidence reaches max with 5+ users."""
    # Setup mock response (5+ users)
    mock_neo4j.execute_write.return_value = [
        {
            "s": {
                "id": "synonym:sales:revenue",
                "entity_type": "learned_synonym",
                "from_term": "sales",
                "to_term": "revenue",
                "confidence": 0.95,  # 5+ users (very strong)
                "user_count": 5,
                "is_approved": True,
                "created_at": "2026-01-10T10:00:00",
                "last_confirmed": "2026-01-14T10:00:00",
            }
        }
    ]

    # Learn synonym (5th user)
    result = await behavioral_store.learn_synonym(
        from_term="sales",
        to_term="revenue",
        user_id="user999",
    )

    # Verify confidence at max
    assert result.confidence == 0.95
    assert result.user_count == 5


@pytest.mark.asyncio
async def test_get_learned_synonyms(behavioral_store, mock_neo4j):
    """Test loading all learned synonyms."""
    # Setup mock response - get_learned_synonyms uses neo4j.query() (sync)
    mock_neo4j.query.return_value = [
        {
            "s": {
                "id": "synonym:sales:revenue",
                "entity_type": "learned_synonym",
                "from_term": "sales",
                "to_term": "revenue",
                "confidence": 0.85,
                "user_count": 3,
                "is_approved": True,
                "created_at": "2026-01-10T10:00:00",
                "last_confirmed": "2026-01-14T10:00:00",
            }
        },
        {
            "s": {
                "id": "synonym:clients:customer",
                "entity_type": "learned_synonym",
                "from_term": "clients",
                "to_term": "customer",
                "confidence": 0.70,
                "user_count": 1,
                "is_approved": True,
                "created_at": "2026-01-12T10:00:00",
                "last_confirmed": "2026-01-12T10:00:00",
            }
        },
    ]

    # Get synonyms
    result = await behavioral_store.get_learned_synonyms()

    # Verify result
    assert len(result) == 2
    assert "sales" in result
    assert "clients" in result
    assert result["sales"].confidence == 0.85
    assert result["clients"].confidence == 0.70

    # Verify Neo4j was called
    mock_neo4j.query.assert_called_once()
    call_args = mock_neo4j.query.call_args
    query = call_args[0][0]
    assert "MATCH" in query
    assert "is_approved: true" in query


@pytest.mark.asyncio
async def test_get_synonym_specific(behavioral_store, mock_neo4j):
    """Test getting a specific learned synonym."""
    # Setup mock response - get_synonym calls get_learned_synonyms which uses neo4j.query() (sync)
    mock_neo4j.query.return_value = [
        {
            "s": {
                "id": "synonym:sales:revenue",
                "entity_type": "learned_synonym",
                "from_term": "sales",
                "to_term": "revenue",
                "confidence": 0.85,
                "user_count": 3,
                "is_approved": True,
                "created_at": "2026-01-10T10:00:00",
                "last_confirmed": "2026-01-14T10:00:00",
            }
        }
    ]

    # Get specific synonym
    result = await behavioral_store.get_synonym("sales")

    # Verify result
    assert result is not None
    assert result.from_term == "sales"
    assert result.to_term == "revenue"
    assert result.confidence == 0.85


@pytest.mark.asyncio
async def test_get_synonym_not_found(behavioral_store, mock_neo4j):
    """Test getting a synonym that doesn't exist."""
    # Setup mock response (empty) - get_synonym calls get_learned_synonyms which uses neo4j.query() (sync)
    mock_neo4j.query.return_value = []

    # Get synonym
    result = await behavioral_store.get_synonym("nonexistent")

    # Verify None returned
    assert result is None


# =============================================================================
# Integration Scenarios
# =============================================================================

@pytest.mark.asyncio
async def test_full_preference_lifecycle(behavioral_store, mock_neo4j):
    """Test full lifecycle: store → load → use again → invalidate."""
    # 1. Store new preference
    mock_neo4j.execute_write.return_value = [
        {
            "p": {
                "id": "pref:user123:revenue",
                "entity_type": "user_preference",
                "user_id": "user123",
                "term": "revenue",
                "resolved_to": "fct_revenue.gross_amount",
                "usage_count": 1,
                "user_role": "FINANCE",
                "is_valid": True,
                "created_at": "2026-01-14T10:00:00",
                "last_used": "2026-01-14T10:00:00",
            }
        }
    ]
    pref1 = await behavioral_store.store_preference("user123", "revenue", "fct_revenue.gross_amount", "FINANCE")
    assert pref1.usage_count == 1

    # 2. Load preferences - get_user_preferences uses neo4j.query() (sync)
    mock_neo4j.query.return_value = [{"p": pref1.to_dict()}]
    prefs = await behavioral_store.get_user_preferences("user123")
    assert "revenue" in prefs

    # 3. Use again (increments usage)
    mock_neo4j.execute_write.return_value = [
        {
            "p": {
                **pref1.to_dict(),
                "usage_count": 2,
                "last_used": "2026-01-15T10:00:00",
            }
        }
    ]
    pref2 = await behavioral_store.store_preference("user123", "revenue", "fct_revenue.gross_amount", "FINANCE")
    assert pref2.usage_count == 2

    # 4. Invalidate
    mock_neo4j.execute_write.return_value = [{"p": {"is_valid": False}}]
    result = await behavioral_store.invalidate_preference("user123", "revenue")
    assert result is True


@pytest.mark.asyncio
async def test_democratic_synonym_growth(behavioral_store, mock_neo4j):
    """Test democratic learning: confidence grows with each user."""
    stages = [
        (1, 0.70, "user1"),
        (2, 0.75, "user2"),
        (3, 0.85, "user3"),
        (4, 0.90, "user4"),
        (5, 0.95, "user5"),
    ]

    for user_count, expected_confidence, user_id in stages:
        mock_neo4j.execute_write.return_value = [
            {
                "s": {
                    "id": "synonym:sales:revenue",
                    "entity_type": "learned_synonym",
                    "from_term": "sales",
                    "to_term": "revenue",
                    "confidence": expected_confidence,
                    "user_count": user_count,
                    "is_approved": True,
                    "created_at": "2026-01-10T10:00:00",
                    "last_confirmed": "2026-01-14T10:00:00",
                }
            }
        ]

        result = await behavioral_store.learn_synonym("sales", "revenue", user_id)
        assert result.user_count == user_count
        assert result.confidence == expected_confidence
