"""
Concept extraction from natural language questions.

This module provides functionality to extract business concepts, intents,
and entities from natural language questions using pattern matching and
keyword extraction.
"""

import re
from typing import Dict, List, Optional, Set, Tuple

from .models import BusinessConcept, ConceptType, IntentType


class RegexConceptExtractor:
    """
    Extracts business concepts from natural language questions.

    Uses pattern matching and keyword extraction to identify:
    - Metrics (revenue, count, total, etc.)
    - Dimensions (by region, per customer, etc.)
    - Filters (active, enterprise, last month, etc.)
    - Temporal references (this year, last 30 days, etc.)
    - Entities (customers, products, orders, etc.)
    """

    # Common metric patterns — tuned for SaaS analytics (Salesforce, Stripe, Segment, Zendesk)
    METRIC_PATTERNS = [
        (r"(?:total|sum|count|average|avg|mean|max|min|median)\s+(?:of\s+)?(\w+)", 0.9),
        (r"(revenue|sales|profit|cost|price|value|amount|quantity|income|margin)", 0.85),
        (r"(\w+)\s+(?:rate|ratio|percentage|%)", 0.8),
        (r"(clv|ltv|arpu|mrr|arr|aov|cac|nps|dau|mau|ndr|nrr|csat|frt|sla)", 0.95),
        (r"(lifetime\s+value|customer\s+value|deal\s+size|pipeline\s+value)", 0.9),
        (r"(win\s+rate|close\s+rate|churn\s+rate|retention\s+rate|adoption\s+rate)", 0.95),
        (r"(health\s+score|engagement\s+score|support\s+score|stickiness)", 0.9),
        (r"(first\s+response\s+time|resolution\s+time|time\s+to\s+adoption)", 0.9),
        (r"(net\s+dollar\s+retention|net\s+revenue\s+retention)", 0.95),
        (r"(recognized\s+revenue|deferred\s+revenue|gross\s+revenue|net\s+revenue|billing\s+revenue)", 0.9),
        (r"\b(billing|invoic\w*)\b", 0.75),
        (r"(expansion\s+arr|new\s+arr|churned\s+arr|contraction)", 0.9),
        (r"(revenue\s+waterfall|waterfall\s+report|waterfall)", 0.85),
        (r"(ticket\s+volume|session\s+duration|page\s+views?|feature\s+adoption)", 0.85),
        # Standalone SaaS domain concepts that are also metrics/measurable
        (r"\b(churn|retention|expansion|expanding|adoption|engagement|utilization)\b", 0.85),
        (r"\b(support\s+volume|support\s+tickets?|support\s+load)\b", 0.85),
        (r"\b(volume|frequency|velocity|throughput)\b", 0.7),
        (r"\b(logo)(?=\s+churn\b)", 0.9),
        (r"\b(perform\w*)\b", 0.75),
        (r"\b(how\s+many|how\s+much)\b", 0.8),
        (r"\b(add(?:ed)?)\b", 0.7),
        (r"\b(us(?:ed|age|ing))\b", 0.75),
        (r"\b(adopt(?:ed|ing))\b", 0.75),
    ]

    # Dimension patterns
    DIMENSION_PATTERNS = [
        (r"(?:by|per|for\s+each|grouped?\s+by)\s+(?!our|the|a|an|all|each|every|their|its)(\w+)", 0.85),
        (r"(region|country|state|city|location|geography)", 0.8),
        (r"(segment|category|type|status|tier|class|priority)", 0.8),
        (r"(product|customer|user|order|transaction|account)", 0.75),
        (r"(industry|vertical|sector)", 0.8),
        (r"(plan|plan_tier|subscription_tier)", 0.85),
        (r"(risk_category|health_category)", 0.85),
    ]

    # Filter patterns
    FILTER_PATTERNS = [
        (r"for\s+(\w+)\s+(?:customers?|users?|accounts?)", 0.85),
        (r"(?:only|just)\s+(\w+)", 0.7),
        (r"(active|inactive|churned|retained|new|existing|returning|delinquent)", 0.9),
        (r"\b(enterprise|mid-market|smb|small|medium|large|premium|basic|pro|free)\b", 0.85),
        (r"where\s+(\w+\s*[=><]+\s*\w+)", 0.8),
        (r"(top|bottom|first|last)\s+(\d+)", 0.9),
        (r"\b(top|bottom)\s+(?:\w+)", 0.8),
        (r"\b(compare|comparing)\b", 0.8),
        (r"(at\s+risk|critical|healthy|moderate|attention|spike|anomal\w*)", 0.85),
        (r"(high\s+priority|urgent|escalat)", 0.85),
        (r"(closed\s+won|closed\s+lost|open\s+pipeline)", 0.85),
        (r"\b(executive|management|leadership)\b", 0.75),
        (r"\b(dashboard)\b", 0.7),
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
        (r"\b(?:each|every|per)\s+(day|week|month|quarter|year)\b", 0.85),
    ]

    # Entity patterns — SaaS business objects across 4 source systems
    ENTITY_PATTERNS = [
        (r"(customers?|clients?|users?|subscribers?|members?)", 0.8),
        (r"(accounts?|organizations?|companies?)", 0.8),
        (r"(opportunities?|deals?|prospects?)", 0.8),
        (r"(payments?|invoices?|charges?|receipts?)", 0.8),
        (r"(subscriptions?|plans?|contracts?)", 0.8),
        (r"(tickets?|cases?|issues?|support\s+requests?)", 0.8),
        (r"(features?|events?|sessions?|page\s*views?)", 0.75),
        (r"(contacts?|leads?|activities?)", 0.75),
        # SaaS domain areas (map to table families)
        (r"\b(support)\b", 0.75),
        (r"\b(crm|salesforce|sfdc)\b", 0.8),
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
        """Extract metric-related concepts.

        Collects all pattern matches first, then resolves overlaps by
        preferring longer (more specific) matches over shorter ones.
        """
        # Collect all candidate matches with their spans
        candidates: List[Tuple[Tuple[int, int], BusinessConcept]] = []

        for pattern, base_confidence in self._metric_patterns:
            for match in pattern.finditer(question_lower):
                pos = (match.start(), match.end())

                if match.groups():
                    concept_text = match.group(1)
                else:
                    concept_text = match.group(0)

                original = question[match.start():match.end()]
                normalized, synonyms = self._normalize_concept(concept_text)
                concept = BusinessConcept(
                    concept=normalized,
                    original_text=original,
                    position=match.start(),
                    type=ConceptType.METRIC,
                    confidence=base_confidence,
                    synonyms=synonyms,
                )
                candidates.append((pos, concept))

        # Sort by span length descending so longer matches win overlaps
        candidates.sort(key=lambda c: -(c[0][1] - c[0][0]))

        concepts = []
        seen_positions: Set[Tuple[int, int]] = set()
        for pos, concept in candidates:
            if self._overlaps(pos, seen_positions):
                continue
            seen_positions.add(pos)
            concepts.append(concept)

        return concepts

    def _extract_dimensions(self, question: str, question_lower: str) -> List[BusinessConcept]:
        """Extract dimension-related concepts.

        Same longer-match-wins overlap resolution as _extract_metrics.
        """
        candidates: List[Tuple[Tuple[int, int], BusinessConcept]] = []

        for pattern, base_confidence in self._dimension_patterns:
            for match in pattern.finditer(question_lower):
                pos = (match.start(), match.end())

                if match.groups():
                    concept_text = match.group(1)
                else:
                    concept_text = match.group(0)

                original = question[match.start():match.end()]
                normalized, synonyms = self._normalize_concept(concept_text)
                concept = BusinessConcept(
                    concept=normalized,
                    original_text=original,
                    position=match.start(),
                    type=ConceptType.DIMENSION,
                    confidence=base_confidence,
                    synonyms=synonyms,
                )
                candidates.append((pos, concept))

        candidates.sort(key=lambda c: -(c[0][1] - c[0][0]))

        concepts = []
        seen_positions: Set[Tuple[int, int]] = set()
        for pos, concept in candidates:
            if self._overlaps(pos, seen_positions):
                continue
            seen_positions.add(pos)
            concepts.append(concept)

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

                normalized, synonyms = self._normalize_concept(concept_text)
                concepts.append(BusinessConcept(
                    concept=normalized,
                    original_text=original,
                    position=match.start(),
                    type=ConceptType.FILTER,
                    confidence=base_confidence,
                    synonyms=synonyms,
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

                normalized, synonyms = self._normalize_concept(concept_text)
                concepts.append(BusinessConcept(
                    concept=normalized,
                    original_text=original,
                    position=match.start(),
                    type=ConceptType.TEMPORAL,
                    confidence=base_confidence,
                    synonyms=synonyms,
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

                normalized, synonyms = self._normalize_concept(concept_text)
                concepts.append(BusinessConcept(
                    concept=normalized,
                    original_text=original,
                    position=match.start(),
                    type=ConceptType.ENTITY,
                    confidence=base_confidence,
                    synonyms=synonyms,
                ))

        return concepts

    def _overlaps(self, pos: Tuple[int, int], seen: Set[Tuple[int, int]]) -> bool:
        """Check if a position overlaps with any seen position."""
        start, end = pos
        for s_start, s_end in seen:
            if start < s_end and end > s_start:
                return True
        return False

    # Domain synonym mappings: concept → related searchable terms
    # These expand concepts to include table/column names that may use different terminology
    CONCEPT_SYNONYMS = {
        "support": ["ticket", "tickets", "support", "csat", "satisfaction"],
        "support volume": ["ticket", "tickets", "support"],
        "support tickets": ["ticket", "tickets", "support"],
        "churn": ["churn", "churned", "retention", "cancel"],
        "retention": ["retention", "churn", "retained"],
        "engagement": ["engagement", "usage", "adoption", "active"],
        "onboarding": ["onboarding", "activation", "adoption", "first"],
        "billing": ["billing", "invoice", "payment", "charge", "subscription"],
        "pipeline": ["pipeline", "opportunity", "deal", "prospect"],
        "deal": ["deal", "opportunities", "opportunity", "pipeline", "sfdc"],
        "deal size": ["deal", "opportunities", "opportunity", "pipeline", "sfdc"],
        "customer lifetime value": ["clv", "ltv", "mrr", "churn", "lifetime"],
        "lifetime value": ["clv", "ltv", "mrr", "churn", "lifetime"],
        "crm": ["crm", "salesforce", "sfdc", "opportunities", "pipeline"],
        "sfdc": ["sfdc", "salesforce", "crm", "opportunities"],
        "health": ["health", "risk", "score"],
        "growth": ["growth", "arr", "annual recurring revenue", "expansion"],
        "growth rate": ["growth", "arr", "annual recurring revenue", "expansion"],
        "net revenue retention": ["ndr", "net dollar retention", "arr", "churn"],
        "net dollar retention": ["nrr", "net revenue retention", "arr", "churn"],
        "conversion": ["conversion", "trial", "adoption", "usage"],
        "conversion rate": ["conversion", "trial", "adoption", "usage"],
        "executive": ["arr", "mrr", "churn", "revenue", "customer"],
        "dashboard": ["arr", "mrr", "churn", "revenue", "customer"],
        "performance": ["arr", "mrr", "revenue", "growth", "churn"],
        "arpu": ["revenue", "user", "mrr", "customer"],
        "daily active users": ["dau", "usage", "active", "engagement", "session"],
        "monthly active users": ["mau", "usage", "active", "engagement", "session"],
        "dau": ["daily active users", "usage", "active", "engagement"],
        "mau": ["monthly active users", "usage", "active", "engagement"],
        "plan": ["plan", "tier", "subscription", "pricing"],
        "plan tier": ["plan", "tier", "subscription", "pricing"],
        "tier": ["plan", "tier", "subscription", "pricing"],
        "quarter": ["quarter", "quarterly", "revenue", "arr"],
        "compare": ["compare", "comparison", "quarter", "revenue"],
        "expansion": ["expansion", "expand", "expanding", "upsell", "growth"],
        "expanding": ["expansion", "expand", "expanding", "upsell", "growth"],
        "account": ["account", "customer", "accounts"],
        "accounts": ["account", "customer", "accounts"],
        "ticket": ["ticket", "tickets", "support", "csat"],
        "tickets": ["ticket", "tickets", "support", "csat"],
        "support ticket": ["ticket", "tickets", "support", "csat"],
        "customer satisfaction score": ["csat", "tickets", "support", "satisfaction"],
        "customer satisfaction": ["csat", "tickets", "support", "satisfaction"],
        "feature": ["feature", "usage", "adoption"],
        "features": ["feature", "usage", "adoption"],
        "feature usage": ["feature", "usage", "adoption"],
        "activation": ["activation", "onboarding", "adoption"],
        "activation rate": ["activation", "onboarding", "adoption"],
        "waterfall": ["waterfall", "revenue", "arr", "expansion"],
        "revenue waterfall": ["waterfall", "revenue waterfall", "arr", "expansion"],
        "attention": ["risk", "churn", "health", "critical"],
    }

    # Abbreviation mappings shared across normalization
    ABBREVIATIONS = {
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
        "ndr": "net dollar retention",
        "nrr": "net revenue retention",
        "csat": "customer satisfaction score",
        "frt": "first response time",
        "sla": "service level agreement",
        "acv": "average contract value",
        "ytd": "year to date",
        "mtd": "month to date",
        "qtd": "quarter to date",
    }

    def _normalize_concept(self, text: str) -> Tuple[str, List[str]]:
        """
        Normalize concept text and return searchable synonyms.

        Returns:
            Tuple of (normalized_name, synonyms_list) where synonyms
            contains all forms that should be searched in the graph
            (original abbreviation, expanded form, cleaned text).
        """
        # Remove extra whitespace
        text = " ".join(text.split())
        lower_text = text.lower()

        if lower_text in self.ABBREVIATIONS:
            expanded = self.ABBREVIATIONS[lower_text]
            # Synonyms: abbreviation + expanded form + individual words from expanded
            synonyms = [lower_text, expanded]
            # Also add individual significant words (e.g. "arr" -> "revenue", "recurring")
            # Skip generic words that match too many tables when used alone
            _generic_words = {
                "per", "the", "and", "for", "net", "gross", "total", "average",
                "daily", "monthly", "annual", "weekly", "yearly",
                "users", "user", "customer", "customers", "active",
                "value", "score", "time", "rate", "date", "level",
                "revenue",
            }
            for word in expanded.split():
                if len(word) > 3 and word not in _generic_words:
                    synonyms.append(word)
            # Also merge domain synonyms for abbreviation and expanded form
            for key in (lower_text, expanded):
                for syn in self.CONCEPT_SYNONYMS.get(key, []):
                    if syn not in synonyms:
                        synonyms.append(syn)
            return expanded, synonyms

        # Check domain synonym mappings
        synonyms = [lower_text]
        if lower_text in self.CONCEPT_SYNONYMS:
            for syn in self.CONCEPT_SYNONYMS[lower_text]:
                if syn not in synonyms:
                    synonyms.append(syn)

        return lower_text, synonyms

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


class ConceptExtractor:
    """
    Orchestrates concept extraction with configurable strategy.
    Supports regex, embedding, llm_hybrid with automatic fallback.
    """

    FALLBACK_ORDER = ["llm_hybrid", "embedding", "regex"]

    def __init__(
        self,
        strategy: str = "regex",
        storage=None,
        embedding_engine=None,
        llm_client=None,
        config=None,
    ):
        import asyncio as _asyncio
        from .extraction_strategies.config import ExtractionConfig
        from .extraction_strategies.base import ExtractionStrategy, ExtractionResult
        from .extraction_strategies.regex_strategy import RegexExtractionStrategy

        self._config = config or ExtractionConfig()
        self._strategies: Dict[str, ExtractionStrategy] = {}

        # Regex is always available
        self._strategies["regex"] = RegexExtractionStrategy()

        # Embedding requires storage + embedding engine
        if storage and embedding_engine:
            from .extraction_strategies.embedding_strategy import EmbeddingExtractionStrategy
            self._strategies["embedding"] = EmbeddingExtractionStrategy(
                storage=storage,
                embedding_engine=embedding_engine,
                config=self._config.embedding,
            )

        # LLM hybrid requires all three
        if storage and embedding_engine and llm_client:
            from .extraction_strategies.llm_hybrid_strategy import LLMHybridExtractionStrategy
            self._strategies["llm_hybrid"] = LLMHybridExtractionStrategy(
                storage=storage,
                embedding_engine=embedding_engine,
                llm_client=llm_client,
                config=self._config.llm_hybrid,
                vocabulary_config=self._config.vocabulary,
            )

        self._default_strategy = strategy
        self._keyword_extractor = KeywordExtractor()

    async def extract(
        self,
        question: str,
        strategy: Optional[str] = None,
        user_context: Optional[Dict] = None,
    ):
        """Extract concepts using strategy with fallback chain."""
        import asyncio as _asyncio
        from .extraction_strategies.base import ExtractionResult
        from .models import IntentType

        target = strategy or self._default_strategy

        # Build fallback chain from target onwards
        fallback_chain = self._build_fallback_chain(target)

        last_error = None
        for strat_name in fallback_chain:
            if strat_name not in self._strategies:
                continue

            try:
                result = await _asyncio.wait_for(
                    self._strategies[strat_name].extract(
                        question=question,
                        user_context=user_context,
                    ),
                    timeout=self._get_timeout(strat_name),
                )

                # Check for empty results (potential fallback trigger)
                if (
                    self._config.fallback_on_empty
                    and not result.concepts
                    and self._has_meaningful_content(question)
                    and strat_name != "regex"
                ):
                    last_error = f"Empty result from {strat_name}"
                    continue

                # Record fallback info if we're not on the original target
                if strat_name != target:
                    result.metadata["fallback_from"] = target
                    result.metadata["fallback_reason"] = last_error

                return result

            except _asyncio.TimeoutError:
                last_error = (
                    f"{strat_name} timeout after "
                    f"{self._get_timeout(strat_name)}s"
                )
            except Exception as e:
                last_error = f"{strat_name} error: {str(e)}"

        # All strategies failed - return empty result
        return ExtractionResult(
            concepts=[],
            intents=[IntentType.LOOKUP],
            extraction_strategy="none",
            extraction_time_ms=0.0,
            metadata={"fallback_reason": last_error, "all_strategies_failed": True},
        )

    def _build_fallback_chain(self, target: str) -> List[str]:
        """Build fallback chain starting from target."""
        try:
            idx = self.FALLBACK_ORDER.index(target)
            return self.FALLBACK_ORDER[idx:]
        except ValueError:
            return [target] + ["regex"]

    def _get_timeout(self, strategy: str) -> float:
        """Get timeout in seconds for a strategy."""
        timeouts = {
            "regex": self._config.regex_timeout_ms / 1000,
            "embedding": self._config.embedding_timeout_ms / 1000,
            "llm_hybrid": self._config.llm_hybrid_timeout_ms / 1000,
        }
        return timeouts.get(strategy, 5.0)

    def _has_meaningful_content(self, question: str) -> bool:
        """Check if question has enough non-stop-word content to expect results."""
        keywords = self._keyword_extractor.extract_keywords(question)
        return len(keywords) >= 2

    # Backward compatibility: expose legacy methods
    def detect_intents(self, question: str) -> List:
        """Detect intents (delegates to regex strategy's legacy extractor)."""
        from .extraction_strategies.regex_strategy import RegexExtractionStrategy
        regex = self._strategies.get("regex")
        if isinstance(regex, RegexExtractionStrategy):
            return regex._legacy.detect_intents(question)
        from .models import IntentType
        return [IntentType.LOOKUP]
