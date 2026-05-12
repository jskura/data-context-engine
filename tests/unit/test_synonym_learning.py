"""
Unit Tests for Democratic Synonym Learning (Phase 16.6.4)

Tests synonym learning from user clarifications, confidence calculations,
and ontology loading with learned synonyms.
"""

import pytest
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock

from knowledge_extraction.core.models import LearnedSynonym
from nl2sql_service.memory.behavioral_store import BehavioralStore
from nl2sql_service.memory.ontology_loader import OntologyLoader


# =============================================================================
# Fixtures
# =============================================================================

@pytest.fixture
def mock_neo4j_adapter():
    """Create a mock Neo4j adapter."""
    adapter = MagicMock()
    adapter.execute_read = AsyncMock()
    adapter.execute_write = AsyncMock()
    adapter.query = MagicMock()
    return adapter


@pytest.fixture
def behavioral_store(mock_neo4j_adapter):
    """Create a BehavioralStore with mock Neo4j adapter."""
    return BehavioralStore(mock_neo4j_adapter)


@pytest.fixture
def ontology_loader(mock_neo4j_adapter, behavioral_store):
    """Create an OntologyLoader with mock dependencies."""
    return OntologyLoader(mock_neo4j_adapter, behavioral_store)


@pytest.fixture
def simple_canonical_ontology():
    """Mock canonical ontology data from Neo4j."""
    return [
        {
            "term": {
                "term": "revenue",
                "definition": "Money received from business activities",
            },
            "synonyms": ["income"],  # Explicit synonym
            "interpretations": ["fct_revenue.gross_amount", "fct_revenue.net_amount"],
            "role_defaults": [
                {"role": "FINANCE", "interpretation": "fct_revenue.net_amount"},
                {"role": "SALES", "interpretation": "fct_revenue.gross_amount"},
            ],
        },
        {
            "term": {
                "term": "customer",
                "definition": "Business or individual who purchases products",
            },
            "synonyms": ["client"],
            "interpretations": ["dim_customers.customer_id"],
            "role_defaults": [],
        },
        {
            "term": {"term": "profit", "definition": "Revenue minus costs"},
            "synonyms": [],
            "interpretations": ["fct_profit.net_profit"],
            "role_defaults": [],
        },
    ]


# =============================================================================
# Synonym Learning Tests
# =============================================================================


@pytest.mark.asyncio
async def test_learn_synonym_first_user(behavioral_store, mock_neo4j_adapter):
    """Test learning a synonym from first user."""
    # Setup mock response with ISO format dates
    mock_neo4j_adapter.execute_write.return_value = [
        {
            "s": {
                "id": "synonym:sales:revenue",
                "entity_type": "learned_synonym",
                "from_term": "sales",
                "to_term": "revenue",
                "confidence": 0.70,
                "user_count": 1,
                "is_approved": True,
                "created_at": datetime.now().isoformat(),
                "last_confirmed": datetime.now().isoformat(),
            }
        }
    ]

    # Learn synonym
    result = await behavioral_store.learn_synonym("sales", "revenue", "user1")

    # Verify result
    assert result.from_term == "sales"
    assert result.to_term == "revenue"
    assert result.confidence == 0.70  # Initial confidence
    assert result.user_count == 1
    assert result.is_approved is True

    # Verify Neo4j query was called
    mock_neo4j_adapter.execute_write.assert_called_once()


@pytest.mark.asyncio
async def test_learn_synonym_confidence_increases_with_users(
    behavioral_store, mock_neo4j_adapter
):
    """Test that synonym confidence increases as more users confirm."""
    # Simulate 5 users confirming same synonym
    expected_confidences = {
        1: 0.70,
        2: 0.75,
        3: 0.85,
        4: 0.90,
        5: 0.95,
    }

    for user_count, expected_confidence in expected_confidences.items():
        # Setup mock response for this user count with ISO dates
        mock_neo4j_adapter.execute_write.return_value = [
            {
                "s": {
                    "id": "synonym:sales:revenue",
                    "entity_type": "learned_synonym",
                    "from_term": "sales",
                    "to_term": "revenue",
                    "confidence": expected_confidence,
                    "user_count": user_count,
                    "is_approved": True,
                    "created_at": datetime.now().isoformat(),
                    "last_confirmed": datetime.now().isoformat(),
                }
            }
        ]

        # Learn synonym
        result = await behavioral_store.learn_synonym(
            "sales", "revenue", f"user{user_count}"
        )

        # Verify confidence matches expected
        assert result.confidence == expected_confidence
        assert result.user_count == user_count


