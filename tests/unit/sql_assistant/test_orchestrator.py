"""
Unit tests for the SQL Assistant Orchestrator.

Tests the main orchestration service that coordinates all analysis components.
"""

import pytest
from unittest.mock import AsyncMock, MagicMock

from nl2sql_service.api.services.sql_assistant.orchestrator import (
    SqlAssistantOrchestrator,
)
from nl2sql_service.api.services.sql_assistant.sql_parser import SqlParserService
from nl2sql_service.api.models.sql_assistant.requests import (
    SqlAssistantRequest,
    SqlAssistantOptions,
)
from nl2sql_service.api.models.sql_assistant.common import (
    AnalysisComponent,
    SqlDialect,
    UserRole,
)
from nl2sql_service.api.models.sql_assistant.responses import (
    SqlAnalysisResult,
    DetectedTable,
    DetectedColumn,
    TableSuggestion,
    JoinSuggestion,
    SecurityWarning,
    PerformanceWarning,
    Disambiguation,
)


@pytest.fixture
def mock_sql_parser():
    """Create a mock SQL parser service."""
    parser = MagicMock(spec=SqlParserService)
    parser.parse = AsyncMock(
        return_value=SqlAnalysisResult(
            detected_tables=[
                DetectedTable(name="orders", alias="o"),
                DetectedTable(name="customers", alias="c"),
            ],
            detected_columns=[
                DetectedColumn(name="id", table_ref="o", resolved_table="orders"),
                DetectedColumn(name="name", table_ref="c", resolved_table="customers"),
            ],
            incomplete_clauses=[],
            ambiguous_terms=["revenue"],
            syntax_errors=[],
            is_valid=True,
        )
    )
    return parser


@pytest.fixture
def mock_table_scorer():
    """Create a mock table scorer service."""
    scorer = MagicMock()
    scorer.suggest = AsyncMock(
        return_value=[
            TableSuggestion(
                table_id="t1",
                table_name="orders",
                fully_qualified_name="analytics.orders",
                confidence=95,
                reasons=["Exact name match"],
            ),
        ]
    )
    return scorer


@pytest.fixture
def mock_join_finder():
    """Create a mock join finder service."""
    finder = MagicMock()
    finder.find_joins = AsyncMock(return_value=[])
    return finder


@pytest.fixture
def mock_security_checker():
    """Create a mock security checker service."""
    checker = MagicMock()
    checker.check = AsyncMock(return_value=[])
    return checker


@pytest.fixture
def mock_perf_analyzer():
    """Create a mock performance analyzer service."""
    analyzer = MagicMock()
    analyzer.analyze = AsyncMock(return_value=[])
    return analyzer


@pytest.fixture
def mock_disambiguator():
    """Create a mock disambiguator service."""
    disambiguator = MagicMock()
    disambiguator.disambiguate_all = AsyncMock(return_value=[])
    return disambiguator


@pytest.fixture
def orchestrator(
    mock_sql_parser,
    mock_table_scorer,
    mock_join_finder,
    mock_security_checker,
    mock_perf_analyzer,
    mock_disambiguator,
):
    """Create an orchestrator with mock services."""
    return SqlAssistantOrchestrator(
        sql_parser=mock_sql_parser,
        table_scorer=mock_table_scorer,
        join_finder=mock_join_finder,
        security_checker=mock_security_checker,
        perf_analyzer=mock_perf_analyzer,
        disambiguator=mock_disambiguator,
    )


