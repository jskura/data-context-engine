"""Report generation — JSON and Markdown evaluation reports."""

import json
import logging
import subprocess
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from .models import EvalReport, EvalType, PersonaRole

logger = logging.getLogger(__name__)


class ReportGenerator:
    """Generate JSON and Markdown evaluation reports.

    Writes to per-type output directories and optionally to Neo4j
    via EvalStorageAdapter.
    """

    EVAL_TYPE_TITLES = {
        EvalType.NL2SQL: "NL2SQL",
        EvalType.GRAPH_TRAVERSAL: "Graph Traversal",
        EvalType.CONTEXT_ASSEMBLY: "Context Assembly",
        EvalType.NL2METADATA: "NL2Metadata",
    }

    def __init__(self, output_dir: str = "reports/eval"):
        self.base_output_dir = Path(output_dir)

    def _get_output_dir(self, eval_type: EvalType) -> Path:
        """Get the per-type output directory."""
        output_dir = self.base_output_dir / eval_type.value
        output_dir.mkdir(parents=True, exist_ok=True)
        return output_dir

    def generate(
        self,
        report: EvalReport,
        storage: Optional[object] = None,
    ) -> tuple[Path, Path]:
        """Generate JSON and Markdown reports.

        Args:
            report: The evaluation report to persist.
            storage: Optional EvalStorageAdapter instance.

        Returns:
            Tuple of (json_path, md_path).
        """
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        report.metadata = self._build_metadata(report)

        output_dir = self._get_output_dir(report.eval_type)

        json_path = self._write_json(report, timestamp, output_dir)
        md_path = self._write_markdown(report, timestamp, output_dir)

        if storage is not None:
            try:
                self._write_neo4j(report, storage)
            except Exception as e:
                logger.warning(
                    f"Failed to write to Neo4j (non-fatal): {e}"
                )

        return json_path, md_path

    def _write_neo4j(
        self, report: EvalReport, storage: object
    ) -> None:
        """Store report in Neo4j via EvalStorageAdapter."""
        from .storage import EvalStorageAdapter

        if not isinstance(storage, EvalStorageAdapter):
            logger.warning(
                "storage is not an EvalStorageAdapter, skipping Neo4j write"
            )
            return

        git_info = {
            "git_commit": report.metadata.get("git_commit", "unknown"),
            "git_branch": report.metadata.get("git_branch", "unknown"),
            "git_dirty": report.metadata.get("git_dirty", False),
        }

        run_id = storage.store_run(
            report.eval_type, report, git_info
        )
        count = storage.store_results(run_id, report.results)
        logger.info(
            f"Stored in Neo4j: run={run_id}, results={count}"
        )

    def diff_reports(
        self, report_a_path: Path, report_b_path: Path
    ) -> str:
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
                f"| {key} | {val_a:.2%} | {val_b:.2%} "
                f"| {direction}{delta:.2%} |"
            )

        return "\n".join(lines)

    def _build_metadata(self, report: EvalReport) -> dict:
        """Build report metadata including git info."""
        git_commit = "unknown"
        git_branch = "unknown"
        git_dirty = False

        try:
            result = subprocess.run(
                ["git", "rev-parse", "--short", "HEAD"],
                capture_output=True,
                text=True,
                timeout=5,
            )
            if result.returncode == 0:
                git_commit = result.stdout.strip()

            result = subprocess.run(
                ["git", "rev-parse", "--abbrev-ref", "HEAD"],
                capture_output=True,
                text=True,
                timeout=5,
            )
            if result.returncode == 0:
                git_branch = result.stdout.strip()

            result = subprocess.run(
                ["git", "status", "--porcelain"],
                capture_output=True,
                text=True,
                timeout=5,
            )
            if result.returncode == 0:
                git_dirty = bool(result.stdout.strip())

        except Exception:
            pass

        return {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "eval_type": report.eval_type.value,
            "eval_version": report.eval_version,
            "git_commit": git_commit,
            "git_branch": git_branch,
            "git_dirty": git_dirty,
            "parameters": {
                "questions": len(
                    set(r.question_id for r in report.results)
                ),
                "roles": len(set(r.role for r in report.results)),
                "total_runs": report.summary.get("total_runs", 0),
            },
        }

    def _write_json(
        self, report: EvalReport, timestamp: str, output_dir: Path
    ) -> Path:
        json_path = output_dir / f"eval_{timestamp}.json"
        json_path.write_text(report.model_dump_json(indent=2))
        return json_path

    def _write_markdown(
        self, report: EvalReport, timestamp: str, output_dir: Path
    ) -> Path:
        md_path = output_dir / f"eval_{timestamp}.md"

        eval_title = self.EVAL_TYPE_TITLES.get(
            report.eval_type, report.eval_type.value
        )

        s = report.summary
        lines = [
            f"# {eval_title} Evaluation Report "
            f"-- {report.metadata['timestamp'][:10]}",
            "",
            f"**Eval Type**: `{report.eval_type.value}`",
            f"**Eval Version**: `{report.eval_version}`",
            f"**Git Commit**: `{report.metadata['git_commit']}`",
            f"**Git Branch**: `{report.metadata.get('git_branch', 'unknown')}`",
            f"**Parameters**: {report.metadata['parameters']}",
            "",
            "---",
            "",
            "## Summary",
            "",
            "| Metric | Value |",
            "|--------|-------|",
            f"| Total Runs | {s['total_runs']} |",
            f"| Success Rate | {s.get('success_rate', 0):.1%} |",
            f"| Error Rate | {s.get('error_rate', 0):.1%} |",
            f"| Avg Confidence | {s.get('avg_confidence', 0):.2f} |",
            f"| Avg Latency | {s.get('avg_latency_ms', 0):.0f}ms |",
        ]

        if report.by_category:
            lines += [
                "",
                "---",
                "",
                "## By Category",
                "",
                "| Category | Runs | Success | Error | Avg Confidence |",
                "|----------|------|---------|-------|----------------|",
            ]

            for cat_name, cat_stats in report.by_category.items():
                lines.append(
                    f"| {cat_name} | {cat_stats.get('total', 0)} | "
                    f"{cat_stats.get('success_rate', 0):.0%} | "
                    f"{cat_stats.get('error_rate', 0):.0%} | "
                    f"{cat_stats.get('avg_confidence', 0):.2f} |"
                )

        if report.by_role:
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
                    f"| {role_name} | {role_stats.get('total', 0)} | "
                    f"{role_stats.get('success_rate', 0):.0%} | "
                    f"{role_stats.get('avg_confidence', 0):.2f} |"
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
                "## Top Failures "
                "(questions failing most often across roles)",
                "",
            ]
            num_roles = len(PersonaRole)
            for qid, count in top_failures:
                sample = next(
                    r for r in failures if r.question_id == qid
                )
                lines.append(
                    f"- **{qid}** \"{sample.question_text}\" "
                    f"-- failed {count}/{num_roles} roles"
                )

        md_path.write_text("\n".join(lines))
        return md_path
