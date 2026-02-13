"""Deterministic scoring for context package evaluation."""

from __future__ import annotations

import logging
from typing import Optional

from .models import (
    COMPOSITE_WEIGHTS,
    ConfidenceExpectation,
    ContextEvalQuestion,
    ContextEvalResult,
    DeterministicScores,
    DimensionScores,
    DisambiguationExpectation,
    ExpectedColumns,
    ExpectedConcept,
    ExpectedJoin,
    ExpectedSemantic,
    ExpectedTables,
)

logger = logging.getLogger(__name__)


class DeterministicEvaluator:
    """Score context packages using deterministic metrics."""

    def evaluate(
        self,
        result: ContextEvalResult,
        question: ContextEvalQuestion,
    ) -> DeterministicScores:
        """Compute all deterministic scores for a single result."""
        tables_exp, concepts_exp, columns_exp, confidence_exp = (
            question.get_expectations_for_role(result.role.value)
        )

        scores = DeterministicScores()

        if result.pipeline_status != "SUCCESS":
            scores.latency_ms = result.processing_time_ms
            scores.latency_pass = result.processing_time_ms <= question.latency_sla_ms
            return scores

        # 1. Concept extraction F1
        scores.concept_extraction = self._score_concepts(
            extracted=result.concepts_extracted,
            expected=concepts_exp,
        )

        # 2. Table selection F1
        scores.table_selection = self._score_tables(
            selected=result.tables_selected,
            expected=tables_exp,
        )

        # 3. Column relevance F1
        scores.column_relevance = self._score_columns(
            context_package=result.raw_context_package or {},
            expected_columns=columns_exp,
        )

        # 4. Join path coverage
        scores.join_coverage = self._score_joins(
            context_package=result.raw_context_package or {},
            expected_joins=question.expected_joins,
        )

        # 5. Semantic mapping coverage
        scores.semantic_coverage = self._score_semantic(
            context_package=result.raw_context_package or {},
            expected=question.expected_semantic,
        )

        # 6. Disambiguation
        scores.disambiguation_correct = self._score_disambiguation(
            result=result,
            expectation=question.disambiguation,
        )

        # 7. Confidence calibration
        scores.confidence_calibration = self._score_confidence(
            actual_confidence=result.confidence,
            expected=confidence_exp,
        )

        # 8. Latency
        scores.latency_ms = result.processing_time_ms
        scores.latency_pass = result.processing_time_ms <= question.latency_sla_ms

        return scores

    # --- Concept Extraction ---

    @staticmethod
    def _score_concepts(
        extracted: list[str],
        expected: list[ExpectedConcept],
    ) -> DimensionScores:
        """F1 score for concept extraction."""
        if not expected:
            return DimensionScores(precision=1.0, recall=1.0, f1=1.0)

        extracted_lower = {c.lower().strip() for c in extracted}
        required = [e for e in expected if e.required]
        all_expected = {e.text.lower().strip() for e in expected}

        # Recall: required concepts found
        if not required:
            recall = 1.0
        else:
            found = sum(
                1 for e in required
                if any(e.text.lower() in ex or ex in e.text.lower() for ex in extracted_lower)
            )
            recall = found / len(required)

        # Precision: extracted concepts that match any expected
        if not extracted_lower:
            precision = 0.0
        else:
            matched = sum(
                1 for ex in extracted_lower
                if any(ex in e or e in ex for e in all_expected)
            )
            precision = matched / len(extracted_lower)

        f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0
        return DimensionScores(precision=precision, recall=recall, f1=f1)

    # --- Table Selection ---

    @staticmethod
    def _score_tables(
        selected: list[str],
        expected: ExpectedTables,
    ) -> DimensionScores:
        """F1 score for table selection with three-tier expectations."""
        if not expected.primary:
            return DimensionScores(precision=1.0, recall=1.0, f1=1.0)

        selected_set = {t.lower() for t in selected}
        primary_set = {t.lower() for t in expected.primary}
        acceptable_set = {t.lower() for t in expected.acceptable}
        unacceptable_set = {t.lower() for t in expected.unacceptable}

        primary_found = selected_set & primary_set
        acceptable_found = selected_set & acceptable_set
        unacceptable_found = selected_set & unacceptable_set

        # Recall: primary tables found / primary expected
        recall = len(primary_found) / len(primary_set)

        # Precision: (primary + acceptable found) / total selected
        if not selected_set:
            precision = 0.0
        else:
            precision = (len(primary_found) + len(acceptable_found)) / len(selected_set)

        # Penalty for unacceptable tables
        penalty = 0.1 * len(unacceptable_found)

        f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0
        f1 = max(0.0, f1 - penalty)

        return DimensionScores(precision=precision, recall=recall, f1=f1)

    # --- Column Relevance ---

    @staticmethod
    def _score_columns(
        context_package: dict,
        expected_columns: dict[str, ExpectedColumns],
    ) -> DimensionScores:
        """F1 score for column relevance marking."""
        if not expected_columns:
            return DimensionScores(precision=1.0, recall=1.0, f1=1.0)

        total_required = 0
        total_required_found = 0
        total_relevant_marked = 0
        total_relevant_correct = 0

        for table in context_package.get("recommended_tables", []):
            table_name = table.get("name", "").lower()
            exp = expected_columns.get(table_name)
            if not exp:
                continue

            relevant_columns = {
                col.get("name", "").lower()
                for col in table.get("columns", [])
                if col.get("is_relevant", False)
            }

            required_set = {c.lower() for c in exp.required}
            expected_set = {c.lower() for c in exp.expected}
            all_good = required_set | expected_set

            total_required += len(required_set)
            total_required_found += len(relevant_columns & required_set)
            total_relevant_marked += len(relevant_columns)
            total_relevant_correct += len(relevant_columns & all_good)

        recall = total_required_found / total_required if total_required > 0 else 1.0
        precision = total_relevant_correct / total_relevant_marked if total_relevant_marked > 0 else 1.0
        f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0

        return DimensionScores(precision=precision, recall=recall, f1=f1)

    # --- Join Path Coverage ---

    @staticmethod
    def _score_joins(
        context_package: dict,
        expected_joins: list[ExpectedJoin],
    ) -> float:
        """Coverage score for expected join paths."""
        if not expected_joins:
            return 1.0

        required = [j for j in expected_joins if j.required]
        if not required:
            return 1.0

        # Extract actual join table pairs from context package
        actual_pairs: set[tuple[str, str]] = set()
        for jp in context_package.get("join_paths", []):
            table_names = [t.lower() for t in jp.get("table_names", jp.get("tables", []))]
            for i in range(len(table_names) - 1):
                pair = tuple(sorted([table_names[i], table_names[i + 1]]))
                actual_pairs.add(pair)

        found = 0
        for expected in required:
            pair = tuple(sorted([expected.from_table.lower(), expected.to_table.lower()]))
            if pair in actual_pairs:
                found += 1

        return found / len(required)

    # --- Semantic Mapping Coverage ---

    @staticmethod
    def _score_semantic(
        context_package: dict,
        expected: ExpectedSemantic,
    ) -> float:
        """Coverage of expected semantic layer matches."""
        total_expected = 0
        found = 0

        # Check metric matches
        if expected.metric_match:
            total_expected += len(expected.metric_match)
            actual_metrics = {
                m.get("name", "").lower()
                for m in context_package.get("metric_definitions", [])
            }
            for exp_metric in expected.metric_match:
                if exp_metric.lower() in actual_metrics:
                    found += 1

        # Check saved query match
        if expected.saved_query_match:
            total_expected += 1
            actual_saved = {
                sq.get("name", "").lower()
                for sq in context_package.get("saved_queries", [])
            }
            if expected.saved_query_match.lower() in actual_saved:
                found += 1

        # Check glossary term matches
        if expected.glossary_terms:
            total_expected += len(expected.glossary_terms)
            actual_glossary: set[str] = set()
            for mapping in context_package.get("semantic_mappings", []):
                gt = mapping.get("glossary_term")
                if gt:
                    actual_glossary.add(gt.get("term_name", "").lower())
            for exp_term in expected.glossary_terms:
                if exp_term.lower() in actual_glossary:
                    found += 1

        return found / total_expected if total_expected > 0 else 1.0

    # --- Disambiguation ---

    @staticmethod
    def _score_disambiguation(
        result: ContextEvalResult,
        expectation: DisambiguationExpectation,
    ) -> Optional[bool]:
        """Score disambiguation detection accuracy."""
        if not expectation.should_detect:
            # No disambiguation expected — correct if pipeline didn't flag ambiguity
            return None  # Not applicable

        # Check if alternatives were provided
        ctx = result.raw_context_package or {}
        alternatives = ctx.get("alternatives", [])
        warnings = result.warnings_generated

        # Pipeline correctly detected ambiguity if:
        # 1. It returned alternatives >= min_alternatives
        # 2. OR confidence is lowered (< 0.7) indicating uncertainty
        # 3. OR warnings mention ambiguity/multiple interpretations
        has_alternatives = len(alternatives) >= max(expectation.min_alternatives, 1)
        low_confidence = (result.confidence or 1.0) < 0.7
        has_ambiguity_warning = any(
            "ambigu" in w.lower() or "multiple" in w.lower() or "interpretation" in w.lower()
            for w in warnings
        )

        return has_alternatives or low_confidence or has_ambiguity_warning

    # --- Confidence Calibration ---

    @staticmethod
    def _score_confidence(
        actual_confidence: Optional[float],
        expected: ConfidenceExpectation,
    ) -> float:
        """Score confidence calibration (1.0 = perfectly within expected range)."""
        if actual_confidence is None:
            return 0.0

        if expected.min <= actual_confidence <= expected.max:
            return 1.0

        # Distance from nearest boundary, normalized by range
        range_size = expected.max - expected.min
        if range_size <= 0:
            range_size = 0.5  # Prevent division by zero

        if actual_confidence < expected.min:
            distance = expected.min - actual_confidence
        else:
            distance = actual_confidence - expected.max

        return max(0.0, 1.0 - distance / range_size)
