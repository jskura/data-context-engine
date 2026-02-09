"""
Metric Suggester Service for recommending semantic layer metrics.

Queries the knowledge graph for dbt metrics relevant to the SQL context
and ranks them by relevance to columns, tables, and terms in the query.
"""

from typing import List, Optional, Dict, Any, Tuple

from ...models.sql_assistant.requests import SqlAssistantOptions
from ...models.sql_assistant.common import UserRole
from ...models.sql_assistant.responses import (
    SqlAnalysisResult,
    MetricSuggestion,
    MetricMeasure,
)


# Role → metric group affinity
ROLE_GROUP_AFFINITY: Dict[str, List[str]] = {
    "SALES": ["finance", "customers"],
    "FINANCE": ["finance"],
    "MARKETING": ["customers", "product"],
    "PRODUCT": ["product"],
    "ENGINEERING": ["product"],
    "EXECUTIVE": ["finance", "customers", "product"],
    "OPERATIONS": ["customers", "product"],
    "ANALYST": ["finance", "customers", "product"],
}


class MetricSuggesterService:
    """Service for suggesting relevant metrics from the semantic layer."""

    def __init__(self, graph_client=None, logger=None):
        self._graph_client = graph_client
        self._logger = logger

    async def suggest(
        self,
        sql_analysis: SqlAnalysisResult,
        role: Optional[UserRole],
        options: SqlAssistantOptions,
    ) -> List[MetricSuggestion]:
        """
        Generate ranked metric suggestions based on SQL context.

        Scoring factors:
        1. Column match (40 pts) - Metric's measure expr matches query columns
        2. Term match (30 pts) - Metric name/label matches terms in SQL
        3. Table match (20 pts) - Metric's source table is in the query
        4. Role preference (10 pts) - Metric group matches user role
        """
        candidates = await self._get_candidates(sql_analysis)

        table_names = {t.name.lower() for t in sql_analysis.detected_tables}
        column_names = {c.name.lower() for c in sql_analysis.detected_columns}
        # Also extract bare words from SQL for term matching
        sql_terms = self._extract_sql_terms(sql_analysis)

        role_groups = set()
        if role:
            role_groups = set(ROLE_GROUP_AFFINITY.get(role.value, []))

        scored = []
        for candidate in candidates:
            score, reasons = self._score_metric(
                candidate, table_names, column_names, sql_terms, role_groups
            )
            if score > 0:
                scored.append((candidate, score, reasons))

        scored.sort(key=lambda x: x[1], reverse=True)

        suggestions = []
        for candidate, score, reasons in scored[: options.max_metric_suggestions]:
            suggestions.append(self._build_suggestion(candidate, score, reasons))

        return suggestions

    async def _get_candidates(
        self, sql_analysis: SqlAnalysisResult
    ) -> List[Dict[str, Any]]:
        """Get candidate metrics from the knowledge graph."""
        if not self._graph_client:
            return self._get_mock_candidates(sql_analysis)

        try:
            table_names = [t.name for t in sql_analysis.detected_tables]
            column_names = [c.name for c in sql_analysis.detected_columns]
            candidates = await self._graph_client.search_metrics(
                table_names=table_names,
                column_names=column_names,
            )
            return candidates if candidates else self._get_mock_candidates(sql_analysis)
        except Exception as e:
            if self._logger:
                self._logger.warning(f"Failed to get candidate metrics: {e}")
            return self._get_mock_candidates(sql_analysis)

    def _get_mock_candidates(
        self, sql_analysis: SqlAnalysisResult
    ) -> List[Dict[str, Any]]:
        """Return mock metric candidates when graph client is unavailable."""
        # Curated metrics matching common SaaS queries
        return [
            {
                "metric_id": "dbt_metric:modern_saas_analytics.total_mrr",
                "name": "total_mrr",
                "label": "Total MRR",
                "description": "Total Monthly Recurring Revenue across all active subscriptions.",
                "metric_type": "simple",
                "sql_snippet": "SUM(mrr_amount)",
                "measures": [{"name": "mrr_amount", "agg": "sum", "expr": "mrr_amount", "description": "Monthly recurring revenue amount"}],
                "dimensions": ["date_month", "customer_segment", "plan_tier", "region"],
                "filters": [],
                "group_name": "finance",
                "source_tables": ["fct_mrr"],
                "measure_columns": ["mrr_amount"],
            },
            {
                "metric_id": "dbt_metric:modern_saas_analytics.total_arr",
                "name": "total_arr",
                "label": "Total ARR",
                "description": "Annual Recurring Revenue (MRR x 12)",
                "metric_type": "simple",
                "sql_snippet": "SUM(arr_amount)",
                "measures": [{"name": "arr_amount", "agg": "sum", "expr": "arr_amount", "description": "Annual recurring revenue"}],
                "dimensions": ["date_day", "fiscal_quarter", "customer_tier"],
                "filters": [],
                "group_name": "finance",
                "source_tables": ["fct_arr"],
                "measure_columns": ["arr_amount"],
            },
            {
                "metric_id": "dbt_metric:modern_saas_analytics.net_new_mrr",
                "name": "net_new_mrr",
                "label": "Net New MRR",
                "description": "Net change in MRR = New + Expansion + Reactivation - Churn - Contraction.",
                "metric_type": "derived",
                "sql_snippet": "SUM(CASE WHEN mrr_type = 'new' THEN mrr_amount ELSE 0 END) + SUM(CASE WHEN mrr_type = 'expansion' THEN mrr_amount ELSE 0 END) - SUM(CASE WHEN mrr_type = 'churn' THEN ABS(mrr_amount) ELSE 0 END)",
                "measures": [
                    {"name": "new_mrr", "agg": "sum", "expr": "CASE WHEN mrr_type = 'new' THEN mrr_amount ELSE 0 END", "description": "MRR from new customers"},
                    {"name": "expansion_mrr", "agg": "sum", "expr": "CASE WHEN mrr_type = 'expansion' THEN mrr_amount ELSE 0 END", "description": "MRR from expansions"},
                    {"name": "churned_mrr", "agg": "sum", "expr": "CASE WHEN mrr_type = 'churn' THEN ABS(mrr_amount) ELSE 0 END", "description": "MRR lost from cancellations"},
                ],
                "dimensions": ["date_month", "customer_segment"],
                "filters": [],
                "group_name": "finance",
                "source_tables": ["fct_mrr"],
                "measure_columns": ["mrr_amount", "mrr_type"],
            },
            {
                "metric_id": "dbt_metric:modern_saas_analytics.total_customers",
                "name": "total_customers",
                "label": "Total Customers",
                "description": "Count of unique paying customers",
                "metric_type": "simple",
                "sql_snippet": "COUNT(DISTINCT customer_id)",
                "measures": [{"name": "customer_count", "agg": "count_distinct", "expr": "customer_id", "description": "Count of unique customers"}],
                "dimensions": ["lifecycle_stage", "is_active"],
                "filters": ["is_active = 'Yes'"],
                "group_name": "customers",
                "source_tables": ["dim_customers", "fct_mrr"],
                "measure_columns": ["customer_id"],
            },
            {
                "metric_id": "dbt_metric:modern_saas_analytics.revenue_churn_rate",
                "name": "revenue_churn_rate",
                "label": "Revenue Churn Rate",
                "description": "Percentage of MRR lost to churn in the period",
                "metric_type": "ratio",
                "sql_snippet": "SUM(CASE WHEN mrr_type = 'churn' THEN ABS(mrr_amount) ELSE 0 END) / NULLIF(SUM(mrr_amount), 0)",
                "measures": [
                    {"name": "churned_mrr", "agg": "sum", "expr": "CASE WHEN mrr_type = 'churn' THEN ABS(mrr_amount) ELSE 0 END", "description": "MRR lost from cancellations"},
                    {"name": "mrr_amount", "agg": "sum", "expr": "mrr_amount", "description": "Total MRR"},
                ],
                "dimensions": ["date_month", "customer_segment"],
                "filters": [],
                "group_name": "finance",
                "source_tables": ["fct_mrr"],
                "measure_columns": ["mrr_amount", "mrr_type"],
            },
            {
                "metric_id": "dbt_metric:modern_saas_analytics.monthly_active_users",
                "name": "monthly_active_users",
                "label": "MAU (Monthly Active Users)",
                "description": "Count of unique users active in the last 30 days",
                "metric_type": "cumulative",
                "sql_snippet": "COUNT(DISTINCT user_id)",
                "measures": [{"name": "daily_active_users", "agg": "count_distinct", "expr": "user_id", "description": "Daily active users"}],
                "dimensions": ["activity_date"],
                "filters": [],
                "group_name": "product",
                "source_tables": ["fct_usage", "fct_feature_usage"],
                "measure_columns": ["user_id"],
            },
            {
                "metric_id": "dbt_metric:modern_saas_analytics.average_customer_health_score",
                "name": "average_customer_health_score",
                "label": "Average Health Score",
                "description": "Average health score across all customers (0-100)",
                "metric_type": "simple",
                "sql_snippet": "AVG(health_score)",
                "measures": [{"name": "health_score", "agg": "average", "expr": "health_score", "description": "Customer health score"}],
                "dimensions": ["risk_category", "segment"],
                "filters": [],
                "group_name": "customers",
                "source_tables": ["fct_customer_health", "dim_customers"],
                "measure_columns": ["health_score"],
            },
        ]

    def _extract_sql_terms(self, sql_analysis: SqlAnalysisResult) -> set:
        """Extract meaningful terms from SQL for fuzzy matching."""
        terms = set()
        # Add ambiguous terms
        for t in sql_analysis.ambiguous_terms:
            terms.add(t.lower())
        # Add column names as terms
        for c in sql_analysis.detected_columns:
            terms.add(c.name.lower())
            # Split underscored names
            for part in c.name.lower().split("_"):
                if len(part) > 2:
                    terms.add(part)
        # Add table name parts
        for t in sql_analysis.detected_tables:
            for part in t.name.lower().split("_"):
                if len(part) > 2:
                    terms.add(part)
        return terms

    def _score_metric(
        self,
        candidate: Dict[str, Any],
        table_names: set,
        column_names: set,
        sql_terms: set,
        role_groups: set,
    ) -> Tuple[int, List[str]]:
        """Score a metric candidate for relevance."""
        score = 0
        reasons = []

        metric_name = candidate.get("name", "").lower()
        metric_label = candidate.get("label", "").lower()
        source_tables = {t.lower() for t in candidate.get("source_tables", [])}
        measure_columns = {c.lower() for c in candidate.get("measure_columns", [])}
        group_name = candidate.get("group_name", "")

        # Column match (40 pts): measure columns appear in query
        matched_cols = measure_columns & column_names
        if matched_cols:
            score += 40
            reasons.append(f"matches columns: {', '.join(sorted(matched_cols))}")

        # Term match (30 pts): metric name or label matches SQL terms
        name_parts = set(metric_name.split("_"))
        label_parts = set(metric_label.split())
        matched_terms = (name_parts | label_parts) & sql_terms
        if matched_terms:
            score += 30
            reasons.append(f"matches terms: {', '.join(sorted(matched_terms))}")

        # Table match (20 pts): source table is in query
        matched_tables = source_tables & table_names
        if matched_tables:
            score += 20
            reasons.append(f"used by tables: {', '.join(sorted(matched_tables))}")

        # Role preference (10 pts)
        if group_name and group_name.lower() in {g.lower() for g in role_groups}:
            score += 10
            reasons.append(f"relevant to your role ({group_name})")

        return score, reasons

    def _build_suggestion(
        self,
        candidate: Dict[str, Any],
        score: int,
        reasons: List[str],
    ) -> MetricSuggestion:
        """Build a MetricSuggestion response object."""
        measures = []
        for m in candidate.get("measures", []):
            measures.append(MetricMeasure(
                name=m.get("name", ""),
                agg=m.get("agg", "sum"),
                expr=m.get("expr", ""),
                description=m.get("description", ""),
            ))

        return MetricSuggestion(
            metric_id=candidate.get("metric_id", ""),
            name=candidate.get("name", ""),
            label=candidate.get("label", ""),
            description=candidate.get("description", ""),
            metric_type=candidate.get("metric_type", "simple"),
            sql_snippet=candidate.get("sql_snippet", ""),
            confidence=min(score, 100),
            reasons=reasons,
            measures=measures,
            dimensions=candidate.get("dimensions", []),
            filters=candidate.get("filters", []),
            group_name=candidate.get("group_name"),
        )
