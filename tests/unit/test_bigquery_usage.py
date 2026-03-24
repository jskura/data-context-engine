"""
Unit tests for BigQuery Usage Statistics Extractor.

Tests cover:
- Query parser functionality
- Statistics aggregation
- Entity/relationship generation
- Mock data extraction
"""

import pytest
from datetime import datetime, timedelta
from typing import List, Dict, Any

# Import directly from submodules to avoid importing bigquery_extractor
# which requires google-cloud-bigquery
from knowledge_extraction.plugins.bigquery_usage.extractor import (
    BigQueryUsageExtractor,
    BigQueryUsageConfig,
)
from knowledge_extraction.plugins.bigquery_usage.models import (
    UsageExtractionConfig,
    TableUsageStats,
    ColumnUsageStats,
    TableCoOccurrence,
    PermissionTier,
)
from knowledge_extraction.plugins.bigquery_usage.query_parser import (
    QueryParser,
    ParsedQuery,
    TableAliasResolver,
    JoinInfo,
)
from knowledge_extraction.plugins.bigquery_usage.models import JoinPathStats
from knowledge_extraction.plugins.bigquery_usage.aggregator import StatsAggregator
from knowledge_extraction.plugins.bigquery_usage.query_reader import MockQueryLogReader


class TestQueryParser:
    """Test SQL query parsing functionality."""

    @pytest.fixture
    def parser(self) -> QueryParser:
        return QueryParser(dialect="bigquery")

    def test_parse_simple_select(self, parser: QueryParser):
        """Test parsing a simple SELECT query."""
        result = parser.parse(
            "SELECT id, name FROM `project.dataset.customers`"
        )

        assert result.is_valid
        assert "project.dataset.customers" in result.tables
        assert len(result.tables) == 1

    def test_parse_select_with_alias(self, parser: QueryParser):
        """Test parsing SELECT with table alias."""
        result = parser.parse("""
            SELECT c.id, c.name, c.email
            FROM `project.dataset.customers` c
            WHERE c.status = 'active'
        """)

        assert result.is_valid
        assert "project.dataset.customers" in result.tables
        assert "c" in result.columns_selected
        assert "c" in result.columns_filtered

    def test_parse_join_query(self, parser: QueryParser):
        """Test parsing a JOIN query."""
        result = parser.parse("""
            SELECT c.name, o.amount
            FROM `project.dataset.customers` c
            JOIN `project.dataset.orders` o ON c.id = o.customer_id
        """)

        assert result.is_valid
        assert len(result.tables) == 2
        assert "project.dataset.customers" in result.tables
        assert "project.dataset.orders" in result.tables
        assert len(result.columns_joined) >= 1

    def test_parse_complex_query(self, parser: QueryParser):
        """Test parsing a complex query with GROUP BY and ORDER BY."""
        result = parser.parse("""
            SELECT
                c.name,
                SUM(o.amount) as total_amount,
                COUNT(*) as order_count
            FROM `project.dataset.customers` c
            JOIN `project.dataset.orders` o ON c.id = o.customer_id
            WHERE c.country = 'US' AND o.status = 'completed'
            GROUP BY c.name
            ORDER BY total_amount DESC
            LIMIT 10
        """)

        assert result.is_valid
        assert len(result.tables) == 2
        assert "c" in result.columns_selected
        assert "c" in result.columns_filtered
        assert "c" in result.columns_grouped

    def test_parse_subquery(self, parser: QueryParser):
        """Test parsing a query with subquery."""
        result = parser.parse("""
            SELECT * FROM (
                SELECT customer_id, SUM(amount) as total
                FROM `project.dataset.orders`
                GROUP BY customer_id
            ) WHERE total > 1000
        """)

        assert result.is_valid
        assert "project.dataset.orders" in result.tables

    def test_parse_invalid_sql(self, parser: QueryParser):
        """Test parsing invalid SQL returns error."""
        result = parser.parse("SELECT * FROM")

        assert not result.is_valid
        assert result.error is not None

    def test_parse_empty_query(self, parser: QueryParser):
        """Test parsing empty query."""
        result = parser.parse("")

        assert not result.is_valid
        assert result.error == "Empty query text"

    def test_parse_cte_query(self, parser: QueryParser):
        """Test parsing a CTE (Common Table Expression) query."""
        result = parser.parse("""
            WITH customer_totals AS (
                SELECT customer_id, SUM(amount) as total
                FROM `project.dataset.orders`
                GROUP BY customer_id
            )
            SELECT c.name, ct.total
            FROM `project.dataset.customers` c
            JOIN customer_totals ct ON c.id = ct.customer_id
        """)

        assert result.is_valid
        # Both tables should be detected
        assert "project.dataset.orders" in result.tables
        assert "project.dataset.customers" in result.tables


