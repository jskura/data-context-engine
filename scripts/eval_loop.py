#!/usr/bin/env python3
"""NL2SQL Evaluation Loop CLI."""

import asyncio
import logging
import sys

import click

from knowledge_extraction.eval.enrichment import trigger_enrichment
from knowledge_extraction.eval.evaluator import Evaluator
from knowledge_extraction.eval.feedback import FeedbackIngestor
from knowledge_extraction.eval.models import PersonaRole, QuestionCategory
from knowledge_extraction.eval.questions import QuestionLoader
from knowledge_extraction.eval.reporter import ReportGenerator
from knowledge_extraction.eval.runner import EvalRunner
from knowledge_extraction.eval.tracker import ScoreTracker


@click.group()
def cli():
    """NL2SQL Evaluation Loop -- run, evaluate, and learn."""
    pass


@cli.command()
@click.option(
    "--category",
    type=click.Choice([c.value for c in QuestionCategory]),
    default=None,
    help="Run only this category",
)
@click.option(
    "--question",
    type=str,
    default=None,
    help="Run a single question by ID (e.g., Q1.1)",
)
@click.option(
    "--role",
    type=click.Choice([r.value for r in PersonaRole]),
    default=None,
    help="Run only this role",
)
@click.option(
    "--concurrency",
    type=int,
    default=1,
    help="Number of parallel pipeline calls",
)
@click.option(
    "--nl2sql-url",
    type=str,
    default="http://localhost:8001/api/v1",
    help="NL2SQL service base URL",
)
@click.option(
    "--graph-url",
    type=str,
    default="http://localhost:8000/api/v1",
    help="Graph API base URL",
)
@click.option(
    "--output-dir",
    type=str,
    default="reports/eval",
    help="Output directory for reports",
)
@click.option(
    "--timeout",
    type=float,
    default=30.0,
    help="Per-question timeout in seconds",
)
@click.option("--skip-feedback", is_flag=True, help="Skip feedback ingestion")
@click.option(
    "--enrich", is_flag=True, help="Trigger enrichment after feedback"
)
@click.option("--verbose", "-v", is_flag=True, help="Verbose logging")
def run(
    category,
    question,
    role,
    concurrency,
    nl2sql_url,
    graph_url,
    output_dir,
    timeout,
    skip_feedback,
    enrich,
    verbose,
):
    """Run the evaluation loop."""
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
    )
    asyncio.run(
        _run_eval(
            category=category,
            question_id=question,
            role=role,
            concurrency=concurrency,
            nl2sql_url=nl2sql_url,
            graph_url=graph_url,
            output_dir=output_dir,
            timeout=timeout,
            skip_feedback=skip_feedback,
            enrich=enrich,
        )
    )


async def _run_eval(**kwargs):
    logger = logging.getLogger("eval_loop")

    # 1. Load questions
    loader = QuestionLoader()
    questions = loader.load_all()

    if kwargs["category"]:
        questions = [
            q for q in questions if q.category.value == kwargs["category"]
        ]
    if kwargs["question_id"]:
        questions = [
            q for q in questions if q.id == kwargs["question_id"]
        ]

    if not questions:
        logger.error("No questions matched filters")
        sys.exit(1)

    roles = None
    if kwargs["role"]:
        roles = [PersonaRole(kwargs["role"])]

    total = len(questions) * len(roles or PersonaRole)
    logger.info(
        f"Starting evaluation: {len(questions)} questions x "
        f"{len(roles or PersonaRole)} roles = {total} runs"
    )

    # 2. Pre-flight health check
    async with EvalRunner(
        nl2sql_base_url=kwargs["nl2sql_url"],
        timeout=kwargs["timeout"],
        concurrency=kwargs["concurrency"],
    ) as runner:
        if not await runner.health_check():
            logger.error(
                f"NL2SQL service not reachable at {kwargs['nl2sql_url']}"
            )
            sys.exit(1)

        # 3. Run evaluation
        def progress(done, total, qid, role_name):
            logger.info(f"[{done}/{total}] {qid} ({role_name})")

        results = await runner.run_all(
            questions, roles, progress_callback=progress
        )

    # 4. Evaluate
    evaluator = Evaluator()
    report = evaluator.evaluate(results, questions)

    # 5. Generate reports
    reporter = ReportGenerator(output_dir=kwargs["output_dir"])
    json_path, md_path = reporter.generate(report)
    logger.info(f"Reports written to:\n  JSON: {json_path}\n  Markdown: {md_path}")

    # 6. Submit feedback
    if not kwargs["skip_feedback"]:
        session_id = f"eval_{json_path.stem}"
        ingestor = FeedbackIngestor(
            nl2sql_base_url=kwargs["nl2sql_url"],
            graph_api_base_url=kwargs["graph_url"],
        )
        nl2sql_ok, graph_ok = await ingestor.submit_all(results, session_id)
        logger.info(
            f"Feedback submitted: {nl2sql_ok} to NL2SQL, {graph_ok} to Graph API"
        )

    # 7. Trigger enrichment
    if kwargs["enrich"]:
        logger.info("Triggering enrichment pipeline...")
        success = trigger_enrichment()
        if success:
            logger.info("Enrichment completed")
        else:
            logger.warning("Enrichment failed (non-fatal)")

    # 8. Print summary
    s = report.summary
    click.echo(f"\n{'=' * 60}")
    click.echo(f"Evaluation Complete: {s['total_runs']} runs")
    click.echo(
        f"  Success:        {s['success_rate']:.1%} ({s['success_count']}/{s['total_runs']})"
    )
    click.echo(f"  Clarification:  {s['clarification_rate']:.1%}")
    click.echo(f"  Errors:         {s['error_rate']:.1%}")
    click.echo(f"  Validation:     {s['validation_pass_rate']:.1%}")
    click.echo(f"  Avg Confidence: {s['avg_confidence']:.2f}")
    click.echo(f"  Avg Latency:    {s['avg_latency_ms']:.0f}ms")
    click.echo(f"{'=' * 60}")


@cli.command()
@click.option(
    "--output-dir",
    type=str,
    default="reports/eval",
    help="Reports directory",
)
def history(output_dir):
    """Show score history across all evaluation runs."""
    tracker = ScoreTracker(reports_dir=output_dir)
    click.echo(tracker.format_history_table())


@cli.command()
@click.option(
    "--output-dir",
    type=str,
    default="reports/eval",
    help="Reports directory",
)
def scores(output_dir):
    """Show latest scorecard with delta from previous run."""
    tracker = ScoreTracker(reports_dir=output_dir)
    click.echo(tracker.format_latest_scorecard())


@cli.command()
@click.argument("report_a", type=click.Path(exists=True))
@click.argument("report_b", type=click.Path(exists=True))
def diff(report_a, report_b):
    """Compare two evaluation reports."""
    from pathlib import Path

    reporter = ReportGenerator()
    result = reporter.diff_reports(Path(report_a), Path(report_b))
    click.echo(result)


if __name__ == "__main__":
    cli()
