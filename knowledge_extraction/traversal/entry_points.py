"""
Hybrid Entry Point Search for Graph Traversal.

This module implements the hybrid parallel search architecture that serves
as the entry point for graph traversal. Three searches run in parallel:

1. GlossarySearcher - Business term → semantic definition lookup
2. DirectMatcher - Table/column name pattern matching
3. HistoryAnalyzer - User's query history pattern extraction

Results are merged by ResultMerger with confidence scoring.
"""

import asyncio
import re
import time
from abc import ABC, abstractmethod
from datetime import datetime, timedelta
from difflib import SequenceMatcher
from typing import Any, Dict, List, Optional, Set, Tuple

from ..core.storage_adapter import GraphStorageAdapter

from .models import (
    DirectMatchResult,
    EntryPointConfig,
    GlossarySearchResult,
    HistorySearchResult,
    HybridSearchRequest,
    HybridSearchResponse,
    MergedSearchResult,
    SearchMode,
    SearchResult,
)


class BaseSearcher(ABC):
    """Abstract base class for all entry point searchers."""

    def __init__(
        self,
        storage: GraphStorageAdapter,
        config: Optional[EntryPointConfig] = None,
    ):
        """
        Initialize the searcher.

        Args:
            storage: Graph storage adapter for queries
            config: Entry point configuration
        """
        self._storage = storage
        self._config = config or EntryPointConfig()

    @abstractmethod
    async def search(
        self,
        query: str,
        user_context: Optional[Dict[str, Any]] = None,
        **kwargs,
    ) -> List[SearchResult]:
        """
        Perform search for the given query.

        Args:
            query: Search query string
            user_context: Optional user context for personalization
            **kwargs: Additional search parameters

        Returns:
            List of search results
        """
        pass