class TestTableAliasResolver:
    """Test table alias resolution."""

    @pytest.fixture
    def resolver(self) -> TableAliasResolver:
        return TableAliasResolver()

    def test_resolve_simple_alias(self, resolver: TableAliasResolver):
        """Test resolving a simple table alias."""
        aliases = resolver.resolve_aliases("""
            SELECT c.name FROM `project.dataset.customers` c
        """)

        assert "c" in aliases
        assert aliases["c"] == "project.dataset.customers"

    def test_resolve_multiple_aliases(self, resolver: TableAliasResolver):
        """Test resolving multiple table aliases."""
        aliases = resolver.resolve_aliases("""
            SELECT c.name, o.amount
            FROM `project.dataset.customers` c
            JOIN `project.dataset.orders` o ON c.id = o.customer_id
        """)

        assert "c" in aliases
        assert "o" in aliases
        assert aliases["c"] == "project.dataset.customers"
        assert aliases["o"] == "project.dataset.orders"

    def test_resolve_no_alias(self, resolver: TableAliasResolver):
        """Test handling tables without aliases."""
        aliases = resolver.resolve_aliases("""
            SELECT name FROM `project.dataset.customers`
        """)

        assert "customers" in aliases


class TestStatsAggregator:
    """Test statistics aggregation."""

    @pytest.fixture
    def config(self) -> UsageExtractionConfig:
        return UsageExtractionConfig(
            min_query_count=1,
            min_co_occurrence=1,
            parse_query_text=True,
            extract_column_usage=True,
            create_co_occurrence_relationships=True
        )

    @pytest.fixture
    def aggregator(self, config: UsageExtractionConfig) -> StatsAggregator:
        return StatsAggregator(config)

    def _create_log_entry(
        self,
        tables: List[str],
        query: str = None,
        user: str = "user@example.com",
        statement_type: str = "SELECT",
        bytes_processed: int = 1000000,
        slot_ms: int = 5000
    ) -> Dict[str, Any]:
        """Helper to create a mock query log entry."""
        referenced_tables = []
        for t in tables:
            parts = t.split(".")
            if len(parts) == 3:
                referenced_tables.append({
                    "project_id": parts[0],
                    "dataset_id": parts[1],
                    "table_id": parts[2]
                })

        now = datetime.utcnow()
        return {
            "job_id": f"job_{now.timestamp()}",
            "user_email": user,
            "query": query,
            "statement_type": statement_type,
            "creation_time": now,
            "end_time": now + timedelta(seconds=2),
            "total_bytes_processed": bytes_processed,
            "total_slot_ms": slot_ms,
            "referenced_tables": referenced_tables
        }

    def test_aggregate_single_query(self, aggregator: StatsAggregator):
        """Test aggregating a single query."""
        entry = self._create_log_entry(["proj.ds.customers"])
        aggregator.process_query_log(entry)

        stats = list(aggregator.get_table_stats())
        assert len(stats) == 1
        assert stats[0].table_id == "customers"
        assert stats[0].query_count == 1
        assert stats[0].unique_users == 1

    def test_aggregate_multiple_queries_same_table(self, aggregator: StatsAggregator):
        """Test aggregating multiple queries to same table."""
        for i in range(5):
            entry = self._create_log_entry(
                ["proj.ds.customers"],
                user=f"user{i}@example.com"
            )
            aggregator.process_query_log(entry)

        stats = list(aggregator.get_table_stats())
        assert len(stats) == 1
        assert stats[0].query_count == 5
        assert stats[0].unique_users == 5

    def test_aggregate_statement_types(self, aggregator: StatsAggregator):
        """Test statement type breakdown."""
        # Add SELECT queries
        for _ in range(10):
            aggregator.process_query_log(
                self._create_log_entry(["proj.ds.customers"], statement_type="SELECT")
            )
        # Add INSERT queries
        for _ in range(3):
            aggregator.process_query_log(
                self._create_log_entry(["proj.ds.customers"], statement_type="INSERT")
            )

        stats = list(aggregator.get_table_stats())
        assert stats[0].select_count == 10
        assert stats[0].insert_count == 3
        assert stats[0].query_count == 13

    def test_aggregate_co_occurrence(self, aggregator: StatsAggregator):
        """Test co-occurrence detection."""
        # Query with two tables
        entry = self._create_log_entry(["proj.ds.customers", "proj.ds.orders"])
        aggregator.process_query_log(entry)

        co_occs = list(aggregator.get_co_occurrences())
        assert len(co_occs) == 1
        assert co_occs[0].co_occurrence_count == 1

    def test_aggregate_co_occurrence_multiple(self, aggregator: StatsAggregator):
        """Test multiple co-occurrences."""
        for _ in range(15):
            entry = self._create_log_entry(["proj.ds.customers", "proj.ds.orders"])
            aggregator.process_query_log(entry)

        co_occs = list(aggregator.get_co_occurrences())
        assert len(co_occs) == 1
        assert co_occs[0].co_occurrence_count == 15

    def test_aggregate_user_types(self, aggregator: StatsAggregator):
        """Test user type classification."""
        # Interactive user
        aggregator.process_query_log(
            self._create_log_entry(["proj.ds.t"], user="user@example.com")
        )
        # Service account
        aggregator.process_query_log(
            self._create_log_entry(["proj.ds.t"], user="sa@proj.iam.gserviceaccount.com")
        )
        # Scheduled query
        aggregator.process_query_log(
            self._create_log_entry(["proj.ds.t"], user="scheduled-query@example.com")
        )

        stats = list(aggregator.get_table_stats())
        assert stats[0].interactive_query_count == 1
        assert stats[0].service_query_count == 1
        assert stats[0].scheduled_query_count == 1

    def test_min_query_count_filter(self, aggregator: StatsAggregator):
        """Test filtering by minimum query count."""
        # Reset with higher threshold
        aggregator.config.min_query_count = 5

        # Add 3 queries (below threshold)
        for _ in range(3):
            aggregator.process_query_log(
                self._create_log_entry(["proj.ds.customers"])
            )

        stats = list(aggregator.get_table_stats())
        assert len(stats) == 0  # Should be filtered out

        # Add more to exceed threshold
        for _ in range(5):
            aggregator.process_query_log(
                self._create_log_entry(["proj.ds.customers"])
            )

        stats = list(aggregator.get_table_stats())
        assert len(stats) == 1
        assert stats[0].query_count == 8


