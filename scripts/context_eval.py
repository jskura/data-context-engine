#!/usr/bin/env python3
"""Context Package Evaluation CLI.

Run, score, and track context package assembly evaluations across
40 questions × 6 persona roles.

Usage:
    python scripts/context_eval.py run --verbose
    python scripts/context_eval.py run --category single_metric_lookup --role SALES
    python scripts/context_eval.py run --question CPE-01
    python scripts/context_eval.py history
    python scripts/context_eval.py scores
    python scripts/context_eval.py diff reports/a.json reports/b.json
    python scripts/context_eval.py compare-strategies
"""

from __future__ import annotations

import asyncio
import json
import logging
import sys
from pathlib import Path

import click

from knowledge_extraction.eval.context.evaluator import ContextEvalEvaluator
from knowledge_extraction.eval.context.feedback import ContextFeedbackIngestor
from knowledge_extraction.eval.context.models import (
    ContextEvalCategory,
    ContextEvalReport,
    Difficulty,
)
from knowledge_extraction.eval.context.questions import ContextQuestionLoader
from knowledge_extraction.eval.context.reporter import ContextReportGenerator
from knowledge_extraction.eval.context.runner import ContextEvalRunner
from knowledge_extraction.eval.context.tracker import ContextScoreTracker
from knowledge_extraction.eval.models import PersonaRole

logger = logging.getLogger("context_eval")


# ---------------------------------------------------------------------------
# CLI group
# ---------------------------------------------------------------------------


@click.group()
def cli():
    """Context Package Evaluation -- run, score, and track."""


# ---------------------------------------------------------------------------
# run command
# ---------------------------------------------------------------------------


@cli.command()
@click.option(
    "--category",
    type=click.Choice([c.value for c in ContextEvalCategory]),
    default=None,
    help="Run only this category",
)
@click.option(
    "--question",
    type=str,
    default=None,
    help="Run a single question by ID (e.g., CPE-01)",
)
@click.option(
    "--difficulty",
    type=click.Choice([d.value for d in Difficulty]),
    default=None,
    help="Filter by difficulty level",
)
@click.option(
    "--role",
    type=click.Choice([r.value for r in PersonaRole]),
    default=None,
    help="Run only this role",
)
@click.option(
    "--strategy",
    type=click.Choice(["regex", "embedding", "llm_hybrid"]),
    default=None,
    help="Concept extraction strategy",
)
@click.option(
    "--embedding-mode",
    type=str,
    default="semantic",
    help="Embedding mode (default: semantic)",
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
    default="reports/context_eval",
    help="Output directory for reports",
)
@click.option(
    "--timeout",
    type=float,
    default=15.0,
    help="Per-question timeout in seconds",
)
@click.option(
    "--concurrency",
    type=int,
    default=1,
    help="Number of parallel API calls",
)
@click.option("--skip-llm-judge", is_flag=True, help="Skip LLM-as-judge evaluation")
@click.option("--skip-e2e", is_flag=True, help="Skip E2E feasibility test")
@click.option("--skip-feedback", is_flag=True, help="Skip feedback submission")
@click.option("--verbose", "-v", is_flag=True, help="Verbose logging")
def run(
    category,
    question,
    difficulty,
    role,
    strategy,
    embedding_mode,
    graph_url,
    output_dir,
    timeout,
    concurrency,
    skip_llm_judge,
    skip_e2e,
    skip_feedback,
    verbose,
):
    """Run the context package evaluation loop."""
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    asyncio.run(
        _run_eval(
            category=category,
            question_id=question,
            difficulty=difficulty,
            role=role,
            strategy=strategy,
            embedding_mode=embedding_mode,
            graph_url=graph_url,
            output_dir=output_dir,
            timeout=timeout,
            concurrency=concurrency,
            skip_llm_judge=skip_llm_judge,
            skip_e2e=skip_e2e,
            skip_feedback=skip_feedback,
        )
    )