class GlossarySearcher(BaseSearcher):
    """
    Searches the business glossary for term matches.

    Implements exact, synonym, and fuzzy matching strategies.
    """

    async def search(
        self,
        query: str,
        user_context: Optional[Dict[str, Any]] = None,
        **kwargs,
    ) -> List[GlossarySearchResult]:
        """
        Search glossary terms for matches.

        Args:
            query: Search query string
            user_context: Optional user context

        Returns:
            List of glossary search results
        """
        results: List[GlossarySearchResult] = []

        # Extract terms from query (simple word extraction)
        terms = self._extract_terms(query)

        for term in terms:
            # Try exact match first
            exact_matches = await self._search_exact(term)
            results.extend(exact_matches)

            # Try synonym match if needed
            if not exact_matches or len(results) < self._config.max_results_per_source:
                synonym_matches = await self._search_synonyms(term)
                # Avoid duplicates
                existing_ids = {r.entity_id for r in results}
                for match in synonym_matches:
                    if match.entity_id not in existing_ids:
                        results.append(match)

            # Try fuzzy match if still need more
            if len(results) < self._config.max_results_per_source // 2:
                fuzzy_matches = await self._search_fuzzy(term)
                existing_ids = {r.entity_id for r in results}
                for match in fuzzy_matches:
                    if match.entity_id not in existing_ids:
                        results.append(match)

        # Apply user role preference boost if available
        if user_context and user_context.get("role"):
            results = self._apply_role_boost(results, user_context["role"])

        # Sort by confidence and limit
        results.sort(key=lambda r: r.confidence, reverse=True)
        return results[:self._config.max_results_per_source]

    def _extract_terms(self, query: str) -> List[str]:
        """Extract searchable terms from query."""
        # Remove common words and split
        stop_words = {
            "show", "me", "the", "a", "an", "for", "by", "in", "of",
            "what", "are", "our", "my", "all", "top", "best", "find",
            "get", "list", "give", "how", "many", "much", "which"
        }

        # Tokenize and filter
        words = re.findall(r'\b\w+\b', query.lower())
        terms = [w for w in words if w not in stop_words and len(w) > 2]

        # Also include multi-word phrases
        phrases = re.findall(r'\b\w+(?:\s+\w+){1,2}\b', query.lower())
        for phrase in phrases:
            if phrase not in terms:
                terms.append(phrase)

        return terms

    async def _search_exact(self, term: str) -> List[GlossarySearchResult]:
        """Search for exact glossary term match and related terms containing the search term."""
        query = """
        MATCH (g:GlossaryTerm)
        WHERE toLower(g.name) = toLower($term)
           OR toLower(g.display_name) = toLower($term)
           OR toLower(g.name) CONTAINS toLower($term)
           OR toLower(g.definition) CONTAINS toLower($term)
        OPTIONAL MATCH (g)-[:HAS_SYNONYM]->(s:Synonym)
        OPTIONAL MATCH (g)-[:RELATED_TO]->(r:GlossaryTerm)
        OPTIONAL MATCH (g)-[:BELONGS_TO]->(cat:GlossaryCategory)
        RETURN g.canonical_id as id,
               g.name as name,
               g.definition as definition,
               g.sql_expression as sql_expression,
               g.domain as domain,
               collect(DISTINCT s.name) as synonyms,
               collect(DISTINCT r.name) as related_terms,
               cat.name as category,
               CASE
                 WHEN toLower(g.name) = toLower($term) THEN 1.0
                 WHEN toLower(g.name) CONTAINS toLower($term) THEN 0.9
                 ELSE 0.8
               END as match_quality
        ORDER BY match_quality DESC
        LIMIT $limit
        """
        records = self._storage.query(query, {
            "term": term,
            "limit": self._config.max_results_per_source,
        })

        return [
            GlossarySearchResult(
                entity_id=r.get("id", ""),
                entity_type="glossary_term",
                name=r.get("name", ""),
                confidence=self._config.glossary_exact_weight * r.get("match_quality", 1.0),
                source="glossary",
                matched_on=term,
                term_definition=r.get("definition"),
                sql_expression=r.get("sql_expression"),
                synonyms=r.get("synonyms", []),
                related_terms=r.get("related_terms", []),
                domain=r.get("domain") or r.get("category"),
            )
            for r in records
        ]

    async def _search_synonyms(self, term: str) -> List[GlossarySearchResult]:
        """Search glossary terms by synonym match."""
        query = """
        MATCH (g:GlossaryTerm)-[:HAS_SYNONYM]->(s:Synonym)
        WHERE toLower(s.name) = toLower($term)
        OPTIONAL MATCH (g)-[:RELATED_TO]->(r:GlossaryTerm)
        OPTIONAL MATCH (g)-[:BELONGS_TO]->(cat:GlossaryCategory)
        RETURN DISTINCT g.canonical_id as id,
               g.name as name,
               g.definition as definition,
               g.sql_expression as sql_expression,
               g.domain as domain,
               collect(DISTINCT r.name) as related_terms,
               cat.name as category,
               s.name as matched_synonym
        LIMIT $limit
        """
        records = self._storage.query(query, {
            "term": term,
            "limit": self._config.max_results_per_source,
        })

        return [
            GlossarySearchResult(
                entity_id=r.get("id", ""),
                entity_type="glossary_term",
                name=r.get("name", ""),
                confidence=self._config.glossary_synonym_weight,
                source="glossary",
                matched_on=f"{term} (synonym: {r.get('matched_synonym', '')})",
                term_definition=r.get("definition"),
                sql_expression=r.get("sql_expression"),
                synonyms=[],
                related_terms=r.get("related_terms", []),
                domain=r.get("domain") or r.get("category"),
            )
            for r in records
        ]

    async def _search_fuzzy(self, term: str) -> List[GlossarySearchResult]:
        """Search glossary terms with fuzzy matching."""
        # Use Levenshtein similarity if APOC is available
        query = """
        MATCH (g:GlossaryTerm)
        WITH g,
             apoc.text.levenshteinSimilarity(toLower(g.name), toLower($term)) as similarity
        WHERE similarity >= $threshold
        OPTIONAL MATCH (g)-[:BELONGS_TO]->(cat:GlossaryCategory)
        RETURN g.canonical_id as id,
               g.name as name,
               g.definition as definition,
               g.sql_expression as sql_expression,
               g.domain as domain,
               similarity,
               cat.name as category
        ORDER BY similarity DESC
        LIMIT $limit
        """
        try:
            records = self._storage.query(query, {
                "term": term,
                "threshold": self._config.fuzzy_match_threshold,
                "limit": self._config.max_results_per_source,
            })
        except Exception:
            # Fallback if APOC not available
            records = await self._search_fuzzy_fallback(term)

        return [
            GlossarySearchResult(
                entity_id=r.get("id", ""),
                entity_type="glossary_term",
                name=r.get("name", ""),
                confidence=self._config.glossary_fuzzy_weight * r.get("similarity", 0.7),
                source="glossary",
                matched_on=f"{term} (fuzzy: {r.get('similarity', 0.7):.2f})",
                term_definition=r.get("definition"),
                sql_expression=r.get("sql_expression"),
                synonyms=[],
                related_terms=[],
                domain=r.get("domain") or r.get("category"),
            )
            for r in records
        ]

    async def _search_fuzzy_fallback(self, term: str) -> List[Dict[str, Any]]:
        """Fallback fuzzy search using CONTAINS."""
        query = """
        MATCH (g:GlossaryTerm)
        WHERE toLower(g.name) CONTAINS toLower($term)
           OR toLower($term) CONTAINS toLower(g.name)
        OPTIONAL MATCH (g)-[:BELONGS_TO]->(cat:GlossaryCategory)
        RETURN g.canonical_id as id,
               g.name as name,
               g.definition as definition,
               g.sql_expression as sql_expression,
               g.domain as domain,
               0.7 as similarity,
               cat.name as category
        LIMIT $limit
        """
        return self._storage.query(query, {
            "term": term,
            "limit": self._config.max_results_per_source,
        })

    def _apply_role_boost(
        self,
        results: List[GlossarySearchResult],
        role: str,
    ) -> List[GlossarySearchResult]:
        """Apply confidence boost based on user role."""
        role_domain_map = {
            "sales": ["sales", "revenue", "customers", "deals", "pipeline"],
            "marketing": ["marketing", "campaigns", "leads", "engagement", "conversions"],
            "finance": ["finance", "accounting", "revenue", "costs", "budgets"],
            "engineering": ["engineering", "development", "code", "systems", "infrastructure"],
            "product": ["product", "features", "users", "metrics", "engagement"],
            "support": ["support", "tickets", "customers", "satisfaction", "resolution"],
        }

        preferred_domains = role_domain_map.get(role.lower(), [])

        for result in results:
            if result.domain and result.domain.lower() in preferred_domains:
                # Boost confidence by 10% for role-matching domains
                result.confidence = min(1.0, result.confidence * 1.1)

        return results


