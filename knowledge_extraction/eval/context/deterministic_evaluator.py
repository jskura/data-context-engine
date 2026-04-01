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

    # Known abbreviation ↔ expansion mappings for fuzzy matching
    _ABBREVIATION_MAP: dict[str, list[str]] = {
        "mrr": ["monthly recurring revenue", "recurring revenue"],
        "arr": ["annual recurring revenue", "annualized revenue", "annual revenue"],
        "ltv": ["lifetime value", "customer lifetime value"],
        "clv": ["customer lifetime value", "lifetime value"],
        "arpu": ["average revenue per user", "revenue per user"],
        "csat": ["customer satisfaction", "customer satisfaction score"],
        "nps": ["net promoter score"],
        "ytd": ["year to date"],
        "mtd": ["month to date"],
        "qoq": ["quarter over quarter"],
        "mom": ["month over month"],
        "yoy": ["year over year"],
        "last year": ["year over year", "yoy"],
        "last quarter": ["quarter over quarter", "qoq"],
        "last month": ["month over month", "mom"],
        "how many": ["count", "total"],
        "how much": ["amount", "total", "sum"],
        "nrr": ["net revenue retention", "net dollar retention"],
        "ndr": ["net dollar retention", "net revenue retention"],
        "dau": ["daily active users"],
        "mau": ["monthly active users"],
        "wau": ["weekly active users"],
        "used": ["usage", "utilization"],
        "usage": ["used", "utilization"],
        "adopted": ["adoption"],
        "adoption": ["adopted"],
    }

    @staticmethod
    def _stem(word: str) -> str:
        """Very basic suffix stripping for matching (expand→expand, expanding→expand)."""
        for suffix in ("ation", "tion", "sion", "ing", "ment", "ness", "ity", "ies", "ers", "ed", "es", "er", "ly", "s"):
            if len(word) > len(suffix) + 3 and word.endswith(suffix):
                return word[: -len(suffix)]
        return word

    @classmethod
    def _concepts_match(cls, text_a: str, text_b: str) -> bool:
        """Check if two concept texts match (substring, abbreviation, or stem)."""
        # Direct substring match
        if text_a in text_b or text_b in text_a:
            return True

        # Abbreviation match (both directions)
        for abbr, expansions in cls._ABBREVIATION_MAP.items():
            if text_a == abbr and text_b in expansions:
                return True
            if text_b == abbr and text_a in expansions:
                return True

        # Stem-based match: stems of all tokens overlap
        stems_a = {cls._stem(w) for w in text_a.split() if len(w) >= 3}
        stems_b = {cls._stem(w) for w in text_b.split() if len(w) >= 3}
        if stems_a and stems_b and stems_a == stems_b:
            return True
        # Partial stem overlap: single-word expected matches a token in multi-word extracted
        if len(stems_a) == 1 and stems_a.issubset(stems_b):
            return True
        if len(stems_b) == 1 and stems_b.issubset(stems_a):
            return True

        # Shared-prefix match for single words (e.g., "expansion" vs "expanding" share "expan")
        if len(text_a.split()) == 1 and len(text_b.split()) == 1:
            min_len = min(len(text_a), len(text_b))
            prefix_len = 0
            for i in range(min_len):
                if text_a[i] == text_b[i]:
                    prefix_len += 1
                else:
                    break
            if prefix_len >= 5 and prefix_len / max(len(text_a), len(text_b)) >= 0.5:
                return True

        return False

    @classmethod
    def _score_concepts(
        cls,
        extracted: list[str],
        expected: list[ExpectedConcept],
    ) -> DimensionScores:
        """F1 score for concept extraction."""
        if not expected:
            return DimensionScores(precision=1.0, recall=1.0, f1=1.0)

        # Filter out URI-form concepts (dataplex paths, ontology refs) for precision
        extracted_lower = []
        for c in extracted:
            cl = c.lower().strip()
            if cl.startswith("projects/") or cl.startswith("ontology:"):
                continue
            extracted_lower.append(cl)
        extracted_set = set(extracted_lower)

        required = [e for e in expected if e.required]
        all_expected = {e.text.lower().strip() for e in expected}

        # Recall: required concepts found
        if not required:
            recall = 1.0
        else:
            found = sum(
                1 for e in required
                if any(cls._concepts_match(e.text.lower(), ex) for ex in extracted_set)
            )
            recall = found / len(required)

        # Precision: extracted concepts that match any expected
        if not extracted_set:
            precision = 0.0
        else:
            matched = sum(
                1 for ex in extracted_set
                if any(cls._concepts_match(ex, e) for e in all_expected)
            )
            precision = matched / len(extracted_set)

        f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0
        return DimensionScores(precision=precision, recall=recall, f1=f1)

    # --- Table Selection ---

    @staticmethod
    def _tables_match(selected: str, expected: str) -> bool:
        """Check if a selected table matches an expected table.

        Handles exact match and suffix matching for staging table conventions
        (e.g., 'opportunities' matches 'stg_sfdc__opportunities').
        """
        if selected == expected:
            return True
        # Suffix match: selected is a suffix of expected (after _ or __)
        if expected.endswith(selected) and len(selected) >= 4:
            prefix_char = expected[len(expected) - len(selected) - 1] if len(expected) > len(selected) else ""
            if prefix_char in ("_", ""):
                return True
        return False

    @classmethod
    def _score_tables(
        cls,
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

        # Use fuzzy matching for primary/acceptable/unacceptable
        # Track matched primaries (for recall) and matched selecteds (for precision)
        primary_matched = set()  # which primary entries were found
        selected_as_primary = set()  # which selected entries matched a primary
        acceptable_found = set()
        unacceptable_found = set()
        for sel in selected_set:
            for p in primary_set:
                if cls._tables_match(sel, p):
                    primary_matched.add(p)
                    selected_as_primary.add(sel)
                    break
            else:
                for a in acceptable_set:
                    if cls._tables_match(sel, a):
                        acceptable_found.add(sel)
                        break
                else:
                    for u in unacceptable_set:
                        if cls._tables_match(sel, u):
                            unacceptable_found.add(sel)
                            break

        # Recall: unique primary entries matched / primary expected
        recall = len(primary_matched) / len(primary_set)

        # Precision: (selected matching primary + acceptable) / total selected
        if not selected_set:
            precision = 0.0
        else:
            precision = (len(selected_as_primary) + len(acceptable_found)) / len(selected_set)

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

    @classmethod
    def _score_joins(
        cls,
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
            exp_from = expected.from_table.lower()
            exp_to = expected.to_table.lower()
            # Check for exact or suffix match on table pairs
            matched = False
            for actual_a, actual_b in actual_pairs:
                if ((cls._tables_match(actual_a, exp_from) and cls._tables_match(actual_b, exp_to)) or
                    (cls._tables_match(actual_a, exp_to) and cls._tables_match(actual_b, exp_from))):
                    matched = True
                    break
            if matched:
                found += 1

        return found / len(required)

    # --- Semantic Mapping Coverage ---

    @classmethod
    def _score_semantic(
        cls,
        context_package: dict,
        expected: ExpectedSemantic,
    ) -> float:
        """Coverage of expected semantic layer matches."""
        total_expected = 0
        found = 0

        # Check metric matches (exact or substring)
        if expected.metric_match:
            total_expected += len(expected.metric_match)
            actual_metrics = {
                m.get("name", "").lower()
                for m in context_package.get("metric_definitions", [])
            }
            for exp_metric in expected.metric_match:
                exp_lower = exp_metric.lower()
                if exp_lower in actual_metrics:
                    found += 1
                elif any(exp_lower in am or am in exp_lower for am in actual_metrics):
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

        # Check glossary term matches (fuzzy: abbreviation + substring)
        if expected.glossary_terms:
            total_expected += len(expected.glossary_terms)
            actual_glossary: set[str] = set()
            actual_concepts: set[str] = set()
            for mapping in context_package.get("semantic_mappings", []):
                gt = mapping.get("glossary_term")
                if gt:
                    actual_glossary.add(gt.get("term_name", "").lower())
                # Also collect concept names as secondary match
                concept_text = mapping.get("concept", {}).get("concept", "")
                if concept_text and not concept_text.startswith(("projects/", "ontology:")):
                    actual_concepts.add(concept_text.lower())
            # Combine glossary terms and concept names for matching
            all_actual = actual_glossary | actual_concepts
            for exp_term in expected.glossary_terms:
                exp_lower = exp_term.lower()
                if exp_lower in all_actual:
                    found += 1
                elif any(cls._concepts_match(exp_lower, ag) for ag in all_actual):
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
            "ambigu" in w.lower() or "multiple" in w.lower()
            or "interpretation" in w.lower() or "could not find" in w.lower()
            or "unclear" in w.lower()
            for w in warnings
        )

        # Also check: many semantic mappings without glossary terms suggests ambiguity
        mappings_without_glossary = sum(
            1 for m in ctx.get("semantic_mappings", [])
            if not m.get("glossary_term")
        )

        return (
            has_alternatives or low_confidence or has_ambiguity_warning
            or mappings_without_glossary >= 2
        )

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
