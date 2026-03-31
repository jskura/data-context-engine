"""
Question Parser - Parse natural language into graph query intents (Phase 19)

Extracts intent, entities, and query parameters from user questions
about the data model.

Design Principles:
- Best guess + alternatives: Show default interpretation, mention others
- Full NL support: Parse any filter combination from natural language
- Context-aware: Use conversation history to resolve references
"""

import re
import logging
from typing import List, Optional, Tuple, Dict, Any

from .models import (
    ModelIntent,
    ParsedIntent,
    EntityReference,
    EntityType,
)

logger = logging.getLogger(__name__)


# =============================================================================
# Intent Patterns
# =============================================================================

# Pattern definitions for each intent type
INTENT_PATTERNS: Dict[ModelIntent, List[re.Pattern]] = {
    ModelIntent.SCHEMA_DISCOVERY: [
        re.compile(r"what\s+tables?\s+(have|contain|include|with)", re.I),
        re.compile(r"which\s+tables?\s+(have|contain|include|with)", re.I),
        re.compile(r"find\s+(tables?|columns?)\s+(with|containing|that)", re.I),
        re.compile(r"show\s+(me\s+)?(all\s+)?tables?\s+(with|containing|that)", re.I),
        re.compile(r"list\s+(all\s+)?tables?\s+(with|containing)", re.I),
        re.compile(r"tables?\s+(with|containing|that\s+have)", re.I),
    ],
    ModelIntent.LINEAGE_QUERY: [
        re.compile(r"(how|where)\s+(does|do|is)\s+.+\s+(get|come|populated|fed|sourced)", re.I),
        re.compile(r"(show|trace|display)\s+(the\s+)?lineage", re.I),
        re.compile(r"what\s+(feeds?|sources?|populates?)", re.I),
        re.compile(r"(upstream|downstream)\s+(of|for|from)", re.I),
        re.compile(r"lineage\s+(for|of)", re.I),
        re.compile(r"data\s+flow\s+(for|of|to|from)", re.I),
        re.compile(r"where\s+does\s+.+\s+data\s+come\s+from", re.I),
    ],
    ModelIntent.RELATIONSHIP_QUERY: [
        re.compile(r"what\s+(joins?|connects?|relates?|links?)\s+to", re.I),
        re.compile(r"(show|list)\s+(me\s+)?relationships?\s+(for|of)", re.I),
        re.compile(r"what\s+is\s+.+\s+related\s+to", re.I),
        re.compile(r"how\s+(does|do)\s+.+\s+(relate|connect|join)", re.I),
        re.compile(r"(relationships?|connections?)\s+(of|for|to)", re.I),
    ],
    ModelIntent.COMPARISON: [
        re.compile(r"(what('s| is)\s+the\s+)?difference\s+between", re.I),
        re.compile(r"compare\s+.+\s+(to|with|and)", re.I),
        re.compile(r"how\s+(does|do)\s+.+\s+differ\s+from", re.I),
        re.compile(r".+\s+vs\.?\s+.+", re.I),
        re.compile(r"(compare|diff)\s+.+\s+and\s+", re.I),
    ],
    ModelIntent.PATH_FINDING: [
        re.compile(r"how\s+(do|does|can)\s+.+\s+(connect|relate|link)\s+to", re.I),
        re.compile(r"(path|route)\s+(from|between)", re.I),
        re.compile(r"(show|find)\s+(me\s+)?(the\s+)?path\s+(from|between)", re.I),
        re.compile(r"how\s+are\s+.+\s+(and|&)\s+.+\s+(connected|related)", re.I),
        # "What joins/connects/links dim_X to dim_Y?" — two entities, join between them
        re.compile(r"what\s+(joins?|connects?|relates?|links?)\s+\S+\s+to\s+\S+", re.I),
    ],
    ModelIntent.IMPACT_ANALYSIS: [
        re.compile(r"what\s+(would\s+)?(break|fail|be\s+affected)", re.I),
        re.compile(r"(impact|effect)\s+(of|if)\s+(chang|delet|modif)", re.I),
        re.compile(r"what\s+(depends|relies)\s+on", re.I),
        re.compile(r"(downstream\s+)?(dependenc|dependent)", re.I),
        re.compile(r"what\s+uses\s+.+", re.I),
        re.compile(r"who\s+would\s+be\s+affected", re.I),
    ],
    ModelIntent.DEFINITION_LOOKUP: [
        re.compile(r"what\s+(does|is)\s+.+\s+mean", re.I),
        re.compile(r"(define|definition\s+of|meaning\s+of)", re.I),
        re.compile(r"what\s+is\s+(a|an|the)\s+.+\s*\?", re.I),
        re.compile(r"explain\s+(what\s+)?.+\s+(is|means)", re.I),
        re.compile(r"how\s+is\s+.+\s+(defined|calculated)", re.I),
    ],
    ModelIntent.GRAPH_STATS: [
        re.compile(r"how\s+many\s+(tables?|columns?|relationships?)", re.I),
        re.compile(r"(total|count)\s+(of\s+)?(tables?|columns?)", re.I),
        re.compile(r"(most|least)\s+(connected|used|popular)", re.I),
        re.compile(r"(statistics?|stats?|overview)\s+(of|for|about)?(\s+the)?\s*(graph|data|model)", re.I),
        re.compile(r"(graph|data\s+model)\s+(statistics?|stats?|overview)", re.I),
        re.compile(r"(coverage|health)\s+(of|for)?\s*(the\s+)?(graph|metadata)", re.I),
    ],
    ModelIntent.NEGATION: [
        re.compile(r"(what|which)\s+.+\s+(don'?t|doesn'?t|do\s+not|does\s+not)\s+have", re.I),
        re.compile(r"tables?\s+without", re.I),
        re.compile(r"(what|which)\s+.+\s+(isn'?t|aren'?t|is\s+not|are\s+not)", re.I),
        re.compile(r"not\s+(connected|related|tagged|owned)", re.I),
        re.compile(r"missing\s+(owner|description|tag|documentation)", re.I),
    ],
    ModelIntent.COLUMN_CONTEXT: [
        re.compile(r"tell\s+me\s+about\s+(the\s+)?(column|field)", re.I),
        re.compile(r"(describe|explain)\s+(the\s+)?(column|field)", re.I),
        re.compile(r"what\s+(is|are)\s+(the\s+)?column", re.I),
        re.compile(r"column\s+.+\s+(details?|info|information)", re.I),
    ],
    ModelIntent.OWNER_LOOKUP: [
        re.compile(r"who\s+(owns?|is\s+responsible|maintains?)", re.I),
        re.compile(r"(owner|ownership)\s+(of|for)", re.I),
        re.compile(r"who\s+(should\s+)?(i\s+)?(contact|ask)\s+(about|for)", re.I),
        re.compile(r"(responsible|accountable)\s+(for|team|person)", re.I),
    ],
}