class TestMockQueryLogReader:
    """Test mock query log reader."""

    def test_mock_reader_returns_data(self):
        """Test mock reader yields provided data."""
        mock_data = [
            {
                "job_id": "job1",
                "referenced_tables": [
                    {"project_id": "p", "dataset_id": "d", "table_id": "t1"}
                ],
                "creation_time": datetime.utcnow()
            },
            {
                "job_id": "job2",
                "referenced_tables": [
                    {"project_id": "p", "dataset_id": "d", "table_id": "t2"}
                ],
                "creation_time": datetime.utcnow()
            }
        ]

        reader = MockQueryLogReader(mock_data=mock_data)
        entries = list(reader.read_query_logs())

        assert len(entries) == 2
        assert entries[0]["job_id"] == "job1"

    def test_mock_reader_permission_tier(self):
        """Test mock reader always returns ADVANCED tier."""
        reader = MockQueryLogReader()
        assert reader.detect_permission_tier() == PermissionTier.ADVANCED


class TestBigQueryUsageExtractor:
    """Test the main extractor plugin."""

    @pytest.fixture
    def mock_data(self) -> List[Dict[str, Any]]:
        """Create mock query log data."""
        now = datetime.utcnow()
        return [
            {
                "job_id": "job1",
                "user_email": "user1@example.com",
                "query": "SELECT id, name FROM `proj.ds.customers`",
                "statement_type": "SELECT",
                "creation_time": now,
                "end_time": now + timedelta(seconds=1),
                "total_bytes_processed": 1000000,
                "total_slot_ms": 5000,
                "referenced_tables": [
                    {"project_id": "proj", "dataset_id": "ds", "table_id": "customers"}
                ]
            },
            {
                "job_id": "job2",
                "user_email": "user2@example.com",
                "query": "SELECT c.id, o.amount FROM `proj.ds.customers` c JOIN `proj.ds.orders` o ON c.id = o.customer_id",
                "statement_type": "SELECT",
                "creation_time": now,
                "end_time": now + timedelta(seconds=2),
                "total_bytes_processed": 5000000,
                "total_slot_ms": 10000,
                "referenced_tables": [
                    {"project_id": "proj", "dataset_id": "ds", "table_id": "customers"},
                    {"project_id": "proj", "dataset_id": "ds", "table_id": "orders"}
                ]
            }
        ]

    def test_extractor_with_mock_data(self, mock_data):
        """Test extractor with mock data."""
        config = BigQueryUsageConfig(
            project_id="proj",
            use_mock_data=True,
            min_query_count=1,
            min_co_occurrence=1,
        )
        config.mock_data = mock_data
        extractor = BigQueryUsageExtractor(config)

        results = list(extractor.extract())
        assert len(results) > 0

        # Check entities were created
        all_entities = []
        all_relationships = []
        for result in results:
            all_entities.extend(result.entities)
            all_relationships.extend(result.relationships)

        # Should have table usage stats
        table_stats = [e for e in all_entities if e.type == "table_usage_stats"]
        assert len(table_stats) == 2  # customers and orders

        # Should have QUERIED_TOGETHER relationship
        co_occurrence_rels = [
            r for r in all_relationships if r.type == "QUERIED_TOGETHER"
        ]
        assert len(co_occurrence_rels) >= 1

    def test_extractor_metadata(self, mock_data):
        """Test extractor metadata."""
        config = BigQueryUsageConfig(
            project_id="proj",
            use_mock_data=True,
            mock_data=mock_data,
        )
        extractor = BigQueryUsageExtractor(config)

        metadata = extractor.get_metadata()
        assert metadata.name == "BigQueryUsageExtractor"
        assert metadata.version == "1.0.0"
        assert "table_usage_stats" in metadata.entity_types

    def test_extractor_validate_config_mock(self):
        """Test config validation with mock mode."""
        config = BigQueryUsageConfig(use_mock_data=True)
        extractor = BigQueryUsageExtractor(config)

        assert extractor.validate_config() is True