class DirectMatcher(BaseSearcher):
    """
    Matches query against table and column names directly.

    Implements exact, prefix, suffix, contains, and fuzzy matching.
    """

    async def search(
        self,
        query: str,
        user_context: Optional[Dict[str, Any]] = None,
        entity_types: Optional[List[str]] = None,
        **kwargs,
    ) -> List[DirectMatchResult]:
        """
        Search for direct table/column name matches.

        Args:
            query: Search query string
            user_context: Optional user context
            entity_types: Filter by entity types (table, column, etc.)

        Returns:
            List of direct match results
        """
        results: List[DirectMatchResult] = []
        terms = self._extract_search_terms(query)

        for term in terms:
            # Table name matches
            table_matches = await self._search_tables(term, entity_types)
            results.extend(table_matches)

            # Column name matches
            column_matches = await self._search_columns(term)
            # Avoid duplicates
            existing_ids = {r.entity_id for r in results}
            for match in column_matches:
                if match.entity_id not in existing_ids:
                    results.append(match)

        # Sort by confidence and limit
        results.sort(key=lambda r: r.confidence, reverse=True)
        return results[:self._config.max_results_per_source]

    def _extract_search_terms(self, query: str) -> List[str]:
        """Extract potential table/column names from query."""
        terms = []

        # Split on common separators
        words = re.split(r'[\s,;]+', query.lower())
        terms.extend(w for w in words if len(w) > 2)

        # Look for snake_case or camelCase patterns
        snake_patterns = re.findall(r'\b[a-z]+(?:_[a-z]+)+\b', query.lower())
        terms.extend(snake_patterns)

        camel_patterns = re.findall(r'\b[a-z]+(?:[A-Z][a-z]+)+\b', query)
        terms.extend(p.lower() for p in camel_patterns)

        return list(set(terms))

    async def _search_tables(
        self,
        term: str,
        entity_types: Optional[List[str]] = None,
    ) -> List[DirectMatchResult]:
        """Search for table name matches."""
        type_filter = ""
        if entity_types:
            type_filter = "AND t.type IN $entity_types"

        # Search with different match types
        query = f"""
        MATCH (t:Entity)
        WHERE t.type IN ['table', 'view', 'dbt_model', 'dataform_table']
          {type_filter}
          AND (
            toLower(t.name) = toLower($term)
            OR toLower(t.name) STARTS WITH toLower($term)
            OR toLower(t.name) ENDS WITH toLower($term)
            OR toLower(t.name) CONTAINS toLower($term)
          )
        RETURN t.id as id,
               t.name as name,
               t.type as type,
               t.schema as schema,
               t.dataset as dataset,
               CASE
                 WHEN toLower(t.name) = toLower($term) THEN 'exact'
                 WHEN toLower(t.name) STARTS WITH toLower($term) THEN 'prefix'
                 WHEN toLower(t.name) ENDS WITH toLower($term) THEN 'suffix'
                 ELSE 'contains'
               END as match_type
        LIMIT $limit
        """
        params: dict = {
            "term": term,
            "limit": self._config.max_results_per_source,
        }
        if entity_types:
            params["entity_types"] = entity_types
        records = self._storage.query(query, params)

        results = []
        for r in records:
            match_type = r.get("match_type", "contains")
            confidence = self._get_match_confidence(match_type)

            results.append(DirectMatchResult(
                entity_id=r.get("id", ""),
                entity_type=r.get("type", "table"),
                name=r.get("name", ""),
                confidence=confidence,
                source="direct_match",
                matched_on=term,
                table_name=r.get("name"),
                schema_name=r.get("schema"),
                dataset_name=r.get("dataset"),
                match_type=match_type,
            ))

        return results

    async def _search_columns(self, term: str) -> List[DirectMatchResult]:
        """Search for column name matches."""
        query = """
        MATCH (t:Entity)-[]->(c:Entity)
        WHERE t.type IN ['table', 'view', 'dbt_model', 'dataform_table']
        AND c.type = 'column'
        AND (
            toLower(c.name) = toLower($term)
            OR toLower(c.name) STARTS WITH toLower($term)
            OR toLower(c.name) ENDS WITH toLower($term)
            OR toLower(c.name) CONTAINS toLower($term)
        )
        RETURN c.id as id,
               c.name as name,
               t.name as table_name,
               t.schema as schema,
               CASE
                 WHEN toLower(c.name) = toLower($term) THEN 'exact'
                 WHEN toLower(c.name) STARTS WITH toLower($term) THEN 'prefix'
                 WHEN toLower(c.name) ENDS WITH toLower($term) THEN 'suffix'
                 ELSE 'contains'
               END as match_type
        LIMIT $limit
        """
        records = self._storage.query(query, {
            "term": term,
            "limit": self._config.max_results_per_source,
        })

        results = []
        for r in records:
            match_type = r.get("match_type", "contains")
            confidence = self._get_match_confidence(match_type) * 0.9  # Slightly lower for columns

            results.append(DirectMatchResult(
                entity_id=r.get("id", ""),
                entity_type="column",
                name=r.get("name", ""),
                confidence=confidence,
                source="direct_match",
                matched_on=term,
                table_name=r.get("table_name"),
                column_name=r.get("name"),
                schema_name=r.get("schema"),
                match_type=match_type,
            ))

        return results

    def _get_match_confidence(self, match_type: str) -> float:
        """Get confidence score based on match type."""
        confidences = {
            "exact": self._config.direct_exact_weight,
            "prefix": self._config.direct_exact_weight * 0.9,
            "suffix": self._config.direct_exact_weight * 0.85,
            "contains": self._config.direct_fuzzy_weight,
            "fuzzy": self._config.direct_fuzzy_weight * 0.8,
        }
        return confidences.get(match_type, 0.5)


