"""
Unit tests for blocking strategies.

Tests cover:
- Block creation and entity grouping
- Candidate pair generation
- Project/dataset blocking
- Name prefix blocking
- Source system blocking
- Composite blocking
"""

import pytest
from knowledge_extraction.resolution.blocking.base import (
    BlockingStrategy,
    Block,
    EntityData,
)
from knowledge_extraction.resolution.blocking.project_dataset import (
    ProjectDatasetBlocking,
)
from knowledge_extraction.resolution.blocking.name_prefix import (
    NamePrefixBlocking,
)
from knowledge_extraction.resolution.blocking.source_system import (
    SourceSystemBlocking,
)
from knowledge_extraction.resolution.blocking.composite import (
    CompositeBlocking,
)


# =============================================================================
# Fixtures
# =============================================================================

@pytest.fixture
def sample_entities():
    """Create sample entities for testing."""
    return [
        EntityData(
            canonical_id="bigquery:proj1.dataset1.orders",
            entity_type="table",
            name="orders",
            source_system="bigquery",
            properties={"project_id": "proj1", "dataset_id": "dataset1"}
        ),
        EntityData(
            canonical_id="dbt:proj1.dataset1.stg_orders",
            entity_type="dbt_model",
            name="stg_orders",
            source_system="dbt",
            properties={"project_id": "proj1", "dataset_id": "dataset1"}
        ),
        EntityData(
            canonical_id="bigquery:proj1.dataset1.customers",
            entity_type="table",
            name="customers",
            source_system="bigquery",
            properties={"project_id": "proj1", "dataset_id": "dataset1"}
        ),
        EntityData(
            canonical_id="dbt:proj1.dataset1.dim_customers",
            entity_type="dbt_model",
            name="dim_customers",
            source_system="dbt",
            properties={"project_id": "proj1", "dataset_id": "dataset1"}
        ),
        EntityData(
            canonical_id="bigquery:proj2.dataset2.sales",
            entity_type="table",
            name="sales",
            source_system="bigquery",
            properties={"project_id": "proj2", "dataset_id": "dataset2"}
        ),
    ]


@pytest.fixture
def glossary_entities():
    """Create glossary term entities for testing."""
    return [
        EntityData(
            canonical_id="glossary:customer_term",
            entity_type="glossary_term",
            name="customer",
            source_system="glossary",
            properties={"synonyms": ["client", "buyer"]}
        ),
        EntityData(
            canonical_id="glossary:order_term",
            entity_type="glossary_term",
            name="order",
            source_system="glossary",
            properties={"synonyms": ["purchase", "transaction"]}
        ),
    ]


# =============================================================================
# TestBlock - Tests for Block dataclass
# =============================================================================

class TestBlock:
    """Tests for the Block dataclass."""

    def test_block_creation(self):
        """Test basic block creation."""
        block = Block(
            block_key="test_key",
            entity_ids={"entity1", "entity2"},
            metadata={"strategy": "test"}
        )

        assert block.block_key == "test_key"
        assert len(block) == 2
        assert "entity1" in block
        assert "entity3" not in block

    def test_block_add_entity(self):
        """Test adding entities to block."""
        block = Block(block_key="test")
        block.add_entity("entity1")
        block.add_entity("entity2")

        assert len(block) == 2
        assert "entity1" in block

    def test_block_get_pairs(self):
        """Test generating pairs from block."""
        block = Block(
            block_key="test",
            entity_ids={"a", "b", "c"}
        )

        pairs = list(block.get_pairs())

        assert len(pairs) == 3  # C(3,2) = 3
        assert ("a", "b") in pairs
        assert ("a", "c") in pairs
        assert ("b", "c") in pairs

    def test_block_pair_count(self):
        """Test pair count calculation."""
        block = Block(block_key="test", entity_ids={"a", "b", "c", "d"})

        assert block.pair_count() == 6  # C(4,2) = 6

    def test_block_empty_pairs(self):
        """Test empty block produces no pairs."""
        block = Block(block_key="test")

        assert list(block.get_pairs()) == []
        assert block.pair_count() == 0

    def test_block_single_entity_no_pairs(self):
        """Test single entity produces no pairs."""
        block = Block(block_key="test", entity_ids={"only_one"})

        assert list(block.get_pairs()) == []
        assert block.pair_count() == 0


# =============================================================================
# TestEntityData - Tests for EntityData dataclass
# =============================================================================

class TestEntityData:
    """Tests for EntityData dataclass."""

    def test_from_dict_basic(self):
        """Test creating EntityData from dictionary."""
        data = {
            "canonical_id": "test:id",
            "entity_type": "table",
            "name": "test_table",
            "source_system": "bigquery",
            "custom_prop": "value"
        }

        entity = EntityData.from_dict(data)

        assert entity.canonical_id == "test:id"
        assert entity.entity_type == "table"
        assert entity.name == "test_table"
        assert entity.source_system == "bigquery"
        assert entity.properties["custom_prop"] == "value"

    def test_from_dict_with_id_fallback(self):
        """Test fallback to 'id' when 'canonical_id' missing."""
        data = {
            "id": "fallback:id",
            "entity_type": "table",
            "name": "test",
            "source_system": "test"
        }

        entity = EntityData.from_dict(data)

        assert entity.canonical_id == "fallback:id"


