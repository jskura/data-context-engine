"""Embedding-based extraction strategy."""

import logging
import time
from typing import Any, Dict, List, Optional, Tuple

from .base import ExtractionResult, ExtractionStrategy
from ..extraction import KeywordExtractor
from ..models import BusinessConcept, ConceptType, IntentType

logger = logging.getLogger(__name__)


class PhraseEmbeddingCache:
    """
    LRU cache for phrase embeddings.

    Caches the embedding vector for common phrases to avoid
    redundant Vertex AI API calls.
    """

    def __init__(self, maxsize: int = 1000):
        self._cache: Dict[str, List[float]] = {}
        self._maxsize = maxsize
        self._access_order: List[str] = []
        self.hits = 0
        self.misses = 0

    def get(self, phrase: str) -> Optional[List[float]]:
        """Get cached embedding for a phrase."""
        key = phrase.lower().strip()
        if key in self._cache:
            self.hits += 1
            # Move to end (most recently used)
            self._access_order.remove(key)
            self._access_order.append(key)
            return self._cache[key]
        self.misses += 1
        return None

    def put(self, phrase: str, embedding: List[float]) -> None:
        """Cache an embedding for a phrase."""
        key = phrase.lower().strip()
        if key in self._cache:
            self._access_order.remove(key)
        elif len(self._cache) >= self._maxsize:
            # Evict least recently used
            oldest = self._access_order.pop(0)
            del self._cache[oldest]
        self._cache[key] = embedding
        self._access_order.append(key)

    @property
    def hit_rate(self) -> float:
        total = self.hits + self.misses
        return self.hits / total if total > 0 else 0.0


# Entity type -> ConceptType mapping
ENTITY_TYPE_TO_CONCEPT: Dict[str, ConceptType] = {
    "glossary_term": ConceptType.METRIC,
    "glossary_category": ConceptType.DIMENSION,
    "metric": ConceptType.METRIC,
    "dbt_metric": ConceptType.METRIC,
    "dbt_measure": ConceptType.METRIC,
    "semantic_model": ConceptType.ENTITY,
    "dbt_semantic_model": ConceptType.ENTITY,
    "dbt_dimension": ConceptType.DIMENSION,
    "dimension": ConceptType.DIMENSION,
    "table": ConceptType.ENTITY,
    "view": ConceptType.ENTITY,
    "dataset": ConceptType.ENTITY,
    "dbt_model": ConceptType.ENTITY,
    "dbt_source": ConceptType.ENTITY,
    "dataform_table": ConceptType.ENTITY,
    "column": ConceptType.DIMENSION,
    "catalog_entry": ConceptType.ENTITY,
}

# Confidence modifiers by entity type
ENTITY_TYPE_CONFIDENCE: Dict[str, float] = {
    "glossary_term": 1.0,
    "glossary_category": 0.9,
    "metric": 1.0,
    "dbt_metric": 1.0,
    "dbt_measure": 0.95,
    "semantic_model": 0.9,
    "dbt_semantic_model": 0.9,
    "dbt_dimension": 1.0,
    "dimension": 1.0,
    "table": 0.85,
    "view": 0.85,
    "dataset": 0.85,
    "dbt_model": 0.8,
    "dbt_source": 0.8,
    "dataform_table": 0.8,
    "column": 0.75,
    "catalog_entry": 0.85,
}


