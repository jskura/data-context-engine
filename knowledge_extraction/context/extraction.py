"""
Concept extraction from natural language questions.

This module provides functionality to extract business concepts, intents,
and entities from natural language questions using pattern matching and
keyword extraction.
"""

import re
from typing import List, Set, Tuple

from .models import BusinessConcept, ConceptType, IntentType


class ConceptExtractor:
    """
    Extracts business concepts from natural language questions.

    Uses pattern matching and keyword extraction to identify:
    - Metrics (revenue, count, total, etc.)
    - Dimensions (by region, per customer, etc.)
    - Filters (active, enterprise, last month, etc.)
    - Temporal references (this year, last 30 days, etc.)
    - Entities (customers, products, orders, etc.)
    """

    # Common metric patterns
    METRIC_PATTERNS = [
        (r"(?:total|sum|count|average|avg|mean|max|min|median)\s+(?:of\s+)?(\w+)", 0.9),
        (r"(revenue|sales|profit|cost|price|value|amount|quantity|income|margin)", 0.85),
        (r"(\w+)\s+(?:rate|ratio|percentage|%)", 0.8),
        (r"(clv|ltv|arpu|mrr|arr|aov|cac|nps|dau|mau|gmv)", 0.95),
        (r"(lifetime\s+value|customer\s+value|order\s+value|basket\s+size)", 0.9),
    ]

    # Dimension patterns
    DIMENSION_PATTERNS = [
        (r"(?:by|per|for\s+each|grouped?\s+by)\s+(\w+)", 0.85),
        (r"(region|country|state|city|location|geography)", 0.8),
        (r"(segment|category|type|status|tier|class)", 0.8),
        (r"(product|customer|user|order|transaction|account)", 0.75),
    ]

    # Filter patterns
    FILTER_PATTERNS = [
        (r"for\s+(\w+)\s+(?:customers?|users?|accounts?)", 0.85),
        (r"(?:only|just)\s+(\w+)", 0.7),
        (r"(active|inactive|churned|retained|new|existing|returning)", 0.9),
        (r"(enterprise|mid-market|smb|small|medium|large|premium|basic)", 0.85),
        (r"where\s+(\w+\s*[=><]+\s*\w+)", 0.8),
        (r"(top|bottom|first|last)\s+(\d+)", 0.9),
    ]

    # Temporal patterns
    TEMPORAL_PATTERNS = [
        (r"(this|last|next|previous|current)\s+(day|week|month|quarter|year)", 0.95),
        (r"(yesterday|today|tomorrow)", 0.95),
        (r"in\s+(\d{4})", 0.9),
        (r"(ytd|mtd|qtd|wtd)", 0.95),
        (r"(?:last|past)\s+(\d+)\s+(days?|weeks?|months?|years?)", 0.9),
        (r"(january|february|march|april|may|june|july|august|september|october|november|december)", 0.85),
        (r"(q[1-4]|h[12])\s*(?:\d{4})?", 0.9),
    ]

    # Entity patterns (business objects)
    ENTITY_PATTERNS = [
        (r"(customers?|clients?|users?|subscribers?|members?)", 0.8),
        (r"(products?|items?|goods?|skus?)", 0.8),
        (r"(orders?|transactions?|purchases?|sales?)", 0.8),
        (r"(payments?|invoices?|receipts?)", 0.8),
        (r"(subscriptions?|plans?|contracts?)", 0.8),
    ]

    # Intent indicators
    AGGREGATE_INDICATORS = ["total", "sum", "count", "average", "avg", "how many", "how much"]
    RANK_INDICATORS = ["top", "bottom", "highest", "lowest", "best", "worst", "most", "least"]
    COMPARE_INDICATORS = ["compare", "versus", "vs", "difference", "change", "growth", "decline"]
    TREND_INDICATORS = ["trend", "over time", "monthly", "weekly", "daily", "yearly", "historical"]
    GROUP_INDICATORS = ["by", "per", "for each", "grouped by", "breakdown"]
    FILTER_INDICATORS = ["where", "only", "just", "for", "with", "without", "excluding"]

    def __init__(self):
        """Initialize the concept extractor."""
        self._compile_patterns()

    def _compile_patterns(self):
        """Compile regex patterns for efficiency."""
        self._metric_patterns = [(re.compile(p, re.IGNORECASE), c) for p, c in self.METRIC_PATTERNS]
        self._dimension_patterns = [(re.compile(p, re.IGNORECASE), c) for p, c in self.DIMENSION_PATTERNS]
        self._filter_patterns = [(re.compile(p, re.IGNORECASE), c) for p, c in self.FILTER_PATTERNS]
        self._temporal_patterns = [(re.compile(p, re.IGNORECASE), c) for p, c in self.TEMPORAL_PATTERNS]
        self._entity_patterns = [(re.compile(p, re.IGNORECASE), c) for p, c in self.ENTITY_PATTERNS]

    async def extract(self, question: str) -> List[BusinessConcept]:
        """
        Extract business concepts from a question.

        Args:
            question: Natural language question

        Returns:
            List of extracted BusinessConcept objects
        """
        concepts = []
        question_lower = question.lower()

        # Extract different concept types
        concepts.extend(self._extract_metrics(question, question_lower))
        concepts.extend(self._extract_dimensions(question, question_lower))
        concepts.extend(self._extract_filters(question, question_lower))
        concepts.extend(self._extract_temporal(question, question_lower))
        concepts.extend(self._extract_entities(question, question_lower))

        # Deduplicate and rank
        concepts = self._deduplicate_concepts(concepts)

        return concepts

    def detect_intents(self, question: str) -> List[IntentType]:
        """
        Detect query intents from the question.

        Args:
            question: Natural language question

        Returns:
            List of detected IntentType values
        """
        intents = []
        question_lower = question.lower()

        # Check for aggregate intent
        if any(ind in question_lower for ind in self.AGGREGATE_INDICATORS):
            intents.append(IntentType.AGGREGATE)

        # Check for rank intent
        if any(ind in question_lower for ind in self.RANK_INDICATORS):
            intents.append(IntentType.RANK)

        # Check for compare intent
        if any(ind in question_lower for ind in self.COMPARE_INDICATORS):
            intents.append(IntentType.COMPARE)

        # Check for trend intent
        if any(ind in question_lower for ind in self.TREND_INDICATORS):
            intents.append(IntentType.TREND)

        # Check for group intent
        if any(ind in question_lower for ind in self.GROUP_INDICATORS):
            intents.append(IntentType.GROUP)

        # Check for filter intent
        if any(ind in question_lower for ind in self.FILTER_INDICATORS):
            intents.append(IntentType.FILTER)

        # Default to lookup if no specific intent detected
        if not intents:
            intents.append(IntentType.LOOKUP)

        return intents

    def _extract_metrics(self, question: str, question_lower: str) -> List[BusinessConcept]:
        """Extract metric-related concepts."""
        concepts = []
        seen_positions: Set[Tuple[int, int]] = set()

        for pattern, base_confidence in self._metric_patterns:
            for match in pattern.finditer(question_lower):
                pos = (match.start(), match.end())
                if self._overlaps(pos, seen_positions):
                    continue

                seen_positions.add(pos)

                # Get the matched text
                if match.groups():
                    concept_text = match.group(1)
                else:
                    concept_text = match.group(0)

                # Get original case text
                original = question[match.start():match.end()]

                concepts.append(BusinessConcept(
                    concept=self._normalize_concept(concept_text),
                    original_text=original,
                    position=match.start(),
                    type=ConceptType.METRIC,
                    confidence=base_confidence,
                ))

        return concepts

    def _extract_dimensions(self, question: str, question_lower: str) -> List[BusinessConcept]:
        """Extract dimension-related concepts."""
        concepts = []
        seen_positions: Set[Tuple[int, int]] = set()

        for pattern, base_confidence in self._dimension_patterns:
            for match in pattern.finditer(question_lower):
                pos = (match.start(), match.end())
                if self._overlaps(pos, seen_positions):
                    continue

                seen_positions.add(pos)

                if match.groups():
                    concept_text = match.group(1)
                else:
                    concept_text = match.group(0)

                original = question[match.start():match.end()]

                concepts.append(BusinessConcept(
                    concept=self._normalize_concept(concept_text),
                    original_text=original,
                    position=match.start(),
                    type=ConceptType.DIMENSION,
                    confidence=base_confidence,
                ))

        return concepts

    def _extract_filters(self, question: str, question_lower: str) -> List[BusinessConcept]:
        """Extract filter-related concepts."""
        concepts = []
        seen_positions: Set[Tuple[int, int]] = set()

        for pattern, base_confidence in self._filter_patterns:
            for match in pattern.finditer(question_lower):
                pos = (match.start(), match.end())
                if self._overlaps(pos, seen_positions):
                    continue

                seen_positions.add(pos)

                if match.groups():
                    concept_text = match.group(1)
                else:
                    concept_text = match.group(0)

                original = question[match.start():match.end()]

                concepts.append(BusinessConcept(
                    concept=self._normalize_concept(concept_text),
                    original_text=original,
                    position=match.start(),
                    type=ConceptType.FILTER,
                    confidence=base_confidence,
                ))

        return concepts

    def _extract_temporal(self, question: str, question_lower: str) -> List[BusinessConcept]:
        """Extract temporal concepts."""
        concepts = []
        seen_positions: Set[Tuple[int, int]] = set()

        for pattern, base_confidence in self._temporal_patterns:
            for match in pattern.finditer(question_lower):
                pos = (match.start(), match.end())
                if self._overlaps(pos, seen_positions):
                    continue

                seen_positions.add(pos)

                concept_text = match.group(0)
                original = question[match.start():match.end()]

                concepts.append(BusinessConcept(
                    concept=self._normalize_concept(concept_text),
                    original_text=original,
                    position=match.start(),
                    type=ConceptType.TEMPORAL,
                    confidence=base_confidence,
                ))

        return concepts

    def _extract_entities(self, question: str, question_lower: str) -> List[BusinessConcept]:
        """Extract entity concepts."""
        concepts = []
        seen_positions: Set[Tuple[int, int]] = set()

        for pattern, base_confidence in self._entity_patterns:
            for match in pattern.finditer(question_lower):
                pos = (match.start(), match.end())
                if self._overlaps(pos, seen_positions):
                    continue

                seen_positions.add(pos)

                if match.groups():
                    concept_text = match.group(1)
                else:
                    concept_text = match.group(0)

                original = question[match.start():match.end()]

                concepts.append(BusinessConcept(
                    concept=self._normalize_concept(concept_text),
                    original_text=original,
                    position=match.start(),
                    type=ConceptType.ENTITY,
                    confidence=base_confidence,
                ))

        return concepts

    def _overlaps(self, pos: Tuple[int, int], seen: Set[Tuple[int, int]]) -> bool:
        """Check if a position overlaps with any seen position."""
        start, end = pos
        for s_start, s_end in seen:
            if start < s_end and end > s_start:
                return True
        return False

    def _normalize_concept(self, text: str) -> str:
        """Normalize concept text."""
        # Remove extra whitespace
        text = " ".join(text.split())
        # Convert common abbreviations
        abbreviations = {
            "clv": "customer lifetime value",
            "ltv": "lifetime value",
            "arpu": "average revenue per user",
            "mrr": "monthly recurring revenue",
            "arr": "annual recurring revenue",
            "aov": "average order value",
            "cac": "customer acquisition cost",
            "nps": "net promoter score",
            "dau": "daily active users",
            "mau": "monthly active users",
            "gmv": "gross merchandise value",
            "ytd": "year to date",
            "mtd": "month to date",
            "qtd": "quarter to date",
        }
        lower_text = text.lower()
        if lower_text in abbreviations:
            return abbreviations[lower_text]
        return text.lower()

    def _deduplicate_concepts(self, concepts: List[BusinessConcept]) -> List[BusinessConcept]:
        """Remove duplicate concepts, keeping highest confidence."""
        seen: Dict[str, BusinessConcept] = {}

        for concept in concepts:
            key = concept.concept.lower()
            if key not in seen or concept.confidence > seen[key].confidence:
                seen[key] = concept

        # Sort by position
        return sorted(seen.values(), key=lambda c: c.position)