@pytest.mark.asyncio
async def test_get_learned_synonyms(behavioral_store, mock_neo4j_adapter):
    """Test retrieving all learned synonyms."""
    # Setup mock response with multiple synonyms and ISO dates
    # get_learned_synonyms uses neo4j.query() (sync), not execute_read
    mock_neo4j_adapter.query.return_value = [
        {
            "s": {
                "id": "synonym:sales:revenue",
                "entity_type": "learned_synonym",
                "from_term": "sales",
                "to_term": "revenue",
                "confidence": 0.95,
                "user_count": 5,
                "is_approved": True,
                "created_at": datetime.now().isoformat(),
                "last_confirmed": datetime.now().isoformat(),
            }
        },
        {
            "s": {
                "id": "synonym:monies:revenue",
                "entity_type": "learned_synonym",
                "from_term": "monies",
                "to_term": "revenue",
                "confidence": 0.70,
                "user_count": 1,
                "is_approved": True,
                "created_at": datetime.now().isoformat(),
                "last_confirmed": datetime.now().isoformat(),
            }
        },
    ]

    # Get synonyms
    synonyms = await behavioral_store.get_learned_synonyms()

    # Verify results
    assert len(synonyms) == 2
    assert "sales" in synonyms
    assert "monies" in synonyms
    assert synonyms["sales"].confidence == 0.95
    assert synonyms["monies"].confidence == 0.70


@pytest.mark.asyncio
async def test_get_specific_synonym(behavioral_store, mock_neo4j_adapter):
    """Test retrieving a specific learned synonym."""
    # Setup mock response - get_synonym calls get_learned_synonyms which uses neo4j.query() (sync)
    mock_neo4j_adapter.query.return_value = [
        {
            "s": {
                "id": "synonym:sales:revenue",
                "entity_type": "learned_synonym",
                "from_term": "sales",
                "to_term": "revenue",
                "confidence": 0.85,
                "user_count": 3,
                "is_approved": True,
                "created_at": datetime.now().isoformat(),
                "last_confirmed": datetime.now().isoformat(),
            }
        }
    ]

    # Get specific synonym
    synonym = await behavioral_store.get_synonym("sales")

    # Verify result
    assert synonym is not None
    assert synonym.from_term == "sales"
    assert synonym.to_term == "revenue"
    assert synonym.confidence == 0.85


# =============================================================================
# Ontology Loading Tests
# =============================================================================


@pytest.mark.asyncio
async def test_load_canonical_ontology(
    ontology_loader, mock_neo4j_adapter, simple_canonical_ontology
):
    """Test loading canonical ontology without learned synonyms."""
    # Setup mock response
    mock_neo4j_adapter.execute_read.return_value = simple_canonical_ontology

    # Load ontology
    ontology = await ontology_loader.load_ontology(include_learned_synonyms=False)

    # Verify structure
    assert "terms" in ontology
    assert len(ontology["terms"]) == 3

    # Verify revenue term
    revenue = ontology["terms"]["revenue"]
    assert revenue["term"] == "revenue"
    assert revenue["definition"] == "Money received from business activities"
    assert "income" in revenue["synonyms"]  # Explicit synonym
    assert len(revenue["interpretations"]) == 2
    assert revenue["role_defaults"]["FINANCE"] == "fct_revenue.net_amount"


@pytest.mark.asyncio
async def test_load_ontology_with_learned_synonyms(
    ontology_loader, mock_neo4j_adapter, behavioral_store, simple_canonical_ontology
):
    """Test loading ontology with learned synonyms merged in."""
    # _load_canonical_ontology uses execute_read
    mock_neo4j_adapter.execute_read.return_value = simple_canonical_ontology
    # _merge_learned_synonyms calls behavioral_store.get_learned_synonyms()
    # which uses neo4j.query() (sync)
    mock_neo4j_adapter.query.return_value = [
        {
            "s": {
                "id": "synonym:sales:revenue",
                "entity_type": "learned_synonym",
                "from_term": "sales",
                "to_term": "revenue",
                "confidence": 0.85,
                "user_count": 3,
                "is_approved": True,
                "created_at": datetime.now().isoformat(),
                "last_confirmed": datetime.now().isoformat(),
            }
        }
    ]

    # Load ontology with learned synonyms
    ontology = await ontology_loader.load_ontology(include_learned_synonyms=True)

    # Verify learned synonym was added
    revenue = ontology["terms"]["revenue"]
    assert "sales" in revenue["synonyms"]  # Learned synonym
    assert "income" in revenue["synonyms"]  # Explicit synonym still there