class HistoryAnalyzer(BaseSearcher):
    """
    Analyzes user query history to find relevant patterns.

    Extracts frequently queried tables, common filters, and co-queried patterns.
    """

    async def search(
        self,
        query: str,
        user_context: Optional[Dict[str, Any]] = None,
        **kwargs,
    ) -> List[HistorySearchResult]:
        """
        Search user history for relevant patterns.

        Args:
            query: Search query string
            user_context: Must contain user_id for history lookup

        Returns:
            List of history-based search results
        """
        if not user_context or not user_context.get("user_id"):
            return []

        user_id = user_context["user_id"]
        terms = self._extract_terms(query)

        results: List[HistorySearchResult] = []

        # Get frequently queried tables matching the query
        frequent_tables = await self._get_frequent_tables(user_id, terms)
        results.extend(frequent_tables)

        # Get co-queried patterns
        co_query_patterns = await self._get_co_query_patterns(user_id, terms)
        existing_ids = {r.entity_id for r in results}
        for pattern in co_query_patterns:
            if pattern.entity_id not in existing_ids:
                results.append(pattern)

        # Sort by user preference score
        results.sort(key=lambda r: r.user_preference_score, reverse=True)
        return results[:self._config.max_results_per_source]

    def _extract_terms(self, query: str) -> List[str]:
        """Extract search terms from query."""
        stop_words = {
            "show", "me", "the", "a", "an", "for", "by", "in", "of",
            "what", "are", "our", "my", "all", "top"
        }
        words = re.findall(r'\b\w+\b', query.lower())
        return [w for w in words if w not in stop_words and len(w) > 2]

    async def _get_frequent_tables(
        self,
        user_id: str,
        terms: List[str],
    ) -> List[HistorySearchResult]:
        """Get frequently queried tables matching terms."""
        lookback_date = datetime.utcnow() - timedelta(days=self._config.history_lookback_days)

        query = """
        MATCH (u:Entity {id: $user_id})-[q:QUERIED]->(t:Entity)
        WHERE t.type IN ['table', 'view']
        WHERE q.timestamp >= $lookback_date
          AND any(term IN $terms WHERE
              toLower(t.name) CONTAINS term
              OR any(col IN t.column_names WHERE toLower(col) CONTAINS term)
          )
        WITH t,
             count(q) as query_count,
             max(q.timestamp) as last_queried,
             collect(DISTINCT q.filters) as all_filters,
             collect(DISTINCT q.aggregations) as all_aggregations
        RETURN t.id as id,
               t.name as name,
               query_count,
               last_queried,
               all_filters,
               all_aggregations
        ORDER BY query_count DESC
        LIMIT $limit
        """
        try:
            records = self._storage.query(query, {
                "user_id": user_id,
                "terms": terms,
                "lookback_date": lookback_date.isoformat(),
                "limit": self._config.max_results_per_source,
            })
        except Exception:
            # History data might not exist
            return []

        results = []
        max_count = max((r.get("query_count", 1) for r in records), default=1)

        for r in records:
            query_count = r.get("query_count", 0)
            frequency_score = query_count / max_count if max_count > 0 else 0

            # Calculate recency score
            last_queried = r.get("last_queried")
            recency_score = self._calculate_recency_score(last_queried)

            # Combined user preference score
            preference_score = (
                frequency_score * self._config.history_frequency_weight +
                recency_score * self._config.history_recency_weight
            )

            results.append(HistorySearchResult(
                entity_id=r.get("id", ""),
                entity_type="table",
                name=r.get("name", ""),
                confidence=preference_score,
                source="history",
                matched_on="query_history",
                query_count=query_count,
                last_queried=last_queried,
                typical_filters=self._flatten_filters(r.get("all_filters", [])),
                typical_aggregations=self._flatten_filters(r.get("all_aggregations", [])),
                user_preference_score=preference_score,
            ))

        return results

    async def _get_co_query_patterns(
        self,
        user_id: str,
        terms: List[str],
    ) -> List[HistorySearchResult]:
        """Get tables commonly queried together with term-matching tables."""
        lookback_date = datetime.utcnow() - timedelta(days=self._config.history_lookback_days)

        query = """
        MATCH (u:User {id: $user_id})-[q1:QUERIED]->(t1:Table)
        WHERE q1.timestamp >= $lookback_date
          AND any(term IN $terms WHERE toLower(t1.name) CONTAINS term)
        WITH t1, q1
        MATCH (u)-[q2:QUERIED]->(t2:Table)
        WHERE q2.session_id = q1.session_id
          AND t2 <> t1
        WITH t2, count(DISTINCT q1.session_id) as co_query_count
        WHERE co_query_count >= 2
        RETURN t2.canonical_id as id,
               t2.name as name,
               co_query_count
        ORDER BY co_query_count DESC
        LIMIT $limit
        """
        try:
            records = self._storage.query(query, {
                "user_id": user_id,
                "terms": terms,
                "lookback_date": lookback_date.isoformat(),
                "limit": self._config.max_results_per_source // 2,
            })
        except Exception:
            return []

        results = []
        max_count = max((r.get("co_query_count", 1) for r in records), default=1)

        for r in records:
            co_count = r.get("co_query_count", 0)
            preference_score = (co_count / max_count) * 0.8  # Slightly lower than direct matches

            results.append(HistorySearchResult(
                entity_id=r.get("id", ""),
                entity_type="table",
                name=r.get("name", ""),
                confidence=preference_score * 0.85,
                source="history",
                matched_on="co_query_pattern",
                query_count=co_count,
                user_preference_score=preference_score,
            ))

        return results

    def _calculate_recency_score(self, last_queried: Optional[datetime]) -> float:
        """Calculate recency score based on last query time."""
        if not last_queried:
            return 0.0

        if isinstance(last_queried, str):
            try:
                last_queried = datetime.fromisoformat(last_queried.replace("Z", "+00:00"))
            except ValueError:
                return 0.0

        days_ago = (datetime.utcnow() - last_queried.replace(tzinfo=None)).days
        # Exponential decay: score = e^(-days/30)
        import math
        return math.exp(-days_ago / 30)

    def _flatten_filters(self, filter_lists: List) -> List[str]:
        """Flatten nested filter lists."""
        result = []
        for f in filter_lists:
            if isinstance(f, list):
                result.extend(f)
            elif f:
                result.append(f)
        return list(set(result))[:10]  # Limit to 10 unique filters