class TestUsageExtractionConfig:
    """Test configuration validation."""

    def test_default_config(self):
        """Test default configuration values."""
        config = UsageExtractionConfig()

        assert config.window_days == 30
        assert config.min_query_count == 5
        assert config.sample_rate == 1.0
        assert config.parse_query_text is True

    def test_config_validation(self):
        """Test configuration validation."""
        # Valid config
        config = UsageExtractionConfig(
            window_days=60,
            min_query_count=10,
            sample_rate=0.5
        )
        assert config.window_days == 60

        # Invalid sample rate
        with pytest.raises(ValueError):
            UsageExtractionConfig(sample_rate=1.5)

        # Invalid window days
        with pytest.raises(ValueError):
            UsageExtractionConfig(window_days=0)


class TestTableUsageStatsModel:
    """Test TableUsageStats model."""

    def test_fqn_property(self):
        """Test FQN property."""
        now = datetime.utcnow()
        stats = TableUsageStats(
            project_id="proj",
            dataset_id="ds",
            table_id="customers",
            query_count=100,
            unique_users=10,
            window_start=now,
            window_end=now
        )

        assert stats.fqn == "proj.ds.customers"

    def test_read_write_ratio(self):
        """Test read/write ratio calculation."""
        now = datetime.utcnow()

        # All reads
        stats = TableUsageStats(
            project_id="p", dataset_id="d", table_id="t",
            select_count=100, insert_count=0, update_count=0, delete_count=0,
            window_start=now, window_end=now
        )
        assert stats.read_write_ratio == float('inf')

        # Mixed
        stats = TableUsageStats(
            project_id="p", dataset_id="d", table_id="t",
            select_count=100, insert_count=20, update_count=5, delete_count=0,
            window_start=now, window_end=now
        )
        assert stats.read_write_ratio == 4.0  # 100 / 25


