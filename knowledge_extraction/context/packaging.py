"""
Context packaging for NL2SQL generation.

This module implements Step 7 of the context generation process:
packaging all discovered context into a format optimized for LLM consumption.

The ContextPackager assembles:
- Business concepts and semantic mappings
- Recommended tables with column details
- Join paths between tables
- Example queries
- A formatted prompt context string
"""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from .models import (
    BusinessConcept,
    ColumnInfo,
    ColumnRole,
    ConceptType,
    ConfidenceLevel,
    ContextPackage,
    ExampleQuery,
    GlossaryTermMatch,
    IntentType,
    JoinCondition,
    JoinPath,
    MetricDefinition,
    SavedQueryInfo,
    SemanticMapping,
    TableRecommendation,
    UserContext,
)
from .subgraph import SubgraphExtractor
from .traversal import TraversalResult


@dataclass
class PackagingConfig:
    """Configuration for context packaging."""

    # Maximum tables to include
    max_tables: int = 5

    # Maximum columns per table
    max_columns_per_table: int = 30

    # Maximum example queries
    max_examples: int = 5

    # Include sample values in output
    include_sample_values: bool = True

    # Maximum sample values per column
    max_sample_values: int = 5

    # Column pruning (Phase B)
    prune_columns: bool = True           # Enable two-tier column rendering
    max_relevant_columns: int = 15       # Max relevant columns shown in full
    show_background_columns: bool = True # Show compact list of remaining

    # Include column statistics
    include_statistics: bool = True

    # Confidence threshold for warnings
    low_confidence_threshold: float = 0.6

    # Generate detailed prompt context
    detailed_prompt: bool = True


