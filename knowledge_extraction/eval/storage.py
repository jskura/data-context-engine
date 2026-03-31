"""Neo4j storage adapter for evaluation results.

Stores eval runs and results in a separate Neo4j database ('eval')
completely isolated from the knowledge graph ('neo4j' database).

Fallback: If Neo4j Community Edition is detected (no multi-database
support), uses label-based isolation within the 'neo4j' database.
"""

from __future__ import annotations

import logging
import subprocess
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from .models import EvalReport, EvalRunResult, EvalType

logger = logging.getLogger(__name__)

# Schema version -- increment when node properties change
EVAL_SCHEMA_VERSION = "1.0"


class EvalStorageAdapter:
    """Manages Neo4j storage for evaluation results.

    Connects to the same Neo4j instance as the knowledge graph but
    uses a separate database ('eval') for complete isolation.

    Usage:
        with EvalStorageAdapter() as storage:
            run_id = storage.store_run(eval_type, report, git_info)
            count = storage.store_results(run_id, report.results)
            runs = storage.get_runs(EvalType.NL2SQL, limit=10)
    """

    # Neo4j constraints and indexes for the eval database
    SCHEMA_DDL = [
        "CREATE CONSTRAINT eval_run_id IF NOT EXISTS "
        "FOR (r:EvalRun) REQUIRE r.run_id IS UNIQUE",
        "CREATE INDEX eval_run_type_ts IF NOT EXISTS "
        "FOR (r:EvalRun) ON (r.eval_type, r.timestamp)",
        "CREATE INDEX eval_result_qid IF NOT EXISTS "
        "FOR (r:EvalResult) ON (r.question_id, r.role)",
    ]

    def __init__(
        self,
        uri: str = "bolt://localhost:7687",
        username: str = "neo4j",
        password: str = "knowledge_graph_password",
        database: str = "eval",
    ):
        self._uri = uri
        self._username = username
        self._password = password
        self._target_database = database
        self._active_database: str | None = None
        self._driver = None
        self._multi_db_supported: bool = True

    def __enter__(self):
        self.connect()
        return self

    def __exit__(self, *args):
        self.close()

    def connect(self) -> None:
        """Establish connection and ensure schema exists."""
        if self._driver is not None:
            return

        try:
            from neo4j import GraphDatabase
            from neo4j.exceptions import ServiceUnavailable

            self._driver = GraphDatabase.driver(
                self._uri,
                auth=(self._username, self._password),
                max_connection_pool_size=5,
            )
            self._driver.verify_connectivity()
            logger.info(f"Connected to Neo4j at {self._uri}")
        except Exception as e:
            raise ConnectionError(
                f"Cannot connect to Neo4j at {self._uri}: {e}"
            )

        self._ensure_database()
        self._ensure_schema()

    def close(self) -> None:
        """Close the Neo4j driver."""
        if self._driver:
            try:
                self._driver.close()
            except Exception as e:
                logger.warning(f"Error closing Neo4j connection: {e}")
            finally:
                self._driver = None
                self._active_database = None

    def _ensure_database(self) -> None:
        """Create the eval database if it does not exist."""
        from neo4j.exceptions import ClientError

        if self._target_database == "neo4j":
            self._active_database = "neo4j"
            self._multi_db_supported = True
            return

        try:
            with self._driver.session(database="system") as session:
                result = session.run("SHOW DATABASES")
                existing_dbs = {record["name"] for record in result}

                if self._target_database not in existing_dbs:
                    session.run(
                        f"CREATE DATABASE `{self._target_database}` "
                        f"IF NOT EXISTS"
                    )
                    logger.info(
                        f"Created Neo4j database: {self._target_database}"
                    )
                else:
                    logger.info(
                        f"Neo4j database exists: {self._target_database}"
                    )

            self._active_database = self._target_database
            self._multi_db_supported = True

        except ClientError as e:
            if "Unsupported" in str(e) or "administration" in str(e).lower():
                logger.warning(
                    "Neo4j multi-database not supported "
                    "(Community Edition?). Using 'neo4j' database "
                    "with label-based isolation."
                )
                self._active_database = "neo4j"
                self._multi_db_supported = False
            else:
                raise

    def _ensure_schema(self) -> None:
        """Create constraints and indexes in the eval database."""
        from neo4j.exceptions import ClientError

        with self._driver.session(
            database=self._active_database
        ) as session:
            for ddl in self.SCHEMA_DDL:
                try:
                    session.run(ddl)
                except ClientError as e:
                    if "already exists" not in str(e).lower():
                        logger.warning(f"Schema DDL warning: {e}")

        logger.info(
            f"Eval schema ensured in database: {self._active_database}"
        )

    # ─── Write Operations ────────────────────────────────────────────

    def store_run(
        self,
        eval_type: EvalType,
        report: EvalReport,
        git_info: dict | None = None,
        extra_properties: dict | None = None,
    ) -> str:
        """Store an evaluation run summary as an :EvalRun node.

        Args:
            eval_type: The type of evaluation.
            report: The evaluation report (EvalReport or compatible).
            git_info: Git metadata (auto-collected if None).
            extra_properties: Additional properties to store on the node
                (e.g., context-assembly-specific metrics like composite_score).

        Returns:
            The generated run_id string.
        """
        if git_info is None:
            git_info = self._collect_git_info()

        timestamp = datetime.now(timezone.utc)
        run_id = (
            f"eval_{eval_type.value}_"
            f"{timestamp.strftime('%Y%m%d_%H%M%S')}"
        )

        summary = report.summary
        properties = {
            "run_id": run_id,
            "eval_type": eval_type.value,
            "eval_version": getattr(report, "eval_version", "1.0"),
            "timestamp": timestamp.isoformat(),
            "git_commit": git_info.get("git_commit", "unknown"),
            "git_branch": git_info.get("git_branch", "unknown"),
            "git_dirty": git_info.get("git_dirty", False),
            "total_runs": summary.get("total_runs", 0),
            "questions": len(
                set(r.question_id for r in report.results)
            ),
            "roles": len(set(r.role for r in report.results)),
            "success_rate": summary.get("success_rate", 0),
            "clarification_rate": summary.get("clarification_rate", 0),
            "error_rate": summary.get("error_rate", 0),
            "validation_pass_rate": summary.get("validation_pass_rate", 0),
            "table_match_rate": summary.get("table_match_rate", 0),
            "avg_confidence": summary.get("avg_confidence", 0),
            "avg_latency_ms": summary.get("avg_latency_ms", 0),
        }

        if extra_properties:
            properties.update(extra_properties)

        query = """
        CREATE (r:EvalRun $props)
        RETURN r.run_id AS run_id
        """

        with self._driver.session(
            database=self._active_database
        ) as session:
            result = session.run(query, props=properties)
            record = result.single()
            logger.info(f"Stored eval run: {record['run_id']}")
            return record["run_id"]

    def store_results(
        self, run_id: str, results: list[EvalRunResult] | list[dict]
    ) -> int:
        """Store evaluation results as :EvalResult nodes linked to the run.

        Args:
            run_id: The run_id to link results to.
            results: Either a list of EvalRunResult objects or pre-built dicts.
                Using dicts allows callers (e.g., context eval) to store
                domain-specific fields without converting to EvalRunResult.

        Returns:
            Number of results stored.
        """
        if not results:
            return 0

        result_dicts = []
        for r in results:
            if isinstance(r, dict):
                result_dicts.append(r)
            else:
                result_dicts.append({
                    "question_id": r.question_id,
                    "question_text": r.question_text,
                    "category": r.category.value if hasattr(r.category, 'value') else str(r.category),
                    "role": r.role.value if hasattr(r.role, 'value') else str(r.role),
                    "eval_type": r.eval_type.value if hasattr(r.eval_type, 'value') else str(r.eval_type),
                    "pipeline_status": r.pipeline_status,
                    "confidence": r.confidence,
                    "total_time_ms": r.total_time_ms,
                    "concepts_extracted": r.concepts_extracted,
                    "ambiguities_detected": r.ambiguities_detected,
                    "clarification_question": r.clarification_question,
                    "tables_selected": r.tables_selected,
                    "join_paths_found": r.join_paths_found,
                    "validation_pass": r.validation_pass,
                    "validation_errors": r.validation_errors,
                    "table_match": r.table_match,
                    "disambiguation_correct": r.disambiguation_correct,
                    "error_message": r.error_message,
                    "request_id": r.request_id,
                    "sql": r.sql,
                    "explanation": r.explanation,
                })

        query = """
        MATCH (run:EvalRun {run_id: $run_id})
        UNWIND $results AS res
        CREATE (run)-[:HAS_RESULT]->(r:EvalResult)
        SET r = res
        RETURN count(r) AS stored
        """

        with self._driver.session(
            database=self._active_database
        ) as session:
            result = session.run(
                query, run_id=run_id, results=result_dicts
            )
            record = result.single()
            stored = record["stored"]
            logger.info(
                f"Stored {stored} eval results for run {run_id}"
            )
            return stored

    # ─── Read Operations ─────────────────────────────────────────────

    def get_runs(
        self,
        eval_type: EvalType | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> list[dict]:
        """Get evaluation runs, optionally filtered by type."""
        if eval_type:
            query = """
            MATCH (r:EvalRun {eval_type: $eval_type})
            RETURN r
            ORDER BY r.timestamp DESC
            SKIP $offset LIMIT $limit
            """
            params = {
                "eval_type": eval_type.value,
                "limit": limit,
                "offset": offset,
            }
        else:
            query = """
            MATCH (r:EvalRun)
            RETURN r
            ORDER BY r.timestamp DESC
            SKIP $offset LIMIT $limit
            """
            params = {"limit": limit, "offset": offset}

        with self._driver.session(
            database=self._active_database
        ) as session:
            result = session.run(query, **params)
            return [dict(record["r"]) for record in result]

    def get_run(self, run_id: str) -> dict | None:
        """Get a single evaluation run by run_id."""
        query = """
        MATCH (r:EvalRun {run_id: $run_id})
        RETURN r
        """

        with self._driver.session(
            database=self._active_database
        ) as session:
            result = session.run(query, run_id=run_id)
            record = result.single()
            return dict(record["r"]) if record else None

    def get_results(
        self,
        run_id: str,
        category: str | None = None,
        role: str | None = None,
        status: str | None = None,
    ) -> list[dict]:
        """Get evaluation results for a specific run with optional filters."""
        where_clauses = ["run.run_id = $run_id"]
        params: dict[str, Any] = {"run_id": run_id}

        if category:
            where_clauses.append("res.category = $category")
            params["category"] = category
        if role:
            where_clauses.append("res.role = $role")
            params["role"] = role
        if status:
            where_clauses.append("res.pipeline_status = $status")
            params["status"] = status

        where = " AND ".join(where_clauses)

        query = f"""
        MATCH (run:EvalRun)-[:HAS_RESULT]->(res:EvalResult)
        WHERE {where}
        RETURN res
        ORDER BY res.question_id, res.role
        """

        with self._driver.session(
            database=self._active_database
        ) as session:
            result = session.run(query, **params)
            return [dict(record["res"]) for record in result]

    def get_trends(
        self,
        eval_type: EvalType,
        days: int = 30,
    ) -> list[dict]:
        """Get time-series trend data for an evaluation type."""
        query = """
        MATCH (r:EvalRun {eval_type: $eval_type})
        WHERE r.timestamp >= $since
        RETURN r.timestamp AS timestamp,
               r.git_commit AS git_commit,
               r.eval_type AS eval_type,
               r.success_rate AS success_rate,
               r.avg_confidence AS avg_confidence,
               r.avg_latency_ms AS avg_latency_ms,
               r.validation_pass_rate AS validation_pass_rate,
               r.table_match_rate AS table_match_rate,
               r.total_runs AS total_runs,
               r.run_id AS run_id
        ORDER BY r.timestamp ASC
        """

        since = (
            datetime.now(timezone.utc) - timedelta(days=days)
        ).isoformat()

        with self._driver.session(
            database=self._active_database
        ) as session:
            result = session.run(
                query,
                eval_type=eval_type.value,
                since=since,
            )
            return [dict(record) for record in result]

    def get_baselines(self, eval_type: EvalType) -> dict | None:
        """Get baseline scores for an evaluation type."""
        query_baseline = """
        MATCH (r:EvalRun {eval_type: $eval_type, is_baseline: true})
        RETURN r
        LIMIT 1
        """

        query_first = """
        MATCH (r:EvalRun {eval_type: $eval_type})
        RETURN r
        ORDER BY r.timestamp ASC
        LIMIT 1
        """

        with self._driver.session(
            database=self._active_database
        ) as session:
            result = session.run(
                query_baseline, eval_type=eval_type.value
            )
            record = result.single()
            if record:
                return dict(record["r"])

            result = session.run(
                query_first, eval_type=eval_type.value
            )
            record = result.single()
            return dict(record["r"]) if record else None

    def set_baseline(
        self, eval_type: EvalType, run_id: str
    ) -> bool:
        """Mark a specific run as the baseline for an evaluation type."""
        query = """
        MATCH (old:EvalRun {eval_type: $eval_type, is_baseline: true})
        SET old.is_baseline = null
        WITH count(old) AS cleared
        MATCH (r:EvalRun {run_id: $run_id, eval_type: $eval_type})
        SET r.is_baseline = true
        RETURN r.run_id AS run_id
        """

        with self._driver.session(
            database=self._active_database
        ) as session:
            result = session.run(
                query,
                eval_type=eval_type.value,
                run_id=run_id,
            )
            record = result.single()
            if record:
                logger.info(
                    f"Set baseline for {eval_type.value}: {run_id}"
                )
                return True
            return False

    def get_run_count(self, eval_type: EvalType | None = None) -> int:
        """Get total number of runs, optionally filtered by type."""
        if eval_type:
            query = """
            MATCH (r:EvalRun {eval_type: $eval_type})
            RETURN count(r) AS total
            """
            params = {"eval_type": eval_type.value}
        else:
            query = """
            MATCH (r:EvalRun)
            RETURN count(r) AS total
            """
            params = {}

        with self._driver.session(
            database=self._active_database
        ) as session:
            result = session.run(query, **params)
            record = result.single()
            return record["total"] if record else 0

    # ─── Helpers ─────────────────────────────────────────────────────

    @staticmethod
    def _collect_git_info() -> dict:
        """Collect git commit, branch, and dirty status."""
        info = {
            "git_commit": "unknown",
            "git_branch": "unknown",
            "git_dirty": False,
        }

        try:
            result = subprocess.run(
                ["git", "rev-parse", "--short", "HEAD"],
                capture_output=True,
                text=True,
                timeout=5,
            )
            if result.returncode == 0:
                info["git_commit"] = result.stdout.strip()

            result = subprocess.run(
                ["git", "rev-parse", "--abbrev-ref", "HEAD"],
                capture_output=True,
                text=True,
                timeout=5,
            )
            if result.returncode == 0:
                info["git_branch"] = result.stdout.strip()

            result = subprocess.run(
                ["git", "status", "--porcelain"],
                capture_output=True,
                text=True,
                timeout=5,
            )
            if result.returncode == 0:
                info["git_dirty"] = bool(result.stdout.strip())

        except Exception:
            pass

        return info

    @property
    def is_connected(self) -> bool:
        """Check if the adapter has an active connection."""
        return self._driver is not None

    @property
    def active_database(self) -> str | None:
        """Return the database currently in use."""
        return self._active_database
