"""
SQL Assistant Orchestrator Service.

The main orchestration service that coordinates all SQL analysis components
and assembles the unified response.
"""

import asyncio
import time
import uuid
from typing import Optional, Dict, Any, List

from ...models.sql_assistant.requests import (
    SqlAssistantRequest,
    SqlAssistantOptions,
)
from ...models.sql_assistant.common import AnalysisComponent, UserRole
from ...models.sql_assistant.responses import (
    SqlAssistantResponse,
    SqlAnalysisResult,
    TableSuggestion,
    JoinSuggestion,
    SecurityWarning,
    PerformanceWarning,
    Disambiguation,
)
from .sql_parser import SqlParserService
from .table_scorer import TableScorerService
from .join_finder import JoinFinderService
from .security_checker import SecurityCheckerService
from .perf_analyzer import PerfAnalyzerService
from .disambiguator import DisambiguatorService
from .metric_suggester import MetricSuggesterService


class SqlAssistantOrchestrator:
    """Orchestrates SQL Assistant analysis components."""

    def __init__(
        self,
        sql_parser: Optional[SqlParserService] = None,
        table_scorer: Optional[TableScorerService] = None,
        join_finder: Optional[JoinFinderService] = None,
        security_checker: Optional[SecurityCheckerService] = None,
        perf_analyzer: Optional[PerfAnalyzerService] = None,
        disambiguator: Optional[DisambiguatorService] = None,
        metric_suggester: Optional[MetricSuggesterService] = None,
        logger=None,
    ):
        """
        Initialize the orchestrator with all analysis services.

        Args:
            sql_parser: Service for SQL parsing
            table_scorer: Service for table suggestions
            join_finder: Service for join suggestions
            security_checker: Service for security analysis
            perf_analyzer: Service for performance analysis
            disambiguator: Service for term disambiguation
            metric_suggester: Service for metric suggestions
            logger: Optional logger instance
        """
        self._sql_parser = sql_parser or SqlParserService()
        self._table_scorer = table_scorer or TableScorerService()
        self._join_finder = join_finder or JoinFinderService()
        self._security_checker = security_checker or SecurityCheckerService()
        self._perf_analyzer = perf_analyzer or PerfAnalyzerService()
        self._disambiguator = disambiguator or DisambiguatorService()
        self._metric_suggester = metric_suggester or MetricSuggesterService()
        self._logger = logger

    async def analyze(
        self,
        request: SqlAssistantRequest,
        session_role: Optional[str] = None,
    ) -> SqlAssistantResponse:
        """
        Perform comprehensive SQL analysis.

        Steps:
        1. Parse SQL (always required)
        2. Run requested analysis components in parallel
        3. Assemble and return response

        Args:
            request: The SQL Assistant request
            session_role: Optional role from session context

        Returns:
            Unified SQL Assistant response
        """
        start_time = time.time()
        request_id = f"req_{uuid.uuid4().hex[:12]}"

        # Step 1: Parse SQL (required for all other components)
        sql_analysis = await self._sql_parser.parse(
            sql=request.sql,
            dialect=request.dialect,
            cursor_position=request.cursor_position,
        )

        # Determine effective role (request > session > None)
        role: Optional[UserRole] = request.role
        if not role and session_role:
            try:
                role = UserRole(session_role)
            except ValueError:
                role = None

        # Step 2: Run analysis components in parallel based on 'include'
        tasks: Dict[str, Any] = {}

        if AnalysisComponent.TABLES in request.include:
            tasks["tables"] = self._table_scorer.suggest(
                sql_analysis=sql_analysis,
                role=role,
                options=request.options,
            )

        if AnalysisComponent.JOINS in request.include:
            tasks["joins"] = self._join_finder.find_joins(
                tables=sql_analysis.detected_tables,
                sql_context=request.sql,
                role=role,
            )

        if AnalysisComponent.SECURITY in request.include:
            tasks["security"] = self._security_checker.check(
                sql=request.sql,
                tables=sql_analysis.detected_tables,
            )

        if AnalysisComponent.PERFORMANCE in request.include:
            tasks["performance"] = self._perf_analyzer.analyze(
                sql=request.sql,
                tables=sql_analysis.detected_tables,
                options=request.options,
            )

        if AnalysisComponent.DISAMBIGUATION in request.include:
            tasks["disambiguation"] = self._disambiguator.disambiguate_all(
                terms=sql_analysis.ambiguous_terms,
                role=role,
                sql_context=request.sql,
                use_llm=request.options.use_llm_disambiguation,
            )

        if AnalysisComponent.METRICS in request.include:
            tasks["metrics"] = self._metric_suggester.suggest(
                sql_analysis=sql_analysis,
                role=role,
                options=request.options,
            )

        # Execute all tasks in parallel
        results: Dict[str, Any] = {}
        if tasks:
            task_keys = list(tasks.keys())
            task_coros = [tasks[key] for key in task_keys]

            task_results = await asyncio.gather(
                *task_coros,
                return_exceptions=True,
            )

            for key, result in zip(task_keys, task_results):
                if isinstance(result, Exception):
                    if self._logger:
                        self._logger.error(f"Error in {key} analysis: {result}")
                    results[key] = None
                else:
                    results[key] = result

        # Step 3: Assemble response
        processing_time_ms = int((time.time() - start_time) * 1000)

        return SqlAssistantResponse(
            request_id=request_id,
            processing_time_ms=processing_time_ms,
            sql_analysis=sql_analysis,
            table_suggestions=results.get("tables"),
            join_suggestions=results.get("joins"),
            security_warnings=results.get("security"),
            performance_warnings=results.get("performance"),
            disambiguations=results.get("disambiguation"),
            metric_suggestions=results.get("metrics"),
        )

    async def analyze_sql_only(
        self,
        sql: str,
        dialect: str = "bigquery",
        cursor_position: Optional[int] = None,
    ) -> SqlAnalysisResult:
        """
        Perform SQL parsing only.

        Args:
            sql: The SQL query to parse
            dialect: SQL dialect (default: bigquery)
            cursor_position: Optional cursor position

        Returns:
            SQL analysis result
        """
        from ...models.sql_assistant.common import SqlDialect

        try:
            sql_dialect = SqlDialect(dialect)
        except ValueError:
            sql_dialect = SqlDialect.BIGQUERY

        return await self._sql_parser.parse(
            sql=sql,
            dialect=sql_dialect,
            cursor_position=cursor_position,
        )

    async def suggest_tables(
        self,
        sql_fragment: str,
        role: Optional[str] = None,
        limit: int = 10,
    ) -> List[TableSuggestion]:
        """
        Get table suggestions for a SQL fragment.

        Args:
            sql_fragment: Partial SQL query
            role: User role as string
            limit: Maximum number of suggestions

        Returns:
            List of table suggestions
        """
        # Parse the SQL first
        sql_analysis = await self._sql_parser.parse(sql_fragment)

        # Convert role string to enum
        user_role = None
        if role:
            try:
                user_role = UserRole(role)
            except ValueError:
                pass

        # Create options with the limit
        options = SqlAssistantOptions(max_table_suggestions=limit)

        return await self._table_scorer.suggest(
            sql_analysis=sql_analysis,
            role=user_role,
            options=options,
        )

    async def suggest_joins(
        self,
        tables: List[str],
        sql_context: Optional[str] = None,
        role: Optional[str] = None,
    ) -> List[JoinSuggestion]:
        """
        Get join suggestions for a list of tables.

        Args:
            tables: List of table names
            sql_context: Optional SQL context
            role: User role as string

        Returns:
            List of join suggestions
        """
        from ...models.sql_assistant.responses import DetectedTable

        # Convert table names to DetectedTable objects
        detected_tables = [DetectedTable(name=t) for t in tables]

        # Convert role string to enum
        user_role = None
        if role:
            try:
                user_role = UserRole(role)
            except ValueError:
                pass

        return await self._join_finder.find_joins(
            tables=detected_tables,
            sql_context=sql_context,
            role=user_role,
        )

    async def analyze_security(
        self,
        sql: str,
        tables: Optional[List[str]] = None,
    ) -> List[SecurityWarning]:
        """
        Perform security analysis on SQL.

        Args:
            sql: The SQL query to analyze
            tables: Optional list of table names (auto-detected if not provided)

        Returns:
            List of security warnings
        """
        # Parse SQL if tables not provided
        if tables:
            from ...models.sql_assistant.responses import DetectedTable

            detected_tables = [DetectedTable(name=t) for t in tables]
        else:
            sql_analysis = await self._sql_parser.parse(sql)
            detected_tables = sql_analysis.detected_tables

        return await self._security_checker.check(
            sql=sql,
            tables=detected_tables,
        )

    async def analyze_performance(
        self,
        sql: str,
        tables: Optional[List[str]] = None,
        row_threshold: int = 100000,
    ) -> List[PerformanceWarning]:
        """
        Perform performance analysis on SQL.

        Args:
            sql: The SQL query to analyze
            tables: Optional list of table names (auto-detected if not provided)
            row_threshold: Row count threshold for warnings

        Returns:
            List of performance warnings
        """
        # Parse SQL if tables not provided
        if tables:
            from ...models.sql_assistant.responses import DetectedTable

            detected_tables = [DetectedTable(name=t) for t in tables]
        else:
            sql_analysis = await self._sql_parser.parse(sql)
            detected_tables = sql_analysis.detected_tables

        options = SqlAssistantOptions(perf_warning_row_threshold=row_threshold)

        return await self._perf_analyzer.analyze(
            sql=sql,
            tables=detected_tables,
            options=options,
        )

    async def disambiguate(
        self,
        term: str,
        role: Optional[str] = None,
        sql_context: Optional[str] = None,
        use_llm: bool = False,
    ) -> Disambiguation:
        """
        Disambiguate a single term.

        Args:
            term: The business term to disambiguate
            role: User role as string
            sql_context: Optional SQL context
            use_llm: Whether to use LLM enhancement

        Returns:
            Disambiguation result
        """
        return await self._disambiguator.get_single_term_disambiguation(
            term=term,
            role=role,
            sql_context=sql_context,
            use_llm=use_llm,
        )
