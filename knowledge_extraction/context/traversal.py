"""
Graph traversal strategies for NL2SQL context generation.

This module implements the core graph traversal logic for the 7-step
context generation process:
    Step 2: Match concepts to glossary terms (Business Layer)
    Step 3: Find semantic definitions (Semantic Layer)
    Step 4: Resolve to logical models (Logical Layer)
    Step 5: Map to physical columns (Physical Layer)
    Step 6: Discover join paths between tables

The traversal follows the four-layer architecture:
    Business → Semantic → Logical → Physical
"""

import json
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set, Tuple

from ..layers import Layer, LayerClassifier
from ..pathfinder import PathDiscoveryEngine, Path
from ..core.storage_adapter import GraphStorageAdapter

# Import new hybrid entry point search
try:
    from ..traversal import (
        HybridEntryPointSearch,
        HybridSearchRequest,
        EntryPointConfig,
        SearchMode,
    )
    HAS_HYBRID_SEARCH = True
except ImportError:
    HAS_HYBRID_SEARCH = False

from .models import (
    BusinessConcept,
    ColumnInfo,
    ColumnRole,
    ConceptType,
    DiscoverySource,
    GlossaryTermMatch,
    JoinCondition,
    JoinPath,
    MatchType,
    MeasureInfo,
    MetricDefinition,
    SavedQueryInfo,
    SemanticMapping,
    TableRecommendation,
)


@dataclass
class ReverseTraversalResult:
    """Result of reverse (bottom-up) graph traversal from discovered tables."""

    # Semantic models discovered via SAME_AS → BASED_ON reverse
    semantic_models: List[Dict[str, Any]] = field(default_factory=list)

    # Metric IDs discovered via SM → USES_MEASURE → measure chain
    # These get fed into _resolve_metric_chains() for full resolution
    metric_ids: List[str] = field(default_factory=list)

    # Glossary terms discovered via DEFINES reverse
    glossary_matches: List[GlossaryTermMatch] = field(default_factory=list)

    # All SM children (measures, dimensions, entities) for context enrichment
    sm_children: List[Dict[str, Any]] = field(default_factory=list)


@dataclass
class TraversalConfig:
    """Configuration for graph traversal."""

    # Fuzzy matching threshold (0.0 - 1.0)
    fuzzy_match_threshold: float = 0.6

    # Maximum results per layer traversal
    max_results_per_layer: int = 20

    # Maximum join path depth
    max_join_depth: int = 5

    # Include sample values in column info
    include_sample_values: bool = True

    # Maximum sample values to include
    max_sample_values: int = 5

    # Minimum confidence for relationships
    min_relationship_confidence: float = 0.5

    # Column-name search (Strategy C)
    enable_column_name_search: bool = True
    max_column_search_tables: int = 5

    # Reverse traversal (Strategy B)
    enable_reverse_traversal: bool = True
    max_reverse_children_per_sm: int = 15


@dataclass
class TraversalResult:
    """Result of a complete graph traversal."""

    # Glossary term matches (Business Layer)
    glossary_matches: List[GlossaryTermMatch] = field(default_factory=list)

    # Semantic mappings (concepts → semantic definitions)
    semantic_mappings: List[SemanticMapping] = field(default_factory=list)

    # Recommended tables (Physical Layer)
    recommended_tables: List[TableRecommendation] = field(default_factory=list)

    # Join paths between tables
    join_paths: List[JoinPath] = field(default_factory=list)

    # Metric definitions (Semantic Layer - Step 3.5)
    metric_definitions: List[MetricDefinition] = field(default_factory=list)

    # Saved queries (Semantic Layer - Step 3.5)
    saved_queries: List[SavedQueryInfo] = field(default_factory=list)

    # Traversal metadata
    layers_traversed: List[str] = field(default_factory=list)
    total_nodes_visited: int = 0
    traversal_time_ms: float = 0.0

    # Embedding discovery metadata (populated by ContextGenerator)
    embedding_discovery: Optional[Dict[str, Any]] = None

    # Enrichment data from reverse traversal (Strategy B)
    reverse_enrichment: Dict[str, Any] = field(default_factory=dict)