# Entity extraction patterns
# Patterns for explicitly quoted entity names only — everything else is resolved
# against the knowledge graph at runtime (no hardcoded naming conventions).
ENTITY_PATTERNS = [
    # Backtick quoted: `table_name` or `schema.table`
    re.compile(r"`([a-zA-Z_][a-zA-Z0-9_]*(?:\.[a-zA-Z_][a-zA-Z0-9_]*)*)`"),
    # Double quoted: "table_name"
    re.compile(r'"([a-zA-Z_][a-zA-Z0-9_]*(?:\.[a-zA-Z_][a-zA-Z0-9_]*)*)"'),
    # Schema.table dotted pattern (unambiguously an identifier)
    re.compile(r"\b([a-zA-Z_][a-zA-Z0-9_]*\.[a-zA-Z_][a-zA-Z0-9_]*)\b"),
]

# Stop words excluded from candidate extraction
_STOP_WORDS = frozenset({
    "a", "an", "the", "is", "are", "was", "were", "be", "been", "being",
    "have", "has", "had", "do", "does", "did", "will", "would", "could",
    "should", "may", "might", "shall", "can", "need", "must",
    "i", "me", "my", "we", "our", "you", "your", "he", "she", "it", "they",
    "this", "that", "these", "those", "what", "which", "who", "whom", "how",
    "where", "when", "why",
    "and", "or", "but", "if", "then", "else", "so", "because", "since",
    "for", "to", "from", "in", "on", "at", "by", "of", "with", "about",
    "between", "through", "into", "out", "up", "down", "over", "under",
    "all", "each", "every", "both", "few", "more", "most", "other", "some",
    "no", "not", "only", "very", "just", "also", "than",
    "show", "find", "get", "list", "give", "tell", "display", "describe",
    "explain", "look", "see", "check",
    "table", "tables", "column", "columns", "field", "fields", "model",
    "models", "view", "schema", "database",
    "lineage", "upstream", "downstream", "dependency", "dependencies",
    "impact", "break", "breaks", "change", "changes", "delete", "modify",
    "affect", "affected", "use", "uses", "used", "depend", "depends",
    "join", "joins", "joined", "relate", "related", "relationship",
    "difference", "between", "compare", "comparison", "similar",
    "data", "type", "owner", "description", "tag", "tags",
    "customer", "revenue", "sales",  # common business words (not entities)
    "full", "graph", "path", "flow",
})