class ContextPackager:
    """
    Packages traversal results into a ContextPackage for LLM consumption.

    This is the final step in the context generation pipeline, assembling
    all discovered information into a cohesive, structured package.
    """

    def __init__(self, config: Optional[PackagingConfig] = None):
        """
        Initialize the context packager.

        Args:
            config: Packaging configuration
        """
        self._config = config or PackagingConfig()
        self._subgraph_extractor = SubgraphExtractor()

    def package(
        self,
        question: str,
        concepts: List[BusinessConcept],
        intents: List[IntentType],
        traversal_result: TraversalResult,
        example_queries: List[Dict[str, Any]],
        user_context: Optional[UserContext] = None,
    ) -> ContextPackage:
        """
        Package all context into a ContextPackage.

        Args:
            question: Original natural language question
            concepts: Extracted business concepts
            intents: Detected query intents
            traversal_result: Result from graph traversal
            example_queries: Similar example queries
            user_context: Optional user context

        Returns:
            Complete ContextPackage ready for LLM consumption
        """
        # Filter and prioritize tables
        tables = self._prioritize_tables(
            traversal_result.recommended_tables
        )

        # Process example queries
        examples = self._process_examples(example_queries)

        # Calculate overall confidence
        confidence = self._calculate_confidence(
            concepts,
            traversal_result.semantic_mappings,
            tables,
            traversal_result.join_paths,
        )

        # Generate warnings
        warnings = self._generate_warnings(
            concepts,
            traversal_result.semantic_mappings,
            tables,
            traversal_result.join_paths,
            confidence,
        )

        # Generate alternatives
        alternatives = self._generate_alternatives(
            tables,
            traversal_result.join_paths,
        )

        # Build SQL guidance
        sql_guidance = self._build_sql_guidance(
            traversal_result.metric_definitions,
            tables,
            traversal_result.glossary_matches,
        )

        # Mark relevant columns for pruning (Phase B)
        if self._config.prune_columns:
            self._mark_relevant_columns(
                tables,
                concepts,
                traversal_result.join_paths,
                traversal_result.glossary_matches,
            )

        # Extract subgraph and render graph triples (Phase C)
        subgraph = self._subgraph_extractor.extract(
            tables=tables,
            join_paths=traversal_result.join_paths,
            metric_definitions=traversal_result.metric_definitions,
            concepts=concepts,
        )
        graph_triples = self._subgraph_extractor.render_triples(subgraph)

        # Generate prompt context string
        prompt_context = self._generate_prompt_context(
            question,
            concepts,
            intents,
            traversal_result.semantic_mappings,
            tables,
            traversal_result.join_paths,
            examples,
            user_context,
            glossary_matches=traversal_result.glossary_matches,
            warnings=warnings,
            metric_definitions=traversal_result.metric_definitions,
            saved_queries=traversal_result.saved_queries,
            sql_guidance=sql_guidance,
            graph_triples=graph_triples,
        )

        # Build metadata
        metadata = {
            "traversal_time_ms": traversal_result.traversal_time_ms,
            "layers_traversed": traversal_result.layers_traversed,
            "nodes_visited": traversal_result.total_nodes_visited,
            "packaging_timestamp": datetime.now(timezone.utc).isoformat(),
        }

        # Build join paths between the final recommended tables
        final_joins = self._build_recommended_joins(tables, traversal_result.join_paths)

        return ContextPackage(
            question=question,
            confidence=confidence,
            confidence_level=ConfidenceLevel.from_score(confidence),
            business_concepts=concepts,
            semantic_mappings=traversal_result.semantic_mappings,
            recommended_tables=tables,
            join_paths=final_joins,
            example_queries=examples,
            prompt_context=prompt_context,
            user_context=user_context,
            intents=intents,
            warnings=warnings,
            alternatives=alternatives,
            metadata=metadata,
            metric_definitions=traversal_result.metric_definitions,
            saved_queries=traversal_result.saved_queries,
            sql_guidance=sql_guidance,
            subgraph=subgraph.to_dict() if subgraph.nodes else None,
        )

    def _prioritize_tables(
        self,
        tables: List[TableRecommendation],
    ) -> List[TableRecommendation]:
        """Prioritize and limit tables based on relevance."""
        if not tables:
            return []

        # Sort by relevance score descending, with table-type tiebreaking:
        # fct_/dim_/rpt_ tables preferred over int_/stg_ intermediate tables
        def _sort_key(t: TableRecommendation):
            name = (t.name or "").lower()
            # Prefer fact/dim/rpt over intermediate/staging/raw
            if name.startswith(("fct_", "fact_", "dim_", "rpt_")):
                type_bonus = 0.03
            elif name.startswith(("int_", "stg_")):
                type_bonus = -0.10
            else:
                type_bonus = -0.01
            return (t.relevance_score + type_bonus, t.usage_frequency or 0)

        sorted_tables = sorted(tables, key=_sort_key, reverse=True)

        # Limit to max tables
        limited = sorted_tables[:self._config.max_tables]

        # Drop tables whose relevance is far below the top table (noise cut)
        if len(limited) >= 2:
            top_score = limited[0].relevance_score
            limited = [
                t for t in limited
                if t.relevance_score >= top_score * 0.60
            ]

        # Score-gap cut: if there's a big relative drop between consecutive
        # tables, cut after the gap (keeps the "natural cluster" of relevant tables).
        if len(limited) >= 3:
            for i in range(1, len(limited)):
                prev_score = limited[i - 1].relevance_score
                curr_score = limited[i].relevance_score
                if prev_score > 0 and curr_score / prev_score < 0.82:
                    limited = limited[:i]
                    break

        # Relative-to-top cut: remove tables scoring <85% of the top table.
        # Catches tables that are close to each other but far from the leader.
        # Exempts dim_* tables (common bridge/dimension tables needed for joins).
        if len(limited) >= 4:
            top_score = limited[0].relevance_score
            threshold = top_score * 0.85
            limited = [
                t for t in limited
                if t.relevance_score >= threshold
                or (t.name or "").lower().startswith("dim_")
            ]

        # Limit columns per table
        for table in limited:
            if len(table.columns) > self._config.max_columns_per_table:
                # Keep most relevant columns (PKs, FKs, then by name)
                table.columns = self._prioritize_columns(
                    table.columns,
                    self._config.max_columns_per_table,
                )

            # Limit sample values
            if self._config.include_sample_values:
                for col in table.columns:
                    col.sample_values = col.sample_values[:self._config.max_sample_values]
            else:
                for col in table.columns:
                    col.sample_values = []

        return limited

    def _prioritize_columns(
        self,
        columns: List[ColumnInfo],
        max_columns: int,
    ) -> List[ColumnInfo]:
        """Prioritize columns, keeping PKs and FKs first."""
        # Separate into categories
        pks = [c for c in columns if c.is_primary_key]
        fks = [c for c in columns if c.is_foreign_key and not c.is_primary_key]
        others = [c for c in columns if not c.is_primary_key and not c.is_foreign_key]

        # Always include PKs and FKs
        result = pks + fks

        # Fill remaining slots with other columns
        remaining = max_columns - len(result)
        if remaining > 0:
            result.extend(others[:remaining])

        return result

    _GENERIC_COLUMN_NAMES = {
        "_loaded_at", "_stg_loaded_at", "_dbt_copied_at",
        "loaded_at", "updated_at", "created_at",
    }

    def _build_recommended_joins(
        self,
        tables: List[TableRecommendation],
        traversal_joins: List[JoinPath],
    ) -> List[JoinPath]:
        """Build join paths between the final recommended tables.

        Combines: (1) traversal joins that connect recommended tables,
        (2) column-name-based joins inferred directly from recommended tables.
        """
        if len(tables) < 2:
            return traversal_joins

        rec_names = {t.name.lower() for t in tables}
        rec_ids = {t.canonical_id for t in tables}

        # Keep traversal joins that connect recommended tables
        filtered = [
            jp for jp in traversal_joins
            if all(n.lower() in rec_names for n in jp.table_names)
        ]

        # Build set of already-covered pairs
        covered: set = set()
        for jp in filtered:
            if len(jp.table_names) >= 2:
                covered.add(tuple(sorted(n.lower() for n in jp.table_names[:2])))

        # Infer additional joins from shared column names
        for i, t1 in enumerate(tables):
            for t2 in tables[i + 1:]:
                pair = tuple(sorted([t1.name.lower(), t2.name.lower()]))
                if pair in covered:
                    continue

                t1_cols = {c.name.lower(): c for c in t1.columns}
                t2_cols = {c.name.lower(): c for c in t2.columns}
                shared = set(t1_cols.keys()) & set(t2_cols.keys())
                shared -= self._GENERIC_COLUMN_NAMES
                shared = {n for n in shared if n.endswith(("_id", "_key", "_code"))}

                # Date dimension heuristic: if one table is dim_dates and the
                # other has a TEMPORAL column, infer a date join
                if not shared:
                    t1_lower = t1.name.lower()
                    t2_lower = t2.name.lower()
                    date_cond = None
                    for dim_name, fact_name, dim_cols_d, fact_cols_d in [
                        (t1_lower, t2_lower, t1.columns, t2.columns),
                        (t2_lower, t1_lower, t2.columns, t1.columns),
                    ]:
                        if "dim_date" in dim_name:
                            # Find TEMPORAL column in fact table
                            temporal_col = next(
                                (c for c in fact_cols_d
                                 if c.role == ColumnRole.TEMPORAL
                                 and c.name.lower() not in self._GENERIC_COLUMN_NAMES),
                                None,
                            )
                            # Find key column in date dim
                            date_key = next(
                                (c for c in dim_cols_d
                                 if c.name.lower().endswith(("_key", "_id"))
                                 and "date" in c.name.lower()),
                                None,
                            )
                            if temporal_col and date_key:
                                date_cond = JoinCondition(
                                    left_column=temporal_col.name,
                                    right_column=date_key.name,
                                    left_column_name=temporal_col.name,
                                    right_column_name=date_key.name,
                                    join_type="INNER",
                                    confidence=0.75,
                                    source="date_dimension_convention",
                                )
                                break
                    if date_cond:
                        filtered.append(JoinPath(
                            tables=[t1.canonical_id, t2.canonical_id],
                            table_names=[t1.name, t2.name],
                            conditions=[date_cond],
                            path_confidence=0.75,
                            path_length=1,
                            recommended=True,
                        ))
                        covered.add(pair)
                        continue

                if not shared:
                    continue

                conditions = []
                for col_name in sorted(shared):
                    c1 = t1_cols[col_name]
                    c2 = t2_cols[col_name]
                    conditions.append(JoinCondition(
                        left_column=c1.name,
                        right_column=c2.name,
                        left_column_name=c1.name,
                        right_column_name=c2.name,
                        join_type="INNER",
                        confidence=0.85,
                        source="column_name_match",
                    ))

                if conditions:
                    filtered.append(JoinPath(
                        tables=[t1.canonical_id, t2.canonical_id],
                        table_names=[t1.name, t2.name],
                        conditions=conditions,
                        path_confidence=0.85,
                        path_length=1,
                        recommended=True,
                    ))
                    covered.add(pair)

        return filtered if filtered else traversal_joins

    def _process_examples(
        self,
        examples: List[Dict[str, Any]],
    ) -> List[ExampleQuery]:
        """Convert example query dicts to ExampleQuery objects."""
        result = []
        for ex in examples[:self._config.max_examples]:
            result.append(ExampleQuery(
                natural_language=ex.get("natural_language", ""),
                sql=ex.get("sql", ""),
                similarity_score=ex.get("similarity_score", 0.0),
                tables_used=ex.get("tables_used", []),
                verified=ex.get("verified", False),
                success_rate=ex.get("success_rate"),
            ))
        return result

    def _calculate_confidence(
        self,
        concepts: List[BusinessConcept],
        mappings: List[SemanticMapping],
        tables: List[TableRecommendation],
        join_paths: List[JoinPath],
    ) -> float:
        """Calculate overall confidence score for the context."""
        if not concepts:
            return 0.0

        scores = []
        weights = []

        # Concept extraction confidence (weight: 25%)
        if concepts:
            avg_concept_conf = sum(c.confidence for c in concepts) / len(concepts)
            scores.append(avg_concept_conf)
            weights.append(0.25)

        # Mapping confidence (weight: 25%)
        if mappings:
            mapped_concepts = sum(1 for m in mappings if m.column_references)
            # Exclude TEMPORAL/FILTER concepts from denominator — they don't need column mappings
            mappable = [c for c in concepts if c.type not in (ConceptType.TEMPORAL, ConceptType.FILTER)]
            denom = len(mappable) if mappable else len(concepts)
            mapping_ratio = mapped_concepts / denom if denom else 0
            avg_mapping_conf = sum(m.confidence for m in mappings) / len(mappings)
            scores.append(mapping_ratio * avg_mapping_conf)
            weights.append(0.25)
        else:
            scores.append(0.0)
            weights.append(0.25)

        # Table relevance (weight: 30%)
        if tables:
            avg_table_relevance = sum(t.relevance_score for t in tables) / len(tables)
            scores.append(avg_table_relevance)
            weights.append(0.30)
        else:
            scores.append(0.0)
            weights.append(0.30)

        # Join path confidence (weight: 20%)
        if join_paths and len(tables) > 1:
            avg_join_conf = sum(j.path_confidence for j in join_paths) / len(join_paths)
            scores.append(avg_join_conf)
            weights.append(0.20)
        elif len(tables) <= 1:
            # No joins needed, full confidence
            scores.append(1.0)
            weights.append(0.20)
        else:
            # Multiple tables but no join paths found
            scores.append(0.3)
            weights.append(0.20)

        # Weighted average
        if sum(weights) == 0:
            return 0.0

        return sum(s * w for s, w in zip(scores, weights)) / sum(weights)

    def _generate_warnings(
        self,
        concepts: List[BusinessConcept],
        mappings: List[SemanticMapping],
        tables: List[TableRecommendation],
        join_paths: List[JoinPath],
        confidence: float,
    ) -> List[str]:
        """Generate warnings about potential issues."""
        warnings = []

        # Low overall confidence
        if confidence < self._config.low_confidence_threshold:
            warnings.append(
                f"Low confidence ({confidence:.0%}). Results may be unreliable."
            )

        # Unmapped concepts
        unmapped = [
            m.concept.concept for m in mappings
            if not m.column_references
        ]
        if unmapped:
            warnings.append(
                f"Could not find columns for: {', '.join(unmapped[:3])}"
            )

        # Missing join paths
        if len(tables) > 1 and not join_paths:
            table_names = [t.name for t in tables[:3]]
            warnings.append(
                f"No join paths found between: {', '.join(table_names)}"
            )

        # Low quality tables
        low_quality = [
            t.name for t in tables
            if t.quality_score is not None and t.quality_score < 0.7
        ]
        if low_quality:
            warnings.append(
                f"Low quality tables: {', '.join(low_quality[:3])}"
            )

        # Tables with warnings
        for table in tables:
            warnings.extend(table.warnings[:2])

        return warnings[:10]  # Limit total warnings

    def _generate_alternatives(
        self,
        tables: List[TableRecommendation],
        join_paths: List[JoinPath],
    ) -> List[Dict[str, Any]]:
        """Generate alternative interpretations."""
        alternatives = []

        # Alternative join paths
        for jp in join_paths:
            if jp.alternative_paths:
                for alt in jp.alternative_paths[:2]:
                    alternatives.append({
                        "type": "join_path",
                        "description": f"Alternative path: {' -> '.join(alt.get('tables', []))}",
                        "confidence": alt.get("confidence", 0.5),
                    })

        # Similar tables that weren't selected
        # (This would need more context to implement properly)

        return alternatives[:5]

    @staticmethod
    def _build_sql_guidance(
        metric_definitions: List[MetricDefinition],
        tables: List[TableRecommendation],
        glossary_matches: Optional[List[GlossaryTermMatch]] = None,
    ) -> Dict[str, Any]:
        """Build structured SQL guidance from resolved metrics and columns."""
        guidance: Dict[str, Any] = {
            "metric_expressions": {},
            "recommended_aggregations": [],
            "recommended_filters": [],
            "business_rules": [],
            "grain_hints": [],
        }

        # metric_expressions from resolved MetricDefinition.sql_snippet
        for metric in metric_definitions:
            if metric.sql_snippet:
                guidance["metric_expressions"][metric.name] = metric.sql_snippet

        # recommended_aggregations from columns with role=MEASURE
        for table in tables:
            for col in table.columns:
                if col.role == ColumnRole.MEASURE and col.measure_agg:
                    guidance["recommended_aggregations"].append({
                        "column": f"{table.name}.{col.name}",
                        "agg": col.measure_agg.upper(),
                        "alias": f"{col.measure_agg}_{col.name}",
                    })

        # recommended_filters from table recommended_filters + metric filters
        for table in tables:
            for f in table.recommended_filters:
                guidance["recommended_filters"].append({
                    "table": table.name,
                    "condition": f,
                })
        for metric in metric_definitions:
            for f in metric.filters:
                guidance["recommended_filters"].append({
                    "metric": metric.name,
                    "condition": f,
                    "reason": f"Default filter for {metric.name}",
                })

        # business_rules from glossary term definitions containing SQL-like expressions
        if glossary_matches:
            for g in glossary_matches:
                if g.definition and g.sql_expression:
                    guidance["business_rules"].append(
                        f"{g.term_name} = {g.sql_expression}"
                    )

        # grain_hints from table descriptions containing "grain" or "one row per"
        import re
        for table in tables:
            if table.description:
                desc_lower = table.description.lower()
                if "grain" in desc_lower or "one row per" in desc_lower:
                    guidance["grain_hints"].append({
                        "table": table.name,
                        "grain": table.description,
                    })

        return guidance

    def _mark_relevant_columns(
        self,
        tables: List[TableRecommendation],
        concepts: List[BusinessConcept],
        join_paths: List[JoinPath],
        glossary_matches: Optional[List[GlossaryTermMatch]] = None,
    ) -> None:
        """
        Mark columns as relevant based on concepts, roles, and joins.

        Relevant columns get full detail in the prompt; others get compact
        name-only rendering. This reduces prompt clutter significantly.
        """
        # Build sets for fast lookup
        concept_terms: set = set()
        for c in concepts:
            term = c.concept.lower()
            concept_terms.add(term)
            # Add underscore variant only for multi-word concepts
            # (e.g., "resolution time" → "resolution_time" to match resolution_time_hours)
            if ' ' in term:
                concept_terms.add(term.replace(' ', '_'))
            for syn in c.synonyms:
                s = syn.lower()
                concept_terms.add(s)
                if ' ' in s:
                    concept_terms.add(s.replace(' ', '_'))

        join_columns: set = set()
        for jp in join_paths:
            for cond in jp.conditions:
                if cond.left_column_name:
                    name = cond.left_column_name.lower()
                    if name.endswith(("_id", "_key", "_code")):
                        join_columns.add(name)
                if cond.right_column_name:
                    name = cond.right_column_name.lower()
                    if name.endswith(("_id", "_key", "_code")):
                        join_columns.add(name)

        glossary_terms: set = set()
        if glossary_matches:
            for g in glossary_matches:
                glossary_terms.add(g.term_name.lower())

        # Audit/metadata columns that should never be marked relevant
        _AUDIT_COLUMNS = {
            "_loaded_at", "_stg_loaded_at", "_dbt_copied_at",
            "loaded_at", "updated_at", "created_at",
            "_fivetran_synced", "_fivetran_deleted",
        }

        for table in tables:
            for col in table.columns:
                col_lower = col.name.lower()

                # Skip audit/metadata columns
                if col_lower in _AUDIT_COLUMNS:
                    continue

                # Rule 1: Column name matches a concept (substring in either direction)
                # Skip structural columns (keys, IDs, types) unless they ARE the concept
                if any(term in col_lower or col_lower in term for term in concept_terms):
                    is_structural = col_lower.endswith(("_id", "_key", "_code", "_type"))
                    if not is_structural or col_lower in concept_terms:
                        col.is_relevant = True
                        continue

                # Rule 2: Column is temporal (date columns for filtering)
                if col.role == ColumnRole.TEMPORAL:
                    col.is_relevant = True
                    continue

                # Rule 3: Column is PK or FK
                if col.is_primary_key or col.is_foreign_key:
                    col.is_relevant = True
                    continue

                # Rule 4: Column is in a join condition
                if col_lower in join_columns:
                    col.is_relevant = True
                    continue

                # Rule 5: Column matches a glossary term
                if col_lower in glossary_terms:
                    col.is_relevant = True
                    continue

            # Rule 6: If no MEASURE columns were marked relevant, mark top 3
            # Prefer MEASURE columns whose names overlap with concepts.
            has_relevant_measure = any(
                c.is_relevant and c.role == ColumnRole.MEASURE
                for c in table.columns
            )
            if not has_relevant_measure:
                measure_cols = [
                    col for col in table.columns
                    if col.role == ColumnRole.MEASURE
                    and col.name.lower() not in _AUDIT_COLUMNS
                ]
                # Sort: concept-matching measures first, then by column name
                def _measure_relevance(col):
                    cl = col.name.lower()
                    if any(term in cl or cl in term for term in concept_terms):
                        return (0, len(cl))
                    return (1, len(cl))
                measure_cols.sort(key=_measure_relevance)
                for col in measure_cols[:3]:
                    col.is_relevant = True

            # Rule 7: Cap relevant columns per table to avoid over-marking
            max_relevant = 5
            relevant_cols = [c for c in table.columns if c.is_relevant]
            if len(relevant_cols) > max_relevant:
                # Priority: concept-exact > concept-multiword > join columns > PK/FK > TEMPORAL > MEASURE > rest
                # Within same priority, prefer shorter names (more specific)
                def _col_priority(col):
                    cl = col.name.lower()
                    if cl in concept_terms:
                        return (0, len(cl))
                    # Multi-word concept match gets higher priority than structural
                    _multiword = {t for t in concept_terms if '_' in t or ' ' in t}
                    if any(term in cl or cl in term for term in _multiword):
                        return (1, len(cl))
                    if cl in join_columns:
                        return (2, len(cl))
                    if col.is_primary_key or col.is_foreign_key:
                        return (3, len(cl))
                    if col.role == ColumnRole.TEMPORAL:
                        return (4, len(cl))
                    if col.role == ColumnRole.MEASURE:
                        return (5, len(cl))
                    return (6, len(cl))
                relevant_cols.sort(key=_col_priority)
                for col in relevant_cols[max_relevant:]:
                    col.is_relevant = False

    def _format_column_full(self, col: ColumnInfo) -> str:
        """Format a column with full detail including role annotation."""
        col_desc = f"- {col.name} ({col.data_type})"

        # Role annotations (skip ATTRIBUTE — it's the default)
        role = col.role
        if role == ColumnRole.MEASURE and col.measure_agg:
            col_desc += f" [MEASURE: {col.measure_agg.upper()}]"
        elif role == ColumnRole.TEMPORAL:
            col_desc += " [TEMPORAL]"
        elif role == ColumnRole.KEY:
            col_desc += " [KEY]"
        elif role == ColumnRole.DIMENSION:
            col_desc += " [DIMENSION]"
        elif col.is_primary_key:
            col_desc += " [PK]"
        elif col.is_foreign_key:
            col_desc += " [FK]"

        if col.description:
            col_desc += f" — {col.description}"

        return col_desc

    def _generate_prompt_context(
        self,
        question: str,
        concepts: List[BusinessConcept],
        intents: List[IntentType],
        mappings: List[SemanticMapping],
        tables: List[TableRecommendation],
        join_paths: List[JoinPath],
        examples: List[ExampleQuery],
        user_context: Optional[UserContext],
        glossary_matches: Optional[List[GlossaryTermMatch]] = None,
        warnings: Optional[List[str]] = None,
        metric_definitions: Optional[List[MetricDefinition]] = None,
        saved_queries: Optional[List[SavedQueryInfo]] = None,
        sql_guidance: Optional[Dict[str, Any]] = None,
        graph_triples: Optional[str] = None,
    ) -> str:
        """Generate a formatted prompt context string for LLMs."""
        sections = []

        # Question section
        sections.append(f"# Question\n{question}")

        # Intent section
        if intents:
            intent_str = ", ".join(i.value for i in intents)
            sections.append(f"# Detected Intents\n{intent_str}")

        # User context section
        if user_context:
            user_lines = []
            if user_context.role:
                user_lines.append(f"Role: {user_context.role}")
            if user_context.department:
                user_lines.append(f"Department: {user_context.department}")
            if user_context.implicit_filters:
                filters = ", ".join(
                    f"{k}={v}" for k, v in user_context.implicit_filters.items()
                )
                user_lines.append(f"Implicit Filters: {filters}")
            if user_lines:
                sections.append("# User Context\n" + "\n".join(user_lines))

        # Business concepts section
        if concepts:
            concept_lines = []
            for c in concepts:
                concept_lines.append(
                    f"- {c.concept} ({c.type.value}): \"{c.original_text}\""
                )
            sections.append("# Business Concepts\n" + "\n".join(concept_lines))

        # Semantic mappings section
        if mappings:
            mapping_lines = []
            for m in mappings:
                if m.glossary_term:
                    mapping_lines.append(
                        f"- {m.concept.concept} -> {m.glossary_term.term_name}: "
                        f"{m.glossary_term.definition[:100]}..."
                        if len(m.glossary_term.definition) > 100
                        else f"- {m.concept.concept} -> {m.glossary_term.term_name}: "
                             f"{m.glossary_term.definition}"
                    )
                    if m.sql_expression:
                        mapping_lines.append(f"  SQL: {m.sql_expression}")
            if mapping_lines:
                sections.append("# Semantic Mappings\n" + "\n".join(mapping_lines))

        # Glossary terms section
        if glossary_matches:
            glossary_lines = []
            for g in glossary_matches:
                line = f"- {g.term_name}"
                if g.definition:
                    line += f": {g.definition}"
                if hasattr(g, 'sql_expression') and g.sql_expression:
                    line += f" (SQL: {g.sql_expression})"
                glossary_lines.append(line)
            if glossary_lines:
                sections.append("# Glossary Terms\n" + "\n".join(glossary_lines))

        # Metric Definitions section
        if metric_definitions:
            metric_lines = []
            for md in metric_definitions:
                metric_lines.append(f"## {md.name} ({md.metric_type} metric)")
                if md.description:
                    metric_lines.append(f"Description: {md.description}")
                if md.sql_snippet:
                    metric_lines.append(f"SQL: {md.sql_snippet}")
                if md.dimensions:
                    metric_lines.append(f"Valid dimensions: {', '.join(md.dimensions)}")
                if md.filters:
                    metric_lines.append(f"Default filter: {'; '.join(md.filters)}")
                if md.expression:
                    metric_lines.append(f"Expression: {md.expression}")
            if metric_lines:
                sections.append("# Metric Definitions\n" + "\n".join(metric_lines))

        # Schema Graph section (Phase C — before tables)
        if graph_triples:
            sections.append(f"# Schema Graph\n{graph_triples}")

        # Tables section
        if tables:
            table_sections = []
            for t in tables:
                # Use fully qualified name (canonical_id) so LLMs generate
                # valid BigQuery SQL with `project.dataset.table` references.
                fqn = t.canonical_id if t.canonical_id and "." in t.canonical_id else t.name
                table_lines = [f"## {t.name} (`{fqn}`)"]
                if t.description:
                    table_lines.append(f"Description: {t.description}")
                table_lines.append(f"Relevance: {t.relevance_score:.0%} ({t.relevance_reason})")

                if t.quality_score is not None:
                    table_lines.append(f"Quality: {t.quality_score:.0%}")
                if t.usage_frequency:
                    table_lines.append(f"Usage frequency: {t.usage_frequency}")
                if hasattr(t, 'discovery_source') and t.discovery_source:
                    ds = t.discovery_source.value if hasattr(t.discovery_source, 'value') else str(t.discovery_source)
                    table_lines.append(f"Discovered via: {ds}")

                if t.row_count:
                    table_lines.append(f"Rows: {t.row_count:,}")

                # Columns — two-tier rendering when pruning is enabled
                if self._config.prune_columns:
                    relevant = [c for c in t.columns if c.is_relevant]
                    background = [c for c in t.columns if not c.is_relevant]

                    # Cap relevant columns
                    relevant = relevant[:self._config.max_relevant_columns]

                    if relevant:
                        table_lines.append("\nColumns:")
                        for col in relevant:
                            table_lines.append(self._format_column_full(col))
                            if self._config.include_sample_values and col.sample_values:
                                samples = ", ".join(str(v) for v in col.sample_values[:3])
                                table_lines.append(f"  Examples: {samples}")

                    if background and self._config.show_background_columns:
                        names = ", ".join(f"{c.name} ({c.data_type})" for c in background)
                        table_lines.append(f"\nOther columns: {names}")
                else:
                    # Legacy: show all columns in full detail
                    table_lines.append("\nColumns:")
                    for col in t.columns:
                        table_lines.append(self._format_column_full(col))
                        if self._config.include_sample_values and col.sample_values:
                            samples = ", ".join(str(v) for v in col.sample_values[:3])
                            table_lines.append(f"  Examples: {samples}")

                table_sections.append("\n".join(table_lines))

            sections.append("# Available Tables\n" + "\n\n".join(table_sections))

        # Join paths section
        if join_paths:
            join_lines = []
            for jp in join_paths:
                path_str = " <-> ".join(jp.table_names)
                join_lines.append(f"## {path_str}")
                join_lines.append(f"Confidence: {jp.path_confidence:.0%}")

                for cond in jp.conditions:
                    join_lines.append(
                        f"- {cond.join_type} JOIN ON {cond.to_sql()}"
                    )

            sections.append("# Join Paths\n" + "\n".join(join_lines))

        # SQL Generation Guidance section
        if sql_guidance:
            guidance_lines = []

            # Aggregations
            metric_exprs = sql_guidance.get("metric_expressions", {})
            if metric_exprs:
                guidance_lines.append("## Aggregations")
                for name, expr in metric_exprs.items():
                    guidance_lines.append(f"- For \"{name}\": use {expr}")

            # Business rules
            rules = sql_guidance.get("business_rules", [])
            if rules:
                guidance_lines.append("## Business Rules")
                for rule in rules:
                    guidance_lines.append(f"- {rule}")

            # Recommended filters
            rec_filters = sql_guidance.get("recommended_filters", [])
            if rec_filters:
                guidance_lines.append("## Filters")
                for f in rec_filters:
                    table_or_metric = f.get("table") or f.get("metric", "")
                    reason = f.get("reason", "")
                    line = f"- {table_or_metric}: {f.get('condition', '')}"
                    if reason:
                        line += f" ({reason})"
                    guidance_lines.append(line)

            # Grain hints
            grains = sql_guidance.get("grain_hints", [])
            if grains:
                guidance_lines.append("## Table Grain")
                for g in grains:
                    guidance_lines.append(f"- {g['table']}: {g['grain']}")

            if guidance_lines:
                sections.append("# SQL Generation Guidance\n" + "\n".join(guidance_lines))

        # Warnings section
        if warnings:
            sections.append("# Warnings\n" + "\n".join(f"- {w}" for w in warnings))

        # Example queries section
        if examples:
            example_lines = []
            for i, ex in enumerate(examples, 1):
                example_lines.append(f"## Example {i}")
                example_lines.append(f"Question: {ex.natural_language}")
                example_lines.append(f"```sql\n{ex.sql}\n```")
                if ex.verified:
                    example_lines.append("(Verified)")

            sections.append("# Similar Queries\n" + "\n\n".join(example_lines))

        # Saved Query Templates section
        if saved_queries:
            sq_lines = []
            for sq in saved_queries:
                sq_lines.append(f"## {sq.name}")
                if sq.description:
                    sq_lines.append(f"Description: {sq.description}")
                if sq.metrics:
                    sq_lines.append(f"Metrics: {', '.join(sq.metrics)}")
                if sq.group_by:
                    sq_lines.append(f"Group by: {', '.join(sq.group_by)}")
                if sq.where:
                    sq_lines.append(f"Filter: {'; '.join(sq.where)}")
            if sq_lines:
                sections.append("# Query Templates\n" + "\n".join(sq_lines))

        # SQL rules section — always present to ensure correct table references
        rules = [
            "# SQL Rules",
            "- ALWAYS use fully qualified table names in backticks: `project.dataset.table`",
            "- Use the exact table references shown in parentheses in the Available Tables section above",
            "- Never use bare table names like `dim_customers` — always qualify with dataset",
        ]
        sections.append("\n".join(rules))

        return "\n\n".join(sections)


