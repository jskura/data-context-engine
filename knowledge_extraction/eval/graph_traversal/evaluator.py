"""Graph traversal evaluator -- score results against expected outcomes."""

from __future__ import annotations

import logging
from typing import Optional

from ..base import BaseEvaluator
from ..models import EvalReport, EvalRunResult, EvalType, PersonaRole, QuestionCategory
from .models import (
    GraphTraversalQuestion,
    GraphTraversalResult,
    TraversalCategory,
)

logger = logging.getLogger(__name__)


class GraphTraversalEvaluator(BaseEvaluator):
    """Score graph traversal results against deterministic criteria."""

    @property
    def eval_type(self) -> EvalType:
        return EvalType.GRAPH_TRAVERSAL

    def evaluate(
        self,
        results: list[GraphTraversalResult],
        questions: list[GraphTraversalQuestion],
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
        result: GraphTraversalResult,
        question: GraphTraversalQuestion,
    ) -> None:
        """Evaluate a single result against its question."""
        if result.status == "ERROR":
            return

        if question.category == TraversalCategory.SEARCH:
            self._evaluate_search(result, question)
        elif question.category == TraversalCategory.TRAVERSAL:
            self._evaluate_traversal(result, question)
        elif question.category == TraversalCategory.PATH_FINDING:
            self._evaluate_path_finding(result, question)
        elif question.category == TraversalCategory.SAME_AS:
            self._evaluate_same_as(result, question)
        elif question.category == TraversalCategory.IMPACT:
            self._evaluate_impact(result, question)

    # =========================================================================
    # Category-specific evaluation
    # =========================================================================

    def _evaluate_search(
        self,
        result: GraphTraversalResult,
        question: GraphTraversalQuestion,
    ) -> None:
        """Evaluate search results: recall, precision."""
        # Compute entity recall (how many expected entities were found)
        expected_ids = set(question.expected_entity_ids)
        expected_names = set(question.expected_entity_names)
        found_ids = set(result.entity_ids_found)
        found_names = set(result.entity_names_found)

        # Match by ID first, then by name as fallback
        matched_by_id = expected_ids & found_ids
        remaining_expected_names = expected_names - {
            n
            for eid in matched_by_id
            for n in [self._id_to_name(eid)]
            if n
        }
        matched_by_name = remaining_expected_names & found_names

        # Count unique expected items
        total_expected = max(len(expected_ids | expected_names), 1)
        total_matched = len(matched_by_id) + len(matched_by_name)

        result.entity_recall = (
            min(total_matched / total_expected, 1.0) if total_expected > 0 else 1.0
        )

        # Compute precision: fraction of returned results that are expected
        # (Only if unexpected_entity_ids is provided)
        if question.unexpected_entity_ids:
            unexpected_found = set(question.unexpected_entity_ids) & found_ids
            total_found = len(found_ids)
            if total_found > 0:
                result.entity_precision = 1.0 - (len(unexpected_found) / total_found)
            else:
                result.entity_precision = 0.0
        else:
            # Without explicit unexpected list, estimate precision from expected overlap
            total_found = len(found_ids)
            if total_found > 0 and total_expected > 0:
                result.entity_precision = min(total_matched / total_found, 1.0)
            else:
                result.entity_precision = 1.0 if total_found == 0 else 0.0

    def _evaluate_traversal(
        self,
        result: GraphTraversalResult,
        question: GraphTraversalQuestion,
    ) -> None:
        """Evaluate traversal results: recall, neighbor completeness."""
        # Entity recall (same as search)
        self._evaluate_search(result, question)

        # Neighbor completeness
        if question.expected_min_neighbors is not None:
            result.neighbors_complete = (
                result.neighbors_found >= question.expected_min_neighbors
            )

        # Depth correctness: if we found expected entities, depth was sufficient
        if question.expected_entity_names or question.expected_entity_ids:
            result.depth_correct = (result.entity_recall or 0) > 0

    def _evaluate_path_finding(
        self,
        result: GraphTraversalResult,
        question: GraphTraversalQuestion,
    ) -> None:
        """Evaluate path finding results: existence, length, contains."""
        path_found = len(result.paths_found) > 0

        if not path_found:
            result.path_correct = False
            return

        correct = True

        # Check path length
        if question.expected_path_length is not None:
            if result.shortest_path_length != question.expected_path_length:
                correct = False

        # Check path contains expected nodes
        if question.expected_path_contains:
            path_names_set = set(result.path_node_names)
            path_ids_set = set(result.path_node_ids)
            for expected in question.expected_path_contains:
                if expected not in path_names_set and expected not in path_ids_set:
                    correct = False
                    break

        result.path_correct = correct

        # Also compute entity recall for path nodes against expected entities
        if question.expected_entity_ids or question.expected_entity_names:
            self._evaluate_search(result, question)

    def _evaluate_same_as(
        self,
        result: GraphTraversalResult,
        question: GraphTraversalQuestion,
    ) -> None:
        """Evaluate SAME_AS results: link correctness."""
        if question.expected_same_as is not None:
            result.same_as_correct = (
                result.same_as_found == question.expected_same_as
            )

        # Also check neighbor completeness if expected
        if question.expected_min_neighbors is not None:
            result.neighbors_complete = (
                result.neighbors_found >= question.expected_min_neighbors
            )

    def _evaluate_impact(
        self,
        result: GraphTraversalResult,
        question: GraphTraversalQuestion,
    ) -> None:
        """Evaluate impact analysis: same as traversal."""
        self._evaluate_traversal(result, question)

    # =========================================================================
    # Report building
    # =========================================================================

    def _build_report(
        self,
        results: list[GraphTraversalResult],
        questions: list[GraphTraversalQuestion],
    ) -> EvalReport:
        """Build summary report from results."""
        total = len(results)
        if total == 0:
            return EvalReport(
                eval_type=EvalType.GRAPH_TRAVERSAL,
                metadata={"eval_type": "graph_traversal"},
                summary={"total_runs": 0},
                by_category={},
                by_role={},
                results=[],
            )

        # Overall metrics
        success_count = sum(1 for r in results if r.status == "SUCCESS")
        not_found_count = sum(1 for r in results if r.status == "NOT_FOUND")
        error_count = sum(1 for r in results if r.status == "ERROR")

        recalls = [r.entity_recall for r in results if r.entity_recall is not None]
        precisions = [
            r.entity_precision for r in results if r.entity_precision is not None
        ]
        latencies = [r.latency_ms for r in results]
        path_results = [r for r in results if r.path_correct is not None]
        same_as_results = [r for r in results if r.same_as_correct is not None]
        depth_results = [r for r in results if r.depth_correct is not None]
        neighbor_results = [r for r in results if r.neighbors_complete is not None]

        summary = {
            "total_runs": total,
            "success_count": success_count,
            "not_found_count": not_found_count,
            "error_count": error_count,
            "success_rate": success_count / total,
            "error_rate": error_count / total,
            # Graph-specific metrics
            "avg_entity_recall": (
                sum(recalls) / len(recalls) if recalls else 0.0
            ),
            "avg_entity_precision": (
                sum(precisions) / len(precisions) if precisions else 0.0
            ),
            "path_existence_rate": (
                sum(1 for r in path_results if r.path_correct is True)
                / len(path_results)
                if path_results
                else 0.0
            ),
            "path_correctness_rate": (
                sum(1 for r in path_results if r.path_correct is True)
                / len(path_results)
                if path_results
                else 0.0
            ),
            "same_as_accuracy": (
                sum(1 for r in same_as_results if r.same_as_correct is True)
                / len(same_as_results)
                if same_as_results
                else 0.0
            ),
            "traversal_depth_rate": (
                sum(1 for r in depth_results if r.depth_correct is True)
                / len(depth_results)
                if depth_results
                else 0.0
            ),
            "neighbor_completeness_rate": (
                sum(1 for r in neighbor_results if r.neighbors_complete is True)
                / len(neighbor_results)
                if neighbor_results
                else 0.0
            ),
            "avg_latency_ms": (
                sum(latencies) / len(latencies) if latencies else 0.0
            ),
            "p95_latency_ms": (
                sorted(latencies)[int(len(latencies) * 0.95)] if latencies else 0
            ),
            # Backward-compatible fields for generic report display
            "clarification_rate": 0.0,
            "validation_pass_rate": 0.0,
            "table_match_rate": 0.0,
            "avg_confidence": 0.0,
        }

        # By category breakdown
        by_category = {}
        for cat in TraversalCategory:
            cat_results = [r for r in results if r.category == cat]
            if not cat_results:
                continue
            cat_total = len(cat_results)
            cat_recalls = [
                r.entity_recall
                for r in cat_results
                if r.entity_recall is not None
            ]
            by_category[cat.value] = {
                "total": cat_total,
                "success_rate": sum(
                    1 for r in cat_results if r.status == "SUCCESS"
                )
                / cat_total,
                "error_rate": sum(
                    1 for r in cat_results if r.status == "ERROR"
                )
                / cat_total,
                "avg_entity_recall": (
                    sum(cat_recalls) / len(cat_recalls) if cat_recalls else 0.0
                ),
                "avg_latency_ms": (
                    sum(r.latency_ms for r in cat_results) / cat_total
                ),
                # Backward-compatible
                "clarification_rate": 0.0,
                "avg_confidence": 0.0,
            }

        # Graph traversal has no role dimension -- use empty dict
        by_role = {}

        # Convert GraphTraversalResult -> EvalRunResult for EvalReport compatibility
        # Map graph-traversal fields into generic EvalRunResult fields:
        #   pipeline_status <- status
        #   confidence <- avg(entity_recall, entity_precision)
        #   total_time_ms <- latency_ms
        #   tables_selected <- entity_names_found (reusing the field)
        #   error_message <- error_message
        eval_run_results = []
        for r in results:
            confidence = None
            scores = [
                s
                for s in [r.entity_recall, r.entity_precision]
                if s is not None
            ]
            if scores:
                confidence = sum(scores) / len(scores)

            eval_run_results.append(
                EvalRunResult(
                    eval_type=EvalType.GRAPH_TRAVERSAL,
                    question_id=r.question_id,
                    question_text=r.description,
                    category=QuestionCategory.CROSS_SYSTEM_JOIN,  # generic placeholder
                    role=PersonaRole.DATA,  # graph traversal is role-agnostic
                    pipeline_status=r.status,
                    confidence=confidence,
                    total_time_ms=r.latency_ms,
                    tables_selected=r.entity_names_found,
                    error_message=r.error_message,
                )
            )

        return EvalReport(
            eval_type=EvalType.GRAPH_TRAVERSAL,
            metadata={
                "eval_type": "graph_traversal",
                "eval_version": "1.0",
                "graph_traversal_details": [
                    r.model_dump() for r in results
                ],
            },
            summary=summary,
            by_category=by_category,
            by_role=by_role,
            results=eval_run_results,
        )

    # =========================================================================
    # Helpers
    # =========================================================================

    @staticmethod
    def _id_to_name(entity_id: str) -> str:
        """Extract entity name from canonical ID.

        Example: 'dbt_model:analytics.fct_revenue' -> 'fct_revenue'
        """
        if "." in entity_id:
            return entity_id.rsplit(".", 1)[-1]
        if ":" in entity_id:
            return entity_id.split(":", 1)[-1]
        return entity_id

    @staticmethod
    def _name_to_id(name: str, result: GraphTraversalResult) -> Optional[str]:
        """Look up entity ID by name from the result's found entities."""
        for i, n in enumerate(result.entity_names_found):
            if n == name and i < len(result.entity_ids_found):
                return result.entity_ids_found[i]
        return None
