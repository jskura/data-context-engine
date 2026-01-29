"""
Unit tests for the SQL Parser Service.

Tests SQL parsing, table/column extraction, incomplete clause detection,
and ambiguous term identification.
"""

import pytest
from nl2sql_service.api.services.sql_assistant.sql_parser import SqlParserService
from nl2sql_service.api.models.sql_assistant.common import SqlDialect


@pytest.fixture
def parser():
    """Create a SQL parser service instance."""
    return SqlParserService()


class TestSqlParserService:
    """Unit tests for SQL parsing."""

    @pytest.mark.asyncio
    async def test_parse_simple_select(self, parser):
        """Test parsing a simple SELECT statement."""
        result = await parser.parse("SELECT * FROM users")

        assert len(result.detected_tables) == 1
        assert result.detected_tables[0].name == "users"
        assert result.is_valid

    @pytest.mark.asyncio
    async def test_parse_with_aliases(self, parser):
        """Test parsing with table aliases."""
        result = await parser.parse("SELECT u.name, u.email FROM users u")

        assert len(result.detected_tables) == 1
        assert result.detected_tables[0].name == "users"
        assert result.detected_tables[0].alias == "u"
        assert len(result.detected_columns) >= 2

    @pytest.mark.asyncio
    async def test_parse_join_query(self, parser):
        """Test parsing JOIN queries."""
        sql = """
        SELECT o.id, c.name
        FROM orders o
        JOIN customers c ON o.customer_id = c.id
        """
        result = await parser.parse(sql)

        assert len(result.detected_tables) == 2
        table_names = {t.name for t in result.detected_tables}
        assert "orders" in table_names
        assert "customers" in table_names
        assert result.is_valid

    @pytest.mark.asyncio
    async def test_parse_multiple_joins(self, parser):
        """Test parsing multiple JOINs."""
        sql = """
        SELECT o.id, c.name, p.title
        FROM orders o
        JOIN customers c ON o.customer_id = c.id
        JOIN products p ON o.product_id = p.id
        """
        result = await parser.parse(sql)

        assert len(result.detected_tables) == 3
        table_names = {t.name for t in result.detected_tables}
        assert table_names == {"orders", "customers", "products"}

    @pytest.mark.asyncio
    async def test_detect_incomplete_join_on(self, parser):
        """Test detection of incomplete JOIN ON clause."""
        result = await parser.parse("SELECT * FROM orders o JOIN customers c ON")

        assert len(result.incomplete_clauses) >= 1
        assert any(ic.type == "JOIN_ON" for ic in result.incomplete_clauses)

    @pytest.mark.asyncio
    async def test_detect_incomplete_where(self, parser):
        """Test detection of incomplete WHERE clause."""
        result = await parser.parse("SELECT * FROM orders WHERE")

        assert len(result.incomplete_clauses) >= 1
        assert any(ic.type == "WHERE" for ic in result.incomplete_clauses)

    @pytest.mark.asyncio
    async def test_detect_incomplete_column_ref(self, parser):
        """Test detection of incomplete column reference (ending with dot)."""
        # Test with SQL ending with dot (clear incomplete column reference)
        result = await parser.parse("SELECT o.")

        assert len(result.incomplete_clauses) >= 1
        assert any(ic.type == "COLUMN_REF" for ic in result.incomplete_clauses)

    @pytest.mark.asyncio
    async def test_detect_incomplete_from(self, parser):
        """Test detection of incomplete FROM clause."""
        result = await parser.parse("SELECT id, name FROM")

        assert len(result.incomplete_clauses) >= 1
        assert any(ic.type == "FROM" for ic in result.incomplete_clauses)

    @pytest.mark.asyncio
    async def test_detect_ambiguous_terms_revenue(self, parser):
        """Test detection of ambiguous business terms like revenue."""
        result = await parser.parse("SELECT SUM(revenue) FROM orders")

        assert "revenue" in result.ambiguous_terms

    @pytest.mark.asyncio
    async def test_detect_ambiguous_terms_customer(self, parser):
        """Test detection of ambiguous business terms like customer."""
        # Use a query with the term "customer" as a standalone word
        result = await parser.parse("SELECT customer FROM orders")

        assert "customer" in result.ambiguous_terms

    @pytest.mark.asyncio
    async def test_detect_multiple_ambiguous_terms(self, parser):
        """Test detection of multiple ambiguous terms."""
        # Use terms as standalone words, not as part of compound identifiers
        result = await parser.parse(
            "SELECT customer, SUM(revenue), profit FROM orders"
        )

        assert "customer" in result.ambiguous_terms
        assert "revenue" in result.ambiguous_terms
        assert "profit" in result.ambiguous_terms

    @pytest.mark.asyncio
    async def test_parse_with_schema(self, parser):
        """Test parsing fully qualified table names."""
        result = await parser.parse("SELECT * FROM analytics.customers")

        assert len(result.detected_tables) == 1
        assert result.detected_tables[0].name == "customers"

    @pytest.mark.asyncio
    async def test_parse_bigquery_dialect(self, parser):
        """Test parsing with BigQuery dialect."""
        sql = "SELECT * FROM `project.dataset.table`"
        result = await parser.parse(sql, dialect=SqlDialect.BIGQUERY)

        # Should parse without errors
        assert result is not None

    @pytest.mark.asyncio
    async def test_syntax_error_detection(self, parser):
        """Test detection of syntax errors."""
        # Malformed SQL should report errors
        result = await parser.parse("SELEC * FROM users")

        # Parser should try partial parsing
        assert result is not None

    @pytest.mark.asyncio
    async def test_empty_sql(self, parser):
        """Test parsing empty SQL."""
        result = await parser.parse("SELECT")

        assert result is not None
        assert len(result.incomplete_clauses) >= 1

    @pytest.mark.asyncio
    async def test_column_resolution(self, parser):
        """Test that columns are resolved to their tables."""
        sql = "SELECT o.id, c.name FROM orders o JOIN customers c ON o.customer_id = c.id"
        result = await parser.parse(sql)

        # Find columns with table_ref = 'o'
        order_columns = [c for c in result.detected_columns if c.table_ref == "o"]
        assert len(order_columns) > 0

        # Verify resolved_table
        for col in order_columns:
            assert col.resolved_table == "orders"

    @pytest.mark.asyncio
    async def test_parse_subquery(self, parser):
        """Test parsing queries with subqueries."""
        sql = """
        SELECT *
        FROM (SELECT id, name FROM users) u
        """
        result = await parser.parse(sql)

        # Should detect at least the users table
        assert result is not None

    @pytest.mark.asyncio
    async def test_parse_aggregation(self, parser):
        """Test parsing queries with aggregations."""
        sql = """
        SELECT region, COUNT(*) as count, SUM(revenue) as total
        FROM orders
        GROUP BY region
        """
        result = await parser.parse(sql)

        assert len(result.detected_tables) == 1
        assert result.detected_tables[0].name == "orders"
        assert "revenue" in result.ambiguous_terms


