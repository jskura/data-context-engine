"""
NL2SQL Context Generator.

This module provides the main ContextGenerator class that orchestrates
the complete 7-step context generation process:

    1. Parse question -> extract business concepts
    2. Match concepts to glossary terms (Business Layer)
    3. Find semantic definitions (Semantic Layer)
    4. Resolve to logical models (Logical Layer)
    5. Map to physical columns (Physical Layer)
    6. Discover join paths between tables
    7. Package context for LLM consumption

The generator integrates all components:
- ConceptExtractor: Extracts concepts from natural language
- GraphTraverser: Traverses the knowledge graph across layers
- ExampleQueryFinder: Finds similar example queries
- ContextPackager: Packages results for LLM consumption
"""

import asyncio
import logging
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Type

from ..core.storage_adapter import GraphStorageAdapter
from ..pathfinder import PathDiscoveryEngine
from ..layers import LayerClassifier
from ..personalization import RoleScorer, RoleType

from .models import (
    BusinessConcept,
    ContextPackage,
    ContextGenerateRequest,
    ContextGenerateResponse,
    DiscoverySource,
    EmbeddingDiscoveryResult,
    GlossaryTermMatch,
    MatchType,
    MetricDefinition,
    TableRecommendation,
    UserContext,
)

logger = logging.getLogger(__name__)
from .extraction import ConceptExtractor, KeywordExtractor
from .traversal import GraphTraverser, TraversalConfig, ExampleQueryFinder
from .packaging import ContextPackager, PackagingConfig, PromptFormatter


@dataclass
class RerankConfig:
    """Configuration for Step 6.8 result reranking."""
    enabled: bool = True
    weight_base_score: float = 0.40
    weight_semantic_mapping: float = 0.25
    weight_multi_source: float = 0.15
    weight_concept_coverage: float = 0.10
    weight_join_connectivity: float = 0.10


@dataclass
class ContextGeneratorConfig:
    """Configuration for the context generator."""

    # Traversal settings
    traversal_config: TraversalConfig = field(default_factory=TraversalConfig)

    # Packaging settings
    packaging_config: PackagingConfig = field(default_factory=PackagingConfig)

    # Reranking settings
    rerank_config: RerankConfig = field(default_factory=RerankConfig)

    # Enable caching
    enable_caching: bool = True

    # Cache TTL in seconds
    cache_ttl_seconds: int = 3600

    # Maximum processing time in seconds
    max_processing_time: float = 30.0

    # Default output format
    default_output_format: str = "standard"

    # Embedding discovery settings
    enable_embedding_discovery: bool = True
    embedding_min_similarity: float = 0.4
    embedding_max_results: int = 20
    embedding_mode: str = "semantic"  # structural, semantic, or hybrid