class ResultMerger:
    """
    Merges results from multiple searchers with confidence scoring.

    Implements multi-factor scoring based on:
    - Role preference (30%)
    - Usage frequency (25%)
    - Confidence score (25%)
    - Recency (20%)
    """

    def __init__(self, config: Optional[EntryPointConfig] = None):
        """
        Initialize the result merger.

        Args:
            config: Entry point configuration
        """
        self._config = config or EntryPointConfig()

    def merge(
        self,
        glossary_results: List[GlossarySearchResult],
        direct_results: List[DirectMatchResult],
        history_results: List[HistorySearchResult],
        user_context: Optional[Dict[str, Any]] = None,
    ) -> List[MergedSearchResult]:
        """
        Merge results from all searchers.

        Args:
            glossary_results: Results from glossary search
            direct_results: Results from direct matching
            history_results: Results from history analysis
            user_context: Optional user context for personalization

        Returns:
            List of merged results with combined scoring
        """
        # Group results by entity
        entity_results: Dict[str, List[SearchResult]] = {}

        for result in glossary_results + direct_results + history_results:
            entity_id = result.entity_id
            if entity_id not in entity_results:
                entity_results[entity_id] = []
            entity_results[entity_id].append(result)

        # Calculate combined scores
        merged_results: List[MergedSearchResult] = []

        for entity_id, results in entity_results.items():
            merged = self._merge_entity_results(entity_id, results, user_context)
            merged_results.append(merged)

        # Sort by combined confidence
        merged_results.sort(key=lambda r: r.combined_confidence, reverse=True)

        # Check for disambiguation needs
        merged_results = self._check_disambiguation(merged_results)

        return merged_results[:self._config.max_merged_results]

    def _merge_entity_results(
        self,
        entity_id: str,
        results: List[SearchResult],
        user_context: Optional[Dict[str, Any]] = None,
    ) -> MergedSearchResult:
        """Merge results for a single entity."""
        # Get representative result for metadata
        primary = results[0]

        # Calculate component scores
        confidence_breakdown = {}

        # Glossary match score
        glossary_scores = [
            r.confidence for r in results
            if isinstance(r, GlossarySearchResult)
        ]
        if glossary_scores:
            confidence_breakdown["glossary_match"] = max(glossary_scores)

        # Direct match score
        direct_scores = [
            r.confidence for r in results
            if isinstance(r, DirectMatchResult)
        ]
        if direct_scores:
            confidence_breakdown["direct_match"] = max(direct_scores)

        # History/usage score
        history_results_typed = [
            r for r in results
            if isinstance(r, HistorySearchResult)
        ]
        if history_results_typed:
            confidence_breakdown["usage_frequency"] = max(
                r.user_preference_score for r in history_results_typed
            )
            # Get recency from most recent query
            most_recent = max(
                history_results_typed,
                key=lambda r: r.last_queried or datetime.min,
            )
            if most_recent.last_queried:
                days_ago = (datetime.utcnow() - most_recent.last_queried.replace(tzinfo=None)).days
                confidence_breakdown["recency"] = max(0, 1 - days_ago / 90)

        # Role preference (from user context)
        if user_context and user_context.get("role"):
            role_score = self._calculate_role_preference(
                results, user_context["role"]
            )
            confidence_breakdown["role_preference"] = role_score

        # Calculate combined confidence
        combined = self._calculate_combined_confidence(confidence_breakdown)

        return MergedSearchResult(
            entity_id=entity_id,
            entity_type=primary.entity_type,
            name=primary.name,
            combined_confidence=combined,
            confidence_breakdown=confidence_breakdown,
            source_results=results,
            properties=primary.properties,
        )

    def _calculate_role_preference(
        self,
        results: List[SearchResult],
        role: str,
    ) -> float:
        """Calculate role preference score."""
        role_domain_map = {
            "sales": ["sales", "revenue", "customers", "deals", "pipeline", "opportunities"],
            "marketing": ["marketing", "campaigns", "leads", "engagement", "conversions", "channels"],
            "finance": ["finance", "accounting", "revenue", "costs", "budgets", "journals"],
            "engineering": ["engineering", "development", "code", "systems", "infrastructure"],
            "product": ["product", "features", "users", "metrics", "engagement", "retention"],
            "support": ["support", "tickets", "customers", "satisfaction", "resolution"],
            "analytics": ["analytics", "data", "metrics", "reports", "dashboards"],
        }

        preferred_domains = set(role_domain_map.get(role.lower(), []))
        if not preferred_domains:
            return 0.5  # Neutral if role not recognized

        # Check if any result matches role domains
        for result in results:
            # Check glossary domain
            if isinstance(result, GlossarySearchResult):
                if result.domain and result.domain.lower() in preferred_domains:
                    return 0.95
                # Check if term name relates to domain
                for domain in preferred_domains:
                    if domain in result.name.lower():
                        return 0.85

            # Check table/column name
            name_lower = result.name.lower()
            for domain in preferred_domains:
                if domain in name_lower:
                    return 0.8

        return 0.5  # Neutral if no match

    def _calculate_combined_confidence(
        self,
        breakdown: Dict[str, float],
    ) -> float:
        """Calculate weighted combined confidence."""
        weights = {
            "role_preference": self._config.role_preference_weight,
            "usage_frequency": self._config.usage_frequency_weight,
            "glossary_match": self._config.confidence_score_weight * 0.5,
            "direct_match": self._config.confidence_score_weight * 0.5,
            "recency": self._config.recency_weight,
        }

        total_weight = 0.0
        weighted_sum = 0.0

        for factor, score in breakdown.items():
            weight = weights.get(factor, 0.1)
            weighted_sum += score * weight
            total_weight += weight

        if total_weight == 0:
            return 0.5

        return weighted_sum / total_weight

    def _check_disambiguation(
        self,
        results: List[MergedSearchResult],
    ) -> List[MergedSearchResult]:
        """Check if disambiguation is needed between top results."""
        if len(results) < 2:
            return results

        top = results[0]
        second = results[1]

        # Check if within disambiguation threshold
        gap = top.combined_confidence - second.combined_confidence

        if gap < 0.15 and top.combined_confidence < 0.85:
            # Mark as needing disambiguation
            top.needs_disambiguation = True
            top.disambiguation_reason = (
                f"Multiple interpretations with similar confidence "
                f"({top.combined_confidence:.2f} vs {second.combined_confidence:.2f})"
            )
            top.alternatives = results[1:4]  # Include top 3 alternatives

        return results