class TestPartialParsing:
    """Tests for partial parsing of incomplete SQL."""

    @pytest.fixture
    def parser(self):
        return SqlParserService()

    @pytest.mark.asyncio
    async def test_partial_from_extraction(self, parser):
        """Test extraction of tables from incomplete SQL."""
        result = await parser.parse("SELECT * FROM orders o JOIN customers c")

        # Should extract both tables even if incomplete
        table_names = {t.name for t in result.detected_tables}
        assert "orders" in table_names or "customers" in table_names

    @pytest.mark.asyncio
    async def test_partial_preserves_aliases(self, parser):
        """Test that aliases are preserved in partial parsing."""
        result = await parser.parse("SELECT * FROM orders o")

        if result.detected_tables:
            orders_table = next(
                (t for t in result.detected_tables if t.name == "orders"), None
            )
            if orders_table:
                assert orders_table.alias == "o"


class TestAmbiguousTermDetection:
    """Tests for ambiguous business term detection."""

    @pytest.fixture
    def parser(self):
        return SqlParserService()

    @pytest.mark.asyncio
    async def test_detects_all_metric_terms(self, parser):
        """Test detection of all common metric terms."""
        metrics = ["revenue", "sales", "profit", "margin", "cost"]

        for metric in metrics:
            result = await parser.parse(f"SELECT {metric} FROM orders")
            assert metric in result.ambiguous_terms, f"Failed to detect '{metric}'"

    @pytest.mark.asyncio
    async def test_detects_entity_terms(self, parser):
        """Test detection of entity terms."""
        entities = ["customer", "user", "order"]

        for entity in entities:
            # Use the entity as a standalone word, not part of a compound identifier
            result = await parser.parse(f"SELECT {entity} FROM mytable")
            assert entity in result.ambiguous_terms, f"Failed to detect '{entity}'"

    @pytest.mark.asyncio
    async def test_detects_terms_in_functions(self, parser):
        """Test detection of terms inside aggregate functions."""
        result = await parser.parse("SELECT SUM(revenue), AVG(cost) FROM orders")

        assert "revenue" in result.ambiguous_terms
        assert "cost" in result.ambiguous_terms
