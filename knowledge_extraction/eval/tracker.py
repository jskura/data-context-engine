"""Score tracker — collect and compare evaluation scores across runs."""

import json
import logging
from pathlib import Path
from typing import Optional

from .models import EvalType

logger = logging.getLogger(__name__)


class ScoreTracker:
    """Read eval results and build a time-series scoreboard.

    Primary data source: Neo4j eval database (via EvalStorageAdapter).
    Fallback: JSON report files in reports/eval/{type}/.
    """

    def __init__(
        self,
        reports_dir: str = "reports/eval",
        storage: Optional[object] = None,
        eval_type: EvalType = EvalType.NL2SQL,
    ):
        self.base_reports_dir = Path(reports_dir)
        self._storage = storage
        self._eval_type = eval_type

    @property
    def reports_dir(self) -> Path:
        """Per-type reports directory with legacy fallback."""
        typed_dir = self.base_reports_dir / self._eval_type.value
        if typed_dir.exists():
            return typed_dir
        return self.base_reports_dir

    def get_history(self) -> list[dict]:
        """Load all reports sorted by timestamp."""
        if self._storage is not None:
            try:
                return self._get_history_from_neo4j()
            except Exception as e:
                logger.warning(
                    f"Neo4j read failed, falling back to JSON: {e}"
                )

        return self._get_history_from_json()

    def _get_history_from_neo4j(self) -> list[dict]:
        """Read history from Neo4j eval database."""
        from .storage import EvalStorageAdapter

        if not isinstance(self._storage, EvalStorageAdapter):
            raise TypeError("storage must be an EvalStorageAdapter")

        runs = self._storage.get_runs(
            eval_type=self._eval_type, limit=100
        )

        rows = []
        for run in reversed(runs):  # Oldest first for history
            rows.append({
                "run_id": run.get("run_id", ""),
                "file": run.get("run_id", ""),
                "timestamp": run.get("timestamp", ""),
                "git_commit": run.get("git_commit", "unknown"),
                "total_runs": run.get("total_runs", 0),
                "success_rate": run.get("success_rate", 0),
                "clarification_rate": run.get("clarification_rate", 0),
                "error_rate": run.get("error_rate", 0),
                "validation_pass_rate": run.get("validation_pass_rate", 0),
                "table_match_rate": run.get("table_match_rate", 0),
                "avg_confidence": run.get("avg_confidence", 0),
                "avg_latency_ms": run.get("avg_latency_ms", 0),
                "questions": run.get("questions", 0),
                "roles": run.get("roles", 0),
            })

        return rows

    def _get_history_from_json(self) -> list[dict]:
        """Read history from JSON report files (fallback)."""
        reports_dir = self.reports_dir
        if not reports_dir.exists():
            return []

        rows = []
        for path in sorted(reports_dir.glob("eval_*.json")):
            try:
                data = json.loads(path.read_text())
                summary = data.get("summary", {})
                metadata = data.get("metadata", {})
                rows.append({
                    "file": path.name,
                    "timestamp": metadata.get("timestamp", ""),
                    "git_commit": metadata.get("git_commit", "unknown"),
                    "total_runs": summary.get("total_runs", 0),
                    "success_rate": summary.get("success_rate", 0),
                    "clarification_rate": summary.get("clarification_rate", 0),
                    "error_rate": summary.get("error_rate", 0),
                    "validation_pass_rate": summary.get("validation_pass_rate", 0),
                    "table_match_rate": summary.get("table_match_rate", 0),
                    "avg_confidence": summary.get("avg_confidence", 0),
                    "avg_latency_ms": summary.get("avg_latency_ms", 0),
                    "questions": metadata.get("parameters", {}).get("questions", 0),
                    "roles": metadata.get("parameters", {}).get("roles", 0),
                })
            except (json.JSONDecodeError, KeyError):
                continue

        return rows

    def get_latest(self) -> Optional[dict]:
        """Get the most recent report summary."""
        history = self.get_history()
        return history[-1] if history else None

    def get_delta(self) -> Optional[dict]:
        """Compare latest run to previous run, return deltas."""
        history = self.get_history()
        if len(history) < 2:
            return None

        prev, curr = history[-2], history[-1]
        delta = {}
        for key in [
            "success_rate", "clarification_rate", "error_rate",
            "validation_pass_rate", "table_match_rate",
            "avg_confidence", "avg_latency_ms",
        ]:
            old_val = prev.get(key, 0)
            new_val = curr.get(key, 0)
            delta[key] = {
                "previous": old_val,
                "current": new_val,
                "delta": new_val - old_val,
            }
        delta["previous_file"] = prev.get("file", "")
        delta["current_file"] = curr.get("file", "")
        return delta

    def format_history_table(self) -> str:
        """Format score history as a readable table."""
        history = self.get_history()
        if not history:
            return (
                f"No evaluation reports found for type "
                f"'{self._eval_type.value}'"
            )

        lines = [
            f"# Eval Score History ({self._eval_type.value})",
            "",
            "| # | Timestamp           | Commit  | Runs | Success | Clarify | Error | Valid | TableMatch | Confidence | Latency |",
            "|---|---------------------|---------|------|---------|---------|-------|-------|------------|------------|---------|",
        ]

        for i, row in enumerate(history, 1):
            ts = row["timestamp"][:19] if row["timestamp"] else "?"
            lines.append(
                f"| {i} "
                f"| {ts} "
                f"| {row['git_commit'][:7]} "
                f"| {row['total_runs']} "
                f"| {row['success_rate']:.1%} "
                f"| {row['clarification_rate']:.1%} "
                f"| {row['error_rate']:.1%} "
                f"| {row['validation_pass_rate']:.1%} "
                f"| {row['table_match_rate']:.1%} "
                f"| {row['avg_confidence']:.2f} "
                f"| {row['avg_latency_ms']:.0f}ms |"
            )

        if len(history) >= 2:
            delta = self.get_delta()
            if delta:
                lines.append("")
                lines.append("### Latest vs Previous")
                lines.append("")
                lines.append("| Metric | Previous | Current | Delta |")
                lines.append("|--------|----------|---------|-------|")
                for key in [
                    "success_rate", "clarification_rate", "error_rate",
                    "validation_pass_rate", "table_match_rate", "avg_confidence",
                ]:
                    d = delta[key]
                    sign = "+" if d["delta"] > 0 else ""
                    if key.endswith("_rate"):
                        lines.append(
                            f"| {key} | {d['previous']:.1%} | {d['current']:.1%} | {sign}{d['delta']:.1%} |"
                        )
                    else:
                        lines.append(
                            f"| {key} | {d['previous']:.2f} | {d['current']:.2f} | {sign}{d['delta']:.2f} |"
                        )

        return "\n".join(lines)

    def format_latest_scorecard(self) -> str:
        """Format the latest run as a compact scorecard."""
        latest = self.get_latest()
        if not latest:
            return f"No evaluation reports found for type '{self._eval_type.value}'."

        delta = self.get_delta()

        lines = [
            f"Eval Scorecard ({self._eval_type.value}) — {latest['timestamp'][:19]}",
            f"  Git: {latest['git_commit']}  Runs: {latest['total_runs']} ({latest['questions']}Q x {latest['roles']}R)",
            "",
        ]

        metrics = [
            ("Success Rate", "success_rate", True),
            ("Clarification", "clarification_rate", True),
            ("Error Rate", "error_rate", True),
            ("Validation Pass", "validation_pass_rate", True),
            ("Table Match", "table_match_rate", True),
            ("Avg Confidence", "avg_confidence", False),
            ("Avg Latency", "avg_latency_ms", False),
        ]

        for label, key, is_rate in metrics:
            val = latest[key]
            val_str = f"{val:.1%}" if is_rate else (f"{val:.2f}" if key == "avg_confidence" else f"{val:.0f}ms")

            delta_str = ""
            if delta and key in delta:
                d = delta[key]["delta"]
                if d != 0:
                    sign = "+" if d > 0 else ""
                    if is_rate:
                        delta_str = f"  ({sign}{d:.1%})"
                    elif key == "avg_confidence":
                        delta_str = f"  ({sign}{d:.2f})"
                    else:
                        delta_str = f"  ({sign}{d:.0f}ms)"

            lines.append(f"  {label:20s} {val_str:>8s}{delta_str}")

        return "\n".join(lines)