# Words that indicate entity type
TYPE_INDICATORS = {
    EntityType.TABLE: ["table", "tables", "model", "models", "view", "views"],
    EntityType.COLUMN: ["column", "columns", "field", "fields", "attribute"],
    EntityType.DATABASE: ["database", "databases", "db"],
    EntityType.DATASET: ["dataset", "datasets", "schema", "schemas"],
    EntityType.GLOSSARY_TERM: ["term", "terms", "definition", "definitions", "meaning"],
    EntityType.TAG: ["tag", "tags", "label", "labels", "classification"],
    EntityType.OWNER: ["owner", "owners", "team", "teams", "contact"],
}


# =============================================================================
# Question Parser Class
# =============================================================================

class QuestionParser:
    """
    Parse natural language questions about the data model into structured intents.

    Handles:
    - Intent classification (schema discovery, lineage, relationships, etc.)
    - Entity extraction (table names, column names, terms)
    - Negation detection
    - Comparison entity pairs
    - Context resolution (pronouns, "that table", etc.)
    """

    def __init__(self):
        """Initialize the parser."""
        self._intent_patterns = INTENT_PATTERNS
        self._entity_patterns = ENTITY_PATTERNS

    def parse(
        self,
        question: str,
        conversation_context: Optional[List[Dict[str, Any]]] = None
    ) -> ParsedIntent:
        """
        Parse a user question into a structured intent.

        Args:
            question: The user's natural language question
            conversation_context: Recent messages for reference resolution

        Returns:
            ParsedIntent with intent type, entities, and alternatives
        """
        # Normalize question
        question_clean = question.strip()
        question_lower = question_clean.lower()

        # Detect intent
        intent, confidence, alternatives = self._detect_intent(question_lower)

        # Extract entities
        entities = self._extract_entities(question_clean, conversation_context)

        # Check for negation
        is_negation, negation_target = self._detect_negation(question_lower)
        if is_negation and intent == ModelIntent.SCHEMA_DISCOVERY:
            intent = ModelIntent.NEGATION

        # Check for comparison / path-finding entities
        compare_a, compare_b = self._extract_comparison_entities(question_clean)
        if compare_a and compare_b:
            # Don't override PATH_FINDING — it already represents a two-entity query
            if intent != ModelIntent.PATH_FINDING:
                intent = ModelIntent.COMPARISON

        # Detect lineage direction
        lineage_direction = self._detect_lineage_direction(question_lower)

        return ParsedIntent(
            intent=intent,
            confidence=confidence,
            entities=entities,
            compare_entity_a=compare_a,
            compare_entity_b=compare_b,
            is_negation=is_negation,
            negation_target=negation_target,
            lineage_direction=lineage_direction,
            original_question=question_clean,
            alternatives=alternatives,
        )

    def _detect_intent(
        self,
        question_lower: str
    ) -> Tuple[ModelIntent, float, List[Dict[str, Any]]]:
        """
        Detect the primary intent and alternatives.

        Returns (intent, confidence, alternatives).
        """
        matches: List[Tuple[ModelIntent, float]] = []

        for intent, patterns in self._intent_patterns.items():
            for pattern in patterns:
                if pattern.search(question_lower):
                    # Weight by how specific the pattern is
                    specificity = len(pattern.pattern) / 100
                    score = min(0.9, 0.6 + specificity)
                    matches.append((intent, score))
                    break  # One match per intent type is enough

        if not matches:
            # Default to schema discovery for general questions
            return ModelIntent.SCHEMA_DISCOVERY, 0.5, []

        # Sort by score descending
        matches.sort(key=lambda x: x[1], reverse=True)

        # Best match
        best_intent, best_score = matches[0]

        # Alternatives (other plausible interpretations)
        alternatives = [
            {"intent": m[0].value, "confidence": m[1]}
            for m in matches[1:4]  # Top 3 alternatives
            if m[1] >= 0.5
        ]

        return best_intent, best_score, alternatives

    def _extract_entities(
        self,
        question: str,
        context: Optional[List[Dict[str, Any]]] = None
    ) -> List[EntityReference]:
        """
        Extract entity references from the question.

        Uses two strategies:
        1. Explicit patterns (backtick/quoted names, dotted identifiers)
        2. Candidate term extraction for graph-based resolution (done later by service)

        Candidate terms are stored in EntityReference with confidence=0.0 to signal
        they need graph resolution. The service's resolve_entities() promotes them
        to real entities when the graph confirms a match.
        """
        entities: List[EntityReference] = []
        found_names: set = set()

        # Strategy 1: Explicit patterns (high confidence — user quoted them)
        for pattern in self._entity_patterns:
            for match in pattern.finditer(question):
                name = match.group(1) if match.lastindex else match.group(0)
                name_lower = name.lower()

                if name_lower not in found_names:
                    found_names.add(name_lower)
                    entity_type = self._infer_entity_type(name, question)
                    entities.append(EntityReference(
                        name=name,
                        type=entity_type,
                        confidence=0.9,
                    ))

        # Strategy 2: Extract candidate terms for graph resolution
        candidates = self._extract_candidate_terms(question)
        for candidate in candidates:
            if candidate.lower() not in found_names:
                found_names.add(candidate.lower())
                entity_type = self._infer_entity_type(candidate, question)
                entities.append(EntityReference(
                    name=candidate,
                    type=entity_type,
                    confidence=0.0,  # signals "needs graph resolution"
                ))

        # Resolve pronouns/references from context
        entities.extend(self._resolve_references(question, context, found_names))

        return entities

    def _extract_candidate_terms(self, question: str) -> List[str]:
        """
        Extract candidate entity names from the question for graph-based resolution.

        Extracts underscore_identifiers and multi-word terms that might be entity names.
        These are NOT confirmed entities — they need to be validated against the graph.
        """
        candidates = []
        seen = set()

        # Underscore identifiers (very likely entity names: plan_id, customer_name, fct_mrr)
        for match in re.finditer(r"\b([a-zA-Z][a-zA-Z0-9]*(?:_[a-zA-Z0-9]+)+)\b", question):
            term = match.group(1)
            if term.lower() not in _STOP_WORDS and term.lower() not in seen:
                seen.add(term.lower())
                candidates.append(term)

        # Single words that aren't stop words and contain >= 3 chars
        # (catches entity names like "customers", "orders", "revenue")
        words = re.findall(r"\b([a-zA-Z][a-zA-Z0-9]{2,})\b", question)
        for word in words:
            if word.lower() not in _STOP_WORDS and word.lower() not in seen:
                seen.add(word.lower())
                candidates.append(word)

        return candidates

    def _infer_entity_type(self, name: str, question: str) -> EntityType:
        """Infer the type of an entity from its name and context."""
        name_lower = name.lower()
        question_lower = question.lower()

        # Check prefixes
        if name_lower.startswith(("dim_", "fct_", "stg_", "raw_", "int_", "rpt_",
                                   "sem_", "mart_", "agg_", "snap_")):
            return EntityType.TABLE
        if "." in name and name.count(".") == 1:
            # Could be schema.table or table.column
            return EntityType.TABLE

        # Check context words
        for entity_type, indicators in TYPE_INDICATORS.items():
            for indicator in indicators:
                # Check if indicator appears near the entity name
                if indicator in question_lower:
                    return entity_type

        return EntityType.UNKNOWN

    def _resolve_references(
        self,
        question: str,
        context: Optional[List[Dict[str, Any]]],
        already_found: set
    ) -> List[EntityReference]:
        """Resolve pronouns and references like 'that table' from context."""
        entities: List[EntityReference] = []
        question_lower = question.lower()

        # Reference patterns
        reference_patterns = [
            (r"\b(that|the|this)\s+(table|column|model)\b", EntityType.TABLE),
            (r"\b(it|its)\b", EntityType.UNKNOWN),
            (r"\bthe\s+same\s+(table|column)\b", EntityType.TABLE),
            (r"\bthe\s+first\s+(one|table|column)\b", EntityType.UNKNOWN),
            (r"\bthe\s+second\s+(one|table|column)\b", EntityType.UNKNOWN),
        ]

        for pattern, default_type in reference_patterns:
            if re.search(pattern, question_lower):
                # Try to resolve from context
                if context:
                    resolved = self._resolve_from_context(pattern, context)
                    if resolved and resolved.lower() not in already_found:
                        entities.append(EntityReference(
                            name=resolved,
                            type=default_type,
                            confidence=0.7,
                        ))

        return entities

    def _resolve_from_context(
        self,
        pattern: str,
        context: List[Dict[str, Any]]
    ) -> Optional[str]:
        """Try to resolve a reference pattern from conversation context."""
        # Look through recent context for entity mentions
        for msg in reversed(context[-5:]):  # Last 5 messages
            content = msg.get("content", "")
            # Look for entities in previous messages
            for entity_pattern in self._entity_patterns[:3]:  # Main patterns
                matches = entity_pattern.findall(content)
                if matches:
                    return matches[0]  # Return most recent match
        return None

    def _detect_negation(self, question_lower: str) -> Tuple[bool, Optional[str]]:
        """Detect if the question is a negation query."""
        negation_patterns = [
            (r"(don'?t|doesn'?t|do\s+not|does\s+not)\s+have\s+(.+)", 2),
            (r"without\s+(.+)", 1),
            (r"(isn'?t|aren'?t|is\s+not|are\s+not)\s+(.+)", 2),
            (r"missing\s+(.+)", 1),
            (r"no\s+(owner|description|tag|documentation)", 1),
            (r"not\s+(connected|related|tagged|owned)", 1),
        ]

        for pattern, group in negation_patterns:
            match = re.search(pattern, question_lower)
            if match:
                target = match.group(group) if match.lastindex >= group else None
                return True, target

        return False, None

    def _extract_comparison_entities(
        self,
        question: str
    ) -> Tuple[Optional[str], Optional[str]]:
        """Extract two entities for comparison or path-finding."""
        comparison_patterns = [
            # Handles "difference between A, B, and C" (comma-separated lists):
            # capture first term and last term before end of sentence
            r"difference\s+between\s+([a-zA-Z_][a-zA-Z0-9_]*).*?\band\s+([a-zA-Z_][a-zA-Z0-9_]*)\b\??$",
            # Simple two-term: "difference between X and Y"
            r"difference\s+between\s+[`\"]?(\S+)[`\"]?\s+and\s+[`\"]?(\S+)[`\"]?",
            r"compare\s+[`\"]?(\S+)[`\"]?\s+(to|with|and)\s+[`\"]?(\S+)[`\"]?",
            r"[`\"]?(\S+)[`\"]?\s+vs\.?\s+[`\"]?(\S+)[`\"]?",
            r"how\s+does\s+[`\"]?(\S+)[`\"]?\s+differ\s+from\s+[`\"]?(\S+)[`\"]?",
            # Path/join between two entities: "What joins X to Y?", "path from X to Y"
            r"(?:what\s+(?:joins?|connects?|relates?|links?)|(?:path|route)\s+(?:from|between))\s+[`\"]?(\S+?)[`\"]?\s+to\s+[`\"]?(\S+?)[`\"]?\??$",
        ]

        for pattern in comparison_patterns:
            match = re.search(pattern, question, re.I)
            if match:
                groups = match.groups()
                if len(groups) >= 2:
                    a = groups[0].strip("`\".,?")
                    # Handle patterns with 3 groups (e.g., "compare X to Y")
                    b = groups[-1].strip("`\".,?")
                    if a and b and a != b:
                        return a, b

        return None, None

    def _detect_lineage_direction(self, question_lower: str) -> Optional[str]:
        """Detect the direction for lineage queries."""
        upstream_indicators = [
            "upstream", "sources", "feeds", "populated", "comes from",
            "where does", "origins", "input"
        ]
        downstream_indicators = [
            "downstream", "dependents", "uses", "consumers",
            "what uses", "impacts", "output"
        ]

        has_upstream = any(ind in question_lower for ind in upstream_indicators)
        has_downstream = any(ind in question_lower for ind in downstream_indicators)

        if has_upstream and has_downstream:
            return "both"
        if has_upstream:
            return "upstream"
        if has_downstream:
            return "downstream"

        # Default for lineage queries is upstream (how does X get populated)
        return "upstream"


# =============================================================================
# Convenience Functions
# =============================================================================

def parse_question(
    question: str,
    context: Optional[List[Dict[str, Any]]] = None
) -> ParsedIntent:
    """Convenience function to parse a question."""
    parser = QuestionParser()
    return parser.parse(question, context)