class TestColumnUsageStatsModel:
    """Test ColumnUsageStats model."""

    def test_total_usage(self):
        """Test total usage calculation."""
        now = datetime.utcnow()
        stats = ColumnUsageStats(
            project_id="p", dataset_id="d", table_id="t",
            column_name="id",
            select_count=50, filter_count=30, join_count=20,
            group_by_count=5, order_by_count=3,
            window_start=now, window_end=now
        )

        assert stats.total_usage == 108


class TestTableCoOccurrenceModel:
    """Test TableCoOccurrence model."""

    def test_join_ratio(self):
        """Test join ratio calculation."""
        now = datetime.utcnow()

        co_occ = TableCoOccurrence(
            table1_fqn="p.d.t1",
            table2_fqn="p.d.t2",
            co_occurrence_count=100,
            join_count=80,
            confidence=0.5,
            window_start=now,
            window_end=now
        )

        assert co_occ.join_ratio == 0.8


class TestJoinInfo:
    """Test JoinInfo dataclass and backward compatibility."""

    def test_join_info_creation(self):
        """Test creating a JoinInfo with join type."""
        info = JoinInfo(
            left_table="c",
            left_column="id",
            right_table="o",
            right_column="customer_id",
            join_type="LEFT",
        )
        assert info.left_table == "c"
        assert info.join_type == "LEFT"

    def test_join_info_tuple_unpacking(self):
        """Test JoinInfo can be unpacked as (t1, c1, t2, c2)."""
        info = JoinInfo("c", "id", "o", "customer_id", "INNER")
        t1, c1, t2, c2 = info
        assert t1 == "c"
        assert c1 == "id"
        assert t2 == "o"
        assert c2 == "customer_id"

    def test_join_info_default_type(self):
        """Test default join type is INNER."""
        info = JoinInfo("a", "x", "b", "y")
        assert info.join_type == "INNER"