class GraphTraverser:
    """
    Traverses the knowledge graph to build context for NL2SQL.

    Implements the core traversal logic following the four-layer
    architecture: Business → Semantic → Logical → Physical.
    """

    def __init__(
        self,
        storage: GraphStorageAdapter,
        pathfinder: Optional[PathDiscoveryEngine] = None,
        layer_classifier: Optional[LayerClassifier] = None,
        config: Optional[TraversalConfig] = None,
        hybrid_search: Optional[Any] = None,
    ):
        """
        Initialize the graph traverser.

        Args:
            storage: Graph storage adapter for queries
            pathfinder: Path discovery engine for join paths
            layer_classifier: Classifier for entity layers
            config: Traversal configuration
            hybrid_search: Optional HybridEntryPointSearch for enhanced search
        """
        self._storage = storage
        self._pathfinder = pathfinder
        self._layer_classifier = layer_classifier or LayerClassifier()
        self._config = config or TraversalConfig()

        # Initialize hybrid search if available and not provided
        self._hybrid_search = hybrid_search
        if self._hybrid_search is None and HAS_HYBRID_SEARCH:
            entry_config = EntryPointConfig(
                max_results_per_source=self._config.max_results_per_layer,
                max_merged_results=self._config.max_results_per_layer,
            )
            self._hybrid_search = HybridEntryPointSearch(storage, entry_config)

    async def traverse(
        self,
        concepts: List[BusinessConcept],
        user_context: Optional[Dict[str, Any]] = None,
    ) -> TraversalResult:
        """
        Perform complete graph traversal for extracted concepts.

        Implements steps 2-6 of the 7-step process:
            2. Match concepts to glossary terms
            3. Find semantic definitions
            4. Resolve to logical models
            5. Map to physical columns
            6. Discover join paths

        Args:
            concepts: Extracted business concepts from the question
            user_context: Optional user context for personalization

        Returns:
            TraversalResult with all discovered context
        """
        import time
        start_time = time.time()

        result = TraversalResult()
        nodes_visited = 0

        # Step 2: Match concepts to glossary terms (Business Layer)
        glossary_matches = await self._match_glossary_terms(concepts)
        result.glossary_matches = glossary_matches
        result.layers_traversed.append("business")
        nodes_visited += len(glossary_matches)

        # Step 3: Find semantic definitions (Semantic Layer)
        semantic_entities = await self._find_semantic_definitions(
            concepts, glossary_matches
        )
        result.layers_traversed.append("semantic")
        nodes_visited += len(semantic_entities)

        # Step 3.5: Resolve metric chains, score relevance, filter
        metric_definitions = await self._resolve_metric_chains(semantic_entities)
        # Reconstruct question text from concept original_texts for metric scoring
        question_text = " ".join(c.original_text for c in concepts if c.original_text)
        for md in metric_definitions:
            md.relevance_score = self._score_metric_relevance(md, concepts, question_text)
        metric_definitions = [md for md in metric_definitions if md.relevance_score >= 0.3]
        result.metric_definitions = metric_definitions
        saved_queries = await self._resolve_saved_queries(semantic_entities)
        result.saved_queries = saved_queries
        nodes_visited += len(metric_definitions) + len(saved_queries)

        # Step 4: Resolve to logical models (Logical Layer)
        logical_entities = await self._resolve_logical_models(semantic_entities)
        result.layers_traversed.append("logical")
        nodes_visited += len(logical_entities)

        # Step 5: Map to physical columns (Physical Layer)
        tables, mappings = await self._map_physical_columns(
            concepts, glossary_matches, logical_entities
        )
        result.recommended_tables = tables
        result.semantic_mappings = mappings
        result.layers_traversed.append("physical")
        nodes_visited += len(tables)

        # Step 5.5: Classify columns by role
        await self._classify_columns(tables)

        # Step 5.6: Reverse traversal (Strategy B)
        if self._config.enable_reverse_traversal and tables:
            existing_glossary_ids = {m.term_id for m in result.glossary_matches}
            existing_metric_ids = {m.id for m in result.metric_definitions}

            reverse_result = await self._reverse_traverse(
                tables=tables,
                concepts=concepts,
                existing_glossary_ids=existing_glossary_ids,
                existing_metric_ids=existing_metric_ids,
            )

            # Merge reverse-discovered glossary terms
            result.glossary_matches.extend(reverse_result.glossary_matches)
            nodes_visited += len(reverse_result.glossary_matches)

            # Resolve reverse-discovered metric chains
            if reverse_result.metric_ids:
                new_metric_entities = [
                    {"id": mid, "type": "dbt_metric"}
                    for mid in reverse_result.metric_ids
                ]
                new_metrics = await self._resolve_metric_chains(new_metric_entities)
                result.metric_definitions.extend(new_metrics)
                nodes_visited += len(new_metrics)

            # Store SM children as enrichment metadata
            if reverse_result.sm_children:
                result.reverse_enrichment["sm_children"] = [
                    c for c in reverse_result.sm_children if c.get("id")
                ]

        # Step 5.7: Filter columns to relevant ones only
        referenced_col_ids: set = set()
        for m in result.semantic_mappings:
            referenced_col_ids.update(m.column_references)
        for t in tables:
            t.columns = self._filter_relevant_columns(t, concepts, referenced_col_ids)

        # Step 6: Discover join paths between tables
        if len(tables) > 1:
            join_paths = await self._discover_join_paths(tables)
            result.join_paths = join_paths

        result.total_nodes_visited = nodes_visited
        result.traversal_time_ms = (time.time() - start_time) * 1000

        return result

    async def traverse_with_hybrid_search(
        self,
        query: str,
        user_context: Optional[Dict[str, Any]] = None,
        mode: str = "deep",
    ) -> TraversalResult:
        """
        Perform graph traversal using hybrid entry point search.

        This method uses the new HybridEntryPointSearch for improved
        entry point discovery through parallel glossary, table, and
        history search.

        Args:
            query: Natural language query
            user_context: Optional user context for personalization
            mode: Search mode ("fast" for SQL Assistant, "deep" for NL2SQL)

        Returns:
            TraversalResult with all discovered context
        """
        import time
        start_time = time.time()

        result = TraversalResult()

        if not HAS_HYBRID_SEARCH or self._hybrid_search is None:
            # Fall back to standard traversal by extracting concepts
            concepts = self._extract_concepts_from_query(query)
            return await self.traverse(concepts, user_context)

        # Use hybrid search for entry point discovery
        search_mode = SearchMode.DEEP if mode == "deep" else SearchMode.FAST
        search_request = HybridSearchRequest(
            query=query,
            mode=search_mode,
            user_id=user_context.get("user_id") if user_context else None,
            user_role=user_context.get("role") if user_context else None,
            max_results=self._config.max_results_per_layer,
        )

        search_response = await self._hybrid_search.search(search_request)

        # Convert search results to glossary matches
        for search_result in search_response.results:
            if search_result.entity_type in ["glossary_term", "GlossaryTerm"]:
                result.glossary_matches.append(GlossaryTermMatch(
                    term_id=search_result.entity_id,
                    term_name=search_result.name,
                    definition=search_result.properties.get("definition", ""),
                    match_type=MatchType.EXACT if search_result.confidence > 0.9 else MatchType.FUZZY,
                    match_confidence=search_result.confidence,
                    sql_expression=search_result.properties.get("sql_expression"),
                ))

        result.layers_traversed.append("business")

        # Extract concepts from search results for further traversal
        concepts = []
        for search_result in search_response.results:
            concepts.append(BusinessConcept(
                concept=search_result.name,
                concept_type=ConceptType.ENTITY,
                confidence=search_result.confidence,
            ))

        # Continue with semantic, logical, and physical layer traversal
        semantic_entities = await self._find_semantic_definitions(
            concepts, result.glossary_matches
        )
        result.layers_traversed.append("semantic")

        logical_entities = await self._resolve_logical_models(semantic_entities)
        result.layers_traversed.append("logical")

        tables, mappings = await self._map_physical_columns(
            concepts, result.glossary_matches, logical_entities
        )
        result.recommended_tables = tables
        result.semantic_mappings = mappings
        result.layers_traversed.append("physical")

        # Step 5.5: Classify columns (was previously missing from hybrid path)
        await self._classify_columns(tables)

        # Step 5.6: Reverse traversal (Strategy B)
        if self._config.enable_reverse_traversal and tables:
            existing_glossary_ids = {m.term_id for m in result.glossary_matches}
            existing_metric_ids = set()  # hybrid path doesn't resolve metrics earlier

            reverse_result = await self._reverse_traverse(
                tables=tables,
                concepts=concepts,
                existing_glossary_ids=existing_glossary_ids,
                existing_metric_ids=existing_metric_ids,
            )

            result.glossary_matches.extend(reverse_result.glossary_matches)

            if reverse_result.metric_ids:
                new_metric_entities = [
                    {"id": mid, "type": "dbt_metric"}
                    for mid in reverse_result.metric_ids
                ]
                new_metrics = await self._resolve_metric_chains(new_metric_entities)
                result.metric_definitions.extend(new_metrics)

            if reverse_result.sm_children:
                result.reverse_enrichment["sm_children"] = [
                    c for c in reverse_result.sm_children if c.get("id")
                ]

        if len(tables) > 1:
            result.join_paths = await self._discover_join_paths(tables)

        result.total_nodes_visited = (
            len(result.glossary_matches) +
            len(semantic_entities) +
            len(logical_entities) +
            len(tables)
        )
        result.traversal_time_ms = (time.time() - start_time) * 1000

        return result

    def _extract_concepts_from_query(self, query: str) -> List[BusinessConcept]:
        """Extract business concepts from a natural language query."""
        # Simple extraction - split on whitespace and filter stopwords
        stopwords = {"show", "me", "the", "a", "an", "for", "by", "in", "of", "to", "and", "or", "with"}
        words = query.lower().split()
        concepts = []

        for word in words:
            word = word.strip(",.?!")
            if word and word not in stopwords and len(word) > 2:
                concepts.append(BusinessConcept(
                    concept=word,
                    concept_type=ConceptType.ENTITY,
                    confidence=0.6,
                ))

        return concepts

    @staticmethod
    def _build_definition(match: Dict[str, Any]) -> str:
        """Build definition string, combining definition and overview."""
        definition = match.get("definition", "") or ""
        overview = match.get("overview", "") or ""
        if overview and overview not in definition:
            if definition:
                return f"{definition} ({overview})"
            return overview
        return definition

    async def _match_glossary_terms(
        self,
        concepts: List[BusinessConcept],
    ) -> List[GlossaryTermMatch]:
        """
        Match extracted concepts to glossary terms in the Business Layer.

        Uses exact, synonym, and fuzzy matching strategies.

        Args:
            concepts: Extracted business concepts

        Returns:
            List of glossary term matches
        """
        matches: List[GlossaryTermMatch] = []

        for concept in concepts:
            # Build all searchable forms (normalized concept + synonyms)
            search_forms = [concept.concept]
            for syn in concept.synonyms:
                if syn.lower() != concept.concept.lower():
                    search_forms.append(syn)

            all_exact = []
            all_synonym = []

            for form in search_forms:
                # Try exact match first
                exact_matches = await self._query_glossary_exact(form)
                all_exact.extend(exact_matches)

                # Try synonym match if no exact match for this form
                if not exact_matches:
                    synonym_matches = await self._query_glossary_synonyms(form)
                    all_synonym.extend(synonym_matches)

            # Deduplicate by term id
            seen_ids: Set[str] = set()

            for match in all_exact:
                tid = match.get("id", "")
                if tid in seen_ids:
                    continue
                seen_ids.add(tid)
                matches.append(GlossaryTermMatch(
                    term_id=tid,
                    term_name=match.get("name", ""),
                    definition=self._build_definition(match),
                    match_type=MatchType.EXACT,
                    match_confidence=1.0,
                    sql_expression=match.get("sql_expression"),
                    related_terms=match.get("related_terms", []),
                ))

            for match in all_synonym:
                tid = match.get("id", "")
                if tid in seen_ids:
                    continue
                seen_ids.add(tid)
                matches.append(GlossaryTermMatch(
                    term_id=tid,
                    term_name=match.get("name", ""),
                    definition=self._build_definition(match),
                    match_type=MatchType.SYNONYM,
                    match_confidence=0.9,
                    sql_expression=match.get("sql_expression"),
                    related_terms=match.get("related_terms", []),
                ))

            # Try fuzzy match if still no matches from any form
            if not all_exact and not all_synonym:
                fuzzy_matches = await self._query_glossary_fuzzy(
                    concept.concept,
                    threshold=self._config.fuzzy_match_threshold,
                )

                for match in fuzzy_matches:
                    tid = match.get("id", "")
                    if tid in seen_ids:
                        continue
                    seen_ids.add(tid)
                    matches.append(GlossaryTermMatch(
                        term_id=tid,
                        term_name=match.get("name", ""),
                        definition=self._build_definition(match),
                        match_type=MatchType.FUZZY,
                        match_confidence=match.get("similarity", 0.6),
                        sql_expression=match.get("sql_expression"),
                        related_terms=match.get("related_terms", []),
                    ))

        return matches

    async def _query_glossary_exact(self, term: str) -> List[Dict[str, Any]]:
        """Query for exact glossary term match.

        Matches on name, display_name, and the last path segment of the name
        (for Dataplex terms where name is a full resource path).
        Also follows SYNONYM_OF edges to resolve synonym entries to their
        parent primary terms.
        """
        # Extract slug from term for matching against path-style names
        term_slug = term.replace(" ", "_").lower()

        query = """
        MATCH (g:Entity)
        WHERE g.type IN ['glossary_term', 'glossary_category', 'glossary']
          AND (toLower(g.name) = toLower($term)
               OR toLower(g.display_name) = toLower($term)
               OR g.name ENDS WITH ('/' + $term_slug))
        // Follow SYNONYM_OF to primary term if this is a synonym entry
        OPTIONAL MATCH (g)-[r_syn]->(primary:Entity)
        WHERE type(r_syn) CONTAINS 'SYNONYM_OF'
          AND primary.type IN ['glossary_term', 'glossary_category']
        // Use primary term if available, else use the matched term itself
        WITH COALESCE(primary, g) AS resolved, g
        OPTIONAL MATCH (resolved)-[r_rel]->(r:Entity)
        WHERE r.type IN ['glossary_term', 'glossary_category', 'glossary']
          AND type(r_rel) CONTAINS 'RELATED_TO'
        RETURN resolved.id as id,
               COALESCE(resolved.display_name, g.display_name, resolved.name) as name,
               COALESCE(resolved.definition, resolved.description, g.definition, g.description, '') as definition,
               resolved.overview as overview,
               resolved.sql_expression as sql_expression,
               [] as synonyms,
               collect(DISTINCT r.name) as related_terms
        LIMIT $limit
        """
        return self._storage.query(query, {
            "term": term,
            "term_slug": term_slug,
            "limit": self._config.max_results_per_layer,
        })

    async def _query_glossary_synonyms(self, term: str) -> List[Dict[str, Any]]:
        """Query for glossary terms matching by name/description/display_name.

        Also follows SYNONYM_OF edges to resolve synonym entries to their
        parent primary terms, so the returned term has proper DEFINES edges.
        """
        query = """
        MATCH (g:Entity)
        WHERE g.type IN ['glossary_term', 'glossary_category', 'glossary']
          AND (toLower(g.name) CONTAINS toLower($term)
               OR toLower(g.description) CONTAINS toLower($term)
               OR toLower(g.display_name) CONTAINS toLower($term))
          AND toLower(g.name) <> toLower($term)
          AND toLower(g.display_name) <> toLower($term)
        // Follow SYNONYM_OF to primary term if this is a synonym entry
        OPTIONAL MATCH (g)-[r_syn]->(primary:Entity)
        WHERE type(r_syn) CONTAINS 'SYNONYM_OF'
          AND primary.type IN ['glossary_term', 'glossary_category']
        WITH COALESCE(primary, g) AS resolved, g
        OPTIONAL MATCH (resolved)-[r_rel]->(r:Entity)
        WHERE r.type IN ['glossary_term', 'glossary_category', 'glossary']
          AND type(r_rel) CONTAINS 'RELATED_TO'
        RETURN DISTINCT resolved.id as id,
               COALESCE(resolved.display_name, g.display_name, resolved.name) as name,
               COALESCE(resolved.definition, resolved.description, g.definition, g.description, '') as definition,
               resolved.overview as overview,
               resolved.sql_expression as sql_expression,
               collect(DISTINCT r.name) as related_terms
        LIMIT $limit
        """
        return self._storage.query(query, {
            "term": term,
            "limit": self._config.max_results_per_layer,
        })

    async def _query_glossary_fuzzy(
        self,
        term: str,
        threshold: float,
    ) -> List[Dict[str, Any]]:
        """Query for glossary terms with fuzzy matching."""
        # Use Levenshtein distance for fuzzy matching
        query = """
        MATCH (g:Entity)
        WHERE g.type IN ['glossary_term', 'glossary_category', 'glossary']
        WITH g,
             toFloat(size(g.name)) as len1,
             toFloat(size($term)) as len2,
             apoc.text.levenshteinSimilarity(toLower(g.name), toLower($term)) as similarity
        WHERE similarity >= $threshold
        RETURN g.id as id,
               COALESCE(g.display_name, g.name) as name,
               COALESCE(g.definition, g.description, '') as definition,
               g.overview as overview,
               g.sql_expression as sql_expression,
               similarity
        ORDER BY similarity DESC
        LIMIT $limit
        """
        try:
            return self._storage.query(query, {
                "term": term,
                "threshold": threshold,
                "limit": self._config.max_results_per_layer,
            })
        except Exception:
            # Fallback if APOC not available - use simple CONTAINS
            fallback_query = """
            MATCH (g:Entity)
            WHERE g.type IN ['glossary_term', 'glossary_category', 'glossary']
              AND (toLower(g.name) CONTAINS toLower($term)
                   OR toLower($term) CONTAINS toLower(g.name))
            RETURN g.id as id,
                   COALESCE(g.display_name, g.name) as name,
                   COALESCE(g.definition, g.description, '') as definition,
                   g.overview as overview,
                   g.sql_expression as sql_expression,
                   0.7 as similarity
            LIMIT $limit
            """
            return self._storage.query(fallback_query, {
                "term": term,
                "limit": self._config.max_results_per_layer,
            })

    async def _find_semantic_definitions(
        self,
        concepts: List[BusinessConcept],
        glossary_matches: List[GlossaryTermMatch],
    ) -> List[Dict[str, Any]]:
        """
        Find semantic definitions in the Semantic Layer.

        Traverses from glossary terms to metrics, exposures, and
        semantic models.

        Args:
            concepts: Original extracted concepts
            glossary_matches: Matched glossary terms

        Returns:
            List of semantic entity records
        """
        semantic_entities: List[Dict[str, Any]] = []

        seen_ids: Set[str] = set()

        # Get semantic entities linked to glossary terms
        if glossary_matches:
            term_ids = [m.term_id for m in glossary_matches if m.term_id]

            if term_ids:
                # Direct: glossary → semantic entity
                query = """
                MATCH (g:Entity)-[r]->(s:Entity)
                WHERE g.type IN ['glossary_term', 'glossary_category', 'glossary']
                  AND g.id IN $term_ids
                  AND (type(r) CONTAINS 'IMPLEMENTS' OR type(r) CONTAINS 'DEFINES' OR type(r) CONTAINS 'MAPS_TO')
                  AND s.type IN ['metric', 'dbt_metric', 'exposure', 'semantic_model',
                                 'dbt_semantic_model', 'dimension', 'dbt_dimension',
                                 'dbt_measure', 'dbt_saved_query']
                RETURN s.id as id,
                       s.name as name,
                       s.type as type,
                       s.definition as definition,
                       s.sql_expression as sql_expression,
                       s.calculation as calculation
                LIMIT $limit
                """
                results = self._storage.query(query, {
                    "term_ids": term_ids,
                    "limit": self._config.max_results_per_layer,
                })
                for r in results:
                    rid = r.get("id")
                    if rid and rid not in seen_ids:
                        semantic_entities.append(r)
                        seen_ids.add(rid)

                # 2-hop bridge: glossary → dbt_model/table ← semantic_model
                # This discovers semantic models connected to models/tables
                # that glossary terms DEFINE (e.g. ARR term → fct_arr model ← arr semantic_model)
                bridge_query = """
                MATCH (g:Entity)-[r1]->(model:Entity)<-[r2]-(sm:Entity)
                WHERE g.type IN ['glossary_term', 'glossary_category', 'glossary']
                  AND g.id IN $term_ids
                  AND (type(r1) CONTAINS 'DEFINES' OR type(r1) CONTAINS 'MAPS_TO')
                  AND model.type IN ['dbt_model', 'dbt_source', 'table']
                  AND type(r2) CONTAINS 'BASED_ON'
                  AND sm.type IN ['semantic_model', 'dbt_semantic_model']
                RETURN sm.id as id,
                       sm.name as name,
                       sm.type as type,
                       sm.definition as definition,
                       sm.sql_expression as sql_expression,
                       sm.calculation as calculation
                LIMIT $limit
                """
                try:
                    bridge_results = self._storage.query(bridge_query, {
                        "term_ids": term_ids,
                        "limit": self._config.max_results_per_layer,
                    })
                    for r in bridge_results:
                        rid = r.get("id")
                        if rid and rid not in seen_ids:
                            semantic_entities.append(r)
                            seen_ids.add(rid)
                except Exception:
                    pass  # Bridge query failure is non-fatal

                # 3-hop bridge via SAME_AS: glossary → table ↔ SAME_AS ↔ dbt_model ← semantic_model
                # In many graphs, glossary terms DEFINE tables (not dbt_models directly).
                # The dbt_model is linked to the table via SAME_AS from entity resolution.
                same_as_bridge_query = """
                MATCH (g:Entity)-[r1]->(t:Entity)-[sa]-(model:Entity)<-[r2]-(sm:Entity)
                WHERE g.type IN ['glossary_term', 'glossary_category', 'glossary']
                  AND g.id IN $term_ids
                  AND (type(r1) CONTAINS 'DEFINES' OR type(r1) CONTAINS 'MAPS_TO')
                  AND t.type IN ['table', 'dbt_model', 'dbt_source']
                  AND type(sa) CONTAINS 'SAME_AS'
                  AND model.type IN ['dbt_model', 'dbt_source', 'table']
                  AND type(r2) CONTAINS 'BASED_ON'
                  AND sm.type IN ['semantic_model', 'dbt_semantic_model']
                RETURN sm.id as id,
                       sm.name as name,
                       sm.type as type,
                       sm.definition as definition,
                       sm.sql_expression as sql_expression,
                       sm.calculation as calculation
                LIMIT $limit
                """
                try:
                    sa_results = self._storage.query(same_as_bridge_query, {
                        "term_ids": term_ids,
                        "limit": self._config.max_results_per_layer,
                    })
                    for r in sa_results:
                        rid = r.get("id")
                        if rid and rid not in seen_ids:
                            semantic_entities.append(r)
                            seen_ids.add(rid)
                except Exception:
                    pass  # SAME_AS bridge failure is non-fatal

        # Expand concept names with synonyms for broader matching
        concept_names: List[str] = []
        for c in concepts:
            concept_names.append(c.concept)
            for syn in c.synonyms:
                if syn.lower() != c.concept.lower():
                    concept_names.append(syn)

        if concept_names:
            query = """
            MATCH (s:Entity)
            WHERE s.type IN ['metric', 'dbt_metric', 'exposure', 'semantic_model',
                             'dbt_semantic_model', 'dimension', 'dbt_dimension',
                             'dbt_measure', 'dbt_saved_query']
              AND (toLower(s.name) IN $names
                   OR any(name IN $names WHERE toLower(s.name) CONTAINS name))
            RETURN s.id as id,
                   s.name as name,
                   s.type as type,
                   s.definition as definition,
                   s.sql_expression as sql_expression,
                   s.calculation as calculation
            LIMIT $limit
            """
            results = self._storage.query(query, {
                "names": [n.lower() for n in concept_names],
                "limit": self._config.max_results_per_layer,
            })

            for r in results:
                rid = r.get("id")
                if rid and rid not in seen_ids:
                    semantic_entities.append(r)
                    seen_ids.add(rid)

        # Discover child entities (metrics, measures, dimensions) of found semantic models
        sm_ids = [
            e.get("id") for e in semantic_entities
            if e.get("type") in ("semantic_model", "dbt_semantic_model") and e.get("id")
        ]
        if sm_ids:
            children_query = """
            MATCH (sm:Entity)-[r]->(child:Entity)
            WHERE sm.id IN $sm_ids
              AND (type(r) CONTAINS 'HAS_MEASURE' OR type(r) CONTAINS 'HAS_DIMENSION'
                   OR type(r) CONTAINS 'HAS_METRIC' OR type(r) CONTAINS 'HAS_ENTITY')
              AND child.type IN ['metric', 'dbt_metric', 'dbt_measure', 'dbt_dimension',
                                 'dimension', 'dbt_entity', 'dbt_saved_query']
            RETURN child.id as id,
                   child.name as name,
                   child.type as type,
                   child.definition as definition,
                   child.sql_expression as sql_expression,
                   child.calculation as calculation
            LIMIT $limit
            """
            try:
                children = self._storage.query(children_query, {
                    "sm_ids": sm_ids,
                    "limit": self._config.max_results_per_layer,
                })
                for r in children:
                    rid = r.get("id")
                    if rid and rid not in seen_ids:
                        semantic_entities.append(r)
                        seen_ids.add(rid)
            except Exception:
                pass  # Child discovery failure is non-fatal

        return semantic_entities

    async def _resolve_metric_chains(
        self,
        semantic_entities: List[Dict[str, Any]],
    ) -> List[MetricDefinition]:
        """
        Resolve full metric chains: metric -> measure -> column.

        For each discovered metric entity, follows:
        - (metric)-[USES_MEASURE]->(measure) to get agg and expr
        - (measure)-[DERIVED_FROM]->(column) to link to physical column
        - (metric)-[GROUPS_BY]->(dimension) for valid GROUP BY dimensions
        - metric.filter property for default WHERE clause

        Args:
            semantic_entities: Semantic layer entities (from Step 3)

        Returns:
            List of resolved MetricDefinition objects
        """
        metric_ids = [
            e.get("id") for e in semantic_entities
            if e.get("type") in ("metric", "dbt_metric") and e.get("id")
        ]
        if not metric_ids:
            return []

        # Fetch metrics with their measures, dimensions, and filters
        query = """
        MATCH (m:Entity)
        WHERE m.id IN $metric_ids
          AND m.type IN ['metric', 'dbt_metric']
        OPTIONAL MATCH (m)-[r_meas]->(meas:Entity)
        WHERE type(r_meas) CONTAINS 'USES_MEASURE'
          AND meas.type IN ['dbt_measure', 'measure']
        OPTIONAL MATCH (meas)-[r_col]->(col:Entity)
        WHERE type(r_col) CONTAINS 'DERIVED_FROM'
          AND col.type = 'column'
        OPTIONAL MATCH (m)-[r_dim]->(dim:Entity)
        WHERE type(r_dim) CONTAINS 'GROUPS_BY'
          AND dim.type IN ['dbt_dimension', 'dimension']
        RETURN m.id as metric_id,
               m.name as metric_name,
               m.label as metric_label,
               m.description as metric_description,
               m.type as metric_type_tag,
               m.metric_type as metric_type,
               m.expression as metric_expression,
               m.filter as metric_filter,
               collect(DISTINCT {
                   id: meas.id,
                   name: meas.name,
                   agg: meas.agg,
                   expr: meas.expr,
                   description: meas.description,
                   semantic_model: meas.semantic_model,
                   column_id: col.id
               }) as measures,
               collect(DISTINCT dim.name) as dimensions
        """
        try:
            results = self._storage.query(query, {"metric_ids": metric_ids})
        except Exception:
            return []

        definitions = []
        for r in results:
            measures = []
            for m_data in r.get("measures", []):
                if m_data.get("id"):
                    measures.append(MeasureInfo(
                        id=m_data.get("id", ""),
                        name=m_data.get("name", ""),
                        agg=m_data.get("agg", ""),
                        expr=m_data.get("expr", ""),
                        description=m_data.get("description", ""),
                        semantic_model=m_data.get("semantic_model", ""),
                        column_id=m_data.get("column_id"),
                    ))

            # Assemble sql_snippet from measures
            sql_snippet = self._assemble_sql_snippet(
                measures, r.get("metric_type", "simple"), r.get("metric_expression")
            )

            # Parse filters
            filters = []
            metric_filter = r.get("metric_filter")
            if metric_filter:
                if isinstance(metric_filter, list):
                    filters = metric_filter
                elif isinstance(metric_filter, str) and metric_filter.strip():
                    filters = [metric_filter.strip()]

            # Filter out None from dimensions
            dimensions = [d for d in r.get("dimensions", []) if d]

            definitions.append(MetricDefinition(
                id=r.get("metric_id", ""),
                name=r.get("metric_name", ""),
                label=r.get("metric_label", "") or r.get("metric_name", ""),
                description=r.get("metric_description", "") or "",
                metric_type=r.get("metric_type", "simple") or "simple",
                measures=measures,
                dimensions=dimensions,
                filters=filters,
                expression=r.get("metric_expression"),
                sql_snippet=sql_snippet,
            ))

        return definitions

    @staticmethod
    def _score_metric_relevance(
        metric: "MetricDefinition",
        concepts: List["BusinessConcept"],
        question: str,
    ) -> float:
        """Score metric relevance against extracted concepts and question."""
        scores = []
        metric_words = set(metric.name.lower().replace('_', ' ').split())
        label_words = set((metric.label or '').lower().replace('_', ' ').split())
        desc_words = set((metric.description or '').lower().split())

        for concept in concepts:
            concept_words = set(concept.concept.lower().split())
            name_overlap = len(concept_words & metric_words) / max(len(concept_words), 1)
            label_overlap = len(concept_words & label_words) / max(len(concept_words), 1)
            scores.append(max(name_overlap, label_overlap))

        # Description match is weaker signal — use only if name/label didn't match
        if not any(s >= 0.3 for s in scores):
            question_words = set(question.lower().split())
            stop_words = {'what', 'is', 'our', 'the', 'by', 'a', 'an', 'of', 'in', 'to', 'for', 'how', 'many', 'much'}
            question_words -= stop_words
            if desc_words and question_words:
                desc_overlap = len(question_words & desc_words) / max(len(question_words), 1)
                scores.append(desc_overlap * 0.5)

        return max(scores) if scores else 0.0

    @staticmethod
    def _assemble_sql_snippet(
        measures: List[MeasureInfo],
        metric_type: Optional[str],
        expression: Optional[str],
    ) -> Optional[str]:
        """
        Assemble a SQL snippet from measure info.

        For simple metrics: AGG(expr) e.g. SUM(amount)
        For derived metrics: include the expression
        For ratio metrics: numerator / denominator
        """
        if not measures:
            return expression  # derived metrics may have an expression without measures

        if metric_type == "derived" and expression:
            return expression

        # For simple/cumulative: use first measure
        if measures:
            m = measures[0]
            agg = (m.agg or "").upper()
            expr = m.expr or m.name
            if agg and expr:
                if agg == "COUNT_DISTINCT":
                    return f"COUNT(DISTINCT {expr})"
                return f"{agg}({expr})"

        return None

    async def _resolve_saved_queries(
        self,
        semantic_entities: List[Dict[str, Any]],
    ) -> List[SavedQueryInfo]:
        """
        Fetch saved queries linked to discovered metrics.

        Args:
            semantic_entities: Semantic layer entities

        Returns:
            List of SavedQueryInfo objects
        """
        metric_ids = [
            e.get("id") for e in semantic_entities
            if e.get("type") in ("metric", "dbt_metric") and e.get("id")
        ]
        if not metric_ids:
            # Also search for saved queries directly in semantic entities
            sq_entities = [
                e for e in semantic_entities
                if e.get("type") == "dbt_saved_query" and e.get("id")
            ]
            if not sq_entities:
                return []
            # Build saved queries from direct entities
            results = []
            for sq in sq_entities:
                results.append(SavedQueryInfo(
                    id=sq.get("id", ""),
                    name=sq.get("name", ""),
                    description=sq.get("definition", "") or sq.get("description", "") or "",
                ))
            return results

        query = """
        MATCH (sq:Entity)-[r]->(m:Entity)
        WHERE sq.type = 'dbt_saved_query'
          AND type(r) CONTAINS 'USES_METRIC'
          AND m.id IN $metric_ids
        RETURN sq.id as id,
               sq.name as name,
               sq.description as description,
               sq.group_by as group_by,
               sq.where as where_clause,
               collect(DISTINCT m.name) as metrics
        LIMIT $limit
        """
        try:
            results = self._storage.query(query, {
                "metric_ids": metric_ids,
                "limit": self._config.max_results_per_layer,
            })
        except Exception:
            return []

        saved_queries = []
        for r in results:
            group_by = r.get("group_by")
            if isinstance(group_by, str):
                group_by = [g.strip() for g in group_by.split(",") if g.strip()]
            elif not isinstance(group_by, list):
                group_by = []

            where_clause = r.get("where_clause")
            if isinstance(where_clause, str):
                where_clause = [w.strip() for w in where_clause.split(",") if w.strip()]
            elif not isinstance(where_clause, list):
                where_clause = []

            saved_queries.append(SavedQueryInfo(
                id=r.get("id", ""),
                name=r.get("name", ""),
                description=r.get("description", "") or "",
                metrics=r.get("metrics", []),
                group_by=group_by,
                where=where_clause,
            ))

        return saved_queries

    @staticmethod
    def _filter_relevant_columns(
        table: "TableRecommendation",
        concepts: List["BusinessConcept"],
        referenced_col_ids: set,
    ) -> List["ColumnInfo"]:
        """Filter table columns to only those relevant to the question."""
        concept_words: set = set()
        has_metric = False
        for c in concepts:
            concept_words.update(c.concept.lower().split())
            for syn in getattr(c, 'synonyms', []) or []:
                concept_words.update(syn.lower().split())
            if c.type == 'metric':
                has_metric = True

        relevant = []
        for col in table.columns:
            keep = False
            role = getattr(col, 'role', None)
            # Always keep keys and temporal (needed for joins/filtering)
            if role in ('key', 'temporal'):
                keep = True
            # Keep columns explicitly referenced in semantic mappings
            elif getattr(col, 'canonical_id', '') in referenced_col_ids:
                keep = True
            # Keep columns whose name matches a concept word
            elif any(w in col.name.lower() for w in concept_words if len(w) > 2):
                keep = True
            # Keep measures for metric concepts
            elif role == 'measure' and has_metric:
                keep = True

            if keep:
                relevant.append(col)

        # Ensure minimum 3 columns per table
        if len(relevant) < 3:
            for col in table.columns:
                if col not in relevant:
                    relevant.append(col)
                if len(relevant) >= 3:
                    break

        return relevant

    async def _classify_columns(
        self,
        tables: List[TableRecommendation],
    ) -> None:
        """
        Classify each column by its role in SQL generation.

        Queries the graph for semantic layer links:
        - dbt_dimension -> ColumnRole.DIMENSION or TEMPORAL
        - dbt_measure -> ColumnRole.MEASURE
        - dbt_entity with type='primary' -> ColumnRole.KEY
        - PK/FK flags -> ColumnRole.KEY
        - Default -> ColumnRole.ATTRIBUTE

        Modifies columns in-place.
        """
        all_col_ids = []
        for table in tables:
            for col in table.columns:
                if col.canonical_id:
                    all_col_ids.append(col.canonical_id)

        if not all_col_ids:
            # Still classify by PK/FK flags
            for table in tables:
                for col in table.columns:
                    if col.is_primary_key or col.is_foreign_key:
                        col.role = ColumnRole.KEY
            return

        # Query semantic layer links for columns
        query = """
        MATCH (col:Entity)<-[r]-(sem:Entity)
        WHERE col.id IN $col_ids
          AND type(r) CONTAINS 'DERIVED_FROM'
          AND sem.type IN ['dbt_dimension', 'dbt_measure', 'dbt_entity', 'dimension', 'measure']
        RETURN col.id as col_id,
               sem.type as sem_type,
               sem.dimension_type as dim_type,
               sem.agg as agg,
               sem.expr as expr,
               sem.entity_type as entity_type
        """
        try:
            results = self._storage.query(query, {"col_ids": all_col_ids})
        except Exception:
            results = []

        # Build a lookup of column_id -> semantic info
        col_semantics: Dict[str, Dict[str, Any]] = {}
        for r in results:
            col_id = r.get("col_id")
            if col_id:
                col_semantics[col_id] = r

        # Apply classifications
        for table in tables:
            for col in table.columns:
                sem = col_semantics.get(col.canonical_id)
                if sem:
                    sem_type = sem.get("sem_type", "")
                    dim_type = (sem.get("dim_type") or "").lower()

                    if sem_type in ("dbt_dimension", "dimension"):
                        if dim_type == "time":
                            col.role = ColumnRole.TEMPORAL
                        else:
                            col.role = ColumnRole.DIMENSION
                    elif sem_type in ("dbt_measure", "measure"):
                        col.role = ColumnRole.MEASURE
                        col.measure_agg = sem.get("agg")
                        col.measure_expr = sem.get("expr")
                    elif sem_type == "dbt_entity":
                        if (sem.get("entity_type") or "").lower() == "primary":
                            col.role = ColumnRole.KEY
                elif col.is_primary_key or col.is_foreign_key:
                    col.role = ColumnRole.KEY
                # Heuristic fallback for unclassified columns
                if col.role == ColumnRole.ATTRIBUTE:
                    col.role = self._classify_column_by_name(col.name)

    @staticmethod
    def _classify_column_by_name(name: str) -> ColumnRole:
        """Classify column role by name heuristics when semantic links are absent."""
        name_lower = name.lower()

        # KEY patterns
        if name_lower.endswith(("_id", "_key", "_code")):
            return ColumnRole.KEY

        # MEASURE patterns
        if name_lower.endswith(("_amount", "_value", "_count", "_total", "_rate", "_pct", "_score")):
            return ColumnRole.MEASURE

        # TEMPORAL patterns
        if name_lower.endswith(("_date", "_time", "_at", "_timestamp")):
            return ColumnRole.TEMPORAL
        if name_lower.startswith(("month_", "year_")):
            return ColumnRole.TEMPORAL

        # DIMENSION patterns
        dimension_exact = {"segment", "region", "category", "tier", "type", "status"}
        if name_lower in dimension_exact:
            return ColumnRole.DIMENSION
        if name_lower.startswith("plan_"):
            return ColumnRole.DIMENSION
        if name_lower.endswith(("_type", "_tier", "_bucket", "_category", "_status", "_segment")):
            return ColumnRole.DIMENSION

        return ColumnRole.ATTRIBUTE

    async def _reverse_traverse(
        self,
        tables: List[TableRecommendation],
        concepts: List[BusinessConcept],
        existing_glossary_ids: Set[str],
        existing_metric_ids: Set[str],
    ) -> ReverseTraversalResult:
        """
        Trace upward from discovered tables to find attached business context.

        Performs two queries:
        B1: table → SAME_AS → dbt_model ← BASED_ON ← semantic_model → children + metrics
        B2: table ← DEFINES ← glossary_term

        Args:
            tables: All discovered tables (from Steps 5 + 5.5).
            concepts: Extracted business concepts (for relevance context).
            existing_glossary_ids: IDs of glossary terms already discovered
                in Step 2 (for deduplication).
            existing_metric_ids: IDs of metrics already discovered
                in Step 3.5 (for deduplication).

        Returns:
            ReverseTraversalResult with new semantic models, metrics, and
            glossary terms to merge into the traversal result.
        """
        import logging
        logger = logging.getLogger(__name__)

        result = ReverseTraversalResult()

        if not tables:
            return result

        table_ids = [t.canonical_id for t in tables if t.canonical_id]
        if not table_ids:
            return result

        # --- Query B1: Semantic models + children + metrics ---
        b1_query = """
        MATCH (t:Entity)-[sa]-(dbt:Entity)<-[bo]-(sm:Entity)
        WHERE t.id IN $discovered_table_ids
          AND type(sa) CONTAINS 'SAME_AS'
          AND type(bo) CONTAINS 'BASED_ON'
          AND sm.type IN ['semantic_model', 'dbt_semantic_model']
        OPTIONAL MATCH (sm)-[r_child]->(child:Entity)
        WHERE (type(r_child) CONTAINS 'HAS_MEASURE'
               OR type(r_child) CONTAINS 'HAS_DIMENSION'
               OR type(r_child) CONTAINS 'HAS_ENTITY')
          AND child.type IN ['dbt_measure', 'dbt_dimension', 'dbt_entity']
        OPTIONAL MATCH (metric:Entity)-[um]->(meas:Entity)<-[hm]-(sm)
        WHERE metric.type IN ['metric', 'dbt_metric']
          AND type(um) CONTAINS 'USES_MEASURE'
          AND type(hm) CONTAINS 'HAS_MEASURE'
        RETURN sm.id as sm_id,
               sm.name as sm_name,
               sm.type as sm_type,
               COALESCE(sm.definition, sm.description, '') as sm_definition,
               t.id as source_table_id,
               collect(DISTINCT {
                   id: child.id,
                   name: child.name,
                   type: child.type,
                   definition: COALESCE(child.definition, child.description, ''),
                   expression: child.expression,
                   agg: child.agg,
                   entity_type: child.entity_type
               }) as children,
               collect(DISTINCT metric.id) as metric_ids
        """
        try:
            b1_results = self._storage.query(b1_query, {
                "discovered_table_ids": table_ids,
            })
        except Exception as e:
            logger.warning(f"Reverse traversal B1 (semantic models) failed: {e}")
            b1_results = []

        seen_sm_ids: Set[str] = set()
        for row in b1_results:
            sm_id = row.get("sm_id")
            if not sm_id or sm_id in seen_sm_ids:
                continue
            seen_sm_ids.add(sm_id)

            result.semantic_models.append({
                "id": sm_id,
                "name": row.get("sm_name", ""),
                "type": row.get("sm_type", ""),
                "definition": row.get("sm_definition", ""),
            })

            # Collect children (measures, dimensions, entities)
            children = [c for c in row.get("children", []) if c.get("id")]
            children = children[:self._config.max_reverse_children_per_sm]
            for child in children:
                child["source_sm"] = row.get("sm_name", "")
                child["discovery_source"] = "reverse_traversal"
            result.sm_children.extend(children)

            # Collect metric IDs (dedup against forward-discovered)
            for mid in row.get("metric_ids", []):
                if mid and mid not in existing_metric_ids:
                    result.metric_ids.append(mid)

        # --- Query B2: Glossary terms via DEFINES reverse ---
        b2_query = """
        MATCH (g:Entity)-[r]->(t:Entity)
        WHERE t.id IN $discovered_table_ids
          AND type(r) CONTAINS 'DEFINES'
          AND g.type IN ['glossary_term', 'glossary_category', 'glossary']
          AND NOT g.id IN $existing_glossary_ids
        RETURN g.id as id,
               COALESCE(g.display_name, g.name) as name,
               COALESCE(g.definition, g.description, '') as definition,
               g.overview as overview,
               g.sql_expression as sql_expression,
               t.id as table_id,
               t.name as table_name
        """
        try:
            b2_results = self._storage.query(b2_query, {
                "discovered_table_ids": table_ids,
                "existing_glossary_ids": list(existing_glossary_ids),
            })
        except Exception as e:
            logger.warning(f"Reverse traversal B2 (glossary) failed: {e}")
            b2_results = []

        for row in b2_results:
            if not row.get("id"):
                continue

            definition = self._build_definition(row)

            result.glossary_matches.append(GlossaryTermMatch(
                term_id=row["id"],
                term_name=row.get("name", ""),
                definition=definition,
                match_type=MatchType.REVERSE,
                match_confidence=0.60,
                sql_expression=row.get("sql_expression"),
                discovery_source=DiscoverySource.REVERSE_TRAVERSAL,
            ))

        return result

    async def _resolve_logical_models(
        self,
        semantic_entities: List[Dict[str, Any]],
    ) -> List[Dict[str, Any]]:
        """
        Resolve semantic entities to logical models in the Logical Layer.

        Traverses from metrics/semantic models to dbt models, sources,
        and Dataform tables.

        Args:
            semantic_entities: Semantic layer entities

        Returns:
            List of logical model records
        """
        if not semantic_entities:
            return []

        entity_ids = [e.get("id") for e in semantic_entities if e.get("id")]

        if not entity_ids:
            return []

        query = """
        MATCH (s:Entity)-[r]->(l:Entity)
        WHERE s.id IN $entity_ids
          AND (type(r) CONTAINS 'MATERIALIZES' OR type(r) CONTAINS 'REFERENCES' OR type(r) CONTAINS 'DEPENDS_ON')
          AND l.type IN ['dbt_model', 'dbt_source', 'dataform_table']
        OPTIONAL MATCH (l)-[r_dep]->(dep:Entity)
        WHERE type(r_dep) CONTAINS 'DEPENDS_ON'
          AND dep.type = 'dbt_model'
        RETURN l.id as id,
               l.name as name,
               l.type as type,
               l.schema as schema,
               l.database as database,
               l.materialization as materialization,
               l.description as description,
               collect(DISTINCT dep.name) as dependencies
        LIMIT $limit
        """
        return self._storage.query(query, {
            "entity_ids": entity_ids,
            "limit": self._config.max_results_per_layer,
        })

    async def _map_physical_columns(
        self,
        concepts: List[BusinessConcept],
        glossary_matches: List[GlossaryTermMatch],
        logical_entities: List[Dict[str, Any]],
    ) -> Tuple[List[TableRecommendation], List[SemanticMapping]]:
        """
        Map to physical columns in the Physical Layer.

        Traverses from logical models to BigQuery tables and columns.

        Args:
            concepts: Original extracted concepts
            glossary_matches: Matched glossary terms
            logical_entities: Logical layer entities

        Returns:
            Tuple of (recommended tables, semantic mappings)
        """
        tables: List[TableRecommendation] = []
        mappings: List[SemanticMapping] = []

        # Get physical tables from logical models
        if logical_entities:
            entity_ids = [e.get("id") for e in logical_entities if e.get("id")]

            if entity_ids:
                tables_from_logical = await self._query_physical_tables(entity_ids)
                tables.extend(tables_from_logical)

        # Also search for tables directly matching concepts (include synonyms)
        concept_names = []
        for c in concepts:
            concept_names.append(c.concept)
            for syn in c.synonyms:
                if syn.lower() != c.concept.lower():
                    concept_names.append(syn)
        if concept_names:
            direct_tables = await self._query_tables_by_concepts(concept_names, concepts)

            # Deduplicate
            seen_ids = {t.canonical_id for t in tables}
            for t in direct_tables:
                if t.canonical_id not in seen_ids:
                    tables.append(t)
                    seen_ids.add(t.canonical_id)

        # Glossary DEFINES → table discovery
        if glossary_matches:
            glossary_term_ids = [m.term_id for m in glossary_matches if m.term_id]
            if glossary_term_ids:
                seen_ids = {t.canonical_id for t in tables}
                defines_tables = await self._query_tables_from_glossary_defines(
                    glossary_term_ids, seen_ids,
                )
                for t in defines_tables:
                    if t.canonical_id not in seen_ids:
                        tables.append(t)
                        seen_ids.add(t.canonical_id)
                # Boost existing tables that glossary DEFINES
                existing_ids = {t.canonical_id for t in tables}
                if existing_ids:
                    boost_query = """
                    MATCH (g:Entity)-[r]->(t:Entity)
                    WHERE g.id IN $term_ids
                      AND type(r) CONTAINS 'DEFINES'
                      AND t.id IN $table_ids
                    RETURN t.id as table_id, g.name as glossary_name
                    """
                    try:
                        boost_results = self._storage.query(boost_query, {
                            "term_ids": glossary_term_ids,
                            "table_ids": list(existing_ids),
                        })
                        boost_map = {r["table_id"]: r["glossary_name"] for r in boost_results if r.get("table_id")}
                        for t in tables:
                            if t.canonical_id in boost_map:
                                t.relevance_score = max(t.relevance_score, 0.92)
                                t.relevance_reason = f"Glossary '{boost_map[t.canonical_id]}' DEFINES this table"
                    except Exception:
                        pass  # Boost failure is non-fatal

        # Related glossary terms → DEFINES: follow RELATED_TO edges from matched
        # glossary terms to discover additional tables (e.g., "growth" → "ARR" → fct_arr)
        if glossary_matches:
            glossary_term_ids = [m.term_id for m in glossary_matches if m.term_id]
            if glossary_term_ids:
                seen_ids = {t.canonical_id for t in tables}
                related_tables = await self._query_tables_from_related_glossary(
                    glossary_term_ids, seen_ids,
                )
                for t in related_tables:
                    if t.canonical_id not in seen_ids:
                        tables.append(t)
                        seen_ids.add(t.canonical_id)

        # Column-name search (Strategy C): discover tables via column names
        if self._config.enable_column_name_search and concept_names:
            seen_ids = {t.canonical_id for t in tables}
            col_tables = await self._query_tables_by_column_names(
                concept_terms=[n.lower() for n in concept_names],
                already_discovered_ids=seen_ids,
            )
            for t in col_tables:
                if t.canonical_id not in seen_ids:
                    tables.append(t)
                    seen_ids.add(t.canonical_id)

        # Merge columns from SAME_AS linked entities
        if tables:
            await self._merge_same_as_columns(tables)

        # Build semantic mappings
        for concept in concepts:
            # Find matching glossary term (exact, then substring/abbreviation)
            concept_lower = concept.concept.lower()
            matching_term = next(
                (m for m in glossary_matches
                 if m.term_name.lower() == concept_lower),
                None
            )
            if not matching_term:
                # Try substring match — prefer shortest term_name (closest match)
                substring_matches = [
                    m for m in glossary_matches
                    if concept_lower in m.term_name.lower()
                    or m.term_name.lower() in concept_lower
                ]
                if substring_matches:
                    substring_matches.sort(key=lambda m: len(m.term_name))
                    matching_term = substring_matches[0]
            if not matching_term and concept.synonyms:
                # Try matching via concept synonyms
                syn_lower = {s.lower() for s in concept.synonyms}
                matching_term = next(
                    (m for m in glossary_matches
                     if m.term_name.lower() in syn_lower
                     or any(s in m.term_name.lower() or m.term_name.lower() in s
                            for s in syn_lower)),
                    None
                )

            # Find relevant columns
            column_refs = []
            model_refs = []
            sql_expr = None

            for table in tables:
                for col in table.columns:
                    if self._column_matches_concept(col, concept):
                        column_refs.append(col.canonical_id)
                        if table.canonical_id not in model_refs:
                            model_refs.append(table.canonical_id)

            if matching_term and matching_term.sql_expression:
                sql_expr = matching_term.sql_expression

            mappings.append(SemanticMapping(
                concept=concept,
                glossary_term=matching_term,
                sql_expression=sql_expr,
                column_references=column_refs,
                model_references=model_refs,
                confidence=self._calculate_mapping_confidence(
                    concept, matching_term, column_refs
                ),
            ))

        return tables, mappings

    async def _query_physical_tables(
        self,
        logical_entity_ids: List[str],
    ) -> List[TableRecommendation]:
        """Query physical tables from logical entities."""
        query = """
        MATCH (l:Entity)-[r]->(t:Entity)
        WHERE l.id IN $entity_ids
          AND (type(r) CONTAINS 'MATERIALIZES_TO' OR type(r) CONTAINS 'WRITES_TO' OR type(r) CONTAINS 'REFERENCES')
          AND t.type IN ['table', 'view']
        OPTIONAL MATCH (t)-[r_col]->(c:Entity)
        WHERE type(r_col) CONTAINS 'HAS_COLUMN'
          AND c.type = 'column'
        WITH t, collect({
            id: c.id,
            name: c.name,
            type: c.data_type,
            description: c.description,
            is_pk: c.is_primary_key,
            is_fk: c.is_foreign_key,
            fk_target: c.foreign_key_target,
            sample_values: c.sample_values
        }) as columns
        RETURN t.id as id,
               t.name as name,
               t.description as description,
               t.row_count as row_count,
               t.last_updated as last_updated,
               t.quality_score as quality_score,
               t.usage_frequency as usage_frequency,
               columns
        UNION
        MATCH (t:Entity)-[r]->(l:Entity)
        WHERE l.id IN $entity_ids
          AND type(r) CONTAINS 'SAME_AS'
          AND t.type IN ['table', 'view']
        OPTIONAL MATCH (t)-[r_col]->(c:Entity)
        WHERE type(r_col) CONTAINS 'HAS_COLUMN'
          AND c.type = 'column'
        WITH t, collect({
            id: c.id,
            name: c.name,
            type: c.data_type,
            description: c.description,
            is_pk: c.is_primary_key,
            is_fk: c.is_foreign_key,
            fk_target: c.foreign_key_target,
            sample_values: c.sample_values
        }) as columns
        RETURN t.id as id,
               t.name as name,
               t.description as description,
               t.row_count as row_count,
               t.last_updated as last_updated,
               t.quality_score as quality_score,
               t.usage_frequency as usage_frequency,
               columns
        LIMIT $limit
        """
        results = self._storage.query(query, {
            "entity_ids": logical_entity_ids,
            "limit": self._config.max_results_per_layer,
        })

        return [self._record_to_table(r, 0.9, "Via logical model") for r in results]

    async def _query_tables_by_concepts(
        self,
        concept_names: List[str],
        concepts: Optional[List[BusinessConcept]] = None,
    ) -> List[TableRecommendation]:
        """Query tables directly matching concept names with relevance scoring."""
        query = """
        MATCH (t:Entity)
        WHERE t.type IN ['table', 'view']
          AND any(name IN $names WHERE
              toLower(t.name) CONTAINS name
              OR any(tag IN t.tags WHERE toLower(tag) CONTAINS name)
              OR any(alias IN coalesce(t.search_aliases, []) WHERE alias CONTAINS name)
          )
        OPTIONAL MATCH (t)-[r_col]->(c:Entity)
        WHERE type(r_col) CONTAINS 'HAS_COLUMN'
          AND c.type = 'column'
        WITH t, collect({
            id: c.id,
            name: c.name,
            type: c.data_type,
            description: c.description,
            is_pk: c.is_primary_key,
            is_fk: c.is_foreign_key,
            fk_target: c.foreign_key_target,
            sample_values: c.sample_values
        }) as columns
        RETURN t.id as id,
               t.name as name,
               t.description as description,
               t.search_aliases as search_aliases,
               t.row_count as row_count,
               t.last_updated as last_updated,
               t.quality_score as quality_score,
               t.usage_frequency as usage_frequency,
               columns
        LIMIT $limit
        """
        results = self._storage.query(query, {
            "names": [n.lower() for n in concept_names],
            "limit": self._config.max_results_per_layer,
        })

        tables = []
        for r in results:
            table_name_lower = (r.get("name") or "").lower()
            relevance = 0.65
            reason = "Name/tag match"

            if concepts:
                for c in concepts:
                    cword = c.concept.lower()
                    all_names = [cword] + [s.lower() for s in (c.synonyms or [])]
                    if not any(name in table_name_lower for name in all_names):
                        continue
                    # Metric concept → highest score
                    if c.type == ConceptType.METRIC:
                        if relevance < 0.90:
                            relevance = 0.90
                            reason = f"Metric table for '{c.concept}'"
                    # Entity/dimension concept → medium score
                    elif c.type in (ConceptType.ENTITY, ConceptType.DIMENSION):
                        if relevance < 0.75:
                            relevance = 0.75
                            reason = f"Entity match: '{c.concept}'"
                    else:
                        if relevance < 0.70:
                            relevance = 0.70
                            reason = f"Concept match: '{c.concept}'"

            # Fact table prefix bonus
            if relevance < 0.90 and table_name_lower.startswith(("fct_", "fact_")):
                for c in (concepts or []):
                    all_names = [c.concept.lower()] + [s.lower() for s in (c.synonyms or [])]
                    if any(name in table_name_lower for name in all_names):
                        relevance = 0.90
                        reason = f"Fact table: '{c.concept}'"
                        break

            # Abbreviation-in-table-name bonus: prefer tables where a short
            # abbreviation synonym (e.g. "arr", "mrr") matches a table name
            # segment exactly. This helps fct_arr rank above fct_revenue_recognition
            # when the concept is "annual recurring revenue" (expanded from "arr").
            if concepts and relevance >= 0.70:
                table_segments = set(table_name_lower.replace("-", "_").split("_"))
                for c in concepts:
                    short_synonyms = [
                        s.lower() for s in (c.synonyms or [])
                        if len(s) <= 5 and s.lower() != c.concept.lower()
                    ]
                    if any(s in table_segments for s in short_synonyms):
                        relevance = min(relevance + 0.05, 0.97)
                        break

            # Vocabulary alias match (table matched via search_aliases, not name/tag)
            if relevance <= 0.65:
                table_aliases = [a.lower() for a in (r.get("search_aliases") or [])]
                if table_aliases and concepts:
                    for c in concepts:
                        all_names = [c.concept.lower()] + [s.lower() for s in (c.synonyms or [])]
                        if any(n in alias for n in all_names for alias in table_aliases):
                            relevance = 0.80
                            reason = f"Vocabulary match: '{c.concept}'"
                            break

            tables.append(self._record_to_table(r, relevance, reason))
        return tables

    # Column names too generic for column-name search
    COLUMN_SEARCH_EXCLUSIONS = frozenset({
        # Structural
        "id", "key", "name", "type", "status", "description", "label",
        # Timestamps
        "created_at", "updated_at", "deleted_at", "is_deleted",
        # ETL
        "_fivetran_synced", "_fivetran_deleted", "row_number",
        # Generic
        "value", "data", "metadata", "properties", "attributes",
        "source", "target", "parent", "child", "index", "sequence",
        "count", "total", "amount", "date", "time", "code",
    })

    async def _query_tables_by_column_names(
        self,
        concept_terms: List[str],
        already_discovered_ids: Set[str],
    ) -> List[TableRecommendation]:
        """
        Discover tables by matching concept terms against column names.

        Finds tables where a column name contains an extracted concept term,
        enabling discovery of tables only reachable through their columns.

        Args:
            concept_terms: Lowercased concept terms to search for.
            already_discovered_ids: Table IDs already found (for dedup).

        Returns:
            List of TableRecommendation with discovery_source=COLUMN_SEARCH.
        """
        # Pre-filter: skip short terms and generic names
        min_len = 4
        filtered_terms = [
            t for t in concept_terms
            if len(t) >= min_len and t not in self.COLUMN_SEARCH_EXCLUSIONS
        ]
        if not filtered_terms:
            return []

        query = """
        MATCH (t:Entity)-[r_col]->(c:Entity)
        WHERE t.type IN ['table', 'view']
          AND type(r_col) CONTAINS 'HAS_COLUMN'
          AND c.type = 'column'
          AND NOT t.id IN $already_discovered_ids
          AND any(term IN $concept_terms WHERE toLower(c.name) CONTAINS term)
        WITH t, count(DISTINCT c) as match_count
        ORDER BY match_count DESC
        LIMIT $max_tables
        OPTIONAL MATCH (t)-[r_all]->(all_c:Entity)
        WHERE type(r_all) CONTAINS 'HAS_COLUMN'
          AND all_c.type = 'column'
        RETURN t.id as id,
               t.name as name,
               t.description as description,
               t.row_count as row_count,
               t.quality_score as quality_score,
               t.usage_frequency as usage_frequency,
               collect({
                   id: all_c.id,
                   name: all_c.name,
                   type: all_c.data_type,
                   description: all_c.description,
                   is_pk: all_c.is_primary_key,
                   is_fk: all_c.is_foreign_key,
                   fk_target: all_c.foreign_key_target,
                   sample_values: all_c.sample_values
               }) as columns,
               match_count
        """
        try:
            results = self._storage.query(query, {
                "concept_terms": filtered_terms,
                "already_discovered_ids": list(already_discovered_ids),
                "max_tables": self._config.max_column_search_tables,
            })
        except Exception as e:
            import logging
            logging.getLogger(__name__).warning(
                f"Column-name search failed: {e}"
            )
            return []

        tables = []
        for record in results:
            match_count = record.get("match_count", 1)
            table_name = record.get("name", "")

            # Determine which columns matched
            matched_col_names = []
            for col in record.get("columns", []):
                col_name = (col.get("name") or "").lower()
                if any(term in col_name for term in filtered_terms):
                    matched_col_names.append(col.get("name", ""))

            # Score: base + exact match bonus + multi-match bonus
            base_score = 0.55
            exact_bonus = 0.15 if any(
                (col.get("name") or "").lower() == term
                for col in record.get("columns", [])
                for term in filtered_terms
            ) else 0.0
            multi_bonus = min(0.15, 0.05 * match_count)
            relevance = min(1.0, base_score + exact_bonus + multi_bonus)

            reason = f"Column match: {', '.join(matched_col_names[:3])} in {table_name}"

            table = self._record_to_table(record, relevance, reason)
            table.discovery_source = DiscoverySource.COLUMN_SEARCH
            tables.append(table)

        return tables

    async def _query_tables_from_glossary_defines(
        self,
        glossary_term_ids: List[str],
        already_discovered_ids: Set[str],
    ) -> List[TableRecommendation]:
        """Discover tables linked via DEFINES from matched glossary terms."""
        query = """
        MATCH (g:Entity)-[r]->(t:Entity)
        WHERE g.id IN $term_ids
          AND type(r) CONTAINS 'DEFINES'
          AND t.type IN ['table', 'view']
        OPTIONAL MATCH (t)-[r_col]->(c:Entity)
        WHERE type(r_col) CONTAINS 'HAS_COLUMN'
          AND c.type = 'column'
        WITH t, g, collect({
            id: c.id,
            name: c.name,
            type: c.data_type,
            description: c.description,
            is_pk: c.is_primary_key,
            is_fk: c.is_foreign_key,
            fk_target: c.foreign_key_target,
            sample_values: c.sample_values
        }) as columns
        RETURN t.id as id,
               t.name as name,
               t.description as description,
               t.row_count as row_count,
               t.quality_score as quality_score,
               t.usage_frequency as usage_frequency,
               columns,
               g.name as glossary_term_name
        LIMIT $limit
        """
        try:
            results = self._storage.query(query, {
                "term_ids": glossary_term_ids,
                "limit": self._config.max_results_per_layer,
            })
        except Exception as e:
            import logging
            logging.getLogger(__name__).warning(
                f"Glossary DEFINES table query failed: {e}"
            )
            return []

        tables = []
        for r in results:
            if r.get("id") in already_discovered_ids:
                continue
            glossary_name = r.get("glossary_term_name", "glossary term")
            table = self._record_to_table(r, 0.92, f"Glossary '{glossary_name}' DEFINES this table")
            table.discovery_source = DiscoverySource.KEYWORD
            tables.append(table)
        return tables

    async def _query_tables_from_related_glossary(
        self,
        glossary_term_ids: List[str],
        already_discovered_ids: Set[str],
    ) -> List[TableRecommendation]:
        """Discover tables via RELATED_TO → DEFINES from matched glossary terms.

        This enables indirect discovery: "growth rate" → "Growth Account" glossary
        → RELATED_TO → "ARR" glossary → DEFINES → fct_arr.
        """
        query = """
        MATCH (g:Entity)-[r_rel]->(related:Entity)-[r_def]->(t:Entity)
        WHERE g.id IN $term_ids
          AND type(r_rel) CONTAINS 'RELATED_TO'
          AND related.type IN ['glossary_term', 'glossary_category']
          AND type(r_def) CONTAINS 'DEFINES'
          AND t.type IN ['table', 'view']
          AND NOT t.id IN $already_discovered_ids
        OPTIONAL MATCH (t)-[r_col]->(c:Entity)
        WHERE type(r_col) CONTAINS 'HAS_COLUMN'
          AND c.type = 'column'
        WITH t, related, collect({
            id: c.id,
            name: c.name,
            type: c.data_type,
            description: c.description,
            is_pk: c.is_primary_key,
            is_fk: c.is_foreign_key,
            fk_target: c.foreign_key_target,
            sample_values: c.sample_values
        }) as columns
        RETURN DISTINCT t.id as id,
               t.name as name,
               t.description as description,
               t.row_count as row_count,
               t.quality_score as quality_score,
               t.usage_frequency as usage_frequency,
               columns,
               related.display_name as related_term_name
        LIMIT $limit
        """
        try:
            results = self._storage.query(query, {
                "term_ids": glossary_term_ids,
                "already_discovered_ids": list(already_discovered_ids),
                "limit": self._config.max_results_per_layer,
            })
        except Exception as e:
            import logging
            logging.getLogger(__name__).warning(
                f"Related glossary DEFINES query failed: {e}"
            )
            return []

        tables = []
        for r in results:
            related_name = r.get("related_term_name", "related term")
            table = self._record_to_table(
                r, 0.78, f"Related glossary '{related_name}' DEFINES this table"
            )
            table.discovery_source = DiscoverySource.KEYWORD
            tables.append(table)
        return tables

    async def _merge_same_as_columns(
        self,
        tables: List[TableRecommendation],
    ) -> None:
        """Merge columns from SAME_AS-linked entities into table column lists."""
        table_ids = [t.canonical_id for t in tables if t.canonical_id]
        if not table_ids:
            return

        query = """
        MATCH (t:Entity)-[sa]-(linked:Entity)
        WHERE t.id IN $table_ids
          AND type(sa) CONTAINS 'SAME_AS'
        MATCH (linked)-[r_col]->(c:Entity)
        WHERE type(r_col) CONTAINS 'HAS_COLUMN'
          AND c.type = 'column'
        RETURN t.id as table_id,
               c.id as col_id,
               c.name as col_name,
               c.data_type as col_type,
               c.description as col_description,
               c.is_primary_key as is_pk,
               c.is_foreign_key as is_fk,
               c.foreign_key_target as fk_target,
               c.sample_values as sample_values
        """
        try:
            results = self._storage.query(query, {"table_ids": table_ids})
        except Exception:
            return

        if not results:
            return

        # Group by table_id
        table_extra: Dict[str, List[Dict]] = {}
        for r in results:
            tid = r.get("table_id")
            if tid:
                table_extra.setdefault(tid, []).append(r)

        # Merge into tables
        table_lookup = {t.canonical_id: t for t in tables}
        for tid, extra_cols in table_extra.items():
            table = table_lookup.get(tid)
            if not table:
                continue

            existing_names = {c.name.lower() for c in table.columns}
            for col_data in extra_cols:
                col_name = col_data.get("col_name") or ""
                if not col_name or not col_data.get("col_id"):
                    continue

                if col_name.lower() in existing_names:
                    # Enrich existing column with missing metadata
                    for existing_col in table.columns:
                        if existing_col.name.lower() == col_name.lower():
                            if not existing_col.description and col_data.get("col_description"):
                                existing_col.description = col_data["col_description"]
                            break
                else:
                    # Add new column from SAME_AS linked entity
                    table.columns.append(ColumnInfo(
                        canonical_id=col_data.get("col_id", ""),
                        name=col_data.get("col_name", ""),
                        data_type=col_data.get("col_type", "STRING"),
                        description=col_data.get("col_description"),
                        sample_values=(col_data.get("sample_values") or [])[:self._config.max_sample_values],
                        is_primary_key=col_data.get("is_pk", False),
                        is_foreign_key=col_data.get("is_fk", False),
                        foreign_key_target=col_data.get("fk_target"),
                    ))
                    existing_names.add(col_name.lower())

    def _record_to_table(
        self,
        record: Dict[str, Any],
        relevance: float,
        reason: str,
    ) -> TableRecommendation:
        """Convert a query record to TableRecommendation."""
        columns = []
        for col_data in record.get("columns", []):
            if col_data.get("id"):
                columns.append(ColumnInfo(
                    canonical_id=col_data.get("id", ""),
                    name=col_data.get("name", ""),
                    data_type=col_data.get("type", "STRING"),
                    description=col_data.get("description"),
                    sample_values=(col_data.get("sample_values") or [])[:self._config.max_sample_values],
                    is_primary_key=col_data.get("is_pk", False),
                    is_foreign_key=col_data.get("is_fk", False),
                    foreign_key_target=col_data.get("fk_target"),
                ))

        return TableRecommendation(
            canonical_id=record.get("id", ""),
            name=record.get("name", ""),
            description=record.get("description"),
            relevance_score=relevance,
            relevance_reason=reason,
            columns=columns,
            row_count=record.get("row_count"),
            quality_score=record.get("quality_score"),
            usage_frequency=record.get("usage_frequency", 0),
        )

    def _column_matches_concept(
        self,
        column: ColumnInfo,
        concept: BusinessConcept,
    ) -> bool:
        """Check if a column matches a concept (including all synonym forms)."""
        col_name_lower = column.name.lower()

        # Build all searchable forms
        forms = [concept.concept.lower()]
        for syn in concept.synonyms:
            s = syn.lower()
            if s not in forms:
                forms.append(s)

        for form in forms:
            # Direct name match
            if form in col_name_lower or col_name_lower in form:
                return True

            # Check description
            if column.description and form in column.description.lower():
                return True

            # Check business terms
            for term in column.business_terms:
                if form in term.lower():
                    return True

        return False

    def _calculate_mapping_confidence(
        self,
        concept: BusinessConcept,
        glossary_term: Optional[GlossaryTermMatch],
        column_refs: List[str],
    ) -> float:
        """Calculate confidence score for a semantic mapping."""
        confidence = 0.5  # Base confidence

        # Boost for glossary match
        if glossary_term:
            if glossary_term.match_type == MatchType.EXACT:
                confidence += 0.3
            elif glossary_term.match_type == MatchType.SYNONYM:
                confidence += 0.25
            elif glossary_term.match_type == MatchType.FUZZY:
                confidence += 0.15

        # Boost for column matches
        if column_refs:
            confidence += min(0.2, len(column_refs) * 0.05)

        return min(1.0, confidence)

    # Column names too generic to be reliable join keys
    GENERIC_COLUMN_NAMES = frozenset({
        "id", "name", "type", "status", "description", "label",
        "created_at", "updated_at", "deleted_at", "is_deleted",
        "_fivetran_synced", "_fivetran_deleted", "row_number",
    })

    async def _discover_join_paths(
        self,
        tables: List[TableRecommendation],
    ) -> List[JoinPath]:
        """
        Discover join paths between recommended tables.

        Uses a four-tier strategy:
        0. Observed JOINED_ON from query history (highest signal, frequency-based)
        1. Semantic model entity matching (0.95)
        2. Column name matching fallback (0.75-0.85)
        3. Legacy FK REFERENCES relationships (1.0 if they exist)

        Args:
            tables: List of recommended tables

        Returns:
            List of join paths
        """
        if len(tables) < 2:
            return []

        join_paths: List[JoinPath] = []

        # Tier 0: Observed joins from query history (JOINED_ON column→column)
        observed_joins = await self._discover_observed_joins(tables)
        join_paths.extend(observed_joins)

        # Tier 1: Semantic model entity joins (skip pairs already covered)
        semantic_joins = await self._infer_joins_from_semantic_entities(tables)
        # Only add pairs not already covered by observed joins
        covered_pairs: Set[Tuple[str, str]] = set()
        for jp in join_paths:
            if len(jp.tables) >= 2:
                covered_pairs.add(tuple(sorted(jp.tables[:2])))
        for sj in semantic_joins:
            pair = tuple(sorted(sj.tables[:2]))
            if pair not in covered_pairs:
                join_paths.append(sj)
                covered_pairs.add(pair)

        # Tier 2: Column name matching (skip pairs already covered)
        name_joins = self._infer_joins_from_column_names(tables, join_paths)
        join_paths.extend(name_joins)

        # Tier 3: Legacy FK joins (if nothing found yet)
        if not join_paths:
            fk_joins = await self._discover_fk_joins(tables)
            join_paths.extend(fk_joins)

        # Limit to top-N by confidence (default 10)
        max_join_paths = getattr(self._config, 'max_join_paths', 10)
        if len(join_paths) > max_join_paths:
            join_paths.sort(key=lambda jp: jp.path_confidence, reverse=True)
            join_paths = join_paths[:max_join_paths]

        return join_paths

    async def _discover_observed_joins(
        self,
        tables: List[TableRecommendation],
    ) -> List[JoinPath]:
        """
        Discover joins from JOINED_ON relationships created by BigQuery usage extraction.

        These are the highest-signal join paths because they come from actual
        query history: table→column→JOINED_ON→column←table. The relationships
        carry frequency, join_types, and confidence from observed usage.

        Handles cross-system resolution (e.g. dbt_model IDs ↔ bigquery table IDs)
        via SAME_AS traversal.
        """
        table_ids = [t.canonical_id for t in tables]
        table_lookup = {t.canonical_id: t for t in tables}

        # Traverse: table -[HAS_COLUMN]-> col -[JOINED_ON]- col2 <-[HAS_COLUMN]- table2
        # Include SAME_AS siblings so dbt_model IDs find their bigquery counterparts
        query = """
        UNWIND $table_ids AS tid
        MATCH (t:Entity)
        WHERE t.id = tid OR t.canonical_id = tid
        OPTIONAL MATCH (t)-[s_same]-(t_sib:Entity)
        WHERE type(s_same) CONTAINS 'SAME_AS'
        WITH tid, collect(DISTINCT t) + collect(DISTINCT t_sib) AS t_group
        UNWIND t_group AS tbl
        MATCH (tbl)-[hc]->(col:Entity)
        WHERE type(hc) CONTAINS 'HAS_COLUMN'
        MATCH (col)-[j]-(col2:Entity)
        WHERE type(j) CONTAINS 'JOINED_ON'
        MATCH (tbl2:Entity)-[hc2]->(col2)
        WHERE type(hc2) CONTAINS 'HAS_COLUMN'
          AND tbl2 <> tbl
        WITH tid,
             col.name as source_col_name,
             col2.name as target_col_name,
             j.frequency as frequency,
             j.join_types as join_types,
             j.confidence as confidence,
             tbl2, collect(DISTINCT tbl2) as tbl2_group

        // Resolve tbl2 back to one of our table_ids via SAME_AS
        UNWIND tbl2_group AS t2
        OPTIONAL MATCH (t2)-[t2_same]-(t2_sib:Entity)
        WHERE type(t2_same) CONTAINS 'SAME_AS'
        WITH tid, source_col_name, target_col_name, frequency, join_types, confidence,
             collect(DISTINCT t2) + collect(DISTINCT t2_sib) AS t2_all
        UNWIND t2_all AS t2_resolved
        WITH tid, source_col_name, target_col_name, frequency, join_types, confidence,
             t2_resolved
        WHERE (t2_resolved.id IN $table_ids OR coalesce(t2_resolved.canonical_id, '') IN $table_ids)
          AND coalesce(t2_resolved.id, '') <> tid
          AND coalesce(t2_resolved.canonical_id, '') <> tid
        RETURN tid as source_table_id,
               source_col_name,
               coalesce(t2_resolved.canonical_id, t2_resolved.id) as target_table_id,
               target_col_name,
               frequency,
               join_types,
               confidence
        """
        try:
            results = self._storage.query(query, {"table_ids": table_ids})
        except Exception:
            return []

        if not results:
            return []

        # Group by table pair, collect join conditions
        pair_conditions: Dict[Tuple[str, str], List[Dict]] = {}
        for r in results:
            src_tid = r["source_table_id"]
            tgt_tid = r["target_table_id"]
            # Resolve to our canonical table IDs
            src_key = src_tid if src_tid in table_lookup else None
            tgt_key = tgt_tid if tgt_tid in table_lookup else None
            if not src_key or not tgt_key or src_key == tgt_key:
                continue
            pair = tuple(sorted([src_key, tgt_key]))
            if pair not in pair_conditions:
                pair_conditions[pair] = []
            pair_conditions[pair].append(r)

        # Build JoinPath objects
        join_paths: List[JoinPath] = []
        for (t1_id, t2_id), conditions_data in pair_conditions.items():
            t1 = table_lookup.get(t1_id)
            t2 = table_lookup.get(t2_id)
            if not t1 or not t2:
                continue

            conditions = []
            seen_col_pairs: Set[Tuple[str, str]] = set()
            total_frequency = 0
            for cd in conditions_data:
                freq = cd.get("frequency", 1) or 1
                total_frequency += freq
                conf = cd.get("confidence", 0.9) or 0.9

                # Parse join_types to find the most common type
                join_type = "INNER"
                jt_raw = cd.get("join_types")
                if jt_raw:
                    try:
                        jt_dict = json.loads(jt_raw) if isinstance(jt_raw, str) else jt_raw
                        if isinstance(jt_dict, dict) and jt_dict:
                            join_type = max(jt_dict, key=jt_dict.get)
                    except (json.JSONDecodeError, TypeError):
                        pass

                # Determine which column belongs to which table
                src_col = cd["source_col_name"]
                tgt_col = cd["target_col_name"]
                col_pair = tuple(sorted([src_col, tgt_col]))
                if col_pair in seen_col_pairs:
                    continue
                seen_col_pairs.add(col_pair)
                src_tid = cd["source_table_id"]
                if src_tid == t2_id:
                    src_col, tgt_col = tgt_col, src_col

                conditions.append(JoinCondition(
                    left_column=src_col,
                    right_column=tgt_col,
                    left_column_name=src_col,
                    right_column_name=tgt_col,
                    join_type=join_type,
                    confidence=conf,
                    source="query_history",
                ))

            best_confidence = max(c.confidence for c in conditions)
            # Observed joins from query history are high-signal (real queries),
            # so set a floor on path confidence. The raw JOINED_ON confidence
            # reflects relationship freshness/frequency, not join correctness.
            path_conf = max(best_confidence, 0.80)
            join_paths.append(JoinPath(
                tables=[t1_id, t2_id],
                table_names=[t1.name, t2.name],
                conditions=conditions,
                path_confidence=path_conf,
                path_length=1,
                recommended=True,
            ))

        return join_paths

    async def _infer_joins_from_semantic_entities(
        self,
        tables: List[TableRecommendation],
    ) -> List[JoinPath]:
        """
        Infer joins from dbt semantic model entities.

        Semantic models define primary/foreign entities with expressions
        (e.g., customer_id). When two models share an entity name,
        the expressions form a join condition.
        """
        table_ids = [t.canonical_id for t in tables]
        table_lookup = {t.canonical_id: t for t in tables}

        # Query semantic model entities linked to recommended tables
        # Tables may be dbt_model IDs; semantic models link via BASED_ON
        query = """
        MATCH (sm:Entity)-[r_ent]->(e:Entity)
        WHERE sm.entity_type = 'dbt_semantic_model'
          AND e.entity_type = 'dbt_entity'
          AND type(r_ent) CONTAINS 'HAS_ENTITY'
        WITH sm, e
        MATCH (sm)-[r_based]->(m:Entity)
        WHERE type(r_based) CONTAINS 'BASED_ON'
          AND (m.id IN $table_ids
               OR EXISTS {
                 MATCH (m)-[s]-(linked:Entity)
                 WHERE type(s) CONTAINS 'SAME_AS'
                   AND linked.id IN $table_ids
               })
        RETURN m.id as table_id, m.name as table_name,
               e.name as entity_name, e.type as entity_type,
               e.expr as entity_expr, sm.name as semantic_model_name
        """
        try:
            results = self._storage.query(query, {"table_ids": table_ids})
        except Exception:
            return []

        if not results:
            return []

        # Group entities by table: {table_id: [{entity_name, type, expr}, ...]}
        table_entities: Dict[str, List[Dict[str, str]]] = {}
        for r in results:
            tid = r["table_id"]
            # Resolve to our table_ids (may have come through SAME_AS)
            if tid not in table_lookup:
                # Check if this table is SAME_AS linked to one of our tables
                for our_id in table_ids:
                    if our_id != tid:
                        tid = our_id
                        break
            if tid not in table_lookup:
                continue
            if tid not in table_entities:
                table_entities[tid] = []
            table_entities[tid].append({
                "entity_name": r["entity_name"],
                "entity_type": r.get("entity_type", "foreign"),
                "entity_expr": r.get("entity_expr", r["entity_name"]),
            })

        # Find matching entities across table pairs
        join_paths: List[JoinPath] = []
        table_id_list = list(table_entities.keys())

        for i, t1_id in enumerate(table_id_list):
            for t2_id in table_id_list[i + 1:]:
                t1_entities = {e["entity_name"]: e for e in table_entities[t1_id]}
                t2_entities = {e["entity_name"]: e for e in table_entities[t2_id]}

                shared_names = set(t1_entities.keys()) & set(t2_entities.keys())
                if not shared_names:
                    continue

                conditions = []
                for name in shared_names:
                    e1 = t1_entities[name]
                    e2 = t2_entities[name]
                    conditions.append(JoinCondition(
                        left_column=e1["entity_expr"],
                        right_column=e2["entity_expr"],
                        left_column_name=e1["entity_expr"],
                        right_column_name=e2["entity_expr"],
                        join_type="INNER",
                        confidence=0.95,
                        source="semantic_entity",
                    ))

                t1 = table_lookup.get(t1_id)
                t2 = table_lookup.get(t2_id)
                if t1 and t2 and conditions:
                    join_paths.append(JoinPath(
                        tables=[t1_id, t2_id],
                        table_names=[t1.name, t2.name],
                        conditions=conditions,
                        path_confidence=0.95,
                        path_length=1,
                        recommended=True,
                    ))

        return join_paths

    def _infer_joins_from_column_names(
        self,
        tables: List[TableRecommendation],
        existing_joins: List[JoinPath],
    ) -> List[JoinPath]:
        """
        Infer joins from matching column names across tables.

        Fallback strategy: find columns with identical names in
        different tables. Columns ending in _id/_key/_code get
        higher confidence.

        Skips table pairs already covered by existing joins.
        """
        # Build set of already-joined table pairs
        joined_pairs: Set[Tuple[str, str]] = set()
        for jp in existing_joins:
            if len(jp.tables) >= 2:
                pair = tuple(sorted(jp.tables[:2]))
                joined_pairs.add(pair)

        join_paths: List[JoinPath] = []

        for i, t1 in enumerate(tables):
            for t2 in tables[i + 1:]:
                pair = tuple(sorted([t1.canonical_id, t2.canonical_id]))
                if pair in joined_pairs:
                    continue

                # Find shared column names
                t1_cols = {c.name.lower(): c for c in t1.columns}
                t2_cols = {c.name.lower(): c for c in t2.columns}
                shared = set(t1_cols.keys()) & set(t2_cols.keys())
                shared -= self.GENERIC_COLUMN_NAMES
                shared = {n for n in shared if n.endswith(("_id", "_key", "_code"))}

                if not shared:
                    continue

                conditions = []
                for col_name in sorted(shared):
                    # Higher confidence for _id/_key/_code suffixes
                    is_key_column = col_name.endswith(("_id", "_key", "_code"))
                    confidence = 0.85 if is_key_column else 0.70

                    c1 = t1_cols[col_name]
                    c2 = t2_cols[col_name]
                    conditions.append(JoinCondition(
                        left_column=c1.name,
                        right_column=c2.name,
                        left_column_name=c1.name,
                        right_column_name=c2.name,
                        join_type="INNER",
                        confidence=confidence,
                        source="column_name_match",
                    ))

                if conditions:
                    # Use the highest condition confidence for the path
                    best_confidence = max(c.confidence for c in conditions)
                    join_paths.append(JoinPath(
                        tables=[t1.canonical_id, t2.canonical_id],
                        table_names=[t1.name, t2.name],
                        conditions=conditions,
                        path_confidence=best_confidence,
                        path_length=1,
                        recommended=True,
                    ))

        return join_paths

    async def _discover_fk_joins(
        self,
        tables: List[TableRecommendation],
    ) -> List[JoinPath]:
        """Discover joins based on foreign key relationships."""
        join_paths: List[JoinPath] = []
        table_ids = [t.canonical_id for t in tables]

        if len(table_ids) < 2:
            return join_paths

        # Query for foreign key relationships
        query = """
        MATCH (t1:Entity)-[r1]->(c1:Entity)-[r2]->(c2:Entity)<-[r3]-(t2:Entity)
        WHERE t1.type IN ['table', 'view']
          AND c1.type = 'column'
          AND c2.type = 'column'
          AND t2.type IN ['table', 'view']
          AND type(r1) CONTAINS 'HAS_COLUMN'
          AND type(r2) CONTAINS 'REFERENCES'
          AND type(r3) CONTAINS 'HAS_COLUMN'
          AND t1.id IN $table_ids
          AND t2.id IN $table_ids
          AND t1.id <> t2.id
        RETURN t1.id as source_id,
               t1.name as source_name,
               c1.id as source_col_id,
               c1.name as source_col_name,
               t2.id as target_id,
               t2.name as target_name,
               c2.id as target_col_id,
               c2.name as target_col_name
        """
        results = self._storage.query(query, {"table_ids": table_ids})

        # Group by table pairs
        path_map: Dict[Tuple[str, str], List[Dict]] = {}
        for r in results:
            key = (r["source_id"], r["target_id"])
            if key not in path_map:
                path_map[key] = []
            path_map[key].append(r)

        # Create JoinPaths
        for (source_id, target_id), conditions_data in path_map.items():
            conditions = []
            for cd in conditions_data:
                conditions.append(JoinCondition(
                    left_column=cd["source_col_id"],
                    right_column=cd["target_col_id"],
                    left_column_name=cd["source_col_name"],
                    right_column_name=cd["target_col_name"],
                    join_type="INNER",
                    confidence=1.0,
                    source="foreign_key",
                ))

            source_name = conditions_data[0]["source_name"]
            target_name = conditions_data[0]["target_name"]

            join_paths.append(JoinPath(
                tables=[source_id, target_id],
                table_names=[source_name, target_name],
                conditions=conditions,
                path_confidence=1.0,
                path_length=1,
                recommended=True,
            ))

        return join_paths

    def _path_to_join_path(
        self,
        path: Path,
        tables: List[TableRecommendation],
    ) -> Optional[JoinPath]:
        """Convert a Path object to JoinPath."""
        if not path or not path.nodes:
            return None

        table_ids = []
        table_names = []
        conditions = []

        table_lookup = {t.canonical_id: t for t in tables}

        for node in path.nodes:
            if node.id in table_lookup:
                table_ids.append(node.id)
                table_names.append(table_lookup[node.id].name)

        # Extract join conditions from relationships
        for rel in path.relationships:
            conditions.append(JoinCondition(
                left_column=rel.source_id,
                right_column=rel.target_id,
                join_type="INNER",
                confidence=rel.properties.get("confidence", 0.8),
                source="pathfinder",
            ))

        if len(table_ids) < 2:
            return None

        return JoinPath(
            tables=table_ids,
            table_names=table_names,
            conditions=conditions,
            path_confidence=path.scores.overall if path.scores else 0.8,
            path_length=len(path.nodes) - 1,
            recommended=True,
        )


