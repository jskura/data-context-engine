"""
Demo LLM provider for offline/test scenarios.

This provider generates realistic-looking SQL responses without
making any external API calls. Used as a fallback when:
- No API keys are configured
- Rate limits are exceeded
- For testing and development
"""

import re
import time
import logging
from typing import AsyncIterator, Dict, Any, List, Optional

from ..client import BaseLLMClient, LLMClientFactory
from ..models import (
    SQLGenerationRequest,
    SQLGenerationResponse,
    LLMProvider,
    LLMModel,
)

logger = logging.getLogger(__name__)


@LLMClientFactory.register(LLMProvider.DEMO)
class DemoLLMClient(BaseLLMClient):
    """Demo LLM client that generates SQL without API calls.

    Uses pattern matching and templates to generate plausible
    SQL queries based on the question and context.
    """

    provider = LLMProvider.DEMO

    # Template SQL patterns based on question keywords
    SQL_TEMPLATES: Dict[str, str] = {
        "top": """SELECT
    {dimension},
    {metric}
FROM {table}
{where_clause}
GROUP BY {dimension}
ORDER BY {metric} DESC
LIMIT 10""",

        "count": """SELECT
    COUNT(*) as total_count
FROM {table}
{where_clause}""",

        "sum": """SELECT
    SUM({column}) as total
FROM {table}
{where_clause}""",

        "average": """SELECT
    AVG({column}) as average_value
FROM {table}
{where_clause}""",

        "trend": """SELECT
    DATE_TRUNC({date_column}, {period}) as period,
    {metric}
FROM {table}
{where_clause}
GROUP BY 1
ORDER BY 1""",

        "default": """SELECT
    *
FROM {table}
{where_clause}
LIMIT 100""",
    }

    # Keywords that indicate the question type
    QUESTION_PATTERNS: List[tuple] = [
        (r"top\s+\d*\s*(customer|product|user|item)", "top"),
        (r"how many|count|number of", "count"),
        (r"total|sum\s+of", "sum"),
        (r"average|avg|mean", "average"),
        (r"trend|over time|by (month|week|day|year)", "trend"),
    ]

    def __init__(self):
        """Initialize demo client."""
        pass

    async def generate_sql(
        self,
        request: SQLGenerationRequest
    ) -> SQLGenerationResponse:
        """Generate SQL without API call.

        Args:
            request: The SQL generation request.

        Returns:
            SQLGenerationResponse with demo SQL.
        """
        start = time.perf_counter()

        # Determine query type
        query_type = self._detect_query_type(request.question)

        # Extract context information
        tables = self._extract_tables(request.context_package)
        columns = self._extract_columns(request.context_package)

        # Generate SQL
        sql = self._generate_sql_from_template(
            query_type,
            request.question,
            tables,
            columns
        )

        # Generate explanation
        explanation = self._generate_explanation(query_type, request.question)

        latency_ms = int((time.perf_counter() - start) * 1000)

        return SQLGenerationResponse(
            sql=sql,
            provider=self.provider,
            model=LLMModel.DEMO_MODE,
            confidence=0.7,  # Demo mode has lower confidence
            explanation=explanation,
            tokens_used=0,  # No actual tokens used
            estimated_cost_usd=0.0,  # Free
            latency_ms=latency_ms,
            cached=False,
            caveats=["Generated in demo mode - may require adjustment"]
        )

    async def generate_sql_stream(
        self,
        request: SQLGenerationRequest
    ) -> AsyncIterator[str]:
        """Generate SQL with simulated streaming.

        Args:
            request: The SQL generation request.

        Yields:
            Chunks of the SQL response.
        """
        response = await self.generate_sql(request)

        # Simulate streaming by yielding chunks
        full_text = f"```sql\n{response.sql}\n```\n\n**Explanation:** {response.explanation}"

        # Yield in chunks
        chunk_size = 50
        for i in range(0, len(full_text), chunk_size):
            yield full_text[i:i + chunk_size]
            # Small delay to simulate streaming
            import asyncio
            await asyncio.sleep(0.05)

    def get_cost_per_token(self, model: LLMModel) -> tuple[float, float]:
        """Return zero cost for demo mode.

        Args:
            model: The model (ignored).

        Returns:
            (0.0, 0.0) - demo mode is free.
        """
        return (0.0, 0.0)

    def get_default_model(self) -> LLMModel:
        """Return demo model.

        Returns:
            DEMO_MODE model.
        """
        return LLMModel.DEMO_MODE

    async def generate_text(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        max_tokens: int = 1024,
        temperature: float = 0.3,
    ) -> str:
        """Return a deterministic mock description for testing.

        Args:
            prompt: The user prompt.
            system_prompt: Optional system prompt (ignored in demo mode).
            max_tokens: Maximum output tokens (ignored in demo mode).
            temperature: Sampling temperature (ignored in demo mode).

        Returns:
            A deterministic description string based on prompt content.
        """
        if "table" in prompt.lower():
            return "This table contains business data used for analytics and reporting."
        return "This column stores data values relevant to the business context."

    def _detect_query_type(self, question: str) -> str:
        """Detect the type of query from the question.

        Args:
            question: The user's question.

        Returns:
            Query type string.
        """
        question_lower = question.lower()

        for pattern, query_type in self.QUESTION_PATTERNS:
            if re.search(pattern, question_lower):
                return query_type

        return "default"

    def _extract_tables(self, context: Dict[str, Any]) -> List[Dict]:
        """Extract table information from context.

        Args:
            context: Context package.

        Returns:
            List of table dictionaries.
        """
        if "recommended_tables" in context:
            return context["recommended_tables"][:5]

        # Generate a default table if none provided
        return [
            {
                "name": "demo_table",
                "fqn": "project.dataset.demo_table",
                "columns": [
                    {"name": "id", "data_type": "INT64"},
                    {"name": "name", "data_type": "STRING"},
                    {"name": "created_at", "data_type": "TIMESTAMP"},
                    {"name": "amount", "data_type": "FLOAT64"},
                ]
            }
        ]

    def _extract_columns(self, context: Dict[str, Any]) -> List[str]:
        """Extract column names from context.

        Args:
            context: Context package.

        Returns:
            List of column names.
        """
        columns = []
        tables = context.get("recommended_tables", [])

        for table in tables[:3]:
            for col in table.get("columns", [])[:10]:
                col_name = col.get("name", "")
                if col_name:
                    columns.append(col_name)

        return columns if columns else ["id", "name", "value", "created_at"]

    def _generate_sql_from_template(
        self,
        query_type: str,
        question: str,
        tables: List[Dict],
        columns: List[str]
    ) -> str:
        """Generate SQL from template.

        Args:
            query_type: Type of query.
            question: Original question.
            tables: Available tables.
            columns: Available columns.

        Returns:
            Generated SQL string.
        """
        template = self.SQL_TEMPLATES.get(query_type, self.SQL_TEMPLATES["default"])

        # Get primary table
        primary_table = tables[0] if tables else {"name": "demo_table", "fqn": "demo_table"}
        table_name = primary_table.get("fqn", primary_table.get("name", "demo_table"))

        # Detect dimension and metric from question
        dimension = self._detect_dimension(question, columns)
        metric = self._detect_metric(question, columns)
        date_column = self._detect_date_column(columns)

        # Build WHERE clause from question
        where_clause = self._build_where_clause(question)

        # Format template
        try:
            sql = template.format(
                table=table_name,
                dimension=dimension,
                metric=metric,
                column=metric.replace("SUM(", "").replace(")", "").replace("COUNT(", ""),
                date_column=date_column,
                period="MONTH",
                where_clause=where_clause,
            )
        except KeyError:
            # Fallback to default if formatting fails
            sql = f"SELECT * FROM {table_name} LIMIT 100"

        return sql.strip()

    def _detect_dimension(self, question: str, columns: List[str]) -> str:
        """Detect dimension column from question.

        Args:
            question: User question.
            columns: Available columns.

        Returns:
            Dimension column name.
        """
        question_lower = question.lower()

        # Look for dimension keywords
        dimension_keywords = {
            "customer": ["customer_id", "customer_name", "customer", "cust_id"],
            "product": ["product_id", "product_name", "product", "item_id"],
            "user": ["user_id", "user_name", "user", "username"],
            "region": ["region", "region_id", "region_name", "area"],
            "category": ["category", "category_id", "category_name", "type"],
        }

        for keyword, possible_cols in dimension_keywords.items():
            if keyword in question_lower:
                for col in possible_cols:
                    if col in [c.lower() for c in columns]:
                        return col

        # Default to first string-like column
        for col in columns:
            if "name" in col.lower() or "id" in col.lower():
                return col

        return columns[0] if columns else "id"

    def _detect_metric(self, question: str, columns: List[str]) -> str:
        """Detect metric/aggregation from question.

        Args:
            question: User question.
            columns: Available columns.

        Returns:
            Metric expression.
        """
        question_lower = question.lower()

        # Look for metric keywords
        if "revenue" in question_lower or "sales" in question_lower:
            for col in columns:
                if any(m in col.lower() for m in ["revenue", "sales", "amount", "total"]):
                    return f"SUM({col}) as total_revenue"

        if "count" in question_lower or "how many" in question_lower:
            return "COUNT(*) as count"

        if "average" in question_lower or "avg" in question_lower:
            for col in columns:
                if any(m in col.lower() for m in ["amount", "value", "price", "total"]):
                    return f"AVG({col}) as average"

        # Default to count
        return "COUNT(*) as count"

    def _detect_date_column(self, columns: List[str]) -> str:
        """Detect date column from available columns.

        Args:
            columns: Available columns.

        Returns:
            Date column name.
        """
        date_keywords = ["date", "created", "updated", "timestamp", "time", "dt"]

        for col in columns:
            if any(k in col.lower() for k in date_keywords):
                return col

        return "created_at"

    def _build_where_clause(self, question: str) -> str:
        """Build WHERE clause from question.

        Args:
            question: User question.

        Returns:
            WHERE clause string or empty string.
        """
        clauses = []
        question_lower = question.lower()

        # Time period detection
        if "last month" in question_lower:
            clauses.append("DATE(created_at) >= DATE_SUB(CURRENT_DATE(), INTERVAL 1 MONTH)")
        elif "last week" in question_lower:
            clauses.append("DATE(created_at) >= DATE_SUB(CURRENT_DATE(), INTERVAL 1 WEEK)")
        elif "last year" in question_lower:
            clauses.append("DATE(created_at) >= DATE_SUB(CURRENT_DATE(), INTERVAL 1 YEAR)")
        elif "this month" in question_lower:
            clauses.append("DATE_TRUNC(created_at, MONTH) = DATE_TRUNC(CURRENT_DATE(), MONTH)")
        elif "this year" in question_lower:
            clauses.append("DATE_TRUNC(created_at, YEAR) = DATE_TRUNC(CURRENT_DATE(), YEAR)")

        if clauses:
            return "WHERE " + " AND ".join(clauses)

        return ""

    def _generate_explanation(self, query_type: str, question: str) -> str:
        """Generate explanation for the query.

        Args:
            query_type: Type of query generated.
            question: Original question.

        Returns:
            Explanation string.
        """
        explanations = {
            "top": "This query retrieves the top records by the relevant metric, grouped by the main dimension.",
            "count": "This query counts the total number of matching records.",
            "sum": "This query calculates the sum of the specified column values.",
            "average": "This query calculates the average value across matching records.",
            "trend": "This query shows the trend over time by grouping data into time periods.",
            "default": "This query retrieves records matching the criteria with a limit for safety.",
        }

        return (
            f"{explanations.get(query_type, explanations['default'])} "
            f"(Generated in demo mode based on pattern matching)"
        )