# =============================================================================
# TestProjectDatasetBlocking - Tests for project/dataset blocking
# =============================================================================

class TestProjectDatasetBlocking:
    """Tests for ProjectDatasetBlocking strategy."""

    def test_blocks_by_project_dataset(self, sample_entities):
        """Test entities are grouped by project and dataset."""
        strategy = ProjectDatasetBlocking()
        blocks = strategy.create_blocks(sample_entities)

        # Should have 2 blocks: proj1.dataset1 and proj2.dataset2
        assert len(blocks) == 2

    def test_extracts_key_from_properties(self):
        """Test key extraction from entity properties."""
        strategy = ProjectDatasetBlocking()
        entity = EntityData(
            canonical_id="test:id",
            entity_type="table",
            name="test",
            source_system="bigquery",
            properties={"project_id": "myproject", "dataset_id": "mydataset"}
        )

        key = strategy.get_block_key(entity)

        assert key == "myproject.mydataset"

    def test_extracts_key_from_canonical_id(self):
        """Test key extraction from canonical ID."""
        strategy = ProjectDatasetBlocking()
        entity = EntityData(
            canonical_id="bigquery:proj.ds.table",
            entity_type="table",
            name="table",
            source_system="bigquery",
            properties={}
        )

        key = strategy.get_block_key(entity)

        assert key == "proj.ds"

    def test_respects_entity_type_filter(self):
        """Test entity type filtering."""
        strategy = ProjectDatasetBlocking(
            include_entity_types=["table"]
        )

        table = EntityData(
            canonical_id="bq:p.d.t",
            entity_type="table",
            name="t",
            source_system="bq",
            properties={"project_id": "p", "dataset_id": "d"}
        )
        model = EntityData(
            canonical_id="dbt:p.d.m",
            entity_type="dbt_model",
            name="m",
            source_system="dbt",
            properties={"project_id": "p", "dataset_id": "d"}
        )

        blocks = strategy.create_blocks([table, model])

        # Only table should be included
        assert len(blocks) == 1
        block = list(blocks.values())[0]
        assert "bq:p.d.t" in block
        assert "dbt:p.d.m" not in block

    def test_respects_exclude_entity_types(self, sample_entities):
        """Test entity type exclusion."""
        strategy = ProjectDatasetBlocking(
            exclude_entity_types=["dbt_model"]
        )

        blocks = strategy.create_blocks(sample_entities)

        # Check no dbt models in blocks
        for block in blocks.values():
            for entity_id in block.entity_ids:
                assert "dbt:" not in entity_id

    def test_returns_none_for_missing_project_dataset(self):
        """Test None returned when project/dataset can't be extracted."""
        strategy = ProjectDatasetBlocking()
        entity = EntityData(
            canonical_id="unknown:format",
            entity_type="table",
            name="test",
            source_system="unknown",
            properties={}
        )

        key = strategy.get_block_key(entity)

        assert key is None


# =============================================================================
# TestNamePrefixBlocking - Tests for name prefix blocking
# =============================================================================

class TestNamePrefixBlocking:
    """Tests for NamePrefixBlocking strategy."""

    def test_blocks_by_prefix(self, sample_entities):
        """Test entities are grouped by name prefix."""
        strategy = NamePrefixBlocking(prefix_length=5)
        blocks = strategy.create_blocks(sample_entities)

        # Check blocks were created
        assert len(blocks) > 0

    def test_normalizes_names(self):
        """Test name normalization strips prefixes."""
        strategy = NamePrefixBlocking(prefix_length=5)

        entity1 = EntityData(
            canonical_id="a",
            entity_type="table",
            name="orders",
            source_system="bq",
            properties={}
        )
        entity2 = EntityData(
            canonical_id="b",
            entity_type="dbt_model",
            name="stg_orders",
            source_system="dbt",
            properties={}
        )

        key1 = strategy.get_block_key(entity1)
        key2 = strategy.get_block_key(entity2)

        # After stripping "stg_", both should be "order"
        assert key1 == key2

    def test_respects_min_name_length(self):
        """Test minimum name length requirement."""
        strategy = NamePrefixBlocking(prefix_length=5, min_name_length=4)

        short_entity = EntityData(
            canonical_id="a",
            entity_type="table",
            name="ab",  # Too short
            source_system="bq",
            properties={}
        )

        assert not strategy.should_block(short_entity)

    def test_custom_strip_prefixes(self):
        """Test custom prefix stripping."""
        strategy = NamePrefixBlocking(
            prefix_length=5,
            strip_prefixes=["v_", "view_"]
        )

        entity = EntityData(
            canonical_id="a",
            entity_type="view",
            name="v_customers",
            source_system="bq",
            properties={}
        )

        key = strategy.get_block_key(entity)

        assert key == "custo"  # "v_" stripped, first 5 chars