class PromptFormatter:
    """
    Formats context packages for specific LLM providers.

    Base class for provider-specific formatters.
    """

    def format(self, context: ContextPackage) -> Dict[str, Any]:
        """
        Format context package for LLM consumption.

        Args:
            context: The context package to format

        Returns:
            Formatted output dict
        """
        return {
            "prompt": context.prompt_context,
            "metadata": {
                "confidence": context.confidence,
                "confidence_level": context.confidence_level.value,
                "warnings": context.warnings,
                "tables": [t.name for t in context.recommended_tables],
            },
        }

    def format_schema_only(self, context: ContextPackage) -> Dict[str, Any]:
        """
        Format just the schema information.

        Args:
            context: The context package

        Returns:
            Schema-focused output dict
        """
        tables = []
        for t in context.recommended_tables:
            tables.append({
                "name": t.name,
                "description": t.description,
                "columns": [
                    {
                        "name": c.name,
                        "type": c.data_type,
                        "description": c.description,
                        "is_pk": c.is_primary_key,
                        "is_fk": c.is_foreign_key,
                    }
                    for c in t.columns
                ],
            })

        return {"tables": tables}

    def format_for_sql_generation(self, context: ContextPackage) -> str:
        """
        Format context specifically for SQL generation prompts.

        Args:
            context: The context package

        Returns:
            Formatted prompt string
        """
        parts = [
            "Given the following database schema and context, "
            "generate a SQL query to answer the question.\n",
        ]

        # Add question
        parts.append(f"Question: {context.question}\n")

        # Add schema
        parts.append("Schema:")
        for table in context.recommended_tables:
            cols = ", ".join(
                f"{c.name} {c.data_type}" for c in table.columns
            )
            parts.append(f"  {table.name}({cols})")

        # Add join hints
        if context.join_paths:
            parts.append("\nJoin Hints:")
            for jp in context.join_paths:
                for cond in jp.conditions:
                    parts.append(f"  {cond.to_sql()}")

        # Add business context
        if context.semantic_mappings:
            parts.append("\nBusiness Context:")
            for m in context.semantic_mappings:
                if m.sql_expression:
                    parts.append(
                        f"  {m.concept.concept}: {m.sql_expression}"
                    )

        # Add examples
        if context.example_queries:
            parts.append("\nSimilar Queries:")
            for ex in context.example_queries[:2]:
                parts.append(f"  Q: {ex.natural_language}")
                parts.append(f"  A: {ex.sql}")

        parts.append("\nGenerate SQL:")

        return "\n".join(parts)