class TestJoinTypeExtraction:
    """Test join type extraction from SQL."""

    @pytest.fixture
    def parser(self) -> QueryParser:
        return QueryParser(dialect="bigquery")

    def test_extract_inner_join(self, parser: QueryParser):
        """Test INNER JOIN type detection."""
        result = parser.parse("""
            SELECT c.name, o.amount
            FROM `proj.ds.customers` c
            INNER JOIN `proj.ds.orders` o ON c.id = o.customer_id
        """)
        assert result.is_valid
        assert len(result.columns_joined) >= 1
        assert result.columns_joined[0].join_type == "INNER"

    def test_extract_left_join(self, parser: QueryParser):
        """Test LEFT JOIN type detection."""
        result = parser.parse("""
            SELECT c.name, o.amount
            FROM `proj.ds.customers` c
            LEFT JOIN `proj.ds.orders` o ON c.id = o.customer_id
        """)
        assert result.is_valid
        assert len(result.columns_joined) >= 1
        assert result.columns_joined[0].join_type == "LEFT"

    def test_extract_right_join(self, parser: QueryParser):
        """Test RIGHT JOIN type detection."""
        result = parser.parse("""
            SELECT c.name, o.amount
            FROM `proj.ds.customers` c
            RIGHT JOIN `proj.ds.orders` o ON c.id = o.customer_id
        """)
        assert result.is_valid
        assert len(result.columns_joined) >= 1
        assert result.columns_joined[0].join_type == "RIGHT"

    def test_extract_full_join(self, parser: QueryParser):
        """Test FULL OUTER JOIN type detection."""
        result = parser.parse("""
            SELECT a.id, b.id
            FROM `proj.ds.table_a` a
            FULL OUTER JOIN `proj.ds.table_b` b ON a.key = b.key
        """)
        assert result.is_valid
        assert len(result.columns_joined) >= 1
        assert result.columns_joined[0].join_type == "FULL"

    def test_extract_plain_join_defaults_inner(self, parser: QueryParser):
        """Test plain JOIN (no qualifier) defaults to INNER."""
        result = parser.parse("""
            SELECT c.name, o.amount
            FROM `proj.ds.customers` c
            JOIN `proj.ds.orders` o ON c.id = o.customer_id
        """)
        assert result.is_valid
        assert len(result.columns_joined) >= 1
        assert result.columns_joined[0].join_type == "INNER"

    def test_multiple_joins_different_types(self, parser: QueryParser):
        """Test multiple joins with different types in one query."""
        result = parser.parse("""
            SELECT c.name, o.amount, p.name as product
            FROM `proj.ds.customers` c
            INNER JOIN `proj.ds.orders` o ON c.id = o.customer_id
            LEFT JOIN `proj.ds.products` p ON o.product_id = p.id
        """)
        assert result.is_valid
        assert len(result.columns_joined) >= 2

        join_types = {j.join_type for j in result.columns_joined}
        assert "INNER" in join_types
        assert "LEFT" in join_types