class HybridEntryPointSearch:
    """
    Orchestrates parallel hybrid search across all entry points.

    Runs GlossarySearcher, DirectMatcher, and HistoryAnalyzer in parallel,
    then merges results.
    """

    def __init__(
        self,
        storage: GraphStorageAdapter,
        config: Optional[EntryPointConfig] = None,
    ):
        """
        Initialize hybrid search.

        Args:
            storage: Graph storage adapter
            config: Entry point configuration
        """
        self._config = config or EntryPointConfig()
        self._glossary_searcher = GlossarySearcher(storage, self._config)
        self._direct_matcher = DirectMatcher(storage, self._config)
        self._history_analyzer = HistoryAnalyzer(storage, self._config)
        self._result_merger = ResultMerger(self._config)

    async def search(
        self,
        request: HybridSearchRequest,
    ) -> HybridSearchResponse:
        """
        Perform hybrid parallel search.

        Args:
            request: Search request

        Returns:
            Search response with merged results
        """
        start_time = time.time()

        user_context = {
            "user_id": request.user_id,
            "role": request.user_role,
        }

        # Run searches in parallel
        tasks = []
        sources_searched = []

        if self._config.enable_glossary_search:
            tasks.append(self._glossary_searcher.search(
                request.query, user_context
            ))
            sources_searched.append("glossary")

        if self._config.enable_direct_match:
            tasks.append(self._direct_matcher.search(
                request.query, user_context, entity_types=request.entity_types
            ))
            sources_searched.append("direct_match")

        if self._config.enable_history_search and request.user_id:
            tasks.append(self._history_analyzer.search(
                request.query, user_context
            ))
            sources_searched.append("history")

        # Execute parallel searches
        results = await asyncio.gather(*tasks, return_exceptions=True)

        # Separate results by type
        glossary_results: List[GlossarySearchResult] = []
        direct_results: List[DirectMatchResult] = []
        history_results: List[HistorySearchResult] = []

        for i, result in enumerate(results):
            if isinstance(result, Exception):
                # Log error but continue with other results
                continue
            if sources_searched[i] == "glossary":
                glossary_results = result
            elif sources_searched[i] == "direct_match":
                direct_results = result
            elif sources_searched[i] == "history":
                history_results = result

        # Merge results
        merged = self._result_merger.merge(
            glossary_results,
            direct_results,
            history_results,
            user_context,
        )

        # Filter by domains if specified
        if request.domains:
            merged = [
                r for r in merged
                if any(
                    sr.domain in request.domains
                    for sr in r.source_results
                    if isinstance(sr, GlossarySearchResult) and sr.domain
                )
            ]

        # Limit results
        merged = merged[:request.max_results]

        # Build response
        took_ms = int((time.time() - start_time) * 1000)

        # Check for disambiguation
        needs_disambiguation = any(r.needs_disambiguation for r in merged)
        disambiguation_candidates = []
        if needs_disambiguation and merged:
            disambiguation_candidates = [
                alt.to_dict() for alt in merged[0].alternatives
            ]

        return HybridSearchResponse(
            query=request.query,
            mode=request.mode.value,
            results=[r.to_dict() for r in merged],
            total_found=len(merged),
            sources_searched=sources_searched,
            needs_disambiguation=needs_disambiguation,
            disambiguation_candidates=disambiguation_candidates,
            took_ms=took_ms,
        )