class TestSqlAssistantOrchestrator:
    """Tests for the main orchestrator."""

    @pytest.mark.asyncio
    async def test_analyze_returns_response(self, orchestrator):
        """Test that analyze returns a proper response."""
        request = SqlAssistantRequest(
            sql="SELECT * FROM orders",
            include=[AnalysisComponent.TABLES],
        )

        response = await orchestrator.analyze(request)

        assert response is not None
        assert response.request_id.startswith("req_")
        assert response.processing_time_ms >= 0
        assert response.sql_analysis is not None

    @pytest.mark.asyncio
    async def test_analyze_includes_sql_analysis(self, orchestrator, mock_sql_parser):
        """Test that SQL analysis is always included."""
        request = SqlAssistantRequest(
            sql="SELECT * FROM orders o JOIN customers c ON",
            include=[],  # Empty include
        )

        response = await orchestrator.analyze(request)

        # SQL parsing should always be called
        mock_sql_parser.parse.assert_called_once()
        assert response.sql_analysis is not None
        assert len(response.sql_analysis.detected_tables) == 2

    @pytest.mark.asyncio
    async def test_analyze_calls_table_scorer_when_included(
        self, orchestrator, mock_table_scorer
    ):
        """Test that table scorer is called when included."""
        request = SqlAssistantRequest(
            sql="SELECT * FROM orders",
            include=[AnalysisComponent.TABLES],
        )

        response = await orchestrator.analyze(request)

        mock_table_scorer.suggest.assert_called_once()
        assert response.table_suggestions is not None

    @pytest.mark.asyncio
    async def test_analyze_calls_join_finder_when_included(
        self, orchestrator, mock_join_finder
    ):
        """Test that join finder is called when included."""
        request = SqlAssistantRequest(
            sql="SELECT * FROM orders",
            include=[AnalysisComponent.JOINS],
        )

        response = await orchestrator.analyze(request)

        mock_join_finder.find_joins.assert_called_once()
        assert response.join_suggestions is not None

    @pytest.mark.asyncio
    async def test_analyze_calls_security_checker_when_included(
        self, orchestrator, mock_security_checker
    ):
        """Test that security checker is called when included."""
        request = SqlAssistantRequest(
            sql="SELECT email FROM customers",
            include=[AnalysisComponent.SECURITY],
        )

        response = await orchestrator.analyze(request)

        mock_security_checker.check.assert_called_once()
        assert response.security_warnings is not None

    @pytest.mark.asyncio
    async def test_analyze_calls_perf_analyzer_when_included(
        self, orchestrator, mock_perf_analyzer
    ):
        """Test that performance analyzer is called when included."""
        request = SqlAssistantRequest(
            sql="SELECT * FROM orders",
            include=[AnalysisComponent.PERFORMANCE],
        )

        response = await orchestrator.analyze(request)

        mock_perf_analyzer.analyze.assert_called_once()
        assert response.performance_warnings is not None

    @pytest.mark.asyncio
    async def test_analyze_calls_disambiguator_when_included(
        self, orchestrator, mock_disambiguator
    ):
        """Test that disambiguator is called when included."""
        request = SqlAssistantRequest(
            sql="SELECT revenue FROM orders",
            include=[AnalysisComponent.DISAMBIGUATION],
        )

        response = await orchestrator.analyze(request)

        mock_disambiguator.disambiguate_all.assert_called_once()
        assert response.disambiguations is not None

    @pytest.mark.asyncio
    async def test_analyze_passes_role_to_services(
        self, orchestrator, mock_table_scorer, mock_disambiguator
    ):
        """Test that user role is passed to services."""
        request = SqlAssistantRequest(
            sql="SELECT * FROM orders",
            role=UserRole.SALES,
            include=[AnalysisComponent.TABLES, AnalysisComponent.DISAMBIGUATION],
        )

        await orchestrator.analyze(request)

        # Table scorer should receive the role
        call_args = mock_table_scorer.suggest.call_args
        assert call_args.kwargs.get("role") == UserRole.SALES

    @pytest.mark.asyncio
    async def test_analyze_runs_components_in_parallel(self, orchestrator):
        """Test that analysis components run in parallel."""
        request = SqlAssistantRequest(
            sql="SELECT * FROM orders",
            include=[
                AnalysisComponent.TABLES,
                AnalysisComponent.JOINS,
                AnalysisComponent.SECURITY,
                AnalysisComponent.PERFORMANCE,
                AnalysisComponent.DISAMBIGUATION,
            ],
        )

        response = await orchestrator.analyze(request)

        # All components should have been called
        assert response.table_suggestions is not None
        assert response.join_suggestions is not None
        assert response.security_warnings is not None
        assert response.performance_warnings is not None
        assert response.disambiguations is not None

    @pytest.mark.asyncio
    async def test_analyze_handles_component_errors(self, orchestrator, mock_table_scorer):
        """Test that errors in one component don't crash the analysis."""
        mock_table_scorer.suggest = AsyncMock(side_effect=Exception("Table scorer error"))

        request = SqlAssistantRequest(
            sql="SELECT * FROM orders",
            include=[AnalysisComponent.TABLES, AnalysisComponent.SECURITY],
        )

        # Should not raise
        response = await orchestrator.analyze(request)

        # Should still return a response with other components
        assert response is not None
        assert response.table_suggestions is None  # Failed component
        assert response.security_warnings is not None  # Successful component


class TestOrchestratorConvenienceMethods:
    """Tests for the orchestrator's convenience methods."""

    @pytest.fixture
    def orchestrator(self):
        """Create a simple orchestrator with default services."""
        return SqlAssistantOrchestrator()

    @pytest.mark.asyncio
    async def test_analyze_sql_only(self, orchestrator):
        """Test the SQL-only analysis method."""
        result = await orchestrator.analyze_sql_only(
            sql="SELECT * FROM users",
            dialect="bigquery",
        )

        assert result is not None
        assert len(result.detected_tables) > 0

    @pytest.mark.asyncio
    async def test_suggest_tables(self, orchestrator):
        """Test the table suggestions method."""
        result = await orchestrator.suggest_tables(
            sql_fragment="SELECT * FROM orders",
            role="SALES",
            limit=5,
        )

        assert isinstance(result, list)

    @pytest.mark.asyncio
    async def test_suggest_joins(self, orchestrator):
        """Test the join suggestions method."""
        result = await orchestrator.suggest_joins(
            tables=["orders", "customers"],
            sql_context="SELECT * FROM orders o JOIN customers c",
        )

        assert isinstance(result, list)

    @pytest.mark.asyncio
    async def test_analyze_security(self, orchestrator):
        """Test the security analysis method."""
        result = await orchestrator.analyze_security(
            sql="SELECT email FROM customers",
        )

        assert isinstance(result, list)

    @pytest.mark.asyncio
    async def test_analyze_performance(self, orchestrator):
        """Test the performance analysis method."""
        result = await orchestrator.analyze_performance(
            sql="SELECT * FROM orders",
        )

        assert isinstance(result, list)

    @pytest.mark.asyncio
    async def test_disambiguate(self, orchestrator):
        """Test the disambiguation method."""
        result = await orchestrator.disambiguate(
            term="revenue",
            role="SALES",
        )

        assert result is not None
        assert result.term == "revenue"
