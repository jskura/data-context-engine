"""LLM + Embedding hybrid extraction strategy."""

import asyncio
import json
import logging
import time
from typing import Any, Dict, List, Optional

from .base import ExtractionResult, ExtractionStrategy
from .calibration import ConfidenceCalibrator
from ..models import BusinessConcept, ConceptType, IntentType

logger = logging.getLogger(__name__)

# LLM concept type string -> ConceptType enum
LLM_TYPE_MAP = {
    "metric": ConceptType.METRIC,
    "dimension": ConceptType.DIMENSION,
    "entity": ConceptType.ENTITY,
    "filter": ConceptType.FILTER,
    "temporal": ConceptType.TEMPORAL,
}

# LLM intent string -> IntentType enum
LLM_INTENT_MAP = {
    "aggregate": IntentType.AGGREGATE,
    "filter": IntentType.FILTER,
    "group": IntentType.GROUP,
    "compare": IntentType.COMPARE,
    "trend": IntentType.TREND,
    "lookup": IntentType.LOOKUP,
    "join": IntentType.JOIN,
    "rank": IntentType.RANK,
}

SYSTEM_PROMPT = """You are a concept extractor for a data analytics knowledge graph. Your job is to
decompose a natural language question into structured business concepts that can
be mapped to entities in the graph.

For each concept you extract, provide:
- concept: The normalized concept name (lowercase, singular)
- type: One of "metric", "dimension", "entity", "filter", "temporal"
- confidence: Your confidence (0.0-1.0) that this is a real concept in the question
- matched_vocabulary_item: If the concept matches an item from the VOCABULARY section,
  put the exact vocabulary item name here. Otherwise null.
- synonyms: 2-3 alternative names for this concept
- reasoning: One sentence explaining why you classified it this way

Also identify query intents from: aggregate, filter, group, compare, trend, lookup, join, rank

Classification rules:
- "metric": Something that should be measured/aggregated (revenue, count, rate, score)
- "dimension": Something to group by (region, segment, category, department)
- "entity": A business object (customer, account, order, product, ticket)
- "filter": A condition to restrict results (active, enterprise, EMEA, closed won)
- "temporal": A time reference (this quarter, last 30 days, 2025, YTD)

When a concept could be multiple types, choose the most likely one and note
alternatives in reasoning. Prefer vocabulary matches over free-form extraction.

Respond with valid JSON only. No markdown, no explanation outside the JSON."""