@pytest.mark.asyncio
async def test_filter_low_confidence_synonyms(
    ontology_loader, mock_neo4j_adapter, behavioral_store, simple_canonical_ontology
):
    """Test that low-confidence synonyms are filtered out."""
    # _load_canonical_ontology uses execute_read
    mock_neo4j_adapter.execute_read.return_value = simple_canonical_ontology
    # _merge_learned_synonyms calls behavioral_store.get_learned_synonyms()
    # which uses neo4j.query() (sync)
    mock_neo4j_adapter.query.return_value = [
        {
            "s": {
                "id": "synonym:sales:revenue",
                "entity_type": "learned_synonym",
                "from_term": "sales",
                "to_term": "revenue",
                "confidence": 0.85,  # Above threshold
                "user_count": 3,
                "is_approved": True,
                "created_at": datetime.now().isoformat(),
                "last_confirmed": datetime.now().isoformat(),
            }
        },
        {
            "s": {
                "id": "synonym:monies:revenue",
                "entity_type": "learned_synonym",
                "from_term": "monies",
                "to_term": "revenue",
                "confidence": 0.55,  # Below threshold (0.60)
                "user_count": 1,
                "is_approved": True,
                "created_at": datetime.now().isoformat(),
                "last_confirmed": datetime.now().isoformat(),
            }
        },
    ]

    # Load ontology with default min_confidence (0.60)
    ontology = await ontology_loader.load_ontology(include_learned_synonyms=True)

    # Verify only high-confidence synonym was added
    revenue = ontology["terms"]["revenue"]
    assert "sales" in revenue["synonyms"]  # High confidence - included
    assert "monies" not in revenue["synonyms"]  # Low confidence - excluded


@pytest.mark.asyncio
async def test_skip_synonyms_for_missing_canonical_terms(
    ontology_loader, mock_neo4j_adapter, behavioral_store, simple_canonical_ontology
):
    """Test that synonyms for non-existent canonical terms are skipped."""
    # _load_canonical_ontology uses execute_read
    mock_neo4j_adapter.execute_read.return_value = simple_canonical_ontology
    # _merge_learned_synonyms calls behavioral_store.get_learned_synonyms()
    # which uses neo4j.query() (sync)
    mock_neo4j_adapter.query.return_value = [
        {
            "s": {
                "id": "synonym:sales:revenue",
                "entity_type": "learned_synonym",
                "from_term": "sales",
                "to_term": "revenue",  # Exists
                "confidence": 0.85,
                "user_count": 3,
                "is_approved": True,
                "created_at": datetime.now().isoformat(),
                "last_confirmed": datetime.now().isoformat(),
            }
        },
        {
            "s": {
                "id": "synonym:earnings:unknown_term",
                "entity_type": "learned_synonym",
                "from_term": "earnings",
                "to_term": "unknown_term",  # Does not exist
                "confidence": 0.90,
                "user_count": 4,
                "is_approved": True,
                "created_at": datetime.now().isoformat(),
                "last_confirmed": datetime.now().isoformat(),
            }
        },
    ]

    # Load ontology
    ontology = await ontology_loader.load_ontology(include_learned_synonyms=True)

    # Verify only valid synonym was added
    assert "sales" in ontology["terms"]["revenue"]["synonyms"]
    assert "unknown_term" not in ontology["terms"]  # Canonical doesn't exist


@pytest.mark.asyncio
async def test_no_duplicate_synonyms(
    ontology_loader, mock_neo4j_adapter, behavioral_store, simple_canonical_ontology
):
    """Test that synonyms aren't added if already present."""
    # _load_canonical_ontology uses execute_read
    mock_neo4j_adapter.execute_read.return_value = simple_canonical_ontology
    # _merge_learned_synonyms calls behavioral_store.get_learned_synonyms()
    # which uses neo4j.query() (sync)
    mock_neo4j_adapter.query.return_value = [
        {
            "s": {
                "id": "synonym:income:revenue",
                "entity_type": "learned_synonym",
                "from_term": "income",  # Already explicit synonym
                "to_term": "revenue",
                "confidence": 0.85,
                "user_count": 3,
                "is_approved": True,
                "created_at": datetime.now().isoformat(),
                "last_confirmed": datetime.now().isoformat(),
            }
        }
    ]

    # Load ontology
    ontology = await ontology_loader.load_ontology(include_learned_synonyms=True)

    # Count occurrences of "income"
    synonyms = ontology["terms"]["revenue"]["synonyms"]
    income_count = sum(1 for s in synonyms if s.lower() == "income")

    # Should only appear once (no duplicate)
    assert income_count == 1


