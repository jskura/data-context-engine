"""
Model Chat Service - Main orchestration for Talk to My Data Model (Phase 19)

Orchestrates metadata exploration conversations:
1. Parse question to determine intent
2. Execute graph traversal
3. Format response with citations
4. Generate follow-up suggestions
5. Handle Phase 17 handoff

Design Principles (from TDD):
- Graph is truth: All information comes from the knowledge graph
- Visual by default: AUTO render graph visualizations
- Full transparency: Always cite sources, show confidence
- Unified with Phase 17: Shared conversation history
"""

import asyncio
import logging
import time
from datetime import datetime
from typing import Optional, List, Dict, Any, AsyncIterator

from .models import (
    ModelIntent,
    ModelMessageRole,
    ModelMessageType,
    ModelMessage,
    ModelChatRequest,
    ModelChatResponse,
    ModelStreamChunk,
    ModelStreamChunkType,
    GraphResult,
    GraphVisualization,
    EntityDetails,
    EntityType,
    ParsedIntent,
    ModelClarification,
    ModelClarificationOption,
)
from .parser import QuestionParser
from .traverser import GraphTraverser
from .formatter import ResponseFormatter
from .learning import get_model_learning_manager, ModelLearningManager, FeedbackType

logger = logging.getLogger(__name__)


# =============================================================================
# Model Chat Service
# =============================================================================

