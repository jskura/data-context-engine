"""
Evaluation Results Service for the Graph Exploration API.

Provides read-only business logic for querying evaluation runs and results
from the Neo4j eval database.

Phase 23.2: Results API Router.
"""

import logging
from datetime import datetime
from typing import Any, Dict, List, Optional

from ...storage.neo4j_adapter import Neo4jAdapter
from ..models.eval_models import (
    BaselineEntry,
    CategoryDelta,
    CategoryStats,
    EvalBaselinesResponse,
    EvalCompareResponse,
    EvalResultItem,
    EvalResultListResponse,
    EvalRunDetail,
    EvalRunListResponse,
    EvalRunSummary,
    EvalTrendsResponse,
    EvalTypesResponse,
    EvalTypeSummary,
    MetricDelta,
    RoleDelta,
    RoleStats,
    TrendDataPoint,
)

logger = logging.getLogger(__name__)


def _neo4j_datetime_to_iso(val: Any) -> str:
    """Convert a Neo4j DateTime or Python datetime to ISO 8601 string."""
    if val is None:
        return ""
    if hasattr(val, "to_native"):
        return val.to_native().isoformat() + "Z"
    if isinstance(val, datetime):
        return val.isoformat() + "Z"
    return str(val)


class EvalService:
    """
    Service layer for evaluation results queries.

    Reads from the Neo4j `eval` database via a dedicated Neo4jAdapter.
    All methods are async to match the FastAPI router pattern, but internally
    execute synchronous Neo4j queries (same approach as ReasoningService).
    """

    def __init__(self, storage: Neo4jAdapter):
        self._storage = storage

    # ------------------------------------------------------------------
    # B31: GET /eval/types
    # ------------------------------------------------------------------

    async def list_types(self) -> EvalTypesResponse:
        """
        List available evaluation types with run counts and latest run info.

        Cypher groups :EvalRun nodes by eval_type, counts them, and
        returns the latest run's metadata for each type.
        """
        query = """
        MATCH (r:EvalRun)
        WITH r.eval_type AS eval_type,
             count(r) AS run_count,
             max(r.timestamp) AS latest_ts
        ORDER BY eval_type
        WITH eval_type, run_count, latest_ts
        OPTIONAL MATCH (latest:EvalRun)
        WHERE latest.eval_type = eval_type AND latest.timestamp = latest_ts
        RETURN eval_type,
               run_count,
               latest.run_id AS latest_run_id,
               latest.timestamp AS latest_timestamp,
               latest.success_rate AS latest_success_rate
        """
        try:
            rows = self._storage.query(query, {})
        except Exception as e:
            logger.error(f"Failed to list eval types: {e}")
            rows = []

        types = []
        for row in rows:
            types.append(
                EvalTypeSummary(
                    eval_type=row["eval_type"],
                    run_count=row["run_count"],
                    latest_run_id=row.get("latest_run_id"),
                    latest_timestamp=_neo4j_datetime_to_iso(
                        row.get("latest_timestamp")
                    ),
                    latest_success_rate=row.get("latest_success_rate"),
                )
            )

        return EvalTypesResponse(types=types)

    # ------------------------------------------------------------------
    # B32: GET /eval/runs
    # ------------------------------------------------------------------

    async def list_runs(
        self,
        eval_type: Optional[str] = None,
        limit: int = 20,
        offset: int = 0,
    ) -> EvalRunListResponse:
        """
        Paginated list of evaluation runs with optional type filter.

        For each run, computes deltas by looking up the immediately
        preceding run of the same eval_type.
        """
        # Count query
        count_query = """
        MATCH (r:EvalRun)
        WHERE ($eval_type IS NULL OR r.eval_type = $eval_type)
        RETURN count(r) AS total
        """
        params: Dict[str, Any] = {
            "eval_type": eval_type,
            "limit": limit,
            "offset": offset,
        }

        try:
            count_result = self._storage.query(count_query, params)
            total = count_result[0].get("total", 0) if count_result else 0
        except Exception as e:
            logger.error(f"Failed to count eval runs: {e}")
            total = 0

        # Data query -- fetch runs ordered by timestamp descending
        data_query = """
        MATCH (r:EvalRun)
        WHERE ($eval_type IS NULL OR r.eval_type = $eval_type)
        WITH r ORDER BY r.timestamp DESC
        SKIP $offset LIMIT $limit
        RETURN r.run_id AS run_id,
               r.eval_type AS eval_type,
               r.timestamp AS timestamp,
               r.git_commit AS git_commit,
               r.git_branch AS git_branch,
               r.total_runs AS total_runs,
               r.questions AS questions,
               r.roles AS roles,
               r.success_rate AS success_rate,
               r.clarification_rate AS clarification_rate,
               r.error_rate AS error_rate,
               r.validation_pass_rate AS validation_pass_rate,
               r.table_match_rate AS table_match_rate,
               r.avg_confidence AS avg_confidence,
               r.avg_latency_ms AS avg_latency_ms
        """
        try:
            rows = self._storage.query(data_query, params)
        except Exception as e:
            logger.error(f"Failed to list eval runs: {e}")
            rows = []

        runs = []
        for row in rows:
            deltas = await self._compute_deltas(
                row["run_id"], row["eval_type"], row.get("timestamp")
            )
            runs.append(
                EvalRunSummary(
                    run_id=row["run_id"],
                    eval_type=row["eval_type"],
                    timestamp=_neo4j_datetime_to_iso(row.get("timestamp")),
                    git_commit=row.get("git_commit", ""),
                    git_branch=row.get("git_branch", ""),
                    total_runs=row.get("total_runs", 0),
                    questions=row.get("questions", 0),
                    roles=row.get("roles", 0),
                    success_rate=row.get("success_rate", 0.0),
                    clarification_rate=row.get("clarification_rate", 0.0),
                    error_rate=row.get("error_rate", 0.0),
                    validation_pass_rate=row.get("validation_pass_rate", 0.0),
                    table_match_rate=row.get("table_match_rate", 0.0),
                    avg_confidence=row.get("avg_confidence", 0.0),
                    avg_latency_ms=row.get("avg_latency_ms", 0.0),
                    deltas=deltas,
                )
            )

        return EvalRunListResponse(
            runs=runs,
            total=total,
            offset=offset,
            limit=limit,
            has_more=total > offset + limit,
        )

    async def _compute_deltas(
        self,
        run_id: str,
        eval_type: str,
        current_timestamp: Any,
    ) -> Optional[Dict[str, float]]:
        """
        Compute metric deltas by comparing the given run against the
        immediately preceding run of the same eval_type.

        Returns None if there is no preceding run.
        """
        query = """
        MATCH (prev:EvalRun)
        WHERE prev.eval_type = $eval_type
          AND prev.timestamp < $current_timestamp
        WITH prev ORDER BY prev.timestamp DESC LIMIT 1
        RETURN prev.success_rate AS success_rate,
               prev.clarification_rate AS clarification_rate,
               prev.error_rate AS error_rate,
               prev.validation_pass_rate AS validation_pass_rate,
               prev.table_match_rate AS table_match_rate,
               prev.avg_confidence AS avg_confidence,
               prev.avg_latency_ms AS avg_latency_ms
        """
        try:
            rows = self._storage.query(
                query,
                {"eval_type": eval_type, "current_timestamp": current_timestamp},
            )
        except Exception:
            return None

        if not rows:
            return None

        prev = rows[0]

        # Fetch current run metrics for delta computation
        cur_query = """
        MATCH (r:EvalRun {run_id: $run_id})
        RETURN r.success_rate AS success_rate,
               r.clarification_rate AS clarification_rate,
               r.error_rate AS error_rate,
               r.validation_pass_rate AS validation_pass_rate,
               r.table_match_rate AS table_match_rate,
               r.avg_confidence AS avg_confidence,
               r.avg_latency_ms AS avg_latency_ms
        """
        try:
            cur_rows = self._storage.query(cur_query, {"run_id": run_id})
        except Exception:
            return None

        if not cur_rows:
            return None

        cur = cur_rows[0]

        metrics = [
            "success_rate",
            "clarification_rate",
            "error_rate",
            "validation_pass_rate",
            "table_match_rate",
            "avg_confidence",
            "avg_latency_ms",
        ]
        deltas = {}
        for m in metrics:
            cur_val = cur.get(m, 0.0) or 0.0
            prev_val = prev.get(m, 0.0) or 0.0
            deltas[m] = round(cur_val - prev_val, 4)

        return deltas

    # ------------------------------------------------------------------
    # B33: GET /eval/runs/{run_id}
    # ------------------------------------------------------------------

    async def run_exists(self, run_id: str) -> bool:
        """Check whether a run with the given ID exists."""
        query = """
        MATCH (r:EvalRun {run_id: $run_id})
        RETURN count(r) AS cnt
        """
        try:
            rows = self._storage.query(query, {"run_id": run_id})
            return rows[0].get("cnt", 0) > 0 if rows else False
        except Exception:
            return False

    async def get_run_detail(self, run_id: str) -> Optional[EvalRunDetail]:
        """
        Get the full detail for a single evaluation run.

        Returns the run summary, per-category stats, per-role stats,
        and all individual results.
        """
        # Fetch the run node
        run_query = """
        MATCH (r:EvalRun {run_id: $run_id})
        RETURN r.run_id AS run_id,
               r.eval_type AS eval_type,
               r.timestamp AS timestamp,
               r.git_commit AS git_commit,
               r.git_branch AS git_branch,
               r.total_runs AS total_runs,
               r.questions AS questions,
               r.roles AS roles,
               r.success_rate AS success_rate,
               r.clarification_rate AS clarification_rate,
               r.error_rate AS error_rate,
               r.validation_pass_rate AS validation_pass_rate,
               r.table_match_rate AS table_match_rate,
               r.avg_confidence AS avg_confidence,
               r.avg_latency_ms AS avg_latency_ms
        """
        try:
            run_rows = self._storage.query(run_query, {"run_id": run_id})
        except Exception as e:
            logger.error(f"Failed to get eval run {run_id}: {e}")
            return None

        if not run_rows:
            return None

        run = run_rows[0]

        # Fetch all results for this run
        results_query = """
        MATCH (r:EvalRun {run_id: $run_id})-[:HAS_RESULT]->(res:EvalResult)
        RETURN res.question_id AS question_id,
               res.question_text AS question_text,
               res.category AS category,
               res.role AS role,
               res.pipeline_status AS pipeline_status,
               res.confidence AS confidence,
               res.total_time_ms AS total_time_ms,
               res.concepts_extracted AS concepts_extracted,
               res.ambiguities_detected AS ambiguities_detected,
               res.tables_selected AS tables_selected,
               res.join_paths_found AS join_paths_found,
               res.validation_pass AS validation_pass,
               res.table_match AS table_match,
               res.disambiguation_correct AS disambiguation_correct,
               res.clarification_question AS clarification_question,
               res.validation_errors AS validation_errors,
               res.error_message AS error_message
        """
        try:
            result_rows = self._storage.query(results_query, {"run_id": run_id})
        except Exception as e:
            logger.error(f"Failed to get results for run {run_id}: {e}")
            result_rows = []

        results = [self._row_to_result_item(r) for r in result_rows]

        # Compute per-category stats
        by_category = self._compute_category_stats(results)

        # Compute per-role stats
        by_role = self._compute_role_stats(results)

        # Compute deltas
        deltas = await self._compute_deltas(
            run["run_id"], run["eval_type"], run.get("timestamp")
        )

        return EvalRunDetail(
            run_id=run["run_id"],
            eval_type=run["eval_type"],
            timestamp=_neo4j_datetime_to_iso(run.get("timestamp")),
            git_commit=run.get("git_commit", ""),
            git_branch=run.get("git_branch", ""),
            total_runs=run.get("total_runs", 0),
            questions=run.get("questions", 0),
            roles=run.get("roles", 0),
            success_rate=run.get("success_rate", 0.0),
            clarification_rate=run.get("clarification_rate", 0.0),
            error_rate=run.get("error_rate", 0.0),
            validation_pass_rate=run.get("validation_pass_rate", 0.0),
            table_match_rate=run.get("table_match_rate", 0.0),
            avg_confidence=run.get("avg_confidence", 0.0),
            avg_latency_ms=run.get("avg_latency_ms", 0.0),
            deltas=deltas,
            by_category=by_category,
            by_role=by_role,
            results=results,
        )

    def _row_to_result_item(self, row: Dict[str, Any]) -> EvalResultItem:
        """Convert a Neo4j result row to an EvalResultItem."""
        return EvalResultItem(
            question_id=row.get("question_id", ""),
            question_text=row.get("question_text", ""),
            category=row.get("category", ""),
            role=row.get("role", ""),
            pipeline_status=row.get("pipeline_status", "ERROR"),
            confidence=row.get("confidence"),
            total_time_ms=row.get("total_time_ms", 0) or 0,
            concepts_extracted=row.get("concepts_extracted") or [],
            ambiguities_detected=row.get("ambiguities_detected") or [],
            tables_selected=row.get("tables_selected") or [],
            join_paths_found=row.get("join_paths_found", 0) or 0,
            validation_pass=row.get("validation_pass"),
            table_match=row.get("table_match"),
            disambiguation_correct=row.get("disambiguation_correct"),
            clarification_question=row.get("clarification_question"),
            validation_errors=row.get("validation_errors") or [],
            error_message=row.get("error_message"),
        )

    def _compute_category_stats(
        self, results: List[EvalResultItem]
    ) -> Dict[str, CategoryStats]:
        """Compute per-category statistics from a list of results."""
        by_cat: Dict[str, List[EvalResultItem]] = {}
        for r in results:
            by_cat.setdefault(r.category, []).append(r)

        stats = {}
        for cat, items in by_cat.items():
            total = len(items)
            success = sum(1 for i in items if i.pipeline_status == "SUCCESS")
            clarification = sum(
                1 for i in items if i.pipeline_status == "CLARIFICATION_NEEDED"
            )
            error = sum(
                1 for i in items
                if i.pipeline_status in ("ERROR", "LOW_CONFIDENCE")
            )
            confidences = [
                i.confidence for i in items if i.confidence is not None
            ]
            stats[cat] = CategoryStats(
                total=total,
                success_rate=round(success / total, 4) if total else 0.0,
                clarification_rate=round(clarification / total, 4) if total else 0.0,
                error_rate=round(error / total, 4) if total else 0.0,
                avg_confidence=(
                    round(sum(confidences) / len(confidences), 4)
                    if confidences
                    else 0.0
                ),
            )
        return stats

    def _compute_role_stats(
        self, results: List[EvalResultItem]
    ) -> Dict[str, RoleStats]:
        """Compute per-role statistics from a list of results."""
        by_role: Dict[str, List[EvalResultItem]] = {}
        for r in results:
            by_role.setdefault(r.role, []).append(r)

        stats = {}
        for role, items in by_role.items():
            total = len(items)
            success = sum(1 for i in items if i.pipeline_status == "SUCCESS")
            confidences = [
                i.confidence for i in items if i.confidence is not None
            ]
            stats[role] = RoleStats(
                total=total,
                success_rate=round(success / total, 4) if total else 0.0,
                avg_confidence=(
                    round(sum(confidences) / len(confidences), 4)
                    if confidences
                    else 0.0
                ),
            )
        return stats

    # ------------------------------------------------------------------
    # B34: GET /eval/runs/{run_id}/results
    # ------------------------------------------------------------------

    async def get_run_results(
        self,
        run_id: str,
        category: Optional[str] = None,
        role: Optional[str] = None,
        pipeline_status: Optional[str] = None,
    ) -> EvalResultListResponse:
        """
        Get filtered results for a specific run.

        Filters are applied in the Cypher WHERE clause for efficiency.
        """
        query = """
        MATCH (r:EvalRun {run_id: $run_id})-[:HAS_RESULT]->(res:EvalResult)
        WHERE ($category IS NULL OR res.category = $category)
          AND ($role IS NULL OR res.role = $role)
          AND ($pipeline_status IS NULL OR res.pipeline_status = $pipeline_status)
        RETURN res.question_id AS question_id,
               res.question_text AS question_text,
               res.category AS category,
               res.role AS role,
               res.pipeline_status AS pipeline_status,
               res.confidence AS confidence,
               res.total_time_ms AS total_time_ms,
               res.concepts_extracted AS concepts_extracted,
               res.ambiguities_detected AS ambiguities_detected,
               res.tables_selected AS tables_selected,
               res.join_paths_found AS join_paths_found,
               res.validation_pass AS validation_pass,
               res.table_match AS table_match,
               res.disambiguation_correct AS disambiguation_correct,
               res.clarification_question AS clarification_question,
               res.validation_errors AS validation_errors,
               res.error_message AS error_message
        ORDER BY res.question_id, res.role
        """
        params = {
            "run_id": run_id,
            "category": category,
            "role": role,
            "pipeline_status": pipeline_status,
        }

        try:
            rows = self._storage.query(query, params)
        except Exception as e:
            logger.error(f"Failed to get results for run {run_id}: {e}")
            rows = []

        results = [self._row_to_result_item(r) for r in rows]

        filters_applied = {}
        if category:
            filters_applied["category"] = category
        if role:
            filters_applied["role"] = role
        if pipeline_status:
            filters_applied["status"] = pipeline_status

        return EvalResultListResponse(
            run_id=run_id,
            results=results,
            total=len(results),
            filters_applied=filters_applied,
        )

    # ------------------------------------------------------------------
    # B35: GET /eval/trends
    # ------------------------------------------------------------------

    async def get_trends(
        self, eval_type: Optional[str] = None, days: int = 30
    ) -> EvalTrendsResponse:
        """
        Get time-series trend data for an evaluation type.

        Returns one data point per run within the time window,
        ordered by timestamp ascending for chart rendering.
        When eval_type is None, returns trends for all types.
        """
        query = """
        MATCH (r:EvalRun)
        WHERE ($eval_type IS NULL OR r.eval_type = $eval_type)
          AND r.timestamp > datetime() - duration({days: $days})
        WITH r ORDER BY r.timestamp ASC
        RETURN r.run_id AS run_id,
               r.timestamp AS timestamp,
               r.git_commit AS git_commit,
               r.eval_type AS eval_type,
               r.success_rate AS success_rate,
               r.avg_confidence AS avg_confidence,
               r.avg_latency_ms AS avg_latency_ms,
               r.validation_pass_rate AS validation_pass_rate,
               r.table_match_rate AS table_match_rate
        """
        try:
            rows = self._storage.query(
                query, {"eval_type": eval_type, "days": days}
            )
        except Exception as e:
            logger.error(f"Failed to get trends for {eval_type}: {e}")
            rows = []

        data_points = []
        for row in rows:
            data_points.append(
                TrendDataPoint(
                    timestamp=_neo4j_datetime_to_iso(row.get("timestamp")),
                    run_id=row.get("run_id", ""),
                    git_commit=row.get("git_commit", ""),
                    eval_type=row.get("eval_type", eval_type or "all"),
                    success_rate=row.get("success_rate", 0.0),
                    avg_confidence=row.get("avg_confidence", 0.0),
                    avg_latency_ms=row.get("avg_latency_ms", 0.0),
                    validation_pass_rate=row.get("validation_pass_rate", 0.0),
                    table_match_rate=row.get("table_match_rate", 0.0),
                )
            )

        return EvalTrendsResponse(
            eval_type=eval_type or "all",
            days=days,
            data_points=data_points,
        )

    # ------------------------------------------------------------------
    # B36: GET /eval/compare
    # ------------------------------------------------------------------

    async def compare_runs(
        self, run_a: str, run_b: str
    ) -> Optional[EvalCompareResponse]:
        """
        Side-by-side comparison of two evaluation runs.

        Computes:
        1. Metric-level deltas (success_rate, confidence, latency, etc.)
        2. Category-level success rate deltas
        3. Role-level success rate deltas
        4. Questions that changed pipeline_status between runs
        """
        detail_a = await self.get_run_detail(run_id=run_a)
        detail_b = await self.get_run_detail(run_id=run_b)

        if detail_a is None or detail_b is None:
            return None

        # Build summaries for the response
        summary_a = EvalRunSummary(
            run_id=detail_a.run_id,
            eval_type=detail_a.eval_type,
            timestamp=detail_a.timestamp,
            git_commit=detail_a.git_commit,
            git_branch=detail_a.git_branch,
            total_runs=detail_a.total_runs,
            questions=detail_a.questions,
            roles=detail_a.roles,
            success_rate=detail_a.success_rate,
            clarification_rate=detail_a.clarification_rate,
            error_rate=detail_a.error_rate,
            validation_pass_rate=detail_a.validation_pass_rate,
            table_match_rate=detail_a.table_match_rate,
            avg_confidence=detail_a.avg_confidence,
            avg_latency_ms=detail_a.avg_latency_ms,
            deltas=detail_a.deltas,
        )
        summary_b = EvalRunSummary(
            run_id=detail_b.run_id,
            eval_type=detail_b.eval_type,
            timestamp=detail_b.timestamp,
            git_commit=detail_b.git_commit,
            git_branch=detail_b.git_branch,
            total_runs=detail_b.total_runs,
            questions=detail_b.questions,
            roles=detail_b.roles,
            success_rate=detail_b.success_rate,
            clarification_rate=detail_b.clarification_rate,
            error_rate=detail_b.error_rate,
            validation_pass_rate=detail_b.validation_pass_rate,
            table_match_rate=detail_b.table_match_rate,
            avg_confidence=detail_b.avg_confidence,
            avg_latency_ms=detail_b.avg_latency_ms,
            deltas=detail_b.deltas,
        )

        # 1. Metric-level deltas
        metric_names = [
            ("success_rate", detail_a.success_rate, detail_b.success_rate),
            ("clarification_rate", detail_a.clarification_rate, detail_b.clarification_rate),
            ("error_rate", detail_a.error_rate, detail_b.error_rate),
            ("validation_pass_rate", detail_a.validation_pass_rate, detail_b.validation_pass_rate),
            ("table_match_rate", detail_a.table_match_rate, detail_b.table_match_rate),
            ("avg_confidence", detail_a.avg_confidence, detail_b.avg_confidence),
            ("avg_latency_ms", detail_a.avg_latency_ms, detail_b.avg_latency_ms),
        ]
        metric_deltas = []
        for name, val_a, val_b in metric_names:
            delta = round(val_b - val_a, 4)
            delta_pct = (
                round((delta / val_a) * 100, 2)
                if val_a != 0
                else None
            )
            metric_deltas.append(
                MetricDelta(
                    metric=name,
                    run_a_value=val_a,
                    run_b_value=val_b,
                    delta=delta,
                    delta_pct=delta_pct,
                )
            )

        # 2. Category-level deltas
        all_categories = set(detail_a.by_category.keys()) | set(
            detail_b.by_category.keys()
        )
        category_deltas = []
        for cat in sorted(all_categories):
            a_rate = (
                detail_a.by_category[cat].success_rate
                if cat in detail_a.by_category
                else 0.0
            )
            b_rate = (
                detail_b.by_category[cat].success_rate
                if cat in detail_b.by_category
                else 0.0
            )
            category_deltas.append(
                CategoryDelta(
                    category=cat,
                    run_a_success_rate=a_rate,
                    run_b_success_rate=b_rate,
                    delta=round(b_rate - a_rate, 4),
                )
            )

        # 3. Role-level deltas
        all_roles = set(detail_a.by_role.keys()) | set(detail_b.by_role.keys())
        role_deltas = []
        for role in sorted(all_roles):
            a_rate = (
                detail_a.by_role[role].success_rate
                if role in detail_a.by_role
                else 0.0
            )
            b_rate = (
                detail_b.by_role[role].success_rate
                if role in detail_b.by_role
                else 0.0
            )
            role_deltas.append(
                RoleDelta(
                    role=role,
                    run_a_success_rate=a_rate,
                    run_b_success_rate=b_rate,
                    delta=round(b_rate - a_rate, 4),
                )
            )

        # 4. Status changes -- questions that changed pipeline_status
        results_a_map: Dict[str, EvalResultItem] = {}
        for r in detail_a.results:
            key = f"{r.question_id}:{r.role}"
            results_a_map[key] = r

        status_changes = []
        for r_b in detail_b.results:
            key = f"{r_b.question_id}:{r_b.role}"
            r_a = results_a_map.get(key)
            if r_a and r_a.pipeline_status != r_b.pipeline_status:
                status_changes.append(
                    {
                        "question_id": r_b.question_id,
                        "question_text": r_b.question_text,
                        "category": r_b.category,
                        "role": r_b.role,
                        "status_a": r_a.pipeline_status,
                        "status_b": r_b.pipeline_status,
                        "confidence_a": r_a.confidence,
                        "confidence_b": r_b.confidence,
                    }
                )

        return EvalCompareResponse(
            run_a=summary_a,
            run_b=summary_b,
            metric_deltas=metric_deltas,
            category_deltas=category_deltas,
            role_deltas=role_deltas,
            status_changes=status_changes,
        )

    # ------------------------------------------------------------------
    # B37: GET /eval/baselines
    # ------------------------------------------------------------------

    async def get_baselines(self) -> EvalBaselinesResponse:
        """
        Get baseline scores per evaluation type.

        Baselines are stored as :EvalRun nodes with a `is_baseline: true`
        property. If no explicit baseline is set, the first successful run
        of each type is treated as the baseline.
        """
        # Try explicit baselines first
        query = """
        MATCH (r:EvalRun)
        WHERE r.is_baseline = true
        RETURN r.run_id AS run_id,
               r.eval_type AS eval_type,
               r.timestamp AS timestamp,
               r.success_rate AS success_rate,
               r.avg_confidence AS avg_confidence,
               r.avg_latency_ms AS avg_latency_ms,
               r.validation_pass_rate AS validation_pass_rate,
               r.table_match_rate AS table_match_rate
        """
        try:
            rows = self._storage.query(query, {})
        except Exception as e:
            logger.error(f"Failed to get baselines: {e}")
            rows = []

        # If no explicit baselines, fall back to first run per type
        if not rows:
            fallback_query = """
            MATCH (r:EvalRun)
            WITH r.eval_type AS eval_type, min(r.timestamp) AS first_ts
            MATCH (first:EvalRun)
            WHERE first.eval_type = eval_type AND first.timestamp = first_ts
            RETURN first.run_id AS run_id,
                   first.eval_type AS eval_type,
                   first.timestamp AS timestamp,
                   first.success_rate AS success_rate,
                   first.avg_confidence AS avg_confidence,
                   first.avg_latency_ms AS avg_latency_ms,
                   first.validation_pass_rate AS validation_pass_rate,
                   first.table_match_rate AS table_match_rate
            """
            try:
                rows = self._storage.query(fallback_query, {})
            except Exception as e:
                logger.error(f"Failed to get fallback baselines: {e}")
                rows = []

        baselines = []
        for row in rows:
            baselines.append(
                BaselineEntry(
                    eval_type=row["eval_type"],
                    baseline_run_id=row["run_id"],
                    baseline_timestamp=_neo4j_datetime_to_iso(
                        row.get("timestamp")
                    ),
                    success_rate=row.get("success_rate", 0.0),
                    avg_confidence=row.get("avg_confidence", 0.0),
                    avg_latency_ms=row.get("avg_latency_ms", 0.0),
                    validation_pass_rate=row.get("validation_pass_rate", 0.0),
                    table_match_rate=row.get("table_match_rate", 0.0),
                )
            )

        return EvalBaselinesResponse(baselines=baselines)