class TestJoinPathAccumulation:
    """Test join path accumulation in aggregator."""

    @pytest.fixture
    def config(self) -> UsageExtractionConfig:
        return UsageExtractionConfig(
            min_query_count=1,
            min_co_occurrence=1,
            min_join_frequency=1,
            parse_query_text=True,
            extract_column_usage=True,
            create_co_occurrence_relationships=True,
            create_join_path_relationships=True,
        )

    @pytest.fixture
    def aggregator(self, config: UsageExtractionConfig) -> StatsAggregator:
        return StatsAggregator(config)

    def _create_join_log_entry(
        self,
        query: str,
        tables: list,
        user: str = "user@example.com",
    ) -> Dict[str, Any]:
        now = datetime.utcnow()
        referenced_tables = []
        for t in tables:
            parts = t.split(".")
            if len(parts) == 3:
                referenced_tables.append({
                    "project_id": parts[0],
                    "dataset_id": parts[1],
                    "table_id": parts[2],
                })
        return {
            "job_id": f"job_{id(query)}",
            "user_email": user,
            "query": query,
            "statement_type": "SELECT",
            "creation_time": now,
            "end_time": now + timedelta(seconds=1),
            "total_bytes_processed": 1000,
            "total_slot_ms": 500,
            "referenced_tables": referenced_tables,
        }

    def test_join_paths_accumulated(self, aggregator: StatsAggregator):
        """Test that join column pairs are accumulated."""
        entry = self._create_join_log_entry(
            query="SELECT c.name FROM `proj.ds.customers` c JOIN `proj.ds.orders` o ON c.id = o.customer_id",
            tables=["proj.ds.customers", "proj.ds.orders"],
        )
        aggregator.process_query_log(entry)

        paths = list(aggregator.get_join_paths())
        assert len(paths) == 1
        assert paths[0].frequency == 1

        # Check column FQNs are resolved (not aliases)
        fqns = {paths[0].source_column_fqn, paths[0].target_column_fqn}
        assert "proj.ds.customers.id" in fqns or "proj.ds.orders.customer_id" in fqns

    def test_join_paths_frequency_aggregation(self, aggregator: StatsAggregator):
        """Test same join across multiple queries aggregates frequency."""
        query = "SELECT c.name FROM `proj.ds.customers` c JOIN `proj.ds.orders` o ON c.id = o.customer_id"
        tables = ["proj.ds.customers", "proj.ds.orders"]

        for _ in range(5):
            entry = self._create_join_log_entry(query=query, tables=tables)
            aggregator.process_query_log(entry)

        paths = list(aggregator.get_join_paths())
        assert len(paths) == 1
        assert paths[0].frequency == 5

    def test_join_paths_min_frequency_filter(self, aggregator: StatsAggregator):
        """Test join paths below min_join_frequency are filtered."""
        aggregator.config.min_join_frequency = 3

        query = "SELECT c.name FROM `proj.ds.customers` c JOIN `proj.ds.orders` o ON c.id = o.customer_id"
        tables = ["proj.ds.customers", "proj.ds.orders"]

        # Only 2 queries (below threshold of 3)
        for _ in range(2):
            entry = self._create_join_log_entry(query=query, tables=tables)
            aggregator.process_query_log(entry)

        paths = list(aggregator.get_join_paths())
        assert len(paths) == 0

        # Add one more to hit threshold
        entry = self._create_join_log_entry(query=query, tables=tables)
        aggregator.process_query_log(entry)

        paths = list(aggregator.get_join_paths())
        assert len(paths) == 1
        assert paths[0].frequency == 3

    def test_join_paths_track_join_types(self, aggregator: StatsAggregator):
        """Test that join types are tracked per path."""
        tables = ["proj.ds.customers", "proj.ds.orders"]

        # 3 INNER joins
        for _ in range(3):
            entry = self._create_join_log_entry(
                query="SELECT c.name FROM `proj.ds.customers` c JOIN `proj.ds.orders` o ON c.id = o.customer_id",
                tables=tables,
            )
            aggregator.process_query_log(entry)

        # 2 LEFT joins (same columns)
        for _ in range(2):
            entry = self._create_join_log_entry(
                query="SELECT c.name FROM `proj.ds.customers` c LEFT JOIN `proj.ds.orders` o ON c.id = o.customer_id",
                tables=tables,
            )
            aggregator.process_query_log(entry)

        paths = list(aggregator.get_join_paths())
        assert len(paths) == 1
        assert paths[0].frequency == 5
        assert paths[0].join_types.get("INNER", 0) == 3
        assert paths[0].join_types.get("LEFT", 0) == 2

    def test_co_occurrence_common_join_columns_populated(self, aggregator: StatsAggregator):
        """Test that common_join_columns is populated on co-occurrences."""
        query = "SELECT c.name FROM `proj.ds.customers` c JOIN `proj.ds.orders` o ON c.id = o.customer_id"
        tables = ["proj.ds.customers", "proj.ds.orders"]

        for _ in range(3):
            entry = self._create_join_log_entry(query=query, tables=tables)
            aggregator.process_query_log(entry)

        co_occs = list(aggregator.get_co_occurrences())
        assert len(co_occs) == 1
        assert len(co_occs[0].common_join_columns) >= 1

        # Check structure of common_join_columns
        col_info = co_occs[0].common_join_columns[0]
        assert "source_column" in col_info
        assert "target_column" in col_info
        assert "count" in col_info
        assert col_info["count"] == "3"