class KeywordExtractor:
    """
    Simple keyword extraction for fallback matching.
    """

    # Stop words to filter out
    STOP_WORDS = {
        "the", "a", "an", "is", "are", "was", "were", "be", "been", "being",
        "have", "has", "had", "do", "does", "did", "will", "would", "could",
        "should", "may", "might", "must", "shall", "can", "need", "dare",
        "to", "of", "in", "for", "on", "with", "at", "by", "from", "up",
        "about", "into", "over", "after", "what", "which", "who", "whom",
        "this", "that", "these", "those", "am", "as", "and", "or", "but",
        "if", "then", "else", "when", "where", "why", "how", "all", "each",
        "every", "both", "few", "more", "most", "other", "some", "such",
        "no", "nor", "not", "only", "own", "same", "so", "than", "too",
        "very", "just", "also", "now", "here", "there", "out", "our", "my",
        "your", "their", "its", "we", "you", "they", "i", "me", "him", "her",
        "us", "them", "it", "any", "many", "much", "get", "show", "give",
        "tell", "find", "want", "see", "look", "know", "think", "take",
    }

    def extract_keywords(self, text: str, min_length: int = 2) -> List[str]:
        """
        Extract keywords from text.

        Args:
            text: Input text
            min_length: Minimum keyword length

        Returns:
            List of keywords
        """
        # Tokenize
        words = re.findall(r'\b[a-zA-Z_]\w*\b', text.lower())

        # Filter stop words and short words
        keywords = [
            w for w in words
            if w not in self.STOP_WORDS and len(w) >= min_length
        ]

        # Remove duplicates while preserving order
        seen = set()
        unique = []
        for kw in keywords:
            if kw not in seen:
                seen.add(kw)
                unique.append(kw)

        return unique
