"""
Explainability Engine for ContextEngine.

This engine generates explanations for path selections at configurable
detail levels. It answers "why this path?" for every recommendation.
"""

import logging
import time
import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from ..core.storage_adapter import GraphStorageAdapter

from .models import (
    ConfidenceBreakdown,
    ExplainabilityConfig,
    ExplainabilityLevel,
    ExplanationStep,
    PathExplanation,
)

logger = logging.getLogger(__name__)


class ExplainabilityEngine:
    """
    Generates explanations for path recommendations.

    Supports three detail levels:
    - PATH_ONLY: Just the traversal path
    - PATH_CONFIDENCE: Path with confidence breakdown
    - FULL_REASONING: Complete audit trail
    """

    def __init__(
        self,
        storage: GraphStorageAdapter,
        config: Optional[ExplainabilityConfig] = None,
    ):
        """
        Initialize the explainability engine.

        Args:
            storage: Graph storage adapter
            config: Explainability configuration
        """
        self._storage = storage
        self._config = config or ExplainabilityConfig()

    async def explain_path(
        self,
        path_id: str,
        path_entities: List[str],
        source_id: str,
        target_id: str,
        level: Optional[ExplainabilityLevel] = None,
        scoring_data: Optional[Dict[str, Any]] = None,
        user_context: Optional[Dict[str, Any]] = None,
        traversal_metadata: Optional[Dict[str, Any]] = None,
    ) -> PathExplanation:
        """
        Generate explanation for a path.

        Args:
            path_id: Unique path identifier
            path_entities: Entity IDs in the path
            source_id: Source entity ID
            target_id: Target entity ID
            level: Explanation detail level
            scoring_data: Optional path scoring data
            user_context: Optional user context
            traversal_metadata: Optional traversal metadata

        Returns:
            PathExplanation with appropriate detail level
        """
        start_time = time.time()

        level = level or self._config.default_level

        # Generate explanation steps
        steps = await self._generate_steps(
            path_entities, scoring_data, level
        )

        # Generate confidence breakdown (for detailed/full levels)
        confidence = None
        if level in (ExplainabilityLevel.PATH_CONFIDENCE, ExplainabilityLevel.FULL_REASONING):
            confidence = await self._generate_confidence_breakdown(
                path_entities, scoring_data
            )

        # Generate why explanation
        why_this_path = await self._generate_why_explanation(
            path_entities, scoring_data, user_context, level
        )

        # Count alternatives
        alternatives_count = 0
        if self._config.include_alternatives and traversal_metadata:
            alternatives_count = traversal_metadata.get("alternatives_considered", 0)

        # Get additional data for full mode
        data_sources = []
        historical_rate = None

        if level == ExplainabilityLevel.FULL_REASONING:
            data_sources = await self._get_data_sources(path_entities)
            if self._config.include_historical:
                historical_rate = await self._get_historical_success_rate(
                    source_id, target_id
                )

        total_time_ms = (time.time() - start_time) * 1000

        return PathExplanation(
            path_id=path_id,
            source_id=source_id,
            target_id=target_id,
            path_entities=path_entities,
            level=level,
            steps=steps[:self._config.max_steps_to_show],
            confidence=confidence,
            why_this_path=why_this_path,
            alternatives_considered=alternatives_count,
            data_sources_used=data_sources,
            user_context_factors=user_context or {},
            historical_success_rate=historical_rate,
            generated_at=datetime.utcnow(),
            total_time_ms=total_time_ms,
        )

    async def explain_recommendation(
        self,
        entity_id: str,
        entity_type: str,
        recommendation_reason: str,
        confidence: float,
        level: Optional[ExplainabilityLevel] = None,
        alternatives: Optional[List[Dict[str, Any]]] = None,
        user_context: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """
        Generate explanation for a single entity recommendation.

        Args:
            entity_id: Recommended entity ID
            entity_type: Entity type
            recommendation_reason: Primary reason for recommendation
            confidence: Confidence score
            level: Detail level
            alternatives: Alternative options considered
            user_context: User context

        Returns:
            Dictionary with explanation
        """
        level = level or self._config.default_level

        explanation = {
            "entity_id": entity_id,
            "entity_type": entity_type,
            "confidence": confidence,
            "reason": recommendation_reason,
        }

        if level == ExplainabilityLevel.PATH_ONLY:
            return explanation

        # Add details for PATH_CONFIDENCE level
        if self._config.include_alternatives and alternatives:
            explanation["alternatives_count"] = len(alternatives)
            if level == ExplainabilityLevel.FULL_REASONING:
                explanation["alternatives"] = [
                    {
                        "entity_id": alt.get("entity_id"),
                        "name": alt.get("name"),
                        "confidence": alt.get("confidence"),
                        "why_not": alt.get("why_not", "Lower confidence"),
                    }
                    for alt in alternatives[:3]
                ]

        # Add user context for full level
        if level == ExplainabilityLevel.FULL_REASONING and user_context:
            explanation["user_context"] = {
                "role": user_context.get("role"),
                "role_influenced_score": user_context.get("role_match_score"),
                "history_influenced_score": user_context.get("history_score"),
            }

        return explanation

    async def explain_disambiguation(
        self,
        term: str,
        options: List[Dict[str, Any]],
        selected_option: Optional[Dict[str, Any]] = None,
        user_context: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """
        Generate explanation for disambiguation options.

        Args:
            term: The ambiguous term
            options: Available options with scores
            selected_option: Pre-selected option (if auto-selected)
            user_context: User context

        Returns:
            Dictionary with disambiguation explanation
        """
        explanation = {
            "term": term,
            "interpretation": f"'{term}' can have multiple meanings",
        }

        # Format options with explanations
        formatted_options = []
        for i, opt in enumerate(options):
            opt_explanation = {
                "entity_id": opt.get("entity_id"),
                "name": opt.get("name"),
                "confidence": opt.get("confidence", 0.0),
                "description": opt.get("description", ""),
            }

            # Add why this is a candidate
            reasons = []
            if opt.get("glossary_match"):
                reasons.append("Matched in business glossary")
            if opt.get("usage_frequency", 0) > 10:
                reasons.append(f"Used in {opt.get('usage_frequency')} of your recent queries")
            if opt.get("role_preference"):
                reasons.append(f"Common for {user_context.get('role', 'your')} role")

            opt_explanation["reasons"] = reasons
            formatted_options.append(opt_explanation)

        explanation["options"] = formatted_options

        # If auto-selected, explain why
        if selected_option:
            explanation["auto_selected"] = {
                "entity_id": selected_option.get("entity_id"),
                "name": selected_option.get("name"),
                "why": self._generate_auto_select_reason(
                    selected_option, user_context
                ),
            }

        return explanation

    async def _generate_steps(
        self,
        path_entities: List[str],
        scoring_data: Optional[Dict[str, Any]],
        level: ExplainabilityLevel,
    ) -> List[ExplanationStep]:
        """Generate explanation steps for the path."""
        steps = []

        # Get entity information
        entity_info = await self._get_entity_info(path_entities)

        for i, entity_id in enumerate(path_entities):
            info = entity_info.get(entity_id, {})
            entity_type = info.get("type", "Entity")
            name = info.get("name", entity_id)

            # Determine action description
            if i == 0:
                action = f"Start from {entity_type}"
                result = name
            elif i == len(path_entities) - 1:
                action = f"Reach target {entity_type}"
                result = name
            else:
                prev_type = entity_info.get(path_entities[i-1], {}).get("type", "")
                action = f"Traverse from {prev_type} to {entity_type}"
                result = name

            # Build step
            step = ExplanationStep(
                step_number=i + 1,
                action=action,
                result=result,
                entity_id=entity_id,
                entity_type=entity_type,
            )

            # Add confidence for detailed levels
            if level != ExplainabilityLevel.PATH_ONLY:
                if scoring_data and "step_confidences" in scoring_data:
                    step.confidence = scoring_data["step_confidences"].get(i, 0.8)

                # Add reasoning for full level
                if level == ExplainabilityLevel.FULL_REASONING:
                    step.reasoning = await self._get_step_reasoning(
                        entity_id, info, i, path_entities
                    )

            steps.append(step)

        return steps

    async def _generate_confidence_breakdown(
        self,
        path_entities: List[str],
        scoring_data: Optional[Dict[str, Any]],
    ) -> ConfidenceBreakdown:
        """Generate confidence score breakdown."""
        scoring_data = scoring_data or {}

        return ConfidenceBreakdown(
            overall=scoring_data.get("overall_confidence", 0.8),
            role_match=scoring_data.get("role_match_score"),
            usage_frequency=scoring_data.get("usage_score"),
            data_quality=scoring_data.get("quality_score"),
            path_length=scoring_data.get("hop_score"),
            semantic_match=scoring_data.get("semantic_score"),
            glossary_match=scoring_data.get("glossary_score"),
            weights_used=scoring_data.get("weights", {}),
        )

    async def _generate_why_explanation(
        self,
        path_entities: List[str],
        scoring_data: Optional[Dict[str, Any]],
        user_context: Optional[Dict[str, Any]],
        level: ExplainabilityLevel,
    ) -> str:
        """Generate natural language 'why this path' explanation."""
        if not self._config.use_natural_language:
            return ""

        reasons = []
        scoring_data = scoring_data or {}
        user_context = user_context or {}

        # Check role match
        if user_context.get("role"):
            role_score = scoring_data.get("role_match_score", 0)
            if role_score and role_score > 0.8:
                reasons.append(f"Matched your {user_context['role']} role default")

        # Check usage history
        usage_count = scoring_data.get("user_usage_count", 0)
        if usage_count > 5:
            reasons.append(f"Used in {usage_count} of your recent queries")

        # Check path efficiency
        hop_count = len(path_entities) - 1
        if hop_count <= 2:
            reasons.append("Shortest available path")
        elif scoring_data.get("hop_score", 0) > 0.8:
            reasons.append("Efficient path with good data quality")

        # Check glossary match
        if scoring_data.get("glossary_match"):
            reasons.append("Matched business glossary definition")

        # Build sentence
        if reasons:
            return "; ".join(reasons)
        else:
            return "Selected based on overall scoring"

    async def _get_entity_info(
        self,
        entity_ids: List[str],
    ) -> Dict[str, Dict[str, Any]]:
        """Get entity information for path entities."""
        if not entity_ids:
            return {}

        query = """
        MATCH (n)
        WHERE n.canonical_id IN $entity_ids
        RETURN n.canonical_id as id,
               labels(n)[0] as type,
               n.name as name,
               n.description as description
        """
        results = self._storage.query(query, {"entity_ids": entity_ids})

        return {
            r.get("id"): {
                "type": r.get("type", "Entity"),
                "name": r.get("name", r.get("id")),
                "description": r.get("description"),
            }
            for r in results
            if r.get("id")
        }

    async def _get_step_reasoning(
        self,
        entity_id: str,
        entity_info: Dict[str, Any],
        step_index: int,
        path_entities: List[str],
    ) -> str:
        """Generate reasoning for a specific step."""
        entity_type = entity_info.get("type", "")

        if step_index == 0:
            return f"Starting point: {entity_type} matching your query"

        if step_index == len(path_entities) - 1:
            return f"Target: {entity_type} containing requested data"

        # Get relationship to previous entity
        prev_id = path_entities[step_index - 1]
        query = """
        MATCH (a)-[r]->(b)
        WHERE a.canonical_id = $prev_id AND b.canonical_id = $curr_id
        RETURN type(r) as rel_type, r.confidence as confidence
        LIMIT 1
        """
        results = self._storage.query(query, {
            "prev_id": prev_id,
            "curr_id": entity_id,
        })

        if results:
            rel_type = results[0].get("rel_type", "CONNECTED")
            confidence = results[0].get("confidence", 0.8)
            return f"Connected via {rel_type} (confidence: {confidence:.2f})"

        return f"Intermediate {entity_type} in path"

    async def _get_data_sources(
        self,
        path_entities: List[str],
    ) -> List[str]:
        """Get data sources used in path."""
        if not path_entities:
            return []

        query = """
        MATCH (n)
        WHERE n.canonical_id IN $entity_ids
        RETURN DISTINCT n.source_system as source
        """
        results = self._storage.query(query, {"entity_ids": path_entities})

        return [r.get("source") for r in results if r.get("source")]

    async def _get_historical_success_rate(
        self,
        source_id: str,
        target_id: str,
    ) -> Optional[float]:
        """Get historical success rate for this path."""
        query = """
        MATCH (t:TraversalRecord)
        WHERE t.source_id = $source_id AND t.target_id = $target_id
        WITH count(*) as total, sum(CASE WHEN t.success THEN 1 ELSE 0 END) as successes
        RETURN CASE WHEN total > 0 THEN toFloat(successes) / total ELSE null END as success_rate
        """
        try:
            results = self._storage.query(query, {
                "source_id": source_id,
                "target_id": target_id,
            })
            if results:
                return results[0].get("success_rate")
        except Exception:
            pass

        return None

    def _generate_auto_select_reason(
        self,
        selected: Dict[str, Any],
        user_context: Optional[Dict[str, Any]],
    ) -> str:
        """Generate reason for auto-selection."""
        reasons = []

        if selected.get("confidence", 0) > 0.9:
            reasons.append("High confidence match")

        if user_context:
            if selected.get("role_match"):
                reasons.append(f"Default for {user_context.get('role', 'your')} role")
            if selected.get("usage_count", 0) > 10:
                reasons.append("Frequently used in your queries")

        if selected.get("glossary_match"):
            reasons.append("Matched business glossary")

        return "; ".join(reasons) if reasons else "Highest overall score"