class ContextGenerator:
    """
    Main orchestrator for NL2SQL context generation.

    Coordinates the complete 7-step process to generate rich context
    from natural language questions, optimized for LLM consumption.

    Example:
        >>> generator = ContextGenerator(storage, pathfinder)
        >>> context = await generator.generate(
        ...     "What are our top customers by revenue?",
        ...     user_context={"role": "Sales Analyst"}
        ... )
        >>> print(context.prompt_context)
    """

    def __init__(
        self,
        storage: GraphStorageAdapter,
        pathfinder: Optional[PathDiscoveryEngine] = None,
        layer_classifier: Optional[LayerClassifier] = None,
        config: Optional[ContextGeneratorConfig] = None,
        embedding_engine: Optional[Any] = None,
        llm_client: Optional[Any] = None,
        extraction_config: Optional[Any] = None,
    ):
        """
        Initialize the context generator.

        Args:
            storage: Graph storage adapter for database queries
            pathfinder: Path discovery engine for join paths
            layer_classifier: Classifier for entity layers
            config: Generator configuration
            embedding_engine: Optional DualEmbeddingEngine for semantic discovery
        """
        self._storage = storage
        self._pathfinder = pathfinder
        self._layer_classifier = layer_classifier or LayerClassifier()
        self._config = config or ContextGeneratorConfig()
        self._embedding_engine = embedding_engine

        # Initialize components with strategy support
        self._concept_extractor = ConceptExtractor(
            strategy=getattr(extraction_config, 'default_strategy', 'regex') if extraction_config else 'regex',
            storage=storage,
            embedding_engine=embedding_engine,
            llm_client=llm_client,
            config=extraction_config,
        )
        self._keyword_extractor = KeywordExtractor()
        self._traverser = GraphTraverser(
            storage=storage,
            pathfinder=pathfinder,
            layer_classifier=self._layer_classifier,
            config=self._config.traversal_config,
        )
        self._example_finder = ExampleQueryFinder(
            storage=storage,
            max_examples=self._config.packaging_config.max_examples,
        )
        self._packager = ContextPackager(config=self._config.packaging_config)

        # Role scorer for personalization (Step 6.5)
        self._role_scorer: Optional[RoleScorer] = None
        try:
            self._role_scorer = RoleScorer(storage)
        except Exception:
            pass  # Graceful degradation if storage doesn't support it

        # Formatter registry
        self._formatters: Dict[str, PromptFormatter] = {
            "standard": PromptFormatter(),
        }

        # Simple cache
        self._cache: Dict[str, ContextPackage] = {}

    def register_formatter(
        self,
        name: str,
        formatter: PromptFormatter,
    ) -> None:
        """
        Register a custom formatter.

        Args:
            name: Formatter name (e.g., "google_ca", "openai")
            formatter: The formatter instance
        """
        self._formatters[name] = formatter

    async def generate(
        self,
        question: str,
        user_context: Optional[Dict[str, Any]] = None,
        max_tables: int = 10,
        max_examples: int = 5,
        include_sample_values: bool = True,
        output_format: str = "standard",
        extraction_strategy: Optional[str] = None,
    ) -> ContextPackage:
        """
        Generate context for a natural language question.

        This is the main entry point that orchestrates the complete
        7-step context generation process.

        Args:
            question: Natural language question
            user_context: Optional user context dict
            max_tables: Maximum tables to recommend
            max_examples: Maximum example queries
            include_sample_values: Whether to include sample values
            output_format: Output format name

        Returns:
            ContextPackage with all generated context
        """
        start_time = time.time()

        # Check cache
        cache_key = self._make_cache_key(question, user_context, extraction_strategy)
        if self._config.enable_caching and cache_key in self._cache:
            return self._cache[cache_key]

        self._config.packaging_config.max_tables = max_tables

        # Parse user context
        parsed_user_context = None
        if user_context:
            parsed_user_context = UserContext.from_dict(user_context)

        # Step 1: Extract business concepts from the question
        extraction_result = await self._concept_extractor.extract(
            question=question,
            strategy=extraction_strategy,
            user_context=user_context,
        )

        # Handle both ExtractionResult objects and plain lists (backward compat)
        if hasattr(extraction_result, 'concepts'):
            concepts = extraction_result.concepts
            intents = extraction_result.intents
        else:
            concepts = extraction_result
            intents = self._concept_extractor.detect_intents(question)

        # Determine which extraction strategy was used
        strategy_used = extraction_strategy or "regex"
        if hasattr(extraction_result, 'extraction_strategy'):
            strategy_used = extraction_result.extraction_strategy
        elif hasattr(extraction_result, 'metadata') and isinstance(extraction_result.metadata, dict):
            strategy_used = extraction_result.metadata.get("strategy", strategy_used)

        # Step 1.5: Concept-driven embedding search (TWO-PASS: runs BEFORE traversal)
        # Discovered glossary terms enrich the concept list for Steps 2-6.
        # Skipped when Step 1 already used embedding-based extraction.
        concept_embedding_result = None
        if (
            self._embedding_engine
            and self._config.enable_embedding_discovery
        ):
            concept_embedding_result = await self._discover_concepts_via_embeddings(
                concepts, strategy_used,
            )
            # Enrich concepts with discovered glossary terms
            if concept_embedding_result and concept_embedding_result.glossary_matches:
                concepts = self._enrich_concepts(concepts, concept_embedding_result)

        # Steps 2-6 + Step 3A: graph traversal + raw question embedding (parallel)
        if (
            self._embedding_engine
            and self._config.enable_embedding_discovery
        ):
            traversal_result, embedding_result = await asyncio.gather(
                self._traverser.traverse(concepts=concepts, user_context=user_context),
                self._discover_via_embeddings(question),
            )
            # Merge Step 3A results
            if embedding_result and embedding_result.raw_matches:
                embedding_result.table_matches = await self._hydrate_embedding_tables(
                    embedding_result.table_matches
                )
                traversal_result = self._merge_results(traversal_result, embedding_result)
            # Merge Step 1.5 table results (glossary terms already enriched concepts)
            if concept_embedding_result and concept_embedding_result.table_matches:
                concept_embedding_result.table_matches = (
                    await self._hydrate_embedding_tables(
                        concept_embedding_result.table_matches
                    )
                )
                traversal_result = self._merge_results(
                    traversal_result, concept_embedding_result
                )
        else:
            traversal_result = await self._traverser.traverse(
                concepts=concepts,
                user_context=user_context,
            )

        # Step 5.8: Bridge unresolved concepts (embedding + join verification)
        # Check only against top-10 tables (some tables from merge may get cut by max_tables later)
        bridge_tables = await self._bridge_unresolved_concepts(
            concepts, traversal_result,
        )
        if bridge_tables:
            # Insert bridge tables at high priority so they survive max_tables cut
            for bt in bridge_tables:
                bt.relevance_score = max(bt.relevance_score, 0.85)  # ensure they rank high
            traversal_result.recommended_tables.extend(bridge_tables)
            # Re-sort so bridge tables are near the top
            traversal_result.recommended_tables.sort(
                key=lambda t: t.relevance_score, reverse=True
            )

        # Step 6.5: Apply role-based personalization
        if (
            self._role_scorer
            and user_context
            and user_context.get("role")
        ):
            role = RoleType.from_string(user_context["role"])
            if role and traversal_result.recommended_tables:
                table_ids_for_scoring = [
                    t.canonical_id for t in traversal_result.recommended_tables
                ]
                role_scores = self._role_scorer.score_entities(
                    entity_ids=table_ids_for_scoring,
                    role=role,
                    user_id=user_context.get("user_id"),
                )
                score_map = {s.entity_id: s.total_score for s in role_scores}
                for table in traversal_result.recommended_tables:
                    rs = score_map.get(table.canonical_id, 0.0)
                    if rs > 0:
                        table.relevance_score = self._role_scorer.adjust_relevance(
                            table.canonical_id,
                            table.relevance_score,
                            rs,
                        )
                # Re-sort by adjusted relevance
                traversal_result.recommended_tables.sort(
                    key=lambda t: t.relevance_score, reverse=True
                )

                # Score metrics by role relevance
                self._score_metrics_by_role(
                    traversal_result.metric_definitions, role
                )

                # Boost join paths connecting role-relevant tables
                self._boost_join_paths_by_role(
                    traversal_result.join_paths, score_map
                )

                # Populate recommended filters based on role
                self._populate_role_filters(
                    traversal_result.recommended_tables, role
                )

        # Step 6.8: Rerank results across all discovery sources
        self._rerank_results(
            traversal_result, concepts,
        )

        # Find similar example queries
        table_ids = [t.canonical_id for t in traversal_result.recommended_tables]
        example_queries = await self._example_finder.find_similar_queries(
            concepts=concepts,
            table_ids=table_ids,
        )

        # Step 7: Package context
        context = self._packager.package(
            question=question,
            concepts=concepts,
            intents=intents,
            traversal_result=traversal_result,
            example_queries=example_queries,
            user_context=parsed_user_context,
        )

        # Add processing time to metadata
        processing_time = (time.time() - start_time) * 1000
        context.metadata["total_processing_time_ms"] = processing_time

        # Add extraction metadata
        if hasattr(extraction_result, 'to_dict'):
            context.metadata["extraction"] = extraction_result.to_dict()

        # Add embedding discovery metadata
        if traversal_result.embedding_discovery:
            context.metadata["embedding_discovery"] = traversal_result.embedding_discovery
            source_counts = {ds.value: 0 for ds in DiscoverySource}
            for t in context.recommended_tables:
                src = getattr(t, "discovery_source", DiscoverySource.KEYWORD)
                src_val = src.value if hasattr(src, 'value') else str(src)
                source_counts[src_val] = source_counts.get(src_val, 0) + 1
            context.metadata["discovery_source_counts"] = source_counts

        # Cache result
        if self._config.enable_caching:
            self._cache[cache_key] = context

        return context

    async def _bridge_unresolved_concepts(
        self,
        concepts: list,
        traversal_result,
    ) -> list:
        """
        Bridge discovery: for concepts with no tables, find dimension tables
        via column-name search + join path verification to existing tables.
        """
        from .models import TableRecommendation, ColumnInfo

        # Find unresolved concepts — concepts whose model_references
        # don't appear in the TOP tables (the ones that will survive max_tables cut)
        top_tables = sorted(
            traversal_result.recommended_tables,
            key=lambda t: t.relevance_score, reverse=True,
        )[:10]  # Check against top-10 only
        top_table_ids = {t.canonical_id for t in top_tables}
        resolved_concepts: set = set()
        for m in traversal_result.semantic_mappings:
            if any(ref in top_table_ids for ref in (m.model_references or [])):
                resolved_concepts.add(m.concept.concept)

        unresolved = [c for c in concepts if c.concept not in resolved_concepts]
        import logging
        logger = logging.getLogger(__name__)
        logger.info(f"Bridge discovery: resolved={list(resolved_concepts)}, unresolved={[c.concept for c in unresolved]}, table_count={len(top_table_ids)}")
        if not unresolved:
            return []

        storage = self._traverser._storage
        current_table_ids = {t.canonical_id for t in traversal_result.recommended_tables}
        bridge_tables = []

        for concept in unresolved:
            # Search for columns matching the concept name
            try:
                col_results = storage.query(
                    """
                    MATCH (c:Entity)
                    WHERE c.type = 'column'
                      AND toLower(c.name) CONTAINS toLower($concept_name)
                    RETURN c.id AS col_id, c.name AS col_name
                    LIMIT 20
                    """,
                    {"concept_name": concept.concept},
                )
            except Exception:
                continue

            if not col_results:
                continue

            col_ids = [r["col_id"] for r in col_results if r.get("col_id")]
            if not col_ids:
                continue

            # Find parent tables of those columns
            try:
                parent_results = storage.query(
                    """
                    MATCH (t:Entity)-[r]-(c:Entity)
                    WHERE c.id IN $col_ids
                      AND (type(r) CONTAINS 'HAS_COLUMN' OR type(r) CONTAINS 'CONTAINS')
                      AND t.type IN ['table', 'view', 'dbt_model', 'dbt_source', 'dataform_table']
                      AND NOT t.id IN $existing_ids
                    RETURN DISTINCT t.id AS table_id, t.name AS table_name,
                           t.description AS description,
                           t.source_system AS source_system,
                           collect(DISTINCT c.name) AS matched_columns
                    LIMIT 5
                    """,
                    {"col_ids": col_ids, "existing_ids": list(current_table_ids)},
                )
            except Exception:
                continue

            # Verify join path to existing tables
            for pr in parent_results:
                table_id = pr.get("table_id")
                if not table_id or table_id in current_table_ids:
                    continue

                try:
                    join_results = storage.query(
                        """
                        MATCH (t1:Entity)-[r]-(t2:Entity)
                        WHERE t1.id = $candidate_id
                          AND t2.id IN $existing_ids
                          AND (type(r) CONTAINS 'JOINED_ON'
                               OR type(r) CONTAINS 'QUERIED_TOGETHER'
                               OR type(r) CONTAINS 'SAME_AS')
                        RETURN t2.id AS joined_table LIMIT 1
                        """,
                        {"candidate_id": table_id, "existing_ids": list(current_table_ids)},
                    )
                except Exception:
                    continue

                if not join_results:
                    continue

                joined_via = join_results[0].get("joined_table", "").split(".")[-1]
                matched_cols = pr.get("matched_columns", [])

                # Fetch columns for this table
                try:
                    col_data = storage.query(
                        """
                        MATCH (t:Entity)-[r]-(c:Entity)
                        WHERE t.id = $table_id
                          AND (type(r) CONTAINS 'HAS_COLUMN' OR type(r) CONTAINS 'CONTAINS')
                          AND c.type = 'column'
                        RETURN c.id AS id, c.name AS name,
                               c.data_type AS data_type, c.description AS description
                        LIMIT 50
                        """,
                        {"table_id": table_id},
                    )
                except Exception:
                    col_data = []

                columns = [
                    ColumnInfo(
                        canonical_id=c.get("id", ""),
                        name=c.get("name", ""),
                        data_type=c.get("data_type", "STRING"),
                        description=c.get("description"),
                    )
                    for c in col_data
                ]

                bridge_tables.append(TableRecommendation(
                    canonical_id=table_id,
                    name=pr.get("table_name", ""),
                    description=pr.get("description"),
                    relevance_score=0.75,
                    relevance_reason=(
                        f"Dimension table for '{concept.concept}' "
                        f"(cols: {', '.join(matched_cols[:3])}; joins to {joined_via})"
                    ),
                    columns=columns,
                    row_count=None,
                    quality_score=None,
                    usage_frequency=0,
                    warnings=[],
                    discovery_source="join_bridge",
                ))
                current_table_ids.add(table_id)

                # Max 3 bridged tables per concept
                if len([t for t in bridge_tables
                        if concept.concept in (t.relevance_reason or '')]) >= 3:
                    break

        return bridge_tables

    async def _discover_via_embeddings(
        self,
        question: str,
    ) -> EmbeddingDiscoveryResult:
        """
        Discover entities via embedding-based semantic similarity.

        Runs in parallel with graph traversal for zero added latency.
        Gracefully degrades if embedding engine fails.
        """
        result = EmbeddingDiscoveryResult(
            min_similarity_used=self._config.embedding_min_similarity,
        )

        try:
            # Convert mode string to EmbeddingMode enum
            embedding_mode = None
            try:
                from ..embeddings.models import EmbeddingMode
                mode_map = {"structural": EmbeddingMode.STRUCTURAL, "semantic": EmbeddingMode.SEMANTIC, "hybrid": EmbeddingMode.HYBRID}
                embedding_mode = mode_map.get(self._config.embedding_mode)
            except ImportError:
                pass

            search_result = await self._embedding_engine.find_similar_by_text(
                query_text=question,
                mode=embedding_mode,
                min_similarity=self._config.embedding_min_similarity,
                limit=self._config.embedding_max_results,
            )

            result.search_time_ms = search_result.search_time_ms
            result.total_candidates = search_result.total_found

            for match in search_result.matches:
                raw = match.to_dict()
                result.raw_matches.append(raw)

                entity_type = (match.entity_type or "").lower()

                if entity_type in ("glossary_term", "glossaryterm"):
                    result.glossary_matches.append(GlossaryTermMatch(
                        term_id=match.entity_id,
                        term_name=match.name,
                        definition=match.properties.get("definition", ""),
                        match_type=MatchType.RELATED,
                        match_confidence=match.similarity_score,
                        sql_expression=match.properties.get("sql_expression"),
                        discovery_source=DiscoverySource.EMBEDDING,
                    ))
                elif entity_type in ("table", "view", "dbt_model", "catalog_entry"):
                    result.table_matches.append(TableRecommendation(
                        canonical_id=match.entity_id,
                        name=match.name,
                        description=match.properties.get("description"),
                        relevance_score=match.similarity_score,
                        relevance_reason=f"Semantic similarity ({match.similarity_score:.2f})",
                        columns=[],
                        discovery_source=DiscoverySource.EMBEDDING,
                    ))

        except Exception as e:
            logger.warning("Embedding discovery failed (graceful degradation): %s", e)

        return result

    async def _discover_concepts_via_embeddings(
        self,
        concepts: List[BusinessConcept],
        extraction_strategy: str = "regex",
    ) -> EmbeddingDiscoveryResult:
        """
        Step 1.5: Concept-driven semantic search (two-pass design).

        Uses the processed concepts from Step 1 — normalized names, expanded
        abbreviations, and domain synonyms — as embedding search queries.

        Runs BEFORE graph traversal so discovered glossary terms can enrich
        the concept list that feeds Steps 2-6.

        Skipped when Step 1 used 'embedding' or 'llm_hybrid' strategy
        (those already do per-concept embedding search).
        """
        result = EmbeddingDiscoveryResult(
            min_similarity_used=self._config.embedding_min_similarity,
        )

        # Strategy coordination: skip if Step 1 already used embeddings
        if extraction_strategy in ("embedding", "llm_hybrid"):
            logger.info("Step 1.5 skipped: extraction strategy '%s' already used embeddings", extraction_strategy)
            return result

        if not concepts:
            return result

        try:
            embedding_mode = None
            try:
                from ..embeddings.models import EmbeddingMode
                mode_map = {
                    "structural": EmbeddingMode.STRUCTURAL,
                    "semantic": EmbeddingMode.SEMANTIC,
                    "hybrid": EmbeddingMode.HYBRID,
                }
                embedding_mode = mode_map.get(self._config.embedding_mode)
            except ImportError:
                pass

            # Build search phrases from processed concepts
            search_phrases = self._build_concept_search_phrases(concepts)
            per_phrase_limit = max(5, self._config.embedding_max_results // max(len(search_phrases), 1))

            # Run all phrase searches in parallel
            search_tasks = [
                self._embedding_engine.find_similar_by_text(
                    query_text=phrase,
                    mode=embedding_mode,
                    min_similarity=self._config.embedding_min_similarity,
                    limit=per_phrase_limit,
                )
                for phrase in search_phrases
            ]
            search_results = await asyncio.gather(*search_tasks, return_exceptions=True)

            seen_entity_ids: set = set()
            total_search_time = 0.0

            for phrase, search_result in zip(search_phrases, search_results):
                if isinstance(search_result, Exception):
                    logger.debug("Concept embedding search failed for '%s': %s", phrase, search_result)
                    continue

                total_search_time += search_result.search_time_ms

                for match in search_result.matches:
                    if match.entity_id in seen_entity_ids:
                        continue
                    seen_entity_ids.add(match.entity_id)

                    raw = match.to_dict()
                    raw["concept_search_phrase"] = phrase
                    result.raw_matches.append(raw)

                    entity_type = (match.entity_type or "").lower()

                    if entity_type in ("glossary_term", "glossaryterm"):
                        result.glossary_matches.append(GlossaryTermMatch(
                            term_id=match.entity_id,
                            term_name=match.name,
                            definition=match.properties.get("definition", ""),
                            match_type=MatchType.RELATED,
                            match_confidence=match.similarity_score,
                            sql_expression=match.properties.get("sql_expression"),
                            discovery_source=DiscoverySource.CONCEPT_EMBEDDING,
                        ))
                    elif entity_type in ("table", "view", "dbt_model", "catalog_entry"):
                        result.table_matches.append(TableRecommendation(
                            canonical_id=match.entity_id,
                            name=match.name,
                            description=match.properties.get("description"),
                            relevance_score=match.similarity_score,
                            relevance_reason=(
                                f"Concept semantic match for '{phrase}' "
                                f"({match.similarity_score:.2f})"
                            ),
                            columns=[],
                            discovery_source=DiscoverySource.CONCEPT_EMBEDDING,
                        ))

            result.search_time_ms = total_search_time
            result.total_candidates = len(seen_entity_ids)

        except Exception as e:
            logger.warning(
                "Concept embedding discovery failed (graceful degradation): %s", e
            )

        return result

    @staticmethod
    def _enrich_concepts(
        concepts: List[BusinessConcept],
        embedding_result: EmbeddingDiscoveryResult,
    ) -> List[BusinessConcept]:
        """
        Enrich concept list with glossary terms discovered by embedding search.

        Creates new BusinessConcept objects from embedding-discovered glossary
        terms and appends them to the list. The graph traversal (Steps 2-6)
        can then walk from these terms through the full 4-layer path.

        Caps at 3 new concepts to avoid flooding the traversal.
        """
        from .models import ConceptType

        existing_names = {c.concept.lower() for c in concepts}
        enriched = list(concepts)  # copy
        added = 0

        for glossary_match in embedding_result.glossary_matches:
            term_name = glossary_match.term_name.lower()
            if term_name in existing_names:
                continue
            if added >= 3:
                break

            enriched.append(BusinessConcept(
                concept=term_name,
                original_text=glossary_match.term_name,
                position=-1,  # not from question text
                type=ConceptType.ENTITY,
                confidence=glossary_match.match_confidence,
                extraction_source="concept_embedding",
                matched_entity_id=glossary_match.term_id,
            ))
            existing_names.add(term_name)
            added += 1

        return enriched

    @staticmethod
    def _build_concept_search_phrases(
        concepts: List[BusinessConcept],
    ) -> List[str]:
        """
        Build search phrases from processed concepts.

        Uses the normalized concept name directly (no type-context suffixes —
        empirically unhelpful for text-embedding-005). Adds one meaningfully
        different synonym per concept as a bonus phrase.
        """
        phrases: List[str] = []
        seen: set = set()

        for concept in concepts:
            concept_name = concept.concept
            if concept_name in seen:
                continue
            seen.add(concept_name)
            phrases.append(concept_name)

            # Add one extra synonym if meaningfully different
            for syn in concept.synonyms:
                if syn != concept_name and syn not in seen and len(syn) > 3:
                    seen.add(syn)
                    phrases.append(syn)
                    break

        return phrases[:6]

    async def _hydrate_embedding_tables(
        self,
        tables: List[TableRecommendation],
    ) -> List[TableRecommendation]:
        """Fetch column details for tables discovered via embeddings."""
        if not tables:
            return tables

        table_ids = [t.canonical_id for t in tables if t.canonical_id]
        if not table_ids:
            return tables

        try:
            query = """
            MATCH (t:Entity)-[r]->(c:Entity)
            WHERE t.type IN ['table', 'view', 'dataset']
              AND type(r) CONTAINS 'HAS_COLUMN'
              AND c.type = 'column'
              AND t.id IN $table_ids
            RETURN t.id as table_id,
                   collect({
                       id: c.id,
                       name: c.name,
                       type: c.data_type,
                       description: c.description
                   }) as columns
            """
            results = self._storage.query(query, {"table_ids": table_ids})

            col_map = {}
            for r in results:
                from .models import ColumnInfo
                cols = []
                for c in r.get("columns", []):
                    if c.get("id"):
                        cols.append(ColumnInfo(
                            canonical_id=c["id"],
                            name=c.get("name", ""),
                            data_type=c.get("type", "STRING"),
                            description=c.get("description"),
                        ))
                col_map[r["table_id"]] = cols

            for table in tables:
                if table.canonical_id in col_map:
                    table.columns = col_map[table.canonical_id]

        except Exception as e:
            logger.warning("Failed to hydrate embedding tables: %s", e)

        return tables

    def _rerank_results(
        self,
        traversal_result: Any,
        concepts: List[BusinessConcept],
    ) -> None:
        """
        Step 6.8: Unified 5-component weighted reranking.

        Produces a composite score from:
        1. Normalized base score (global min/max)
        2. Semantic mapping strength (graph structural signal)
        3. Multi-source agreement (discovery path count)
        4. Concept coverage (via semantic mappings, not text matching)
        5. Join connectivity (join path participation)

        Weights are configurable via RerankConfig for eval-driven tuning.
        """
        rc = self._config.rerank_config
        if not rc.enabled:
            return

        tables = traversal_result.recommended_tables
        if not tables:
            return

        # --- Pre-compute lookup structures ---

        # Semantic mapping index: table_id -> set of concept names
        mapping_table_ids: Dict[str, set] = {}  # table_id -> concept names
        mapping_col_to_table: Dict[str, str] = {}  # col_id -> table_id
        for t in tables:
            for col in t.columns:
                mapping_col_to_table[col.canonical_id] = t.canonical_id

        for m in traversal_result.semantic_mappings:
            concept_name = m.concept.concept
            for ref in (m.model_references or []):
                mapping_table_ids.setdefault(ref, set()).add(concept_name)
            for col_ref in (m.column_references or []):
                parent_tid = mapping_col_to_table.get(col_ref)
                if parent_tid:
                    mapping_table_ids.setdefault(parent_tid, set()).add(concept_name)

        # Source tracking
        table_source_map: Dict[str, set] = {}
        for t in tables:
            tid = t.canonical_id
            table_source_map.setdefault(tid, set())
            src = t.discovery_source.value if hasattr(t.discovery_source, 'value') else str(t.discovery_source)
            table_source_map[tid].add(src)
            for ds in t.discovery_sources:
                ds_val = ds.value if hasattr(ds, 'value') else str(ds)
                table_source_map[tid].add(ds_val)

        # Join connectivity
        connected_table_ids: Dict[str, int] = {}
        for jp in traversal_result.join_paths:
            for tid in jp.tables:
                connected_table_ids[tid] = connected_table_ids.get(tid, 0) + 1

        # Global score normalization bounds
        all_scores = [t.relevance_score for t in tables]
        global_min = min(all_scores)
        global_max = max(all_scores)
        score_spread = global_max - global_min

        n_tables = len(tables)

        for t in tables:
            # --- Component 1: Normalized base score ---
            if score_spread > 0:
                comp_base = (t.relevance_score - global_min) / score_spread
            else:
                comp_base = 0.5

            # --- Component 2: Semantic mapping strength ---
            mapped_concepts = mapping_table_ids.get(t.canonical_id, set())
            has_direct_col_refs = any(
                t.canonical_id in (m.model_references or [])
                or any(
                    mapping_col_to_table.get(cr) == t.canonical_id
                    for cr in (m.column_references or [])
                )
                for m in traversal_result.semantic_mappings
                if m.column_references
            )
            has_model_refs = bool(mapped_concepts)

            if has_direct_col_refs:
                comp_semantic = 1.0
            elif has_model_refs:
                comp_semantic = 0.8
            else:
                # Check if any columns match glossary term names
                glossary_names = {g.term_name.lower() for g in traversal_result.glossary_matches}
                col_names = {col.name.lower() for col in t.columns}
                if glossary_names & col_names:
                    comp_semantic = 0.6
                else:
                    src = t.discovery_source.value if hasattr(t.discovery_source, 'value') else str(t.discovery_source)
                    if src == "join_bridge":
                        comp_semantic = 0.4
                    elif src in ("embedding", "concept_embedding"):
                        comp_semantic = 0.3
                    else:
                        comp_semantic = 0.2

            # --- Component 3: Multi-source agreement ---
            sources = table_source_map.get(t.canonical_id, set())
            t.discovery_sources = [
                DiscoverySource(s) for s in sources
                if s in DiscoverySource._value2member_map_
            ]
            n_sources = len(sources)
            if n_sources >= 4:
                comp_multi = 1.0
            elif n_sources == 3:
                comp_multi = 0.8
            elif n_sources == 2:
                comp_multi = 0.6
            else:
                comp_multi = 0.3

            # --- Component 4: Concept coverage (via semantic mappings) ---
            # Use structural mappings first, fall back to column-name matching
            # for unmapped concepts only
            covered_concepts: set = set(mapped_concepts)

            # Fallback: column-name matching for concepts with no mapping
            unmapped_concepts = [c for c in concepts if c.concept not in covered_concepts]
            if unmapped_concepts:
                col_names_lower = [col.name.lower() for col in t.columns]
                t_text = f"{t.name} {t.description or ''}".lower()
                for c in unmapped_concepts:
                    c_lower = c.concept.lower()
                    if c_lower in t_text or any(c_lower in cn for cn in col_names_lower):
                        covered_concepts.add(c.concept)
                    elif any(
                        any(syn.lower() in cn for cn in col_names_lower)
                        for syn in c.synonyms if len(syn) > 3
                    ):
                        covered_concepts.add(c.concept)

            t.concept_coverage = sorted(covered_concepts)
            comp_coverage = len(covered_concepts) / len(concepts) if concepts else 0.0

            # --- Component 5: Join connectivity ---
            join_count = connected_table_ids.get(t.canonical_id, 0)
            if join_count >= 3:
                comp_join = 1.0
            elif join_count == 2:
                comp_join = 0.7
            elif join_count == 1:
                comp_join = 0.4
            elif n_tables <= 1:
                comp_join = 0.5  # single table, N/A
            else:
                comp_join = 0.1

            # --- Composite score ---
            composite = (
                rc.weight_base_score * comp_base
                + rc.weight_semantic_mapping * comp_semantic
                + rc.weight_multi_source * comp_multi
                + rc.weight_concept_coverage * comp_coverage
                + rc.weight_join_connectivity * comp_join
            )

            t.rerank_score = round(composite, 4)
            t.rerank_breakdown = {
                "normalized_base": round(comp_base, 4),
                "semantic_mapping": round(comp_semantic, 4),
                "multi_source": round(comp_multi, 4),
                "concept_coverage": round(comp_coverage, 4),
                "join_connectivity": round(comp_join, 4),
            }
            t.relevance_score = composite

        tables.sort(key=lambda t: t.relevance_score, reverse=True)

    @staticmethod
    def _merge_results(
        traversal_result: Any,
        embedding_result: EmbeddingDiscoveryResult,
    ) -> Any:
        """
        Merge embedding discovery results into traversal results.

        Deduplicates by ID. Entities found by both paths get marked HYBRID
        with a 10% confidence boost.
        """
        # Merge glossary matches
        existing_term_ids = {m.term_id for m in traversal_result.glossary_matches}
        for emb_match in embedding_result.glossary_matches:
            if emb_match.term_id in existing_term_ids:
                # Mark existing as hybrid
                for existing in traversal_result.glossary_matches:
                    if existing.term_id == emb_match.term_id:
                        existing.discovery_source = DiscoverySource.HYBRID
                        existing.match_confidence = min(1.0, existing.match_confidence * 1.1)
                        break
            else:
                traversal_result.glossary_matches.append(emb_match)

        # Merge table recommendations
        existing_table_ids = {t.canonical_id for t in traversal_result.recommended_tables}
        for emb_table in embedding_result.table_matches:
            if emb_table.canonical_id in existing_table_ids:
                # Track that multiple sources found this table
                for existing in traversal_result.recommended_tables:
                    if existing.canonical_id == emb_table.canonical_id:
                        existing.discovery_source = DiscoverySource.HYBRID
                        existing.relevance_score = min(1.0, existing.relevance_score * 1.1)
                        # Record all contributing sources for reranking
                        if not existing.discovery_sources:
                            existing.discovery_sources = [DiscoverySource.KEYWORD]
                        if emb_table.discovery_source not in existing.discovery_sources:
                            existing.discovery_sources.append(emb_table.discovery_source)
                        break
            else:
                emb_table.discovery_sources = [emb_table.discovery_source]
                traversal_result.recommended_tables.append(emb_table)

        # Re-sort tables by relevance
        traversal_result.recommended_tables.sort(
            key=lambda t: t.relevance_score, reverse=True
        )

        # Store embedding metadata on traversal result
        traversal_result.embedding_discovery = embedding_result.to_dict()

        return traversal_result

    # Role-based filter suggestions by role
    ROLE_DEFAULT_FILTERS = {
        "sales": [
            ("order", "is_closed_won = true"),
            ("deal", "stage != 'Lost'"),
            ("opportunity", "is_closed_won = true"),
        ],
        "finance": [
            ("order", "is_refunded = false"),
            ("invoice", "status = 'paid'"),
            ("payment", "is_refunded = false"),
            ("transaction", "is_refunded = false"),
        ],
        "executive": [
            ("customer", "segment = 'Enterprise'"),
            ("account", "segment = 'Enterprise'"),
        ],
        "marketing": [
            ("campaign", "status = 'active'"),
            ("lead", "is_qualified = true"),
        ],
    }

    def _score_metrics_by_role(
        self,
        metrics: list,
        role: RoleType,
    ) -> None:
        """Score and sort metrics by role relevance."""
        if not metrics or not self._role_scorer:
            return

        for metric in metrics:
            name_score = self._role_scorer._score_name_patterns(metric.name, role)
            if name_score > 0:
                metric.relevance_score = min(1.0, 0.7 + 0.3 * name_score)

        metrics.sort(key=lambda m: m.relevance_score, reverse=True)

    @staticmethod
    def _boost_join_paths_by_role(
        join_paths: list,
        score_map: dict,
    ) -> None:
        """Boost join paths connecting role-relevant tables."""
        if not join_paths or not score_map:
            return

        for jp in join_paths:
            relevant_count = sum(
                1 for tid in jp.tables
                if tid in score_map and score_map[tid] > 0
            )
            if relevant_count == len(jp.tables) and relevant_count > 0:
                jp.path_confidence = min(1.0, jp.path_confidence * 1.15)

        join_paths.sort(key=lambda j: j.path_confidence, reverse=True)

    def _populate_role_filters(
        self,
        tables: list,
        role: RoleType,
    ) -> None:
        """Populate recommended_filters on tables based on role."""
        role_filters = self.ROLE_DEFAULT_FILTERS.get(role.value, [])
        if not role_filters:
            return

        for table in tables:
            table_name_lower = table.name.lower()
            for pattern, filter_expr in role_filters:
                if pattern in table_name_lower:
                    if filter_expr not in table.recommended_filters:
                        table.recommended_filters.append(filter_expr)

    async def generate_from_request(
        self,
        request: ContextGenerateRequest,
    ) -> ContextGenerateResponse:
        """
        Generate context from an API request.

        Args:
            request: The context generation request

        Returns:
            ContextGenerateResponse with results
        """
        start_time = time.time()
        errors: List[str] = []

        try:
            # Update config from request
            self._config.packaging_config.max_tables = request.max_tables
            self._config.packaging_config.max_examples = request.max_examples
            self._config.packaging_config.include_sample_values = request.include_sample_values

            # Generate context
            context = await self.generate(
                question=request.question,
                user_context=request.user_context,
                max_tables=request.max_tables,
                max_examples=request.max_examples,
                include_sample_values=request.include_sample_values,
                output_format=request.output_format,
                extraction_strategy=getattr(request, 'extraction_strategy', None),
            )

            # Format output
            formatted_output = None
            if request.output_format in self._formatters:
                formatter = self._formatters[request.output_format]
                formatted_output = formatter.format(context)

            processing_time = (time.time() - start_time) * 1000

            return ContextGenerateResponse(
                success=True,
                context=context.to_dict(),
                formatted_output=formatted_output,
                errors=errors,
                processing_time_ms=processing_time,
            )

        except Exception as e:
            processing_time = (time.time() - start_time) * 1000
            errors.append(str(e))

            return ContextGenerateResponse(
                success=False,
                context=None,
                formatted_output=None,
                errors=errors,
                processing_time_ms=processing_time,
            )

    async def lookup_term(
        self,
        term: str,
        include_related: bool = True,
        include_mappings: bool = True,
    ) -> Dict[str, Any]:
        """
        Look up a business term in the glossary.

        Args:
            term: Term to look up
            include_related: Include related terms
            include_mappings: Include data mappings

        Returns:
            Term lookup results
        """
        # Query glossary
        query = """
        MATCH (g:Entity)
        WHERE g.type IN ['glossary_term', 'glossary_category', 'glossary']
          AND (toLower(g.name) = toLower($term)
               OR toLower(g.display_name) = toLower($term))
        OPTIONAL MATCH (g)-[r_rel]->(r:Entity)
        WHERE r.type IN ['glossary_term', 'glossary_category', 'glossary']
          AND type(r_rel) CONTAINS 'RELATED_TO'
        OPTIONAL MATCH (g)-[r_map]->(c:Entity)
        WHERE c.type = 'column'
          AND type(r_map) CONTAINS 'MAPS_TO'
        RETURN g.id as id,
               g.name as name,
               g.definition as definition,
               g.sql_expression as sql_expression,
               g.category as category,
               [] as synonyms,
               collect(DISTINCT {id: r.id, name: r.name}) as related,
               collect(DISTINCT {id: c.id, name: c.name, table: c.table_name}) as columns
        """
        results = self._storage.query(query, {"term": term})

        if not results:
            return {
                "term": term,
                "found": False,
                "matches": [],
                "related_terms": [],
                "column_mappings": [],
            }

        matches = []
        related_terms = []
        column_mappings = []

        for r in results:
            matches.append({
                "id": r.get("id"),
                "name": r.get("name"),
                "definition": r.get("definition"),
                "sql_expression": r.get("sql_expression"),
                "category": r.get("category"),
                "synonyms": r.get("synonyms", []),
            })

            if include_related:
                for rel in r.get("related", []):
                    if rel.get("name"):
                        related_terms.append(rel)

            if include_mappings:
                for col in r.get("columns", []):
                    if col.get("name"):
                        column_mappings.append(col)

        return {
            "term": term,
            "found": True,
            "matches": matches,
            "related_terms": related_terms,
            "column_mappings": column_mappings,
        }

    async def validate_sql(
        self,
        sql: str,
        expected_tables: Optional[List[str]] = None,
        question: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Validate generated SQL against the knowledge graph.

        Args:
            sql: SQL query to validate
            expected_tables: Expected tables (from context)
            question: Original question for semantic validation

        Returns:
            Validation results
        """
        import re

        issues: List[str] = []
        suggestions: List[str] = []

        # Extract tables from SQL
        # Simple regex - in production, use a proper SQL parser
        table_pattern = r'\b(?:FROM|JOIN)\s+([a-zA-Z_][a-zA-Z0-9_]*(?:\.[a-zA-Z_][a-zA-Z0-9_]*)*)'
        found_tables = re.findall(table_pattern, sql, re.IGNORECASE)
        found_tables = [t.split(".")[-1] for t in found_tables]

        # Check if tables exist in graph
        if found_tables:
            query = """
            MATCH (t:Entity)
            WHERE t.type IN ['table', 'view', 'dataset']
              AND t.name IN $tables
            RETURN t.name as name
            """
            existing = self._storage.query(query, {"tables": found_tables})
            existing_names = {r["name"] for r in existing}

            missing = [t for t in found_tables if t not in existing_names]
            if missing:
                issues.append(f"Tables not found: {', '.join(missing)}")

        # Check expected tables
        tables_missing = []
        if expected_tables:
            tables_missing = [t for t in expected_tables if t not in found_tables]
            if tables_missing:
                suggestions.append(
                    f"Expected tables not used: {', '.join(tables_missing)}"
                )

        # Basic syntax check (very simple)
        syntax_valid = True
        sql_upper = sql.upper()
        if "SELECT" not in sql_upper:
            issues.append("Missing SELECT clause")
            syntax_valid = False
        if "FROM" not in sql_upper and "DUAL" not in sql_upper:
            issues.append("Missing FROM clause")
            syntax_valid = False

        # Calculate semantic confidence
        semantic_confidence = 0.5
        if expected_tables:
            used_expected = len([t for t in expected_tables if t in found_tables])
            semantic_confidence = used_expected / len(expected_tables) if expected_tables else 0

        return {
            "valid": len(issues) == 0,
            "syntax_valid": syntax_valid,
            "tables_found": found_tables,
            "tables_missing": tables_missing,
            "semantic_confidence": semantic_confidence,
            "issues": issues,
            "suggestions": suggestions,
        }

    def get_example_queries(
        self,
        category: Optional[str] = None,
        limit: int = 20,
    ) -> Dict[str, Any]:
        """
        Get example queries from the knowledge graph.

        Args:
            category: Optional category filter
            limit: Maximum examples to return

        Returns:
            Example queries with categories
        """
        if category:
            query = """
            MATCH (e:ExampleQuery)
            WHERE e.category = $category
            RETURN e.natural_language as nl,
                   e.sql as sql,
                   e.category as category,
                   e.tables_used as tables,
                   e.verified as verified
            ORDER BY e.verified DESC
            LIMIT $limit
            """
            params = {"category": category, "limit": limit}
        else:
            query = """
            MATCH (e:ExampleQuery)
            RETURN e.natural_language as nl,
                   e.sql as sql,
                   e.category as category,
                   e.tables_used as tables,
                   e.verified as verified
            ORDER BY e.verified DESC, e.category
            LIMIT $limit
            """
            params = {"limit": limit}

        results = self._storage.query(query, params)

        # Group by category
        categories: Dict[str, int] = {}
        examples = []

        for r in results:
            cat = r.get("category", "uncategorized")
            categories[cat] = categories.get(cat, 0) + 1

            examples.append({
                "natural_language": r.get("nl"),
                "sql": r.get("sql"),
                "category": cat,
                "tables_used": r.get("tables", []),
                "verified": r.get("verified", False),
            })

        return {
            "examples": examples,
            "total": len(examples),
            "categories": categories,
        }

    def clear_cache(self) -> None:
        """Clear the context cache."""
        self._cache.clear()

    def _make_cache_key(
        self,
        question: str,
        user_context: Optional[Dict[str, Any]],
        extraction_strategy: Optional[str] = None,
    ) -> str:
        """Create a cache key from question, context, and strategy."""
        import hashlib

        key_parts = [question.lower().strip()]
        if extraction_strategy:
            key_parts.append(f"strategy:{extraction_strategy}")
        if user_context:
            # Include relevant context fields
            for field in ["role", "department", "user_id"]:
                if field in user_context:
                    key_parts.append(f"{field}:{user_context[field]}")

        key_str = "|".join(key_parts)
        return hashlib.md5(key_str.encode()).hexdigest()


class ContextGeneratorFactory:
    """
    Factory for creating configured ContextGenerator instances.

    Provides convenience methods for common configurations.
    """

    @staticmethod
    def create_default(
        storage: GraphStorageAdapter,
        pathfinder: Optional[PathDiscoveryEngine] = None,
    ) -> ContextGenerator:
        """
        Create a generator with default configuration.

        Args:
            storage: Graph storage adapter
            pathfinder: Optional path discovery engine

        Returns:
            Configured ContextGenerator
        """
        return ContextGenerator(storage=storage, pathfinder=pathfinder)

    @staticmethod
    def create_for_google_ca(
        storage: GraphStorageAdapter,
        pathfinder: Optional[PathDiscoveryEngine] = None,
    ) -> ContextGenerator:
        """
        Create a generator configured for Google Conversational Analytics.

        Args:
            storage: Graph storage adapter
            pathfinder: Optional path discovery engine

        Returns:
            Configured ContextGenerator with Google CA formatter
        """
        # Import Google CA formatter
        from .formatters.google_ca import GoogleCAFormatter

        config = ContextGeneratorConfig(
            default_output_format="google_ca",
            packaging_config=PackagingConfig(
                max_tables=15,
                max_examples=10,
                include_sample_values=True,
                detailed_prompt=True,
            ),
        )

        generator = ContextGenerator(
            storage=storage,
            pathfinder=pathfinder,
            config=config,
        )

        # Register Google CA formatter
        generator.register_formatter("google_ca", GoogleCAFormatter())

        return generator

    @staticmethod
    def create_for_openai(
        storage: GraphStorageAdapter,
        pathfinder: Optional[PathDiscoveryEngine] = None,
    ) -> ContextGenerator:
        """
        Create a generator configured for OpenAI function calling.

        Args:
            storage: Graph storage adapter
            pathfinder: Optional path discovery engine

        Returns:
            Configured ContextGenerator with OpenAI formatter
        """
        from .formatters.openai import OpenAIFormatter

        config = ContextGeneratorConfig(
            default_output_format="openai",
            packaging_config=PackagingConfig(
                max_tables=10,
                max_examples=5,
                include_sample_values=True,
            ),
        )

        generator = ContextGenerator(
            storage=storage,
            pathfinder=pathfinder,
            config=config,
        )

        generator.register_formatter("openai", OpenAIFormatter())

        return generator

    @staticmethod
    def create_for_anthropic(
        storage: GraphStorageAdapter,
        pathfinder: Optional[PathDiscoveryEngine] = None,
    ) -> ContextGenerator:
        """
        Create a generator configured for Anthropic Claude.

        Args:
            storage: Graph storage adapter
            pathfinder: Optional path discovery engine

        Returns:
            Configured ContextGenerator with Anthropic formatter
        """
        from .formatters.anthropic import AnthropicFormatter

        config = ContextGeneratorConfig(
            default_output_format="anthropic",
            packaging_config=PackagingConfig(
                max_tables=10,
                max_examples=5,
                include_sample_values=True,
                detailed_prompt=True,
            ),
        )

        generator = ContextGenerator(
            storage=storage,
            pathfinder=pathfinder,
            config=config,
        )

        generator.register_formatter("anthropic", AnthropicFormatter())

        return generator