# =============================================================================
# Helper Method Tests
# =============================================================================


@pytest.mark.asyncio
async def test_get_term_definition(
    ontology_loader, mock_neo4j_adapter, simple_canonical_ontology
):
    """Test getting definition for a specific term."""
    # Setup mock response - execute_read for canonical ontology, query for learned synonyms
    mock_neo4j_adapter.execute_read.return_value = simple_canonical_ontology
    mock_neo4j_adapter.query.return_value = []  # No learned synonyms

    # Get term definition
    definition = await ontology_loader.get_term_definition("revenue")

    # Verify result
    assert definition is not None
    assert definition["term"] == "revenue"
    assert "income" in definition["synonyms"]


@pytest.mark.asyncio
async def test_get_all_terms(
    ontology_loader, mock_neo4j_adapter, simple_canonical_ontology
):
    """Test getting list of all canonical terms."""
    # Setup mock response
    mock_neo4j_adapter.execute_read.return_value = simple_canonical_ontology

    # Get all terms
    terms = await ontology_loader.get_all_terms()

    # Verify results
    assert len(terms) == 3
    assert "revenue" in terms
    assert "customer" in terms
    assert "profit" in terms


@pytest.mark.asyncio
async def test_get_all_synonyms_without_learned(
    ontology_loader, mock_neo4j_adapter, simple_canonical_ontology
):
    """Test getting synonym mapping without learned synonyms."""
    # Setup mock response
    mock_neo4j_adapter.execute_read.return_value = simple_canonical_ontology

    # Get synonym mapping
    synonym_map = await ontology_loader.get_all_synonyms(include_learned=False)

    # Verify explicit synonyms
    assert synonym_map["income"] == "revenue"
    assert synonym_map["client"] == "customer"


@pytest.mark.asyncio
async def test_get_all_synonyms_with_learned(
    ontology_loader, mock_neo4j_adapter, behavioral_store, simple_canonical_ontology
):
    """Test getting synonym mapping with learned synonyms."""
    # _load_canonical_ontology uses execute_read
    mock_neo4j_adapter.execute_read.return_value = simple_canonical_ontology
    # _merge_learned_synonyms calls behavioral_store.get_learned_synonyms()
    # which uses neo4j.query() (sync)
    mock_neo4j_adapter.query.return_value = [
        {
            "s": {
                "id": "synonym:sales:revenue",
                "entity_type": "learned_synonym",
                "from_term": "sales",
                "to_term": "revenue",
                "confidence": 0.85,
                "user_count": 3,
                "is_approved": True,
                "created_at": datetime.now().isoformat(),
                "last_confirmed": datetime.now().isoformat(),
            }
        }
    ]

    # Get synonym mapping
    synonym_map = await ontology_loader.get_all_synonyms(include_learned=True)

    # Verify both explicit and learned synonyms
    assert synonym_map["income"] == "revenue"  # Explicit
    assert synonym_map["sales"] == "revenue"  # Learned


# =============================================================================
# Error Handling Tests
# =============================================================================


@pytest.mark.asyncio
async def test_load_ontology_handles_neo4j_error_gracefully(
    ontology_loader, mock_neo4j_adapter
):
    """Test that ontology loading fails gracefully on Neo4j error."""
    # Setup mock to raise exception
    mock_neo4j_adapter.execute_read.side_effect = Exception("Neo4j connection error")

    # Load ontology (should not raise)
    ontology = await ontology_loader.load_ontology()

    # Should return empty ontology
    assert ontology == {"terms": {}}


@pytest.mark.asyncio
async def test_merge_synonyms_handles_error_gracefully(
    ontology_loader, mock_neo4j_adapter, behavioral_store, simple_canonical_ontology
):
    """Test that synonym merging fails gracefully on error."""

    # _load_canonical_ontology uses execute_read (succeeds)
    mock_neo4j_adapter.execute_read.return_value = simple_canonical_ontology
    # _merge_learned_synonyms calls behavioral_store.get_learned_synonyms()
    # which uses neo4j.query() (sync) -- make it fail
    mock_neo4j_adapter.query.side_effect = Exception("Error fetching learned synonyms")

    # Load ontology (should not raise, just skip learned synonyms)
    ontology = await ontology_loader.load_ontology(include_learned_synonyms=True)

    # Should have canonical ontology but no learned synonyms
    assert len(ontology["terms"]) == 3
    assert "revenue" in ontology["terms"]
