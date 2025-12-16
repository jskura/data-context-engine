"""
Unit tests for discovery blocking strategies.

Tests cover:
- Base blocking classes
- Dataset blocking
- Entity type blocking
- Candidate pair generation
"""

import pytest

from knowledge_extraction.discovery.blocking.base import (
    DiscoveryBlock,
    DiscoveryEntityData,
    DiscoveryBlockingStrategy,
)
from knowledge_extraction.discovery.blocking.dataset_blocking import DatasetBlocking
from knowledge_extraction.discovery.blocking.entity_type_blocking import EntityTypeBlocking


# =============================================================================
# Fixtures
# =============================================================================

@pytest.fixture
def sample_entity_data():
    """Create sample entity data for testing."""
    return {
        "bigquery:proj1.dataset1.orders": {
            "name": "orders",
            "entity_type": "table",
            "source_system": "bigquery",
            "project_id": "proj1",
            "dataset_id": "dataset1",
            "columns": [{"name": "id"}, {"name": "customer_id"}, {"name": "total"}],
        },
        "bigquery:proj1.dataset1.customers": {
            "name": "customers",
            "entity_type": "table",
            "source_system": "bigquery",
            "project_id": "proj1",
            "dataset_id": "dataset1",
            "columns": [{"name": "id"}, {"name": "name"}, {"name": "email"}],
        },
        "dbt:proj1.dataset1.stg_orders": {
            "name": "stg_orders",
            "entity_type": "dbt_model",
            "source_system": "dbt",
            "project_id": "proj1",
            "dataset_id": "dataset1",
            "columns": [{"name": "order_id"}, {"name": "customer_id"}],
        },
        "bigquery:proj2.dataset2.products": {
            "name": "products",
            "entity_type": "table",
            "source_system": "bigquery",
            "project_id": "proj2",
            "dataset_id": "dataset2",
            "columns": [{"name": "id"}, {"name": "name"}, {"name": "price"}],
        },
    }


# =============================================================================
# DiscoveryBlock Tests
# =============================================================================

class TestDiscoveryBlock:
    """Tests for DiscoveryBlock dataclass."""

    def test_block_creation(self):
        """Test basic block creation."""
        block = DiscoveryBlock(
            block_key="proj1.dataset1",
            entity_ids={"entity1", "entity2"},
            metadata={"strategy": "test"},
        )

        assert block.block_key == "proj1.dataset1"
        assert len(block) == 2
        assert "entity1" in block

    def test_block_add_entity(self):
        """Test adding entities to block."""
        block = DiscoveryBlock(block_key="test")
        block.add_entity("e1")
        block.add_entity("e2")
        block.add_entity("e1")  # Duplicate

        assert len(block) == 2  # Duplicates not added

    def test_block_get_pairs(self):
        """Test generating entity pairs from block."""
        block = DiscoveryBlock(
            block_key="test",
            entity_ids={"a", "b", "c"},
        )

        pairs = list(block.get_pairs())

        assert len(pairs) == 3  # C(3,2) = 3
        assert ("a", "b") in pairs
        assert ("a", "c") in pairs
        assert ("b", "c") in pairs

    def test_block_pair_count(self):
        """Test pair count calculation."""
        block = DiscoveryBlock(
            block_key="test",
            entity_ids={"a", "b", "c", "d"},
        )

        assert block.pair_count() == 6  # C(4,2) = 6

    def test_block_empty_no_pairs(self):
        """Test empty block produces no pairs."""
        block = DiscoveryBlock(block_key="empty")

        assert list(block.get_pairs()) == []
        assert block.pair_count() == 0

    def test_block_single_entity_no_pairs(self):
        """Test single entity produces no pairs."""
        block = DiscoveryBlock(block_key="single", entity_ids={"only"})

        assert list(block.get_pairs()) == []
        assert block.pair_count() == 0


# =============================================================================
# DiscoveryEntityData Tests
# =============================================================================

