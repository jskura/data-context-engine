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

import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Type

from ..core.storage_adapter import GraphStorageAdapter
from ..pathfinder import PathDiscoveryEngine
from ..layers import LayerClassifier
from ..personalization import RoleScorer, RoleType

from .models import (
    ContextPackage,
    ContextGenerateRequest,
    ContextGenerateResponse,
    UserContext,
)
from .extraction import ConceptExtractor, KeywordExtractor
from .traversal import GraphTraverser, TraversalConfig, ExampleQueryFinder
from .packaging import ContextPackager, PackagingConfig, PromptFormatter


@dataclass
class ContextGeneratorConfig:
    """Configuration for the context generator."""

    # Traversal settings
    traversal_config: TraversalConfig = field(default_factory=TraversalConfig)

    # Packaging settings
    packaging_config: PackagingConfig = field(default_factory=PackagingConfig)

    # Enable caching
    enable_caching: bool = True

    # Cache TTL in seconds
    cache_ttl_seconds: int = 3600

    # Maximum processing time in seconds
    max_processing_time: float = 30.0

    # Default output format
    default_output_format: str = "standard"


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
    ):
        """
        Initialize the context generator.

        Args:
            storage: Graph storage adapter for database queries
            pathfinder: Path discovery engine for join paths
            layer_classifier: Classifier for entity layers
            config: Generator configuration
        """
        self._storage = storage
        self._pathfinder = pathfinder
        self._layer_classifier = layer_classifier or LayerClassifier()
        self._config = config or ContextGeneratorConfig()

        # Initialize components
        self._concept_extractor = ConceptExtractor()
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
        cache_key = self._make_cache_key(question, user_context)
        if self._config.enable_caching and cache_key in self._cache:
            return self._cache[cache_key]

        # Parse user context
        parsed_user_context = None
        if user_context:
            parsed_user_context = UserContext.from_dict(user_context)

        # Step 1: Extract business concepts from the question
        concepts = await self._concept_extractor.extract(question)

        # Also detect intents
        intents = self._concept_extractor.detect_intents(question)

        # Steps 2-6: Traverse the graph
        traversal_result = await self._traverser.traverse(
            concepts=concepts,
            user_context=user_context,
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

        # Cache result
        if self._config.enable_caching:
            self._cache[cache_key] = context

        return context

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
        MATCH (g:GlossaryTerm)
        WHERE toLower(g.name) = toLower($term)
           OR toLower(g.display_name) = toLower($term)
        OPTIONAL MATCH (g)-[:HAS_SYNONYM]->(s:Synonym)
        OPTIONAL MATCH (g)-[:RELATED_TO]->(r:GlossaryTerm)
        OPTIONAL MATCH (g)-[:MAPS_TO]->(c:Column)
        RETURN g.canonical_id as id,
               g.name as name,
               g.definition as definition,
               g.sql_expression as sql_expression,
               g.category as category,
               collect(DISTINCT s.name) as synonyms,
               collect(DISTINCT {id: r.canonical_id, name: r.name}) as related,
               collect(DISTINCT {id: c.canonical_id, name: c.name, table: c.table_name}) as columns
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
            MATCH (t:Table)
            WHERE t.name IN $tables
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
    ) -> str:
        """Create a cache key from question and context."""
        import hashlib

        key_parts = [question.lower().strip()]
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
