"""NL2Metadata evaluator — score results against expected outcomes."""

from __future__ import annotations

import logging
from typing import Optional

from ..base import BaseEvaluator
from ..models import EvalReport, EvalRunResult, EvalType, PersonaRole, QuestionCategory
from .models import NL2MetadataCategory, NL2MetadataQuestion, NL2MetadataResult

logger = logging.getLogger(__name__)


class NL2MetadataEvaluator(BaseEvaluator):
    """Score NL2Metadata results against deterministic criteria."""

    @property
    def eval_type(self) -> EvalType:
        return EvalType.NL2METADATA

    def evaluate(
        self,
        results: list[NL2MetadataResult],
        questions: list[NL2MetadataQuestion],
    ) -> EvalReport:
        """Evaluate all results and produce a report."""
        question_map = {q.id: q for q in questions}

        for result in results:
            question = question_map.get(result.question_id)
            if question:
                self._evaluate_single(result, question)

        return self._build_report(results, questions)

    def _evaluate_single(
        self,
        result: NL2MetadataResult,
        question: NL2MetadataQuestion,
    ) -> None:
        """Evaluate a single result against its question."""
        if result.status == "ERROR":
            result.composite_score = 0.0
            return

        # Entity recall: fraction of expected entities found
        expected = set(n.lower() for n in question.expected_entity_names)
        found = set(n.lower() for n in result.entity_names_found)

        if expected:
            matched = expected & found
            result.entity_recall = len(matched) / len(expected)
        else:
            result.entity_recall = 1.0  # No expected entities → trivially met

        # Entity precision: fraction of found entities that are expected or acceptable
        acceptable = set(n.lower() for n in question.acceptable_entity_names)
        all_ok = expected | acceptable

        if found:
            good_found = found & all_ok
            result.entity_precision = len(good_found) / len(found)
        else:
            # No entities found — precision is 1.0 if none expected, else 0.0
            result.entity_precision = 1.0 if not expected else 0.0

        # Intent correctness
        result.intent_correct = (
            result.intent_detected == question.expected_intent
            if result.intent_detected
            else False
        )

        # Response type correctness
        result.response_type_correct = (
            result.response_type == question.expected_response_type
            if result.response_type
            else False
        )

        # Confidence calibration
        result.confidence_calibrated = (
            question.expected_confidence_min
            <= result.confidence
            <= question.expected_confidence_max
        )

        # Latency SLA
        result.latency_within_sla = result.latency_ms <= question.latency_sla_ms

        # Composite score
        result.composite_score = (
            0.30 * (result.entity_recall or 0.0)
            + 0.20 * (result.entity_precision or 0.0)
            + 0.15 * float(result.intent_correct or False)
            + 0.10 * float(result.response_type_correct or False)
            + 0.10 * float(result.has_citations)
            + 0.10 * float(result.confidence_calibrated or False)
            + 0.05 * float(result.latency_within_sla or False)
        )

    def _build_report(
        self,
        results: list[NL2MetadataResult],
        questions: list[NL2MetadataQuestion],
    ) -> EvalReport:
        """Build an EvalReport from evaluated results."""
        total = len(results)
        if total == 0:
            return EvalReport(
                eval_type=EvalType.NL2METADATA,
                eval_version="1.0",
                metadata={},
                summary={"total_runs": 0},
                by_category={},
                by_role={},
                results=[],
            )

        success_count = sum(1 for r in results if r.status == "SUCCESS")
        error_count = sum(1 for r in results if r.status == "ERROR")
        not_found_count = sum(1 for r in results if r.status == "NOT_FOUND")

        scored = [r for r in results if r.composite_score is not None]

        avg_entity_recall = (
            sum(r.entity_recall or 0.0 for r in scored) / len(scored) if scored else 0.0
        )
        avg_entity_precision = (
            sum(r.entity_precision or 0.0 for r in scored) / len(scored) if scored else 0.0
        )
        intent_correct_count = sum(1 for r in scored if r.intent_correct)
        intent_accuracy = intent_correct_count / len(scored) if scored else 0.0

        avg_latency = (
            sum(r.latency_ms for r in results) / total if total else 0.0
        )
        avg_confidence = (
            sum(r.confidence for r in results) / total if total else 0.0
        )
        avg_composite = (
            sum(r.composite_score or 0.0 for r in scored) / len(scored) if scored else 0.0
        )

        summary = {
            "total_runs": total,
            "success_count": success_count,
            "success_rate": success_count / total,
            "error_count": error_count,
            "error_rate": error_count / total,
            "not_found_count": not_found_count,
            "not_found_rate": not_found_count / total,
            "avg_entity_recall": round(avg_entity_recall, 4),
            "avg_entity_precision": round(avg_entity_precision, 4),
            "intent_accuracy": round(intent_accuracy, 4),
            "avg_latency_ms": round(avg_latency, 1),
            "avg_confidence": round(avg_confidence, 4),
            "avg_composite_score": round(avg_composite, 4),
            # Compatibility fields for Benchmarks UI
            "clarification_rate": 0.0,
            "validation_pass_rate": intent_accuracy,
            "table_match_rate": avg_entity_recall,
        }

        # By category
        by_category: dict = {}
        for cat in NL2MetadataCategory:
            cat_results = [r for r in results if r.category == cat]
            if not cat_results:
                continue
            cat_scored = [r for r in cat_results if r.composite_score is not None]
            cat_success = sum(1 for r in cat_results if r.status == "SUCCESS")
            cat_total = len(cat_results)
            by_category[cat.value] = {
                "total": cat_total,
                "success_rate": cat_success / cat_total,
                "error_rate": sum(1 for r in cat_results if r.status == "ERROR") / cat_total,
                "avg_entity_recall": (
                    sum(r.entity_recall or 0.0 for r in cat_scored) / len(cat_scored)
                    if cat_scored
                    else 0.0
                ),
                "avg_composite_score": (
                    sum(r.composite_score or 0.0 for r in cat_scored) / len(cat_scored)
                    if cat_scored
                    else 0.0
                ),
                "avg_confidence": (
                    sum(r.confidence for r in cat_results) / cat_total
                ),
                # Compatibility
                "clarification_rate": 0.0,
            }

        # Convert results to EvalRunResult for storage compatibility
        eval_results = []
        for r in results:
            eval_results.append(
                EvalRunResult(
                    eval_type=EvalType.NL2METADATA,
                    question_id=r.question_id,
                    question_text=r.description,
                    category=QuestionCategory.DEFINITION_AMBIGUITY,  # Closest match
                    role=PersonaRole.DATA,  # NL2Metadata doesn't vary by role
                    pipeline_status=r.status,
                    confidence=r.confidence,
                    total_time_ms=r.latency_ms,
                    concepts_extracted=[r.intent_detected or ""],
                    tables_selected=r.entity_names_found,
                    table_match=r.entity_recall is not None and r.entity_recall > 0.5,
                    disambiguation_correct=r.intent_correct,
                    error_message=r.error_message,
                )
            )

        metadata = {
            "eval_type": "nl2metadata",
            "eval_version": "1.0",
            "question_count": len(questions),
            "batch_id": None,
        }

        return EvalReport(
            eval_type=EvalType.NL2METADATA,
            eval_version="1.0",
            metadata=metadata,
            summary=summary,
            by_category=by_category,
            by_role={},
            results=eval_results,
        )