class TestDiscoveryEntityData:
    """Tests for DiscoveryEntityData dataclass."""

    def test_entity_data_from_dict(self):
        """Test creating entity data from dictionary."""
        data = {
            "canonical_id": "bigquery:proj.ds.table",
            "entity_type": "table",
            "name": "test_table",
            "source_system": "bigquery",
            "project_id": "proj",
            "dataset_id": "ds",
        }

        entity = DiscoveryEntityData.from_dict(data)

        assert entity.entity_id == "bigquery:proj.ds.table"
        assert entity.entity_type == "table"
        assert entity.name == "test_table"
        assert entity.properties["project_id"] == "proj"

    def test_entity_data_id_fallback(self):
        """Test entity_id falls back to 'id' key."""
        data = {
            "id": "fallback:id",
            "entity_type": "view",
            "name": "test",
            "source_system": "test",
        }

        entity = DiscoveryEntityData.from_dict(data)

        assert entity.entity_id == "fallback:id"

    def test_entity_data_get_columns(self):
        """Test extracting column names."""
        entity = DiscoveryEntityData(
            entity_id="test",
            entity_type="table",
            name="test",
            source_system="test",
            properties={
                "columns": [
                    {"name": "ID", "data_type": "INT"},
                    {"name": "Name", "data_type": "STRING"},
                ]
            },
        )

        columns = entity.get_columns()

        assert "id" in columns  # Lowercase
        assert "name" in columns

    def test_entity_data_get_project_id(self):
        """Test extracting project ID."""
        entity = DiscoveryEntityData(
            entity_id="bigquery:myproject.mydataset.mytable",
            entity_type="table",
            name="mytable",
            source_system="bigquery",
            properties={},
        )

        assert entity.get_project_id() == "myproject"

    def test_entity_data_get_dataset_id(self):
        """Test extracting dataset ID."""
        entity = DiscoveryEntityData(
            entity_id="bigquery:myproject.mydataset.mytable",
            entity_type="table",
            name="mytable",
            source_system="bigquery",
            properties={},
        )

        assert entity.get_dataset_id() == "mydataset"


# =============================================================================
# DatasetBlocking Tests
# =============================================================================

class TestDatasetBlocking:
    """Tests for DatasetBlocking strategy."""

    def test_dataset_blocking_creates_blocks(self, sample_entity_data):
        """Test dataset blocking creates correct blocks."""
        strategy = DatasetBlocking()
        blocks = strategy.create_blocks(sample_entity_data)

        # Should have 2 blocks: proj1.dataset1 and proj2.dataset2
        assert len(blocks) == 2

    def test_dataset_blocking_block_contents(self, sample_entity_data):
        """Test entities are in correct blocks."""
        strategy = DatasetBlocking()
        blocks = strategy.create_blocks(sample_entity_data)

        # Check proj1.dataset1 block
        block1 = blocks.get("proj1.dataset1")
        assert block1 is not None
        assert len(block1) == 3
        assert "bigquery:proj1.dataset1.orders" in block1
        assert "bigquery:proj1.dataset1.customers" in block1
        assert "dbt:proj1.dataset1.stg_orders" in block1

        # Check proj2.dataset2 block
        block2 = blocks.get("proj2.dataset2")
        assert block2 is not None
        assert len(block2) == 1

    def test_dataset_blocking_include_filter(self):
        """Test entity type include filter."""
        strategy = DatasetBlocking(include_entity_types=["table"])

        entity_data = {
            "bq:p.d.t": {
                "entity_type": "table",
                "project_id": "p",
                "dataset_id": "d",
            },
            "dbt:p.d.m": {
                "entity_type": "dbt_model",
                "project_id": "p",
                "dataset_id": "d",
            },
        }

        blocks = strategy.create_blocks(entity_data)

        # Only table should be in block
        assert len(blocks) == 1
        block = list(blocks.values())[0]
        assert len(block) == 1
        assert "bq:p.d.t" in block

    def test_dataset_blocking_exclude_filter(self):
        """Test entity type exclude filter."""
        strategy = DatasetBlocking(exclude_entity_types=["dbt_model"])

        entity_data = {
            "bq:p.d.t": {
                "entity_type": "table",
                "project_id": "p",
                "dataset_id": "d",
            },
            "dbt:p.d.m": {
                "entity_type": "dbt_model",
                "project_id": "p",
                "dataset_id": "d",
            },
        }

        blocks = strategy.create_blocks(entity_data)

        block = list(blocks.values())[0]
        assert "bq:p.d.t" in block
        assert "dbt:p.d.m" not in block

    def test_dataset_blocking_from_canonical_id(self):
        """Test extracting project/dataset from canonical ID."""
        strategy = DatasetBlocking()

        entity_data = {
            "bigquery:project.dataset.table": {
                "entity_type": "table",
                # No explicit project_id/dataset_id
            },
        }

        blocks = strategy.create_blocks(entity_data)

        assert "project.dataset" in blocks

    def test_dataset_blocking_missing_project_skipped(self):
        """Test entities without project/dataset are skipped."""
        strategy = DatasetBlocking()

        entity_data = {
            "unknown:format": {
                "entity_type": "table",
                # No way to extract project/dataset
            },
        }

        blocks = strategy.create_blocks(entity_data)

        assert len(blocks) == 0