class EmbeddingExtractionStrategy(ExtractionStrategy):
    """
    Embedding-based concept extraction.

    Extracts phrases from the question, embeds them, and finds
    the closest graph entities via vector similarity search.
    """

    strategy_name = "embedding"

    def __init__(
        self,
        storage,
        embedding_engine,
        config=None,
    ):
        from .config import EmbeddingExtractionConfig
        self._storage = storage
        self._embedding_engine = embedding_engine
        self._config = config or EmbeddingExtractionConfig()
        self._keyword_extractor = KeywordExtractor()
        self._phrase_cache = PhraseEmbeddingCache(
            maxsize=self._config.phrase_cache_size
        )

    async def extract(
        self,
        question: str,
        graph_vocabulary=None,
        user_context=None,
    ) -> ExtractionResult:
        start = time.perf_counter()
        metadata: Dict[str, Any] = {}

        # Step 1: Phrase extraction
        phrases = self._extract_phrases(question)
        metadata["phrases_extracted"] = len(phrases)

        # Step 2: Embed phrases (using cache where possible)
        phrase_embeddings = await self._embed_phrases(phrases)
        metadata["cache_hit_rate"] = self._phrase_cache.hit_rate

        # Step 3: Vector index search for each phrase
        all_matches = []
        for phrase, embedding in phrase_embeddings.items():
            matches = await self._search_similar(embedding)
            for match in matches:
                all_matches.append((phrase, match))

        metadata["raw_matches"] = len(all_matches)

        # Step 4: Convert matches to BusinessConcepts
        concepts = self._matches_to_concepts(all_matches, question)

        # Step 5: Intent detection (reuse regex-based, fast and accurate)
        from ..extraction import RegexConceptExtractor
        legacy = RegexConceptExtractor()
        intents = legacy.detect_intents(question)

        # Supplement intents from matched entity types
        intents = self._supplement_intents(intents, concepts)

        # Step 6: Deduplicate by entity_id
        concepts = self._deduplicate(concepts)

        elapsed_ms = (time.perf_counter() - start) * 1000

        return ExtractionResult(
            concepts=concepts,
            intents=intents,
            extraction_strategy="embedding",
            extraction_time_ms=elapsed_ms,
            metadata=metadata,
        )

    def _extract_phrases(self, question: str) -> List[str]:
        """Extract keywords, bigrams, and full question."""
        keywords = self._keyword_extractor.extract_keywords(question)

        # Bigrams from adjacent non-stop-words
        bigrams = []
        if self._config.include_bigrams and len(keywords) >= 2:
            for i in range(len(keywords) - 1):
                bigrams.append(f"{keywords[i]} {keywords[i + 1]}")

        # Deduplicate: if bigram contains a keyword, drop the keyword
        phrases = set()
        for bigram in bigrams:
            phrases.add(bigram)
        subsumed = set()
        for kw in keywords:
            for bg in bigrams:
                if kw in bg.split():
                    subsumed.add(kw)
                    break
        for kw in keywords:
            if kw not in subsumed:
                phrases.add(kw)

        # Add full question
        if self._config.include_full_question:
            phrases.add(question)

        # Limit to max_phrases
        result = list(phrases)
        if len(result) > self._config.max_phrases:
            bigram_set = set(bigrams)
            sorted_phrases = (
                [p for p in result if p in bigram_set]
                + [p for p in result if p not in bigram_set and p != question]
                + ([question] if question in result else [])
            )
            result = sorted_phrases[: self._config.max_phrases]

        return result

    async def _embed_phrases(
        self, phrases: List[str]
    ) -> Dict[str, List[float]]:
        """Embed phrases, using cache where possible."""
        result = {}
        uncached = []

        for phrase in phrases:
            cached = self._phrase_cache.get(phrase)
            if cached is not None:
                result[phrase] = cached
            else:
                uncached.append(phrase)

        if uncached:
            # Batch embed all uncached phrases in single API call
            embeddings = await self._embedding_engine._gemini_adapter.generate_batch_embeddings(
                uncached, task_type="RETRIEVAL_QUERY"
            )
            for phrase, emb_vector in zip(uncached, embeddings):
                vector = emb_vector.vector if hasattr(emb_vector, "vector") else emb_vector
                result[phrase] = vector
                self._phrase_cache.put(phrase, vector)

        return result

    async def _search_similar(
        self, query_vector: List[float]
    ) -> List[Dict[str, Any]]:
        """Search Neo4j vector index for similar entities."""
        if self._config.use_vector_index:
            query = """
            CALL db.index.vector.queryNodes(
                'semantic_embedding_index', $top_k, $query_vector
            )
            YIELD node, score
            WHERE score >= $min_similarity
            RETURN node.id AS id,
                   node.name AS name,
                   node.type AS entity_type,
                   node.description AS description,
                   node.definition AS definition,
                   node.sql_expression AS sql_expression,
                   score
            """
            try:
                results = self._storage.query(query, {
                    "top_k": self._config.max_matches_per_phrase,
                    "query_vector": query_vector,
                    "min_similarity": self._config.min_similarity,
                })
            except Exception as e:
                logger.warning("Vector index query failed, using fallback: %s", e)
                results = []
        else:
            results = []

        return results

    def _matches_to_concepts(
        self,
        matches: List[Tuple[str, Dict[str, Any]]],
        question: str,
    ) -> List[BusinessConcept]:
        """Convert vector search matches to BusinessConcept objects."""
        concepts = []
        for phrase, match in matches:
            entity_type = (match.get("entity_type") or "").lower()
            similarity = match.get("score", 0.0)

            # Determine concept type
            concept_type = self._infer_concept_type(
                entity_type, match.get("definition", "")
            )

            # Calculate confidence
            type_modifier = ENTITY_TYPE_CONFIDENCE.get(entity_type, 0.7)
            confidence = similarity * type_modifier

            # Find position in question (approximate)
            phrase_lower = phrase.lower()
            q_lower = question.lower()
            position = q_lower.find(phrase_lower)
            if position == -1:
                position = 0

            concepts.append(BusinessConcept(
                concept=match.get("name", phrase),
                original_text=phrase,
                position=position,
                type=concept_type,
                synonyms=[],
                confidence=confidence,
                extraction_source="embedding",
                matched_entity_id=match.get("id"),
                grounding_score=similarity,
            ))

        return concepts

    def _infer_concept_type(
        self, entity_type: str, definition: str = ""
    ) -> ConceptType:
        """Infer ConceptType from entity type and definition."""
        if entity_type == "glossary_term" and definition:
            def_lower = definition.lower()
            if any(w in def_lower for w in ["metric", "measure", "sum", "count", "rate", "ratio"]):
                return ConceptType.METRIC
            if any(w in def_lower for w in ["dimension", "category", "segment", "group"]):
                return ConceptType.DIMENSION
            return ConceptType.ENTITY

        return ENTITY_TYPE_TO_CONCEPT.get(entity_type, ConceptType.ENTITY)

    def _supplement_intents(
        self, intents: List[IntentType], concepts: List[BusinessConcept]
    ) -> List[IntentType]:
        """Add intents based on matched entity types."""
        intent_set = set(intents)
        has_metric = any(c.type == ConceptType.METRIC for c in concepts)
        multi_table = len({
            c.matched_entity_id for c in concepts
            if c.type == ConceptType.ENTITY and c.matched_entity_id
        }) > 1

        if has_metric and IntentType.AGGREGATE not in intent_set:
            intent_set.add(IntentType.AGGREGATE)
        if multi_table and IntentType.JOIN not in intent_set:
            intent_set.add(IntentType.JOIN)

        return list(intent_set)

    def _deduplicate(
        self, concepts: List[BusinessConcept]
    ) -> List[BusinessConcept]:
        """Deduplicate by matched_entity_id, keeping highest confidence."""
        seen: Dict[str, BusinessConcept] = {}
        for c in concepts:
            key = c.matched_entity_id or c.concept.lower()
            if key not in seen or c.confidence > seen[key].confidence:
                seen[key] = c
        return sorted(seen.values(), key=lambda c: c.confidence, reverse=True)
