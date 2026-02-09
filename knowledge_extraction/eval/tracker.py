"""Score tracker — collect and compare evaluation scores across runs."""

import json
from datetime import datetime
from pathlib import Path
from typing import Optional


class ScoreTracker:
    """Read all eval reports and build a time-series scoreboard."""

    def __init__(self, reports_dir: str = "reports/eval"):
        self.reports_dir = Path(reports_dir)

    def get_history(self) -> list[dict]:
        """Load all JSON reports sorted by timestamp, return summary rows."""
        if not self.reports_dir.exists():
            return []

        rows = []
        for path in sorted(self.reports_dir.glob("eval_*.json")):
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
        delta["previous_file"] = prev["file"]
        delta["current_file"] = curr["file"]
        return delta

    def format_history_table(self) -> str:
        """Format score history as a readable table."""
        history = self.get_history()
        if not history:
            return "No evaluation reports found in reports/eval/"

        lines = [
            "# Eval Score History",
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

        # Add delta row if we have 2+ reports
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
                    # For rates, show as percentages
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
            return "No evaluation reports found."

        delta = self.get_delta()

        lines = [
            f"Eval Scorecard — {latest['timestamp'][:19]}",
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
