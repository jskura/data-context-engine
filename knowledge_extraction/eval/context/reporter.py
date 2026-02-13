"""Report generator — produce JSON and Markdown from evaluation reports."""

from __future__ import annotations

import json
import logging
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from .models import ContextEvalReport

logger = logging.getLogger(__name__)


class ContextReportGenerator:
    """Generate JSON and Markdown reports from context evaluation results."""

    def __init__(self, output_dir: str = "reports/context_eval"):
        self.output_dir = Path(output_dir)

    def generate(self, report: ContextEvalReport) -> tuple[Path, Path]:
        """Write JSON and Markdown reports. Returns (json_path, md_path)."""
        self.output_dir.mkdir(parents=True, exist_ok=True)

        ts = datetime.now(timezone.utc)
        ts_str = ts.strftime("%Y%m%d_%H%M%S")
        git_commit = self._get_git_commit()

        # Attach metadata
        report.metadata = {
            "timestamp": ts.isoformat(),
            "git_commit": git_commit,
            "questions_count": len({r.question_id for r in report.results}),
            "roles": sorted({r.role.value for r in report.results}),
        }

        # --- JSON ---
        json_path = self.output_dir / f"context_eval_{ts_str}.json"
        # Exclude raw_context_package from serialized results
        data = report.model_dump(exclude={"results": {"__all__": {"raw_context_package"}}})
        json_path.write_text(json.dumps(data, indent=2, default=str))

        # --- Markdown ---
        md_path = self.output_dir / f"context_eval_{ts_str}.md"
        md_path.write_text(self._render_markdown(report, git_commit, ts))

        logger.info("Reports written: %s, %s", json_path, md_path)
        return json_path, md_path

    def diff_reports(self, report_a_path: Path, report_b_path: Path) -> str:
        """Compare two JSON reports and return a human-readable diff."""
        a_data = json.loads(Path(report_a_path).read_text())
        b_data = json.loads(Path(report_b_path).read_text())

        a_summary = a_data.get("summary", {})
        b_summary = b_data.get("summary", {})

        lines = [
            "# Context Eval Report Diff",
            "",
            f"**Report A**: {Path(report_a_path).name}",
            f"**Report B**: {Path(report_b_path).name}",
            "",
            "| Metric | A | B | Delta |",
            "|--------|---|---|-------|",
        ]

        diff_keys = [
            ("success_rate", True),
            ("error_rate", True),
            ("mean_composite_score", False),
            ("mean_table_f1", False),
            ("mean_concept_f1", False),
            ("mean_column_f1", False),
            ("mean_join_coverage", False),
            ("mean_confidence", False),
            ("mean_latency_ms", False),
        ]

        for key, is_rate in diff_keys:
            a_val = a_summary.get(key, 0.0)
            b_val = b_summary.get(key, 0.0)
            delta = b_val - a_val
            sign = "+" if delta > 0 else ""
            if is_rate:
                lines.append(
                    f"| {key} | {a_val:.1%} | {b_val:.1%} | {sign}{delta:.1%} |"
                )
            else:
                lines.append(
                    f"| {key} | {a_val:.4f} | {b_val:.4f} | {sign}{delta:.4f} |"
                )

        return "\n".join(lines)

    @staticmethod
    def _render_markdown(
        report: ContextEvalReport,
        git_commit: str,
        ts: datetime,
    ) -> str:
        """Render the full Markdown report."""
        s = report.summary
        lines = [
            "# Context Package Evaluation Report",
            "",
            f"**Timestamp**: {ts.strftime('%Y-%m-%d %H:%M:%S UTC')}",
            f"**Git Commit**: {git_commit}",
            f"**Questions**: {report.metadata.get('questions_count', '?')}",
            f"**Roles**: {', '.join(report.metadata.get('roles', []))}",
            "",
            "## Summary",
            "",
            "| Metric | Value |",
            "|--------|-------|",
            f"| Total Runs | {s.get('total_runs', 0)} |",
            f"| Success Rate | {s.get('success_rate', 0):.1%} |",
            f"| Error Rate | {s.get('error_rate', 0):.1%} |",
            f"| Mean Composite | {s.get('mean_composite_score', 0):.4f} |",
            f"| Mean Table F1 | {s.get('mean_table_f1', 0):.4f} |",
            f"| Mean Concept F1 | {s.get('mean_concept_f1', 0):.4f} |",
            f"| Mean Column F1 | {s.get('mean_column_f1', 0):.4f} |",
            f"| Mean Join Coverage | {s.get('mean_join_coverage', 0):.4f} |",
            f"| Mean Semantic Coverage | {s.get('mean_semantic_coverage', 0):.4f} |",
            f"| Mean Confidence | {s.get('mean_confidence', 0):.4f} |",
            f"| Mean Latency | {s.get('mean_latency_ms', 0):.0f}ms |",
        ]

        if s.get("disambiguation_accuracy") is not None:
            lines.append(f"| Disambiguation Accuracy | {s['disambiguation_accuracy']:.1%} |")

        # By Difficulty
        lines.extend(["", "## By Difficulty", ""])
        lines.extend(_group_table(report.by_difficulty))

        # By Category
        lines.extend(["", "## By Category", ""])
        lines.extend(_group_table(report.by_category))

        # By Role
        lines.extend(["", "## By Role", ""])
        lines.extend(_group_table(report.by_role))

        # Top 10 failures
        failures = sorted(
            [r for r in report.results if r.composite_score < 0.5],
            key=lambda r: r.composite_score,
        )[:10]

        if failures:
            lines.extend(["", "## Top 10 Failures", ""])
            lines.append("| Question | Role | Composite | Table F1 | Status |")
            lines.append("|----------|------|-----------|----------|--------|")
            for r in failures:
                lines.append(
                    f"| {r.question_id} | {r.role.value} "
                    f"| {r.composite_score:.4f} "
                    f"| {r.deterministic.table_selection.f1:.4f} "
                    f"| {r.pipeline_status} |"
                )

        return "\n".join(lines) + "\n"

    @staticmethod
    def _get_git_commit() -> str:
        """Get current git commit hash."""
        try:
            return (
                subprocess.check_output(
                    ["git", "rev-parse", "--short", "HEAD"],
                    stderr=subprocess.DEVNULL,
                )
                .decode()
                .strip()
            )
        except Exception:
            return "unknown"


def _group_table(groups: dict) -> list[str]:
    """Render a group dict as a markdown table."""
    if not groups:
        return ["(no data)"]
    lines = [
        "| Group | Total | Success | Composite | Table F1 | Concept F1 | Join Cov | Latency |",
        "|-------|-------|---------|-----------|----------|------------|----------|---------|",
    ]
    for key, g in sorted(groups.items()):
        lines.append(
            f"| {key} "
            f"| {g.get('total', 0)} "
            f"| {g.get('success_rate', 0):.1%} "
            f"| {g.get('mean_composite_score', 0):.4f} "
            f"| {g.get('mean_table_f1', 0):.4f} "
            f"| {g.get('mean_concept_f1', 0):.4f} "
            f"| {g.get('mean_join_coverage', 0):.4f} "
            f"| {g.get('mean_latency_ms', 0):.0f}ms |"
        )
    return lines