class ModelChatService:
    """
    Service for metadata exploration conversations.

    Handles:
    - Question parsing and intent detection
    - Graph traversal execution
    - Response formatting with citations
    - Conversation context (unified with Phase 17)
    - Phase 17 handoff suggestions
    """

    _instance = None

    def __new__(cls, *args, **kwargs):
        """Singleton pattern for service instance."""
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance

    def __init__(self, storage=None):
        """
        Initialize service.

        Args:
            storage: AsyncNeo4jAdapter instance (optional, can set later)
        """
        if self._initialized:
            return

        self._storage = storage
        self._parser = QuestionParser()
        self._traverser = None
        self._formatter = ResponseFormatter()
        self._learning: Optional[ModelLearningManager] = None
        self._graph_client = None  # GraphAPIClient — set during initialize()
        self._logger = logger
        self._initialized = True

    async def initialize(self, storage=None):
        """
        Initialize async components.

        Args:
            storage: AsyncNeo4jAdapter instance
        """
        if storage:
            self._storage = storage

        if self._storage:
            self._traverser = GraphTraverser(self._storage)
            self._logger.info("ModelChatService initialized with storage")
        else:
            self._logger.warning("ModelChatService initialized without storage")

        # Wire in Graph API client for multi-tier entity resolution
        try:
            from ..api.dependencies import get_graph_api_client
            self._graph_client = get_graph_api_client()
            await self._graph_client._ensure_client()
            self._logger.info("ModelChatService: Graph API client connected")
        except Exception as e:
            self._logger.warning(f"ModelChatService: Graph API client unavailable ({e})")

        # Initialize learning manager
        self._learning = get_model_learning_manager()
        await self._learning.initialize(self._storage)

    # =========================================================================
    # Main Entry Points
    # =========================================================================

    async def process_message(
        self,
        request: ModelChatRequest
    ) -> ModelChatResponse:
        """
        Process a model exploration message (blocking).

        Args:
            request: The chat request

        Returns:
            ModelChatResponse with formatted message
        """
        start_time = time.time()

        try:
            # Parse question
            intent = self._parser.parse(
                request.message,
                []  # TODO: Load conversation context
            )

            self._logger.info(
                f"Parsed intent: {intent.intent.value}",
                extra={"confidence": intent.confidence, "entities": len(intent.entities)}
            )

            # Execute graph traversal
            graph_result = await self._execute_traversal(intent, request)

            # Check if clarification is needed (multiple entities matched)
            if graph_result.needs_clarification and graph_result.clarification:
                # Return clarification response instead of proceeding
                return self._create_clarification_response(
                    request, graph_result.clarification, intent
                )

            # Format response
            content, technical, suggestions, related = self._formatter.format_response(
                intent, graph_result, request.user_role
            )

            # Build message
            message = ModelMessage(
                role=ModelMessageRole.ASSISTANT,
                type=self._get_message_type(intent, graph_result),
                content=content,
                technical_details=technical if request.detail_level == "full" else None,
                graph_result=graph_result,
                suggestions=suggestions,
                related_insights=related,
                processing_time_ms=int((time.time() - start_time) * 1000)
            )

            # Check for Phase 17 handoff opportunity
            can_query, phase17_context = self._check_phase17_handoff(intent, graph_result)

            return ModelChatResponse(
                conversation_id=request.conversation_id or self._generate_conversation_id(),
                message=message,
                can_query_data=can_query,
                phase17_context=phase17_context
            )

        except Exception as e:
            self._logger.error(f"Error processing message: {e}", exc_info=True)
            return self._create_error_response(request, str(e))

    async def process_message_stream(
        self,
        request: ModelChatRequest
    ) -> AsyncIterator[ModelStreamChunk]:
        """
        Process a model exploration message with streaming.

        Args:
            request: The chat request

        Yields:
            ModelStreamChunk for real-time updates
        """
        start_time = time.time()

        try:
            # Emit thinking status
            yield ModelStreamChunk(
                type=ModelStreamChunkType.THINKING,
                content="Analyzing your question..."
            )

            # Parse question
            intent = self._parser.parse(request.message, [])

            yield ModelStreamChunk(
                type=ModelStreamChunkType.THINKING,
                content=f"Looking for {intent.intent.value.replace('_', ' ')}...",
                progress=0.2
            )

            # Execute traversal with progress updates
            graph_result = await self._execute_traversal(intent, request)

            yield ModelStreamChunk(
                type=ModelStreamChunkType.TRAVERSING,
                content=f"Found {graph_result.entity_count} results...",
                nodes_found=graph_result.entity_count,
                progress=0.6
            )

            # Send graph visualization update
            if graph_result.visualization.nodes:
                yield ModelStreamChunk(
                    type=ModelStreamChunkType.GRAPH_UPDATE,
                    partial_graph=graph_result.visualization,
                    progress=0.8
                )

            # Format final response
            content, technical, suggestions, related = self._formatter.format_response(
                intent, graph_result, request.user_role
            )

            # Build final message
            message = ModelMessage(
                role=ModelMessageRole.ASSISTANT,
                type=self._get_message_type(intent, graph_result),
                content=content,
                technical_details=technical if request.detail_level == "full" else None,
                graph_result=graph_result,
                suggestions=suggestions,
                related_insights=related,
                processing_time_ms=int((time.time() - start_time) * 1000)
            )

            # Emit done
            yield ModelStreamChunk(
                type=ModelStreamChunkType.DONE,
                content="Complete",
                message_id=message.id,
                progress=1.0
            )

        except Exception as e:
            self._logger.error(f"Streaming error: {e}", exc_info=True)
            yield ModelStreamChunk(
                type=ModelStreamChunkType.ERROR,
                content=f"Error: {str(e)}"
            )

    # =========================================================================
    # Graph Traversal Execution
    # =========================================================================

    async def _execute_traversal(
        self,
        intent: ParsedIntent,
        request: ModelChatRequest
    ) -> GraphResult:
        """
        Execute the appropriate graph traversal based on intent.

        Args:
            intent: Parsed intent with entities
            request: Original request

        Returns:
            GraphResult with entities and visualization
        """
        if not self._traverser:
            self._logger.error("Traverser not initialized")
            return GraphResult(intent=intent.intent)

        # Route to appropriate traversal method
        selected_entity_id = request.clarification_response or None

        if intent.intent == ModelIntent.SCHEMA_DISCOVERY:
            return await self._execute_schema_discovery(intent)

        elif intent.intent == ModelIntent.LINEAGE_QUERY:
            return await self._execute_lineage_query(intent, selected_entity_id=selected_entity_id)

        elif intent.intent == ModelIntent.RELATIONSHIP_QUERY:
            return await self._execute_relationship_query(intent, selected_entity_id=selected_entity_id)

        elif intent.intent == ModelIntent.COMPARISON:
            return await self._execute_comparison(intent)

        elif intent.intent == ModelIntent.PATH_FINDING:
            return await self._execute_path_finding(intent, selected_entity_id=selected_entity_id)

        elif intent.intent == ModelIntent.IMPACT_ANALYSIS:
            return await self._execute_impact_analysis(intent, selected_entity_id=selected_entity_id)

        elif intent.intent == ModelIntent.DEFINITION_LOOKUP:
            return await self._execute_definition_lookup(intent)

        elif intent.intent == ModelIntent.GRAPH_STATS:
            return await self._execute_stats_query()

        elif intent.intent == ModelIntent.NEGATION:
            return await self._execute_negation_query(intent)

        elif intent.intent == ModelIntent.COLUMN_CONTEXT:
            return await self._execute_column_context(intent)

        elif intent.intent == ModelIntent.OWNER_LOOKUP:
            return await self._execute_owner_lookup(intent)

        else:
            # Default to schema discovery
            return await self._execute_schema_discovery(intent)

    async def _execute_schema_discovery(self, intent: ParsedIntent) -> GraphResult:
        """Execute schema discovery query."""
        # Get search term from entities or original question
        search_term = ""
        entity_type = None

        if intent.entities:
            search_term = intent.entities[0].name
            entity_type = intent.entities[0].type

        if not search_term:
            # Extract key terms from question
            search_term = self._extract_search_term(intent.original_question)

        entities, total, has_more = await self._traverser.find_entities(
            search_term=search_term,
            entity_type=entity_type,
            limit=20
        )

        # Build visualization from entities
        visualization = self._build_entity_visualization(entities)

        # Get popular questions for first entity
        popular = []
        if entities:
            from .formatter import POPULAR_QUESTIONS_BY_TYPE
            popular = POPULAR_QUESTIONS_BY_TYPE.get(entities[0].type, [])[:3]

        return GraphResult(
            intent=intent.intent,
            entities=entities,
            entity_count=total,
            has_more=has_more,
            total_count=total,
            visualization=visualization,
            popular_questions=popular
        )

    async def _execute_lineage_query(self, intent: ParsedIntent, selected_entity_id: Optional[str] = None) -> GraphResult:
        """Execute lineage traversal."""
        if not intent.entities:
            return GraphResult(intent=intent.intent)

        entity_ref = intent.entities[0]

        # Try to resolve entity with disambiguation check
        entity, clarification = await self._resolve_entity_with_disambiguation(
            entity_ref.name, intent, selected_entity_id=selected_entity_id
        )

        if not entity:
            # Try direct ID lookup as fallback
            entity = await self._traverser.get_entity_by_id(entity_ref.name)

        if not entity:
            return GraphResult(intent=intent.intent)

        # Get lineage
        direction = intent.lineage_direction or "upstream"
        lineage = await self._traverser.get_lineage(
            entity.id,
            direction=direction
        )

        result = GraphResult(
            intent=intent.intent,
            entities=[entity],
            entity_count=1,
            lineage=lineage,
            visualization=lineage.visualization or GraphVisualization()
        )

        # Include clarification if entity was ambiguous
        if clarification:
            result.clarification = clarification
            result.needs_clarification = True

        return result

    async def _execute_relationship_query(self, intent: ParsedIntent, selected_entity_id: Optional[str] = None) -> GraphResult:
        """Execute relationship discovery."""
        if not intent.entities:
            return GraphResult(intent=intent.intent)

        entity_ref = intent.entities[0]

        # Resolve with disambiguation
        entity, clarification = await self._resolve_entity_with_disambiguation(
            entity_ref.name, intent, selected_entity_id=selected_entity_id
        )

        if not entity:
            return GraphResult(intent=intent.intent)

        relationships, visualization = await self._traverser.get_relationships(entity.id)

        # Convert relationships to entity details for response
        related_entities = []
        for rel in relationships:
            related_entities.append(EntityDetails(
                id=rel["entity_id"],
                name=rel["entity_name"],
                type=entity_ref.type
            ))

        result = GraphResult(
            intent=intent.intent,
            entities=related_entities,
            entity_count=len(related_entities),
            visualization=visualization
        )

        # Include clarification if entity was ambiguous
        if clarification:
            result.clarification = clarification
            result.needs_clarification = True

        return result

    async def _execute_comparison(self, intent: ParsedIntent) -> GraphResult:
        """Execute entity comparison with column-level details."""
        if not intent.compare_entity_a or not intent.compare_entity_b:
            return GraphResult(intent=intent.intent)

        entity_a = await self._traverser.get_entity_by_name(intent.compare_entity_a)
        if not entity_a:
            results, _, _ = await self._traverser.find_entities(
                search_term=intent.compare_entity_a, entity_type=None, limit=1
            )
            entity_a = results[0] if results else None

        entity_b = await self._traverser.get_entity_by_name(intent.compare_entity_b)
        if not entity_b:
            results, _, _ = await self._traverser.find_entities(
                search_term=intent.compare_entity_b, entity_type=None, limit=1
            )
            entity_b = results[0] if results else None

        if not entity_a or not entity_b:
            return GraphResult(intent=intent.intent)

        from .models import ComparisonResult

        # Build comparison
        differences = []
        similarities = []

        # Compare basic properties
        if entity_a.type != entity_b.type:
            differences.append({
                "aspect": "Type",
                "a_value": entity_a.type.value,
                "b_value": entity_b.type.value
            })
        else:
            similarities.append(f"Same type: {entity_a.type.value}")

        if entity_a.dataset != entity_b.dataset:
            differences.append({
                "aspect": "Dataset",
                "a_value": entity_a.dataset or "N/A",
                "b_value": entity_b.dataset or "N/A"
            })

        if entity_a.owner != entity_b.owner:
            differences.append({
                "aspect": "Owner",
                "a_value": entity_a.owner or "N/A",
                "b_value": entity_b.owner or "N/A"
            })

        # Get column-level comparison for tables
        detailed_comparison = await self._traverser.compare_entities_detailed(
            entity_a.id, entity_b.id
        )

        col_comp = detailed_comparison.get("column_comparison", {})

        # Add column differences
        if col_comp.get("a_column_count", 0) != col_comp.get("b_column_count", 0):
            differences.append({
                "aspect": "Column Count",
                "a_value": col_comp.get("a_column_count", 0),
                "b_value": col_comp.get("b_column_count", 0)
            })

        if col_comp.get("only_in_a"):
            differences.append({
                "aspect": "Columns only in A",
                "a_value": ", ".join(col_comp["only_in_a"][:5]),
                "b_value": "-"
            })

        if col_comp.get("only_in_b"):
            differences.append({
                "aspect": "Columns only in B",
                "a_value": "-",
                "b_value": ", ".join(col_comp["only_in_b"][:5])
            })

        if col_comp.get("type_differences"):
            for td in col_comp["type_differences"][:3]:
                differences.append({
                    "aspect": f"Column type: {td['column']}",
                    "a_value": td["a_type"],
                    "b_value": td["b_type"]
                })

        # Add structural similarity if available
        similarity = detailed_comparison.get("structural_similarity", 0)
        if similarity > 0.8:
            similarities.append(f"Structural similarity: {similarity:.0%}")
        elif col_comp.get("common_count", 0) > 0:
            similarities.append(f"{col_comp['common_count']} columns in common")

        # Build summary
        summary_parts = [f"Comparing {entity_a.name} and {entity_b.name}"]
        if col_comp.get("a_column_count"):
            summary_parts.append(f"{entity_a.name} has {col_comp['a_column_count']} columns")
        if col_comp.get("b_column_count"):
            summary_parts.append(f"{entity_b.name} has {col_comp['b_column_count']} columns")

        comparison = ComparisonResult(
            entity_a=entity_a,
            entity_b=entity_b,
            differences=differences,
            similarities=similarities,
            summary=". ".join(summary_parts)
        )

        return GraphResult(
            intent=intent.intent,
            entities=[entity_a, entity_b],
            entity_count=2,
            comparison=comparison
        )

    async def _execute_path_finding(self, intent: ParsedIntent, selected_entity_id: Optional[str] = None) -> GraphResult:
        """Execute path finding between entities."""
        if not intent.compare_entity_a or not intent.compare_entity_b:
            return GraphResult(intent=intent.intent)

        entity_a = await self._traverser.get_entity_by_name(intent.compare_entity_a)
        entity_b = await self._traverser.get_entity_by_name(intent.compare_entity_b)

        if not entity_a or not entity_b:
            return GraphResult(intent=intent.intent)

        paths = await self._traverser.find_paths(entity_a.id, entity_b.id)

        return GraphResult(
            intent=intent.intent,
            entities=[entity_a, entity_b],
            entity_count=2,
            paths=paths
        )

    async def _execute_impact_analysis(self, intent: ParsedIntent, selected_entity_id: Optional[str] = None) -> GraphResult:
        """
        Execute impact analysis (downstream dependents) with governance info.

        Per TDD Section 2.2.5:
        - Downstream dependency discovery (from graph)
        - Ownership information
        - Governance tags (PII, retention, compliance)
        - Change impact assessment
        """
        if not intent.entities:
            return GraphResult(intent=intent.intent)

        entity_ref = intent.entities[0]

        # Resolve with disambiguation
        entity, clarification = await self._resolve_entity_with_disambiguation(
            entity_ref.name, intent, selected_entity_id=selected_entity_id
        )

        if not entity:
            return GraphResult(intent=intent.intent)

        # For columns, also check parent table's downstream dependencies
        # since changing a column impacts everything downstream of the table too
        target_ids = [entity.id]
        entity_type_str = str(entity.type).lower() if entity.type else ""
        self._logger.info(f"Impact analysis: entity={entity.id}, type={entity_type_str}")
        if "column" in entity_type_str:
            parent_tables = await self._traverser.get_parent_entities(entity.id)
            self._logger.info(f"Impact analysis: parent tables={parent_tables}")
            target_ids.extend(parent_tables)

        # Get downstream dependents for all target entities (column + parent tables)
        # DEPENDS_ON points upstream (A depends on B), so incoming DEPENDS_ON = downstream dependents.
        # We use direction="upstream" to follow incoming edges, and exclude structural relationships.
        lineage_results = await asyncio.gather(*(
            self._traverser.get_lineage(
                target_id,
                direction="upstream",
                exclude_rel_types=["HAS_COLUMN", "CONTAINS", "HAS_ASPECT", "SAME_AS"],
            )
            for target_id in target_ids
        ))
        all_steps = []
        all_viz = None
        for lineage in lineage_results:
            all_steps.extend(lineage.steps)
            if lineage.visualization and lineage.visualization.node_count > 0:
                all_viz = lineage.visualization

        # Convert lineage steps to entity list (deduplicated)
        dependent_entities = []
        entity_ids = []
        seen_ids = {entity.id} | set(target_ids)
        for step in all_steps:
            if step.entity_id and step.entity_id not in seen_ids:
                seen_ids.add(step.entity_id)
                entity_ids.append(step.entity_id)
                dependent_entities.append(EntityDetails(
                    id=step.entity_id,
                    name=step.entity_name,
                    type=step.entity_type
                ))

        # Get governance info for all downstream entities
        # Per TDD: "Governance tags (PII, retention, compliance)"
        if entity_ids:
            governance_info = await self._traverser.get_governance_info(entity_ids)

            # Enrich entities with governance data
            for ent in dependent_entities:
                gov = governance_info.get(ent.id, {})
                ent.tags = gov.get("tags", [])
                ent.owner = gov.get("owner")

        # Also get governance info for the source entity
        source_gov = await self._traverser.get_governance_info([entity.id])
        source_gov_info = source_gov.get(entity.id, {})
        entity.tags = source_gov_info.get("tags", [])
        entity.owner = source_gov_info.get("owner")

        # Build impact assessment
        # Count affected entities by type
        from collections import Counter
        type_counts = Counter(e.type.value if hasattr(e.type, 'value') else str(e.type)
                              for e in dependent_entities)

        # Count entities with governance tags
        pii_count = sum(1 for e in dependent_entities if "PII" in e.tags)
        sensitive_count = sum(1 for e in dependent_entities
                              if any(t in e.tags for t in ["sensitive", "SENSITIVE", "confidential"]))

        # Build citations for governance
        from .models import Citation
        citations = []
        if source_gov_info.get("tags"):
            citations.append(Citation(
                text=f"Source entity has tags: {', '.join(source_gov_info['tags'])}",
                source="graph"
            ))
        if pii_count > 0:
            citations.append(Citation(
                text=f"{pii_count} downstream entities contain PII data",
                source="graph"
            ))

        result = GraphResult(
            intent=intent.intent,
            entities=[entity] + dependent_entities,  # Include source entity first
            entity_count=len(dependent_entities),
            visualization=all_viz or GraphVisualization(),
            citations=citations
        )

        # Include clarification if entity was ambiguous
        if clarification:
            result.clarification = clarification
            result.needs_clarification = True

        return result

    async def _execute_definition_lookup(self, intent: ParsedIntent) -> GraphResult:
        """Execute definition/glossary lookup."""
        if not intent.entities:
            return GraphResult(intent=intent.intent)

        entity_ref = intent.entities[0]

        # Search in glossary terms
        entities, total, _ = await self._traverser.find_entities(
            search_term=entity_ref.name,
            entity_type=None,  # Search all types for definitions
            limit=5
        )

        return GraphResult(
            intent=intent.intent,
            entities=entities,
            entity_count=len(entities)
        )

    async def _execute_stats_query(self) -> GraphResult:
        """Execute graph statistics query."""
        stats = await self._traverser.get_statistics()

        return GraphResult(
            intent=ModelIntent.GRAPH_STATS,
            stats=stats
        )

    async def _execute_negation_query(self, intent: ParsedIntent) -> GraphResult:
        """Execute negation query (entities WITHOUT something)."""
        # Determine what property to check
        negation_property = "owner"  # Default
        if intent.negation_target:
            target_lower = intent.negation_target.lower()
            if "description" in target_lower or "doc" in target_lower:
                negation_property = "description"
            elif "tag" in target_lower:
                negation_property = "tags"
            elif "owner" in target_lower:
                negation_property = "owner"

        entities, total, has_more = await self._traverser.find_entities(
            search_term="",
            entity_type=None,
            limit=20,
            include_negation=True,
            negation_property=negation_property
        )

        return GraphResult(
            intent=intent.intent,
            entities=entities,
            entity_count=total,
            has_more=has_more,
            total_count=total
        )

    async def _execute_column_context(self, intent: ParsedIntent) -> GraphResult:
        """
        Execute full column context lookup.

        Per TDD: "Full column context (siblings, types, stats)"
        """
        if not intent.entities:
            return GraphResult(intent=intent.intent)

        entity_ref = intent.entities[0]

        # Resolve with disambiguation
        entity, clarification = await self._resolve_entity_with_disambiguation(
            entity_ref.name, intent
        )

        if not entity:
            return GraphResult(intent=intent.intent)

        # Get full column context (parent table, siblings, stats)
        column_context = await self._traverser.get_column_context(entity.id)

        # Enrich entity with column context
        if column_context and not column_context.get("error"):
            # Add parent table info
            parent = column_context.get("parent_table")
            if parent:
                entity.dataset = parent.get("name")  # Use dataset field for parent table

            # Add sibling columns to entity
            siblings = column_context.get("sibling_columns", [])
            if siblings:
                entity.columns = [s.get("name") for s in siblings[:10]]

        # Build visualization showing column in context of table
        visualization = GraphVisualization()
        if column_context and column_context.get("parent_table"):
            from .models import GraphNode, GraphEdge
            from .traverser import NODE_COLORS

            parent = column_context["parent_table"]
            siblings = column_context.get("sibling_columns", [])

            # Add parent table node
            nodes = [GraphNode(
                id=parent["id"],
                label=parent["name"],
                type=EntityType.TABLE,
                color=NODE_COLORS.get(EntityType.TABLE, "#4CAF50")
            )]

            # Add column node (highlighted)
            nodes.append(GraphNode(
                id=entity.id,
                label=entity.name,
                type=EntityType.COLUMN,
                color=NODE_COLORS.get(EntityType.COLUMN, "#2196F3")
            ))

            # Add sibling column nodes (max 5)
            for sib in siblings[:5]:
                if sib.get("id"):
                    nodes.append(GraphNode(
                        id=sib["id"],
                        label=sib["name"],
                        type=EntityType.COLUMN,
                        color="#90CAF9"  # Lighter blue for siblings
                    ))

            # Add edges from table to columns
            edges = []
            for node in nodes[1:]:  # Skip table node
                edges.append(GraphEdge(
                    source=parent["id"],
                    target=node.id,
                    type="HAS_COLUMN",
                    label="HAS_COLUMN"
                ))

            visualization = GraphVisualization(
                nodes=nodes,
                edges=edges,
                center_node=entity.id
            )

        result = GraphResult(
            intent=intent.intent,
            entities=[entity],
            entity_count=1,
            visualization=visualization
        )

        # Include clarification if entity was ambiguous
        if clarification:
            result.clarification = clarification
            result.needs_clarification = True

        return result

    async def _execute_owner_lookup(self, intent: ParsedIntent) -> GraphResult:
        """Execute owner lookup."""
        if not intent.entities:
            return GraphResult(intent=intent.intent)

        entity_ref = intent.entities[0]
        entity = await self._traverser.get_entity_by_name(entity_ref.name)

        if not entity:
            return GraphResult(intent=intent.intent)

        return GraphResult(
            intent=intent.intent,
            entities=[entity],
            entity_count=1
        )

    # =========================================================================
    # Entity Disambiguation — three-tier resolution
    # =========================================================================

    async def _resolve_entity_with_disambiguation(
        self,
        name: str,
        intent: ParsedIntent,
        selected_entity_id: Optional[str] = None,
    ) -> tuple[Optional[EntityDetails], Optional[ModelClarification]]:
        """
        Resolve an entity by name using a three-tier strategy.

        Tier 1 — Neo4j text search (fast, handles exact/prefix/contains).
        Tier 2 — Graph API /fast/search (HybridEntryPointSearch: glossary +
                  direct-matcher + usage-history + role-boost). Returns a
                  needs_disambiguation flag computed by the Graph API merger.
        Tier 3 — Graph API /similarity/search (embedding-based semantic
                  similarity, fires only when tier 1+2 both return nothing).

        When multiple candidates exist and confidence scores are close,
        returns a clarification dialog so the user can pick the right one.

        If selected_entity_id is provided (user already chose from a
        clarification dialog), look up that entity directly and return it.
        """
        if not self._traverser:
            return None, None

        # Short-circuit: user already selected a specific entity from the dialog.
        # Use the Graph API (not the local traverser) because the NL2SQL
        # service's Neo4j storage connection may be unavailable.
        if selected_entity_id and self._graph_client:
            try:
                raw = await self._graph_client.get_entity(selected_entity_id)
                if raw:
                    candidates = self._api_results_to_entity_details([raw])
                    if candidates:
                        return candidates[0], None
            except Exception:
                pass  # Fall through to normal resolution

        candidates, needs_disambiguation = await self._resolve_entity_tiered(name)

        if not candidates:
            return None, None

        if len(candidates) == 1:
            return candidates[0], None

        # Single clear winner: top confidence ≥0.9 and gap > 0.2 → skip dialog
        top_conf = getattr(candidates[0], "confidence", 0.7)
        second_conf = getattr(candidates[1], "confidence", 0.0)
        if top_conf >= 0.9 and (top_conf - second_conf) > 0.2:
            return candidates[0], None

        # Also skip dialog when the top name is an exact or substring match
        # and the Graph API already said no disambiguation needed
        if not needs_disambiguation and candidates[0].name.lower() == name.lower():
            return candidates[0], None

        # Build clarification options
        by_type: Dict[str, List[EntityDetails]] = {}
        for entity in candidates:
            type_key = entity.type.value if entity.type else "unknown"
            by_type.setdefault(type_key, []).append(entity)

        options = []
        for entity in candidates[:5]:
            type_label = entity.type.value.replace("_", " ") if entity.type else "entity"
            desc = (entity.description[:50] + "...") if entity.description and len(entity.description) > 50 else entity.description
            options.append(ModelClarificationOption(
                id=entity.id,
                label=f"{entity.name} ({type_label})",
                description=desc or f"A {type_label} in {entity.dataset or 'the graph'}",
                entity_type=entity.type,
            ))

        type_summary = ", ".join(
            f"{len(ents)} {tname}{'s' if len(ents) > 1 else ''}"
            for tname, ents in by_type.items()
        )
        clarification = ModelClarification(
            question=f'Did you mean "{name}" as:',
            options=options,
            reason=f"Found {len(candidates)} entities matching '{name}' ({type_summary})",
            default_choice=candidates[0].id,
            default_reason=f"Most relevant match: {candidates[0].name} ({candidates[0].type.value if candidates[0].type else 'entity'})",
        )

        return candidates[0], clarification

    async def _resolve_entity_tiered(
        self,
        name: str,
        user_role: Optional[str] = None,
    ) -> tuple[List[EntityDetails], bool]:
        """
        Three-tier entity lookup.

        Returns (candidates, needs_disambiguation).
        needs_disambiguation is True when multiple plausible candidates exist
        without a clear winner.
        """
        candidates: List[EntityDetails] = []
        needs_disambiguation = False

        # ------------------------------------------------------------------
        # Tier 1: direct Neo4j text search (zero extra latency)
        # ------------------------------------------------------------------
        if self._traverser:
            tier1 = await self._traverser.find_entities_by_name(name, limit=10)
            if tier1:
                # Exact name match → done immediately
                if tier1[0].name.lower() == name.lower():
                    return tier1[:5], len(tier1) > 1
                candidates = tier1

        # ------------------------------------------------------------------
        # Tier 2: Graph API /fast/search — hybrid multi-strategy
        # ------------------------------------------------------------------
        if self._graph_client:
            try:
                fast_resp = await self._graph_client.fast_search(
                    query=name, user_role=user_role, limit=10
                )
                fast_entities = self._api_results_to_entity_details(
                    fast_resp.get("results", [])
                )
                needs_disambiguation = fast_resp.get("needs_disambiguation", False)

                if fast_entities:
                    # Merge: prefer tier-1 entities already found, append new ones
                    seen_ids = {e.id for e in candidates}
                    for e in fast_entities:
                        if e.id not in seen_ids:
                            candidates.append(e)
                            seen_ids.add(e.id)

                    # Sort by confidence descending after merge
                    candidates.sort(key=lambda e: getattr(e, "confidence", 0), reverse=True)

                    if candidates:
                        return candidates[:5], needs_disambiguation
            except Exception as exc:
                self._logger.warning(f"Tier-2 fast_search failed for '{name}': {exc}")

        # ------------------------------------------------------------------
        # Tier 3: Graph API /similarity/search — embedding-based semantic
        # ------------------------------------------------------------------
        if self._graph_client and not candidates:
            try:
                sim_resp = await self._graph_client.similarity_search(text=name, limit=5)
                sim_entities = self._api_results_to_entity_details(
                    sim_resp.get("results", [])
                )
                if sim_entities:
                    candidates = sim_entities
                    needs_disambiguation = len(sim_entities) > 1
            except Exception as exc:
                self._logger.warning(f"Tier-3 similarity_search failed for '{name}': {exc}")

        return candidates[:5], needs_disambiguation and len(candidates) > 1

    def _api_results_to_entity_details(self, results: List[Dict[str, Any]]) -> List[EntityDetails]:
        """Convert Graph API search result dicts to EntityDetails objects."""
        _TYPE_MAP = {
            "table": EntityType.TABLE,
            "bigquery_table": EntityType.TABLE,
            "dbt_model": EntityType.TABLE,
            "dataform_table": EntityType.TABLE,
            "catalog_entry": EntityType.TABLE,
            "dbt_source": EntityType.TABLE,
            "column": EntityType.COLUMN,
            "dbt_column": EntityType.COLUMN,
            "glossary_term": EntityType.GLOSSARY_TERM,
            "dataset": EntityType.DATASET,
            "database": EntityType.DATABASE,
        }
        entities = []
        for r in results:
            # /fast/search → entity_id; /entities/{id} → canonical_id; /similarity/search → id
            entity_id = r.get("entity_id") or r.get("canonical_id") or r.get("id") or ""
            entity_name = r.get("name", "")
            if not entity_id or not entity_name:
                continue
            et_str = (r.get("entity_type") or "").lower().replace(" ", "_")
            entity_type = _TYPE_MAP.get(et_str, EntityType.UNKNOWN)
            confidence = float(r.get("confidence") or r.get("similarity_score") or 0.7)
            entities.append(EntityDetails(
                id=entity_id,
                name=entity_name,
                type=entity_type,
                description=r.get("description"),
                confidence=confidence,
            ))
        return entities

    def _create_clarification_response(
        self,
        request: ModelChatRequest,
        clarification: ModelClarification,
        intent: ParsedIntent
    ) -> ModelChatResponse:
        """Create a response asking for clarification."""
        # Build content showing options
        lines = [clarification.question, ""]
        for opt in clarification.options:
            lines.append(f"• **{opt.label}**")
            if opt.description:
                lines.append(f"  {opt.description}")

        if clarification.default_choice:
            lines.append("")
            lines.append(f"_Default: {clarification.default_reason}_")

        message = ModelMessage(
            role=ModelMessageRole.ASSISTANT,
            type=ModelMessageType.CLARIFICATION,
            content="\n".join(lines),
            clarification=clarification
        )

        return ModelChatResponse(
            conversation_id=request.conversation_id or self._generate_conversation_id(),
            message=message,
            can_query_data=False
        )

    # =========================================================================
    # Helper Methods
    # =========================================================================

    def _extract_search_term(self, question: str) -> str:
        """Extract a search term from the question."""
        # Remove common words
        stop_words = {
            "what", "which", "where", "how", "show", "find", "list",
            "tables", "table", "columns", "column", "have", "has",
            "contain", "contains", "with", "the", "a", "an", "me", "all"
        }
        words = question.lower().split()
        terms = [w for w in words if w not in stop_words and len(w) > 2]
        return terms[0] if terms else ""

    def _build_entity_visualization(
        self,
        entities: List[EntityDetails]
    ) -> GraphVisualization:
        """Build visualization from entity list."""
        from .models import GraphNode
        from .traverser import NODE_COLORS, MAX_VISUALIZATION_NODES

        nodes = []
        for entity in entities[:MAX_VISUALIZATION_NODES]:
            nodes.append(GraphNode(
                id=entity.id,
                label=entity.name,
                type=entity.type,
                color=NODE_COLORS.get(entity.type, "#9E9E9E"),
                source=entity.citations[0].source if entity.citations else None
            ))

        return GraphVisualization(
            nodes=nodes,
            edges=[],
            truncated=len(entities) > MAX_VISUALIZATION_NODES,
            full_count=len(entities) if len(entities) > MAX_VISUALIZATION_NODES else None
        )

    def _get_message_type(
        self,
        intent: ParsedIntent,
        result: GraphResult
    ) -> ModelMessageType:
        """Determine message type based on intent and result."""
        if not result.entities and not result.stats:
            return ModelMessageType.NOT_FOUND

        if intent.intent == ModelIntent.COMPARISON:
            return ModelMessageType.COMPARISON
        if intent.intent == ModelIntent.GRAPH_STATS:
            return ModelMessageType.STATS
        if intent.intent == ModelIntent.LINEAGE_QUERY:
            return ModelMessageType.LINEAGE

        return ModelMessageType.GRAPH_RESULT

    def _check_phase17_handoff(
        self,
        intent: ParsedIntent,
        result: GraphResult
    ) -> tuple[bool, Optional[Dict[str, Any]]]:
        """
        Check if user might want to query actual data (Phase 17 handoff).

        Triggers handoff when:
        - User discovered tables they could query
        - Intent suggests data interest (lineage completed, schema found)
        - Question contains data-query keywords

        Returns:
            Tuple of (can_query, phase17_context)
        """
        # Check for data-query keywords in original question
        data_keywords = [
            "show me", "get me", "query", "select", "count",
            "how many", "top", "average", "sum", "total",
            "by", "grouped", "recent", "latest"
        ]
        question_lower = intent.original_question.lower()
        has_data_keywords = any(kw in question_lower for kw in data_keywords)

        # Tables found that could be queried
        if result.entities:
            table_entities = [
                e for e in result.entities
                if e.type.value == "table"
            ]

            if table_entities:
                primary_table = table_entities[0]

                # Build context with metadata about the table
                context = {
                    "relevant_tables": [e.name for e in table_entities[:5]],
                    "primary_table": primary_table.name,
                    "table_description": primary_table.description,
                    "table_columns": primary_table.columns[:10] if primary_table.columns else [],
                }

                # Suggest appropriate question based on table type
                table_name = primary_table.name.lower()
                if "dim_" in table_name or "dimension" in table_name:
                    context["suggested_question"] = f"Show me all unique values from {primary_table.name}"
                    context["query_type"] = "exploration"
                elif "fct_" in table_name or "fact" in table_name:
                    context["suggested_question"] = f"Show me recent records from {primary_table.name}"
                    context["query_type"] = "analysis"
                else:
                    context["suggested_question"] = f"Show me sample data from {primary_table.name}"
                    context["query_type"] = "preview"

                # Add intent-specific suggestions
                if intent.intent == ModelIntent.LINEAGE_QUERY:
                    context["follow_up"] = "Now that you've seen the lineage, would you like to query the data?"
                elif intent.intent == ModelIntent.SCHEMA_DISCOVERY:
                    context["follow_up"] = "Found these tables - would you like to explore the actual data?"

                # Flag strong handoff if user asked with data keywords
                context["strong_handoff"] = has_data_keywords

                return True, context

        # Check if the question itself suggests data query interest
        if has_data_keywords and not result.entities:
            return True, {
                "relevant_tables": [],
                "suggested_question": intent.original_question,
                "query_type": "search",
                "follow_up": "It looks like you want to query data. Let me help you find the right tables."
            }

        return False, None

    def _generate_conversation_id(self) -> str:
        """Generate a new conversation ID."""
        import uuid
        return f"mconv_{uuid.uuid4().hex[:12]}"

    def _create_error_response(
        self,
        request: ModelChatRequest,
        error_message: str
    ) -> ModelChatResponse:
        """Create an error response."""
        message = ModelMessage(
            role=ModelMessageRole.ASSISTANT,
            type=ModelMessageType.ERROR,
            content=f"I encountered an error: {error_message}",
            suggestions=["Try rephrasing your question", "Ask about a specific table"]
        )

        return ModelChatResponse(
            conversation_id=request.conversation_id or self._generate_conversation_id(),
            message=message,
            can_query_data=False
        )


    # =========================================================================
    # Feedback & Learning
    # =========================================================================

    async def record_feedback(
        self,
        conversation_id: str,
        message_id: str,
        feedback_type: str,
        question: str = "",
        entity_ids: Optional[List[str]] = None
    ):
        """
        Record user feedback on a response.

        Args:
            conversation_id: Conversation identifier
            message_id: Message that received feedback
            feedback_type: "thumbs_up", "thumbs_down", "suggestion_clicked"
            question: Original question
            entity_ids: Entities involved
        """
        if not self._learning:
            return

        try:
            ft = FeedbackType(feedback_type)
            await self._learning.record_feedback(
                conversation_id=conversation_id,
                message_id=message_id,
                feedback_type=ft,
                question=question,
                entity_ids=entity_ids
            )
        except Exception as e:
            self._logger.error(f"Failed to record feedback: {e}")

    async def track_suggestion_click(
        self,
        conversation_id: str,
        suggestion: str,
        entity_ids: List[str]
    ):
        """Track when a user clicks on a suggested question."""
        if not self._learning:
            return

        await self._learning.track_suggestion_click(
            conversation_id=conversation_id,
            suggestion=suggestion,
            entity_ids=entity_ids
        )

    def get_feedback_stats(self) -> Dict[str, Any]:
        """Get feedback statistics."""
        if not self._learning:
            return {"error": "Learning not initialized"}
        return self._learning.get_feedback_stats()


# =============================================================================
# Convenience Functions
# =============================================================================

def get_model_chat_service() -> ModelChatService:
    """Get the singleton ModelChatService instance."""
    return ModelChatService()