class TestJoinPathStatsModel:
    """Test JoinPathStats model."""

    def test_primary_join_type(self):
        """Test primary_join_type returns most frequent."""
        now = datetime.utcnow()
        stats = JoinPathStats(
            source_column_fqn="p.d.t1.col1",
            target_column_fqn="p.d.t2.col2",
            frequency=10,
            join_types={"INNER": 7, "LEFT": 3},
            first_seen=now,
            last_seen=now,
            confidence=0.8,
        )
        assert stats.primary_join_type == "INNER"

    def test_primary_join_type_empty(self):
        """Test primary_join_type defaults to INNER when empty."""
        now = datetime.utcnow()
        stats = JoinPathStats(
            source_column_fqn="p.d.t1.col1",
            target_column_fqn="p.d.t2.col2",
            frequency=0,
            first_seen=now,
            last_seen=now,
        )
        assert stats.primary_join_type == "INNER"


class TestExtractorJoinedOnRelationships:
    """Test that the extractor yields JOINED_ON relationships."""

    def test_extractor_yields_joined_on(self):
        """Test extractor generates JOINED_ON relationships from joins."""
        now = datetime.utcnow()
        mock_data = []
        # Create enough queries with joins to exceed thresholds
        for i in range(5):
            mock_data.append({
                "job_id": f"job_{i}",
                "user_email": "user@example.com",
                "query": "SELECT c.name, o.amount FROM `proj.ds.customers` c JOIN `proj.ds.orders` o ON c.id = o.customer_id",
                "statement_type": "SELECT",
                "creation_time": now + timedelta(seconds=i),
                "end_time": now + timedelta(seconds=i + 1),
                "total_bytes_processed": 1000,
                "total_slot_ms": 500,
                "referenced_tables": [
                    {"project_id": "proj", "dataset_id": "ds", "table_id": "customers"},
                    {"project_id": "proj", "dataset_id": "ds", "table_id": "orders"},
                ],
            })

        config = BigQueryUsageConfig(
            project_id="proj",
            use_mock_data=True,
            min_query_count=1,
            min_co_occurrence=1,
            min_join_frequency=1,
            create_join_path_relationships=True,
        )

        config.mock_data = mock_data
        extractor = BigQueryUsageExtractor(config)

        results = list(extractor.extract())
        all_rels = []
        for result in results:
            all_rels.extend(result.relationships)

        joined_on_rels = [r for r in all_rels if r.type == "JOINED_ON"]
        assert len(joined_on_rels) >= 1

        # Verify properties
        rel = joined_on_rels[0]
        assert rel.properties["frequency"] == 5
        assert rel.properties["discovery_source"] == "query_history"
        assert rel.confidence > 0

    def test_extractor_joined_on_disabled(self):
        """Test JOINED_ON not generated when disabled."""
        now = datetime.utcnow()
        mock_data = [{
            "job_id": "job_1",
            "user_email": "user@example.com",
            "query": "SELECT c.name FROM `proj.ds.customers` c JOIN `proj.ds.orders` o ON c.id = o.customer_id",
            "statement_type": "SELECT",
            "creation_time": now,
            "end_time": now + timedelta(seconds=1),
            "total_bytes_processed": 1000,
            "total_slot_ms": 500,
            "referenced_tables": [
                {"project_id": "proj", "dataset_id": "ds", "table_id": "customers"},
                {"project_id": "proj", "dataset_id": "ds", "table_id": "orders"},
            ],
        }]

        config = BigQueryUsageConfig(
            project_id="proj",
            use_mock_data=True,
            min_query_count=1,
            min_co_occurrence=1,
            create_join_path_relationships=False,
        )

        config.mock_data = mock_data
        extractor = BigQueryUsageExtractor(config)
        results = list(extractor.extract())

        all_rels = []
        for result in results:
            all_rels.extend(result.relationships)

        joined_on_rels = [r for r in all_rels if r.type == "JOINED_ON"]
        assert len(joined_on_rels) == 0