async def _run_eval(**kwargs):
    """Core evaluation flow."""
    # 1. Load questions with filters
    loader = ContextQuestionLoader()

    if kwargs["question_id"]:
        questions = [loader.load_by_id(kwargs["question_id"])]
    elif kwargs["category"]:
        questions = loader.load_by_category(ContextEvalCategory(kwargs["category"]))
    elif kwargs["difficulty"]:
        questions = loader.load_by_difficulty(Difficulty(kwargs["difficulty"]))
    else:
        questions = loader.load_all()

    if not questions:
        logger.error("No questions matched filters")
        sys.exit(1)

    # 2. Determine roles
    if kwargs["role"]:
        roles = [PersonaRole(kwargs["role"])]
    else:
        roles = list(PersonaRole)

    total = len(questions) * len(roles)
    logger.info(
        "Starting context eval: %d questions x %d roles = %d runs",
        len(questions),
        len(roles),
        total,
    )

    # 3. Create runner and execute
    async with ContextEvalRunner(
        graph_api_base_url=kwargs["graph_url"],
        timeout=kwargs["timeout"],
        concurrency=kwargs["concurrency"],
        extraction_strategy=kwargs["strategy"],
        embedding_mode=kwargs["embedding_mode"],
    ) as runner:
        # 4. Health check
        if not await runner.health_check():
            logger.error("Graph API not reachable at %s", kwargs["graph_url"])
            sys.exit(1)

        # 5. Run all questions
        def progress(done: int, total: int) -> None:
            logger.info("[%d/%d] completed", done, total)

        results = await runner.run_all(questions, roles, progress_callback=progress)
        batch_id = runner._batch_id

    # 6. Evaluate
    evaluator = ContextEvalEvaluator(
        enable_llm_judge=not kwargs["skip_llm_judge"],
        enable_e2e=not kwargs["skip_e2e"],
    )
    report = await evaluator.evaluate_all(results, questions)

    # 7. Generate reports
    reporter = ContextReportGenerator(output_dir=kwargs["output_dir"])
    json_path, md_path = reporter.generate(report)
    logger.info("Reports written: %s, %s", json_path, md_path)

    # 8. Submit feedback
    if not kwargs["skip_feedback"]:
        ingestor = ContextFeedbackIngestor(
            graph_api_base_url=kwargs["graph_url"],
        )
        submitted = await ingestor.submit_all(report.results, batch_id)
        logger.info("Feedback submitted for %d results", submitted)

    # 9. Print summary
    s = report.summary
    click.echo(f"\n{'=' * 60}")
    click.echo(f"Context Eval Complete: {s.get('total_runs', 0)} runs")
    click.echo(f"  Composite Score:  {s.get('mean_composite_score', 0):.3f}")
    click.echo(f"  Table F1:         {s.get('mean_table_f1', 0):.3f}")
    click.echo(f"  Concept F1:       {s.get('mean_concept_f1', 0):.3f}")
    click.echo(f"  Avg Latency:      {s.get('mean_latency_ms', 0):.0f}ms")
    click.echo(f"  Error Rate:       {s.get('error_rate', 0):.1%}")
    if not kwargs["skip_llm_judge"] and "llm_judge" in s:
        click.echo(f"  LLM Utility:      {s['llm_judge'].get('overall_utility', 0):.1f}/5")
    click.echo(f"{'=' * 60}")


# ---------------------------------------------------------------------------
# history command
# ---------------------------------------------------------------------------


@cli.command()
@click.option(
    "--output-dir",
    type=str,
    default="reports/context_eval",
    help="Reports directory",
)
def history(output_dir):
    """Show score history across all evaluation runs."""
    tracker = ContextScoreTracker(reports_dir=output_dir)
    click.echo(tracker.format_history_table())


# ---------------------------------------------------------------------------
# scores command
# ---------------------------------------------------------------------------


@cli.command()
@click.option(
    "--output-dir",
    type=str,
    default="reports/context_eval",
    help="Reports directory",
)
def scores(output_dir):
    """Show latest scorecard with delta from previous run."""
    tracker = ContextScoreTracker(reports_dir=output_dir)
    click.echo(tracker.format_latest_scorecard())


# ---------------------------------------------------------------------------
# diff command
# ---------------------------------------------------------------------------