class ExampleQueryFinder:
    """
    Finds similar example queries from the knowledge graph.

    Uses query patterns and embeddings to find relevant examples
    for the current question.
    """

    def __init__(
        self,
        storage: GraphStorageAdapter,
        max_examples: int = 5,
    ):
        """
        Initialize the example query finder.

        Args:
            storage: Graph storage adapter
            max_examples: Maximum examples to return
        """
        self._storage = storage
        self._max_examples = max_examples

    async def find_similar_queries(
        self,
        concepts: List[BusinessConcept],
        table_ids: List[str],
    ) -> List[Dict[str, Any]]:
        """
        Find example queries similar to the current question.

        Args:
            concepts: Extracted concepts from the question
            table_ids: IDs of recommended tables

        Returns:
            List of example query records
        """
        if not concepts and not table_ids:
            return []

        # Build search criteria (include all synonym forms)
        concept_names = []
        for c in concepts:
            concept_names.append(c.concept.lower())
            for syn in c.synonyms:
                s = syn.lower()
                if s not in concept_names:
                    concept_names.append(s)

        # Query for similar examples
        query = """
        MATCH (e:ExampleQuery)
        WHERE any(table IN e.tables_used WHERE table IN $table_ids)
           OR any(keyword IN e.keywords WHERE toLower(keyword) IN $concepts)
        RETURN e.natural_language as natural_language,
               e.sql as sql,
               e.tables_used as tables_used,
               e.verified as verified,
               e.success_rate as success_rate,
               e.keywords as keywords
        ORDER BY
            CASE WHEN e.verified THEN 1 ELSE 2 END,
            e.success_rate DESC
        LIMIT $limit
        """
        results = self._storage.query(query, {
            "table_ids": table_ids,
            "concepts": concept_names,
            "limit": self._max_examples,
        })

        # Score results by relevance
        scored_results = []
        for r in results:
            score = self._calculate_example_relevance(r, concepts, table_ids)
            scored_results.append({
                **r,
                "similarity_score": score,
            })

        # Sort by score
        scored_results.sort(key=lambda x: x["similarity_score"], reverse=True)

        return scored_results[:self._max_examples]

    def _calculate_example_relevance(
        self,
        example: Dict[str, Any],
        concepts: List[BusinessConcept],
        table_ids: List[str],
    ) -> float:
        """Calculate relevance score for an example query."""
        score = 0.0

        # Table overlap
        example_tables = set(example.get("tables_used", []))
        query_tables = set(table_ids)
        if example_tables and query_tables:
            overlap = len(example_tables & query_tables)
            score += 0.4 * (overlap / max(len(example_tables), len(query_tables)))

        # Keyword/concept overlap (include all synonym forms)
        example_keywords = set(k.lower() for k in example.get("keywords", []))
        query_concepts = set()
        for c in concepts:
            query_concepts.add(c.concept.lower())
            for syn in c.synonyms:
                query_concepts.add(syn.lower())
        if example_keywords and query_concepts:
            overlap = len(example_keywords & query_concepts)
            score += 0.3 * (overlap / max(len(example_keywords), len(query_concepts)))

        # Verified bonus
        if example.get("verified"):
            score += 0.15

        # Success rate bonus
        success_rate = example.get("success_rate", 0)
        if success_rate:
            score += 0.15 * success_rate

        return score