class LLMHybridExtractionStrategy(ExtractionStrategy):
    """
    LLM + Embedding hybrid concept extraction.

    Uses LLM for structured concept decomposition with reasoning,
    then verifies each concept against the graph via embedding similarity.
    """

    strategy_name = "llm_hybrid"

    def __init__(
        self,
        storage,
        embedding_engine,
        llm_client,
        config=None,
        vocabulary_config=None,
    ):
        from .config import LLMHybridConfig
        from .vocabulary import GraphVocabularyCache

        self._storage = storage
        self._embedding_engine = embedding_engine
        self._llm_client = llm_client
        self._config = config or LLMHybridConfig()
        self._vocabulary_cache = GraphVocabularyCache(
            storage=storage,
            config=vocabulary_config,
        )
        self._calibrator = ConfidenceCalibrator()

    async def extract(
        self,
        question: str,
        graph_vocabulary=None,
        user_context=None,
    ) -> ExtractionResult:
        start = time.perf_counter()
        metadata: Dict[str, Any] = {}

        # Step 1: Get vocabulary
        role = user_context.get("role") if user_context else None
        vocabulary = graph_vocabulary or await self._vocabulary_cache.get_vocabulary(
            user_role=role,
        )
        metadata["vocabulary_entities_sent"] = vocabulary.total_entities
        metadata["vocabulary_token_estimate"] = vocabulary.token_estimate

        # Step 2+3: LLM extraction + supplemental embedding in parallel
        if self._config.parallel_supplemental:
            llm_task = self._llm_extract(question, vocabulary)
            supp_task = self._supplemental_embed(question)
            llm_result, supplemental = await asyncio.gather(
                llm_task, supp_task, return_exceptions=True,
            )
            # Handle exceptions from gather
            if isinstance(llm_result, Exception):
                raise llm_result
            if isinstance(supplemental, Exception):
                logger.warning("Supplemental embedding failed: %s", supplemental)
                supplemental = []
        else:
            llm_result = await self._llm_extract(question, vocabulary)
            supplemental = await self._supplemental_embed(question)

        concepts, intents = llm_result
        metadata["llm_concepts_raw"] = len(concepts)
        metadata["llm_intents"] = [i.value for i in intents]

        # Step 4: Grounding verification
        concepts = await self._ground_concepts(concepts, vocabulary)
        grounded = sum(1 for c in concepts if c.grounding_score and c.grounding_score >= 0.5)
        metadata["concepts_grounded"] = grounded
        metadata["concepts_ungrounded"] = len(concepts) - grounded

        # Step 5: Merge supplemental
        if supplemental and self._config.enable_supplemental:
            concepts = self._merge_supplemental(concepts, supplemental)

        # Step 6: Calibrate confidence
        for c in concepts:
            c.confidence = self._calibrator.calibrate_llm_hybrid(
                c.confidence, c.grounding_score
            )

        # Deduplicate + rank
        concepts = self._deduplicate(concepts)

        elapsed_ms = (time.perf_counter() - start) * 1000

        return ExtractionResult(
            concepts=concepts,
            intents=intents,
            extraction_strategy="llm_hybrid",
            extraction_time_ms=elapsed_ms,
            metadata=metadata,
        )

    async def _llm_extract(
        self,
        question: str,
        vocabulary,
    ) -> tuple:
        """Call LLM for structured concept extraction."""
        response = await self._llm_client.extract_concepts(
            question=question,
            vocabulary_prompt=vocabulary.prompt_text,
            system_prompt=SYSTEM_PROMPT,
        )

        # Parse concepts
        concepts = []
        for raw in response.get("concepts", []):
            concept_type = LLM_TYPE_MAP.get(
                raw.get("type", "entity"), ConceptType.ENTITY
            )
            concepts.append(BusinessConcept(
                concept=raw.get("concept", ""),
                original_text=raw.get("concept", ""),
                position=0,
                type=concept_type,
                synonyms=raw.get("synonyms", []),
                confidence=raw.get("confidence", 0.5),
                extraction_source="llm_hybrid",
                reasoning=raw.get("reasoning"),
            ))

            # If vocabulary match was specified, record it
            vocab_match = raw.get("matched_vocabulary_item")
            if vocab_match:
                entity_id = vocabulary.find_entity_by_name(vocab_match)
                if entity_id:
                    concepts[-1].matched_entity_id = entity_id
                    concepts[-1].grounding_score = 1.0

        # Parse intents
        intents = []
        for intent_str in response.get("intents", []):
            intent = LLM_INTENT_MAP.get(intent_str.lower())
            if intent:
                intents.append(intent)
        if not intents:
            intents = [IntentType.LOOKUP]

        return concepts, intents

    async def _ground_concepts(
        self,
        concepts: List[BusinessConcept],
        vocabulary,
    ) -> List[BusinessConcept]:
        """Verify concepts against graph via embedding similarity."""
        ungrounded = [
            c for c in concepts
            if c.grounding_score is None
        ]

        if not ungrounded:
            return concepts

        # Embed concept texts
        texts = [c.concept for c in ungrounded]
        try:
            embeddings = await self._embedding_engine._gemini_adapter.generate_batch_embeddings(
                texts, task_type="RETRIEVAL_QUERY"
            )
        except Exception as e:
            logger.warning("Batch embedding for grounding failed: %s", e)
            for c in ungrounded:
                c.grounding_score = 0.0
            return concepts

        # Vector search for each
        for concept, emb_vector in zip(ungrounded, embeddings):
            vector = emb_vector.vector if hasattr(emb_vector, "vector") else emb_vector
            try:
                results = self._storage.query("""
                    CALL db.index.vector.queryNodes(
                        'semantic_embedding_index', 1, $vector
                    )
                    YIELD node, score
                    RETURN node.id AS id, node.name AS name, score
                """, {"vector": vector})

                if results:
                    best = results[0]
                    concept.grounding_score = best.get("score", 0.0)
                    if not concept.matched_entity_id:
                        concept.matched_entity_id = best.get("id")

                    score = concept.grounding_score
                    if score >= self._config.grounding_threshold_strong:
                        pass
                    elif score >= 0.5:
                        concept.confidence *= 0.9
                    elif score >= self._config.grounding_threshold_weak:
                        concept.confidence *= 0.7
                    else:
                        concept.confidence *= self._config.ungrounded_confidence_penalty

                else:
                    concept.grounding_score = 0.0
                    concept.confidence *= self._config.ungrounded_confidence_penalty

            except Exception as e:
                logger.warning("Grounding search failed for '%s': %s", concept.concept, e)
                concept.grounding_score = 0.0

        return concepts

    async def _supplemental_embed(
        self, question: str
    ) -> List[BusinessConcept]:
        """Run embedding strategy for full question to catch LLM misses."""
        try:
            search_result = await self._embedding_engine.find_similar_by_text(
                query_text=question,
                min_similarity=self._config.supplemental_min_similarity,
                limit=10,
            )

            concepts = []
            for match in search_result.matches:
                entity_type = (match.entity_type or "").lower()
                from .embedding_strategy import ENTITY_TYPE_TO_CONCEPT, ENTITY_TYPE_CONFIDENCE
                concept_type = ENTITY_TYPE_TO_CONCEPT.get(entity_type, ConceptType.ENTITY)
                modifier = ENTITY_TYPE_CONFIDENCE.get(entity_type, 0.7)

                concepts.append(BusinessConcept(
                    concept=match.name,
                    original_text=match.name,
                    position=0,
                    type=concept_type,
                    confidence=match.similarity_score * modifier,
                    extraction_source="embedding_supplement",
                    matched_entity_id=match.entity_id,
                    grounding_score=match.similarity_score,
                ))

            return concepts
        except Exception as e:
            logger.warning("Supplemental embedding failed: %s", e)
            return []

    def _merge_supplemental(
        self,
        llm_concepts: List[BusinessConcept],
        supplemental: List[BusinessConcept],
    ) -> List[BusinessConcept]:
        """Merge supplemental embedding results with LLM results."""
        llm_ids = {c.matched_entity_id for c in llm_concepts if c.matched_entity_id}

        for supp in supplemental:
            if supp.matched_entity_id in llm_ids:
                for c in llm_concepts:
                    if c.matched_entity_id == supp.matched_entity_id:
                        c.confidence = min(1.0, c.confidence * 1.1)
                        c.extraction_source = "llm_hybrid"
                        break
            else:
                supp.extraction_source = "embedding_supplement"
                llm_concepts.append(supp)

        return llm_concepts

    def _deduplicate(
        self, concepts: List[BusinessConcept]
    ) -> List[BusinessConcept]:
        """Deduplicate by matched_entity_id or concept name."""
        seen: Dict[str, BusinessConcept] = {}
        for c in concepts:
            key = c.matched_entity_id or c.concept.lower()
            if key not in seen or c.confidence > seen[key].confidence:
                seen[key] = c
        return sorted(seen.values(), key=lambda c: c.confidence, reverse=True)