@cli.command()
@click.argument("report_a", type=click.Path(exists=True))
@click.argument("report_b", type=click.Path(exists=True))
def diff(report_a, report_b):
    """Compare two evaluation reports side-by-side."""
    path_a = Path(report_a)
    path_b = Path(report_b)

    with open(path_a) as f:
        data_a = json.load(f)
    with open(path_b) as f:
        data_b = json.load(f)

    summary_a = data_a.get("summary", {})
    summary_b = data_b.get("summary", {})

    meta_a = data_a.get("metadata", {})
    meta_b = data_b.get("metadata", {})

    click.echo(f"\n{'=' * 70}")
    click.echo("Context Eval Report Diff")
    click.echo(f"  A: {meta_a.get('batch_id', path_a.stem)}")
    click.echo(f"  B: {meta_b.get('batch_id', path_b.stem)}")
    click.echo(f"{'=' * 70}")

    metrics = [
        ("Composite Score", "mean_composite_score", ".3f"),
        ("Table F1", "mean_table_f1", ".3f"),
        ("Concept F1", "mean_concept_f1", ".3f"),
        ("Column F1", "mean_column_f1", ".3f"),
        ("Join Coverage", "mean_join_coverage", ".3f"),
        ("Semantic Coverage", "mean_semantic_coverage", ".3f"),
        ("Avg Latency (ms)", "mean_latency_ms", ".0f"),
        ("Error Rate", "error_rate", ".1%"),
        ("Total Runs", "total_runs", "d"),
    ]

    click.echo(f"\n{'Metric':<25} {'A':>10} {'B':>10} {'Delta':>10}")
    click.echo("-" * 55)

    for label, key, fmt in metrics:
        val_a = summary_a.get(key, 0)
        val_b = summary_b.get(key, 0)
        delta = val_b - val_a

        # Format values
        str_a = format(val_a, fmt)
        str_b = format(val_b, fmt)

        # Format delta with sign
        if fmt.endswith("%"):
            str_delta = f"{delta:+.1%}"
        elif fmt.endswith("f"):
            str_delta = format(delta, "+" + fmt)
        else:
            str_delta = format(delta, "+d") if isinstance(delta, int) else f"{delta:+}"

        click.echo(f"{label:<25} {str_a:>10} {str_b:>10} {str_delta:>10}")

    click.echo(f"\n{'=' * 70}")


# ---------------------------------------------------------------------------
# compare-strategies command
# ---------------------------------------------------------------------------


@cli.command("compare-strategies")
@click.option(
    "--graph-url",
    type=str,
    default="http://localhost:8000/api/v1",
    help="Graph API base URL",
)
@click.option(
    "--output-dir",
    type=str,
    default="reports/context_eval",
    help="Output directory for reports",
)
@click.option("--skip-llm-judge", is_flag=True, help="Skip LLM-as-judge evaluation")
@click.option("--skip-e2e", is_flag=True, help="Skip E2E feasibility test")
@click.option("--verbose", "-v", is_flag=True, help="Verbose logging")
def compare_strategies(graph_url, output_dir, skip_llm_judge, skip_e2e, verbose):
    """Run all 3 extraction strategies and compare results."""
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    asyncio.run(
        _compare_strategies(
            graph_url=graph_url,
            output_dir=output_dir,
            skip_llm_judge=skip_llm_judge,
            skip_e2e=skip_e2e,
        )
    )


async def _compare_strategies(**kwargs):
    """Run all strategies and print comparison."""
    strategies = ["regex", "embedding", "llm_hybrid"]
    strategy_reports: dict[str, ContextEvalReport] = {}

    loader = ContextQuestionLoader()
    questions = loader.load_all()
    roles = list(PersonaRole)

    total_per_strategy = len(questions) * len(roles)
    logger.info(
        "Comparing %d strategies: %d questions x %d roles = %d runs each",
        len(strategies),
        len(questions),
        len(roles),
        total_per_strategy,
    )

    for strategy in strategies:
        click.echo(f"\n--- Running strategy: {strategy} ---")

        async with ContextEvalRunner(
            graph_api_base_url=kwargs["graph_url"],
            extraction_strategy=strategy,
        ) as runner:
            if not await runner.health_check():
                logger.error("Graph API not reachable")
                sys.exit(1)

            def progress(done: int, total: int) -> None:
                logger.info("[%s] [%d/%d]", strategy, done, total)

            results = await runner.run_all(questions, roles, progress_callback=progress)

        evaluator = ContextEvalEvaluator(
            enable_llm_judge=not kwargs["skip_llm_judge"],
            enable_e2e=not kwargs["skip_e2e"],
        )
        report = await evaluator.evaluate_all(results, questions)

        reporter = ContextReportGenerator(output_dir=kwargs["output_dir"])
        reporter.generate(report)
        strategy_reports[strategy] = report

    # Print comparison table
    click.echo(f"\n{'=' * 75}")
    click.echo("Strategy Comparison")
    click.echo(f"{'=' * 75}")

    metrics = [
        ("Composite Score", "mean_composite_score", ".3f"),
        ("Table F1", "mean_table_f1", ".3f"),
        ("Concept F1", "mean_concept_f1", ".3f"),
        ("Join Coverage", "mean_join_coverage", ".3f"),
        ("Avg Latency (ms)", "mean_latency_ms", ".0f"),
        ("Error Rate", "error_rate", ".1%"),
    ]

    header = f"{'Metric':<25}"
    for s in strategies:
        header += f" {s:>12}"
    click.echo(header)
    click.echo("-" * 75)

    for label, key, fmt in metrics:
        row = f"{label:<25}"
        for s in strategies:
            val = strategy_reports[s].summary.get(key, 0)
            row += f" {format(val, fmt):>12}"
        click.echo(row)

    click.echo(f"{'=' * 75}")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    cli()
