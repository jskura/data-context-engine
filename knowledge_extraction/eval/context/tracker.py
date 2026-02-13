"""Score tracker for context package evaluation — mirrors knowledge_extraction/eval/tracker.py."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Optional


class ContextScoreTracker:
    """Read context eval reports and build a time-series scoreboard."""

    def __init__(self, reports_dir: str = "reports/context_eval"):
        self.reports_dir = Path(reports_dir)

    def get_history(self) -> list[dict]:
        """Load all context_eval_*.json reports sorted by timestamp, return summary rows."""
        if not self.reports_dir.exists():
            return []

        rows = []
        for path in sorted(self.reports_dir.glob("context_eval_*.json")):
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
                    "error_rate": summary.get("error_rate", 0),
                    "mean_composite_score": summary.get("mean_composite_score", 0),
                    "mean_table_f1": summary.get("mean_table_f1", 0),
                    "mean_concept_f1": summary.get("mean_concept_f1", 0),
                    "mean_join_coverage": summary.get("mean_join_coverage", 0),
                    "mean_confidence": summary.get("mean_confidence", 0),
                    "mean_latency_ms": summary.get("mean_latency_ms", 0),
                    "questions": metadata.get("questions_count", 0),
                    "roles": metadata.get("roles", []),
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
            "success_rate", "error_rate",
            "mean_composite_score", "mean_table_f1", "mean_concept_f1",
            "mean_join_coverage", "mean_confidence", "mean_latency_ms",
        ]:
            old_val = prev.get(key, 0)
            new_val = curr.get(key, 0)
            delta[key] = {
                "previous": old_val,
                "current": new_val,
                "delta": new_val - old_val,
            }
        delta["previous_file"] = prev["file"]
        delta["current_file"] = curr["file"]
        return delta

    def format_history_table(self) -> str:
        """Format score history as a readable markdown table."""
        history = self.get_history()
        if not history:
            return "No context eval reports found in reports/context_eval/"

        lines = [
            "# Context Eval Score History",
            "",
            "| # | Timestamp           | Commit  | Runs | Success | Error | Composite | Table F1 | Concept F1 | Join Cov | Confidence | Latency |",
            "|---|---------------------|---------|------|---------|-------|-----------|----------|------------|----------|------------|---------|",
        ]

        for i, row in enumerate(history, 1):
            ts = row["timestamp"][:19] if row["timestamp"] else "?"
            lines.append(
                f"| {i} "
                f"| {ts} "
                f"| {row['git_commit'][:7]} "
                f"| {row['total_runs']} "
                f"| {row['success_rate']:.1%} "
                f"| {row['error_rate']:.1%} "
                f"| {row['mean_composite_score']:.4f} "
                f"| {row['mean_table_f1']:.4f} "
                f"| {row['mean_concept_f1']:.4f} "
                f"| {row['mean_join_coverage']:.4f} "
                f"| {row['mean_confidence']:.4f} "
                f"| {row['mean_latency_ms']:.0f}ms |"
            )

        # Add delta section if 2+ reports
        if len(history) >= 2:
            delta = self.get_delta()
            if delta:
                lines.extend(["", "### Latest vs Previous", ""])
                lines.append("| Metric | Previous | Current | Delta |")
                lines.append("|--------|----------|---------|-------|")
                for key in [
                    "success_rate", "error_rate",
                    "mean_composite_score", "mean_table_f1", "mean_concept_f1",
                    "mean_join_coverage", "mean_confidence", "mean_latency_ms",
                ]:
                    d = delta[key]
                    sign = "+" if d["delta"] > 0 else ""
                    if key.endswith("_rate"):
                        lines.append(
                            f"| {key} | {d['previous']:.1%} | {d['current']:.1%} | {sign}{d['delta']:.1%} |"
                        )
                    elif key == "mean_latency_ms":
                        lines.append(
                            f"| {key} | {d['previous']:.0f}ms | {d['current']:.0f}ms | {sign}{d['delta']:.0f}ms |"
                        )
                    else:
                        lines.append(
                            f"| {key} | {d['previous']:.4f} | {d['current']:.4f} | {sign}{d['delta']:.4f} |"
                        )

        return "\n".join(lines)

    def format_latest_scorecard(self) -> str:
        """Format the latest run as a compact scorecard with delta indicators."""
        latest = self.get_latest()
        if not latest:
            return "No context eval reports found."

        delta = self.get_delta()

        roles_str = ", ".join(latest["roles"]) if latest["roles"] else "?"
        lines = [
            f"Context Eval Scorecard — {latest['timestamp'][:19]}",
            f"  Git: {latest['git_commit']}  Runs: {latest['total_runs']} ({latest['questions']}Q x [{roles_str}])",
            "",
        ]

        metrics = [
            ("Success Rate", "success_rate", "rate"),
            ("Error Rate", "error_rate", "rate"),
            ("Composite Score", "mean_composite_score", "score"),
            ("Table F1", "mean_table_f1", "score"),
            ("Concept F1", "mean_concept_f1", "score"),
            ("Join Coverage", "mean_join_coverage", "score"),
            ("Confidence", "mean_confidence", "score"),
            ("Latency", "mean_latency_ms", "latency"),
        ]

        for label, key, fmt_type in metrics:
            val = latest[key]
            if fmt_type == "rate":
                val_str = f"{val:.1%}"
            elif fmt_type == "latency":
                val_str = f"{val:.0f}ms"
            else:
                val_str = f"{val:.4f}"

            delta_str = ""
            if delta and key in delta:
                d = delta[key]["delta"]
                if d != 0:
                    sign = "+" if d > 0 else ""
                    if fmt_type == "rate":
                        delta_str = f"  ({sign}{d:.1%})"
                    elif fmt_type == "latency":
                        delta_str = f"  ({sign}{d:.0f}ms)"
                    else:
                        delta_str = f"  ({sign}{d:.4f})"

            lines.append(f"  {label:20s} {val_str:>10s}{delta_str}")

        return "\n".join(lines)