# =============================================================================
# EntityTypeBlocking Tests
# =============================================================================

class TestEntityTypeBlocking:
    """Tests for EntityTypeBlocking strategy."""

    def test_entity_type_blocking_default_pairs(self, sample_entity_data):
        """Test default allowed type pairs."""
        strategy = EntityTypeBlocking()
        blocks = strategy.create_blocks(sample_entity_data)

        # Should create blocks for allowed pairs
        assert len(blocks) > 0

    def test_entity_type_blocking_same_type_only(self, sample_entity_data):
        """Test same_type_only mode."""
        strategy = EntityTypeBlocking(same_type_only=True)
        blocks = strategy.create_blocks(sample_entity_data)

        # All blocks should contain only same-type entities
        for block in blocks.values():
            types = block.metadata.get("types", [])
            if len(types) == 2:
                assert types[0] == types[1]

    def test_entity_type_blocking_custom_pairs(self):
        """Test custom allowed pairs."""
        strategy = EntityTypeBlocking(
            allowed_pairs=[("table", "view")]
        )

        entity_data = {
            "bq:t1": {"entity_type": "table"},
            "bq:t2": {"entity_type": "table"},
            "bq:v1": {"entity_type": "view"},
            "dbt:m1": {"entity_type": "dbt_model"},
        }

        # Check is_pair_allowed
        assert strategy.is_pair_allowed("table", "view") is True
        assert strategy.is_pair_allowed("view", "table") is True  # Symmetric
        assert strategy.is_pair_allowed("table", "dbt_model") is False

    def test_entity_type_blocking_pair_generation(self):
        """Test candidate pair generation."""
        strategy = EntityTypeBlocking(
            allowed_pairs=[("table", "table")]
        )

        entity_data = {
            "t1": {"entity_type": "table"},
            "t2": {"entity_type": "table"},
            "t3": {"entity_type": "table"},
        }

        pairs = list(strategy.generate_candidate_pairs(entity_data))

        # Should have C(3,2) = 3 pairs
        assert len(pairs) == 3


# =============================================================================
# Candidate Pair Generation Tests
# =============================================================================

class TestCandidatePairGeneration:
    """Tests for candidate pair generation across strategies."""

    def test_no_duplicate_pairs(self, sample_entity_data):
        """Test no duplicate pairs generated."""
        strategy = DatasetBlocking()

        pairs = list(strategy.generate_candidate_pairs(sample_entity_data))
        pair_set = set(pairs)

        assert len(pairs) == len(pair_set)

    def test_pairs_are_ordered(self, sample_entity_data):
        """Test pairs have consistent ordering."""
        strategy = DatasetBlocking()

        for id1, id2 in strategy.generate_candidate_pairs(sample_entity_data):
            assert id1 < id2

    def test_max_block_size_respected(self):
        """Test maximum block size is respected."""
        strategy = DatasetBlocking()

        # Create many entities in same dataset
        entity_data = {
            f"bq:p.d.t{i}": {
                "entity_type": "table",
                "project_id": "p",
                "dataset_id": "d",
            }
            for i in range(100)
        }

        blocks = strategy.create_blocks(entity_data, max_block_size=10)

        for block in blocks.values():
            assert len(block) <= 10