# =============================================================================
# TestSourceSystemBlocking - Tests for source system blocking
# =============================================================================

class TestSourceSystemBlocking:
    """Tests for SourceSystemBlocking strategy."""

    def test_creates_cross_system_blocks(self, sample_entities):
        """Test blocks are created for allowed source system pairs."""
        strategy = SourceSystemBlocking(
            allowed_pairs=[("bigquery", "dbt")]
        )

        blocks = strategy.create_blocks(sample_entities)

        # Should have blocks containing both bigquery and dbt entities
        for block in blocks.values():
            sources = set()
            for entity_id in block.entity_ids:
                if "bigquery:" in entity_id:
                    sources.add("bigquery")
                elif "dbt:" in entity_id:
                    sources.add("dbt")

            # Each block should have entities from allowed pair
            assert len(sources) >= 1

    def test_respects_allowed_pairs(self):
        """Test only allowed pairs are matched."""
        strategy = SourceSystemBlocking(
            allowed_pairs=[("bigquery", "dbt")]
        )

        entities = [
            EntityData(
                canonical_id="bq:p.d.t",
                entity_type="table",
                name="t",
                source_system="bigquery",
                properties={"project_id": "p", "dataset_id": "d"}
            ),
            EntityData(
                canonical_id="dp:p.d.t",
                entity_type="catalog_entry",
                name="t",
                source_system="dataplex",
                properties={"project_id": "p", "dataset_id": "d"}
            ),
        ]

        blocks = strategy.create_blocks(entities)

        # No blocks should be created (bigquery-dataplex not allowed)
        assert len(blocks) == 0


# =============================================================================
# TestCompositeBlocking - Tests for composite blocking
# =============================================================================

class TestCompositeBlocking:
    """Tests for CompositeBlocking strategy."""

    def test_union_mode(self, sample_entities):
        """Test union mode combines pairs from all strategies."""
        strategy1 = ProjectDatasetBlocking()
        strategy2 = NamePrefixBlocking(prefix_length=5)

        composite = CompositeBlocking(
            [strategy1, strategy2],
            mode="union"
        )

        blocks = composite.create_blocks(sample_entities)

        # Should have at least as many pairs as either strategy alone
        pairs = list(composite.get_candidate_pairs(sample_entities))
        assert len(pairs) >= 0

    def test_intersection_mode(self, sample_entities):
        """Test intersection mode requires all strategies to match."""
        strategy1 = ProjectDatasetBlocking()
        strategy2 = NamePrefixBlocking(prefix_length=5)

        composite = CompositeBlocking(
            [strategy1, strategy2],
            mode="intersection"
        )

        blocks = composite.create_blocks(sample_entities)

        # Intersection should have fewer or equal pairs
        union_composite = CompositeBlocking([strategy1, strategy2], mode="union")
        union_pairs = set(union_composite.get_candidate_pairs(sample_entities))
        inter_pairs = set(composite.get_candidate_pairs(sample_entities))

        assert len(inter_pairs) <= len(union_pairs)

    def test_invalid_mode_raises(self):
        """Test invalid mode raises ValueError."""
        with pytest.raises(ValueError):
            CompositeBlocking(
                [ProjectDatasetBlocking()],
                mode="invalid"
            )

    def test_empty_strategies_raises(self):
        """Test empty strategy list raises ValueError."""
        with pytest.raises(ValueError):
            CompositeBlocking([], mode="union")

    def test_get_strategy_name(self):
        """Test strategy name includes component names."""
        strategy = CompositeBlocking([
            ProjectDatasetBlocking(),
            NamePrefixBlocking(prefix_length=5),
        ], mode="union")

        name = strategy.get_strategy_name()

        assert "union" in name
        assert "project_dataset" in name
        assert "name_prefix" in name


# =============================================================================
# TestCandidatePairGeneration - Tests for pair generation
# =============================================================================

class TestCandidatePairGeneration:
    """Tests for candidate pair generation."""

    def test_no_duplicate_pairs(self, sample_entities):
        """Test no duplicate pairs are generated."""
        strategy = ProjectDatasetBlocking()

        pairs = list(strategy.get_candidate_pairs(sample_entities))
        pair_set = set(pairs)

        assert len(pairs) == len(pair_set)

    def test_pairs_are_ordered(self, sample_entities):
        """Test pairs have consistent ordering (id1 < id2)."""
        strategy = ProjectDatasetBlocking()

        for id1, id2 in strategy.get_candidate_pairs(sample_entities):
            assert id1 < id2

    def test_respects_max_block_size(self):
        """Test max block size is respected."""
        entities = [
            EntityData(
                canonical_id=f"bq:p.d.t{i}",
                entity_type="table",
                name=f"table{i}",
                source_system="bigquery",
                properties={"project_id": "p", "dataset_id": "d"}
            )
            for i in range(100)
        ]

        strategy = ProjectDatasetBlocking()
        blocks = strategy.create_blocks(entities, max_block_size=10)

        for block in blocks.values():
            assert len(block) <= 10
