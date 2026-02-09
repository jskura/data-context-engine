"""Report generation — JSON and Markdown evaluation reports."""

import json
import subprocess
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from .models import EvalReport, PersonaRole


class ReportGenerator:
    """Generate JSON and Markdown evaluation reports."""

    def __init__(self, output_dir: str = "reports/eval"):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def generate(self, report: EvalReport) -> tuple[Path, Path]:
        """Generate both JSON and Markdown reports. Returns (json_path, md_path)."""
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        report.metadata = self._build_metadata(report)
        json_path = self._write_json(report, timestamp)
        md_path = self._write_markdown(report, timestamp)
        return json_path, md_path

    def diff_reports(self, report_a_path: Path, report_b_path: Path) -> str:
        """Compare two JSON reports and produce a diff summary."""
        a = json.loads(report_a_path.read_text())
        b = json.loads(report_b_path.read_text())

        lines = [
            "# Evaluation Diff",
            "",
            f"**A**: {report_a_path.name}",
            f"**B**: {report_b_path.name}",
            "",
            "| Metric | A | B | Delta |",
            "|--------|---|---|-------|",
        ]

        for key in [
            "success_rate",
            "clarification_rate",
            "error_rate",
            "validation_pass_rate",
            "avg_confidence",
        ]:
            val_a = a["summary"].get(key, 0)
            val_b = b["summary"].get(key, 0)
            delta = val_b - val_a
            direction = "+" if delta > 0 else ""
            lines.append(
                f"| {key} | {val_a:.2%} | {val_b:.2%} | {direction}{delta:.2%} |"
            )

        return "\n".join(lines)

    def _build_metadata(self, report: EvalReport) -> dict:
        git_commit = "unknown"
        try:
            result = subprocess.run(
                ["git", "rev-parse", "--short", "HEAD"],
                capture_output=True,
                text=True,
            )
            if result.returncode == 0:
                git_commit = result.stdout.strip()
        except Exception:
            pass

        return {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "git_commit": git_commit,
            "parameters": {
                "questions": len(
                    set(r.question_id for r in report.results)
                ),
                "roles": len(set(r.role for r in report.results)),
                "total_runs": report.summary.get("total_runs", 0),
            },
        }

    def _write_json(self, report: EvalReport, timestamp: str) -> Path:
        json_path = self.output_dir / f"eval_{timestamp}.json"
        json_path.write_text(
            report.model_dump_json(indent=2)
        )
        return json_path

    def _write_markdown(self, report: EvalReport, timestamp: str) -> Path:
        md_path = self.output_dir / f"eval_{timestamp}.md"

        s = report.summary
        lines = [
            f"# NL2SQL Evaluation Report — {report.metadata['timestamp'][:10]}",
            "",
            f"**Git Commit**: `{report.metadata['git_commit']}`",
            f"**Parameters**: {report.metadata['parameters']}",
            "",
            "---",
            "",
            "## Summary",
            "",
            "| Metric | Value |",
            "|--------|-------|",
            f"| Total Runs | {s['total_runs']} |",
            f"| Success Rate | {s['success_rate']:.1%} ({s['success_count']}/{s['total_runs']}) |",
            f"| Clarification Rate | {s['clarification_rate']:.1%} ({s['clarification_count']}/{s['total_runs']}) |",
            f"| Error Rate | {s['error_rate']:.1%} ({s['error_count']}/{s['total_runs']}) |",
            f"| Validation Pass Rate | {s['validation_pass_rate']:.1%} |",
            f"| Avg Confidence | {s['avg_confidence']:.2f} |",
            f"| Avg Latency | {s['avg_latency_ms']:.0f}ms |",
            "",
            "---",
            "",
            "## By Category",
            "",
            "| Category | Runs | Success | Clarification | Error | Avg Confidence |",
            "|----------|------|---------|---------------|-------|----------------|",
        ]

        for cat_name, cat_stats in report.by_category.items():
            lines.append(
                f"| {cat_name} | {cat_stats['total']} | "
                f"{cat_stats['success_rate']:.0%} | "
                f"{cat_stats['clarification_rate']:.0%} | "
                f"{cat_stats['error_rate']:.0%} | "
                f"{cat_stats['avg_confidence']:.2f} |"
            )

        lines += [
            "",
            "---",
            "",
            "## By Role",
            "",
            "| Role | Runs | Success | Avg Confidence |",
            "|------|------|---------|----------------|",
        ]

        for role_name, role_stats in report.by_role.items():
            lines.append(
                f"| {role_name} | {role_stats['total']} | "
                f"{role_stats['success_rate']:.0%} | "
                f"{role_stats['avg_confidence']:.2f} |"
            )

        # Top failures
        failures = [
            r for r in report.results if r.pipeline_status != "SUCCESS"
        ]
        if failures:
            fail_counts = Counter(r.question_id for r in failures)
            top_failures = fail_counts.most_common(10)

            lines += [
                "",
                "---",
                "",
                "## Top Failures (questions failing most often across roles)",
                "",
            ]
            num_roles = len(PersonaRole)
            for qid, count in top_failures:
                sample = next(r for r in failures if r.question_id == qid)
                lines.append(
                    f"- **{qid}** \"{sample.question_text}\" "
                    f"-- failed {count}/{num_roles} roles"
                )

        md_path.write_text("\n".join(lines))
        return md_path
